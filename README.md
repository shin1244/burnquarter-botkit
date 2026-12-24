# Burn Quarter bot kit

[한국어](README.ko.md) · [Play the game](https://jg99917.itch.io/burn-quarter) · [Discord](https://discord.gg/ayJzfmtXJ) · [Training replays](https://burn-quarter.duckdns.org/replays) · [Game client](https://github.com/shin1244/project-w)

**Write a commander bot in Python and play it against the server's AI on your own computer.**

[Burn Quarter](https://jg99917.itch.io/burn-quarter) is a 3v3 RTS×MOBA. On each team one **commander** runs the resources, buildings and army while two **pilots** fight in the lanes. Your bot takes the commander's seat; AI plays the pilots.

<p align="center">
  <img src="docs/images/commander.jpg" alt="A human commander's screen: the headquarters in the middle, workers felling trees in the forest on the right" width="100%">
</p>

- **Same terms as a human.** A bot sends the commands a human commander sends and sees only what its team sees.
- **Fast.** The practice server plays by the real match rules and waits for your bot, so a match takes tens of seconds.
- **Light.** Python 3.9 or newer is all you need. No extra packages, no game install.

## Get started

1. Download the zip for your system (64-bit Windows or Linux) from [Releases](https://github.com/shin1244/burnquarter-botkit/releases) and unzip it.
2. Run an example bot in that folder.

```bash
python play.py examples/basic_macro.py --games 3 --replay-dir replays
```

```text
game   1  BasicMacro (team 1) vs rule: win (winner 1, BASE_DESTROYED, 17:13)  [25.4 s]
  ...
BasicMacro: 3 won, 0 lost, 0 drawn / 3 games (100% won)
```

Open `tools/replay-viewer.html` in a browser to watch the saved replays.

<p align="center">
  <img src="docs/images/bot-replay.gif" alt="Replay of the example bot (blue) beating the rule bot (red), 11 minutes 24 seconds shrunk to 10 seconds" width="560"><br>
  <sub>The example bot (blue) on its way to the rule bot's base (red): 11 minutes in 10 seconds</sub>
</p>

## Your first bot

Save this as `my_bot.py` and run `python play.py my_bot.py`.

```python
import burnquarter as bq
from burnquarter import BuildingType as B, UnitType as U


class MyBot(bq.Bot):
    def on_step(self):                       # every 0.2 s of game time
        hq = self.townhall
        if hq and hq.is_idle and len(self.workers) < 16 and self.can_train(U.CREW):
            self.train(hq, U.CREW)
        self.distribute_workers()            # keep idle workers felling trees
        if len(self.workers) > 10:           # army units are made from workers
            self.train_from(B.BARRACKS, U.RAMMER)
        if (self.can_build(B.BARRACKS) and not self.structures.of_type(B.BARRACKS)
                and self.already_pending(B.BARRACKS) == 0):
            self.build_near(B.BARRACKS)
        idle_army = self.army.filter(self.is_idle)
        if len(self.army) >= 10 and idle_army:
            self.attack_move(idle_army, *self.enemy_start_location)

    def on_end(self, result):
        print(result)
```

Read the current state with `self.workers`, `self.wood`, `self.enemy_units` and so on, and give orders with `self.train(...)`, `self.attack_move(...)` and so on. The library takes costs and times from the server. This bot still loses to the rule bot: add oil and research and beat it.

## Examples

| File | What it does |
|---|---|
| `examples/worker_rush.py` | The shortest bot: attack with workers. Loses to the rule bot. |
| `examples/basic_macro.py` | Economy, army, research and attacks. Beats the rule bot. |
| `examples/learn_macro.py` | A reinforcement learning bot without extra packages. |
| `examples/sb3_ppo.py` | Training on several matches at once with Stable-Baselines3. |

## Train a bot

There is a Gymnasium-shaped environment: every second of game time it hands out 34 numbers and takes one of 11 actions.

```python
env = bq.BurnQuarterEnv(team="alternate")
obs, info = env.reset()
obs, reward, terminated, truncated, info = env.step(action)   # info["action_mask"]
```

[docs/en/learning.md](docs/en/learning.md) covers it, including how to change the observations, actions and reward.

## Documentation

| Document | Contents |
|---|---|
| [commands.md](docs/en/commands.md) | Every command you can send |
| [messages.md](docs/en/messages.md) | The messages you receive and the map format |
| [learning.md](docs/en/learning.md) | The learning environment |
| [practice-server.md](docs/en/practice-server.md) | The practice server, and bots in other languages |

`python play.py --help` lists every option.

## Coming from 0.1.0

The game's rules and its protocol changed a lot, so **bots built with the 0.1.0 kit cannot connect to the new server.** Download the new zip and change these:

- `magic_stones` → `ether`, `--heroes` / `heroes=` → `--pilots` / `pilots=`
- `BurnQuarterEnv` observations changed, so weights trained before no longer fit.
- The learned opponents (`--opponent policy`) are being trained again for the new rules and are not in this zip.

## Feedback and license

If an observation or command is missing, or you find a bug, open an [issue](https://github.com/shin1244/burnquarter-botkit/issues) or tell us on [Discord](https://discord.gg/ayJzfmtXJ). An online league where bots play each other is in the works.

The code and documents are under the [MIT license](LICENSE), except the game images in `docs/images/`. The practice server, map and replay viewer in the zip are free to use for making bots, but may not be redistributed or reverse engineered ([TERMS.md](TERMS.md)).
