"""The lab's rung 0: is it wired?

Cheapest falsifier first. A cell that composes, forwards, steps and moves a
number is wired; a cell that fails is a defect with a named mechanism, never a
verdict. One 2-epoch, 1-batch cell is the whole cost.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.lab.cell import CellResult, CellSpec

__all__ = ["Wiring", "compatibility_rule", "update_moved", "wiring"]

STEP_CELLS = 2


@dataclass(frozen=True, slots=True)
class Wiring:
    """Rung 0's answer: the gates that passed and the first that did not."""

    spec: CellSpec
    result: CellResult
    legal: bool
    composed: bool
    forward_ok: bool
    moved: bool
    error_blind: bool
    failures: tuple[str, ...]

    @property
    def wired(self) -> bool:
        """Whether every rung-0 gate passed."""
        return not self.failures


def update_moved(curve: Sequence[dict[str, float]]) -> bool:
    """Whether the loss moved across the probe's epochs.

    A zero update is a defect: the law ran, the loss is finite, and the
    number did not move. The rule is the curve, not a re-run.
    """
    if len(curve) < STEP_CELLS:
        return False
    return curve[0].get("train_loss") != curve[-1].get("train_loss")


def compatibility_rule(spec: CellSpec) -> str | None:
    """The declared space's own refusal for this box, else ``None``.

    One home: ``search_space.task_refusal`` is the four rules, including
    the geometry × task-shape rule. A second table here missed that rule,
    so the free read admitted ``conv`` on a flat task and the trainer
    refused it 5/5 (measured 2026-12-11, spiral: five cells spent on a
    refusal the free read should have named).
    """
    from computronium.experiment.kernel import search_space
    from computronium.experiment.kernel.evaluate import task_shape
    from computronium.lab.cell import _coordinate

    return search_space.task_refusal(
        _coordinate(spec), task_shape(spec.task, spec.device), spec.task
    )


def wiring(spec: CellSpec) -> Wiring:
    """Run one cheap cell and answer rung 0 with its own numbers.

    The probe runs at L1: the per-epoch curve is emitted there, and a zero
    update is only visible across epochs. The schedule is otherwise the
    caller's, so the box and the seed are still the ones it named.
    """
    from dataclasses import replace

    from computronium.core.system_trainer.spec import error_blind_credit
    from computronium.lab.cell import run_cell

    spec = replace(spec, fidelity="L1")
    error_blind = error_blind_credit(spec.box.credit)
    refusal = compatibility_rule(spec)
    if refusal is not None:
        result = run_cell(spec)
        return Wiring(
            spec=spec,
            result=result,
            legal=False,
            composed=result.status == "ok",
            forward_ok=False,
            moved=False,
            error_blind=error_blind,
            failures=(refusal,),
        )
    result = run_cell(spec)
    if result.status != "ok":
        return Wiring(
            spec=spec,
            result=result,
            legal=True,
            composed=False,
            forward_ok=False,
            moved=False,
            error_blind=error_blind,
            failures=(result.error or result.status,),
        )
    curve = result.curve
    moved = len(curve) >= STEP_CELLS and curve[0].get("train_loss") != curve[-1].get(
        "train_loss"
    )
    loss = result.metrics.get("train_loss")
    forward_ok = loss is not None and result.param_count > 0
    failures: list[str] = []
    if not forward_ok:
        failures.append("the cell produced no finite train_loss or no parameters")
    if not moved:
        failures.append(f"the update did not move train_loss across {STEP_CELLS} steps")
    return Wiring(
        spec=spec,
        result=result,
        legal=True,
        composed=True,
        forward_ok=forward_ok,
        moved=moved,
        error_blind=error_blind,
        failures=tuple(failures),
    )
