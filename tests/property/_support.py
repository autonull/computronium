"""Shared helpers for ontology property locks (L1–L7).

Internal module: all helpers are `_`-prefixed per AGENTS.md.
"""

from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING

import torch
from torch import Tensor

from computronium.ontology import SystemState

if TYPE_CHECKING:
    from collections.abc import Generator

# ----------------------------------------------------------------------
# Constants (do not inline shapes)
# ----------------------------------------------------------------------
WIDTH = 32
DEPTH = 4
BATCH = 64
SETTLE_ITERS = 50

# Tolerances
BITWISE = 0  # exact ==
TIGHT = {"rtol": 1e-5, "atol": 1e-6}
LOOSE = {"rtol": 1e-4, "atol": 1e-5}


# ----------------------------------------------------------------------
# Device & determinism
# ----------------------------------------------------------------------
def select_device() -> torch.device:
    """Return CUDA device if available, else CPU."""
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


@contextlib.contextmanager
def seeded(seed: int) -> Generator[None]:
    """Set global torch/python seeds for the context."""
    cpu_state = torch.get_rng_state()
    cuda_available = torch.cuda.is_available()
    cuda_state = torch.cuda.get_rng_state() if cuda_available else None
    torch.manual_seed(seed)
    if cuda_available:
        torch.cuda.manual_seed_all(seed)
    try:
        yield
    finally:
        torch.set_rng_state(cpu_state)
        if cuda_available and cuda_state is not None:
            torch.cuda.set_rng_state(cuda_state)


def enable_deterministic_cuda() -> None:
    """Enable deterministic algorithms on CUDA (may skip some ops)."""
    if torch.cuda.is_available():
        torch.use_deterministic_algorithms(True)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False


# ----------------------------------------------------------------------
# Data generation
# ----------------------------------------------------------------------
def tiny_batch(seed: int) -> tuple[Tensor, Tensor]:
    """Synthetic batch: (x, y) with fixed shapes from constants."""
    with seeded(seed):
        x = torch.randn(BATCH, WIDTH, device=select_device())
        y = torch.randint(0, 10, (BATCH,), device=select_device())
    return x, y


# ----------------------------------------------------------------------
# State perturbation
# ----------------------------------------------------------------------
def perturb_nonlocal(state: SystemState, layer: int, eps: float) -> SystemState:
    """Return a new state with entries outside layer `layer`'s pre/post support modified.

    For feedforward geometries: modifies activations at all layers except `layer`
    and `layer+1` (the pre/post of weight matrix `layer`).
    """
    if state.activations is None:
        return state

    acts = state.activations
    if not isinstance(acts, list):
        return state  # single tensor - no layer structure

    new_acts = []
    for i, act in enumerate(acts):
        if i == layer or i == layer + 1:
            new_acts.append(act)
        else:
            # Perturb non-local activations
            noise = torch.randn_like(act) * eps
            new_acts.append(act + noise)

    new_state = SystemState(
        x=state.x,
        y=state.y,
        activations=new_acts,
        free_state=state.free_state,
        nudged_state=state.nudged_state,
        pseudo_gradients=state.pseudo_gradients,
        energy=state.energy,
        loss=state.loss,
        metrics=state.metrics.copy() if state.metrics else {},
    )
    return new_state
