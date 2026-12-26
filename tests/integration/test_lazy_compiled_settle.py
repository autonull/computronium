"""TODO167 — the lazy compiled-settle fast path lock.

``StateDynamicsConfig.lazy`` defaults to ``compiled=True``: on a CUDA digital
feedforward stack the Gauss-Seidel sweep runs in chunks under ``torch.compile``
(measured 331 ms -> 84 ms per MNIST-shaped train step; TODO166 timed out on the
reference eager path at 10-epoch L1). Locks:

1. the chunk kernel matches the eager sweep arithmetic (CPU, tiny geometry);
2. the compiled settle matches the eager settle on CUDA (skipped without a
   GPU);
3. per-step telemetry (``on_step``) falls back to eager and reports every
   sweep;
4. the config round-trips the flag.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest
import torch

from computronium import (
    BackpropCredit,
    CreditAssignmentConfig,
    DigitalSubstrate,
    EuclideanUpdate,
    FeedforwardGeometry,
    GeometryConfig,
    LazyStateDynamics,
    ParameterUpdateConfig,
    StateDynamicsConfig,
    SubstrateConfig,
    SystemState,
    compose_system,
)
from computronium.ontology._settle_kernel import (
    _lazy_settle_chunk,
    extract_layered_params,
)

if TYPE_CHECKING:
    from computronium.ontology import System
    from computronium.state import CompositeState


def _build(compiled: bool, device: str = "cpu") -> System:
    torch.manual_seed(0)
    system = compose_system(
        substrate=DigitalSubstrate(SubstrateConfig.digital(device=device)),
        geometry=FeedforwardGeometry(
            GeometryConfig.feedforward(input_dim=16, output_dim=5, hidden_dims=(8, 8))
        ),
        dynamics=LazyStateDynamics(
            StateDynamicsConfig.lazy(
                max_steps=5,
                convergence_threshold=0.0,
                convergence_start=0,
                step_size=0.1,
                compiled=compiled,
            )
        ),
        credit=BackpropCredit(CreditAssignmentConfig.gradient()),
        update=EuclideanUpdate(ParameterUpdateConfig.euclidean(step_size=0.1)),
    )
    return system.to(device)


def test_lazy_chunk_matches_eager_sweeps() -> None:
    system = _build(compiled=False)
    dynamics = cast("LazyStateDynamics", system.dynamics)
    params = extract_layered_params(system.geometry)
    assert params is not None

    torch.manual_seed(0)
    x = torch.randn(4, 16)
    settled = dynamics.settle(
        cast("CompositeState", SystemState(x=x)),
        system.geometry,
        system.substrate,
    )
    assert settled.activations is not None

    acts = list(system.geometry.forward_with_intermediates(x, system.substrate))
    chunk_acts, _ = _lazy_settle_chunk(
        acts,
        params.weights,
        params.biases,
        params.activations,
        dynamics.config.step_size,
        0.0,
        None,
        5,
        params.residual,
        dynamics.config.max_energy,
    )
    max_dev = max(
        (a - b).abs().max().item()
        for a, b in zip(settled.activations, chunk_acts, strict=True)
    )
    assert max_dev < 1e-6, f"lazy chunk diverged from eager sweep: {max_dev}"


@pytest.mark.timeout(300)
@pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA not available")
def test_compiled_lazy_matches_eager_on_cuda() -> None:
    torch.manual_seed(0)
    x = torch.randn(4, 16, device="cuda")
    acts = []
    for compiled in (False, True):
        system = _build(compiled, device="cuda")
        dynamics = cast("LazyStateDynamics", system.dynamics)
        settled = dynamics.settle(
            cast("CompositeState", SystemState(x=x)),
            system.geometry,
            system.substrate,
        )
        assert settled.activations is not None
        acts.append(settled.activations)
        assert dynamics._settle_steps_used == 5

    max_dev = max(
        (a - b).abs().max().item() for a, b in zip(acts[0], acts[1], strict=True)
    )
    assert max_dev < 1e-5, f"compiled lazy settle diverged from eager: {max_dev}"


def test_compiled_lazy_falls_back_with_on_step() -> None:
    system = _build(compiled=True)
    dynamics = cast("LazyStateDynamics", system.dynamics)
    seen: list[int] = []

    def observe(step: int, delta: float) -> None:
        seen.append(step)
        assert delta >= 0.0

    torch.manual_seed(0)
    settled = dynamics.settle(
        cast("CompositeState", SystemState(x=torch.randn(4, 16))),
        system.geometry,
        system.substrate,
        on_step=observe,
    )
    assert settled.activations is not None
    assert seen == [0, 1, 2, 3, 4]


def test_compiled_lazy_config_round_trips() -> None:
    assert StateDynamicsConfig.lazy().compiled is True
    assert StateDynamicsConfig.lazy(compiled=False).compiled is False
    config = StateDynamicsConfig.lazy(compiled=True, compiled_chunk_size=10)
    assert config.compiled_chunk_size == 10
