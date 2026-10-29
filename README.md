![Burn Quarter](docs/images/header.png)

# Burn Quarter bot kit (AI league season 1: commanders)

한국어: [README.ko.md](README.ko.md)

**Play the game:** [itch.io](https://jg99917.itch.io/burn-quarter) · **Game client:** [PROJECT-W](https://github.com/shin1244/project-w) · **Chat:** [Discord](https://discord.gg/ayJzfmtXJ) · **Training replays:** [burn-quarter.duckdns.org/replays](https://burn-quarter.duckdns.org/replays)

<p>
<img src="docs/images/gameplay.gif" height="260" alt="The game">
<img src="docs/images/bot-replay.gif" height="260" alt="A bot match replay">
</p>

Left: the game itself. Right: one of this kit's example bots (blue commander) against the rule bot (red), a 16-minute match shrunk to 12 seconds (big circles are heroes, squares are buildings).

[Burn Quarter](https://jg99917.itch.io/burn-quarter) is a 4v4 RTS×MOBA. On each team one **commander** runs the workers, buildings, army and minion lineup, and three **heroes** fight in the lanes. Season 1 of the AI league pits bots in the commander seat against each other.

With this kit you build a bot on your own computer and play it against the server's AI.

- A bot sends **the same 23 commands** a human commander sends and receives **the same messages** a human client gets (only what your team sees).
- The practice server plays by the real match rules and runs in **lockstep**: it advances only as far as the bot allows, so it is far faster than real time (a match takes seconds to tens of seconds).
- The Python library `burnquarter` folds the messages into the current state (`self.workers`, `self.wood`, `self.supply_left` …). It uses only the standard library.
- For learning there is a Gymnasium-shaped environment with action masks and a Stable-Baselines3 example.

## Requirements

- Python 3.9 or newer (no extra packages)
- 64-bit Windows 10/11 or 64-bit Linux (x86-64). No Go and no game client needed.

## Quick start

Download the kit zip for your system from [Releases](https://github.com/shin1244/burnquarter-botkit/releases). It holds this repository plus the practice server, the map and the official learned policies. Unzip it and, in that folder:

```bash
python play.py examples/worker_rush.py
```

```bash
python play.py examples/basic_macro.py --games 3 --team alternate
```

On Linux, use `python3` if `python` is Python 2. Output looks like this (in English unless your system language is Korean; `--lang en` forces it):

```text
game   1  BasicMacro (team 1) vs rule: loss (winner 2, BASE_DESTROYED, 11:14)  [8.1 s]
  ...
BasicMacro: 0 won, 3 lost, 0 drawn / 3 games (0% won)
```

> The examples are readable starting points and **do not beat the rule bot yet.** The rule bot goes as far as tier-2 workshop units and the siege ram from the central magic stone. Beating it is the first goal.

## Your first bot

`my_bot.py`:

```python
import burnquarter as bq
from burnquarter import BuildingType as B, UnitType as U


class MyBot(bq.Bot):
    def on_start(self):
        print("team:", self.team, "base:", self.start_location)

    def on_step(self):                      # every 0.2 s (6 ticks)
        hq = self.townhall
        if hq and hq.is_idle and len(self.workers) < 16 and self.can_train(U.WORKER):
            self.train(hq, U.WORKER)
        if self.supply_left < 3 and self.already_pending(B.SUPPLY) == 0:
            self.build_near(B.SUPPLY)        # find a free spot, send the closest worker
        self.distribute_workers()            # idle workers to the trees
        self.train_from(B.BARRACKS, U.KNIGHT)  # knights once there is a barracks
        if (self.can_build(B.BARRACKS) and not self.structures.of_type(B.BARRACKS)
                and self.already_pending(B.BARRACKS) == 0):
            self.build_near(B.BARRACKS)
        idle_army = self.army.filter(self.is_idle)
        if len(self.army) >= 10 and idle_army:   # only re-send units standing around
            self.attack_move(idle_army, *self.enemy_start_location)

    def on_end(self, result):
        print(result)
```

```bash
python play.py my_bot.py --games 5
```

## Learning bots

The bot above follows rules written by hand. To learn the decisions instead, use the Gymnasium-shaped environment `bq.BurnQuarterEnv`. It starts a practice server per match, gives an observation (a list of floats) every game second and takes an action (an int).

```python
env = bq.BurnQuarterEnv(team="alternate")
obs, info = env.reset()
done = False
while not done:
    action = my_policy(obs, info["action_mask"])   # 0 NOOP, 1 TRAIN_WORKER, … 10 ATTACK, 11 RETREAT
    obs, reward, terminated, truncated, info = env.step(action)
    done = terminated or truncated
```

The observations and actions are listed below. Chores such as spreading workers run on their own; the reward is ±1 for the result plus a shaping reward (kills, destroyed buildings). Subclass `bq.MacroBot` to change the actions, observations and reward.

```bash
python examples/learn_macro.py --episodes 30     # pure-Python REINFORCE example
python play.py examples/learn_macro.py           # play the learned policy
```

For real learning with PyTorch, use the Stable-Baselines3 example. It plays several matches at once.

```bash
pip install gymnasium stable-baselines3 sb3-contrib
python examples/sb3_ppo.py --envs 4 --steps 50000
python play.py examples/sb3_ppo.py
```

Details, and the Gymnasium environment for other libraries (`burnquarter.gym_env`), are in [docs/en/learning.md](docs/en/learning.md).

## What a bot observes

### Game state (`bq.Bot`)

Everything comes from the messages a human commander's client gets: your own side in full, the enemy only in your team's sight. Message formats: [docs/en/messages.md](docs/en/messages.md).

| What | In the library | Short description |
|---|---|---|
| Time and side | `tick`, `time`, `team`, `start_location`, `enemy_start_location` | Game clock (30 ticks a second), your team, both HQ positions |
| Resources | `wood`, `oil`, `magic_stones` | What you can spend now (minus what this step already queued) |
| Supply and tier | `supply_used`, `supply_cap`, `supply_left`, `tier` | Population and your HQ tier |
| Your units | `workers`, `army` | Type, position, health, activity (gathering, attacking …), cargo, attack, range, speed |
| Allied units | `allied_units` | Your team's heroes, minions and siege rams (played by the AI) |
| Enemy units | `enemy_units` | Enemy heroes, minions, army and workers **in your team's sight** |
| Neutral units | `neutral_units` | Jungle monsters in sight |
| Your buildings | `structures`, `townhall` | Type, position, health, construction progress, production queue, rally point |
| Enemy buildings | `enemy_structures`, `state.remembered_buildings` | Enemy buildings in sight, and where you last saw the ones now in fog |
| Map | `map`, `state.trees` | Terrain, trees and what is left of them, lanes, oil fields, fortress spots |
| Team tech | `state.team_tier`, `state.army_upgrades`, `state.knight_research` | Tier and research progress of both teams (public) |
| Team level | `state.team_level` | Both teams' hero level |
| Minions | `state.minion_lanes`, `state.minion_options`, `state.minion_upgrades` | Your lanes' wave lineup and what you can add or upgrade |
| Item crates | `item_crates` | Items your heroes bought, waiting at the base for a worker |
| Events | `state.deaths`, `errors` | Units that died in sight this step; your commands the server refused |
| Definitions | `state.train_defs`, `state.build_defs`, `state.unit_requires` … | Costs, times, sizes and requirements, sent when you connect |

### Learning observations (`bq.MacroBot`, 37 numbers)

Made only from the game state above, mostly scaled to about 0..1. Names are in `env.observation_names`.

| # | Name | Short description |
|---|---|---|
| 0 | `time` | Game time (÷ 30 min) |
| 1 | `wood` | Wood you can spend (÷ 1000) |
| 2 | `oil` | Oil you can spend (÷ 500) |
| 3 | `magic_stones` | Magic stones (÷ 100) |
| 4 | `supply_used` | Supply used (÷ 100) |
| 5 | `supply_cap` | Supply cap (÷ 100) |
| 6 | `supply_left` | Free supply (÷ 20) |
| 7 | `tier` | HQ tier − 1 |
| 8 | `tier_upgrading` | 1 while the HQ tier is upgrading |
| 9 | `workers` | Workers (÷ 30) |
| 10 | `idle_workers` | Workers with nothing to do (÷ 10) |
| 11 | `oil_workers` | Workers on oil (÷ 10) |
| 12 | `knights` | Knights (÷ 30) |
| 13 | `archers` | Archers (÷ 30) |
| 14 | `army_other` | Other army units (÷ 30) |
| 15 | `supplies` | Supply buildings (÷ 10) |
| 16 | `barracks` | Barracks (÷ 4) |
| 17 | `forges` | Forges |
| 18 | `derricks` | Oil derricks (÷ 3) |
| 19 | `pending_buildings` | Buildings under construction or ordered (÷ 5) |
| 20 | `hq_queue` | Units queued at the HQ (÷ 5) |
| 21 | `barracks_queue` | How full the barracks queues are (0..1) |
| 22 | `attack_level` | Attack research level (÷ max) |
| 23 | `hp_level` | Health research level (÷ max) |
| 24 | `researching` | 1 while forge research runs |
| 25 | `attacking` | 1 while the army is marching (after ATTACK) |
| 26 | `lane_progress` | How far along the lane the army is (0..1) |
| 27 | `hq_health` | HQ health (0..1) |
| 28 | `fortresses_left` | Your fortresses left (0..1) |
| 29 | `enemy_near_base` | Enemy units near your HQ (÷ 20) |
| 30 | `enemy_army_seen` | Enemy army units in sight (÷ 30) |
| 31 | `enemy_heroes_seen` | Enemy heroes in sight (÷ 4) |
| 32 | `enemy_buildings_seen` | Enemy buildings in sight (÷ 10) |
| 33 | `team_level` | Your team's level (÷ 20) |
| 34 | `enemy_team_level` | Enemy team's level (÷ 20) |
| 35 | `enemy_tier` | Enemy HQ tier − 1 |
| 36 | `allied_heroes` | Your heroes alive (÷ 3) |

## What a bot can do

### The 23 commander commands (`bq.Bot`)

The same commands a human commander sends, checked by the server exactly the same way. Arguments, conditions and refusal reasons: [docs/en/commands.md](docs/en/commands.md).

| # | Command | Library | Short description |
|---|---|---|---|
| 1 | `MOVE` | `move` | Walk to a point, ignoring enemies |
| 2 | `ATTACK` | `attack` | Attack one target in sight |
| 3 | `ATTACK_MOVE` | `attack_move` | Walk to a point, fighting enemies on the way |
| 4 | `STOP` | `stop` | Drop orders and guard the spot |
| 5 | `HOLD` | `hold` | Stand still and fight only what comes into range |
| 6 | `SIEGE` | `siege` | Deploy or pack up steam artillery |
| 7 | `TUNNEL` | `tunnel` | Travel through a linked tunnel |
| 8 | `GATHER` | `gather` | Gather from a tree, an oil derrick or a coal drill |
| 9 | `RETURN` | `return_cargo` | Bring cargo back to the HQ or a branch |
| 10 | `BUILD` | `build` | Send a worker to build (paid when it arrives) |
| 11 | `CONSTRUCT` | `construct` | Resume an unfinished building |
| 12 | `CANCEL_BUILD` | `cancel_build` | Cancel your construction (part of the cost back) |
| 13 | `TUNNEL_EXIT` | `tunnel_exit` | Open a tunnel's exit somewhere in sight |
| 14 | `TRAIN` | `train` | Queue a unit (paid now) |
| 15 | `CANCEL_TRAIN` | `cancel_train` | Cancel a queued unit (cost back) |
| 16 | `RALLY` | `rally` | Where new units go, or which tree new workers chop |
| 17 | `UPGRADE_TOWNHALL` | `upgrade_townhall` | Raise the HQ tier (opens tier-2 buildings and units) |
| 18 | `UPGRADE_ARMY` | `upgrade_army` | Forge research: attack or health of minions and army |
| 19 | `RESEARCH_KNIGHT_CHARGE` | `research_knight_charge` | Unlock the knights' wire charge |
| 20 | `MINION_SET` | `minion_set` | Upgrade a lane slot to a tier-2 minion |
| 21 | `MINION_ADD` | `minion_add` | Buy an extra minion slot with magic stones |
| 22 | `MINION_MOVE` | `minion_move` | Reorder a lane's minion wave |
| 23 | `DELIVER_ITEM` | `deliver_item` | Carry a hero's item crate to that hero |

Hero-only commands (skills, items, recall …) are not used in season 1: the heroes are played by the AI.

### Learning actions (`bq.MacroBot`, 12)

One action per game second, built on the library's helpers. An action that does nothing right now has mask 0 (`info["action_mask"]`).

| # | Name | Short description |
|---|---|---|
| 0 | `NOOP` | Nothing |
| 1 | `TRAIN_WORKER` | A worker at the HQ |
| 2 | `BUILD_SUPPLY` | A supply building |
| 3 | `BUILD_BARRACKS` | A barracks |
| 4 | `BUILD_FORGE` | A forge (only one) |
| 5 | `BUILD_DERRICK` | An oil derrick on a free oil field |
| 6 | `TRAIN_KNIGHT` | A knight (melee) |
| 7 | `TRAIN_ARCHER` | An archer (ranged) |
| 8 | `RESEARCH` | Forge research: the lower of attack and health |
| 9 | `UPGRADE_TIER` | HQ tier 2 |
| 10 | `ATTACK` | March the army down the lane where our heroes are |
| 11 | `RETREAT` | Bring the army back to the gather point in front of the base |

Done every second whatever the action: idle workers to trees, three workers on a derrick, item crates to heroes, rally points, extra minion slots, fighting enemies inside the base.

### Need something that is not here?

If you want an observation or action that is missing, open an [issue](https://github.com/shin1244/burnquarter-botkit/issues) or ask on [Discord](https://discord.gg/ayJzfmtXJ), and I will add it right away. The one limit is fairness: a bot gets what a human commander could see and do.

## Folders

| Path | Contents |
|---|---|
| `play.py` | Plays a bot file in several matches and prints the record (`python play.py --help`) |
| `burnquarter/` | The Python library |
| `examples/worker_rush.py` | Worker rush: the shortest bot |
| `examples/basic_macro.py` | Basic macro: gathering, supply, barracks, research, oil, HQ tier 2, lane push |
| `examples/learn_macro.py` | Learning bot: `BurnQuarterEnv` and REINFORCE (no extra packages) |
| `examples/sb3_ppo.py` | Learning bot: Stable-Baselines3 MaskablePPO, several matches at once |
| `docs/en/commands.md` | The 23 commands, their arguments and conditions |
| `docs/en/messages.md` | Messages the bot receives and the map format |
| `docs/en/practice-server.md` | Practice server flags, connection order, `STEP`, bots in other languages |
| `docs/en/learning.md` | The learning environment; `MacroBot`'s actions, observations and reward |
| `docs/` | The same documents in Korean |
| `server/` | The practice server binary (in the release zip) |
| `maps/test.json` | The match map (in the release zip; the server refuses connections if you edit it) |
| `policies/` | The official learned policies (in the release zip; `--opponent policy`, `--heroes policy`) |
| `tools/replay-viewer.html` | Replay viewer (in the release zip; in Korean) |

## The library in short

Subclass `bq.Bot` and fill in `on_step`. Commands are collected and sent together when `on_step` returns. `Units` lists have `of_type`, `filter`, `closest_to`, `closer_than`, `sorted_by_distance_to`, `ready`, `center`, `ids`.

**Helpers**: `can_train`, `can_build`, `train_from`, `build_near`, `find_placement`, `already_pending`, `distribute_workers`, `gatherers`, `exposed_trees`, `closest_tree`, `closest_dropoff`, `free_oil_fields`, `deliver_item_crates`, `is_idle`, `idle_workers`.

**One match**: `bq.run_game(MyBot(), team=1, opponent="rule", heroes="rule", time_limit=30, replay="replays/a.json")` returns `Result(outcome, winner, reason, seconds, report)`. For a server you started yourself: `bq.connect(MyBot(), "127.0.0.1", 7777)`.

`Bot.step_ticks` (default 6 ticks = 0.2 s) sets how often the bot decides. Smaller is finer but slower.

## play.py

```text
python play.py <bot.py> [--games N] [--team 1|2|alternate] [--opponent rule|policy]
               [--heroes rule|policy] [--minutes 30] [--replay-dir replays]
               [--server-log server.log] [--realtime] [--verbose] [--bot ClassName]
               [--lang ko|en]
```

- `--opponent policy`: the enemy commander is the official learned policy. `--heroes policy`: both teams' AI heroes use the learned policy.
- `--minutes`: game-time limit. After it, a draw (`TIME_LIMIT`).
- `--replay-dir`: saves a replay per match. Open `tools/replay-viewer.html` in a browser and pick the file with its [파일 열기] (Open file) button.
- `--verbose`: prints commands the server refused (`ERR`) as they happen. Refusal reasons are Korean text from the server; [docs/en/commands.md](docs/en/commands.md) translates them.
- `--lang`: output language. By default the system language (English unless it is Korean); the environment variable `BURNQUARTER_LANG=en` does the same.

## Rules worth knowing

- Resources are wood (trees, coal drills), oil (oil derricks) and magic stones (the heroes' central magic stone and jungle rewards, destroying fortresses). What workers gather counts only after they bring it back to the HQ or a branch.
- A building's cost is paid when the worker **arrives** at the site. Training and research are paid when ordered.
- Items a hero on your team buys appear as crates at the base, and the commander's workers carry them (`deliver_item_crates()`).
- Destroy the enemy HQ to win. Each lane has two fortresses, and the HQ shoots too. Fortresses and the HQ take less damage when none of your escorts (minions, army, siege ram) is close.
- For full rules see the game's guide ([itch.io](https://jg99917.itch.io/burn-quarter)) and the documents. Numbers change between versions, so read the definitions sent on connecting (`TRAIN_DEF`, `BUILD_DEF` …).

## What comes next

An online league is in preparation (bot accounts and tokens, bot-vs-bot matches, an Elo leaderboard, public replays). It will use the same commands and messages, so bots made with this kit should go up as they are. Online matches run in real time, though: the game goes on while your bot thinks. Try `--realtime` beforehand.

Questions and bug reports: [issues](https://github.com/shin1244/burnquarter-botkit/issues) or [Discord](https://discord.gg/ayJzfmtXJ)

## License

- The code and documents in this repository (`burnquarter/`, `examples/`, `docs/`, `play.py`, the READMEs) are under the [MIT License](LICENSE). The game images in `docs/images/` are not.
- The practice server binary, the map, the learned policies and the replay viewer that come in the release zips are free to use for making and training bots, but not to redistribute or reverse engineer: see [TERMS.en.md](TERMS.en.md) (the Korean [TERMS.md](TERMS.md) applies if they differ).

The version of a release zip is in its `VERSION` file.
