"""The lab's triage: a low cell is a defect probe before it is a verdict.

Rung 0 and 1 answer "is it wired" and "does it train". A cell that fails
either is a defect with a named mechanism and the test that holds it; a cell
that passes is a coordinate, not an algorithm verdict. A capability gap is a
missing primitive or feature, with its task family and its price.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from computronium.lab.cell import CellResult

__all__ = ["Triage", "rule_named", "triage"]

GAP_TOKENS = ("not implemented", "unavailable", "unsupported", "no module")
TEST_DIR = "tests/unit/lab"
#: The quarantine's one lock: the refusal names its rule, and the judge
#: calls that refusal ``illegal`` instead of a training defect.
QUARANTINE_LOCK = f"{TEST_DIR}/test_an_illegal_box_is_quarantined.py"


@dataclass(frozen=True, slots=True)
class Triage:
    """One classification: the mechanism, the probe and the lock to write."""

    kind: Literal[
        "defect",
        "capability_gap",
        "coordinate",
        "illegal",
        "unattributed",
        "instrument",
    ]
    reason: str
    mechanism: str | None = None
    probe: str | None = None
    test: str | None = None

    @property
    def is_work(self) -> bool:
        """Whether the row names work: a defect, a gap or a quarantine."""
        return self.kind in {"defect", "capability_gap", "illegal"}

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "reason": self.reason,
            "mechanism": self.mechanism,
            "probe": self.probe,
            "test": self.test,
        }


def _test_for(mechanism: str) -> str:
    slug = "".join(
        character if character.isalnum() else "_" for character in mechanism.lower()
    )[:48]
    return f"{TEST_DIR}/test_defect_{slug}.py"


def rule_named(message: str) -> str | None:
    """The structural void rule a refusal names, if the message names one.

    A refused box is not a failed measurement: the law never ran, so the
    training probe can never pass and the retest is the refusal itself.
    The rule is read from the one registry, never from a message pattern.
    """
    from computronium.experiment.schema.registries import (
        CONSTRAINTS_REGISTRY,
        ConstraintKind,
    )
    from computronium.experiment.schema.seed_registries import seed_all_registries

    seed_all_registries()
    name = message.partition(":")[0].strip()
    spec = CONSTRAINTS_REGISTRY.get(name)
    if spec is None or spec.kind is not ConstraintKind.VOID:
        return None
    return name


def _status_triage(result: CellResult) -> Triage | None:
    """Classify a cell that did not complete: instrument, timeout, crash, error."""
    from computronium.experiment.schema.record import FailureCause

    if result.cause == FailureCause.INSTRUMENT:
        return Triage(
            "instrument",
            reason=(result.error or "the instrument failed")[:200],
            mechanism="the instrument, not the law: device memory or driver",
            probe="uv run comp pilot --task "
            + result.spec.task
            + " --workers 1 --seeds 1",
        )
    if result.status == "timeout":
        return Triage(
            "defect",
            reason=f"no result within {result.spec.timeout_s:g} s",
            mechanism="the cell's cost model / watchdog",
            probe="uv run comp pilot --task " + result.spec.task,
            test=f"{TEST_DIR}/test_pilot.py::test_a_watchdog_is_twice_the_price",
        )
    if result.status == "crash":
        return Triage(
            "defect",
            reason=result.error or "the worker died",
            mechanism=f"the worker process (exit {result.exit_code})",
            probe="uv run comp preflight --task " + result.spec.task,
            test=f"{TEST_DIR}/test_triage.py::test_a_crash_names_the_worker",
        )
    if result.status != "error":
        return None
    return _error_triage(result)


def _error_triage(result: CellResult) -> Triage:
    """Classify a raised cell: a refusal is illegal, a message is its own."""
    message = result.error or ""
    rule = rule_named(message)
    if rule is not None:
        # The law never ran: this is the freeze's refusal, so the action is
        # a quarantine of the box, not a training probe that cannot pass.
        return Triage(
            "illegal",
            reason=message[:200],
            mechanism=rule,
            probe="uv run comp triage --task " + result.spec.task,
            test=QUARANTINE_LOCK,
        )
    if any(token in message.lower() for token in GAP_TOKENS):
        return Triage(
            "capability_gap",
            reason=message[:200],
            mechanism=message[:120],
            probe="uv run comp probe --task " + result.spec.task,
            test=_test_for(message[:40] or "capability"),
        )
    return Triage(
        "defect",
        reason=message[:200],
        mechanism=message[:120] or "the cell raised",
        probe="uv run comp probe --task " + result.spec.task,
        test=_test_for(message[:40] or "cell_error"),
    )


def _score_triage(  # ruff: ignore[too-many-return-statements] - one branch per triage row
    result: CellResult,
    *,
    rung: int,
    error_blind: bool,
    variance: float | None,
    margin: float | None,
) -> Triage:
    """Classify a completed cell by its ruler against the task's bar."""
    from computronium.lab.report import metric_for

    if result.epochs < result.spec.epochs:
        return Triage(
            "unattributed",
            reason=(
                f"{result.epochs}/{result.spec.epochs} epochs; the clock, not the law"
            ),
            probe="uv run comp pilot --task " + result.spec.task,
        )
    if result.bar is None:
        return Triage(
            "defect",
            reason="the cell has no ruler to read",
            mechanism="the gate has no metric bar for this task/ruler",
            probe="uv run comp status",
            test=f"{TEST_DIR}/test_ruler.py::test_every_task_has_a_bar",
        )
    value = result.score(result.ruler or metric_for(result.spec.task))
    if value is None:
        return Triage(
            "defect",
            reason=f"the payload does not carry {result.ruler!r}",
            mechanism="the evaluator did not emit the declared ruler",
            probe="uv run comp probe --task " + result.spec.task,
            test=f"{TEST_DIR}/test_ruler.py::test_the_payload_carries_its_ruler",
        )
    above = value > result.bar if result.direction == "maximize" else value < result.bar
    if variance is not None and margin is not None and variance > 2.0 * margin:
        return Triage(
            "coordinate",
            reason=(
                f"spread {variance:.4f} is above 2 x margin {margin:.4f}: "
                "n is insufficient"
            ),
        )
    if above:
        return Triage(
            "coordinate",
            reason=f"{result.ruler}={value:.4f} clears the bar {result.bar:.4f}",
        )
    if error_blind:
        return Triage(
            "coordinate",
            reason=(
                f"{result.ruler}={value:.4f} at chance is the credit's "
                "contract; viability is a non-zero update"
            ),
        )
    if rung <= 1:
        return Triage(
            "defect",
            reason=(
                f"{result.ruler}={value:.4f} is at or below the bar "
                f"{result.bar:.4f} at rung {rung}"
            ),
            mechanism="the law on this task: update, label channel or shape",
            probe="uv run comp probe --task " + result.spec.task,
            test=f"{TEST_DIR}/test_triage.py::test_at_the_bar_is_a_defect_at_rung_one",
        )
    return Triage(
        "defect",
        reason=(
            f"best point {result.ruler}={value:.4f} is below the bar "
            f"{result.bar:.4f}; the ladder cannot decide"
        ),
        mechanism="the law's best declared point on this task",
        probe="uv run comp ladder --task " + result.spec.task,
        test=f"{TEST_DIR}/test_triage.py::test_below_the_best_point_is_a_defect",
    )


def triage(
    result: CellResult,
    *,
    rung: int = 1,
    error_blind: bool | None = None,
    variance: float | None = None,
    margin: float | None = None,
) -> Triage:
    """Classify one cell: defect, capability gap, coordinate, or unattributed.

    Args:
        result: The measured cell.
        rung: The rung that produced it; 0 and 1 are defect probes.
        error_blind: Whether the credit's contract reads no error (chance is
            its contract); the credit's own declaration answers when ``None``.
        variance: The seed spread, when the row is an aggregate.
        margin: The material effect; a spread above ``2 * margin`` is an
            insufficient n, not a mechanism.

    Returns:
        A :class:`Triage`; a defect carries its mechanism and its probe.
    """
    from computronium.core.system_trainer.spec import error_blind_credit

    status = _status_triage(result)
    if status is not None:
        return status
    blind = (
        error_blind_credit(result.spec.box.credit)
        if error_blind is None
        else error_blind
    )
    return _score_triage(
        result, rung=rung, error_blind=blind, variance=variance, margin=margin
    )
