"""``SystemTrainerConfig.step_probe``: mid-training probe hook (TODO135).

The routing ladder reads its STE gradient gap during training, at
declared steps, on the live system. The hook fires after the update at
every ``step_probe_every_n_steps``-th global step; disabled (the
default), training is exactly as before.
"""

from typing import TYPE_CHECKING

import pytest
import torch

if TYPE_CHECKING:
    from collections.abc import Callable

from computronium.core.system_trainer import (
    SystemTrainer,
    SystemTrainerConfig,
    compose_system,
)
from computronium.experiment.kernel._trainer_utils import _create_trainer_config
from computronium.experiment.schema.coordinate import Schedule
from computronium.ontology import (
    DigitalSubstrate,
    EnergyMinimizationDynamics,
    EuclideanUpdate,
    GeometryConfig,
    ParameterUpdateConfig,
    StateDynamicsConfig,
    TargetInversionCredit,
    TileGeometry,
)

_INPUT_DIM = 8
_OUTPUT_DIM = 2
_BATCHES = 10


class _BatchProvider:
    def __init__(self) -> None:
        g = torch.Generator().manual_seed(0)
        self.x = torch.randn(_BATCHES, _INPUT_DIM, generator=g)
        self.y = torch.randint(0, _OUTPUT_DIM, (_BATCHES,), generator=g)

    def __iter__(self):
        for i in range(_BATCHES):
            yield self.x[i : i + 1], self.y[i : i + 1]

    def __len__(self) -> int:
        return _BATCHES


def _trainer(
    probe: Callable[[object, torch.Tensor, torch.Tensor, int], None] | None = None,
    every_n_steps: int = 0,
) -> SystemTrainer:
    torch.manual_seed(0)
    geometry = TileGeometry(
        GeometryConfig(
            input_dim=_INPUT_DIM,
            output_dim=_OUTPUT_DIM,
            num_layers=2,
            topology_type="tile_mesh",
            hidden_dims=(),
            connectivity=None,
            recurrent_weight=None,
        ),
        neurons_per_tile=4,
        tiles_per_layer=2,
    )
    system = compose_system(
        DigitalSubstrate(),
        geometry,
        EnergyMinimizationDynamics(
            StateDynamicsConfig.energy_minimization(max_steps=2)
        ),
        TargetInversionCredit(),
        EuclideanUpdate(ParameterUpdateConfig.euclidean(step_size=0.01)),
    )
    return SystemTrainer(
        system,
        SystemTrainerConfig(
            max_epochs=1,
            batch_size=1,
            device="cpu",
            track_energy=False,
            track_flops=False,
            track_memory=False,
            step_probe=probe,
            step_probe_every_n_steps=every_n_steps,
        ),
        _BatchProvider(),
        _BatchProvider(),
    )


@pytest.mark.timeout(300)
def test_step_probe_fires_at_declared_steps_with_system_and_batch() -> None:
    calls: list[tuple] = []

    def probe(system, x, y, step):
        calls.append((system, tuple(x.shape), tuple(y.shape), step))

    trainer = _trainer(probe, every_n_steps=3)
    trainer.fit()

    assert [c[3] for c in calls] == [3, 6, 9]
    assert all(c[0] is trainer.system for c in calls)
    assert all(c[1] == (1, _INPUT_DIM) and c[2] == (1,) for c in calls)


@pytest.mark.timeout(300)
def test_step_probe_disabled_by_default_or_zero_interval() -> None:
    calls: list[int] = []

    def probe(system, x, y, step):
        calls.append(step)

    _trainer().fit()
    _trainer(probe, every_n_steps=0).fit()

    assert calls == []


@pytest.mark.timeout(300)
def test_a_readonly_step_probe_changes_no_metric() -> None:
    seen: list[int] = []

    def probe(system, x, y, step):
        seen.append(step)

    plain = _trainer()
    plain.fit()
    probed = _trainer(probe, every_n_steps=1)
    probed.fit()

    assert seen == list(range(1, _BATCHES + 1))
    assert probed.history == plain.history


def test_step_probe_plumbs_from_evaluate_params() -> None:
    schedule = Schedule(
        fidelity="L0", seed=0, n_seeds=1, epochs=1, batch_limit=0, budget_id="b"
    )

    def probe(system, x, y, step):
        pass

    config = _create_trainer_config(
        schedule, "cpu", {"step_probe": probe, "step_probe_every_n_steps": 2}
    )
    assert config.step_probe is probe
    assert config.step_probe_every_n_steps == 2

    bare = _create_trainer_config(schedule, "cpu", None)
    assert bare.step_probe is None
    assert bare.step_probe_every_n_steps == 0
