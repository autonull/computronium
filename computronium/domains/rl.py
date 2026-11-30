"""
Reinforcement Learning Domain Tasks

Standard RL environments (CartPole, Pendulum, etc.)
"""

from typing import TYPE_CHECKING

import numpy as np
import torch
from torch import nn

from computronium.domains.base import (
    DomainSpec,
    DomainTask,
    DomainType,
    Metrics,
    TaskSplit,
)

if TYPE_CHECKING:
    import gymnasium as gym
    from gymnasium.spaces import Box, Discrete, Space
else:
    try:
        import gymnasium as gym
        from gymnasium.spaces import Box, Discrete, Space
    except ImportError:
        gym = None  # type: ignore[assignment]
        Box = None  # type: ignore[assignment,misc]
        Discrete = None  # type: ignore[assignment,misc]
        Space = None  # type: ignore[assignment,misc]

__all__ = [
    "RLTask",
]


class RLTask(DomainTask):
    """Reinforcement learning domain tasks."""

    def __init__(
        self,
        name: str = "cartpole",
        env_id: str = "CartPole-v1",
        max_steps: int = 1000,
        gamma: float = 0.99,
        **kwargs,
    ):
        super().__init__(name, **kwargs)
        self.env_id = env_id
        self.max_steps = max_steps
        self.gamma = gamma
        self._env: gym.Env | None = None
        self._input_dim: int = 1
        self._output_dim: int = 1

    @property
    def domain_type(self) -> DomainType:
        return DomainType.RL

    @property
    def spec(self) -> DomainSpec:
        return DomainSpec(
            name=self.name,
            domain_type=DomainType.RL,
            description=f"RL task: {self.env_id}",
            default_metrics=["reward", "episode_length"],
            supported_tasks=["reinforcement_learning"],
            default_batch_size=1,  # Episodes
            default_lr=3e-4,
            tags=["rl", "control"],
        )

    def setup(self) -> None:
        if gym is None:
            raise ImportError(
                "gymnasium required for RL tasks. Install with: pip install gymnasium"
            )

        self._env = gym.make(self.env_id)
        if self._env is None:
            raise RuntimeError("Failed to create environment")
        obs_space = self._env.observation_space
        act_space = self._env.action_space

        if hasattr(obs_space, "shape") and obs_space.shape is not None:
            self._input_dim = obs_space.shape[0]
        elif Discrete is not None and isinstance(obs_space, Discrete):
            self._input_dim = obs_space.n
        else:
            self._input_dim = 1  # fallback

        if Discrete is not None and isinstance(act_space, Discrete):
            self._output_dim = act_space.n
        elif hasattr(act_space, "shape") and act_space.shape is not None:
            self._output_dim = act_space.shape[0]
        else:
            self._output_dim = 1  # fallback

        self._setup_done = True

    def get_dataloader(self, split: TaskSplit) -> None:
        # RL doesn't use traditional dataloaders
        return None

    def get_batch(
        self, split: str | TaskSplit = "train", batch_size: int = 32
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """Return a batch of observations for compatibility with standard data providers.

        Note: RL tasks don't have supervised targets. This returns random observations
        and dummy targets (zeros). For actual RL training, use RLSystemTrainer which
        handles episode rollout and policy gradient internally.
        """
        if self._env is None:
            self.setup()

        if self._env is None:
            raise RuntimeError("Environment not initialized")
        # Generate random observations from the environment's observation space
        obs_space = self._env.observation_space
        from gymnasium.spaces import Box

        if (
            Box is not None
            and isinstance(obs_space, Box)
            and obs_space.shape is not None
        ):
            low = obs_space.low if hasattr(obs_space, "low") else -1.0
            high = obs_space.high if hasattr(obs_space, "high") else 1.0
            # Handle unbounded spaces (e.g., CartPole has inf bounds)
            low = np.where(np.isfinite(low), low, -1.0)
            high = np.where(np.isfinite(high), high, 1.0)
            obs = np.random.uniform(
                low=low,
                high=high,
                size=(batch_size, *obs_space.shape),
            ).astype(np.float32)
        elif Discrete is not None and isinstance(obs_space, Discrete):
            # Discrete observation space
            obs = np.random.randint(0, obs_space.n, size=(batch_size,)).astype(
                np.float32
            )
        else:
            obs = np.zeros((batch_size, self._input_dim), dtype=np.float32)

        x = torch.from_numpy(obs).to(self.device)
        # Dummy targets (not used in RL training)
        y = torch.zeros(batch_size, dtype=torch.long, device=self.device)
        return x, y

    def create_trainer(self, model: nn.Module, **kwargs) -> object:
        from computronium.training.rl import RLTrainer

        rl_args = {}
        if "batches_per_epoch" in kwargs and "episodes_per_epoch" not in kwargs:
            kwargs["episodes_per_epoch"] = kwargs["batches_per_epoch"]
        valid_keys = [
            "episodes",
            "lr",
            "gamma",
            "max_steps",
            "tracker",
            "episodes_per_epoch",
        ]
        for k in valid_keys:
            if k in kwargs:
                rl_args[k] = kwargs[k]

        return RLTrainer(model, self.env_id, device=str(self.device), **rl_args)

    def evaluate(  # ruff: ignore[too-many-locals]
        self,
        model: nn.Module,
        split: TaskSplit = TaskSplit.VAL,
        max_batches: int | None = None,
        n_episodes: int = 10,
    ) -> Metrics:
        if self._env is None:
            self.setup()

        if self._env is None:
            raise RuntimeError("Environment not initialized")
        model.eval()
        total_rewards = []
        total_lengths = []

        # Setup action space handling (same as RLSystemTrainer)
        from gymnasium.spaces import Box

        act_space = self._env.action_space
        is_continuous = Box is not None and isinstance(act_space, Box)
        if is_continuous:
            # act_space is Box after isinstance check
            box_space: Box = act_space  # type: ignore[assignment]
            high = box_space.high
            low = box_space.low
            scale = (high - low) / 2.0
            bias = (high + low) / 2.0
            action_scale = torch.tensor(scale, device=self.device).float()
            action_bias = torch.tensor(bias, device=self.device).float()

        for _ in range(n_episodes):
            obs, _ = self._env.reset()
            done = False
            episode_reward = 0.0
            episode_length = 0

            while not done or episode_length < self.max_steps:
                obs_tensor = torch.FloatTensor(obs).unsqueeze(0).to(self.device)
                with torch.no_grad():
                    action_logits = model(obs_tensor)

                if is_continuous:
                    # Continuous Action Space (Gaussian Policy) - deterministic mean for eval
                    action_tensor = (
                        torch.tanh(action_logits) * action_scale + action_bias
                    )
                    action = action_tensor.cpu().numpy()[0]
                else:
                    # Discrete Action Space (Categorical Policy)
                    action = action_logits.argmax(1).item()

                obs, reward, terminated, truncated, _ = self._env.step(action)
                done = terminated or truncated
                episode_reward += float(reward)
                episode_length += 1

            total_rewards.append(episode_reward)
            total_lengths.append(episode_length)

        import numpy as np

        mean_reward = float(np.mean(total_rewards))
        return Metrics(
            loss=-mean_reward,  # Negative reward as loss
            custom={
                "mean_reward": mean_reward,
                "std_reward": float(np.std(total_rewards)),
                "mean_length": float(np.mean(total_lengths)),
            },
        )
