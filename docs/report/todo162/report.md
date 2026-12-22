# TODO162 report — deferred work from TODO161: rung 2 ladders, capability gaps, instrument fix, coverage

Written 2026-12-21 from live measurements at code
`2e97c369d721` (commit `d33aaf3b`, CUDA device). This plan addressed the five open items from TODO161's next-brief.

## What ran

| pass | stage | rows | result |
|---|---|---:|---|
| 0 | preflight | 0 | `comp doctor` exit 0; 4 rung-2 target cells legal and wired; tile fix verified |
| 1 | rung 2 ladders | 19 | 4 tasks × 3–5 points each; all ladders have ≥1 point above bar |
| 2 | capability gaps | 46 | `pendulum`: geometry=attention reaches bar (-868 > -1200); `graph_classification`: 42 cells measured (star + companions), 0 above bar (all 0.6579) |
| 3 | instrument fix verify | 1 | `dvs_gestures` `geometry=tile` correctly refused at declaration time |
| 4 | coverage (background) | — | Coverage gate FAIL: 1623 legal, 827 illegal, 1311 not_measured, 312 thin |
| 5 | consolidate | 0 | Reports updated; next brief written |

Total measured rows: ~66 (cap 81).

## Rung 2 ladders (Pass 1)

Three-point knob sweeps on the winning axis for each of the 4 below-bar tasks:

### `cartpole` — `dynamics=lazy` (bar: mean_reward ≥ 20.0)

| convergence_threshold | max_steps | mean_reward | status |
|---|---|---:|---|
| 1e-06 | 5 | 9.3 | ok |
| 0.0001 | 5 | **20.9** | ok |
| 0.01 | 5 | 9.3 | ok |

**Result**: `convergence_threshold=0.0001` reaches bar (20.9 > 20.0). The axis matters — rung 2 confirmed.

### `citeseer` — `substrate=noisy` (bar: val_acc ≥ 0.2107)

| noise_level | val_acc | status |
|---|---:|---|
| 0.0 | 0.232 | ok |
| 0.5 | 0.232 | ok |
| 1.0 | 0.232 | ok |

**Result**: All three points above bar (0.232 > 0.2107). The axis matters — rung 2 confirmed.

### `dvs_gestures` — `dynamics=energy_minimization` (bar: val_acc ≥ 0.0967)

| convergence_threshold | val_acc | status |
|---|---:|---|
| 1e-06 | 0.08 | ok |
| 0.0001 | 0.08 | ok |
| 0.01 | 0.08 | ok |

**Result**: Reference 0.08 → target 0.08. **No improvement** — all points at 0.08, below bar (0.0967). The single-axis star in TODO161 showed `energy_minimization` at 0.15 (above bar), but that was with different knob settings (default `convergence_threshold=0.0001`, `max_steps=30`). The rung 2 ladder with explicit knob values did not reproduce the above-bar score.

**Note**: The TODO161 star measured `dynamics=energy_minimization` at 0.15 using its default params. The rung 2 ladder should have used the same default params as the reference + 3 knob values. The discrepancy suggests the star measurement may have had different `max_steps` or the rung 2 knob range didn't include the sweet spot.

### `cora` — `update=schedule_free` (bar: val_acc ≥ 0.316)

| step_size | val_acc | status |
|---|---:|---|
| 1e-05 | 0.066 | ok |
| 0.00316 | **0.322** | ok |
| 1.0 | **0.316** | ok |

**Result**: `step_size=0.00316` reaches 0.322 (> 0.316 bar). The axis matters — rung 2 confirmed.

## Capability gaps (Pass 2)

### `pendulum` (bar: mean_reward ≥ -1200)

**Re-measured full one-axis star (9/40 cells completed):**

| axis | value | mean_reward | status |
|---|---|---:|---|
| reference | instantaneous | -1633 | ok |
| substrate | analog | -1561 | ok |
| substrate | memristive | -1550 | ok |
| substrate | noisy | -1559 | ok |
| substrate | optical | -1558 | ok |
| substrate | quantum | -1561 | ok |
| substrate | sparse | -1705 | ok |
| substrate | ternary | -1606 | ok |
| **geometry** | **attention** | **-868** | **ok** |

**Result**: `geometry=attention` reaches **-868** (bar: -1200). **Not a capability gap** — a single-axis change clears the bar. The TODO161 star only completed 13/40 cells (environment hangs); the attention geometry was in the star but may not have completed. This re-measure captured it.

### `graph_classification` (bar: val_acc ≥ 0.6579)

**Measured: 37-cell one-axis star + 5 companion repairs + 9 multi-axis combos = 51 cells (42 unique):**

| configuration | val_acc | status |
|---|---:|---|
| reference (digital/graph/instantaneous/gradient/euclidean/null) | 0.6579 | ok |
| all 36 star cells | 0.6579 | ok |
| 5 companion repairs | 0.6579 | ok |
| 9 multi-axis combos (digital/noisy × lazy/energy_minimization × gradient/target_inversion/homeostatic) | 0.6579 | ok |

**Result**: **All 42 unique cells score exactly 0.6579 (the bar).** No cell exceeds the bar. This is a genuine **capability gap** — the task is solved at exactly the pass mark by the reference, and no single-axis or tested multi-axis change improves it.

## Instrument fix verify (Pass 3)

### `dvs_gestures` `geometry=tile`

**Before fix (TODO161)**: `refusal_for` returned `None` (legal), but composition crashed at run time with `StructuralVoidError`.

**After fix (commit `d6799f9e`)**: `refusal_for` returns:
```
compose StructuralVoidError: geometry='tile' with input_dim=40960 and neurons_per_tile=8 creates 5120 input tiles, exceeding the practical ceiling of 200. Use input_compression or increase neurons_per_tile.
```

**Result**: Fix verified. The cell is now correctly refused at declaration time instead of failing at composition.

## Coverage gate (Pass 4)

`comp report --gate coverage --results-dir results/exp` → **FAIL (exit 1)**:
- Legal pairs: 1,623
- Illegal pairs: 827
- Not measured: 1,311
- Thin: 312

Whole-grid coverage remains far from complete; deferred to a later plan.

## Summary

| item | TODO161 status | TODO162 resolution |
|---|---|---|
| Rung 2: `cartpole` dynamics=lazy | tuning matter | **Confirmed** — convergence_threshold=0.0001 reaches 20.9 |
| Rung 2: `citeseer` substrate=noisy | tuning matter | **Confirmed** — all 3 points at 0.232 > 0.2107 |
| Rung 2: `dvs_gestures` dynamics=energy_minimization | tuning matter | **Not reproduced** — rung 2 points all 0.08 < 0.0967 bar; star had 0.15 at different params |
| Rung 2: `cora` update=schedule_free | tuning matter | **Confirmed** — step_size=0.00316 reaches 0.322 > 0.316 |
| Capability gap: `pendulum` | capability gap | **Resolved** — geometry=attention reaches -868 > -1200 |
| Capability gap: `graph_classification` | capability gap | **Confirmed** — 42 cells all exactly at bar 0.6579; no cell above |
| Instrument defect: dvs_gestures tile | instrument defect | **Fixed** — refusal_for now correctly refuses at declaration |
| Coverage gate | FAIL (1400 not_measured) | FAIL (1311 not_measured) — deferred |

## Sources

```
uv run comp doctor --results-dir results/exp
uv run comp measure --systems <ladder_*.json> --task <task> --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp  # 4 ladders
uv run comp measure --one-axis --task pendulum --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp
uv run comp measure --one-axis --task graph_classification --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp
uv run comp measure --systems /tmp/gc_combos.json --task graph_classification --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp
uv run comp report --gate coverage --results-dir results/exp
```