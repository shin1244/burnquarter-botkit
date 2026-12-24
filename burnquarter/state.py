"""Folds the server's messages (as lines, wire.py) into the current game state, like python-sc2.

The server sends a commander exactly what a human commander's client gets: only what
the team sees, plus public definitions. Nothing here adds information. Message
formats are in docs/messages.md.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .constants import (ARMY_TYPES, DROPOFF_TYPES, GATHER, IDLE, GUARD, PILOT_TYPES, GEAR_TYPES,
                        BuildingType, Resource, UnitType)
from .gamemap import GameMap


def _num(text: str) -> float:
    return float(text)


def _train_job(token: str) -> "TrainJob":
    """id:type:owner:inside — inside is 1 once the worker has walked into the building."""
    parts = token.split(":")
    return TrainJob(int(parts[0]), int(parts[1]), int(parts[2]), len(parts) < 4 or parts[3] == "1")


@dataclass
class Unit:
    id: int
    type: int
    owner: int  # Player ID; 0 for gears, siege rams and jungle monsters.
    team: int   # 1 or 2; 0 for neutral jungle monsters.
    x: float
    z: float
    hp: float = 0
    max_hp: float = 0
    activity: str = IDLE  # IDLE (standing or walking), GUARD, HOLD, GATHER, ATTACK, BUILD, DASH, STUN, CHANNEL, INSIDE
    carrying: int = 0
    carry_type: int = Resource.WOOD
    focus: int = 0        # Target of the activity: unit, building, tree, derrick or ether source ID.
    damage: float = 0
    range: float = 0
    attack_interval: float = 0
    speed: float = 0
    sight: float = 0
    armor: float = 0      # Taken off every hit (a hit always does at least 1).
    shield: float = 0
    mana: float = 0
    max_mana: float = 0
    control: int = 0      # CONTROL bit flags (stun, root, silence...).
    siege_mode: str = ""  # Heavies: MOBILE, DEPLOYING, DEPLOYED (site mode: stands still, hits harder), PACKING.
    healing: int = 0      # ASH: unit it is repairing, 0 when resting.
    seen_tick: int = 0    # Tick it came into view.
    moved_tick: int = -1  # Last tick a POS arrived (units send POS only while they move).
    activity_tick: int = -1  # Last tick the activity changed.

    @property
    def position(self) -> tuple:
        return (self.x, self.z)

    def distance_to(self, other) -> float:
        x, z = _xz(other)
        return math.hypot(self.x - x, self.z - z)

    @property
    def is_crew(self) -> bool:
        return self.type == UnitType.CREW

    @property
    def is_army(self) -> bool:
        return self.type in ARMY_TYPES

    @property
    def is_gear(self) -> bool:
        return self.type in GEAR_TYPES

    @property
    def is_pilot(self) -> bool:
        return self.type in PILOT_TYPES

    # Names before the 2026-12-21 rename.
    is_worker, is_minion, is_hero = is_crew, is_gear, is_pilot

    @property
    def health_ratio(self) -> float:
        return self.hp / self.max_hp if self.max_hp else 0


@dataclass
class TrainJob:
    id: int
    unit_type: int
    owner: int
    inside: bool = True  # False while the worker who becomes this unit is still walking in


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
class Job:
    """One job on our team's work board (JOB): a building to build, a load to haul to a build site or
    production building, or a loose pile to carry back to storage."""
    id: int
    kind: int          # 1 build, 4 haul, 5 pickup
    target: int        # building type (build), resource type (haul, pickup)
    x: float           # build: building centre;
    z: float           # haul/pickup: the pile, or the carrying worker once picked up
    worker: int        # 0: no worker yet
    building: int      # build: the placed building, 0 before it stands; haul: the production building (0: a build site)
    danger: bool = False  # its worker was just hit by an enemy (it keeps working)
    extra: int = 0     # build: materials still to arrive; haul/pickup: the load

    BUILD = 1
    HAUL = 4
    PICKUP = 5


@dataclass
class Pile:
    """One resource pile of our team (PILE): wood or oil lying on the ground. Workers drop their loads on
    the nearest 2x2 storage block with room; with no room they spill beside the nearest HQ
    (loose). Build and production costs are hauled from them (Job.HAUL); other costs come straight out."""
    id: int
    type: int      # 0 wood, 2 oil
    cx: int        # the pile covers side x side cells from (cx, cz); no building there
    cz: int
    side: int
    amount: int
    loose: bool    # outside a storage zone (spilled, or its zone was erased)
    team: int = 0  # owner team; enemy piles in sight are in state.enemy_piles (attackable with ATTACK)


@dataclass
class EtherSource:
    """An ether vent or a canister a dead worker dropped (ETHER). Both teams see all of them and
    either team's workers can take the gas with GATHER and carry it to their own HQ."""
    id: int
    kind: int       # 0 vent (never goes away), 1 dropped canister
    x: float
    z: float
    amount: int     # Gas there now.
    next_tick: int  # Tick of the announced next eruption here, 0 for none.

    VENT = 0
    CANISTER = 1

    @property
    def position(self) -> tuple:
        return (self.x, self.z)


@dataclass
class ItemCrate:
    id: int
    player: int   # The pilot player it is for.
    item: int
    carrier: int  # Worker or pilot carrying it; 0 while it waits at base.
    x: float
    z: float

    @property
    def position(self) -> tuple:
        return (self.x, self.z)


def _zone_row(cells: set, a) -> set:
    """One *_ZONE_ROW z [x count …]: replaces row z of the zone with the listed runs."""
    z = int(a[0])
    cells = {c for c in cells if c[1] != z}
    for i in range(1, len(a) - 1, 2):
        x, n = int(a[i]), int(a[i + 1])
        cells.update((x + dx, z) for dx in range(n))
    return cells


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
        # Definitions sent on connect.
        self.train_defs: dict[int, dict] = {}     # unit type -> {building, wood, oil, seconds, workers, from_worker, per_head, wood_per_crew}
        self.train_times: dict[int, dict] = {}    # unit type -> {seconds, wood, workers} if started now (TRAIN_TIME: crews cost more the more we have)
        self.build_defs: dict[int, dict] = {}     # building type -> {wood, oil, seconds}
        self.logging_zone: set[tuple] = set()     # (cx, cz) cells of our team's logging zone
        self.storage_zone: set[tuple] = set()     # (cx, cz) cells of our team's storage zone (piles go here)
        self.piles: dict[int, Pile] = {}          # our team's resource piles: id -> Pile (PILE)
        self.enemy_piles: dict[int, Pile] = {}    # enemy piles in sight right now: id -> Pile (PILE); attack them with ATTACK
        self.pile_hits: dict[int, tuple] = {}     # our pile id -> (x, z) of the last PILE_HIT (an enemy is hitting it)
        self.store_full: dict[int, int] = {}      # resource type -> building id of the last STORE_FULL
        self.jobs: dict[int, Job] = {}            # our team's work board: job id -> Job (JOB)
        self.army_rally: tuple[float, float] | None = None  # our shared army rally point (ARMY_RALLY MOVE)
        self.army_rally_pilot = 0                 # or the pilot player new army units escort (ARMY_RALLY FOLLOW), 0 for none
        self.crew_target = 0                      # the HQ keeps making crews up to this many, 0 is off (CREW_TARGET)
        self.escorts: dict[int, int] = {}         # our pilot player -> army units escorting that pilot (ESCORT)
        self.ether: dict[int, EtherSource] = {}   # ether vents and dropped canisters (ETHER)
        self.pump_staff: dict[int, tuple[int, int]] = {}  # our derricks/coal drills: id -> (wanted, working) (PUMP_STAFF)
        self.pump_staff_max = 0                   # the most workers PUMP_CREWS accepts for one pump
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
        self.item_research: dict[int, dict] = {}
        self.rammer_plate: dict[int, dict] = {}
        self.team_level: dict[int, int] = {}
        # Gear waves of this commander's team, one list of slots per lane.
        self.gear_lanes: dict[int, dict] = {}   # lane -> {revision, types}
        self.gear_wave_tick = 0
        self.gear_rules: dict = {}
        self.gear_add_cost: tuple | None = None  # (resource, amount)
        self.gear_options: dict[int, dict] = {}
        self.gear_upgrades: dict[int, dict] = {}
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

    def ether_stock(self) -> int:
        return self.stock.get(Resource.ETHER, 0)

    def tier(self, team: int | None = None) -> int:
        return self.team_tier.get(team or self.team, {}).get("tier", 1)

    def tree_position(self, tree_id: int) -> tuple:
        return self.map.tree_center(*self.tree_cells[tree_id])

    def is_dropoff(self, building: Building) -> bool:
        return building.type in DROPOFF_TYPES and building.is_ready

    # Field names before the 2026-12-21 message rename (read-only).
    knight_plate = property(lambda self: self.rammer_plate)
    minion_lanes = property(lambda self: self.gear_lanes)
    minion_wave_tick = property(lambda self: self.gear_wave_tick)
    minion_rules = property(lambda self: self.gear_rules)
    minion_add_cost = property(lambda self: self.gear_add_cost)
    minion_options = property(lambda self: self.gear_options)
    minion_upgrades = property(lambda self: self.gear_upgrades)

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
        if isinstance(target, Unit):
            if target.activity != a[1]:
                target.activity_tick = self.tick
            target.carrying = int(a[2])
            target.carry_type = int(a[5]) if len(a) > 5 else Resource.WOOD
        target.activity, target.focus = a[1], int(a[3])

    def on_HP(self, a, line):
        uid = int(a[0])
        target = self.units.get(uid) or self.buildings.get(uid)
        if target:
            target.hp, target.max_hp = _num(a[1]), _num(a[2])

    def on_STATS(self, a, line):
        u = self.units.get(int(a[0]))
        if u:
            u.damage, u.range, u.attack_interval, u.speed, u.sight = (_num(v) for v in a[1:6])
            u.armor = _num(a[6]) if len(a) > 6 else 0.0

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
            b.queue = [_train_job(job) for job in a[2:]]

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

    def on_TRAIN_DEF(self, a, line):
        workers = int(a[5])  # How many workers walk in to become the unit; 0 for HQ workers.
        self.train_defs[int(a[0])] = {"building": int(a[1]), "wood": int(a[2]), "oil": int(a[3]),
                                      "seconds": _num(a[4]), "workers": workers, "from_worker": workers > 0,
                                      "per_head": _num(a[6]) if len(a) > 6 else 0.0,
                                      "wood_per_crew": int(a[7]) if len(a) > 7 else 0}

    def on_TRAIN_TIME(self, a, line):
        self.train_times[int(a[0])] = {"seconds": _num(a[1]), "workers": int(a[2]), "wood": int(a[3])}

    def on_BUILD_DEF(self, a, line):
        self.build_defs[int(a[0])] = {"wood": int(a[1]), "oil": int(a[2]), "seconds": _num(a[3])}

    def on_LOG_ZONE_ROW(self, a, line):
        self.logging_zone = _zone_row(self.logging_zone, a)

    def on_STORE_ZONE_ROW(self, a, line):
        self.storage_zone = _zone_row(self.storage_zone, a)

    def on_PILE(self, a, line):
        pid, team, amount = int(a[0]), int(a[1]), int(a[6])
        table = self.piles if team == self.team else self.enemy_piles
        if amount <= 0:
            table.pop(pid, None)  # gone, or an enemy pile out of sight
            self.pile_hits.pop(pid, None)
            return
        table[pid] = Pile(pid, int(a[2]), int(a[3]), int(a[4]), int(a[5]), amount, a[7] == "1", team)

    def on_PILE_HIT(self, a, line):
        self.pile_hits[int(a[0])] = (_num(a[1]), _num(a[2]))

    def on_STORE_FULL(self, a, line):
        self.store_full[int(a[0])] = int(a[1])

    def on_JOB(self, a, line):
        jid, kind = int(a[0]), int(a[1])
        if kind == 0:
            self.jobs.pop(jid, None)
            return
        self.jobs[jid] = Job(jid, kind, int(a[2]), _num(a[3]), _num(a[4]), int(a[5]), int(a[6]),
                             len(a) > 7 and a[7] == "1", int(a[8]) if len(a) > 8 else 0)

    def on_ARMY_RALLY(self, a, line):
        self.army_rally = (_num(a[1]), _num(a[2])) if a[0] == "MOVE" else None
        self.army_rally_pilot = int(a[1]) if a[0] == "FOLLOW" else 0

    def on_CREW_TARGET(self, a, line):
        self.crew_target = int(a[0])

    def on_ESCORT(self, a, line):
        self.escorts[int(a[0])] = int(a[1])

    def on_PUMP_STAFF(self, a, line):
        self.pump_staff[int(a[0])] = (int(a[1]), int(a[2]))
        if len(a) > 3:
            self.pump_staff_max = int(a[3])

    def on_ETHER(self, a, line):
        source = EtherSource(int(a[0]), int(a[1]), _num(a[2]), _num(a[3]), int(a[4]), int(a[5]))
        self.ether[source.id] = source

    def on_ETHER_REMOVE(self, a, line):
        self.ether.pop(int(a[0]), None)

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

    def on_ITEM_RESEARCH(self, a, line):
        self.item_research[int(a[0])] = {"unlocked": a[1] == "1", "lab": int(a[2]), "remaining": int(a[3]),
                                         "total": int(a[4]), "wood": int(a[5]), "oil": int(a[6]),
                                         "seconds": int(a[7]), "percent": int(a[8])}

    def on_RAMMER_PLATE(self, a, line):
        self.rammer_plate[int(a[0])] = {"unlocked": a[1] == "1", "forge": int(a[2]), "remaining": int(a[3]),
                                        "total": int(a[4]), "wood": int(a[5]), "oil": int(a[6]),
                                        "seconds": int(a[7]), "hp": float(a[8]), "armor": float(a[9])}

    def on_TEAM_LEVEL(self, a, line):
        self.team_level[int(a[0])] = int(a[1])

    def on_GEAR_LANE(self, a, line):
        self.gear_lanes[int(a[0])] = {"revision": int(a[1]), "types": [int(v) for v in a[3:3 + int(a[2])]]}

    def on_GEAR_WAVE(self, a, line):
        self.gear_wave_tick = int(a[0])

    def on_GEAR_RULES(self, a, line):
        self.gear_rules = {"max_slots": int(a[0]), "wave_seconds": _num(a[1])}

    def on_GEAR_ADD_COST(self, a, line):
        self.gear_add_cost = (int(a[0]), int(a[1]))

    def on_GEAR_OPTION(self, a, line):
        self.gear_options[int(a[0])] = {"resource": int(a[1])}

    def on_GEAR_UPGRADE(self, a, line):
        cost = {int(a[i]): int(a[i + 1]) for i in range(5, len(a) - 1, 2)}
        self.gear_upgrades[int(a[0])] = {"from": int(a[1]), "tier": int(a[2]), "cost": cost}

    def on_ITEM_CRATE(self, a, line):
        crate = ItemCrate(int(a[0]), int(a[1]), int(a[2]), int(a[3]), _num(a[4]), _num(a[5]))
        self.item_crates[crate.id] = crate

    def on_ITEM_CRATE_REMOVE(self, a, line):
        self.item_crates.pop(int(a[0]), None)

    def on_AWAY(self, a, line):
        self.away[int(a[0])] = a[1] == "1"
