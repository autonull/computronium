"""Hyperband bracket under a total budget (TODO116, H4).

A bracket is a schedule, not a mechanism claim: it returns the best
configuration it measured and what the search cost. The promotion rule, the
per-rung prices and the total budget are declared by the pre-registration
before the first cell, so a bracket cannot promote a population it did not
measure and cannot overrun a budget it did not price.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import ceil
from typing import TYPE_CHECKING, Any, Literal, Protocol

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "BracketResult",
    "BracketStatus",
    "CellResult",
    "HyperbandArm",
    "HyperbandBracket",
    "Rung",
    "RungResult",
    "run_bracket",
]

BracketStatus = Literal["completed", "budget-exhausted", "defect"]


class CellEvaluator(Protocol):
    """Evaluate one arm at one rung; a measured cell or a named defect."""

    def __call__(
        self, arm: HyperbandArm, fidelity: str, epochs: int
    ) -> Mapping[str, Any]: ...


@dataclass(frozen=True, slots=True)
class Rung:
    """One fidelity rung: its level name and the epochs it trains."""

    fidelity: str
    epochs: int


@dataclass(frozen=True, slots=True)
class HyperbandArm:
    """One configuration of the cleared credit, with the box it declares."""

    name: str
    box: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CellResult:
    """What one arm did at one rung."""

    arm: str
    fidelity: str
    epochs: int
    status: str
    val_acc: float | None
    walltime_s: float | None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class RungResult:
    """One completed rung: every cell, the promotions, and its best arm."""

    fidelity: str
    epochs: int
    cells: tuple[CellResult, ...]
    promoted: tuple[str, ...]
    best: str | None


@dataclass(frozen=True, slots=True)
class BracketResult:
    """The bracket's verdict: best configuration, cost, and where it stopped."""

    status: BracketStatus
    rungs: tuple[RungResult, ...]
    best: CellResult | None
    spent_s: float
    remaining_s: float
    stop_reason: str | None = None


@dataclass(frozen=True, slots=True)
class HyperbandBracket:
    """The pre-registered bracket: arms, rungs, prices, budget, promotion rule."""

    arms: tuple[HyperbandArm, ...]
    rungs: tuple[Rung, ...]
    prices_s: Mapping[str, float]
    budget_s: float
    reduction_factor: int = 3
    floor: int = 3

    def __post_init__(self) -> None:
        self._validate_population()
        self._validate_rungs()

    def _validate_population(self) -> None:
        if not self.arms:
            msg = "a bracket needs at least one arm"
            raise ValueError(msg)
        if not self.rungs:
            msg = "a bracket needs at least one rung"
            raise ValueError(msg)
        if self.reduction_factor < 2:
            msg = f"reduction_factor must be >= 2, got {self.reduction_factor}"
            raise ValueError(msg)
        if self.floor < 1:
            msg = f"promotion floor must be >= 1, got {self.floor}"
            raise ValueError(msg)
        if self.budget_s <= 0:
            msg = f"budget must be positive, got {self.budget_s}"
            raise ValueError(msg)
        if len({arm.name for arm in self.arms}) != len(self.arms):
            msg = "arm names must be unique"
            raise ValueError(msg)

    def _validate_rungs(self) -> None:
        epochs = [rung.epochs for rung in self.rungs]
        if epochs != sorted(set(epochs)):
            msg = f"rungs must strictly increase in epochs, got {epochs}"
            raise ValueError(msg)
        unpriced = [r.fidelity for r in self.rungs if r.fidelity not in self.prices_s]
        if unpriced:
            msg = f"rungs without a declared price: {unpriced}"
            raise ValueError(msg)
        for rung in self.rungs:
            if self.prices_s[rung.fidelity] <= 0:
                msg = f"price for {rung.fidelity} must be positive"
                raise ValueError(msg)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> HyperbandBracket:
        """Read and validate a committed pre-registration."""
        return cls(
            arms=tuple(
                HyperbandArm(name=str(arm["name"]), box=dict(arm.get("box") or {}))
                for arm in data["arms"]
            ),
            rungs=tuple(
                Rung(fidelity=str(rung["fidelity"]), epochs=int(rung["epochs"]))
                for rung in data["rungs"]
            ),
            prices_s={
                str(level): float(price) for level, price in data["prices_s"].items()
            },
            budget_s=float(data["budget_s"]),
            reduction_factor=int(data.get("reduction_factor", 3)),
            floor=int(data.get("floor", 3)),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize the bracket for the pre-registration file."""
        return {
            "arms": [{"name": arm.name, "box": dict(arm.box)} for arm in self.arms],
            "rungs": [
                {"fidelity": rung.fidelity, "epochs": rung.epochs}
                for rung in self.rungs
            ],
            "prices_s": dict(self.prices_s),
            "budget_s": self.budget_s,
            "reduction_factor": self.reduction_factor,
            "floor": self.floor,
        }

    def promote_count(self, n: int) -> int:
        """The top fraction with the declared floor, never more than measured."""
        return min(n, max(self.floor, ceil(n / self.reduction_factor)))


def _rank(
    cells: tuple[CellResult, ...] | list[CellResult], order: Mapping[str, int]
) -> list[CellResult]:
    """Measured cells by descending val_acc; a tie goes to the declared order.

    A tie is not a change: the pre-registered arm order decides it, never a
    lexicographic arm name (``feedback_scale=1`` sorts before
    ``feedback_scale=10`` and would publish an arbitrary winner).
    """
    measured = [
        cell for cell in cells if cell.status == "measured" and cell.val_acc is not None
    ]
    return sorted(
        measured,
        key=lambda cell: (-(cell.val_acc or 0.0), order.get(cell.arm, len(order))),
    )


def _cell(arm: str, rung: Rung, measured: Mapping[str, Any]) -> CellResult:
    """Freeze one evaluator result; a missing walltime is zero cost, not a guess."""
    walltime = measured.get("walltime_s")
    val_acc = measured.get("val_acc")
    reason = measured.get("reason")
    return CellResult(
        arm=arm,
        fidelity=rung.fidelity,
        epochs=rung.epochs,
        status=str(measured.get("status", "defect")),
        val_acc=None if val_acc is None else float(val_acc),
        walltime_s=None if walltime is None else float(walltime),
        reason=None if reason is None else str(reason),
    )


def _best(
    rungs: tuple[RungResult, ...] | list[RungResult], order: Mapping[str, int]
) -> CellResult | None:
    """The best measured cell at the highest completed fidelity."""
    for rung in reversed(rungs):
        ranked = _rank(rung.cells, order)
        if ranked:
            return ranked[0]
    return None


def run_bracket(bracket: HyperbandBracket, evaluate: CellEvaluator) -> BracketResult:
    """Run the declared bracket under its total budget.

    Args:
        bracket: The pre-registered arms, rungs, prices, budget and rule.
        evaluate: One call per cell; returns a measured or defective cell.

    Returns:
        The bracket's verdict: completed, budget-exhausted, or a defect.
    """
    candidates = list(bracket.arms)
    by_name = {arm.name: arm for arm in bracket.arms}
    order = {arm.name: index for index, arm in enumerate(bracket.arms)}
    spent = 0.0
    completed: list[RungResult] = []
    for rung in bracket.rungs:
        cells: list[CellResult] = []
        for arm in candidates:
            price = bracket.prices_s[rung.fidelity]
            if spent + price > bracket.budget_s:
                return BracketResult(
                    status="budget-exhausted",
                    rungs=tuple(completed),
                    best=_best(completed, order),
                    spent_s=spent,
                    remaining_s=bracket.budget_s - spent,
                    stop_reason=(
                        f"{rung.fidelity} cell for {arm.name} would spend "
                        f"{spent + price:.1f} s of {bracket.budget_s:.1f} s"
                    ),
                )
            cell = _cell(arm.name, rung, evaluate(arm, rung.fidelity, rung.epochs))
            spent += cell.walltime_s or 0.0
            cells.append(cell)
        ranked = _rank(cells, order)
        if not ranked:
            return BracketResult(
                status="defect",
                rungs=tuple(completed),
                best=_best(completed, order),
                spent_s=spent,
                remaining_s=bracket.budget_s - spent,
                stop_reason=f"{rung.fidelity}: no cell measured",
            )
        promoted = ranked[: bracket.promote_count(len(ranked))]
        completed.append(
            RungResult(
                fidelity=rung.fidelity,
                epochs=rung.epochs,
                cells=tuple(cells),
                promoted=tuple(cell.arm for cell in promoted),
                best=ranked[0].arm,
            )
        )
        candidates = [by_name[cell.arm] for cell in promoted]
    return BracketResult(
        status="completed",
        rungs=tuple(completed),
        best=_best(completed, order),
        spent_s=spent,
        remaining_s=bracket.budget_s - spent,
    )
