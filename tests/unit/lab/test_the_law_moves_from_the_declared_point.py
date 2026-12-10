"""Lock (TODO131 W11): the law moves from the declared point, and its evidence.

A knob belongs to the primitive that declares it (`space.arm`), so an arm
whose only declared move is `update` carries the moved rule's own step, not
the ladder point's stale draw. Measured 2026-12-10 at `breast_cancer`:
moving from the arm's own box (noise 0.640, init 0.004, feedback 0.122)
left five arms at the bar on every seed; the declared point read
0.9474-0.9649 at the same seeds and closed 28 arms on five cells.

The closure's evidence must postdate the defect: a row measured before the
defect existed is not its repair, so the lane names the seed it cannot
cover instead of closing on it (the audit reopens a predating close).
"""

from __future__ import annotations

from computronium.lab import cli
from computronium.lab.cell import CellResult, CellSpec
from computronium.lab.defects import Defect
from computronium.lab.space import Box, declared_step_size


def _below(box: Box) -> Defect:
    return Defect(
        task="breast_cancer",
        box=box.to_dict(),
        cause="ok",
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task breast_cancer",
    )


def _row(box: Box, seed: int, created: str) -> CellResult:
    return CellResult(
        spec=CellSpec(box=box, task="breast_cancer", seed=seed, epochs=1),
        status="ok",
        metrics={"val_acc": 0.95},
        ruler="val_acc",
        direction="maximize",
        bar=0.6316,
        created=created,
    )


def _stale() -> Box:
    return Box(
        params=(
            ("credit.feedback_scale", 0.1223),
            ("dynamics.convergence_threshold", 0.006),
            ("geometry.init_scale", 0.0037),
            ("substrate.noise_level", 0.6399),
            ("update.step_size", 0.0012),
        )
    )


def test_an_arm_moves_from_the_declared_point_not_its_own_knobs() -> None:
    reference = Box(params=(("update.step_size", 0.1),))
    stale = _stale()

    arms = cli._law_arms([_below(stale)], {"update": "ortho_adam"}, reference)

    moved = next(iter(arms.values()))[0]
    assert moved.update == "ortho_adam"
    assert moved.params_dict() == {
        "update.step_size": declared_step_size("ortho_adam") or 0.0
    }
    assert moved != stale


def test_two_arms_moving_the_same_axis_are_one_moved_box() -> None:
    reference = Box(params=(("update.step_size", 0.1),))
    arms = cli._law_arms(
        [_below(_stale()), _below(reference.with_(params={"update.step_size": 1e-5}))],
        {"update": "ortho_adam"},
        reference,
    )

    assert len(arms) == 1
    assert len(next(iter(arms.values()))[1]) == 2


def test_an_arm_already_at_the_declared_point_is_not_a_job() -> None:
    reference = Box(params=(("update.step_size", 0.1),))

    assert cli._law_arms([_below(reference)], {"update": "euclidean"}, reference) == {}


def test_the_evidence_drops_a_row_that_predates_the_defect() -> None:
    moved = Box(update="ortho_adam")
    rows = [
        _row(moved, 0, "2026-12-09T19:06:05"),
        _row(moved, 1, "2026-12-10T22:52:02"),
    ]

    kept = cli._retests(rows, moved, "2026-12-10T00:33:15")

    assert [row.spec.seed for row in kept] == [1]
