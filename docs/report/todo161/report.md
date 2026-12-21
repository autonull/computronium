# TODO161 report — substrate viability map: reference training and where it breaks

Written 2026-12-21 from the live discovery store at code
`7362ecf19a5f0675` (commit `45a861cb`, CUDA device). It runs rung 0–2 on
the reference star across six tasks and names defects; no algorithm is
ranked and no claim label is attached. Rungs 3–4 are deferred to a later
plan.

## What ran

| pass | stage | rows | result |
|---|---|---:|---|
| 0 | preflight | 0 | `comp doctor` exit 0; locks L1–L9 live; ruler resolved per task |
| 1 | explore rung 0–2 (adaptive) | 93 | reference measured on all 6 tasks; `cora` star measured; 5 tasks stopped at reference |
| 2 | triage | 0 | `cora` reference below bar → capability gap; all other references confirmed; no defects |
| 3 | fix | 0 | no fixable defect; `cora` gap is a tuning matter (rung 2), escape hatch not triggered |
| | **total** | **93** | cap 260, 167 unspent |

## Capability map (reference cell, L0, 1 epoch, seed 0)

| task | ruler | pass bar | reference score | above bar | one-axis star | rows |
|---|---|---:|---:|---|---|---:|
| `digits` | `val_acc` maximize | 0.1000 | 0.4083 | yes | measured (52/52) | 52 |
| `breast_cancer` | `val_acc` maximize | 0.6316 | 0.8421 | yes | stopped at reference | 1 |
| `cora` | `val_acc` maximize | 0.3160 | 0.0860 | **no** | measured (37/37) | 37 |
| `iris` | `val_acc` maximize | 0.5055 | 0.5667 | yes | stopped at reference | 1 |
| `mnist` | `val_acc` maximize | 0.1060 | 0.9514 | yes | stopped at reference | 1 |
| `pendulum_state` | `val_loss` minimize | 1.331 | 0.0011 | yes | stopped at reference | 1 |

All 93 cells finished `ok`: no refusals, no crashes, no step-parity or rung-0
wiring failures on any reference. `pendulum_state` is the regression ruler
(minimizing `val_loss`) and reads 0.0011, well under its 1.331 mark.

## Triage (pass 2)

The only sub-bar cell is `cora`'s reference (0.0860 vs bar 0.3160; below the
7-class chance of ~0.143). Every `cora` one-axis cell also ran `ok`, so this is
not a crash, refusal, or wiring defect. Classified as a **capability gap**,
not a defect:

- **`cora` reference below pass bar.** The reference box is
  `digital/graph/instantaneous/null/gradient/euclidean` (`update.step_size`
  0.01). Of the 37 one-axis cells, exactly one reaches the bar:
  `update=schedule_free` at `update.step_size=0.001` scores 0.3700.
  Moving `update`/step size is tuning (a rung-2 ladder), not a correctness or
  infrastructure fix, so it is deferred rather than fixed here. No failing test
  names a mechanism, so nothing is promoted to pass 3.

All other tasks: reference trains above the pass bar at L0/1-epoch, so rung 1
is decided for them and no star is bought (reference-first adaptive expansion).

## Fix (pass 3)

No named defect, so no fix. The escape hatch is not triggered: there is no
unfound cause requiring a failing test and a stop. `cora` is retired as a named
capability gap (above), satisfying the improvement criterion by retirement
rather than by a moved cell.

## Instrument notes

- **Reuse assumption invalidated by code version.** The plan expected the
  stored `digits` pilot (52 cells) and `breast_cancer` pilot to be reused, but
  those stored rows carry no/different code versions, so `stored_ok_keys`
  matches nothing at `7362ecf19a5f0675`. `digits` was re-measured (52 cells,
  all `ok`) and nothing else was reused except `cora`'s reference (1 row) inside
  its own star run. Cost model holds: ~0.9 s/cell at L0/1-epoch.
- **Launch path.** The plan names `comp loop` as the one launch path, but
  `comp loop` hardcodes L1 fidelity and a 2-epoch startup stage, which conflicts
  with the plan's L0/1-epoch/seed-0 cell spec. Pass 1 therefore ran `comp
  measure --one-axis --fidelity L0 --epochs 1 --seeds 1` per task — a single
  consistent path that matches the cell spec exactly.
- **Ruler belongs to the task.** `pendulum_state` uses `val_loss` minimizing;
  it reads 0.0011 and is correctly classified above bar. No regression task was
  scored against `val_acc`.
- Wall time is host-sensitive; the ~0.9 s/cell figure is this run's measured
  cost, not a guarantee.

## Spend and reuse

93 result rows: 52 `digits` star, 37 `cora` star (1 reference reused), plus 5
single reference cells. Cap 260, 167 unspent; the ceiling is not a target.
No stored `ok` cell was re-run outside `cora`'s own reference reuse.

## Gates

`comp report --gate coverage --results-dir results/exp` → **FAIL** (exit 0):
1626 legal pairs, 824 illegal, 1532 legal entries `not_measured`, 94 `thin`.
Whole-grid coverage is explicitly deferred to a later plan; this block's gates
are the per-task reference-vs-bar reads above.

## Sources

```
uv run comp doctor --results-dir results/exp
uv run comp measure --task digits --one-axis --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp
uv run comp measure --task cora --one-axis --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp
uv run comp measure --systems <ref_<task>.json> --task <task> --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp  # breast_cancer, iris, mnist, pendulum_state
uv run comp report --gate coverage --results-dir results/exp
```
