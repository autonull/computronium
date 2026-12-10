"""The SEC loop: decide the next question, climb the cheapest rung, record.

Every rung already exists as a command — ``comp law`` is a rung 2 screen,
``comp claim`` a rung 3 claim, ``comp triage`` the classifier. What was missing
is the part that decides which question is next, stops when a cheaper rung has
answered it, and records what was learned. That is this module: a decision over
the store's own rows, then one command, then a record line.

The order is the stance's: a free check first (a five-seed arm that reads two
values is a seed defect, not seed noise), then the cheapest cell rung.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from computronium.lab.cell import CellResult
    from computronium.lab.defects import Defect

__all__ = ["Learning", "Question", "answered", "decide", "record", "render"]

#: The seed floor where a repeated value is a defect, not noise.
MIN_SEEDS = 3
#: The arms one screen can price: a round is a batch, not the whole queue.
MAX_ARMS = 2


@dataclass(frozen=True, slots=True)
class Question:
    """One decision the loop can settle, and the rung that settles it."""

    decision: str
    rung: int
    task: str
    #: The command that answers it; empty when the store already answers it.
    argv: tuple[str, ...] = ()

    @property
    def free(self) -> bool:
        return not self.argv


@dataclass(frozen=True, slots=True)
class Learning:
    """What one round decided: its question, rung, verdict, stop and cost."""

    decision: str
    rung: int
    verdict: Literal["defect", "coordinate", "claim", "refused"]
    stop: Literal["verdict", "n_max", "refused", "watchdog"]
    evidence: str
    cells: int

    def to_row(self) -> str:
        return (
            f"| {self.decision} | {self.rung} | {self.verdict} | "
            f"{self.stop} | {self.cells} | {self.evidence} |"
        )


def _scores(
    rows: list[CellResult], task: str
) -> dict[tuple[str, int], dict[int, set[float]]]:
    """Each box's ruler values per seed, at one budget: the cell's own epochs.

    The epochs are part of the key, because a box measured at 3 and at 10 epochs
    is two cells, not two seeds: keying on the box alone read one 10-epoch value
    beside two 3-epoch values and called it a repeated seed (measured
    2026-12-10, this loop's own false positive).
    """
    from computronium.lab.report import ruler_for

    measured = [row for row in rows if row.spec.task == task]
    if not measured:
        return {}
    ruler = ruler_for(measured, task, None)
    values: dict[tuple[str, int], dict[int, set[float]]] = {}
    for row in measured:
        value = row.score(ruler)
        if value is None:
            continue
        per_seed = values.setdefault((row.spec.box.key(), row.spec.epochs), {})
        per_seed.setdefault(row.spec.seed, set()).add(round(value, 6))
    return values


def seed_defect(rows: list[CellResult], task: str) -> str | None:
    """One arm where every seed reads the same value: the seed never arrived.

    The test is exact repetition, not a thin spread: ``breast_cancer``'s ruler
    moves in steps of 1/114, so five seeds landing on two neighbouring values
    is quantization (this loop flagged it twice before the rule learned), while
    five seeds on one value is a seed that never reached the trainer.
    """
    for (key, epochs), per_seed in _scores(rows, task).items():
        seeds = [seed for seed, seen in per_seed.items() if seen]
        distinct = {value for seen in per_seed.values() for value in seen}
        if len(seeds) >= MIN_SEEDS and len(distinct) == 1:
            spread = ", ".join(f"{value:.4f}" for value in sorted(distinct))
            return (
                f"`{key}` at `{task}`, {epochs} epoch(s): {len(seeds)} seeds "
                f"read {len(distinct)} value(s) ({spread})"
            )
    return None


def decide(
    rows: list[CellResult],
    defects: list[Defect],
    store: Path,
    task: str,
    level: str,
    arms: int = MAX_ARMS,
    skip: set[str] | frozenset[str] = frozenset(),
) -> Question | None:
    """The next question: a free defect first, then the cheapest screen.

    A named defect outranks a cell rung: it costs no cell to read and it is
    the fix lane's job. The screen is the cheapest rung that can close an arm.
    """
    repeated = seed_defect(rows, task)
    if repeated is not None:
        return Question(
            decision="is the seed wired into the trainer?",
            rung=0,
            task=task,
            argv=(),
        )
    open_arms = [
        defect for defect in defects if defect.cause == "ok" and defect.status == "open"
    ]
    if not open_arms:
        return None
    # One refusal is remembered, so the next round prices the next batch: a
    # screen that refused is answered, not re-asked (measured 2026-12-10: the
    # loop re-priced the same two arms and learned nothing twice).
    for start in range(0, len(open_arms), arms):
        batch = open_arms[start : start + arms]
        named = ",".join(sorted(defect.key[:8] for defect in batch))
        decision = f"does `{level}` close {named}?"
        if decision not in skip:
            break
    else:
        return None
    return Question(
        decision=decision,
        rung=2,
        task=task,
        argv=(
            "law",
            "--store",
            str(store),
            "--task",
            task,
            "--level",
            level,
            "--seeds",
            "2",
            *[flag for defect in batch for flag in ("--defect", defect.key[:8])],
        ),
    )


_TITLE = "# The SEC loop: what each round decided"
_HEADER = "| decision | rung | verdict | stop | cells | evidence |"
_RULE = "|---|---:|---|---|---:|---|"


def answered(path: Path) -> set[str]:
    """The decisions the log already answered: a round is asked once."""
    log = Path(path)
    if not log.is_file():
        return set()
    return {
        line.split("|")[1].strip()
        for line in log.read_text(encoding="utf-8").splitlines()
        if line.startswith("| ") and line != _HEADER
    }


def render(learnings: list[Learning]) -> str:
    """The loop's log: one row per decision, in the order it was learned."""
    rows = [item.to_row() for item in learnings]
    return "\n".join([_TITLE, "", _HEADER, _RULE, *rows, ""])


def record(path: Path, learning: Learning) -> Path:
    """Append one round to the loop's log; the log is a query, not a page."""
    log = Path(path)
    log.parent.mkdir(parents=True, exist_ok=True)
    prior = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    rows = [line for line in prior if line.startswith("| ") and line != _HEADER]
    rows.append(learning.to_row())
    log.write_text("\n".join([_TITLE, "", _HEADER, _RULE, *rows, ""]), encoding="utf-8")
    return log
