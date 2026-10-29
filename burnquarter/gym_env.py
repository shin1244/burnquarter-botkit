"""BurnQuarterEnv as a gymnasium.Env, for learning libraries such as Stable-Baselines3.

    pip install gymnasium
    from burnquarter.gym_env import BurnQuarterGym
    env = BurnQuarterGym(team="alternate")

Observations are float32 arrays, actions Discrete(len(MacroBot.ACTIONS)).
action_masks() gives the allowed actions for sb3-contrib's MaskablePPO. Arguments
are those of BurnQuarterEnv. The rest of the kit does not need gymnasium; only
importing this module does.
"""
from __future__ import annotations

import gymnasium as gym
import numpy as np

from .env import BurnQuarterEnv, MacroBot


class BurnQuarterGym(gym.Env):
    metadata = {"render_modes": []}

    def __init__(self, bot_class=MacroBot, **kwargs):
        self.env = BurnQuarterEnv(bot_class, **kwargs)
        self.observation_space = gym.spaces.Box(-np.inf, np.inf, (self.env.n_observations,), np.float32)
        self.action_space = gym.spaces.Discrete(self.env.n_actions)
        self._mask = np.ones(self.env.n_actions, dtype=bool)

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)  # The practice server has no seed option; matches differ anyway.
        observation, info = self.env.reset()
        self._mask = np.array(info["action_mask"], dtype=bool)
        return np.array(observation, dtype=np.float32), info

    def step(self, action):
        observation, reward, terminated, truncated, info = self.env.step(int(action))
        self._mask = np.array(info["action_mask"], dtype=bool)
        if terminated or truncated:
            self._mask[:] = True  # Nothing is allowed after the end; keep the mask valid for a sampler.
        return np.array(observation, dtype=np.float32), float(reward), terminated, truncated, info

    def action_masks(self) -> np.ndarray:
        """Allowed actions now (sb3-contrib's MaskablePPO calls this)."""
        return self._mask.copy()

    def close(self):
        self.env.close()
