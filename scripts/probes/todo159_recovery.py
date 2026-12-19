"""Equal-effort HPO and the recovery pilot (TODO159 pass 4, TODO160 pass 1).

Two algorithms that are alternatives to backprop, each with a canonical
configuration in this repository, on two task families:

- ``fa`` — Feedback Alignment / DFA (Lillicrap et al. 2016; Nøkland 2016),
  credit ``random_projections`` with ``feedback_scale=0.01``
  (``docs/family_recipes.md``).
- ``ff`` — Forward-Forward (Hinton 2022), credit ``local_goodness``
  (``local_objective="ff"``), the primitive's canonical config.

Every arm gets the same eight-trial HPO at L0 over the same numeric
settings and the same relative draw points; the published configuration
(no tuning results) and the best tuned configuration are then measured on
the same three seeds at L1. The delta is the effort effect, not a verdict
about either algorithm.

Stages (no result rows are spent by this script itself):

1. ``--stage-hpo`` writes one ``hpo-<task>-<algorithm>.json`` per arm with
   eight legal L0 trials.
2. Run ``comp measure`` on each file (``--no-reference``, ``--seeds 1``).
3. ``--stage-l1`` reads the stored HPO rows, picks each arm's best trial
   and writes ``l1-<task>-<algorithm>.json`` with the published and tuned
   configurations.
4. Run ``comp measure`` on each file (``--no-reference``, ``--seeds 3``,
   L1, 3 epochs).
5. ``--report`` prints published, tuned, delta, 95% interval and budget.

Measured 2026-12-19 at code ``3329ac96…``: 32 HPO rows + 24 L1 rows = 56,
the pass-4 cap. Budgets 8/8 per algorithm pair; no verdict labels.

``--tasks``, ``--algorithms`` and ``--habit`` select the arm set and its
question prefix; TODO160 pass 1 reuses the same scheme for FA on
``breast_cancer`` and ``cora``.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean
from typing import TYPE_CHECKING

from computronium.experiment.schema.coordinate import Coordinate
from computronium.measure.batch import scan_batches
from computronium.measure.claims import paired_stats
from computronium.measure.search import accepted_numeric
from computronium.measure.systems import (
    AXES,
    coordinate_for,
    reference_system,
    refusal_for,
    ruler_for,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from computronium.measure.batch import BatchSnapshot, Result

TASKS: tuple[str, ...] = ("digits", "char_ngram")
ALGORITHMS: Mapping[str, str] = {
    "fa": "random_projections",
    "ff": "local_goodness",
}
HPO_TRIALS = 8
L1_SEEDS = 3
L1_EPOCHS = 3
MAX_DRAWS = 64
HABIT = "TODO159 pass 4"
#: The active knobs both algorithms share, so the effort is the same scheme.
HPO_KEYS: tuple[str, ...] = (
    "geometry.hidden_dim",
    "geometry.num_layers",
    "geometry.init_scale",
    "update.step_size",
    "update.momentum",
    "credit.feedback_scale",
    "substrate.noise_level",
)
OUT = Path("/tmp/opencode/todo159-pass4")


@dataclass(frozen=True, slots=True)
class Arm:
    """One algorithm on one task: its box, its published config, its draws."""

    task: str
    algorithm: str
    habit: str = HABIT

    @property
    def credit(self) -> str:
        return ALGORITHMS[self.algorithm]

    @property
    def name(self) -> str:
        return f"{self.task}-{self.algorithm}"

    def published(self) -> Coordinate:
        reference = reference_system(self.task, device="cpu")
        axes = {axis: getattr(reference, axis) for axis in AXES}
        axes["credit"] = self.credit
        return coordinate_for(axes, self.task, device="cpu")

    def hpo(self) -> list[Coordinate]:
        base = self.published()
        specs = accepted_numeric(base)
        trials: list[Coordinate] = []
        attempts = 0
        while len(trials) < HPO_TRIALS and attempts < MAX_DRAWS:
            trial = len(trials)
            params = dict(base.params)
            for key in HPO_KEYS:
                spec = specs.get(key)
                if spec is None:
                    continue
                params[key] = _draw(key, trial, spec.domain.lo, spec.domain.hi)
            candidate = Coordinate.from_dict({**base.to_dict(), "params": params})
            attempts += 1
            if refusal_for(candidate, self.task, device="cpu") is None:
                trials.append(candidate)
        if len(trials) < HPO_TRIALS:
            msg = f"{self.name}: only {len(trials)} legal HPO draws"
            raise ValueError(msg)
        return trials


def _draw(key: str, trial: int, lo: object, hi: object) -> float | int:
    """The same relative point for the same key and trial, every arm."""
    if not isinstance(lo, int | float) or not isinstance(hi, int | float):
        msg = f"no finite domain for {key}"
        raise TypeError(msg)
    unit = random.Random(f"{HABIT}:{key}:{trial}")  # ruff: ignore[suspicious-non-cryptographic-random-usage] - fixed probe draw
    value = unit.random()
    if isinstance(lo, int) and isinstance(hi, int):
        return round(lo + value * (hi - lo))
    if lo > 0 and hi / lo >= 10:
        return float(math.exp(math.log(lo) + value * (math.log(hi) - math.log(lo))))
    return float(lo + value * (hi - lo))


def _question(arm: Arm, stage: str) -> str:
    label = "equal-effort HPO" if stage == "hpo" else "L1"
    return f"{arm.habit}: {label} {arm.algorithm} {arm.task}"


def _write_systems(path: Path, task: str, systems: Sequence[Coordinate]) -> None:
    payload = {
        "systems": [{"system": system.to_dict(), "task": task} for system in systems]
    }
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _arm_snapshots(
    snapshots: Sequence[BatchSnapshot], arm: Arm, stage: str
) -> list[Result]:
    question = _question(arm, stage)
    return [
        row
        for snap in snapshots
        if str(snap.header.get("question")) == question
        for row in snap.results
    ]


def _best(rows: Sequence[Result], direction: str) -> Result:
    scored = [row for row in rows if row.status == "ok" and row.score() is not None]
    if not scored:
        msg = "no ok rows to rank"
        raise ValueError(msg)
    return max(
        scored,
        key=lambda row: (
            float(row.score() or 0.0)
            if direction == "maximize"
            else -float(row.score() or 0.0)
        ),
    )


def stage_hpo(
    out: Path, tasks: Sequence[str], algorithms: Sequence[str], habit: str
) -> int:
    out.mkdir(parents=True, exist_ok=True)
    for task in tasks:
        for algorithm in algorithms:
            arm = Arm(task, algorithm, habit)
            path = out / f"hpo-{arm.name}.json"
            _write_systems(path, task, arm.hpo())
            print(f"staged {path}")
    return 0


def stage_l1(
    results_dir: Path,
    out: Path,
    tasks: Sequence[str],
    algorithms: Sequence[str],
    habit: str,
) -> int:
    snapshots = scan_batches(results_dir)
    out.mkdir(parents=True, exist_ok=True)
    for task in tasks:
        _, direction, _ = ruler_for(task)
        for algorithm in algorithms:
            arm = Arm(task, algorithm, habit)
            rows = list(_arm_snapshots(snapshots, arm, "hpo"))
            best = _best(rows, direction)
            tuned = Coordinate.from_dict(dict(best.system))
            path = out / f"l1-{arm.name}.json"
            _write_systems(path, task, [arm.published(), tuned])
            print(f"staged {path} (best L0 {best.score():.4f})")
    return 0


def _seeded(rows: Sequence[Result], system_hash: str) -> dict[int, float]:
    scores: dict[int, float] = {}
    for row in rows:
        score = row.score()
        if row.system_hash == system_hash and score is not None:
            scores[row.seed] = float(score)
    return scores


def report(
    results_dir: Path, tasks: Sequence[str], algorithms: Sequence[str], habit: str
) -> int:
    snapshots = scan_batches(results_dir)
    print("| task | algorithm | budget | published | tuned | delta | 95% CI |")
    print("|---|---|---:|---:|---:|---:|---|")
    budgets: dict[str, list[int]] = {name: [] for name in algorithms}
    for task in tasks:
        _, direction, _ = ruler_for(task)
        for algorithm in algorithms:
            arm = Arm(task, algorithm, habit)
            hpo = _arm_snapshots(snapshots, arm, "hpo")
            l1 = _arm_snapshots(snapshots, arm, "l1")
            tuned_system = _best(hpo, direction).system
            tuned = Coordinate.from_dict(dict(tuned_system))
            published = arm.published()
            published_scores = _seeded(l1, published.cell_key())
            tuned_scores = _seeded(l1, tuned.cell_key())
            seeds = sorted(set(published_scores) & set(tuned_scores))
            diffs = [
                (
                    tuned_scores[seed] - published_scores[seed]
                    if direction == "maximize"
                    else published_scores[seed] - tuned_scores[seed]
                )
                for seed in seeds
            ]
            stats = paired_stats(diffs)
            ok = len([row for row in hpo if row.status == "ok"])
            budgets[algorithm].append(HPO_TRIALS)
            effect = stats["effect"]
            delta = float(effect) if isinstance(effect, int | float) else 0.0
            low, high = stats["lo"], stats["hi"]
            interval = (
                f"[{float(low):.4f}, {float(high):.4f}]"
                if isinstance(low, int | float) and isinstance(high, int | float)
                else "n<2"
            )
            print(
                f"| {task} | {algorithm} | {HPO_TRIALS} ({ok} ok) "
                f"| {fmean(published_scores.values()):.4f} "
                f"| {fmean(tuned_scores.values()):.4f} "
                f"| {delta:+.4f} | {interval} |"
            )
    print()
    print(
        "declared budget per algorithm: "
        + "; ".join(f"{name} {values}" for name, values in budgets.items())
    )
    print(
        "delta > 0 means the tuned configuration scored better in the ruler's "
        "direction; no verdict."
    )
    return 0


def _selection(raw: str, allowed: Sequence[str], name: str) -> tuple[str, ...]:
    values = tuple(part.strip() for part in raw.split(",") if part.strip())
    unknown = sorted(set(values) - set(allowed))
    if not values or unknown:
        msg = f"--{name} must name a subset of {', '.join(allowed)}; got {raw!r}"
        raise ValueError(msg)
    return values


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/exp"))
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--tasks", default=",".join(TASKS))
    parser.add_argument("--algorithms", default=",".join(ALGORITHMS))
    parser.add_argument("--habit", default=HABIT)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--stage-hpo", action="store_true")
    group.add_argument("--stage-l1", action="store_true")
    group.add_argument("--report", action="store_true")
    args = parser.parse_args()
    from computronium.experiment.registry.task_registry import get_task_registry

    tasks = _selection(args.tasks, get_task_registry().task_ids(), "tasks")
    algorithms = _selection(args.algorithms, tuple(ALGORITHMS), "algorithms")
    if args.stage_hpo:
        return stage_hpo(args.out, tasks, algorithms, args.habit)
    if args.stage_l1:
        return stage_l1(args.results_dir, args.out, tasks, algorithms, args.habit)
    return report(args.results_dir, tasks, algorithms, args.habit)


if __name__ == "__main__":
    raise SystemExit(main())
