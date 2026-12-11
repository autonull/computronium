"""The lab's pre-registration: committed before the first seed.

A claim is fixed-n: the margin, the metric, the direction, the boxes and the
seed budget are written before a cell runs. A registration written after the
result is post-hoc and cannot carry a claim; the store's row timestamps are the
evidence of that.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Iterable

    from computronium.lab.cell import CellResult
    from computronium.lab.space import Box
    from computronium.lab.stats import Contrast

__all__ = [
    "DEFAULT_ROOT",
    "Registration",
    "contrast",
    "gate",
    "load",
    "load_all",
    "moved_reference",
    "path_for",
    "post_hoc",
    "register",
]

DEFAULT_ROOT = Path("configs/lab")
MIN_SEEDS = 5
AXES = ("substrate", "geometry", "dynamics", "plasticity", "credit", "update")

#: A committed registration carries all of these; a plan, a freeze or a
#: campaign declaration carries none of them.
_REQUIRED = frozenset({
    "claim",
    "task",
    "kind",
    "metric",
    "direction",
    "margin",
    "n_max",
    "alpha",
    "reference",
    "treatment",
})


@dataclass(frozen=True, slots=True)
class Registration:
    """One pre-registered comparison: its boxes, ruler, margin and n_max."""

    claim: str
    task: str
    kind: Literal["axis", "mechanism"]
    metric: str
    direction: Literal["maximize", "minimize"]
    margin: float
    n_max: int
    alpha: float
    reference: dict[str, object]
    treatment: dict[str, object]
    created: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    #: The second task family the registration must be replicated on (G2).
    replicate: str | None = None

    def reference_box(self) -> Box:
        from computronium.lab.space import Box

        return Box.from_dict(self.reference)

    def treatment_box(self) -> Box:
        from computronium.lab.space import Box

        return Box.from_dict(self.treatment)

    def difference(self) -> dict[str, str]:
        """The axes the two boxes differ on; an axis claim needs exactly one."""
        reference = self.reference_box()
        treatment = self.treatment_box()
        return {
            axis: getattr(treatment, axis)
            for axis in AXES
            if getattr(treatment, axis) != getattr(reference, axis)
        }

    def path(self, root: Path = DEFAULT_ROOT) -> Path:
        return path_for(self, root)

    def move(self) -> str:
        """The axes the pair moves, named once each.

        A law fix names one axis; a mechanism names the crossing its claim
        needs (``geometry=attention x substrate=analog``).
        """
        return " x ".join(
            f"{axis}={level}" for axis, level in sorted(self.difference().items())
        )

    def verify(self) -> None:
        """Refuse a registration that cannot carry the claim it names.

        Raises:
            ValueError: The seed floor, the margin, the alpha, the metric, the
                pair or the axis count is not a claim.
        """
        if self.n_max < MIN_SEEDS:
            msg = (
                f"{self.claim!r}: n_max={self.n_max} is below the claim floor "
                f"{MIN_SEEDS}"
            )
            raise ValueError(msg)
        if self.margin <= 0:
            msg = f"{self.claim!r}: the margin must be positive, got {self.margin}"
            raise ValueError(msg)
        if not 0.0 < self.alpha < 1.0:
            msg = f"{self.claim!r}: alpha must lie in (0, 1), got {self.alpha}"
            raise ValueError(msg)
        if self.reference_box() == self.treatment_box():
            msg = f"{self.claim!r}: the two arms are the same box"
            raise ValueError(msg)
        if self.direction != self.direction.lower() or self.direction not in {
            "maximize",
            "minimize",
        }:
            msg = f"{self.claim!r}: unknown direction {self.direction!r}"
            raise ValueError(msg)
        if self.kind == "axis" and len(self.difference()) != 1:
            msg = (
                f"{self.claim!r}: an axis claim needs exactly one differing "
                f"axis, got {self.difference()}"
            )
            raise ValueError(msg)
        from computronium.experiment.registry.task_registry import get_task_registry

        measured = {
            objective.payload_key
            for objective in get_task_registry().get(self.task).objectives
            if objective.is_measured
        }
        if self.metric not in measured:
            msg = (
                f"{self.claim!r}: metric {self.metric!r} is not measured on "
                f"{self.task!r}; measured: {sorted(key for key in measured if key)}"
            )
            raise ValueError(msg)

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> Registration:
        return cls(**data)  # type: ignore[arg-type]


def path_for(reg: Registration, root: Path = DEFAULT_ROOT) -> Path:
    """One file per compared pair, named by the task and both box keys."""
    reference = reg.reference_box().key()
    treatment = reg.treatment_box().key()
    return Path(root) / f"{reg.task}_{reference}_{treatment}.json"


def register(reg: Registration, root: Path = DEFAULT_ROOT) -> Path:
    """Write the registration before the first seed; never overwrite it.

    Raises:
        ValueError: The registration cannot carry a claim, or it exists.
    """
    reg.verify()
    path = reg.path(root)
    if path.exists():
        msg = (
            f"{reg.claim!r}: {path} is already committed; a registration is "
            "written once, before the seed"
        )
        raise ValueError(msg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reg.to_dict(), indent=2, sort_keys=True))
    return path


def load(path: Path) -> Registration:
    """Read a committed registration."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        msg = f"{path}: a registration must be a JSON object"
        raise TypeError(msg)
    return Registration.from_dict(data)


def gate(reg: Registration, task: str) -> Literal["replicated", "single-task"]:
    """Whether a run on ``task`` replicates the registration or discovers it.

    A one-task effect is a coordinate; the atlas entry is the pair. The claim
    names its own second task, so the verdict is read from the registration
    rather than from whichever task the operator happened to name.
    """
    return "replicated" if task == reg.replicate else "single-task"


def post_hoc(
    reg: Registration, results: Iterable[CellResult], task: str | None = None
) -> bool:
    """Whether a cell for either arm predates the registration."""
    arms = {reg.reference_box().key(), reg.treatment_box().key()}
    name = task or reg.task
    return any(
        result.spec.task == name
        and result.spec.box.key() in arms
        and result.created < reg.created
        for result in results
    )


def moved_reference(reg: Registration, measured: Contrast) -> Box | None:
    """The box a claim writes as the task's reference; else None.

    A claim is the treatment beating the registered control, so the treatment
    becomes the task's control for every later run (TODO124: a claim that is
    not written back is re-measured against the losing arm). A coordinate
    bounds no difference and a negative names a lost one: neither moves the
    reference.
    """
    return reg.treatment_box() if measured.verdict == "claim" else None


def load_all(root: Path = DEFAULT_ROOT) -> list[Registration]:
    """Every committed registration under ``root``, oldest first.

    ``configs/lab`` holds a capability freeze and a campaign declaration
    beside the registrations; a file that is not one is not a claim, so a
    reader names the claims rather than the directory's contents.
    """
    from dataclasses import fields as dataclass_fields

    names = frozenset(item.name for item in dataclass_fields(Registration))
    found: list[Registration] = []
    for path in sorted(Path(root).glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            continue
        if not _REQUIRED <= payload.keys() <= names:
            continue
        found.append(Registration.from_dict(payload))
    return sorted(found, key=lambda reg: (reg.created, reg.path(root).name))


def contrast(
    reg: Registration, results: Iterable[CellResult], task: str | None = None
) -> Contrast | None:
    """The registration's paired effect over ``results``, or None unmeasured.

    The evidence is the two registered boxes at their matched seeds, read at
    the registration's own metric, margin and alpha. A pool over every arm
    that shares a label is arithmetic; the registration's interval is
    evidence (V6). The claim is fixed-n: a seventh paired seed is a new
    run's, not this registration's.
    """
    from computronium.lab.stats import floor_for, paired_contrast

    name = task or reg.task
    reference = reg.reference_box().key()
    treatment = reg.treatment_box().key()
    control: dict[int, float] = {}
    moved: dict[int, float] = {}
    for result in results:
        if result.spec.task != name:
            continue
        key = result.spec.box.key()
        if key not in {reference, treatment}:
            continue
        value = result.score(reg.metric)
        if value is None:
            continue
        (moved if key == treatment else control)[result.spec.seed] = value
    seeds = sorted(control.keys() & moved.keys())[: reg.n_max]
    if not seeds:
        return None
    return paired_contrast(
        reg.move(),
        [moved[seed] for seed in seeds],
        [control[seed] for seed in seeds],
        margin=reg.margin,
        alpha=reg.alpha,
        floor=floor_for(name),
    )
