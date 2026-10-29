"""Basic macro: economy, supply, two barracks, forge research, oil, HQ tier 2, then push a lane.

A readable starting point rather than a strong bot. Every step it:
  1. keeps workers busy (wood, oil, hero item crates),
  2. builds supply before it runs out, then barracks, forge, an oil derrick, HQ tier 2,
  3. trains knights and archers, researches attack/health,
  4. buys extra minion slots with magic stones,
  5. gathers the army in front of the base and pushes one lane when it is big enough.

    python play.py examples/basic_macro.py --games 3
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # The kit root holds burnquarter/.

import burnquarter as bq  # noqa: E402
from burnquarter import BuildingType as B, UnitType as U

WORKER_TARGET = 18
OIL_WORKERS = 3
ATTACK_SIZE = 20
RETREAT_SIZE = 8


class BasicMacro(bq.Bot):
    def on_start(self):
        home, enemy = self.start_location, self.enemy_start_location
        # Gather point a little in front of the HQ, towards the enemy.
        self.gather_point = (home[0] + (enemy[0] - home[0]) * 0.12, home[1])
        self.lane = self.map.lanes[0].path(self.team)  # Replaced by our heroes' lane when we attack.
        self.waypoint = 0
        self.attacking = False

    def on_step(self):
        if self.errors:
            print(f"[{self.time:6.1f}s] ERR {self.errors[-1]}")
        self.economy()
        self.build_order()
        self.production()
        self.minions()
        self.army_control()

    # 1. Workers
    def economy(self):
        hq = self.townhall
        if hq is not None and hq.is_idle and len(self.workers) < WORKER_TARGET and self.can_train(U.WORKER):
            self.train(hq, U.WORKER)
        derrick = self.structures.of_type(B.OIL_DERRICK).ready.closest_to(self.start_location)
        if derrick is not None and len(self.gatherers(derrick)) < OIL_WORKERS:
            # Take an idle worker, else one chopping wood with empty hands.
            spare = self.idle_workers or self.workers.filter(lambda w: w.activity == "GATHER" and w.carrying == 0)
            if spare:
                self.gather(derrick, spare.closest_to(derrick))
        self.distribute_workers()
        self.deliver_item_crates()

    # 2. Buildings
    def build_order(self):
        if self.supply_cap < 80 and self.supply_left < 4 + 2 * len(self.structures.of_type(B.BARRACKS)) \
                and self.already_pending(B.SUPPLY) == 0:
            self.build_near(B.SUPPLY)
        barracks = len(self.structures.of_type(B.BARRACKS)) + self.already_pending(B.BARRACKS)
        if len(self.workers) >= 10 and barracks < 2:
            self.build_near(B.BARRACKS, self.gather_point)
        elif barracks >= 1 and not self.structures.of_type(B.FORGE) and self.already_pending(B.FORGE) == 0:
            self.build_near(B.FORGE)
        if barracks >= 2 and not self.structures.of_type(B.OIL_DERRICK) and self.already_pending(B.OIL_DERRICK) == 0:
            self.build_near(B.OIL_DERRICK)  # The closest oil field nobody holds.
        tier = self.state.team_tier.get(self.team, {})
        if self.tier == 1 and not tier.get("target") and self.structures.of_type(B.OIL_DERRICK).ready \
                and self.wood >= tier.get("next_wood", 0) and self.oil >= tier.get("next_oil", 0) \
                and self.townhall is not None and self.townhall.is_idle:
            self.upgrade_townhall()

    # 3. Army production and research
    def production(self):
        for barracks in self.structures.of_type(B.BARRACKS).ready:
            if barracks.rally is None:
                self.rally(barracks, *self.gather_point)
        knights = len(self.army.of_type(U.KNIGHT))
        archers = len(self.army.of_type(U.ARCHER))
        self.train_from(B.BARRACKS, U.KNIGHT if knights <= archers else U.ARCHER)
        forge = self.structures.of_type(B.FORGE).ready.closest_to(self.start_location)
        upgrades = self.state.army_upgrades.get(self.team)
        if forge is not None and upgrades and forge.is_idle:
            busy = any(upgrades[k]["forge"] == forge.id for k in ("ATTACK", "HP"))
            kind = "ATTACK" if upgrades["attack"] <= upgrades["hp"] else "HP"
            cost = upgrades[kind]
            if not busy and cost["next_seconds"] and self.wood >= cost["next_wood"] + 150 and self.oil >= cost["next_oil"]:
                self.upgrade_army(forge, kind)

    # 4. Minions: spend magic stones on an extra slot in the lane we push.
    def minions(self):
        if self.state.minion_add_cost and self.magic_stones >= self.state.minion_add_cost[1] and self.state.minion_options:
            lane = self.map.lanes.index(self.map.lanes[0])
            self.minion_add(lane, min(self.state.minion_options))

    # 5. Army: defend the base first, else gather, push along the lane's waypoints,
    #    and fall back when too few are left.
    def army_control(self):
        army = self.army
        intruders = self.enemy_units.filter(lambda e: not e.is_worker and e.distance_to(self.start_location) < 28)
        if intruders and army:
            target = intruders.closest_to(self.start_location)
            self.attacking = False
            busy = army.filter(lambda u: u.activity == "ATTACK" and u.distance_to(target) < 15)
            self.attack_move(army.filter(lambda u: u not in busy), target.x, target.z)
            return
        if self.attacking and len(army) <= RETREAT_SIZE:
            self.attacking = False
            self.move(army, *self.gather_point)
        elif not self.attacking and len(army) >= ATTACK_SIZE:
            self.attacking, self.waypoint = True, 0
            self.lane = self.hero_lane()
        if not self.attacking:
            stray = army.filter(lambda u: u.distance_to(self.gather_point) > 8 and self.is_idle(u))
            if stray:
                self.attack_move(stray, *self.gather_point)
            return
        target = self.lane[self.waypoint] if self.waypoint < len(self.lane) else self.enemy_start_location
        center = army.center
        if center and self.waypoint < len(self.lane) and bq.Units(army).closer_than(7, target).amount >= len(army) // 2:
            self.waypoint += 1
        idle = army.filter(lambda u: self.is_idle(u, grace=60))
        if idle:
            self.attack_move(idle, *target)

    def hero_lane(self) -> list:
        """Waypoints of the lane our AI heroes are closest to, so the army fights beside them."""
        heroes = self.allied_units.filter(lambda u: u.is_hero)
        if not heroes:
            return self.map.lanes[0].path(self.team)
        center = heroes.center
        lane = min(self.map.lanes, key=lambda l: min((p[0] - center[0]) ** 2 + (p[1] - center[1]) ** 2 for p in l.points))
        return lane.path(self.team)

    def on_end(self, result):
        print("result:", result)


if __name__ == "__main__":
    print(bq.run_game(BasicMacro()))
