"""Stable-Baselines3: MaskablePPO on MacroBot's actions, several matches at once.

    pip install gymnasium stable-baselines3 sb3-contrib
    python examples/sb3_ppo.py --envs 4 --steps 50000     # learn; saves examples/sb3_ppo.zip
    python play.py examples/sb3_ppo.py --games 5          # play the learned model

Each environment runs its own practice server, so --envs matches play at once (one
per CPU core is a good start). One step is one decision, one game second. The model
only chooses among MacroBot's allowed actions (action masks). A few tens of thousands
of steps show the loop working; beating the rule bot needs far more, and probably
your own actions, observations and reward (docs/learning.md).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # The kit root holds burnquarter/.

try:
    import numpy as np
    from sb3_contrib import MaskablePPO
    from stable_baselines3.common.callbacks import BaseCallback
    from stable_baselines3.common.vec_env import SubprocVecEnv
except ImportError:
    raise SystemExit("pip install gymnasium stable-baselines3 sb3-contrib")

import burnquarter as bq  # noqa: E402
from burnquarter.gym_env import BurnQuarterGym  # noqa: E402
from burnquarter.lang import say  # noqa: E402

MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sb3_ppo.zip")


class SB3Macro(bq.MacroBot):
    """Plays the model saved in sb3_ppo.zip (play.py uses this class)."""

    def __init__(self, model: str = MODEL):
        super().__init__()
        if not os.path.exists(model):
            raise SystemExit(say(f"{model}이 없습니다. 먼저 python examples/sb3_ppo.py로 학습하세요",
                                 f"no {model}. Train first: python examples/sb3_ppo.py"))
        self.model = MaskablePPO.load(model, device="cpu")

    def choose(self, observation, mask):
        action, _ = self.model.predict(np.array(observation, dtype=np.float32),
                                       action_masks=np.array(mask, dtype=bool), deterministic=False)
        return int(action)


class MatchLog(BaseCallback):
    """Prints every finished match and the share won among the last 20."""

    def __init__(self):
        super().__init__()
        self.outcomes = []

    def _on_step(self) -> bool:
        for info in self.locals["infos"]:
            result = info.get("result")
            if result is None:
                continue
            self.outcomes = (self.outcomes + [result.outcome])[-20:]
            won = self.outcomes.count("win")
            print(say(f"[{self.num_timesteps:7d}걸음] {result}  최근 {len(self.outcomes)}판 {won}승",
                      f"[{self.num_timesteps:7d} steps] {result}  last {len(self.outcomes)}: {won} won"), flush=True)
        return True


def make_env(team, opponent, minutes):
    return lambda: BurnQuarterGym(team=team, opponent=opponent, time_limit=minutes)


def main():
    parser = argparse.ArgumentParser(description=say("MacroBot 행동을 MaskablePPO로 학습합니다.",
                                                     "Learns MacroBot's actions with MaskablePPO."))
    parser.add_argument("--envs", type=int, default=4, help=say("동시에 돌릴 경기 수", "matches played at once"))
    parser.add_argument("--steps", type=int, default=50000, help=say("학습할 결정 수 (모든 경기 합)", "decisions to learn from, all matches together"))
    parser.add_argument("--n-steps", type=int, default=1024, help=say("업데이트마다 경기 하나가 모으는 결정 수", "decisions per match between updates"))
    parser.add_argument("--opponent", default="rule", choices=["rule", "policy"])
    parser.add_argument("--minutes", type=float, default=20)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--fresh", action="store_true", help=say("저장된 모델을 무시하고 처음부터", "ignore the saved model"))
    args = parser.parse_args()

    teams = [1 if i % 2 == 0 else 2 for i in range(args.envs)]  # Both sides of the map.
    envs = SubprocVecEnv([make_env(t, args.opponent, args.minutes) for t in teams])
    try:
        if os.path.exists(args.model) and not args.fresh:
            print(say(f"{args.model}에서 이어서 학습", f"continuing from {args.model}"))
            model = MaskablePPO.load(args.model, env=envs, device="cpu")
        else:
            model = MaskablePPO("MlpPolicy", envs, n_steps=args.n_steps, batch_size=256, gamma=0.995,
                                ent_coef=0.01, device="cpu", verbose=0)
        model.learn(args.steps, callback=MatchLog(), reset_num_timesteps=False)
        model.save(args.model)
    finally:
        envs.close()
    print(say(f"모델: {args.model}  → python play.py examples/sb3_ppo.py",
              f"model: {args.model}  → python play.py examples/sb3_ppo.py"))


if __name__ == "__main__":
    main()
