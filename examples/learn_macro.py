"""A learning bot: REINFORCE with a linear softmax policy over MacroBot's macro actions.

    python examples/learn_macro.py --episodes 30         # learn; saves examples/learn_macro.json
    python play.py examples/learn_macro.py --games 5     # play the learned policy

Pure Python and deliberately small, to show the whole loop: observe, choose an
allowed action, step, collect rewards, update the weights. It does not beat the rule
bot after a few dozen matches. For real learning use a library (PyTorch etc.), run
several environments in parallel, and shape your own observation, actions and reward
(docs/learning.md).
"""
import argparse
import json
import math
import os
import random
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # The kit root holds burnquarter/.

import burnquarter as bq  # noqa: E402
from burnquarter.lang import say  # noqa: E402

WEIGHTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "learn_macro.json")


class LinearPolicy:
    """One weight per (action, observation) plus a bias; softmax over the allowed actions."""

    def __init__(self, n_observations: int, n_actions: int):
        self.w = [[0.0] * (n_observations + 1) for _ in range(n_actions)]

    def probabilities(self, observation: list, mask: list) -> list:
        x = observation + [1.0]
        logits = [sum(wi * xi for wi, xi in zip(row, x)) if allowed else None for row, allowed in zip(self.w, mask)]
        top = max(l for l in logits if l is not None)
        exps = [math.exp(l - top) if l is not None else 0.0 for l in logits]
        total = sum(exps)
        return [e / total for e in exps]

    def sample(self, observation: list, mask: list, rng=random) -> int:
        p = self.probabilities(observation, mask)
        return rng.choices(range(len(p)), weights=p)[0]

    def update(self, steps: list, learning_rate: float, gamma: float):
        """REINFORCE: raise the log-probability of each action by how much better than usual
        the discounted return after it was. steps: [(observation, mask, action, reward)]."""
        returns, g = [], 0.0
        for *_, reward in reversed(steps):
            g = reward + gamma * g
            returns.append(g)
        returns.reverse()
        mean = sum(returns) / len(returns)
        std = math.sqrt(sum((r - mean) ** 2 for r in returns) / len(returns)) or 1.0
        scale = learning_rate / len(steps)
        for (observation, mask, action, _), ret in zip(steps, returns):
            advantage = (ret - mean) / std
            x = observation + [1.0]
            p = self.probabilities(observation, mask)
            for a, row in enumerate(self.w):
                if not mask[a]:
                    continue
                grad = (1.0 if a == action else 0.0) - p[a]  # d log softmax / d logit
                step = scale * advantage * grad
                for i, xi in enumerate(x):
                    row[i] += step * xi

    def save(self, path: str, bot_class, episodes: int):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"observations": list(bot_class.OBSERVATIONS), "actions": list(bot_class.ACTIONS),
                       "episodes": episodes, "weights": self.w}, f)

    @classmethod
    def load(cls, path: str, bot_class):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data["observations"] != list(bot_class.OBSERVATIONS) or data["actions"] != list(bot_class.ACTIONS):
            raise SystemExit(say(f"{path}: 관측·행동 이름이 지금 MacroBot과 다릅니다. 새로 학습하세요",
                                 f"{path}: observation or action names differ from this MacroBot; train again"))
        policy = cls(len(data["observations"]), len(data["actions"]))
        policy.w = data["weights"]
        return policy, data.get("episodes", 0)


class LearnedMacro(bq.MacroBot):
    """Plays the policy saved in learn_macro.json (play.py uses this class)."""

    def __init__(self, weights: str = WEIGHTS):
        super().__init__()
        if os.path.exists(weights):
            self.policy, _ = LinearPolicy.load(weights, type(self))
        else:
            print(say(f"{weights}이 없어 무작위로 둡니다. 먼저 python examples/learn_macro.py로 학습하세요",
                      f"no {weights}, playing at random. Train first: python examples/learn_macro.py"))
            self.policy = LinearPolicy(len(self.OBSERVATIONS), len(self.ACTIONS))

    def choose(self, observation, mask):
        return self.policy.sample(observation, mask)


def main():
    parser = argparse.ArgumentParser(description=say("MacroBot 행동을 REINFORCE로 학습합니다.",
                                                     "Learns MacroBot's actions with REINFORCE."))
    parser.add_argument("--episodes", type=int, default=30)
    parser.add_argument("--team", default="alternate", choices=["1", "2", "alternate"])
    parser.add_argument("--opponent", default="rule", choices=["rule", "policy"])
    parser.add_argument("--pilots", default="rule", choices=["rule", "policy"])
    parser.add_argument("--minutes", type=float, default=20, help=say("판마다 게임 시간 제한(분)", "game minutes per match"))
    parser.add_argument("--learning-rate", type=float, default=0.5)
    parser.add_argument("--gamma", type=float, default=0.99, help=say("할인율 (결정 1번 = 게임 1초)", "discount per decision (one game second)"))
    parser.add_argument("--shaping", type=float, default=1.0, help=say("중간 보상 가중치 (0이면 승패만)", "weight of the shaping reward (0: win/loss only)"))
    parser.add_argument("--weights", default=WEIGHTS)
    parser.add_argument("--fresh", action="store_true", help=say("저장된 가중치를 무시하고 처음부터", "ignore saved weights"))
    parser.add_argument("--replay-dir")
    args = parser.parse_args()

    bot_class = bq.MacroBot
    done = 0
    if os.path.exists(args.weights) and not args.fresh:
        policy, done = LinearPolicy.load(args.weights, bot_class)
        print(say(f"{args.weights}에서 이어서 학습 ({done}판 학습됨)", f"continuing from {args.weights} ({done} episodes)"))
    else:
        policy = LinearPolicy(len(bot_class.OBSERVATIONS), len(bot_class.ACTIONS))
    team = args.team if args.team == "alternate" else int(args.team)
    recent = []
    with bq.BurnQuarterEnv(bot_class, team=team, opponent=args.opponent, pilots=args.pilots,
                           time_limit=args.minutes, shaping=args.shaping, replay_dir=args.replay_dir) as env:
        for episode in range(1, args.episodes + 1):
            started = time.time()
            observation, info = env.reset()
            steps, total = [], 0.0
            while True:
                action = policy.sample(observation, info["action_mask"])
                next_observation, reward, terminated, truncated, next_info = env.step(action)
                steps.append((observation, info["action_mask"], action, reward))
                total += reward
                observation, info = next_observation, next_info
                if terminated or truncated:
                    break
            policy.update(steps, args.learning_rate, args.gamma)
            policy.save(args.weights, bot_class, done + episode)
            recent = (recent + [total])[-10:]
            counts = [0] * env.n_actions
            for _, _, a, _ in steps:
                counts[a] += 1
            favorite = ", ".join(f"{env.action_names[a]} {counts[a]}" for a in
                                 sorted(range(1, env.n_actions), key=lambda a: -counts[a])[:3])
            print(say(f"{done + episode:4d}판  {info['result']}  보상 {total:+.2f}  최근 10판 평균 {sum(recent) / len(recent):+.2f}"
                      f"  결정 {len(steps)} ({favorite})  [{time.time() - started:.1f}초]",
                      f"episode {done + episode:4d}  {info['result']}  reward {total:+.2f}  mean of last 10 {sum(recent) / len(recent):+.2f}"
                      f"  decisions {len(steps)} ({favorite})  [{time.time() - started:.1f} s]"), flush=True)
    print(say(f"가중치: {args.weights}  → python play.py examples/learn_macro.py",
              f"weights: {args.weights}  → python play.py examples/learn_macro.py"))


if __name__ == "__main__":
    main()
