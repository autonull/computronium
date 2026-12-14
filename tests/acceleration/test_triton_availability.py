"""One meaning for "the triton rung is available here, now" (TODO36 §4.2).

The point of these tests is that an *unlaunchable* kernel reports unavailable.
Before this module existed, the per-module triton flags were `True` on
this box while 12 of the 17 kernels they guarded could not compile — the flags
answered "is triton importable", and every caller read them as "will this run".

§4.5 then wrote a specification for each of those 12 and all 17 now compile, so
the demonstration this file used to give from the real tree — a family with a
broken kernel reporting unavailable — is no longer available *by accident*. It is
now injected instead: :func:`test_a_family_whose_kernel_does_not_compile_reports_unavailable`
marks one family broken and reads the flag, which is a stronger test than the old
one because it cannot rot into a tautology.
"""

import importlib
import inspect

import pytest
import torch

from computronium.acceleration import availability
from computronium.acceleration.availability import (
    CompileState,
    KernelReport,
    compile_report,
    fixtures,
    regressions,
    triton_rung_available,
    triton_stack_available,
    unfixtured_kernels,
)
from computronium.acceleration.backends import TRITON_IMPORTED

requires_triton = pytest.mark.skipif(
    not TRITON_IMPORTED, reason="triton is not installed"
)
requires_cuda = pytest.mark.skipif(
    not torch.cuda.is_available(), reason="no CUDA device to compile on"
)


@requires_triton
@requires_cuda
def test_every_family_reports_available_when_every_kernel_compiles() -> None:
    """The measured state of the tree: every family with a fixture is available.

    This is the sentence §4.5's specifications changed. It was ``snn`` that used
    to be ``False`` here, with two STDP kernels that could not compile.
    """
    assert TRITON_IMPORTED, "the premise of this test is that triton is importable"
    assert triton_stack_available() is True
    unfixtured = {
        r.family for r in compile_report() if r.state is not CompileState.COMPILES
    }
    assert unfixtured == set()
    for family in ("snn", "fa", "pcalm", "pc", "hebbian", "ff", "tp"):
        assert triton_rung_available(family) is True


@requires_triton
@requires_cuda
def test_a_family_with_no_fixture_reports_unavailable() -> None:
    """TODO138 item 13: no measurement is not evidence.

    TP answered ``True`` on an empty report set, because the empty set
    short-circuited to "triton imports and a driver is active" — the P27
    fallback defect this function exists to replace, surviving inside the
    branch meant to replace it.
    """
    assert [r for r in compile_report() if r.family == "no_such_family"] == []
    assert triton_rung_available("no_such_family") is False


@requires_triton
@requires_cuda
def test_a_family_whose_kernel_does_not_compile_reports_unavailable(
    monkeypatch,
) -> None:
    """§4.2's done-when: a flag is ``False`` for a kernel that does not compile.

    Injected rather than found, so the property holds whatever the tree's kernels
    do next. A family is unavailable when *any* of its kernels fails, which is
    the whole claim: a half-working family is a family that will not run.
    """
    snn = next(f for f in fixtures() if f.family == "snn")
    monkeypatch.setitem(
        availability._STATE_CACHE,  # ruff: ignore[private-member-access]  (the cache is the measurement)
        snn.name,
        KernelReport(snn.name, "snn", CompileState.FAILS, "injected"),
    )
    assert triton_rung_available("snn") is False
    assert triton_rung_available("fa") is True


@requires_cuda
def test_no_triton_means_no_rung(monkeypatch) -> None:
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    assert triton_rung_available("fa") is False
    assert triton_stack_available() is False


def test_every_fixture_name_is_unique() -> None:
    names = [fixture.name for fixture in fixtures()]
    assert len(names) == len(set(names))


def test_fixture_names_match_their_modules() -> None:
    for fixture in fixtures():
        assert fixture.name == f"{fixture.module.rsplit('.', 1)[-1]}.{fixture.attr}"


@requires_triton
def test_census_is_closed() -> None:
    """No module-level triton kernel escapes the fixture table."""
    assert unfixtured_kernels() == ()


@requires_triton
def test_the_shared_kernel_module_is_covered_by_its_alias_rows() -> None:
    """TODO138 item 15: ``grid`` stays out of the census, and why.

    ``grid.batched_outer_kernel`` serves FA and TP; each aliases it by name and
    each alias row is a fixture, so the shared definition is discovered and
    measured twice. ``grid``'s other two kernels are inlined device helpers: no
    launch site runs them, ``store_2d`` takes index tensors ``tile_2d`` builds
    inside a kernel, and they compile inside every kernel that inlines them —
    here the fixtured Hebbian one. Adding ``grid`` to the census would force an
    allowlist row for those two, the vacuous count item 13 deleted.
    """
    from computronium.acceleration import grid
    from computronium.acceleration.hebbian_kernels import _hebbian_update_kernel

    shared = grid.batched_outer_kernel
    aliased = sum(
        getattr(importlib.import_module(f.module), f.attr) is shared for f in fixtures()
    )
    assert aliased == 2, "FA and TP each alias the shared kernel, one row each"
    assert "computronium.acceleration.grid" not in availability._KERNEL_MODULES  # ruff: ignore[private-member-access]  (the census module list is the claim)

    inlined = inspect.getsource(_hebbian_update_kernel.fn)
    for helper in (grid.tile_2d, grid.store_2d):
        assert helper is not shared
        assert f"grid.{helper.fn.__name__}(" in inlined


@requires_triton
@requires_cuda
def test_report_covers_every_fixture_exactly_once() -> None:
    assert [r.name for r in compile_report()] == [f.name for f in fixtures()]


@requires_cuda
def test_baseline_has_an_entry_for_every_fixture() -> None:
    baseline = availability._baseline()  # ruff: ignore[private-member-access]  (the recorded state is the point)
    assert set(baseline) == {fixture.name for fixture in fixtures()}
    assert set(baseline.values()) <= {state.value for state in CompileState}


@requires_cuda
def test_no_regression_from_the_recorded_baseline() -> None:
    assert regressions() == ()


@requires_cuda
def test_cli_check_passes() -> None:
    assert availability.main(["--check"]) == 0


def test_cli_rejects_nothing_and_parses() -> None:
    assert availability.main([]) == 0
