"""Base class for a commander bot: every commander command and a few helpers.

Subclass Bot, override on_step (and optionally on_start / on_end), and call the
command methods. Commands are queued and sent together when on_step returns. The
server checks every command exactly as it checks a human's; a refused command comes
back as an error in self.errors on the next step. See docs/commands.md.
"""
from __future__ import annotations

import math

from .constants import (ARMY_TYPES, BUILD, DROPOFF_TYPES, GATHER, GUARD, IDLE, MAX_UNITS_PER_COMMAND, PUMP_TYPES,
                        TICK_RATE, BuildingType, UnitType)
from .gamemap import BLOCKED, ROAD, WALL
from .lang import say
from .state import Building, GameState, Job, TrainJob, Units, Unit, _xz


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
        self._sent_builds: list[tuple] = []  # (building type, x, z) BUILDs sent this step; JOB lines come next tick
        self._crate_orders: dict[int, int] = {}  # crate id -> tick a worker was sent
        self._gather_target: dict[int, int] = {}  # worker id -> resource of our last GATHER
        self._sent_trains: list[tuple] = []  # (building, placeholder TrainJob) TRAINs sent this step; QUEUE lines come next tick
        self._zone_tick = -10**9  # tick distribute_workers last grew the gathering zone
        self._spent = [0, 0, 0, 0]  # wood, oil, workers and ether this step already used (the server's STOCK comes next tick)

    def _before_step(self):
        """Forgets what the previous step sent: the server's STOCK, QUEUE and JOB lines have arrived since."""
        self._spent = [0, 0, 0, 0]
        self._sent_builds = []
        for building, job in self._sent_trains:  # Still there only when the server refused the TRAIN.
            building.queue = [j for j in building.queue if j is not job]
        self._sent_trains = []
        for w in self.workers:
            self._follow_gatherer(w)

    def _follow_gatherer(self, w):
        """Forgets a direct GATHER once the worker is done with it (it went idle, or left a derrick or an
        empty ether vent for the trees). A tree feller moves on to other trees under the same order."""
        target = self._gather_target.get(w.id)
        if target is None:
            return
        if self.is_idle(w, grace=3 * TICK_RATE):
            del self._gather_target[w.id]
        elif w.activity == GATHER and w.focus != target and self.tick - self._ordered.get(w.id, 0) > TICK_RATE:
            if target in self.state.ether or target in self.state.buildings:
                del self._gather_target[w.id]
            else:
                self._gather_target[w.id] = w.focus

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
        """Wood we can still spend: stock minus what this step already ordered (construction pays when ordered)."""
        return self.state.wood() - self._spent[0]

    @property
    def oil(self) -> int:
        return self.state.oil() - self._spent[1]

    @property
    def jobs(self) -> list:
        """Our team's work board (state.jobs): construction, hauling and pickups, waiting for a worker or being done."""
        return list(self.state.jobs.values())

    def _job_workers(self) -> set:
        return {j.worker for j in self.state.jobs.values() if j.worker}

    @property
    def ether(self) -> int:
        """Ether pays for extra gear slots (gear_add). Workers fetch it from the vents (gather_ether)."""
        return self.state.ether_stock() - self._spent[3]

    @property
    def free_workers(self) -> int:
        """Workers the server could still send into a production building: idle or gathering,
        minus those already walking in for one of our queued units. Army units are made from them."""
        able = sum(1 for w in self.workers if w.activity in (IDLE, GUARD)
                   or w.activity == GATHER and w.id not in self._gather_target)
        walking = sum(1 for b in self.structures for job in b.queue
                      if job.owner == self.state.player_id and not job.inside)
        return able - walking - self._spent[2]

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
        return self.units.of_type(UnitType.CREW)

    @property
    def army(self) -> Units:
        return self.units.of_type(ARMY_TYPES)

    @property
    def allied_units(self) -> Units:
        """Our team's units we do not control: pilots, gears, siege rams."""
        return Units(u for u in self.state.units.values() if u.team == self.team and u.owner != self.player_id)

    @property
    def pilots(self) -> Units:
        """Our team's living pilots, played by teammates (AI in practice matches)."""
        return self.allied_units.filter(lambda u: u.is_pilot)

    @property
    def enemy_units(self) -> Units:
        """Enemy units in sight (pilots, gears, army, workers). Jungle monsters are neutral_units."""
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
        """Item crates our pilots bought that wait for a worker to carry them."""
        return [c for c in self.state.item_crates.values() if c.carrier == 0]

    # ── the commands ───────────────────────────────────────────────────────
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
        """SIEGE 1|0 id...: switch heavies to site mode (stand still, hit harder or farther) or back."""
        self._per_units(f"SIEGE {1 if deploy else 0}", units)

    def tunnel(self, tunnel, units):
        """TUNNEL tunnelID id...: walk into a linked tunnel and come out of its partner."""
        self._per_units(f"TUNNEL {_id(tunnel)}", units)

    def follow(self, pilot, units):
        """FOLLOW pilotUnitID id...: army units escort one of our pilots and fight what the pilot fights,
        until they get another order."""
        self._per_units(f"FOLLOW {_id(pilot)}", units)

    def signal(self, kind: str, x: float, z: float, target=None):
        """SIGNAL ATTACK|DANGER|GOING x z [targetID]: a ping only our team sees."""
        self.send(f"SIGNAL {kind} {_coord(x)} {_coord(z)}" + ("" if target is None else f" {_id(target)}"))

    # Resources
    def gather(self, resource, workers):
        """GATHER resourceID id...: a tree in our gathering zone, our finished oil derrick or coal
        drill, or an ether source (state.ether)."""
        self._per_units(f"GATHER {_id(resource)}", workers)
        for uid in _ids(workers):
            self._gather_target[uid] = _id(resource)

    def return_cargo(self, dropoff, workers):
        """RETURN dropoffID id...: drop what they hold now, on storage (beside our HQ when storage is full)."""
        self._per_units(f"RETURN {_id(dropoff)}", workers)

    # Construction
    def build(self, building_type: int, x: float, z: float, worker=None):
        """BUILD type x z [workerID]: pays now and puts the building on our work board. Without a worker
        the server sends the closest available one; with one, that worker takes it."""
        suffix = "" if worker is None else f" {_id(worker)}"
        self.send(f"BUILD {int(building_type)} {_coord(x)} {_coord(z)}{suffix}")
        if worker is not None:
            self._ordered[_id(worker)] = self.tick
        cost = self.building_cost(building_type)
        self._spend(cost["wood"], cost["oil"])
        self._sent_builds.append((int(building_type), float(x), float(z)))

    def construct(self, building, worker):
        """CONSTRUCT buildingID workerID: resume an unfinished building of our team."""
        self.send(f"CONSTRUCT {_id(building)} {_id(worker)}")
        self._ordered[_id(worker)] = self.tick

    def cancel_build(self, building):
        """CANCEL_BUILD buildingID: cancel a construction we started; part of the cost comes back."""
        self.send(f"CANCEL_BUILD {_id(building)}")

    def cancel_job(self, job):
        """JOB_CANCEL jobID: cancel one of our work-board jobs. Before the building stands the whole
        cost comes back; a placed building is cancelled like CANCEL_BUILD."""
        self.send(f"JOB_CANCEL {_id(job)}")

    def pump_crews(self, building, count: int):
        """PUMP_CREWS buildingID count: how many workers our oil derrick or coal drill keeps, 0 to
        state.pump_staff_max. The work board sends idle (then felling) workers and releases the extra ones."""
        self.send(f"PUMP_CREWS {_id(building)} {int(count)}")

    def pump_staff(self, building) -> tuple[int, int]:
        """(wanted, working) workers at our derrick or coal drill, as the server last said (PUMP_STAFF)."""
        return self.state.pump_staff.get(_id(building), (0, 0))

    def tunnel_exit(self, tunnel, x: float, z: float):
        """TUNNEL_EXIT tunnelID x z: open the free exit of a finished tunnel in our sight."""
        self.send(f"TUNNEL_EXIT {_id(tunnel)} {_coord(x)} {_coord(z)}")

    # Production
    def train(self, building, unit_type: int):
        """TRAIN buildingID unitType: queue a unit (paid now)."""
        cost = self.unit_cost(unit_type)
        self.send(f"TRAIN {_id(building)} {int(unit_type)}")
        self._spend(cost["wood"], cost["oil"], cost["workers"])
        building = self.state.buildings.get(_id(building))
        if building is not None:  # Busy for the rest of this step.
            job = TrainJob(0, int(unit_type), self.player_id)
            building.queue = building.queue + [job]
            self._sent_trains.append((building, job))

    def set_crew_target(self, count: int):
        """CREW_TARGET count: our HQ keeps making crews by itself until we have this many (0 turns it off)."""
        self.send(f"CREW_TARGET {int(count)}")

    def _spend(self, wood: int = 0, oil: int = 0, workers: int = 0, ether: int = 0):
        self._spent = [spent + v for spent, v in zip(self._spent, (wood, oil, workers, ether))]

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

    def army_rally(self, x: float | None = None, z: float | None = None, pilot=None):
        """ARMY_RALLY: the shared rally of army buildings without their own RALLY. With pilot (one of
        our pilots or a pilot player ID) new units escort that pilot; no arguments clears the rally."""
        if pilot is not None:
            self.send(f"ARMY_RALLY FOLLOW {pilot.owner if isinstance(pilot, Unit) else int(pilot)}")
        elif x is not None and z is not None:
            self.send(f"ARMY_RALLY MOVE {_coord(x)} {_coord(z)}")
        else:
            self.send("ARMY_RALLY CLEAR")

    # Research
    def upgrade_townhall(self, townhall=None):
        """UPGRADE_TOWNHALL hqID: raise the team's HQ tier."""
        townhall = townhall or self.townhall
        if townhall is not None:
            self.send(f"UPGRADE_TOWNHALL {_id(townhall)}")
            terms = self.state.team_tier.get(self.team, {})
            self._spend(terms.get("next_wood", 0), terms.get("next_oil", 0))

    def upgrade_army(self, forge, kind: str):
        """UPGRADE_ARMY forgeID ATTACK|HP: the forge researches attack or health for gears and army."""
        if kind not in ("ATTACK", "HP"):
            raise ValueError(say("kind는 ATTACK 또는 HP", "kind is ATTACK or HP"))
        self.send(f"UPGRADE_ARMY {_id(forge)} {kind}")
        terms = self.state.army_upgrades.get(self.team, {}).get(kind, {})
        self._spend(terms.get("next_wood", 0), terms.get("next_oil", 0))

    def research_item_discount(self, lab):
        """RESEARCH_ITEM_DISCOUNT labID: make the team's pilot items cheaper (once per team)."""
        self.send(f"RESEARCH_ITEM_DISCOUNT {_id(lab)}")
        terms = self.state.item_research.get(self.team, {})
        self._spend(terms.get("wood", 0), terms.get("oil", 0))

    def research_rammer_plate(self, forge):
        """RESEARCH_RAMMER_PLATE forgeID: more health and armor for the team's Rammers (once per team)."""
        self.send(f"RESEARCH_RAMMER_PLATE {_id(forge)}")
        terms = self.state.rammer_plate.get(self.team, {})
        self._spend(terms.get("wood", 0), terms.get("oil", 0))

    # Gears (revision is filled in from the latest GEAR_LANE)
    def _revision(self, lane: int) -> int:
        return self.state.gear_lanes.get(lane, {}).get("revision", 0)

    def gear_set(self, lane: int, slot: int, unit_type: int):
        """GEAR_SET lane revision slot type: upgrade a melee slot to a tier-2 gear (HQ tier 2)."""
        self.send(f"GEAR_SET {lane} {self._revision(lane)} {slot} {int(unit_type)}")

    def gear_add(self, lane: int, unit_type: int):
        """GEAR_ADD lane revision type: buy one more slot in every wave of the lane, with ether."""
        self.send(f"GEAR_ADD {lane} {self._revision(lane)} {int(unit_type)}")
        if self.state.gear_add_cost:
            self._spend(ether=self.state.gear_add_cost[1])

    def can_add_gear(self, lane: int) -> bool:
        """Enough ether for one more slot and the lane is not full."""
        slots = self.state.gear_lanes.get(lane, {}).get("types")
        return (slots is not None and bool(self.state.gear_add_cost) and self.ether >= self.state.gear_add_cost[1]
                and len(slots) < self.state.gear_rules.get("max_slots", 0))

    def gear_move(self, lane: int, from_index: int, to_index: int):
        """GEAR_MOVE lane revision from to: reorder the lane's wave (free)."""
        self.send(f"GEAR_MOVE {lane} {self._revision(lane)} {from_index} {to_index}")

    # Method names before the 2026-12-21 message rename.
    pump_workers, research_knight_plate = pump_crews, research_rammer_plate
    minion_set, minion_add, minion_move = gear_set, gear_add, gear_move

    # Support
    def deliver_item(self, crate, workers):
        """DELIVER_ITEM crateID workerID...: the first able worker carries a pilot's item crate to that pilot."""
        self._per_units(f"DELIVER_ITEM {_id(crate)}", workers)

    def gather_idle(self):
        """GATHER_IDLE: every idle worker of ours fells the nearest free tree in our gathering zone. Idle
        workers do that on their own a few seconds after a direct order ends; this sends them right away.
        The server refuses it when nobody is idle or no zone tree is free."""
        self.send("GATHER_IDLE")
        for w in self.idle_workers:
            self._gather_target.pop(w.id, None)  # Default felling, not a direct GATHER.

    def is_road(self, cx: int, cz: int) -> bool:
        """A map road (R): walkable, but nothing can be built on it."""
        return self.map.tile(cx, cz) == ROAD

    def set_logging_zone(self, x0: int, z0: int, x1: int, z1: int, add: bool = True):
        """LOG_ZONE 1|0 x0 z0 x1 z1: adds (or clears) the cell rectangle with both corners to our
        gathering zone. Workers fell only trees in the zone, one worker a tree, and idle workers go there
        on their own. A match starts with no gathering zone."""
        self.send(f"LOG_ZONE {1 if add else 0} {int(x0)} {int(z0)} {int(x1)} {int(z1)}")

    def set_storage_zone(self, x0: int, z0: int, x1: int, z1: int, add: bool = True):
        """STORE_ZONE 1|0 x0 z0 x1 z1: adds (or clears) cells of our storage zone, where workers drop
        wood and oil as piles. Any cell but a tree or terrain takes it (map roads and building cells
        too; piles go only where no building stands); other cells keep their zone. A match starts with a
        small storage circle around each town hall. Erasing a zone under a pile leaves the pile loose."""
        self.send(f"STORE_ZONE {1 if add else 0} {int(x0)} {int(z0)} {int(x1)} {int(z1)}")

    def in_logging_zone(self, tree_id: int) -> bool:
        """Whether a tree has a cell in our gathering zone."""
        cx, cz = self.state.tree_cells[tree_id]
        size = self.map.tree_size
        zoned = self.state.logging_zone
        return any((cx + dx, cz + dz) in zoned for dz in range(size) for dx in range(size))

    def zone_tree(self, tree_id: int, margin: int = 4):
        """Adds the tree and margin cells around it to our gathering zone."""
        cx, cz = self.state.tree_cells[tree_id]
        size = self.map.tree_size
        self.set_logging_zone(cx - margin, cz - margin, cx + size - 1 + margin, cz + size - 1 + margin)

    # ── helpers ────────────────────────────────────────────────────────────
    def unit_cost(self, unit_type: int) -> dict:
        """What TRAIN would cost now. Each crew costs more wood the more crews we have or queued."""
        t = int(unit_type)
        d = self.state.train_defs.get(t, {})
        wood = d.get("wood", 0)
        if d.get("wood_per_crew"):
            sent = sum(1 for _, job in self._sent_trains if job.unit_type == UnitType.CREW)
            now = self.state.train_times.get(t, {}).get("wood")
            if now is None:  # Before the first TRAIN_TIME.
                queued = sum(1 for b in self.structures for job in b.queue
                             if job.owner == self.player_id and job.unit_type == UnitType.CREW)
                now, sent = wood + d["wood_per_crew"] * (len(self.workers) + queued), 0
            wood = now + d["wood_per_crew"] * sent
        return {"wood": wood, "oil": d.get("oil", 0), "workers": d.get("workers", 0)}

    def building_cost(self, building_type: int) -> dict:
        d = self.state.build_defs.get(int(building_type), {})
        return {"wood": d.get("wood", 0), "oil": d.get("oil", 0)}

    def can_afford(self, wood: int = 0, oil: int = 0, workers: int = 0) -> bool:
        return self.wood >= wood and self.oil >= oil and (workers == 0 or self.free_workers >= workers)

    def can_train(self, unit_type: int) -> bool:
        """Enough wood and oil, a free worker for army units, and the required buildings are finished."""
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
        self.train(min(candidates, key=lambda b: len(b.queue)), unit_type)
        return True

    def is_idle(self, unit: Unit, grace: int = TICK_RATE) -> bool:
        """Standing with nothing to do: STATE IDLE or GUARD, no POS for a few ticks (walking units
        send POS every tick), and no order from us in the last `grace` ticks."""
        return (unit.activity in (IDLE, GUARD) and self._still_ticks(unit) > 2
                and self.tick - self._ordered.get(unit.id, -10**9) > grace)

    def _still_ticks(self, unit: Unit) -> int:
        """Ticks since the unit moved, changed its activity or came into view."""
        return self.tick - max(unit.moved_tick, unit.activity_tick, unit.seen_tick)

    @property
    def idle_workers(self) -> Units:
        busy = self._job_workers()
        return self.workers.filter(lambda w: self.is_idle(w) and w.id not in busy)

    def _blocked_cells(self) -> set:
        """Cells that trees, buildings we know about and sites on our work board cover."""
        cells = set()
        size = self.map.tree_size
        for tid in self.state.trees:
            cx, cz = self.state.tree_cells[tid]
            for dz in range(size):
                for dx in range(size):
                    cells.add((cx + dx, cz + dz))
        taken = [(b.type, b.x, b.z) for b in self.state.buildings.values()]
        taken += [(b.type, b.x, b.z) for b in self.state.remembered_buildings.values()]
        taken += [(j.target, j.x, j.z) for j in self.jobs if j.kind == Job.BUILD and j.building == 0]
        for building_type, x, z in taken + self._sent_builds:
            bsize = self.state.building_size.get(building_type)
            if bsize:
                cells.update(self.map.rect_cells(x, z, bsize))
        return cells

    def _pile_cells(self) -> set:
        """Cells under resource piles: units walk over them, but no building goes there."""
        piles = list(self.state.piles.values()) + list(self.state.enemy_piles.values())
        return {(p.cx + dx, p.cz + dz) for p in piles for dz in range(p.side) for dx in range(p.side)}

    def placement_ok(self, building_type: int, x: float, z: float, spacing: int = 1, blocked: set | None = None) -> bool:
        """Whether the building fits at the snapped (x, z): land, no road, tree, building or resource
        pile, and spacing free cells around it so units can still walk past. The server has the final say."""
        size = self.state.building_size.get(int(building_type))
        if size is None:
            return False
        blocked = self._blocked_cells() if blocked is None else blocked
        inner = set(self.map.rect_cells(x, z, size))
        if not inner.isdisjoint(self._pile_cells()):
            return False
        for cx, cz in self.map.rect_cells(x, z, size, spacing):
            tile = self.map.tile(cx, cz)
            if (cx, cz) in blocked or tile in (BLOCKED, WALL):
                return False
            if (cx, cz) in inner and tile == ROAD:
                return False
        return True

    def find_placement(self, building_type: int, near=None, max_distance: int = 20, spacing: int = 1):
        """The closest snapped center near `near` (default: our HQ) where the building fits, or None.
        Stays off our storage zone, which would lose the room the building covers.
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
                    if (self.placement_ok(building_type, x, z, spacing, blocked)
                            and self.state.storage_zone.isdisjoint(self.map.rect_cells(x, z, size))):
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
        spots = [(j.x, j.z) for j in self.jobs if j.kind == Job.BUILD and j.building == 0]
        spots += [(x, z) for _, x, z in self._sent_builds]
        taken |= {id(self.map.oil_field_at(x, z)) for x, z in spots}
        home = self.start_location
        return sorted((f for f in self.map.oil_fields if id(f) not in taken),
                      key=lambda f: _dist2(f.center, home))

    def select_build_worker(self, near) -> Unit | None:
        """A worker to send building: an idle one, else the closest one not carrying or building."""
        idle = self.idle_workers
        if idle:
            return idle.closest_to(near)
        busy = self._job_workers()
        free = self.workers.filter(lambda w: w.activity != BUILD and w.id not in busy)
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
        if not self.workers:
            return False
        self.build(building_type, spot[0], spot[1], worker)  # Without a worker the server picks the closest.
        return True

    def already_pending(self, building_type: int) -> int:
        """Our unfinished buildings of a type plus build jobs not placed yet (and BUILDs sent this step)."""
        t = int(building_type)
        return (len(self.structures.of_type(t).not_ready)
                + sum(1 for j in self.jobs if j.kind == Job.BUILD and j.building == 0 and j.target == t)
                + sum(1 for btype, _, _ in self._sent_builds if btype == t))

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

    #: A worker doing nothing for this long makes distribute_workers grow the gathering zone.
    IDLE_SECONDS = 4

    def distribute_workers(self, workers=None):
        """Keeps every worker busy felling. The server already sends idle workers to free trees in our
        gathering zone, one worker a tree, so without `workers` this only keeps enough reachable trees in
        the zone: it zones the open tree nearest our HQ when there are too few or a worker stays idle. With
        `workers` it orders each one (GATHER) to its own zone tree; construction and production leave
        directly ordered workers alone."""
        if workers is None:
            self._grow_gathering_zone()
            return
        workers = Units(workers)
        if not workers:
            return
        busy = {self._gather_target.get(w.id) for w in self.workers if not self.is_idle(w)}
        busy |= {w.focus for w in self.workers if w.activity == GATHER}
        free = [t for t in self.exposed_trees() if self.in_logging_zone(t) and t not in busy]
        for w in workers:
            home = self.closest_dropoff(w)
            anchor = home.position if home is not None else w.position
            tree = min(free, key=lambda t: _dist2(self.state.tree_position(t), anchor)
                       + 0.25 * _dist2(self.state.tree_position(t), w.position), default=None)
            if tree is None:
                self._grow_gathering_zone()  # The server sends the rest there on its own.
                return
            free.remove(tree)
            self.gather(tree, w)

    def _grow_gathering_zone(self):
        """Zones the nearest open tree when the zone has fewer open trees than fellers, or a worker
        stays idle (the trees in the zone may be out of reach)."""
        since = self.tick - self._zone_tick
        if since < TICK_RATE:
            return
        pumps = self.structures.of_type(PUMP_TYPES)
        busy = self._job_workers()
        # Workers taking turns at a derrick look idle too.
        fellers = self.workers.filter(lambda w: w.id not in busy and w.id not in self._gather_target
                                      and not any(w.distance_to(p) < 5 for p in pumps))
        wait = self.IDLE_SECONDS * TICK_RATE
        idle = since >= wait and any(self.is_idle(w, wait) and self._still_ticks(w) > wait for w in fellers)
        trees = self.exposed_trees()
        outside = [t for t in trees if not self.in_logging_zone(t)]
        if not idle and len(trees) - len(outside) >= len(fellers):
            return
        tree = self.closest_tree(self.start_location, outside)
        if tree is not None:
            self.zone_tree(tree)
            self._zone_tick = self.tick

    def gather_ether(self, max_workers: int = 4) -> bool:
        """Sends free workers, up to max_workers at a time, to the ether source with gas closest to our
        HQ. A canister takes one trip to the HQ, so far vents cost working time and may need guarding."""
        going = self.workers.filter(lambda w: self._gather_target.get(w.id) in self.state.ether)
        sources = [e for e in self.state.ether.values() if e.amount > 0]
        if not sources or len(going) >= max_workers:
            return False
        source = min(sources, key=lambda e: _dist2(e.position, self.start_location))
        busy = self._job_workers() | set(self._gather_target)
        free = self.workers.filter(lambda w: w.id not in busy and w.carrying == 0 and w.activity != BUILD)
        chosen = free.sorted_by_distance_to(source)[:max_workers - len(going)]
        if chosen:
            self.gather(source, chosen)
        return bool(chosen)

    def deliver_item_crates(self, retry_seconds: float = 15):
        """Sends the closest free worker to carry each waiting pilot item crate."""
        for crate in self.item_crates:
            if self.tick - self._crate_orders.get(crate.id, -10**9) < retry_seconds * TICK_RATE:
                continue
            busy = self._job_workers()
            free = self.workers.filter(lambda w: w.activity != BUILD and w.id not in busy)
            worker = free.closest_to(crate.position)
            if worker is not None:
                self.deliver_item(crate, worker)
                self._crate_orders[crate.id] = self.tick


def _dist2(a, b) -> float:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2
