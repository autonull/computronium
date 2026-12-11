"""The SEC loop: decide the next question, climb the cheapest rung, record.

Every rung already exists as a command — ``comp law`` is a rung 2 screen,
``comp claim`` a rung 3 claim, ``comp triage`` the classifier. What was missing
is the part that decides which question is next, stops when a cheaper rung has
answered it, and records what was learned. That is this module: a decision over
the store's own rows, then one command, then a record line.

The order is the stance's: a free check first (a five-seed arm that reads two
values is a seed defect, not seed noise), then the cheapest cell rung that can
settle the same question — one cell to ask whether the box trains, two seeds
to screen it, and the pre-registered claim only when its registration was
written before the pair's first cell. The climb stops at the first rung whose
verdict is definitive.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.lab.cell import CellResult
    from computronium.lab.defects import Defect
    from computronium.lab.registration import Registration
    from computronium.lab.space import Box

__all__ = [
    "Learning",
    "Question",
    "answered",
    "decide",
    "record",
    "render",
    "settle",
]

#: The seed floor where a repeated value is a defect, not noise.
MIN_SEEDS = 3


@dataclass(frozen=True, slots=True)
class Question:
    """One decision the loop can settle, and the rung that settles it."""

    decision: str
    rung: int
    task: str
    #: The command that answers it; empty when the store already answers it.
    argv: tuple[str, ...] = ()
    #: The store's own evidence for a free rung; a cell rung reads its rows.
    evidence: str = ""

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
    rows: Sequence[CellResult], task: str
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


def _losses(
    rows: Sequence[CellResult], task: str
) -> dict[tuple[str, int], dict[int, float]]:
    """Each box's loss per seed: the seed's fingerprint beside its ruler.

    The ruler is quantized (``breast_cancer`` moves in steps of 1/114), so a
    box stuck on the majority class repeats it however many seeds it sees.
    The loss is not quantized: a seed that reached the trainer moves it.
    """
    losses: dict[tuple[str, int], dict[int, float]] = {}
    for row in rows:
        if row.spec.task != task or row.status != "ok":
            continue
        loss = row.metrics.get("loss")
        if loss is not None:
            losses.setdefault((row.spec.box.key(), row.spec.epochs), {})[
                row.spec.seed
            ] = round(loss, 6)
    return losses


def seed_defect(rows: Sequence[CellResult], task: str) -> str | None:
    """One arm where every seed reads the same value: the seed never arrived.

    The test is exact repetition, not a thin spread: five seeds landing on two
    neighbouring values is quantization (this loop flagged it twice before the
    rule learned). A repeated ruler is not enough — a box that saturates on the
    majority class repeats it too (W21's 25 cells, measured 2026-12-10). The
    seed's fingerprint is the loss as well: a moving loss on a repeated ruler
    is a saturated box, not a missing seed.
    """
    scores = _scores(rows, task)
    losses = _losses(rows, task)
    for (key, epochs), per_seed in scores.items():
        seeds = [seed for seed, seen in per_seed.items() if seen]
        distinct = {value for seen in per_seed.values() for value in seen}
        if len(seeds) < MIN_SEEDS or len(distinct) != 1:
            continue
        moved = {
            loss
            for seed in seeds
            if (loss := losses.get((key, epochs), {}).get(seed)) is not None
        }
        if len(moved) > 1:
            continue
        spread = ", ".join(f"{value:.4f}" for value in sorted(distinct))
        return (
            f"`{key}` at `{task}`, {epochs} epoch(s): {len(seeds)} seeds "
            f"read {len(distinct)} value(s) ({spread})"
        )
    return None


def _free(
    rows: Sequence[CellResult],
    defects: Sequence[Defect],
    task: str,
    reference: Box,
    skip: set[str] | frozenset[str],
) -> Question | None:
    """Rung 0: what the store already answers, at no cell.

    Three free checks, cheapest first: the declared space's own refusal for
    the reference box (the composer's rule, never a measurement), exact
    repetition across seeds (the seed never reached the trainer), and an
    illegal box still open in the ledger (the rule's refusal is the fix).
    The ledger's illegal box is read by its rule, not its cause: a refusal
    recorded before the judge named its class is the same rule (W2's rows).
    """
    from computronium.lab.cell import CellSpec
    from computronium.lab.rungs import compatibility_rule
    from computronium.lab.triage import rule_named

    refusal = compatibility_rule(CellSpec(box=reference, task=task, seed=0, epochs=2))
    if refusal is not None:
        decision = f"is `{reference.key()}` legal in the declared space?"
        if decision not in skip:
            return Question(decision, 0, task, evidence=refusal)
    repeated = seed_defect(rows, task)
    if repeated is not None and "is the seed wired into the trainer?" not in skip:
        return Question(
            "is the seed wired into the trainer?", 0, task, evidence=repeated
        )
    illegal = next(
        (
            defect
            for defect in defects
            if defect.status == "open" and rule_named(defect.mechanism) is not None
        ),
        None,
    )
    if illegal is not None:
        from computronium.lab.space import Box

        decision = f"is `{Box.from_dict(illegal.box).key()}` legal on `{task}`?"
        if decision not in skip:
            return Question(decision, 0, task, evidence=illegal.mechanism)
    return None


def _declared(level: str) -> dict[str, str]:
    """The one declared move, or the task's declared point for an empty level."""
    axis, _, value = level.partition(":")
    return {axis: value} if axis and value else {}


def decide(  # ruff: ignore[too-many-return-statements] - one rung per branch
    rows: list[CellResult],
    defects: list[Defect],
    store: Path,
    task: str,
    level: str = "",
    skip: set[str] | frozenset[str] = frozenset(),
    *,
    reference: Box | None = None,
    registration: Registration | None = None,
) -> Question | None:
    """The next question, at the cheapest rung that can settle it.

    The climb is rung 0 (free) -> rung 1 (one cell, one seed: does the box
    train?) -> rung 2 (the mechanism's whole batch) -> rung 3 (the claim,
    only from a registration written before its first cell). The first rung
    that can answer is the one asked; a cheaper rung that already answered
    settles it and the climb never starts.

    Without ``level`` the mechanism is the task's declared point: one moved
    box, and every arm away from it is one question, all its arms at once
    (measured 2026-12-10: `decide` priced 2 arms a round, 14 rounds for one
    question; the move closed 28 arms on 5 cells). A box whose seeds
    straddle its bar is not a below-bar question, so its mechanism leaves
    the queue without a cell (`triage.seed_set`).
    """
    from computronium.lab.defects import law_arms
    from computronium.lab.registration import MIN_SEEDS
    from computronium.lab.space import Box
    from computronium.lab.triage import seed_set

    reference = reference or Box()
    free = _free(rows, defects, task, reference, skip)
    if free is not None:
        return free
    measured = {row.spec.box.key() for row in rows}
    if reference.key() not in measured:
        decision = f"does `{reference.key()}` train on `{task}`?"
        if decision not in skip:
            return Question(
                decision,
                1,
                task,
                ("probe", "--store", str(store), "--task", task),
            )
    open_arms = [
        defect for defect in defects if defect.cause == "ok" and defect.status == "open"
    ]
    if not open_arms:
        return _claim(registration, rows, store, task, skip)
    arms = law_arms(open_arms, _declared(level), reference)
    if not arms:
        return _claim(registration, rows, store, task, skip)
    moved_key, (moved, _batch) = max(arms.items(), key=lambda item: len(item[1][1]))
    if seed_set(rows, task, moved) is not None:
        return None
    decision = f"does `{level or moved_key}` close the `{task}` mechanism?"
    if decision in skip:
        return _claim(registration, rows, store, task, skip)
    argv: tuple[str, ...] = (
        "law",
        "--store",
        str(store),
        "--task",
        task,
        "--seeds",
        str(MIN_SEEDS),
    )
    if level:
        argv += ("--level", level)
    return Question(decision, 2, task, argv)


def _claim(
    registration: Registration | None,
    rows: Sequence[CellResult],
    store: Path,
    task: str,
    skip: set[str] | frozenset[str],
) -> Question | None:
    """Rung 3: the claim, only from a registration with no pair yet.

    A registration written after a cell is post-hoc and cannot carry a claim,
    and a pair the store already covers is a query, not a question.
    """
    from computronium.lab.registration import contrast, post_hoc

    if registration is None or task not in {registration.task, registration.replicate}:
        return None
    if post_hoc(registration, rows, task) or contrast(registration, rows, task):
        return None
    decision = f"does {registration.move()} hold on `{task}`?"
    if decision in skip:
        return None
    return Question(
        decision,
        3,
        task,
        (
            "claim",
            "--store",
            str(store),
            "--task",
            task,
            "--registration",
            str(registration.path()),
        ),
    )


def settle(
    question: Question,
    before: Sequence[CellResult],
    after: Sequence[CellResult],
    *,
    closed: int = 0,
    code: int = 0,
    detail: str = "",
) -> Learning:
    """What the round's rung decided, read from the rows it measured.

    A rung 1 verdict is definitive: the box trains or it does not. A screen
    that closed no arm is a refusal at n_max; a claim is a verdict, and a
    claim command that refused is a refusal. Rung 0 costs no cell.
    """
    seen = {row.spec.key() for row in before}
    fresh = [row for row in after if row.spec.key() not in seen]
    cells = len(fresh)
    match question.rung:
        case 0:
            return Learning(
                question.decision,
                0,
                "defect",
                "verdict",
                question.evidence or "the store repeats",
                0,
            )
        case 1:
            ok = any(row.status == "ok" for row in fresh)
            return Learning(
                question.decision,
                1,
                "coordinate" if ok else "defect",
                "verdict",
                detail or _fresh(fresh),
                cells,
            )
        case 3:
            return Learning(
                question.decision,
                3,
                "claim" if code == 0 else "refused",
                "verdict" if code == 0 else "n_max",
                detail or f"the registration's claim, exit {code}",
                cells,
            )
        case _:
            return Learning(
                question.decision,
                2,
                "coordinate" if closed else "refused",
                "verdict" if closed else "n_max",
                detail or f"{closed} arm(s) closed, exit {code}",
                cells,
            )


def _fresh(rows: Sequence[CellResult]) -> str:
    """The rows one rung measured, named by their box, status and epochs."""
    return (
        ", ".join(
            f"{row.spec.box.key()} {row.status} at {row.spec.epochs} epoch(s)"
            for row in rows
        )
        or "no new cell"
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
