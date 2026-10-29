"""Folds the server's line messages into the current game state, like python-sc2.

The server sends a commander exactly what a human commander's client gets: only what
the team sees, plus public definitions. Nothing here adds information. Message
formats are in docs/messages.md.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .constants import (ARMY_TYPES, DROPOFF_TYPES, GATHER, IDLE, GUARD, HERO_TYPES, MINION_TYPES,
                        BuildingType, Resource, UnitType)
from .gamemap import GameMap


def _num(text: str) -> float:
    return float(text)


@dataclass
class Unit:
    id: int
    type: int
    owner: int  # Player ID; 0 for minions, siege rams and jungle monsters.
    team: int   # 1 or 2; 0 for neutral jungle monsters.
    x: float
    z: float
    hp: float = 0
    max_hp: float = 0
    activity: str = IDLE  # IDLE (standing or walking), GUARD, HOLD, GATHER, ATTACK, BUILD, DASH, STUN, CHANNEL
    carrying: int = 0
    carry_type: int = Resource.WOOD
    focus: int = 0        # Target of the activity: unit, building, tree or derrick ID.
    damage: float = 0
    range: float = 0
    attack_interval: float = 0
    speed: float = 0
    sight: float = 0
    shield: float = 0
    mana: float = 0
    max_mana: float = 0
    control: int = 0      # CONTROL bit flags (stun, root, silence...).
    siege_mode: str = ""  # Steam artillery: MOBILE, DEPLOYING, DEPLOYED, PACKING.
    healing: int = 0      # Medic/refueler: unit it is healing, 0 when resting.
    seen_tick: int = 0    # Tick it came into view.
    moved_tick: int = -1  # Last tick a POS arrived (units send POS only while they move).

    @property
    def position(self) -> tuple:
        return (self.x, self.z)

    def distance_to(self, other) -> float:
        x, z = _xz(other)
        return math.hypot(self.x - x, self.z - z)

    @property
    def is_worker(self) -> bool:
        return self.type == UnitType.WORKER

    @property
    def is_army(self) -> bool:
        return self.type in ARMY_TYPES

    @property
    def is_minion(self) -> bool:
        return self.type in MINION_TYPES

    @property
    def is_hero(self) -> bool:
        return self.type in HERO_TYPES

    @property
    def health_ratio(self) -> float:
        return self.hp / self.max_hp if self.max_hp else 0


@dataclass
class TrainJob:
    id: int
    unit_type: int
    owner: int


@dataclass
class Building:
    id: int
    type: int
    team: int
    x: float
    z: float
    yaw: float = 0
    hp: float = 0
    max_hp: float = 0
    progress: int = 100       # Construction percent; 100 is finished.
    builder_owner: int = 0    # Who paid for the construction (CONSTRUCTION's last field).
    queue: list = field(default_factory=list)  # [TrainJob]; the first is in production.
    queue_progress: int = 0   # Percent of the first job.
    rally: tuple | None = None  # ("MOVE", x, z) or ("GATHER", x, z, resource_id)
    tunnel_partner: int = 0
    visible: bool = True      # Enemy building currently in sight.
    activity: str = IDLE
    focus: int = 0

    @property
    def position(self) -> tuple:
        return (self.x, self.z)

    def distance_to(self, other) -> float:
        x, z = _xz(other)
        return math.hypot(self.x - x, self.z - z)

    @property
    def is_ready(self) -> bool:
        return self.progress >= 100

    @property
    def is_idle(self) -> bool:
        return self.is_ready and not self.queue


@dataclass
class ItemCrate:
    id: int
    player: int   # The hero player it is for.
    item: int
    carrier: int  # Worker or hero carrying it; 0 while it waits at base.
    x: float
    z: float

    @property
    def position(self) -> tuple:
        return (self.x, self.z)


def _xz(thing) -> tuple:
    if isinstance(thing, (tuple, list)):
        return thing[0], thing[1]
    return thing.x, thing.z


class Units(list):
    """A list of units or buildings with a few filters."""

    def of_type(self, *types) -> "Units":
        wanted = set()
        for t in types:
            wanted.update(t if isinstance(t, (set, frozenset, list, tuple)) else (t,))
        return Units(u for u in self if u.type in wanted)

    def filter(self, predicate) -> "Units":
        return Units(u for u in self if predicate(u))

    @property
    def ids(self) -> list:
        return [u.id for u in self]

    @property
    def ready(self) -> "Units":
        return Units(u for u in self if getattr(u, "is_ready", True))

    @property
    def not_ready(self) -> "Units":
        return Units(u for u in self if not getattr(u, "is_ready", True))

    def closest_to(self, point):
        return min(self, key=lambda u: u.distance_to(point), default=None)

    def furthest_to(self, point):
        return max(self, key=lambda u: u.distance_to(point), default=None)

    def sorted_by_distance_to(self, point) -> "Units":
        return Units(sorted(self, key=lambda u: u.distance_to(point)))

    def closer_than(self, distance: float, point) -> "Units":
        return Units(u for u in self if u.distance_to(point) < distance)

    @property
    def center(self):
        if not self:
            return None
        return (sum(u.x for u in self) / len(self), sum(u.z for u in self) / len(self))

    @property
    def amount(self) -> int:
        return len(self)


class GameState:
    """Everything a commander knows right now. Updated line by line by handle()."""

    def __init__(self, game_map: GameMap):
        self.map = game_map
        self.tick = 0
        self.player_id = 0
        self.team = 0
        self.role = ""
        self.started = False
        self.result = None  # (winner, reason, seconds) after MATCH_END.
        self.units: dict[int, Unit] = {}
        self.buildings: dict[int, Building] = {}
        self.remembered_buildings: dict[int, Building] = {}  # Enemy buildings last seen before fog hid them.
        self.trees: dict[int, int] = {tid: game_map.tree_amount for tid in game_map.starting_trees()}
        self.tree_cells = game_map.starting_trees()
        self.stock: dict[int, int] = {}
        self.supply_used = 0
        self.supply_cap = 0
        # Definitions sent on connect.
        self.train_defs: dict[int, dict] = {}     # unit type -> {building, wood, oil, supply, seconds}
        self.build_defs: dict[int, dict] = {}     # building type -> {wood, oil, seconds, supply}
        self.unit_requires: dict[int, list] = {}  # unit type -> building types it needs
        self.building_requires: dict[int, list] = {}
        self.building_tiers: dict[int, int] = {}  # building type -> HQ tier needed
        self.unit_radius: dict[int, float] = {}
        self.building_size: dict[int, tuple] = {}
        self.unit_sight: dict[int, float] = {}
        self.building_sight: dict[int, float] = {}
        # Team technology (both teams' are public).
        self.team_tier: dict[int, dict] = {}
        self.army_upgrades: dict[int, dict] = {}
        self.knight_research: dict[int, dict] = {}
        self.team_level: dict[int, int] = {}
        # Minion lanes of this commander's team.
        self.minion_lanes: dict[int, dict] = {}   # lane -> {revision, types}
        self.minion_wave_tick = 0
        self.minion_rules: dict = {}
        self.minion_add_cost: tuple | None = None  # (resource, amount)
        self.minion_options: dict[int, dict] = {}
        self.minion_upgrades: dict[int, dict] = {}
        self.item_crates: dict[int, ItemCrate] = {}
        self.away: dict[int, bool] = {}           # Teammate seats the AI plays right now.
        # Things that happened since the bot's last step; cleared by the runner.
        self.errors: list[str] = []
        self.deaths: list[tuple] = []             # (unit id, cause)
        self.other: dict[str, list] = {}          # Last line of each keyword the library does not model.
        self._handlers = {name[3:]: getattr(self, name) for name in dir(self) if name.startswith("on_")}

    # ── convenience ──
    def wood(self) -> int:
        return self.stock.get(Resource.WOOD, 0)

    def oil(self) -> int:
        return self.stock.get(Resource.OIL, 0)

    def magic_stones(self) -> int:
        return self.stock.get(Resource.MAGIC_STONE, 0)

    def tier(self, team: int | None = None) -> int:
        return self.team_tier.get(team or self.team, {}).get("tier", 1)

    def tree_position(self, tree_id: int) -> tuple:
        return self.map.tree_center(*self.tree_cells[tree_id])

    def is_dropoff(self, building: Building) -> bool:
        return building.type in DROPOFF_TYPES and building.is_ready

    # ── messages ──
    def handle(self, line: str) -> str:
        """Applies one server line and returns its keyword."""
        parts = line.split()
        if not parts:
            return ""
        handler = self._handlers.get(parts[0])
        if handler is None:
            self.other[parts[0]] = parts[1:]
        else:
            handler(parts[1:], line)
        return parts[0]

    def on_TICK(self, a, line):
        self.tick = int(a[0])

    def on_TICK_END(self, a, line):
        pass

    def on_MATCH_START(self, a, line):
        self.started = True

    def on_MATCH_END(self, a, line):
        self.result = (int(a[0]), a[1], int(a[2]))

    def on_WELCOME(self, a, line):
        self.player_id, self.team, self.role = int(a[0]), int(a[1]), a[2]

    def on_ERR(self, a, line):
        self.errors.append(line[4:].rstrip("\n"))

    def on_TREE(self, a, line):
        tid, amount = int(a[0]), int(a[1])
        if amount > 0:
            self.trees[tid] = amount
        else:
            self.trees.pop(tid, None)

    def on_UNIT(self, a, line):
        uid = int(a[1])
        u = self.units.get(uid)
        if u is None:
            u = self.units[uid] = Unit(uid, int(a[0]), int(a[2]), int(a[5]), _num(a[3]), _num(a[4]), seen_tick=self.tick)
        else:
            u.type, u.owner, u.team, u.x, u.z = int(a[0]), int(a[2]), int(a[5]), _num(a[3]), _num(a[4])

    def on_POS(self, a, line):
        u = self.units.get(int(a[0]))
        if u:
            u.x, u.z, u.moved_tick = _num(a[1]), _num(a[2]), self.tick

    def on_STATE(self, a, line):
        uid = int(a[0])
        target = self.units.get(uid) or self.buildings.get(uid)
        if target is None:
            return
        target.activity, target.focus = a[1], int(a[3])
        if isinstance(target, Unit):
            target.carrying = int(a[2])
            target.carry_type = int(a[5]) if len(a) > 5 else Resource.WOOD

    def on_HP(self, a, line):
        uid = int(a[0])
        target = self.units.get(uid) or self.buildings.get(uid)
        if target:
            target.hp, target.max_hp = _num(a[1]), _num(a[2])

    def on_STATS(self, a, line):
        u = self.units.get(int(a[0]))
        if u:
            u.damage, u.range, u.attack_interval, u.speed, u.sight = (_num(v) for v in a[1:6])

    def on_SHIELD(self, a, line):
        u = self.units.get(int(a[0]))
        if u:
            u.shield = _num(a[1])

    def on_MANA(self, a, line):
        u = self.units.get(int(a[0]))
        if u:
            u.mana, u.max_mana = _num(a[1]), _num(a[2])

    def on_CONTROL(self, a, line):
        u = self.units.get(int(a[0]))
        if u:
            u.control = int(a[1])

    def on_SIEGE_STATE(self, a, line):
        u = self.units.get(int(a[0]))
        if u:
            u.siege_mode = a[1]

    def on_HEALING(self, a, line):
        u = self.units.get(int(a[0]))
        if u:
            u.healing = int(a[1])

    def on_HIDE(self, a, line):
        self.units.pop(int(a[0]), None)

    def on_DEATH(self, a, line):
        self.deaths.append((int(a[0]), a[1] if len(a) > 1 else ""))

    def on_REMOVE(self, a, line):
        uid = int(a[0])
        self.units.pop(uid, None)
        self.buildings.pop(uid, None)
        self.remembered_buildings.pop(uid, None)

    def on_BUILDING(self, a, line):
        bid = int(a[1])
        b = self.buildings.get(bid) or self.remembered_buildings.pop(bid, None)
        if b is None:
            b = Building(bid, int(a[0]), int(a[2]), _num(a[3]), _num(a[4]), _num(a[5]))
        else:
            b.type, b.team, b.x, b.z, b.yaw = int(a[0]), int(a[2]), _num(a[3]), _num(a[4]), _num(a[5])
        b.visible = True
        self.buildings[bid] = b

    def on_BUILDING_HIDE(self, a, line):
        b = self.buildings.pop(int(a[0]), None)
        if b:
            b.visible = False
            self.remembered_buildings[b.id] = b

    def on_BUILDING_VISION(self, a, line):
        b = self.buildings.get(int(a[0]))
        if b:
            b.visible = a[1] == "1"

    def on_CONSTRUCTION(self, a, line):
        b = self.buildings.get(int(a[0]))
        if b:
            b.progress = int(a[1])
            if len(a) > 2:
                b.builder_owner = int(a[2])

    def on_QUEUE(self, a, line):
        b = self.buildings.get(int(a[0]))
        if b:
            b.queue_progress = int(a[1])
            b.queue = [TrainJob(*(int(v) for v in job.split(":"))) for job in a[2:]]

    def on_RALLY(self, a, line):
        b = self.buildings.get(int(a[0]))
        if b:
            if a[1] == "CLEAR":
                b.rally = None
            elif a[1] == "MOVE":
                b.rally = ("MOVE", _num(a[2]), _num(a[3]))
            else:
                b.rally = ("GATHER", _num(a[2]), _num(a[3]), int(a[4]))

    def on_TUNNEL_LINK(self, a, line):
        b = self.buildings.get(int(a[0]))
        if b:
            b.tunnel_partner = int(a[1])

    def on_STOCK(self, a, line):
        self.stock[int(a[0])] = int(a[1])

    def on_SUPPLY(self, a, line):
        self.supply_used, self.supply_cap = int(a[0]), int(a[1])

    def on_TRAIN_DEF(self, a, line):
        self.train_defs[int(a[0])] = {"building": int(a[1]), "wood": int(a[2]), "oil": int(a[3]),
                                      "supply": int(a[4]), "seconds": _num(a[5])}

    def on_BUILD_DEF(self, a, line):
        self.build_defs[int(a[0])] = {"wood": int(a[1]), "oil": int(a[2]), "seconds": _num(a[3]), "supply": int(a[4])}

    def on_REQUIRES(self, a, line):
        table = self.unit_requires if a[0] == "UNIT" else self.building_requires
        table[int(a[1])] = [int(v) for v in a[2:]]

    def on_REQUIRES_TIER(self, a, line):
        if a[0] == "BUILDING":
            self.building_tiers[int(a[1])] = int(a[2])

    def on_BODY(self, a, line):
        if a[0] == "UNIT":
            self.unit_radius[int(a[1])] = _num(a[2])
        else:
            self.building_size[int(a[1])] = (_num(a[2]), _num(a[3]))

    def on_SIGHT(self, a, line):
        (self.unit_sight if a[0] == "UNIT" else self.building_sight)[int(a[1])] = _num(a[2])

    def on_TEAM_TIER(self, a, line):
        v = [int(x) for x in a]
        self.team_tier[v[0]] = {"tier": v[1], "hall": v[2], "target": v[3], "remaining": v[4], "total": v[5],
                                "next_wood": v[6], "next_oil": v[7], "next_seconds": v[8]}

    def on_ARMY_UPGRADE(self, a, line):
        v = [int(x) for x in a]
        info = {"attack": v[1], "hp": v[2], "step_percent": v[3], "max_level": v[4]}
        for i, kind in enumerate(("ATTACK", "HP")):
            r = v[5 + 7 * i: 12 + 7 * i]
            info[kind] = {"forge": r[0], "target": r[1], "remaining": r[2], "total": r[3],
                          "next_wood": r[4], "next_oil": r[5], "next_seconds": r[6]}
        self.army_upgrades[v[0]] = info

    def on_KNIGHT_RESEARCH(self, a, line):
        self.knight_research[int(a[0])] = {"unlocked": a[1] == "1", "lab": int(a[2]), "remaining": int(a[3]),
                                           "total": int(a[4]), "wood": int(a[5]), "oil": int(a[6]),
                                           "seconds": int(a[7])}

    def on_TEAM_LEVEL(self, a, line):
        self.team_level[int(a[0])] = int(a[1])

    def on_MINION_LANE(self, a, line):
        self.minion_lanes[int(a[0])] = {"revision": int(a[1]), "types": [int(v) for v in a[3:3 + int(a[2])]]}

    def on_MINION_WAVE(self, a, line):
        self.minion_wave_tick = int(a[0])

    def on_MINION_RULES(self, a, line):
        self.minion_rules = {"max_slots": int(a[0]), "wave_seconds": _num(a[1])}

    def on_MINION_ADD_COST(self, a, line):
        self.minion_add_cost = (int(a[0]), int(a[1]))

    def on_MINION_OPTION(self, a, line):
        self.minion_options[int(a[0])] = {"resource": int(a[1])}

    def on_MINION_UPGRADE(self, a, line):
        cost = {int(a[i]): int(a[i + 1]) for i in range(5, len(a) - 1, 2)}
        self.minion_upgrades[int(a[0])] = {"from": int(a[1]), "tier": int(a[2]), "cost": cost}

    def on_ITEM_CRATE(self, a, line):
        crate = ItemCrate(int(a[0]), int(a[1]), int(a[2]), int(a[3]), _num(a[4]), _num(a[5]))
        self.item_crates[crate.id] = crate

    def on_ITEM_CRATE_REMOVE(self, a, line):
        self.item_crates.pop(int(a[0]), None)

    def on_AWAY(self, a, line):
        self.away[int(a[0])] = a[1] == "1"
