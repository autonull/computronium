"""Lock W2: a dead pool is a fresh pool, not a cell's failure.

Measured 2026-12-10 (`results/lab/todo130/run.log`): 499 schedules met a
pool whose manager had died and the campaign wrote
``RuntimeError: Unexpected error within the Pool`` as the cell's own row.
The box was never scheduled, so the row is an instrument failure, not a
measurement: the dead pool is discarded and the same spec is submitted to
a fresh one, which is what measures the cell.
"""

from __future__ import annotations

import pytest

from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.pool import Pool
from computronium.lab.space import Box

_DEAD = "Unexpected error within the Pool"


class _FakeFuture:
    def __init__(self, result: CellResult | None, error: Exception | None) -> None:
        self._result = result
        self._error = error

    def result(self, timeout: float | None = None) -> CellResult:
        if self._error is not None:
            raise self._error
        assert self._result is not None
        return self._result


class _FakePool:
    """A pebble-shaped pool that dies at its first schedule, or hands a row."""

    def __init__(self, *, dies: bool, result: CellResult) -> None:
        self._dies = dies
        self._result = result
        self.stopped = False
        self.scheduled = 0

    def schedule(
        self, fn: object, args: tuple[object, ...] = (), timeout: float | None = None
    ) -> _FakeFuture:
        self.scheduled += 1
        if self._dies:
            raise RuntimeError(_DEAD)
        return _FakeFuture(self._result, None)

    def stop(self) -> None:
        self.stopped = True

    def join(self) -> None:
        pass


def _spec(seed: int) -> CellSpec:
    return CellSpec(box=Box(), task="xor", seed=seed, timeout_s=60)


def _ok(spec: CellSpec) -> CellResult:
    return CellResult(spec=spec, status="ok", metrics={"val_acc": 0.5})


def _pool_with(pool: Pool, presets: list[_FakePool]) -> list[_FakePool]:
    """Swap the pool factory: a discarded pool is not handed out again."""
    created: list[_FakePool] = []
    remaining = iter(presets)

    def factory(specs: list[CellSpec]) -> _FakePool:
        if pool._pool is not None:
            return pool._pool  # type: ignore[return-value]
        fake = next(remaining)
        created.append(fake)
        pool._pool = fake  # type: ignore[assignment]
        return fake

    pool._ensure_pool = factory  # type: ignore[method-assign]
    return created


def test_a_dead_pool_is_discarded_and_the_cell_is_measured() -> None:
    spec = _spec(0)
    pool = Pool(workers=1)
    created = _pool_with(
        pool,
        [
            _FakePool(dies=True, result=_ok(spec)),
            _FakePool(dies=False, result=_ok(spec)),
        ],
    )
    rows = list(pool.map([spec]))
    assert [row.status for row in rows] == ["ok"]
    assert created[0].stopped
    assert not created[1].stopped


def test_a_pool_that_dies_twice_names_the_failure() -> None:
    spec = _spec(0)
    pool = Pool(workers=1)
    created = _pool_with(
        pool,
        [
            _FakePool(dies=True, result=_ok(spec)),
            _FakePool(dies=True, result=_ok(spec)),
        ],
    )
    rows = list(pool.map([spec]))
    assert [row.status for row in rows] == ["error"]
    assert rows[0].error is not None
    assert _DEAD in rows[0].error
    assert created[1].stopped


@pytest.mark.parametrize("seed", [0, 1])
def test_a_healthy_pool_schedules_once(seed: int) -> None:
    spec = _spec(seed)
    pool = Pool(workers=1)
    created = _pool_with(pool, [_FakePool(dies=False, result=_ok(spec))])
    rows = list(pool.map([spec]))
    assert [row.status for row in rows] == ["ok"]
    assert created[0].scheduled == 1
