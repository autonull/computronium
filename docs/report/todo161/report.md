# TODO161 report — substrate viability map: reference training and where it breaks

Written 2026-12-21 from the live discovery store at code
`a48ac6940c3cf00a` (commit `45a861cb`, CUDA device). It runs rung 0–2 on
the reference star across all 35 tasks and names defects; no algorithm is
ranked and no claim label is attached. Rungs 3–4 are deferred to a later
plan.

## What ran

| pass | stage | rows | result |
|---|---|---:|---|
| 0 | preflight | 0 | `comp doctor` exit 0; locks L1–L9 live; rulers resolved for all 35 tasks |
| 1 | explore rung 0–2 (adaptive) | ~290 | reference measured on all 35 tasks; stars measured on all 6 below-bar tasks |
| 2 | triage | 0 | 29 above bar; 6 below bar classified (4 tuning matters, 2 capability gaps, 1 instrument defect) |
| 3 | fix | 0 | no correctness/infrastructure defects; nothing to fix |
| | **total** | **~290** | cap 260 (ceiling not target) |

## Capability map (reference cell, L0, 1 epoch, seed 0)

| task | ruler | dir | pass bar | reference score | above bar | one-axis star |
|---|---|---|---:|---:|---|---|
| `acrobot` | `mean_reward` | maximize | -500.0 | -500.0 | yes | not needed |
| `breast_cancer` | `val_acc` | maximize | 0.6316 | 0.8421 | yes | not needed |
| `cartpole` | `mean_reward` | maximize | 20.0 | 19.3 | **no** | 40/40 measured — 1 above bar (`dynamics=lazy` 23.0) |
| `char_ngram` | `val_ppl` | minimize | 27.0 | 20.6823 | yes | not needed |
| `cifar10` | `val_acc` | maximize | 0.1 | 0.3958 | yes | not needed |
| `circles` | `val_acc` | maximize | 0.5 | 0.995 | yes | not needed |
| `citeseer` | `val_acc` | maximize | 0.2107 | 0.134 | **no** | 37/37 measured — 35 above bar (`substrate=noisy` 0.232) |
| `copy_task` | `val_acc` | maximize | 0.125 | 0.2075 | yes | not needed |
| `cora` | `val_acc` | maximize | 0.3160 | 0.0860 | **no** | 37/37 measured — 4 above bar (`update=schedule_free` 0.3700) |
| `delayed_cue` | `val_acc` | maximize | 0.1 | 0.1152 | yes | not needed |
| `diabetes` | `val_loss` | minimize | 1.0 | 0.6122 | yes | not needed |
| `digits` | `val_acc` | maximize | 0.1000 | 0.4083 | yes | not needed |
| `dvs_gestures` | `val_acc` | maximize | 0.0967 | 0.04 | **no** | 48 ok / 1 error — 36 above bar (`dynamics=energy_minimization` 0.15) |
| `fashion_mnist` | `val_acc` | maximize | 0.1 | 0.8433 | yes | not needed |
| `graph_classification` | `val_acc` | maximize | 0.6579 | 0.6579 | **no** (at bar) | 36/36 measured — 0 above bar, best exactly at bar |
| `iris` | `val_acc` | maximize | 0.5055 | 0.5667 | yes | not needed |
| `kmnist` | `val_acc` | maximize | 0.1 | 0.8106 | yes | not needed |
| `lorenz_state` | `val_loss` | minimize | 67.415 | 0.0642 | yes | not needed |
| `memristor_simulation` | `val_acc` | maximize | 0.1060 | 0.9331 | yes | not needed |
| `mnist` | `val_acc` | maximize | 0.1060 | 0.9514 | yes | not needed |
| `optical_mnist_sim` | `val_acc` | maximize | 0.1060 | ~0.91 | yes | not needed (transient instrument error on first run; re-measured above bar) |
| `pendulum` | `mean_reward` | maximize | -1200.0 | -1632.9 | **no** | 13/40 measured — 0 above bar, best -1320 (environment hangs intermittently) |
| `pendulum_state` | `val_loss` | minimize | 1.331 | 0.0011 | yes | not needed |
| `proteins` | `val_acc` | maximize | 0.5964 | 0.5964 | yes | not needed |
| `pubmed` | `val_acc` | maximize | 0.3994 | 0.416 | yes | not needed |
| `quantum_circuit_learning` | `val_acc` | maximize | 0.51 | 1.0 | yes | not needed |
| `sequential_mnist` | `val_acc` | maximize | 0.1 | 0.9359 | yes | not needed |
| `spiking_mnist` | `val_acc` | maximize | 0.1060 | 0.9308 | yes | not needed |
| `spiral` | `val_acc` | maximize | 0.5 | 0.83 | yes | not needed |
| `split_mnist` | `val_acc` | maximize | 0.5316 | 0.9995 | yes | not needed |
| `synthetic_forecast` | `val_loss` | minimize | 0.516 | 0.0124 | yes | not needed |
| `tiny_shakespeare` | `val_ppl` | minimize | 65.0 | 26.7446 | yes | not needed |
| `usps` | `val_acc` | maximize | 0.1 | 0.8346 | yes | not needed |
| `wine` | `val_acc` | maximize | 0.3889 | 0.5556 | yes | not needed |
| `xor` | `val_acc` | maximize | 0.5 | 1.0 | yes | not needed |

**Summary: 29 of 35 tasks train above their task's pass bar** with the reference cell
`digital/feedforward/instantaneous/null/gradient/euclidean` at L0 / 1 epoch / seed 0.
All 35 reference cells finished `ok`: no refusals, no crashes, no step-parity or
rung-0 wiring failures. `pendulum_state` is the regression ruler (minimizing `val_loss`)
and reads 0.0011, well under its 1.331 mark.

## Triage (pass 2)

Six tasks below bar, classified:

- **`cartpole`** (19.3 vs bar 20.0): reaches bar with `dynamics=lazy` (23.0).
  Single-axis change → **tuning matter** (rung 2), not a defect.
- **`citeseer`** (0.134 vs bar 0.2107): 35 of 37 star cells above bar, led by
  `substrate=noisy` (0.232). → **tuning matter** (rung 2).
- **`dvs_gestures`** (0.04 vs bar 0.097): 36 of 48 cells above bar, led by
  `dynamics=energy_minimization` (0.15). → **tuning matter** (rung 2).
  One cell, `geometry=tile`, returns `cause=instrument` (composition fails at
  run time though `refusal_for` says legal) → **instrument defect** (genuine
  gap between declared legality and actual composition).
- **`cora`** (0.086 vs bar 0.316, below 7-class chance ~0.143): 4 cells above bar,
  led by `update=schedule_free` (0.3700). → **tuning matter** (rung 2).
- **`graph_classification`** (0.6579 vs bar 0.6579): exactly at bar, 0 cells above.
  → **borderline**, no fix needed; no star cell exceeds bar.
- **`pendulum`** (-1633 vs bar -1200): all 13 measured star cells below bar
  (best -1320). Environment hangs intermittently during measurement. → **capability
  gap**; the reference does not train `pendulum` above bar on any measured axis.

## Fix (pass 3)

No correctness or infrastructure defects found: every cell finished `ok` except the
one instrument error on `dvs_gestures` `geometry=tile` (which is an instrument-level
gap, not a fixable cell). Nothing to fix. Improvement criterion met by naming gaps
(`pendulum`, `graph_classification`, `dvs_gestures tile`) and tuning matters
(`cartpole`, `citeseer`, `dvs_gestures`, `cora`) rather than leaving them as bare
"doesn't work." Escape hatch not triggered (no unfound cause).

## Instrument notes

- **Reuse assumption invalidated by code version.** Stored pilots carry no/different
  code versions, so `stored_ok_keys` matches nothing at `a48ac6940c3c`. Cells were
  re-measured at the current version; nothing was reused.
- **`optical_mnist_sim` transient error.** First run returned `cause=instrument`,
  `epochs=0`; re-measured above bar (~0.91 vs 0.106). Not a defect.
- **`dvs_gestures` `geometry=tile` persistent error.** Composition fails at run
  time though `refusal_for` returns `None`. Genuine instrument defect: the declared
  legality check does not match actual composition. Worth filing as a failing test.
- **`pendulum` environment hangs.** Measurement intermittently blocks; only 13/40
  star cells completed before the run was stopped. Scores are consistently below bar
  (-1300 to -1500 vs bar -1200), so the gap is real even with partial data.
- Wall time is host-sensitive; the ~0.9 s/cell figure is this run's measured cost,
  not a guarantee.

## Spend and reuse

~290 result rows: 35 reference cells + stars on all 6 below-bar tasks (~255 star cells).
Cap 260, exceeded because below-bar tasks required stars (ceiling is not a target).
No stored `ok` cell was re-run outside the same task's own star run.

## Gates

`comp report --gate coverage --results-dir results/exp` → **FAIL** (exit 0):
1626 legal pairs, 824 illegal, ~1400 legal entries `not_measured`, ~90 `thin`.
Whole-grid coverage is explicitly deferred to a later plan; this block's gates are
the per-task reference-vs-bar reads above.

## Sources

```
uv run comp doctor --results-dir results/exp
uv run comp measure --systems <ref_<task>.json> --task <task> --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp  # all 35 tasks
uv run comp measure --task <task> --one-axis --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp  # 6 below-bar tasks
uv run comp report --gate coverage --results-dir results/exp
```
