"""P5: the extension path — one scanner, any primitive, one map row (TODO95 P5).

A stranger adds a credit and must hold a map row without reading internals. The
scanner reads only the published document: the row, its box, ruler, control,
replay hash and the slice family's declared base. It never composes a config and
never trains, so the recipe in ``docs/sec/map.md`` is the recipe a contributor
runs — and ``comp verify`` is that recipe as a check.

A slice with no declared base box is refused before it is priced; a measured row
without its box, ruler, control or replay hash cannot be compared or reproduced;
and a row screened on another family is not a row in this slice. ``unmeasured``
is a held row with no result, never a missing row (TODO95 D1).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from computronium.experiment.sec_census import MAP_VERSION
from computronium.experiment.sec_pilot import BASE_BOXES, task_families
from computronium.experiment.sec_rows import CensusRow, map_row

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from computronium.experiment.evidence.reader import ScreenRow

__all__ = ["RowVerdict", "merge_screens", "verify_row"]

#: The fidelity order a merged row prefers: a claim reads the highest cell.
_FIDELITY: Final[Mapping[str, int]] = {"L0": 0, "L1": 1, "L2": 2}


@dataclass(frozen=True, slots=True)
class RowVerdict:
    """One primitive's map row, checked against its slice family."""

    primitive: str
    family: str
    status: str
    held: bool
    problems: tuple[str, ...]
    box: dict[str, Any]
    ruler: str | None
    control: float | None
    replay_hash: str | None
    measurement: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "primitive": self.primitive,
            "slice": self.family,
            "status": self.status,
            "held": self.held,
            "problems": list(self.problems),
            "box": self.box,
            "ruler": self.ruler,
            "control": self.control,
            "replay_hash": self.replay_hash,
            "measurement": self.measurement,
        }


def _val_acc(value: Any) -> float | None:
    return None if value is None else float(value)


def _slice_problems(
    map_data: Mapping[str, Any], row: Mapping[str, Any], family: str
) -> list[str]:
    """The version, the family's base box and the row's own task family."""
    problems: list[str] = []
    if map_data.get("version") != MAP_VERSION:
        problems.append(f"map version {map_data.get('version')} is not {MAP_VERSION}")
    if family not in BASE_BOXES:
        problems.append(
            f"slice {family!r} declares no base box; the slice is refused "
            "before it is priced"
        )
    task = row.get("task")
    if task is not None and family not in task_families(str(task)):
        screened = ", ".join(task_families(str(task))) or "an undeclared family"
        problems.append(f"row screened on {screened}, not {family}")
    return problems


def _missing(value: Any) -> bool:
    """A field the row must carry and does not (an empty string or box)."""
    return value is None or (isinstance(value, (str, dict)) and not value)


def _row_problems(row: Mapping[str, Any], status: str) -> list[str]:
    """What a row of this status must carry, and what it is missing."""
    match status:
        case "measured":
            wanted = {
                "val_acc": (row.get("measurement") or {}).get("val_acc"),
                "box": row.get("box"),
                "ruler": row.get("ruler"),
                "control": (row.get("control") or {}).get("val_acc"),
                "rule": row.get("rule"),
                "replay hash": row.get("replay_hash"),
            }
            problems = [
                f"measured row carries no {name}"
                for name, value in wanted.items()
                if _missing(value)
            ]
            if row.get("swapped"):
                problems.append("swapped row: not a comparable cell")
            return problems
        case "defect":
            problems = []
            if not row.get("defect"):
                problems.append("defect row names no mechanism")
            if not row.get("replay_hash"):
                problems.append("defect row carries no replay hash")
            return problems
        case "refused":
            return [] if row.get("trigger") else ["refused row carries no trigger"]
        case "unmeasured":
            return (
                ["unmeasured row carries a measurement"]
                if row.get("measurement")
                else []
            )
        case _:
            return [f"unknown row status {status!r}"]


def verify_row(
    map_data: Mapping[str, Any],
    primitive: str,
    family: str,
) -> RowVerdict:
    """Scan one primitive's row for a family: does it hold, and why not?

    Args:
        map_data: The published map document (the only artifact read).
        primitive: The primitive ID the row names.
        family: The task family the slice is verified in.

    Returns:
        The verdict, with every problem named; a held row has no problems.
    """
    row = (map_data.get("primitives") or {}).get(primitive)
    status = "missing" if row is None else str(row.get("status") or "unmeasured")
    problems = _slice_problems(map_data, row or {}, family)
    if row is None:
        problems.append("no map row: the census is not screened for it")
    else:
        problems += _row_problems(row, status)
    row = row or {}
    return RowVerdict(
        primitive=primitive,
        family=family,
        status=status,
        held=not problems,
        problems=tuple(problems),
        box=dict(row.get("box") or {}),
        ruler=None if row.get("ruler") is None else str(row.get("ruler")),
        control=_val_acc((row.get("control") or {}).get("val_acc")),
        replay_hash=(
            None if row.get("replay_hash") is None else str(row.get("replay_hash"))
        ),
        measurement=_val_acc((row.get("measurement") or {}).get("val_acc")),
    )


def _row_rank(row: Mapping[str, Any], family: str) -> tuple[int, int, int, int]:
    """How strongly one row answers "does this primitive hold a row in family?".

    The row's slice comes first: a row screened on another family is refused
    for this one whatever it measured. Then a measured row, then the fidelity
    of its box, then its seeds. Two rows of equal rank are the same cell
    re-run, so the published row wins and the log never displaces it.
    """
    task = row.get("task")
    box = row.get("box") or {}
    return (
        1 if task is not None and family in task_families(str(task)) else 0,
        1 if str(row.get("status")) == "measured" else 0,
        _FIDELITY.get(str(box.get("fidelity")), -1),
        int(box.get("n_seeds") or 0),
    )


def merge_screens(
    map_data: Mapping[str, Any], screens: Iterable[ScreenRow], *, family: str
) -> dict[str, Any]:
    """The published map with the rows the cell logs measured (TODO119 T0b).

    ``results/sec/map.json`` is **one directory's** census; the logs hold every
    directory's screens, so the row a slice holds is the strongest row either
    holds: a row screened on that family first, then measured, then the higher
    fidelity, then the seeds. The census row wins a tie, so the published map
    is never displaced by the same cell re-run.

    A primitive the census does not name is not added: the census is the
    inventory, and a screen for a primitive it never declared is a data defect
    the scan reports, not a row to publish.

    Args:
        map_data: The published map document, read only.
        screens: Every screen the cell logs hold.
        family: The task family the slice is read in.

    Returns:
        A new document with the same layers and the merged rows. The census
        layers (inventory, base, interaction, deep dive, ladders) are the
        run's, so they are kept as the census wrote them.
    """
    rows = dict(map_data.get("primitives") or {})
    for screen in screens:
        base = rows.get(screen.primitive)
        if base is None:
            continue
        projected = map_row(CensusRow.from_row(base), screen.cell)
        if _row_rank(projected, family) > _row_rank(base, family):
            rows[screen.primitive] = projected
    return {**map_data, "primitives": rows}
