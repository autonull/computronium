"""TODO159 pass 3: report the four-task combination campaign.

Reads the live store's pass-3 search batches (header question prefix), prints
the explored region, the accuracy/price Pareto front and the two cells staged
per task, and writes one ``comp measure --systems`` file per task. No result
rows are spent here; the L1 stage runs the written files.

The search's own log lines supply the sampler draw/refusal counts; the
explored region and the front come from the stored rows. Price is the median
wall time of a cell's rows and is reported with that caveat: other processes
on the machine move wall time.

Run from the repository root after the campaign searches::

    uv run python scripts/probes/todo159_campaign.py

Measured 2026-12-19: 32 L0 rows per task (21 exploration at 1 epoch, 11
promoted at 3 epochs), 128 rows total; 0 refused draws on all four tasks.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from computronium.measure.batch import scan_batches
from computronium.measure.systems import AXES, ruler_for

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from computronium.measure.batch import BatchSnapshot, Result

TASKS: tuple[str, ...] = ("digits", "char_ngram", "breast_cancer", "cora")
QUESTION = "TODO159 pass 3"
STAGED = 2
LOG = Path("/tmp/opencode/todo159-pass3/campaign-v2.log")


@dataclass(frozen=True, slots=True)
class Cell:
    """One measured cell: its best score, median price and provenance."""

    system_hash: str
    system: dict[str, object]
    score: float
    price_s: float
    params: int
    rows: int
    epochs: int
    direction: str


def _pass3(results_dir: Path) -> list[BatchSnapshot]:
    return [
        snap
        for snap in scan_batches(results_dir)
        if str(snap.header.get("question", "")).startswith(QUESTION)
    ]


def _ok(rows: Iterable[Result]) -> list[Result]:
    return [row for row in rows if row.status == "ok" and row.score() is not None]


def _score(row: Result) -> float:
    score = row.score()
    if score is None:
        raise ValueError(f"row {row.key} has no score")
    return float(score)


def _median_price(rows: Sequence[Result]) -> float:
    times = [row.walltime_s for row in rows if row.walltime_s > 0]
    return statistics.median(times) if times else float("inf")


def _quality(cell: Cell) -> float:
    """The score ranked so larger is always better."""
    return cell.score if cell.direction == "maximize" else -cell.score


def _cells(rows: Sequence[Result], direction: str) -> list[Cell]:
    """One entry per measured cell: best score, median price, row count."""
    grouped: dict[str, list[Result]] = {}
    for row in rows:
        grouped.setdefault(row.system_hash, []).append(row)
    cells: list[Cell] = []
    for system_hash, group in grouped.items():
        scored = [row for row in group if row.score() is not None]
        if not scored:
            continue
        best = max(
            scored,
            key=lambda row: _score(row) if direction == "maximize" else -_score(row),
        )
        cells.append(
            Cell(
                system_hash=system_hash,
                system=dict(best.system),
                score=_score(best),
                price_s=_median_price(group),
                params=best.param_count,
                rows=len(group),
                epochs=max(row.epochs_run for row in group),
                direction=direction,
            )
        )
    return sorted(cells, key=lambda cell: (-_quality(cell), cell.price_s))


def _pareto(cells: Sequence[Cell]) -> list[Cell]:
    """Non-dominated cells over quality (better is larger) and price (min)."""
    front: list[Cell] = []
    for cell in sorted(cells, key=lambda item: (-_quality(item), item.price_s)):
        quality = _quality(cell)
        dominated = any(
            _quality(other) >= quality
            and other.price_s <= cell.price_s
            and (_quality(other) > quality or other.price_s < cell.price_s)
            for other in front
        )
        if not dominated:
            front.append(cell)
    return front


def _region(cells: Sequence[Cell]) -> str:
    counts = {axis: Counter() for axis in AXES}
    for cell in cells:
        for axis in AXES:
            value = cell.system.get(axis)
            if value is not None:
                counts[axis][str(value)] += 1
    return "; ".join(
        f"{axis} {len(counts[axis])} ({', '.join(sorted(counts[axis]))})"
        for axis in AXES
    )


def _log_counts(log: Path) -> dict[str, tuple[int, int]]:
    """The search's printed draw/refusal counts, per task."""
    counts: dict[str, tuple[int, int]] = {}
    if not log.is_file():
        return counts
    task = ""
    for line in log.read_text(encoding="utf-8").splitlines():
        match = re.match(r"=== (\w+) start", line)
        if match:
            task = match.group(1)
            continue
        match = re.search(r"draws (\d+), refused (\d+)", line)
        if match and task:
            counts[task] = (int(match.group(1)), int(match.group(2)))
    return counts


def _write_systems(path: Path, task: str, cells: Sequence[Cell]) -> None:
    payload = {
        "systems": [{"system": cell.system, "task": task} for cell in cells[:STAGED]]
    }
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--out", type=Path, default=Path("/tmp/opencode/todo159-pass3"))
    parser.add_argument("--log", type=Path, default=LOG)
    args = parser.parse_args()

    snaps = _pass3(args.results_dir)
    counts = _log_counts(args.log)
    args.out.mkdir(parents=True, exist_ok=True)
    print("| task | rows | ok | cells | best | price s | draws | refused |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    fronts: list[tuple[str, Cell]] = []
    for task in TASKS:
        _, direction, _ = ruler_for(task)
        rows = [row for snap in snaps for row in snap.results if row.task == task]
        cells = _cells(_ok(rows), direction)
        best = cells[0].score if cells else float("nan")
        price = cells[0].price_s if cells else float("nan")
        draws, refused = counts.get(task, (0, 0))
        print(
            f"| {task} | {len(rows)} | {len(_ok(rows))} | {len(cells)} "
            f"| {best:.4f} | {price:.2f} | {draws} | {refused} |"
        )
        fronts.extend((task, cell) for cell in _pareto(cells))
        _write_systems(args.out / f"staged-{task}.json", task, cells)
        print(f"\n{task} region: {_region(cells)}\n")

    print("| task | score | price s | params | epochs |")
    print("|---|---:|---:|---:|---:|")
    for task, cell in fronts:
        print(
            f"| {task} | {cell.score:.4f} | {cell.price_s:.2f} "
            f"| {cell.params} | {cell.epochs} |"
        )
    print(f"\nstaged files in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
