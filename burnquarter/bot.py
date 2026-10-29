"""Base class for a commander bot: the 23 commander commands and a few helpers.

Subclass Bot, override on_step (and optionally on_start / on_end), and call the
command methods. Commands are queued and sent together when on_step returns. The
server checks every command exactly as it checks a human's; a refused command comes
back as an error in self.errors on the next step. See docs/commands.md.
"""
from __future__ import annotations

import math

from .constants import (ARMY_TYPES, BUILD, DROPOFF_TYPES, GATHER, GUARD, IDLE, MAX_UNITS_PER_COMMAND,
                        TICK_RATE, BuildingType, UnitType)
from .gamemap import BLOCKED, ROAD, WALL
from .lang import say
from .state import Building, GameState, Units, Unit, _xz


def _ids(units) -> list:
    """Unit IDs from a unit, an ID, or an iterable of either."""
    if units is None:
        return []
    if isinstance(units, (Unit, Building, int)):
        units = [units]
    return [u if isinstance(u, int) else u.id for u in units]


def _id(thing) -> int:
    return thing if isinstance(thing, int) else thing.id


def _coord(v: float) -> str:
    v = float(v)
    if math.isnan(v) or math.isinf(v):
        raise ValueError(say(f"잘못된 좌표: {v}", f"bad coordinate: {v}"))
    return f"{v:.2f}"


class Bot:
    #: Ticks the server advances between two on_step calls (lockstep STEP size).
    #: 6 ticks = 0.2 s of game time; a human's commands are at least this coarse.
    step_ticks = 6

    def __init__(self):
        self.state: GameState | None = None
        self._commands: list[str] = []
        self.errors: list[str] = []  # Server refusals (ERR) since the previous step.
        self._ordered: dict[int, int] = {}       # unit id -> tick of our last order to it
        self._build_orders: dict[int, tuple] = {}  # worker id -> (building type, tick)
        self._crate_orders: dict[int, int] = {}  # crate id -> tick a worker was sent
        self._gather_target: dict[int, int] = {}  # worker id -> resource of our last GATHER
        self._build_spots: dict[int, tuple] = {}  # worker id -> (x, z) of its pending BUILD
        self._spent = [0, 0, 0]  # wood, oil, supply queued this step (the server's STOCK comes next tick)

    def _before_step(self):
        """Forgets build orders that started (the building exists) or failed."""
        self._spent = [0, 0, 0]
        for wid, (btype, issued) in list(self._build_orders.items()):
            w = self.state.units.get(wid)
            if w is None or w.activity == BUILD or (self.tick - issued > 15 and self.is_idle(w, grace=0)):
                del self._build_orders[wid]
            elif self.tick - issued > 60 * TICK_RATE:
                del self._build_orders[wid]

    # ── hooks ──────────────────────────────────────────────────────────────
    def on_start(self):
        """Called once at MATCH_START, before the first on_step."""

    def on_step(self):
        """Called every step_ticks ticks with the current state."""

    def on_end(self, result):
        """Called once with a Result after MATCH_END."""

    # ── state shortcuts ────────────────────────────────────────────────────
    @property
    def map(self):
        return self.state.map

    @property
    def tick(self) -> int:
        return self.state.tick

    @property
    def time(self) -> float:
        """Game time in seconds."""
        return self.state.tick / TICK_RATE

    @property
    def team(self) -> int:
        return self.state.team

    @property
    def enemy_team(self) -> int:
        return 3 - self.state.team

    @property
    def player_id(self) -> int:
        return self.state.player_id

    @property
    def wood(self) -> int:
        """Wood we can still spend: stock minus what this step queued and what walking builders will pay."""
        return self.state.wood() - self._spent[0] - self._reserved("wood")

    @property
    def oil(self) -> int:
        return self.state.oil() - self._spent[1] - self._reserved("oil")

    def _reserved(self, resource: str) -> int:
        return sum(self.building_cost(btype)[resource] for btype, _ in self._build_orders.values())

    @property
    def magic_stones(self) -> int:
        return self.state.magic_stones()

    @property
    def supply_used(self) -> int:
        return self.state.supply_used

    @property
    def supply_cap(self) -> int:
        return self.state.supply_cap

    @property
    def supply_left(self) -> int:
        return self.state.supply_cap - self.state.supply_used - self._spent[2]

    @property
    def tier(self) -> int:
        """Our team's finished HQ tier."""
        return self.state.tier()

    @property
    def units(self) -> Units:
        """Units this commander owns: workers and army."""
        return Units(u for u in self.state.units.values() if u.owner == self.state.player_id)

    @property
    def workers(self) -> Units:
        return self.units.of_type(UnitType.WORKER)

    @property
    def army(self) -> Units:
        return self.units.of_type(ARMY_TYPES)

    @property
    def allied_units(self) -> Units:
        """Our team's units we do not control: heroes, minions, siege rams."""
        return Units(u for u in self.state.units.values() if u.team == self.team and u.owner != self.player_id)

    @property
    def enemy_units(self) -> Units:
        """Enemy units in sight (heroes, minions, army, workers). Jungle monsters are neutral_units."""
        return Units(u for u in self.state.units.values() if u.team == self.enemy_team)

    @property
    def neutral_units(self) -> Units:
        return Units(u for u in self.state.units.values() if u.team == 0)

    @property
    def structures(self) -> Units:
        """Our team's buildings, finished or not."""
        return Units(b for b in self.state.buildings.values() if b.team == self.team)

    @property
    def enemy_structures(self) -> Units:
        """Enemy buildings in sight now. Ones fog hid are in state.remembered_buildings."""
        return Units(b for b in self.state.buildings.values() if b.team == self.enemy_team)

    @property
    def townhall(self) -> Building | None:
        return next(iter(self.structures.of_type(BuildingType.TOWN_HALL)), None)

    @property
    def start_location(self) -> tuple:
        return self.map.bases[self.team - 1]

    @property
    def enemy_start_location(self) -> tuple:
        return self.map.bases[self.enemy_team - 1]

    @property
    def item_crates(self) -> list:
        """Item crates our heroes bought that wait for a worker to carry them."""
        return [c for c in self.state.item_crates.values() if c.carrier == 0]

    # ── the 23 commands ────────────────────────────────────────────────────
    def send(self, line: str):
        """Queues a raw command line. Prefer the methods below."""
        self._commands.append(line)

    def _per_units(self, prefix: str, units):
        ids = _ids(units)
        for uid in ids:
            self._ordered[uid] = self.tick
            self._gather_target.pop(uid, None)
        for i in range(0, len(ids), MAX_UNITS_PER_COMMAND):
            self.send(prefix + " " + " ".join(str(v) for v in ids[i:i + MAX_UNITS_PER_COMMAND]))

    # Unit control
    def move(self, units, x: float, z: float):
        """MOVE x z id...: walk there in formation, ignoring enemies."""
        self._per_units(f"MOVE {_coord(x)} {_coord(z)}", units)

    def attack(self, units, target):
        """ATTACK targetID id...: attack one visible enemy unit or building."""
        self._per_units(f"ATTACK {_id(target)}", units)

    def attack_move(self, units, x: float, z: float):
        """ATTACK_MOVE x z id...: walk there, fighting enemies met on the way."""
        self._per_units(f"ATTACK_MOVE {_coord(x)} {_coord(z)}", units)

    def stop(self, units):
        """STOP id...: drop orders and guard the spot."""
        self._per_units("STOP", units)

    def hold(self, units):
        """HOLD id...: stand still; attack only what comes into range."""
        self._per_units("HOLD", units)

    def siege(self, units, deploy: bool = True):
        """SIEGE 1|0 id...: deploy (or pack up) steam artillery."""
        self._per_units(f"SIEGE {1 if deploy else 0}", units)

    def tunnel(self, tunnel, units):
        """TUNNEL tunnelID id...: walk into a linked tunnel and come out of its partner."""
        self._per_units(f"TUNNEL {_id(tunnel)}", units)

    # Resources
    def gather(self, resource, workers):
        """GATHER resourceID id...: a tree ID, or our finished oil derrick / coal drill."""
        self._per_units(f"GATHER {_id(resource)}", workers)
        for uid in _ids(workers):
            self._gather_target[uid] = _id(resource)

    def return_cargo(self, dropoff, workers):
        """RETURN dropoffID id...: carry what they hold to our HQ or branch (STORE)."""
        self._per_units(f"RETURN {_id(dropoff)}", workers)

    # Construction
    def build(self, building_type: int, x: float, z: float, worker):
        """BUILD type x z workerID: the worker walks there and builds (paid on arrival)."""
        self.send(f"BUILD {int(building_type)} {_coord(x)} {_coord(z)} {_id(worker)}")
        self._ordered[_id(worker)] = self.tick
        self._build_orders[_id(worker)] = (int(building_type), self.tick)
        self._build_spots[_id(worker)] = (float(x), float(z))

    def construct(self, building, worker):
        """CONSTRUCT buildingID workerID: resume an unfinished building of our team."""
        self.send(f"CONSTRUCT {_id(building)} {_id(worker)}")
        self._ordered[_id(worker)] = self.tick

    def cancel_build(self, building):
        """CANCEL_BUILD buildingID: cancel a construction we started; part of the cost comes back."""
        self.send(f"CANCEL_BUILD {_id(building)}")

    def tunnel_exit(self, tunnel, x: float, z: float):
        """TUNNEL_EXIT tunnelID x z: open the free exit of a finished tunnel in our sight."""
        self.send(f"TUNNEL_EXIT {_id(tunnel)} {_coord(x)} {_coord(z)}")

    # Production
    def train(self, building, unit_type: int):
        """TRAIN buildingID unitType: queue a unit (paid now)."""
        self.send(f"TRAIN {_id(building)} {int(unit_type)}")
        cost = self.unit_cost(unit_type)
        self._spend(cost["wood"], cost["oil"], cost["supply"])

    def _spend(self, wood: int = 0, oil: int = 0, supply: int = 0):
        self._spent = [self._spent[0] + wood, self._spent[1] + oil, self._spent[2] + supply]

    def cancel_train(self, building, job):
        """CANCEL_TRAIN buildingID jobID: cancel our queued unit (a TrainJob or its id)."""
        self.send(f"CANCEL_TRAIN {_id(building)} {_id(job)}")

    def rally(self, building, x: float | None = None, z: float | None = None, resource=None):
        """RALLY: new units walk to (x, z), gather resource, or (no arguments) stay."""
        if resource is not None:
            self.send(f"RALLY {_id(building)} GATHER {_id(resource)}")
        elif x is not None and z is not None:
            self.send(f"RALLY {_id(building)} MOVE {_coord(x)} {_coord(z)}")
        else:
            self.send(f"RALLY {_id(building)} CLEAR")

    # Research
    def upgrade_townhall(self, townhall=None):
        """UPGRADE_TOWNHALL hqID: raise the team's HQ tier."""
        townhall = townhall or self.townhall
        if townhall is not None:
            self.send(f"UPGRADE_TOWNHALL {_id(townhall)}")
            terms = self.state.team_tier.get(self.team, {})
            self._spend(terms.get("next_wood", 0), terms.get("next_oil", 0))

    def upgrade_army(self, forge, kind: str):
        """UPGRADE_ARMY forgeID ATTACK|HP: the forge researches attack or health for minions and army."""
        if kind not in ("ATTACK", "HP"):
            raise ValueError(say("kind는 ATTACK 또는 HP", "kind is ATTACK or HP"))
        self.send(f"UPGRADE_ARMY {_id(forge)} {kind}")
        terms = self.state.army_upgrades.get(self.team, {}).get(kind, {})
        self._spend(terms.get("next_wood", 0), terms.get("next_oil", 0))

    def research_knight_charge(self, lab):
        """RESEARCH_KNIGHT_CHARGE labID: unlock the knights' wire charge (once per team)."""
        self.send(f"RESEARCH_KNIGHT_CHARGE {_id(lab)}")
        terms = self.state.knight_research.get(self.team, {})
        self._spend(terms.get("wood", 0), terms.get("oil", 0))

    # Minions (revision is filled in from the latest MINION_LANE)
    def _revision(self, lane: int) -> int:
        return self.state.minion_lanes.get(lane, {}).get("revision", 0)

    def minion_set(self, lane: int, slot: int, unit_type: int):
        """MINION_SET lane revision slot type: upgrade a slot to its tier-2 minion (HQ tier 2)."""
        self.send(f"MINION_SET {lane} {self._revision(lane)} {slot} {int(unit_type)}")

    def minion_add(self, lane: int, unit_type: int):
        """MINION_ADD lane revision type: buy one more slot with magic stones."""
        self.send(f"MINION_ADD {lane} {self._revision(lane)} {int(unit_type)}")

    def minion_move(self, lane: int, from_index: int, to_index: int):
        """MINION_MOVE lane revision from to: reorder the lane's wave (free)."""
        self.send(f"MINION_MOVE {lane} {self._revision(lane)} {from_index} {to_index}")

    # Support
    def deliver_item(self, crate, workers):
        """DELIVER_ITEM crateID workerID...: the first able worker carries a hero's item crate to it."""
        self._per_units(f"DELIVER_ITEM {_id(crate)}", workers)

    # ── helpers ────────────────────────────────────────────────────────────
    def unit_cost(self, unit_type: int) -> dict:
        d = self.state.train_defs.get(int(unit_type), {})
        return {"wood": d.get("wood", 0), "oil": d.get("oil", 0), "supply": d.get("supply", 0)}

    def building_cost(self, building_type: int) -> dict:
        d = self.state.build_defs.get(int(building_type), {})
        return {"wood": d.get("wood", 0), "oil": d.get("oil", 0)}

    def can_afford(self, wood: int = 0, oil: int = 0, supply: int = 0) -> bool:
        return self.wood >= wood and self.oil >= oil and self.supply_left >= supply

    def can_train(self, unit_type: int) -> bool:
        """Enough wood, oil and supply, and the required buildings are finished."""
        if int(unit_type) not in self.state.train_defs:
            return False
        have = {b.type for b in self.structures.ready}
        return (self.can_afford(**self.unit_cost(unit_type))
                and all(t in have for t in self.state.unit_requires.get(int(unit_type), [])))

    def can_build(self, building_type: int) -> bool:
        """Enough resources, HQ tier and finished prerequisite buildings."""
        t = int(building_type)
        if t not in self.state.build_defs or self.tier < self.state.building_tiers.get(t, 1):
            return False
        have = {b.type for b in self.structures.ready}
        return self.can_afford(**self.building_cost(t)) and all(r in have for r in self.state.building_requires.get(t, []))

    def train_from(self, building_type: int, unit_type: int, max_queue: int = 1) -> bool:
        """Queues unit_type in the least busy finished building of building_type we can afford."""
        if not self.can_train(unit_type):
            return False
        candidates = [b for b in self.structures.of_type(building_type).ready if len(b.queue) < max_queue]
        if not candidates:
            return False
        b = min(candidates, key=lambda b: len(b.queue))
        self.train(b, unit_type)
        b.queue.append(None)  # Busy for the rest of this step.
        return True

    def is_idle(self, unit: Unit, grace: int = TICK_RATE) -> bool:
        """Standing with nothing to do: STATE IDLE or GUARD, no POS for a few ticks (walking units
        send POS every tick), and no order from us in the last `grace` ticks."""
        return (unit.activity in (IDLE, GUARD) and self.tick - unit.moved_tick > 2
                and self.tick - self._ordered.get(unit.id, -10**9) > grace)

    @property
    def idle_workers(self) -> Units:
        return self.workers.filter(lambda w: self.is_idle(w) and w.id not in self._build_orders)

    def _blocked_cells(self) -> set:
        """Cells trees and buildings we know about cover right now."""
        cells = set()
        size = self.map.tree_size
        for tid in self.state.trees:
            cx, cz = self.state.tree_cells[tid]
            for dz in range(size):
                for dx in range(size):
                    cells.add((cx + dx, cz + dz))
        for b in list(self.state.buildings.values()) + list(self.state.remembered_buildings.values()):
            bsize = self.state.building_size.get(b.type)
            if bsize:
                cells.update(self.map.rect_cells(b.x, b.z, bsize))
        return cells

    def placement_ok(self, building_type: int, x: float, z: float, spacing: int = 1, blocked: set | None = None) -> bool:
        """Whether the building fits at the snapped (x, z): land, no road, tree or building, and
        spacing free cells around it so units can still walk past. The server has the final say."""
        size = self.state.building_size.get(int(building_type))
        if size is None:
            return False
        blocked = self._blocked_cells() if blocked is None else blocked
        inner = set(self.map.rect_cells(x, z, size))
        for cx, cz in self.map.rect_cells(x, z, size, spacing):
            tile = self.map.tile(cx, cz)
            if (cx, cz) in blocked or tile in (BLOCKED, WALL):
                return False
            if (cx, cz) in inner and tile == ROAD:
                return False
        return True

    def find_placement(self, building_type: int, near=None, max_distance: int = 20, spacing: int = 1):
        """The closest snapped center near `near` (default: our HQ) where the building fits, or None.
        Oil derricks only stand on an oil field's center: use map.oil_fields instead."""
        size = self.state.building_size.get(int(building_type))
        if size is None:
            return None
        nx, nz = _xz(near) if near is not None else self.start_location
        blocked = self._blocked_cells()
        best = None
        for r in range(max_distance + 1):
            for dz in range(-r, r + 1):
                for dx in range(-r, r + 1):
                    if max(abs(dx), abs(dz)) != r:
                        continue
                    x, z = self.map.snap_building(nx + dx, nz + dz, size)
                    if self.placement_ok(building_type, x, z, spacing, blocked):
                        d = math.hypot(x - nx, z - nz)
                        if best is None or d < best[0]:
                            best = (d, (x, z))
            if best is not None:
                return best[1]
        return None

    def free_oil_fields(self) -> list:
        """Oil fields without a derrick we know of, closest to our base first."""
        derricks = [b for b in list(self.state.buildings.values()) + list(self.state.remembered_buildings.values())
                    if b.type == BuildingType.OIL_DERRICK]
        taken = {id(f) for f in self.map.oil_fields for b in derricks if b.distance_to(f.center) < 1}
        taken |= {id(self.map.oil_field_at(*self._build_spots[w])) for w in self._build_orders if w in self._build_spots}
        home = self.start_location
        return sorted((f for f in self.map.oil_fields if id(f) not in taken),
                      key=lambda f: _dist2(f.center, home))

    def select_build_worker(self, near) -> Unit | None:
        """A worker to send building: an idle one, else the closest one not carrying or building."""
        idle = self.idle_workers
        if idle:
            return idle.closest_to(near)
        free = self.workers.filter(lambda w: w.activity != BUILD and w.id not in self._build_orders)
        return (free.filter(lambda w: w.carrying == 0) or free).closest_to(near)

    def build_near(self, building_type: int, near=None, worker=None, max_distance: int = 20, spacing: int = 1) -> bool:
        """Finds a spot near `near`, picks a worker and sends BUILD. False if unaffordable or no spot.
        For an oil derrick pass an OilField as `near`."""
        if not self.can_build(building_type):
            return False
        if int(building_type) == BuildingType.OIL_DERRICK:
            fields = self.free_oil_fields() if near is None else [f for f in self.free_oil_fields() if f is near]
            spot = fields[0].center if fields else None
        else:
            spot = self.find_placement(building_type, near, max_distance, spacing)
        if spot is None:
            return False
        worker = worker or self.select_build_worker(spot)
        if worker is None:
            return False
        self.build(building_type, spot[0], spot[1], worker)  # Reserved until the worker starts building.
        return True

    def already_pending(self, building_type: int) -> int:
        """Our unfinished buildings of a type plus BUILD orders whose worker has not started yet."""
        t = int(building_type)
        return (len(self.structures.of_type(t).not_ready)
                + sum(1 for btype, _ in self._build_orders.values() if btype == t))

    def exposed_trees(self) -> list:
        """IDs of standing trees with at least one open side a worker can reach."""
        blocked = self._blocked_cells()
        size = self.map.tree_size
        result = []
        for tid in self.state.trees:
            cx, cz = self.state.tree_cells[tid]
            for dx, dz in [(-1, 0), (size, 0), (0, -1), (0, size), (-1, size - 1), (size, size - 1),
                           (size - 1, -1), (size - 1, size)]:
                ox, oz = cx + dx, cz + dz
                if (ox, oz) not in blocked and self.map.tile(ox, oz) not in (BLOCKED, WALL):
                    result.append(tid)
                    break
        return result

    def closest_tree(self, point, trees=None) -> int | None:
        px, pz = _xz(point)
        trees = self.exposed_trees() if trees is None else trees
        return min(trees, key=lambda t: _dist2(self.state.tree_position(t), (px, pz)), default=None)

    def gatherers(self, resource) -> Units:
        """Our workers still working the resource (tree, derrick or coal drill) we last sent them to.
        A worker walking back to it reports no focus, so this follows our GATHER orders instead."""
        rid = _id(resource)
        return self.workers.filter(lambda w: self._gather_target.get(w.id) == rid and not self.is_idle(w))

    def closest_dropoff(self, point) -> Building | None:
        return self.structures.filter(lambda b: b.type in DROPOFF_TYPES and b.is_ready).closest_to(point)

    def distribute_workers(self, workers=None, per_tree: int = 1):
        """Sends idle workers to chop the open trees closest to a dropoff (one worker fits a tree;
        the server moves extras to a nearby tree), and makes idle workers carrying something return it."""
        workers = self.idle_workers if workers is None else Units(workers)
        if not workers:
            return
        trees = self.exposed_trees()
        busy = {}
        for w in self.workers:
            tree = w.focus if w.activity == GATHER else self._gather_target.get(w.id)
            if tree in self.state.trees and not self.is_idle(w):
                busy[tree] = busy.get(tree, 0) + 1
        for w in workers:
            home = self.closest_dropoff(w)
            if w.carrying > 0 and home is not None:
                self.return_cargo(home, w)
                continue
            anchor = home.position if home is not None else w.position
            free = [t for t in trees if busy.get(t, 0) < per_tree] or trees
            tree = min(free, key=lambda t: _dist2(self.state.tree_position(t), anchor)
                       + 0.25 * _dist2(self.state.tree_position(t), w.position), default=None)
            if tree is None:
                return
            busy[tree] = busy.get(tree, 0) + 1
            self.gather(tree, w)

    def deliver_item_crates(self, retry_seconds: float = 15):
        """Sends the closest free worker to carry each waiting hero item crate."""
        for crate in self.item_crates:
            if self.tick - self._crate_orders.get(crate.id, -10**9) < retry_seconds * TICK_RATE:
                continue
            free = self.workers.filter(lambda w: w.activity != BUILD and w.id not in self._build_orders)
            worker = free.closest_to(crate.position)
            if worker is not None:
                self.deliver_item(crate, worker)
                self._crate_orders[crate.id] = self.tick


def _dist2(a, b) -> float:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2
