"""Learning bots: a Gymnasium-style environment over a practice match.

    env = bq.BurnQuarterEnv()
    obs, info = env.reset()
    done = False
    while not done:
        action = my_policy(obs, info["action_mask"])
        obs, reward, terminated, truncated, info = env.step(action)
        done = terminated or truncated
    env.close()

The 23 commands take unit IDs and coordinates, which is hard to learn from scratch.
MacroBot offers a short list of macro actions built on the Bot helpers ("train a
worker", "build a barracks", "attack"), a fixed-length observation and a shaping
reward, while an autopilot does the chores every decision (idle workers to trees,
oil workers, item crates, rally points, defending the base, marching the army along
a lane). Subclass MacroBot to change any of these; the environment only hands its
decisions to your code. A MacroBot is an ordinary Bot, so the learned bot plays in
play.py (and later online) with its choose() method.

No dependencies: observations are lists of floats, actions are ints. The server has
no seed option, so every match differs. See docs/learning.md.
"""
from __future__ import annotations

import os
import queue
import threading

from .bot import Bot
from .constants import TICK_RATE, BuildingType as B, UnitType as U
from .lang import say
from .runner import run_game


class MacroBot(Bot):
    #: One decision per game second.
    step_ticks = 30

    ACTIONS = ("NOOP", "TRAIN_WORKER", "BUILD_SUPPLY", "BUILD_BARRACKS", "BUILD_FORGE", "BUILD_DERRICK",
               "TRAIN_KNIGHT", "TRAIN_ARCHER", "RESEARCH", "UPGRADE_TIER", "ATTACK", "RETREAT")

    OBSERVATIONS = ("time", "wood", "oil", "magic_stones", "supply_used", "supply_cap", "supply_left",
                    "tier", "tier_upgrading", "workers", "idle_workers", "oil_workers", "knights", "archers",
                    "army_other", "supplies", "barracks", "forges", "derricks", "pending_buildings",
                    "hq_queue", "barracks_queue", "attack_level", "hp_level", "researching", "attacking",
                    "lane_progress", "hq_health", "fortresses_left", "enemy_near_base", "enemy_army_seen",
                    "enemy_heroes_seen", "enemy_buildings_seen", "team_level", "enemy_team_level",
                    "enemy_tier", "allied_heroes")

    MAX_WORKERS = 30
    MAX_BARRACKS = 4
    OIL_WORKERS = 3
    BASE_RADIUS = 28  # Enemies closer than this to our HQ make the autopilot defend.
    ARMY_ORDER_SECONDS = 20  # ATTACK and RETREAT wait this long after either, so the army gets somewhere.

    # Shaping reward per event seen since the previous decision (see reward()).
    REWARD_UNIT = 0.01
    REWARD_BUILDING = 0.05
    REWARD_FORTRESS = 0.25  # Fortresses and the HQ.

    def __init__(self):
        super().__init__()
        self.attacking = False
        self.lane: list = []
        self.waypoint = 0
        self.army_order_tick = -10 ** 9  # Tick of the last ATTACK or RETREAT.
        self.gather_point = None
        self.fortresses_at_start = 1
        self._controller = None  # Set by BurnQuarterEnv; None when the bot plays on its own.
        self._unit_teams: dict[int, int] = {}       # unit id -> team at the previous decision
        self._our_buildings: dict[int, int] = {}    # building id -> type
        self._enemy_buildings: dict[int, int] = {}

    # ── decisions ──────────────────────────────────────────────────────────
    def choose(self, observation: list, mask: list) -> int:
        """The bot's own decision when no environment drives it (play.py). Override with a learned policy."""
        return 0

    def on_start(self):
        home, enemy = self.start_location, self.enemy_start_location
        self.gather_point = (home[0] + (enemy[0] - home[0]) * 0.12, home[1])
        self.fortresses_at_start = max(1, len(self.structures.of_type(B.FORTRESS)))
        self.lane = self.map.lanes[0].path(self.team) if self.map.lanes else [enemy]

    def on_step(self):
        self.autopilot()
        observation, mask, reward = self.observe(), self.action_mask(), self.reward()
        if self._controller is not None:
            action = self._controller.decide(observation, mask, reward, self.tick)
        else:
            action = self.choose(observation, mask)
        self.do(action)

    def action_mask(self) -> list:
        """1 for each action that does something now, 0 otherwise. NOOP is always 1."""
        return [1 if self.allowed(i) else 0 for i in range(len(self.ACTIONS))]

    def allowed(self, action: int) -> bool:
        return getattr(self, "ok_" + self.ACTIONS[action].lower())()

    def do(self, action: int):
        """Carries out one action; one that is not allowed does nothing."""
        if 0 <= action < len(self.ACTIONS) and self.allowed(action):
            getattr(self, "do_" + self.ACTIONS[action].lower())()

    # ── actions: ok_<name> says whether it does something, do_<name> does it ──
    def ok_noop(self):
        return True

    def do_noop(self):
        pass

    def ok_train_worker(self):
        hq = self.townhall
        return (hq is not None and hq.is_ready and len(hq.queue) < 2 and len(self.workers) < self.MAX_WORKERS
                and self.can_train(U.WORKER))

    def do_train_worker(self):
        self.train(self.townhall, U.WORKER)

    def ok_build_supply(self):
        return self.can_build(B.SUPPLY) and self.already_pending(B.SUPPLY) == 0

    def do_build_supply(self):
        self.build_near(B.SUPPLY)

    def ok_build_barracks(self):
        return (self.can_build(B.BARRACKS) and self.already_pending(B.BARRACKS) == 0
                and len(self.structures.of_type(B.BARRACKS)) < self.MAX_BARRACKS)

    def do_build_barracks(self):
        self.build_near(B.BARRACKS, self.gather_point)

    def ok_build_forge(self):
        return (self.can_build(B.FORGE) and not self.structures.of_type(B.FORGE)
                and self.already_pending(B.FORGE) == 0)

    def do_build_forge(self):
        self.build_near(B.FORGE)

    def ok_build_derrick(self):
        return (self.can_build(B.OIL_DERRICK) and self.already_pending(B.OIL_DERRICK) == 0
                and bool(self.free_oil_fields()))

    def do_build_derrick(self):
        self.build_near(B.OIL_DERRICK)

    def ok_train_knight(self):
        return self._barracks_with_room() and self.can_train(U.KNIGHT)

    def do_train_knight(self):
        self.train_from(B.BARRACKS, U.KNIGHT, max_queue=2)

    def ok_train_archer(self):
        return self._barracks_with_room() and self.can_train(U.ARCHER)

    def do_train_archer(self):
        self.train_from(B.BARRACKS, U.ARCHER, max_queue=2)

    def _barracks_with_room(self) -> bool:
        return any(len(b.queue) < 2 for b in self.structures.of_type(B.BARRACKS).ready)

    def _research_kind(self):
        """The forge research to start now (ATTACK or HP, the lower one), or None."""
        forge = self.structures.of_type(B.FORGE).ready.closest_to(self.start_location)
        upgrades = self.state.army_upgrades.get(self.team)
        if forge is None or not upgrades or not forge.is_idle:
            return None
        if any(upgrades[k]["forge"] == forge.id for k in ("ATTACK", "HP")):
            return None
        kind = "ATTACK" if upgrades["attack"] <= upgrades["hp"] else "HP"
        cost = upgrades[kind]
        if not cost["next_seconds"] or self.wood < cost["next_wood"] or self.oil < cost["next_oil"]:
            return None
        return forge, kind

    def ok_research(self):
        return self._research_kind() is not None

    def do_research(self):
        self.upgrade_army(*self._research_kind())

    def ok_upgrade_tier(self):
        terms = self.state.team_tier.get(self.team, {})
        hq = self.townhall
        return (bool(terms) and terms.get("next_seconds", 0) > 0 and not terms.get("target")
                and hq is not None and hq.is_idle
                and self.wood >= terms.get("next_wood", 0) and self.oil >= terms.get("next_oil", 0))

    def do_upgrade_tier(self):
        self.upgrade_townhall()

    def _army_order_ready(self) -> bool:
        return self.tick - self.army_order_tick >= self.ARMY_ORDER_SECONDS * TICK_RATE

    def ok_attack(self):
        return not self.attacking and bool(self.army) and self._army_order_ready()

    def do_attack(self):
        self.attacking, self.waypoint, self.army_order_tick = True, 0, self.tick
        self.lane = self.hero_lane()

    def ok_retreat(self):
        return self.attacking and self._army_order_ready()

    def do_retreat(self):
        self.attacking, self.army_order_tick = False, self.tick
        self.move(self.army, *self.gather_point)

    # ── autopilot: the chores every decision ───────────────────────────────
    def autopilot(self):
        derrick = self.structures.of_type(B.OIL_DERRICK).ready.closest_to(self.start_location)
        if derrick is not None and len(self.gatherers(derrick)) < self.OIL_WORKERS:
            spare = self.idle_workers or self.workers.filter(lambda w: w.activity == "GATHER" and w.carrying == 0)
            if spare:
                self.gather(derrick, spare.closest_to(derrick))
        self.distribute_workers()
        self.deliver_item_crates()
        for barracks in self.structures.of_type(B.BARRACKS).ready:
            if barracks.rally is None:
                self.rally(barracks, *self.gather_point)
        if self.state.minion_add_cost and self.magic_stones >= self.state.minion_add_cost[1] \
                and self.state.minion_options and self.map.lanes:
            self.minion_add(0, min(self.state.minion_options))
        self.move_army()

    def move_army(self):
        """Defends the base first; else marches along the lane while attacking, or waits at the gather point."""
        army = self.army
        if not army:
            self.attacking = False
            return
        intruders = self.enemy_units.filter(
            lambda e: not e.is_worker and e.distance_to(self.start_location) < self.BASE_RADIUS)
        if intruders:
            target = intruders.closest_to(self.start_location)
            busy = army.filter(lambda u: u.activity == "ATTACK" and u.distance_to(target) < 15)
            free = army.filter(lambda u: u not in busy)
            if free:
                self.attack_move(free, target.x, target.z)
            return
        if not self.attacking:
            stray = army.filter(lambda u: u.distance_to(self.gather_point) > 8 and self.is_idle(u))
            if stray:
                self.attack_move(stray, *self.gather_point)
            return
        target = self.lane[self.waypoint] if self.waypoint < len(self.lane) else self.enemy_start_location
        if self.waypoint < len(self.lane) and army.closer_than(7, target).amount >= len(army) // 2:
            self.waypoint += 1
        idle = army.filter(lambda u: self.is_idle(u, grace=60))
        if idle:
            self.attack_move(idle, *target)

    def hero_lane(self) -> list:
        """Waypoints of the lane our AI heroes are closest to, so the army fights beside them."""
        heroes = self.allied_units.filter(lambda u: u.is_hero)
        if not heroes or not self.map.lanes:
            return self.lane
        cx, cz = heroes.center
        lane = min(self.map.lanes, key=lambda l: min((p[0] - cx) ** 2 + (p[1] - cz) ** 2 for p in l.points))
        return lane.path(self.team)

    # ── observation and reward ─────────────────────────────────────────────
    def observe(self) -> list:
        """One float per OBSERVATIONS name, mostly scaled to about 0..1. Only what the bot sees."""
        s, me, enemy = self.state, self.team, self.enemy_team
        structures = self.structures
        mine = lambda t: len(structures.of_type(t))
        army = self.army
        upgrades = s.army_upgrades.get(me, {})
        max_level = max(1, upgrades.get("max_level", 1))
        terms = s.team_tier.get(me, {})
        hq = self.townhall
        barracks = structures.of_type(B.BARRACKS).ready
        derrick_ids = {b.id for b in structures.of_type(B.OIL_DERRICK)}
        enemies = self.enemy_units
        values = {
            "time": self.time / 1800,
            "wood": self.wood / 1000,
            "oil": self.oil / 500,
            "magic_stones": self.magic_stones / 100,
            "supply_used": self.supply_used / 100,
            "supply_cap": self.supply_cap / 100,
            "supply_left": max(0, self.supply_left) / 20,
            "tier": self.tier - 1,
            "tier_upgrading": 1.0 if terms.get("target") else 0.0,
            "workers": len(self.workers) / self.MAX_WORKERS,
            "idle_workers": len(self.idle_workers) / 10,
            "oil_workers": sum(1 for w in self.workers if self._gather_target.get(w.id) in derrick_ids) / 10,
            "knights": len(army.of_type(U.KNIGHT)) / 30,
            "archers": len(army.of_type(U.ARCHER)) / 30,
            "army_other": len(army.filter(lambda u: u.type not in (U.KNIGHT, U.ARCHER))) / 30,
            "supplies": mine(B.SUPPLY) / 10,
            "barracks": mine(B.BARRACKS) / self.MAX_BARRACKS,
            "forges": mine(B.FORGE),
            "derricks": mine(B.OIL_DERRICK) / 3,
            "pending_buildings": (len(structures.not_ready) + len(self._build_orders)) / 5,
            "hq_queue": len(hq.queue) / 5 if hq else 0.0,
            "barracks_queue": sum(len(b.queue) for b in barracks) / (2 * max(1, len(barracks))),
            "attack_level": upgrades.get("attack", 0) / max_level,
            "hp_level": upgrades.get("hp", 0) / max_level,
            "researching": 1.0 if any(upgrades.get(k, {}).get("target") for k in ("ATTACK", "HP")) else 0.0,
            "attacking": 1.0 if self.attacking else 0.0,
            "lane_progress": self.waypoint / max(1, len(self.lane)) if self.attacking else 0.0,
            "hq_health": hq.hp / hq.max_hp if hq and hq.max_hp else 0.0,
            "fortresses_left": mine(B.FORTRESS) / self.fortresses_at_start,
            "enemy_near_base": len(enemies.filter(
                lambda e: e.distance_to(self.start_location) < self.BASE_RADIUS)) / 20,
            "enemy_army_seen": len(enemies.filter(lambda e: e.is_army)) / 30,
            "enemy_heroes_seen": len(enemies.filter(lambda e: e.is_hero)) / 4,
            "enemy_buildings_seen": len(self.enemy_structures) / 10,
            "team_level": s.team_level.get(me, 0) / 20,
            "enemy_team_level": s.team_level.get(enemy, 0) / 20,
            "enemy_tier": s.tier(enemy) - 1,
            "allied_heroes": len(self.allied_units.filter(lambda u: u.is_hero)) / 3,
        }
        return [float(values[name]) for name in self.OBSERVATIONS]

    def reward(self) -> float:
        """Shaping since the previous call: enemy units that died in our sight minus our team's,
        and buildings destroyed on each side (fortresses and the HQ count more). The environment
        scales this by its shaping argument and adds +1 for a win, -1 for a loss at the end."""
        s = self.state
        value = 0.0
        for uid, _ in s.deaths:  # Deaths since the previous step.
            unit = s.units.get(uid)
            team = unit.team if unit else self._unit_teams.get(uid, 0)
            if team == self.enemy_team:
                value += self.REWARD_UNIT
            elif team == self.team:
                value -= self.REWARD_UNIT
        known = set(s.buildings) | set(s.remembered_buildings)
        for bid, btype in self._enemy_buildings.items():
            if bid not in known:
                value += self._building_value(btype)
        for bid, btype in self._our_buildings.items():
            if bid not in known:
                value -= self._building_value(btype)
        self._unit_teams = {u.id: u.team for u in s.units.values()}
        self._our_buildings = {b.id: b.type for b in self.structures}
        self._enemy_buildings = {b.id: b.type for b in self.enemy_structures}
        return value

    def _building_value(self, building_type: int) -> float:
        return self.REWARD_FORTRESS if building_type in (B.FORTRESS, B.TOWN_HALL) else self.REWARD_BUILDING


class _Aborted(Exception):
    """Raised inside the bot's thread when the environment drops a match (reset or close)."""


_ABORT = object()


class _Channel:
    """Hands one match's decisions between the bot's thread and the learner."""

    def __init__(self):
        self.to_learner: queue.Queue = queue.Queue()
        self.to_bot: queue.Queue = queue.Queue()

    def decide(self, observation, mask, reward, tick) -> int:
        self.to_learner.put(("step", (observation, mask, reward, tick)))
        action = self.to_bot.get()
        if action is _ABORT:
            raise _Aborted()
        return action


class BurnQuarterEnv:
    """reset() starts a practice match and returns the first decision; step(action) plays one decision.

    bot_class: a MacroBot subclass (its ACTIONS, OBSERVATIONS, observe, reward, autopilot).
    team: 1, 2 or "alternate". opponent / heroes: "rule" or "policy", as in run_game.
    time_limit: game minutes; a match that reaches it ends with truncated=True.
    shaping: weight of MacroBot.reward(); 0 leaves only +1 win / -1 loss.
    replay_dir: saves episodeNNN.json per match for tools/replay-viewer.html.
    timeout: real seconds to wait for the server before giving up.
    """

    def __init__(self, bot_class=MacroBot, *, team=1, opponent: str = "rule", heroes: str = "rule",
                 time_limit: float = 20, shaping: float = 1.0, replay_dir: str | None = None,
                 server: str | None = None, map_path: str | None = None, server_log: str | None = None,
                 timeout: float = 120):
        if team not in (1, 2, "alternate"):
            raise ValueError(say("team은 1, 2 또는 'alternate'", "team is 1, 2 or 'alternate'"))
        self.bot_class = bot_class
        self.action_names = list(bot_class.ACTIONS)
        self.observation_names = list(bot_class.OBSERVATIONS)
        self.team, self.opponent, self.heroes = team, opponent, heroes
        self.time_limit, self.shaping, self.replay_dir = time_limit, shaping, replay_dir
        self.server, self.map_path, self.server_log, self.timeout = server, map_path, server_log, timeout
        self.episode = 0
        self.bot: MacroBot | None = None
        self.result = None  # The last finished match's Result.
        self._channel: _Channel | None = None
        self._thread: threading.Thread | None = None

    @property
    def n_actions(self) -> int:
        return len(self.action_names)

    @property
    def n_observations(self) -> int:
        return len(self.observation_names)

    def reset(self, seed=None, options=None):
        """Drops a running match, starts a new one and returns (observation, info). seed is ignored:
        the practice server has no seed option."""
        self.close()
        self.episode += 1
        team = self.team if self.team in (1, 2) else (1 if self.episode % 2 else 2)
        replay = os.path.join(self.replay_dir, f"episode{self.episode:03d}.json") if self.replay_dir else None
        self.bot, self.result = self.bot_class(), None
        self._channel = channel = _Channel()
        self.bot._controller = channel
        self._thread = threading.Thread(target=self._play, args=(self.bot, channel, team, replay), daemon=True)
        self._thread.start()
        kind, payload = self._receive()
        if kind == "end":
            self._channel = None
            raise RuntimeError(say(f"경기가 첫 결정 전에 끝났습니다: {payload[2]}",
                                   f"the match ended before the first decision: {payload[2]}"))
        observation, mask, _, tick = payload
        return observation, self._info(mask, tick)

    def step(self, action: int):
        """Plays one decision; returns (observation, reward, terminated, truncated, info).
        terminated: the match ended with a winner or a draw. truncated: time limit (or a lost
        connection, info["result"].outcome == "error"). After either, call reset()."""
        if self._channel is None:
            raise RuntimeError(say("reset()을 먼저 부르세요", "call reset() first"))
        action = int(action)
        if not 0 <= action < self.n_actions:
            raise ValueError(say(f"행동은 0~{self.n_actions - 1}: {action}", f"actions are 0..{self.n_actions - 1}: {action}"))
        self._channel.to_bot.put(action)
        kind, payload = self._receive()
        if kind == "step":
            observation, mask, reward, tick = payload
            return observation, self.shaping * reward, False, False, self._info(mask, tick)
        observation, reward, result = payload
        self._channel, self.result = None, result
        final = {"win": 1.0, "loss": -1.0}.get(result.outcome, 0.0)
        terminated = result.outcome in ("win", "loss", "draw")
        info = self._info([0] * self.n_actions, result.seconds * TICK_RATE)
        info["result"] = result
        return observation, self.shaping * reward + final, terminated, not terminated, info

    def close(self):
        """Stops a running match (its server too)."""
        if self._channel is not None:
            self._channel.to_bot.put(_ABORT)
            self._channel = None
        if self._thread is not None:
            self._thread.join(timeout=30)
            self._thread = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _info(self, mask, tick) -> dict:
        return {"action_mask": mask, "tick": tick, "match": self.episode}  # Not "episode": SB3 reads that key.

    def _receive(self):
        try:
            kind, payload = self._channel.to_learner.get(timeout=self.timeout)
        except queue.Empty:
            self.close()
            raise TimeoutError(say(f"서버가 {self.timeout:.0f}초 동안 응답하지 않았습니다",
                                   f"no answer from the server for {self.timeout:.0f} s")) from None
        if kind == "error":
            self._channel = None
            raise RuntimeError(say(f"경기를 진행하지 못했습니다: {payload}", f"the match failed: {payload}")) from payload
        return kind, payload

    def _play(self, bot, channel, team, replay):
        try:
            result = run_game(bot, team=team, opponent=self.opponent, heroes=self.heroes,
                              time_limit=self.time_limit, server=self.server, map_path=self.map_path,
                              replay=replay, server_log=self.server_log)
        except _Aborted:
            return
        except BaseException as e:  # Handed to the learner's thread.
            channel.to_learner.put(("error", e))
            return
        channel.to_learner.put(("end", (bot.observe(), bot.reward(), result)))


__all__ = ["MacroBot", "BurnQuarterEnv"]
