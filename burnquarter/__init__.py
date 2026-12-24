"""Burn Quarter commander bot kit: connect to a practice server, read the game state, send commands.

    import burnquarter as bq

    class MyBot(bq.Bot):
        def on_step(self):
            self.distribute_workers()

    print(bq.run_game(MyBot()))
"""
from .bot import Bot
from .constants import BuildingType, Resource, UnitType, TICK_RATE
from .env import BurnQuarterEnv, MacroBot
from .gamemap import GameMap
from .runner import Result, connect, run_game
from .state import Building, EtherSource, GameState, ItemCrate, TrainJob, Unit, Units

__version__ = "0.2.0"
__all__ = ["Bot", "BuildingType", "Resource", "UnitType", "TICK_RATE", "BurnQuarterEnv", "MacroBot", "GameMap",
           "Result", "connect", "run_game", "Building", "EtherSource", "GameState", "ItemCrate", "TrainJob", "Unit", "Units"]
