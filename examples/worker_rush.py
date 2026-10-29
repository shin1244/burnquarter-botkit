"""Worker rush: every worker runs at the enemy HQ from the first second.

The shortest possible bot. It shows the main loop, unit lists, TRAIN, ATTACK_MOVE and
ATTACK. It rarely wins: the HQ and the fortresses on the way shoot back.

    python play.py examples/worker_rush.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # The kit root holds burnquarter/.

import burnquarter as bq  # noqa: E402
from burnquarter import UnitType


class WorkerRush(bq.Bot):
    def on_start(self):
        print(f"team {self.team} commander, {len(self.workers)} workers")

    def on_step(self):
        # Keep the HQ making workers while there is wood and supply.
        hq = self.townhall
        if hq is not None and hq.is_idle and self.can_train(UnitType.WORKER):
            self.train(hq, UnitType.WORKER)

        # Hit the enemy HQ once it is in sight; until then walk there fighting what we meet.
        enemy_hq = self.enemy_structures.of_type(bq.BuildingType.TOWN_HALL).closest_to(self.enemy_start_location)
        for worker in self.workers:
            if enemy_hq is not None:
                if worker.activity != "ATTACK" or worker.focus != enemy_hq.id:
                    self.attack(worker, enemy_hq)
            elif self.is_idle(worker) or worker.activity == "GATHER":
                self.attack_move(worker, *self.enemy_start_location)

    def on_end(self, result):
        print("result:", result)


if __name__ == "__main__":
    print(bq.run_game(WorkerRush()))
