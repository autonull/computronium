"""Lock: the kernel attach guard probes once per cell and detaches on mismatch.

The guard answers a per-cell question — does this rung reproduce the composed
system's forward? — but it used to pay one forward plus one kernel equilibrium
per seed, because the decision was not cached (TODO107 D6). It also must keep
the reference rung when the rung disagrees; the legacy eqprop kernel was
reference-only on a composed relu cell (TODO107 D5; bound mirror TODO137
Phase 7), and a guard that attaches anyway trains a different network than
the one it reports.
"""

from __future__ import annotations

from types import SimpleNamespace

import torch

from computronium.experiment.kernel import evaluate


class _Coordinate:
    def __init__(self, key: str) -> None:
        self._key = key

    def cell_key(self) -> str:
        return self._key


class _Task:
    name = "digits"
    input_dim = (64,)
    output_dim = 10


class _AlgorithmSpec:
    id = "algorithm.eqprop"
    status = "kernel_verified"


class _System:
    def __init__(self, update_config: object = None) -> None:
        self._kernel_backend: object | None = None
        self.detached = 0
        self.update = SimpleNamespace(config=update_config)

    def detach_kernel_backend(self) -> None:
        self.detached += 1
        self._kernel_backend = None


def test_one_parity_probe_per_unique_cell(monkeypatch) -> None:
    """Two seeds of one cell share the attach decision; a new cell probes."""
    calls: list[int] = []

    def fake_matches(*_args, **_kwargs) -> bool:
        calls.append(1)
        return True

    monkeypatch.setattr(evaluate, "_kernel_matches_reference", fake_matches)
    evaluate._PARITY_CACHE.clear()
    system, backend, task, alg_spec = _System(), object(), _Task(), _AlgorithmSpec()
    probe = torch.zeros(1, 64)

    first = evaluate._kernel_matches_cell(
        _Coordinate("cell-a"), {}, task, system, backend, alg_spec, probe
    )
    second = evaluate._kernel_matches_cell(
        _Coordinate("cell-a"), {}, task, system, backend, alg_spec, probe
    )
    third = evaluate._kernel_matches_cell(
        _Coordinate("cell-b"), {}, task, system, backend, alg_spec, probe
    )

    assert first and second and third
    assert len(calls) == 2, f"probed {len(calls)} times for two cells"


def test_a_mismatched_rung_detaches_to_the_reference(monkeypatch) -> None:
    """A rung that does not reproduce the cell's forward must not stay attached."""
    import computronium.acceleration.dispatch as dispatch_module
    import computronium.acceleration.registry as registry_module

    alg_spec = _AlgorithmSpec()

    def fake_finish(system: _System, _spec: object, _rung: str) -> None:
        system._kernel_backend = object()

    monkeypatch.setattr(
        registry_module, "find_algorithm_for_coordinate", lambda _coordinate: alg_spec
    )
    monkeypatch.setattr(dispatch_module, "finish_with_backend", fake_finish)
    monkeypatch.setattr(
        evaluate,
        "_parity_probe",
        lambda *_args: (torch.zeros(1, 64), torch.zeros(1, dtype=torch.long)),
    )

    mismatch = _System()
    monkeypatch.setattr(evaluate, "_kernel_matches_reference", lambda *_args: False)
    evaluate._attach_algorithm_kernel_backend(
        mismatch, _Coordinate("relu-cell"), _Task(), "cpu", {}
    )
    assert mismatch.detached == 1
    assert mismatch._kernel_backend is None

    match = _System()
    monkeypatch.setattr(evaluate, "_kernel_matches_reference", lambda *_args: True)
    evaluate._attach_algorithm_kernel_backend(
        match, _Coordinate("tanh-cell"), _Task(), "cpu", {}
    )
    assert match.detached == 0
    assert match._kernel_backend is not None


def _patch_spec(monkeypatch, finish) -> None:
    import computronium.acceleration.dispatch as dispatch_module
    import computronium.acceleration.registry as registry_module

    monkeypatch.setattr(
        registry_module,
        "find_algorithm_for_coordinate",
        lambda _coordinate: _AlgorithmSpec(),
    )
    monkeypatch.setattr(dispatch_module, "finish_with_backend", finish)
    monkeypatch.setattr(
        evaluate,
        "_parity_probe",
        lambda *_args: (torch.zeros(1, 64), torch.zeros(1, dtype=torch.long)),
    )
    monkeypatch.setattr(evaluate, "_kernel_matches_reference", lambda *_args: True)


def test_reference_request_never_attaches(monkeypatch) -> None:
    """backend="reference" runs the reference rung by declaration (F7)."""
    calls: list[str] = []

    def fake_finish(system: _System, _spec: object, rung: str) -> None:
        calls.append(rung)
        system._kernel_backend = object()

    _patch_spec(monkeypatch, fake_finish)
    system = _System()
    rung = evaluate._attach_algorithm_kernel_backend(
        system, _Coordinate("c"), _Task(), "cpu", {}, requested="reference"
    )
    assert rung == "reference"
    assert calls == []
    assert system._kernel_backend is None


def test_kernel_request_names_the_rung_and_records_it(monkeypatch) -> None:
    """An explicit kernel request reaches dispatch by name and reports back."""
    calls: list[str] = []

    def fake_finish(system: _System, _spec: object, rung_requested: str) -> None:
        calls.append(rung_requested)
        system._kernel_backend = object()

    _patch_spec(monkeypatch, fake_finish)
    system = _System()
    rung = evaluate._attach_algorithm_kernel_backend(
        system, _Coordinate("c"), _Task(), "cpu", {}, requested="kernel"
    )
    assert rung == "kernel"
    assert calls == ["kernel"]


def test_unavailable_kernel_request_falls_back_to_reference(monkeypatch) -> None:
    """A rung the spec does not have records reference, never a silent kernel."""

    def failing_finish(_system: _System, _spec: object, _rung: str) -> None:
        raise ValueError("no kernel rung")

    _patch_spec(monkeypatch, failing_finish)
    system = _System()
    rung = evaluate._attach_algorithm_kernel_backend(
        system, _Coordinate("c"), _Task(), "cpu", {}, requested="kernel"
    )
    assert rung == "reference"
    assert system._kernel_backend is None


class _MomentumBackend:
    supports_momentum = True


def _euclidean_momentum_system() -> _System:
    return _System(SimpleNamespace(momentum=0.9, update_type="euclidean"))


def test_momentum_detaches_a_backend_without_the_buffer(monkeypatch) -> None:
    """Euclidean momentum on a plain-SGD backend detaches to reference (TODO137)."""

    def fake_finish(system: _System, _spec: object, _rung: str) -> None:
        system._kernel_backend = object()

    _patch_spec(monkeypatch, fake_finish)
    system = _euclidean_momentum_system()
    rung = evaluate._attach_algorithm_kernel_backend(
        system, _Coordinate("mom-incapable"), _Task(), "cpu", {}
    )
    assert rung == "reference"
    assert system.detached == 1
    assert system._kernel_backend is None


def test_momentum_attaches_a_declaring_backend(monkeypatch) -> None:
    """A backend declaring heavy-ball support keeps the rung under momentum."""

    def fake_finish(system: _System, _spec: object, _rung: str) -> None:
        system._kernel_backend = _MomentumBackend()

    _patch_spec(monkeypatch, fake_finish)
    system = _euclidean_momentum_system()
    rung = evaluate._attach_algorithm_kernel_backend(
        system, _Coordinate("mom-capable"), _Task(), "cpu", {}
    )
    assert rung == "kernel"
    assert system.detached == 0


def test_non_euclidean_update_refuses_before_dispatch(monkeypatch) -> None:
    """Adam-family step semantics never match the kernel's plain SGD (TODO137)."""
    calls: list[str] = []

    def fake_finish(system: _System, _spec: object, rung: str) -> None:
        calls.append(rung)
        system._kernel_backend = _MomentumBackend()

    _patch_spec(monkeypatch, fake_finish)
    system = _System(SimpleNamespace(momentum=0.9, update_type="adam"))
    rung = evaluate._attach_algorithm_kernel_backend(
        system, _Coordinate("adam-cell"), _Task(), "cpu", {}
    )
    assert rung == "reference"
    assert calls == []


def test_identical_zero_steps_pass_the_parity_compare() -> None:
    """Zero-vs-zero agrees exactly; zero-vs-nonzero still refuses (TODO137)."""
    spec = _AlgorithmSpec()
    zeros = torch.zeros(4)
    moved = torch.tensor([0.1, 0.0, 0.0, 0.0])
    assert evaluate._compare_deltas(spec, zeros, zeros.clone())
    assert not evaluate._compare_deltas(spec, zeros, moved)
    assert not evaluate._compare_deltas(spec, moved, zeros.clone())


class _DrawSystem:
    """One-parameter composed system for the step-parity probe."""

    def __init__(self) -> None:
        self.geometry = SimpleNamespace(
            params={"0.weight": torch.nn.Parameter(torch.zeros(2))}
        )
        self._kernel_backend: object | None = None
        self.substrate = self.dynamics = self.credit = self.update = None

    def detach_kernel_backend(self) -> None:
        self._kernel_backend = None

    def attach_kernel_backend(self, backend: object) -> None:
        self._kernel_backend = backend


class _DrawBackend:
    """Kernel side drawing the same ambient-RNG scalar as the reference."""

    def __init__(self, system: _DrawSystem) -> None:
        self._system = system

    def train_step(self, _x: torch.Tensor, _y: torch.Tensor) -> dict[str, float]:
        with torch.no_grad():
            self._system.geometry.params["0.weight"] += torch.rand(())
        return {"loss": 0.0}


def test_step_parity_replays_the_rng_snapshot_for_the_kernel_side(monkeypatch) -> None:
    """Both probe sides start from one stream position (TODO137 Phase 8).

    A stochastic step draws Bernoulli spikes from the ambient generator;
    without replay the kernel side samples the next stream position and
    the probe compares two different steps. The gate snapshots before
    the reference step and restores before the kernel step, so a kernel
    consuming draws in the reference's order matches exactly.
    """
    import computronium.core.pipeline as pipeline_module

    def fake_reference_step(
        _substrate, geometry, _dynamics, _credit, _update, _x, _y, **_kwargs
    ) -> dict[str, float]:
        with torch.no_grad():
            geometry.params["0.weight"] += torch.rand(())
        return {}

    monkeypatch.setattr(pipeline_module, "run_train_step", fake_reference_step)
    system = _DrawSystem()
    backend = _DrawBackend(system)
    system._kernel_backend = backend
    torch.manual_seed(3)
    matches = evaluate._check_step_parity(
        system,
        backend,
        SimpleNamespace(id="algorithm.fake"),
        torch.zeros(1, 2),
        torch.zeros(1, dtype=torch.long),
    )
    assert matches
