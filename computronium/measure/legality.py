"""The legality index: values a partial axis choice can still complete.

Legality has one source, ``refusal_for``; the index caches the one-axis
answers and asks ``task_refusal`` for a partial selection, so a sampler
filters a value only when the declared rules already refuse it. The full
coordinate is still checked once by ``refusal_for`` before a result is
spent, and that final refusal keeps its named reason.

Sampling order puts the task-shaped axes first: geometry is fixed by the
task, and the credit/update laws follow the dynamics they read.
"""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import DEFAULT_AXES
from computronium.measure.systems import AXES, arm, refusal_for

if TYPE_CHECKING:
    import random
    from collections.abc import Callable, Mapping, Sequence

    from computronium.experiment.kernel.evaluate import TaskShape
    from computronium.experiment.schema.coordinate import Coordinate

__all__ = ["SAMPLE_ORDER", "LegalityIndex"]

type _VoidRule = tuple[str, frozenset[str], Callable[[tuple[str, ...]], object]]


def _axis_vars(predicate: object) -> frozenset[str]:
    """The structural axis names one predicate reads, from its AST."""
    to_json = getattr(predicate, "to_json", None)
    if not callable(to_json):
        return frozenset()
    stack: list[object] = [to_json()]
    names: set[str] = set()
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if node.get("type") == "Var":
                names.add(str(node.get("name")))
                continue
            stack.extend(node.values())
        elif isinstance(node, list | tuple):
            stack.extend(node)
    return frozenset(name for name in names if name in AXES)


@lru_cache(maxsize=1)
def _void_rules() -> tuple[_VoidRule, ...]:
    """Compiled void rules with the axis names each one reads."""
    from computronium.experiment.kernel.search_space import compiled_void_rules
    from computronium.experiment.legality.dsl import references_params
    from computronium.experiment.schema.registries import CONSTRAINTS_REGISTRY

    indep, dep = compiled_void_rules()
    functions = dict([*indep, *dep])
    rules: list[_VoidRule] = []
    for constraint in CONSTRAINTS_REGISTRY.values():
        predicate = constraint.predicate
        if (
            constraint.kind.value != "void"
            or predicate is None
            or references_params(predicate)
        ):
            continue
        function = functions.get(constraint.name)
        if function is not None:
            rules.append((constraint.name, _axis_vars(predicate), function))
    return tuple(rules)


#: Conditioning order: task shape, carrier, then the signal laws.
SAMPLE_ORDER: tuple[str, ...] = (
    "geometry",
    "substrate",
    "dynamics",
    "plasticity",
    "credit",
    "update",
)


class LegalityIndex:
    """One task's cached legality answers over the harvested axis values.

    ``one_axis_refusal`` is the exact ``refusal_for`` answer for a single
    moved axis and is the agreement point. ``conditional_values`` answers
    the cheaper ``task_refusal`` question for a partial selection (which
    includes the declared void rules), so a sampler can keep a value that
    only becomes legal with another axis's companion choice.
    """

    def __init__(
        self,
        task: str,
        reference: Coordinate,
        levels: Mapping[str, Sequence[str]],
        *,
        device: str = "auto",
    ) -> None:
        self.task = task
        self.reference = reference
        self.levels = {axis: tuple(levels.get(axis, ())) for axis in DEFAULT_AXES}
        self.device = device
        self._one_axis: dict[tuple[str, str], str | None] = {}
        self._partial: dict[tuple[tuple[str, str], ...], str | None] = {}
        self._shape: TaskShape | None = None

    def _task_shape(self) -> TaskShape:
        if self._shape is None:
            from computronium.experiment.kernel.evaluate import task_shape

            self._shape = task_shape(self.task, self.device)
        return self._shape

    def one_axis_refusal(self, axis: str, value: str) -> str | None:
        """The exact ``refusal_for`` answer for one moved axis."""
        key = (axis, value)
        if key not in self._one_axis:
            self._one_axis[key] = refusal_for(
                arm(self.reference, axis, value), self.task, device=self.device
            )
        return self._one_axis[key]

    def one_axis_legal(self, axis: str) -> tuple[str, ...]:
        """The axis values a one-axis move from the reference allows."""
        return tuple(
            value
            for value in self.levels[axis]
            if self.one_axis_refusal(axis, value) is None
        )

    def _partial_coordinate(self, partial: Mapping[str, str]) -> Coordinate:
        return replace(self.reference, **partial)  # type: ignore[arg-type]

    def partial_refusal(self, partial: Mapping[str, str]) -> str | None:
        """The declared task/void refusal that already holds for ``partial``.

        A rule is evaluated as soon as every axis it reads is assigned, so
        an unassigned axis never causes a false refusal: ``pc_alm`` dynamics
        stays selectable before its companion credit is chosen. Shape rules
        read one axis (at most) and the reference is legal, so their refusal
        on the partial coordinate is sound.
        """
        key = tuple(sorted(partial.items()))
        if key in self._partial:
            return self._partial[key]
        from computronium.experiment.kernel.search_space import task_refusal

        coordinate = self._partial_coordinate(partial)
        refusal = task_refusal(coordinate, self._task_shape(), self.task)
        if refusal is not None and not refusal.startswith("void constraint:"):
            self._partial[key] = refusal
            return refusal
        values = (
            coordinate.substrate,
            coordinate.geometry,
            coordinate.dynamics,
            coordinate.plasticity,
            coordinate.credit,
            coordinate.update,
        )
        assigned = set(partial)
        for name, deps, function in _void_rules():
            if deps <= assigned and not bool(function((*values, self.task))):
                refusal = f"void constraint: {name}"
                self._partial[key] = refusal
                return refusal
        self._partial[key] = None
        return None

    def conditional_values(
        self, axis: str, partial: Mapping[str, str]
    ) -> tuple[str, ...]:
        """Values on ``axis`` the declared rules allow with ``partial`` set."""
        values: list[str] = []
        for value in self.levels[axis]:
            if self.partial_refusal({**partial, axis: value}) is None:
                values.append(value)
        return tuple(values)

    def refusal_for_axis(self, axis: str, partial: Mapping[str, str]) -> str | None:
        """A named reason why no value on ``axis`` completes ``partial``."""
        for value in self.levels[axis]:
            reason = self.partial_refusal({**partial, axis: value})
            if reason is not None:
                return reason
        return "no declared value"

    def draw(
        self, choices: Sequence[str], rng: random.Random
    ) -> tuple[dict[str, str] | None, str | None]:
        """One conditional axis draw, or its named structural reason.

        Randomized backtracking assigns one axis at a time in
        ``SAMPLE_ORDER``; a value whose declared rules already refuse it is
        filtered before the next axis is chosen, so a companion choice on a
        later axis stays reachable. The leaf is checked with ``task_refusal``
        for the fixed reference axes.
        """
        from computronium.experiment.kernel.search_space import task_refusal

        order = [axis for axis in SAMPLE_ORDER if axis in choices]
        partial: dict[str, str] = {}

        def extend(index: int) -> tuple[dict[str, str] | None, str | None]:
            if index == len(order):
                coordinate = self._partial_coordinate(partial)
                refusal = task_refusal(coordinate, self._task_shape(), self.task)
                if refusal is not None:
                    return None, refusal
                return dict(partial), None
            axis = order[index]
            values = list(self.levels[axis])
            rng.shuffle(values)
            last: str | None = None
            for value in values:
                partial[axis] = value
                refusal = self.partial_refusal(partial)
                if refusal is not None:
                    last = refusal
                    continue
                drawn, refusal = extend(index + 1)
                if drawn is not None:
                    return drawn, None
                last = refusal or last
            partial.pop(axis, None)
            return None, last or f"no declared value on {axis}"

        return extend(0)
