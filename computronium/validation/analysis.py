import numpy as np
import torch
from torch import nn

__all__ = [
    "EnergyMonitor",
    "analyze_angle_evolution",
    "compute_energy",
    "estimate_lyapunov",
]


def compute_energy(model: nn.Module, x: torch.Tensor, h: torch.Tensor) -> float:
    """
    Compute total energy (Hopfield-like) of the system:
    E = 0.5 * ||h - f(h, x)||^2

    In equilibrium, E -> 0.

    Assumes model has W_in and W_rec as nn.Linear modules.
    """
    with torch.no_grad():
        W_in = getattr(model, "W_in", None)
        W_rec = getattr(model, "W_rec", None)
        if not isinstance(W_in, nn.Linear) or not isinstance(W_rec, nn.Linear):
            raise TypeError(
                "compute_energy requires model.W_in and model.W_rec to be nn.Linear modules"
            )

        x_proj = W_in(x)
        next_h_pre = x_proj + W_rec(h)
        next_h = torch.tanh(next_h_pre)

        diff = h - next_h
        energy = 0.5 * torch.sum(diff**2).item()

    return energy


def estimate_lyapunov(model: nn.Module, x: torch.Tensor, steps: int = 50) -> float:
    """
    Estimate max Lyapunov exponent to detect chaos/stability.

    Method: Track divergence of two infinitesimally close trajectories.
    λ = (1/t) * ln( ||δ(t)|| / ||δ(0)|| )

    Assumes model has W_in, W_rec as nn.Linear modules and hidden_dim attribute.
    """
    W_in = getattr(model, "W_in", None)
    W_rec = getattr(model, "W_rec", None)
    hidden_dim = getattr(model, "hidden_dim", None)
    if (
        not isinstance(W_in, nn.Linear)
        or not isinstance(W_rec, nn.Linear)
        or hidden_dim is None
    ):
        raise TypeError(
            "estimate_lyapunov requires model.W_in, model.W_rec as nn.Linear and model.hidden_dim"
        )

    batch_size = x.shape[0]
    x_proj = W_in(x)

    # 1. Trajectory A
    hA = torch.zeros(batch_size, hidden_dim, device=x.device)

    # 2. Trajectory B (perturbed)
    epsilon = 1e-3
    pert = torch.randn_like(hA)
    pert = pert / torch.norm(pert) * epsilon
    hB = hA + pert

    divergences = []

    for t in range(steps):
        # Update both
        hA = torch.tanh(x_proj + W_rec(hA))
        hB = torch.tanh(x_proj + W_rec(hB))

        # Measure distance
        dist = torch.norm(hA - hB).item()
        dist = max(dist, 1e-9)  # Avoid log(0)

        # Re-normalize hB to stay close (avoid saturation effects), keeping direction
        # This is standard wolf algorithm / rescaling method for LE
        hB = hA + (hB - hA) / dist * epsilon

        # Log divergence rate
        # Local expansion = dist / epsilon
        if dist == 0:
            divergences.append(-10.0)  # Collapsed
        else:
            ratio = dist / epsilon
            divergences.append(np.log(ratio))

    # Mean Lyapunov Exponent
    # Exclude initial transient steps (burn-in)
    lambda_max = float(
        np.mean(divergences[10:]) if len(divergences) > 10 else np.mean(divergences)
    )
    return lambda_max


def analyze_angle_evolution(
    model_over_time: list[nn.Module], reference_grads: list[torch.Tensor]
) -> dict[str, list[float]]:
    """
    Track how alignment angles evolve during training.
    """
    # This requires capturing model snapshots, which might be heavy.
    # Alternative: compute online during training loop.
    return {}


class EnergyMonitor:
    """Stateful monitor for energy landscape visualization."""

    def __init__(self):
        self.energies = []

    def record(self, energy: float):
        self.energies.append(energy)

    def get_plot_ascii(self, height=10) -> str:
        """Simple ASCII plot of energy relaxation."""
        if not self.energies:
            return ""

        vals = np.array(self.energies)
        # Normalize to 0-height
        min_v, max_v = vals.min(), vals.max()
        if max_v == min_v:
            return "-" * len(vals)

        norm = (vals - min_v) / (max_v - min_v)
        rows = []
        for h in range(height, -1, -1):
            row = []
            thresh = h / height
            for v in norm:
                char = "█" if v >= thresh else " "
                row.append(char)
            rows.append("".join(row))

        return "\n".join(rows)
