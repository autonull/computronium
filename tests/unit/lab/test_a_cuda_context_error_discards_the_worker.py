"""Lock (TODO128 R0 follow-up): a poisoned CUDA context costs one row.

Measured 2026-12-08 (sweep128): one cell's device-side assert left the
single worker's context sticky-dead (error 710); the pool kept
scheduling into it, and the next 825 cells — the rest of copy_task and
all of breast_cancer — instant-failed at ``epochs=0`` with no cause
named. A result whose error names a CUDA-context fault discards the
pool: the trigger row stands as its own verdict, the next cell runs
on a fresh worker, and an ordinary error respawns nothing.
"""

from __future__ import annotations

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.pool import Pool
from computronium.lab.space import Box

_ASSERT_TEXT = "Training failed: CUDA error: device-side assert triggered\n"
_STICKY_TEXT = (
    "AcceleratorError: CUDA error: device-side assert triggered\n"
    "Sticky error detected\nReturning 710 (CUDA_ERROR_ASSERT)\n"
)


class _FakeFuture:
    def __init__(self, result: CellResult) -> None:
        self._result = result

    def result(self, timeout: float | None = None) -> CellResult:
        return self._result


class _FakePool:
    """A pebble-shaped pool handing out preset results in order."""

    def __init__(self, results: list[CellResult]) -> None:
        self._results = list(results)
        self.stopped = False

    def schedule(
        self, fn: object, args: tuple[object, ...] = (), timeout: float | None = None
    ) -> _FakeFuture:
        return _FakeFuture(self._results.pop(0))

    def stop(self) -> None:
        self.stopped = True

    def join(self) -> None:
        pass


def _spec(seed: int) -> CellSpec:
    return CellSpec(box=Box(), task="xor", seed=seed, timeout_s=60)


def _error(spec: CellSpec, text: str, cause: str | None) -> CellResult:
    return CellResult(spec=spec, status="error", error=text, cause=cause)


def _ok(spec: CellSpec) -> CellResult:
    return CellResult(spec=spec, status="ok", metrics={"val_acc": 0.5})


def _pool_with(pool: Pool, preset: list[list[CellResult]]) -> list[_FakePool]:
    """Swap the pool factory: each creation hands out the next preset pool."""
    created: list[_FakePool] = []
    presets = iter(preset)

    def factory(specs: list[CellSpec]) -> _FakePool:
        if pool._pool is not None:
            return pool._pool  # type: ignore[return-value]
        fake = _FakePool(next(presets))
        created.append(fake)
        pool._pool = fake  # type: ignore[assignment]
        return fake

    pool._ensure_pool = factory  # type: ignore[method-assign]
    return created


def test_a_cuda_context_error_discards_the_worker() -> None:
    specs = [_spec(seed) for seed in (1, 2, 3)]
    trigger = _error(specs[0], _ASSERT_TEXT, "runtime_error")
    fallout = _error(specs[1], _STICKY_TEXT, "instrument")
    pool = Pool(workers=1)
    created = _pool_with(
        pool,
        [[trigger, fallout, fallout], [_ok(specs[1]), _ok(specs[2])]],
    )

    results = list(pool.map(specs))

    assert [result.status for result in results] == ["error", "ok", "ok"]
    assert results[0].cause == "runtime_error"
    assert len(created) == 2
    assert created[0].stopped


def test_an_ordinary_error_respawns_nothing() -> None:
    specs = [_spec(seed) for seed in (1, 2)]
    pool = Pool(workers=1)
    created = _pool_with(
        pool,
        [[_error(specs[0], "RuntimeError: mat1 and mat2 shapes", None), _ok(specs[1])]],
    )

    results = list(pool.map(specs))

    assert [result.status for result in results] == ["error", "ok"]
    assert len(created) == 1
    assert not created[0].stopped
