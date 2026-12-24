# Learning bots

There are two ways to make a bot.

- **Rule bot**: subclass `bq.Bot` and write the rules in `on_step` yourself (`examples/basic_macro.py`).
- **Learning bot**: leave the decisions to learning code. `BurnQuarterEnv` and `MacroBot` on this page are the frame for that.

The two mix. Leave chores with an obvious answer, such as spreading workers, to rules, and learn only when to attack or what to train. That is how `MacroBot` works.

## The environment `BurnQuarterEnv`

An environment shaped like Gymnasium's, with no extra packages (observations are lists of floats, actions ints).

```python
import burnquarter as bq

env = bq.BurnQuarterEnv(team="alternate", opponent="rule", time_limit=20)
obs, info = env.reset()                  # starts a practice server and plays up to the first decision
done = False
while not done:
    action = my_policy(obs, info["action_mask"])
    obs, reward, terminated, truncated, info = env.step(action)
    done = terminated or truncated
print(info["result"])                    # win (winner 1, BASE_DESTROYED, 14:02)
env.close()
```

- `reset()` starts a new practice server for every match, ending one still running. The server has no seed option, so the `seed` argument is ignored and every match differs.
- **One decision = one game second** (`MacroBot.step_ticks = 30`). A 15-minute match is about 900 decisions and takes around 10 s of real time.
- `step()` returns `(observation, reward, terminated, truncated, info)`. A win, loss or draw sets `terminated`; the time limit (`time_limit`, game minutes) sets `truncated`. Call `reset()` again after either.
- `info["action_mask"]`: 1 for actions that do something now, 0 otherwise. An action with mask 0 does nothing (like NOOP), so libraries without masking work too.
- `info["result"]`: the finished match's `Result` (`outcome` is `win`, `loss`, `draw`, `timeout` or `error`).
- Arguments: `bot_class` (a MacroBot subclass), `team` (1, 2 or `"alternate"`), `opponent` and `pilots` (`"rule"` or `"policy"`), `time_limit`, `shaping` (weight of the shaping reward; 0 leaves only win/loss), `replay_dir`, `timeout`.
- Sizes and names: `env.action_names`, `env.observation_names`, `env.n_actions`, `env.n_observations`.

## `MacroBot`: actions, observations, reward

Commander commands take unit IDs and coordinates, which is hard to learn as is. `MacroBot` is a commander bot with a few chosen actions on top of the library's helpers.

### Actions (`MacroBot.ACTIONS`)

| # | Name | What it does |
|---|---|---|
| 0 | `NOOP` | Nothing |
| 1 | `TRAIN_CREW` | A worker at the HQ |
| 2 | `BUILD_BARRACKS` | A hangar |
| 3 | `BUILD_FORGE` | A forge (only one) |
| 4 | `BUILD_DERRICK` | An oil derrick on a free oil field |
| 5 | `TRAIN_RAMMER` | A Rammer |
| 6 | `TRAIN_NAILER` | A Nailer |
| 7 | `RESEARCH` | Forge research: the lower of attack and health |
| 8 | `UPGRADE_TIER` | HQ tier 2 |
| 9 | `ATTACK` | March the army down the lane where our pilots are |
| 10 | `RETREAT` | Bring the army back to the gather point in front of the base |

After either `ATTACK` or `RETREAT`, both are masked for `ARMY_ORDER_SECONDS` (game seconds), so flipping between them every second cannot keep the army running on the spot.

### Autopilot (`MacroBot.autopilot`)

Done every decision, whatever the action: growing the gathering zone, three workers on each derrick, ether once there are workers to spare, delivering pilots' item crates, hangar rally points, extra gear slots with ether, fighting enemies inside the base, and marching along the lane's waypoints while attacking.

### Observations (`MacroBot.OBSERVATIONS`, 34 of them)

Numbers made only from what the bot receives, mostly scaled to about 0..1.

| Name | Meaning |
|---|---|
| `time` | Match time (÷ 30 min) |
| `wood`, `oil`, `ether` | Wood (÷ 1000), oil (÷ 500) and ether (÷ 100) you can spend |
| `free_workers` | Workers that could become heavies (÷ 30) |
| `tier`, `tier_upgrading` | HQ tier − 1; 1 while upgrading |
| `workers`, `idle_workers`, `oil_workers` | Workers (÷ 30), idle ones (÷ 10), derrick workers (÷ 10) |
| `rammers`, `nailers`, `army_other` | Heavies by type (÷ 30) |
| `barracks`, `forges`, `derricks` | Hangars (÷ 4), forges, oil derricks (÷ 3) |
| `pending_buildings` | Buildings under way (÷ 5) |
| `hq_queue`, `barracks_queue` | HQ queue (÷ 5), how full the hangar queues are |
| `attack_level`, `hp_level`, `researching` | Research levels (÷ maximum); 1 while researching |
| `attacking`, `lane_progress` | 1 while the army attacks; how far along the lane |
| `hq_health`, `fortresses_left` | HQ health, your fortresses left (0 to 1) |
| `enemy_near_base` | Enemies near your HQ (÷ 20) |
| `enemy_army_seen`, `enemy_pilots_seen`, `enemy_buildings_seen` | Enemy army (÷ 30), pilots (÷ 2) and buildings (÷ 10) in sight |
| `team_level`, `enemy_team_level`, `enemy_tier` | Both teams' levels (÷ 20), enemy HQ tier − 1 |
| `allied_pilots` | Your living pilots (÷ 2) |

They come in this order, and `env.observation_names` lists them. 0.2.0 renamed `magic_stones`, `knights`, `archers` and `*_heroes`, so weights trained with 0.1.0 no longer fit.

### Reward (`MacroBot.reward`)

- At the end: +1 for a win, -1 for a loss (0 for a draw or the time limit).
- Every decision, a shaping reward (times `shaping`): + for enemy units that died in our sight, - for our team's (`REWARD_UNIT`); + for destroyed enemy buildings, - for ours (`REWARD_BUILDING`; fortresses and the HQ `REWARD_FORTRESS`).
- The shaping reward also picks up what our AI pilots do. It is there because win/loss alone is too rare a signal, but a bot that collects it well is not necessarily a bot that wins.

## Example: `examples/learn_macro.py`

The smallest learning loop, in pure Python: a linear softmax policy trained with REINFORCE.

```bash
python examples/learn_macro.py --episodes 30
```

```text
episode    1  loss (winner 2, BASE_DESTROYED, 13:16)  reward -2.39  mean of last 10 -2.39  decisions 797 (ATTACK 84, RETREAT 82, TRAIN_CREW 45)  [9.0 s]
```

- It saves the weights to `examples/learn_macro.json` after every match and continues from them when run again (`--fresh` starts over).
- In brackets are the actions it chose most in that match. Watch whether they change as it learns.
- To only play the learned policy:

```bash
python play.py examples/learn_macro.py --games 5
```

The example is there to show the loop and **does not beat the rule bot after a few dozen matches.** Even a near-random policy sometimes wins thanks to the AI pilots on its team, so judge by the average over many matches, not a few results.

## Changing it

Subclass `MacroBot`.

```python
class MyMacro(bq.MacroBot):
    ACTIONS = bq.MacroBot.ACTIONS + ("BUILD_WORKSHOP",)

    def ok_build_workshop(self):          # does it do something now (the mask)
        return self.can_build(bq.BuildingType.WORKSHOP) and self.already_pending(bq.BuildingType.WORKSHOP) == 0

    def do_build_workshop(self):          # what it does
        self.build_near(bq.BuildingType.WORKSHOP)

env = bq.BurnQuarterEnv(MyMacro)
```

- **New action**: add the name to `ACTIONS` and write `ok_<lowercase name>` and `do_<lowercase name>`.
- **New observation**: add the name to `OBSERVATIONS` and change `observe()` to return the values in the same order.
- **Reward**: change `reward()` or the `REWARD_*` values.
- **Decision interval**: `step_ticks`.
- **Autopilot**: change `autopilot()` or `move_army()`. You can learn army control too.
- When names or their order change, weights trained before no longer fit. The example saves the names with the weights and refuses to load ones that differ.

## Learning with Stable-Baselines3

With Stable-Baselines3, a PyTorch reinforcement learning library, you can train PPO while several matches run at once. Install the packages once (needs the internet; offline afterwards).

```bash
pip install gymnasium stable-baselines3 sb3-contrib
```

```bash
python examples/sb3_ppo.py --envs 4 --steps 50000     # learn with 4 matches at once; saves examples/sb3_ppo.zip
python play.py examples/sb3_ppo.py --games 5          # play the learned model
```

```text
[   1202 steps] timeout (winner 0, TIME_LIMIT, 10:00)  last 1: 0 won
[   2310 steps] loss (winner 2, BASE_DESTROYED, 9:13)  last 3: 0 won
```

- One step is one decision (one game second). Every finished match prints its result and the wins among the last 20.
- `--envs` practice servers run at once. One per CPU core is a starting point. On an 8-core PC, `--envs 2` took 35 s for 3,000 steps.
- It uses `MaskablePPO`, which never picks an action that is not allowed now.
- Running it again continues from the saved model (`--fresh` starts over).
- A few tens of thousands of steps only show the loop working. Beating the rule bot will likely take far more training and your own actions, observations and reward.

For other libraries use `burnquarter.gym_env.BurnQuarterGym`. It is a `gymnasium.Env` with float32 observations, a `Discrete` action space and `action_masks()` for the allowed actions. Its arguments are those of `BurnQuarterEnv`.

```python
from burnquarter.gym_env import BurnQuarterGym

env = BurnQuarterGym(team="alternate", time_limit=20)
obs, info = env.reset()
obs, reward, terminated, truncated, info = env.step(env.action_space.sample(mask=env.action_masks().astype("int8")))
```

- **Parallel**: every environment starts its own server on a free port, so `SubprocVecEnv` or `multiprocessing` runs several matches at once.
- **Entering a learned bot**: once trained, a `MacroBot` subclass whose `choose(observation, mask)` runs your policy is your bot (`LearnedMacro` and `SB3Macro` in the examples). Run it with `play.py`, and enter the same bot class in the league when it opens.

## Good to know

- **No replays of the same match**: without a seed you cannot run the same match again. Debug with replays (`replay_dir`).
- **The other five seats are AI too**: the two pilots on your team are rule bots (or the learned policy), so results are noisy.
- **Lockstep and real time**: in practice the game waits while you think, but the online league runs in real time, so a slow decision lets the game go on meanwhile. With a big network, check with `play.py --realtime`.
- **Learned opponents**: `opponent="policy"` and `pilots="policy"` work only when the release holds `policies/`. 0.2.0 has none (the rules changed a lot and new ones are in training). Even then the files are in a format only the server reads, so you cannot continue training from them.
