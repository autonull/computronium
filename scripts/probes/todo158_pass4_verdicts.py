"""TODO158 pass 4: the acrobot power verdict and the delayed_cue matched box.

Both verdicts read stored rows, so the probe re-derives them from the store
rather than from this session's notes:

* ``acrobot``: pair the frozen pilot rows at equal epochs per seed (the
  candidate ``318598343ac4`` and the reference), and invert the paired
  ``mde`` at the pre-registered margin
  ``max(0.05 * |reference mean|, 0.5 * paired SD)``. The pilot reads
  +28.9 / +0.9 ``mean_reward`` on seeds 0 / 1, so the margin is 9.9 and
  the smallest ``n_max`` whose ``mde`` clears it is 32 pairs (64 rows),
  above pass 4's 32-row cap: a power verdict, no confirm rows.

* ``delayed_cue``: at L1, 4 epochs, tune both arms over the declared
  three-point ``update.step_size`` ladder (1e-5, 1e-3, 1.0). The best
  point is 1.0 for the reference and 1e-3 for the TODO156 treatment
  (``mean_norm``), then six paired fresh seeds 10-15 compare the two
  best boxes. The TODO156 claim (+0.0612 ``val_acc``, CI
  [0.0350, 0.0874]) reverses: 0.2894 vs 0.1751, effect +0.1143 for the
  reference, 95% CI [0.0873, 0.1392], p=0.03125, mde 0.0283 at a 0.02
  margin.

Measured regime: frozen code version
``ec992f95eb57023a62bd591a1421a749cc4e7ef3ef91f1a9114ca5dd286874b5``,
CPU, single worker per job. Batches: ``todo158-pass4-tune`` (7 rows),
``todo158-pass4-bestpoints`` (6), ``todo158-pass4-rung4`` (18).
"""

from __future__ import annotations

import statistics
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import cast

from computronium.measure.batch import BatchSnapshot, scan_batches
from computronium.measure.claims import paired_stats

FROZEN = "ec992f95eb57023a62bd591a1421a749cc4e7ef3ef91f1a9114ca5dd286874b5"
RESULTS = Path("results/exp")
PASS4_CAP = 32
REFERENCE_HASH = "4b3d26799f"
RL_ARM_HASH = "318598343a"
CLAIM_HASH = "f555acbe83"
TUNED_REFERENCE_HASH = "4075816f8c"
CANONICAL_HASH = "42b3f26f33"
_STEP_POINTS = (1e-5, 1e-3, 1.0)
_Z_SUM = 1.959963984540054 + 0.8416212335729143


def _rows(
    snapshots: Iterable[BatchSnapshot], batch: str, task: str
) -> list[tuple[int, str, float, float]]:
    found: list[tuple[int, str, float, float]] = []
    for snapshot in snapshots:
        if snapshot.id != batch:
            continue
        for row in snapshot.results:
            score = row.score()
            if row.task != task or row.status != "ok" or score is None:
                continue
            found.append((
                row.seed,
                row.system_hash[:10],
                float(score),
                float(row.walltime_s),
            ))
    return found


def _equal_epoch_pairs(
    snapshots: Sequence[BatchSnapshot], task: str, hashes: tuple[str, str]
) -> tuple[list[int], list[float], list[float]]:
    by_seed: dict[int, dict[int, dict[str, float]]] = {}
    for snapshot in snapshots:
        for row in snapshot.results:
            score = row.score()
            if row.task != task or row.status != "ok" or score is None:
                continue
            key = row.system_hash[:10]
            if key not in hashes or row.conditions.get("fidelity") != "L1":
                continue
            seed_rows = by_seed.setdefault(row.seed, {})
            seed_rows.setdefault(int(row.epochs_run), {})[key] = float(score)
    seeds: list[int] = []
    treatment: list[float] = []
    reference: list[float] = []
    for seed in sorted(by_seed):
        for epochs in sorted(by_seed[seed]):
            box = by_seed[seed][epochs]
            if hashes[0] in box and hashes[1] in box:
                seeds.append(seed)
                treatment.append(box[hashes[0]])
                reference.append(box[hashes[1]])
                break
    return seeds, treatment, reference


def _mde(sd: float, n: int) -> float:
    return _Z_SUM * sd / n**0.5


def main() -> None:
    snapshots = scan_batches(RESULTS)

    seeds, treatment, reference = _equal_epoch_pairs(
        snapshots, "acrobot", (RL_ARM_HASH, REFERENCE_HASH)
    )
    diffs = [a - b for a, b in zip(treatment, reference, strict=True)]
    mean_reference = statistics.mean(reference)
    sd = statistics.stdev(diffs)
    margin = max(0.05 * abs(mean_reference), 0.5 * sd)
    n_max = int((_Z_SUM * sd / margin) ** 2) + 1
    print("acrobot pilot seeds", seeds)
    print("acrobot reference", [round(v, 1) for v in reference])
    print("acrobot treatment", [round(v, 1) for v in treatment])
    print("acrobot paired diff", [round(v, 1) for v in diffs])
    print(
        "acrobot margin",
        round(margin, 2),
        f"(0.05*|ref mean {mean_reference:.1f}|, 0.5*sd {0.5 * sd:.2f})",
    )
    print(
        "acrobot n_max",
        n_max,
        "pairs,",
        n_max,
        "rows per arm ->",
        2 * n_max,
        "rows; pass-4 cap",
        PASS4_CAP,
        "=>",
        "reachable" if 2 * n_max <= PASS4_CAP else "power verdict",
    )
    print("acrobot mde at cap", round(_mde(sd, PASS4_CAP // 2), 2))

    print()
    tune = _rows(snapshots, "todo158-pass4-tune", "delayed_cue")
    for seed, key, score, walltime in sorted(tune):
        print("tune", seed, key, round(score, 4), round(walltime, 2))

    rung4 = _rows(snapshots, "todo158-pass4-rung4", "delayed_cue")
    by_seed: dict[int, dict[str, float]] = {}
    for seed, key, score, _ in rung4:
        by_seed.setdefault(seed, {})[key] = score
    paired_seeds = sorted(
        seed
        for seed, box in by_seed.items()
        if TUNED_REFERENCE_HASH in box and CLAIM_HASH in box
    )
    tuned = [by_seed[seed][TUNED_REFERENCE_HASH] for seed in paired_seeds]
    claim = [by_seed[seed][CLAIM_HASH] for seed in paired_seeds]
    canonical = [by_seed[seed][CANONICAL_HASH] for seed in paired_seeds]
    print("\nrung-4 seeds", paired_seeds)
    for seed in paired_seeds:
        print(
            "rung-4",
            seed,
            "tuned reference",
            round(by_seed[seed][TUNED_REFERENCE_HASH], 4),
            "claim",
            round(by_seed[seed][CLAIM_HASH], 4),
            "canonical",
            round(by_seed[seed][CANONICAL_HASH], 4),
        )
    print(
        "means",
        "tuned reference",
        round(statistics.mean(tuned), 4),
        "claim",
        round(statistics.mean(claim), 4),
        "canonical",
        round(statistics.mean(canonical), 4),
    )
    verdict = paired_stats([a - b for a, b in zip(tuned, claim, strict=True)])
    print("tuned reference minus claim", verdict)
    effect = cast("float", verdict["effect"])
    lo = cast("float", verdict["lo"])
    hi = cast("float", verdict["hi"])
    print(
        "claim minus tuned reference",
        {**verdict, "effect": -effect, "lo": -hi, "hi": -lo},
    )
    walltime = {
        key: statistics.mean([w for _, k, _, w in rung4 if k == key])
        for key in (TUNED_REFERENCE_HASH, CLAIM_HASH, CANONICAL_HASH)
    }
    print("walltime s", {k: round(v, 3) for k, v in walltime.items()})
    print("steps", _STEP_POINTS, "frozen", FROZEN[:12])


if __name__ == "__main__":
    main()
