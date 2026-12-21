# TODO160 — recovery generalisation and the cheap region at L1

## Why

`TODO159.md` closed 2026-12-19. Its report measured four task families,
the capability map, the legality-aware sampler, 75/75 standalone parity
and one equal-effort recovery pilot. The next brief
(`docs/report/todo159/next-brief.md`) leaves two questions open, and both
are cheap to answer:

- **Does the FA recovery generalise?** On `digits`, `credit.random_projections`
  moved from 0.0917 published to 0.7593 tuned under a declared 8-trial
  budget (delta +0.6676 [0.6389, 0.7028]). One task cannot separate a
  property of the channel from a property of the task.
- **Does the cheap point hold at L1?** The Pareto front carries three
  cells below 0.2 s: `digits` 0.6861@0.19, `breast_cancer` 0.9561@0.08,
  `cora` 0.0580@0.02. They were read at L0; a screening read is not a
  schedule.

FF is parked by the pilot (delta +0.0083 on `digits`, interval crosses 0),
so no new FF rows are spent. Parity is closed at 75/75. New primitives, the
whole-grid census and any mechanism claim stay out of scope.

**Status: closed 2026-12-19.** Successor to `TODO159.md`.

## Design decisions (binding for this plan)

- **Reuse the screen.** Pass 3 already spent 32 L0 trials on
  `breast_cancer` and `cora`; that screen is not re-bought. The new rows
  are the FA arm's 8-trial tuning and its L1 contrast, plus the nine
  cheap-cell seeds.
- **One generator.** The pass-4 pilot script is parameterized by task,
  algorithm and question habit. No second copy of the staging logic.
- **Same effort, same scheme.** Eight legal L0 draws per arm on the same
  seven shared knobs at the same relative points; published and tuned
  measured on seeds 0–2 at L1, 3 epochs. The declared budget reaches the
  report.
- **Coordinates, not verdicts.** Deltas are recovery measurements with 95%
  intervals; no algorithm is ranked and no claim label is attached.
- **Cheap cells are named by provenance.** The three cells come from the
  TODO159 Pareto table by system hash, are re-read at L1 on three seeds
  with `--no-reference`, and are reported against their L0 read.
- **Caps are ceilings.** The brief allows 140 rows; this block plans 37
  and spends a retry allowance only on an instrument failure.

## Planned passes

| pass | stage | question | population | rows | stop rule |
|---|---|---|---|---|---|
| 0 | preflight | Is the FA arm legal on both tasks and is the store reusable? | 2 tasks; 3 cheap cells | 0 | published FA is legal on both tasks; cheap cells resolve to one system hash each |
| 1 | FA matched effort | Does the `digits` recovery generalise? | 2 tasks × FA | 28 | 8 legal L0 draws per task; published and tuned L1 on 3 shared seeds; delta and 95% interval |
| 2 | cheap region | Does the cheap point hold at L1? | 3 cells | 9 | each cell measured at L1 on seeds 0–2; score and median price with intervals |
| 3 | consolidate | Does the evidence change the next block? | report, docs | 0 | report regenerated; gates exit 0; next brief written |

### Pass 0 — preflight

- Check `refusal_for` accepts `credit.random_projections` on the task
  reference of `breast_cancer` and `cora`, with `feedback_scale=0.01`.
- Resolve the three TODO159 Pareto cells to one system hash each and
  confirm their L0 readings.
- No result rows.

### Pass 1 — FA at matched effort on two more tasks

- Stage eight legal L0 draws per task with the pass-4 scheme over
  `geometry.hidden_dim`, `geometry.num_layers`, `geometry.init_scale`,
  `update.step_size`, `update.momentum`, `credit.feedback_scale` and
  `substrate.noise_level`.
- Measure each arm's published configuration and best tuned configuration
  at L1, 3 epochs, seeds 0–2, with `--no-reference`.
- Report published, tuned, delta (positive = tuned better in the ruler's
  direction), 95% bootstrap interval and the declared budget. No verdict.
- Rows: 2 × (8 + 6) = 28.

### Pass 2 — cheap region at L1

- Re-measure `digits` `ea6c31089c2a` (0.6861@0.19 s), `breast_cancer`
  `ea6c31089c2a` (0.9561@0.08 s) and `cora` `dbc14e4affcb`
  (0.0580@0.02 s) at L1, 3 epochs, seeds 0–2, with `--no-reference`.
- Report per cell: L0 score and price, L1 mean score with a 95% interval,
  median price and the speed-up or slow-down against the L0 read.
- Rows: 3 × 3 = 9.

### Pass 3 — consolidate

- Write `docs/report/todo160/report.md` from the stored rows: the two FA
  deltas, the three cheap-cell contrasts and the reuse note.
- Write the next brief from the evidence; name any failure, do not drop it.
- Run the live gates and the affected test tier; record exit codes.

## Efficiency rules

- **Reuse before spend.** The pass-3 L0 screens at `breast_cancer` and
  `cora` are read, not repeated.
- **One schedule per stage.** L0 tuning is 1 epoch; the L1 contrast is 3
  epochs on seeds 0–2. No sweep.
- **No reference insertions.** `--no-reference` keeps the cheap cells at
  exactly nine rows and the FA contrast at twelve.
- **Probe work spends no library surface.** The generator is a script; the
  equal-effort and reuse rules are already locked by tests.

## Failure taxonomy

| class | signal | action | artifact |
|---|---|---|---|
| illegal arm | `refusal_for` names the published FA cell | name the task and stop that arm; do not force the axis | preflight note |
| non-finite cell | `val_ppl` or `val_acc` non-finite | keep the row, name the failure | report row |
| instrument kill | SIGKILL, blocked, or timeout on a legal cell | route by device; spend only the retry allowance | guard row |
| missing cheap cell | the named hash has no pass-3 row | stop pass 2; correct the provenance before spending | preflight note |

## Success criteria

- **FA:** eight legal L0 draws per task; published and tuned measured on
  three shared seeds at L1; delta and 95% interval reported; declared
  budget recorded; no verdict label.
- **Cheap region:** each of the three cells has three L1 seeds; score and
  median price reported with an interval; the L0 read is shown for the
  contrast.
- **Reuse:** no fresh 32-trial L0 sweep; the stored pass-3 screen is cited.
- **Docs:** `docs/report/todo160/report.md` exists; the next brief is
  written; README needs no change unless a command changed.
- **Hygiene:** `ruff format`, `ruff check` on changed files, strict
  `pyright` on new/rewritten modules, affected tier green.

## Plan-close checklist

- [x] FA published and tuned are legal and measured on both tasks.
- [x] The three cheap cells are re-read at L1 on seeds 0–2.
- [x] Deltas and intervals are in the report; no verdict labels.
- [x] The pass-3 L0 screen is reused, not re-run.
- [x] Gates and the affected tier exit 0; docs regenerate.
- [x] The next brief is written from the evidence.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-19 | plan start | Successor to TODO159 from `docs/report/todo159/next-brief.md`. Preflight: published FA (`random_projections`, `feedback_scale=0.01`) is legal on `breast_cancer` and `cora`; the three cheap Pareto cells resolve to `ea6c31089c2a` (digits, 8970 params, 3 epochs), `ea6c31089c2a` (breast_cancer, 6274 params, 3 epochs) and `dbc14e4affcb` (cora, 49287 params, 1 epoch). No rows spent. |
| 2026-12-19 | pass 1 done | FA at matched effort at code `3a37259634ab` (CUDA): 16 L0 HPO rows (8/8 legal on each task) + 12 L1 rows (seeds 0–2), 28 rows. `breast_cancer` published 0.5000, tuned 0.9211, delta +0.4211 [0.2105, 0.5526]; tuned cell reads 0.9211 on every seed. `cora` published 0.0993, tuned 0.2000, +0.1007 [0.0040, 0.2300]; the tuned L1 mean sits below its single-seed L0 best 0.3160. The pass-3 32-trial L0 screens were read, not repeated. `scripts/probes/todo159_recovery.py` now takes `--tasks`, `--algorithms` and `--habit`; the TODO159 defaults still regenerate pass 4. |
| 2026-12-19 | pass 2 done | The three TODO159 cheap Pareto cells re-read at L1 (3 epochs, seeds 0–2, `--no-reference`), 9 rows, all `ok`: `digits` 0.6324 [0.5806, 0.7028] at 0.22 s median (L0 0.6861@0.25); `breast_cancer` 0.9474 [0.9386, 0.9561] at 0.08 s (L0 0.9561@0.20 at 3 epochs); `cora` 0.1007 [0.0580, 0.1220] at 0.04 s median (L0 1-epoch 0.0580@0.02). The cora seed-0 wall time 0.67 s is a first-run warm-up; seeds 1–2 read 0.04 s. The cora batch logs the FA kernel fallback notice; rows are `ok`. `scripts/probes/todo160_cheap.py` stages and reports. 37/140 rows. |
| 2026-12-19 | pass 3 done | Published `docs/report/todo160/report.md` (FA per-seed table, cheap-cell L0/L1 contrast, reuse and spend, instrument notes) and `docs/report/todo160/next-brief.md` (FA vs reference needs a framework decision; cheap points need a fresh seed list; FF needs a design change; no rows assigned). No rows spent. Gates: affected tier 0 priced files (0.95 s); docs tier green (`build_site`, `build_readme`, `cheatsheet` checks plus 8 lock tests); fast tier 2,085 passed / 213 skipped in 53.21 s, exit 0. |
| 2026-12-21 | plan close | All four passes complete; 37/140 rows spent (0 preflight, 28 FA, 9 cheap region, 0 consolidate). `docs/report/todo160/report.md` and `docs/report/todo160/next-brief.md` published; affected tier and docs tier green; committed as `c67c476d`. Working tree clean. No remaining work in this plan; the open follow-ups below are deferred to a new plan and spend no rows here. |

### Result ledger

| pass | cap | spent | remaining |
|---|---:|---:|---:|
| 0 | 0 | 0 | 0 |
| 1 | 28 | 28 | 0 |
| 2 | 9 | 9 | 0 |
| 3 | 0 | 0 | 0 |
| total | 140 | 37 | 103 |

The pass caps are the planned spend; 140 is the brief's ceiling, not a
target. Every row is `ok`; no failure class fired and the retry
allowance is unspent.

## Remaining work

- **None in this plan.** All plan-close checklist items are [x]; the block
  is closed (2026-12-19) and committed as `c67c476d`.
- **Deferred to a new plan (no rows here):** FA against the task reference
  at equal effort (framework decision first), a fresh-seed confirmation of
  the cheap points, and an FF design change.
- **Out of scope:** new primitives, the whole-grid census, physical
  hardware and any mechanism claim.
