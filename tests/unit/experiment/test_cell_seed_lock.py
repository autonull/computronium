"""A cell's weights are its seed's, not its position's (TODO120 C6).

The compose path's first call in a process draws RNG that no cell declared:
measured 2026-12-05 at the vision base box (L0, 1 epoch, 375 batches, seed 0),
the first cell reported 0.523 where every later cell reported 0.3152, and a
1-batch warm-up moved the first to 0.3152. ``_warm_composition`` spends that
first draw outside the cell's seeding, so ``seed -> compose`` is the only path
to a cell's weights and the first point of a ladder is comparable to its
others (the same seed composed to 2.972665 then 11.941849 before the fix).
"""

from __future__ import annotations


def test_the_compose_path_is_warmed_once_per_process(monkeypatch) -> None:
    """A warm-up per cell would reset the draw it exists to spend."""
    from computronium.experiment.kernel import evaluate

    calls: list[int] = []
    monkeypatch.setattr(evaluate, "_WARMED", set())
    monkeypatch.setattr(
        evaluate, "_compose_cell", lambda *_args, **_kw: calls.append(1)
    )
    evaluate._warm_composition(None, None, None, 0, None)  # type: ignore[arg-type]
    evaluate._warm_composition(None, None, None, 0, None)  # type: ignore[arg-type]
    assert calls == [1]
    assert "compose" in evaluate._WARMED
