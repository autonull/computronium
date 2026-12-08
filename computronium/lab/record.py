"""The number goes where the mechanism lives: a stored row becomes a sentence.

A number in a TODO is re-measured by the next session; a number in the
primitive's identity card is read where the law is edited. This module
formats the sentence from the rows the store holds and names the patch site,
so the citation and the measurement cannot drift apart.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.lab.cell import CellResult

__all__ = ["Measured", "measure", "render"]

#: The identity-card owner per axis: the class a sentence is appended to.
PATCH_SITE = {
    "substrate": "SubstrateConfig",
    "geometry": "GeometryConfig",
    "dynamics": "StateDynamicsConfig",
    "plasticity": "PlasticityConfig",
    "credit": "CreditConfig",
    "update": "ParameterUpdateConfig",
}


@dataclass(frozen=True, slots=True)
class Measured:
    """One primitive's best stored row and the control it is read against."""

    axis: str
    primitive: str
    task: str
    metric: str
    direction: str
    value: float
    control: float
    seed: int
    epochs: int
    box: str
    row: str
    created: str

    @property
    def gap(self) -> float:
        """The primitive's shortfall against the control, in the ruler's units."""
        return self.value - self.control

    def sentence(self) -> str:
        """The identity-card line: the effect, the task, the box and the row."""
        side = "short of" if self.direction == "maximize" else "above"
        return (
            f"{self.axis}={self.primitive} reads {self.value:.4f} against the "
            f"control's {self.control:.4f} ({side} it by {abs(self.gap):.4f}) on "
            f"{self.task} at {self.epochs} epochs, seed {self.seed}, box "
            f"`{self.box}` ({self.created[:10]}, row `{self.row}`)"
        )

    def patch(self) -> str:
        """The patch site and the line to append."""
        site = PATCH_SITE.get(self.axis, f"{self.axis.title()}Config")
        return f"{site}.deviations_from_literature +=\n  {self.sentence()!r}"


def measure(
    results: Sequence[CellResult], axis: str, primitive: str, task: str, metric: str
) -> Measured | None:
    """The primitive's best stored row on the task, with its own control.

    The control is the best cell that moved no axis. Both rows must exist:
    a sentence without the row that produced it is the defect this command
    exists to prevent.
    """
    from computronium.lab.report import direction_for
    from computronium.lab.space import AXES, Box

    direction = direction_for(task)
    default = Box()
    moved = [
        result
        for result in results
        if result.spec.task == task
        and getattr(result.spec.box, axis) == primitive
        and result.score(metric) is not None
        and all(
            getattr(result.spec.box, name) == getattr(default, name)
            for name in AXES
            if name != axis
        )
    ]
    controls = [
        result
        for result in results
        if result.spec.task == task
        and all(
            getattr(result.spec.box, name) == getattr(default, name) for name in AXES
        )
        and result.score(metric) is not None
    ]
    if not moved or not controls:
        return None
    better = max if direction == "maximize" else min
    best = better(moved, key=lambda result: result.score(metric) or 0.0)
    control = better(controls, key=lambda result: result.score(metric) or 0.0)
    value = best.score(metric)
    ruler = control.score(metric)
    if value is None or ruler is None:
        return None
    return Measured(
        axis=axis,
        primitive=primitive,
        task=task,
        metric=metric,
        direction=direction,
        value=value,
        control=ruler,
        seed=best.spec.seed,
        epochs=best.spec.epochs,
        box=best.spec.box.key(),
        row=best.spec.key(),
        created=best.created,
    )


def render(measured: Measured) -> str:
    """The sentence and the patch site it belongs to."""
    return f"{measured.sentence()}\n\n{measured.patch()}\n"
