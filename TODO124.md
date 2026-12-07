# TODO124 — The next batch: smooth, and remarkable

**Opened 2026-12-07, after the first breadth hour.** The plan is the contract;
the report is the session's turn. `TODO123.md` holds the report and the 2026-12-07
raw-data findings; `AGENTS.experimenting.md` holds the methodology.

## The principle (codified in `AGENTS.experimenting.md`)
**A missing comparison is a missing instrument, not a missing result.** The first
hour returned `0 contrasts`, and the raw records still answered four questions:
the outcome census, whether a cell ran, the per-task distribution, and the
clustering by axis. Every store with records has findings. "No results" is never
written before those four.

## Where the system is (measured 2026-12-07)
| fact | amount |
|---|---|
| the store | `results/todo123/hour1/loop.duckdb`, 144 cells, 6 tasks, digital only |
| the outcome | 79 timeout (55%), 27 unknown, 23 divergence, 13 runtime error, 2 numerical |
| the cells that ran | 36; 27 PASS |
| the surface | **0 contrasts** — no reference arm, and no single-axis pair |
| the seed shape | 226 boxes over 29 master seeds — no pair exists |
| the claim path | reads `map.json` ladders only — a loop cell cannot claim |
| one candidate | `thermodynamic_contrast + ortho_adam/recurrent` **0.972** on split-MNIST, 13,122 params, 99 s, n=1 |

## The readiness run (2026-12-07, after R1)
A 9-minute, 2-task campaign on the fixed seed set: `PREFLIGHT: READY`, 199
records, 30 PASS, 8 distinct seeds, **4 seeds shared by ≥2 boxes** — a matched
pair exists for the first time. The surface still found **0 contrasts**: at one
seed the 12 cells differ in many axes at once, so no single-axis pair exists.
R1 is necessary, not sufficient. R2 now carries both halves: a reference arm
**and** one-axis moves.

## The remaining fixes (R1–R11)

| # | the fix | the design | the price | the lock |
|---|---|---|---|---|
| R1 | **a fixed seed set per box** | seeds belong to the replicate index, never the cell: `SeedContext.replicate_seeds(n)`; discovery and confirmation sequences stay disjoint | 0.5 h | **DONE** — `test_two_boxes_at_one_replicate_share_a_seed` |
| R2 | **a reference arm, one axis at a time** | the search spends one cell per task at the base box (`gradient` + feedforward + instantaneous + null + the task's update), then moves **one axis per cell** from it; the reference is excluded from the Pareto. Measured 2026-12-07 (R1 done): 30 PASS cells, 7 seeds shared by ≥2 boxes, **0 single-axis pairs** — a random cross-product varies several axes at once, so shared seeds alone are not enough | 6 h | a surface lock: after N cells on a task, a single-axis matched pair exists |
| R3 | **the promotion bridge** | a promoted loop cell writes a `tuned`-shaped row into its family map; `claim_candidates` reads it as a second source with the same row shape | 6 h | `test_a_promoted_cell_becomes_a_claim_candidate` |
| R4 | **a cell watchdog** | `ExecutionLimits.cell_timeout_s`, injected into the cell; a cell over it is killed, recorded as `timeout`, its cycle salvaged | 4 h | `test_a_cell_over_its_watchdog_is_killed` |
| R5 | **a timeout's box** | a timed-out cell records its box, its fidelity and the phase it died in (`_collect_all_metrics` has the trainer; the record writer is the gap) | 2 h | `test_a_timed_out_cell_carries_its_box` |
| R6 | **the CEEC export's ledger** | the loop's export writes the repo ledger (`ceec/ceec.sqlite3`), not `packages/ceec-core` | 2 h | the export's row count |
| R7 | **the calibration report** | interval predictions are read as intervals, not points (`mean_brier: null`) | 2 h | the 8/10 records are reported as 8/10 |
| R8 | **the `one_hot` failure** | 9 cells: a classification task receives a float target; find the domain/credit pair and declare the label channel | 2 h | the 9 cells run |
| R9 | **the checkpoint registry's closed connection** | the checkpoint callback uses a closed store handle; hold the store for the callback's life | 1 h | no `Connection already closed` |
| R10 | **`delayed_cue` and the 3-worker crash** | a crash with no traceback in ~30 s at 3 workers; a single worker works. Bisect by worker count | 3 h | the task runs at 3 workers |
| R11 | **the hero row's ruler** | the "search found" line is already ruler-named; the frontier must be **one ruler and one task**, not the top across tasks | 1 h | the figure states its ruler and its task |

## The next batch (B0–B4)
The batch runs in this order; each stops on its own rule, never on a clock.

| # | the experiment | the command | the stop | the price |
|---|---|---|---|---|
| B0 | **the launch smoke** | `comp todo123_campaign --preflight`; then a 2-task, 1-cycle run in a temp dir; the nine locks decide | every lock green | 2 min |
| B1 | **the claim attempt** | replicate the split-MNIST cell: `sec_claims --run --fidelity L0 --epochs 3 --only thermodynamic_contrast`, 5 seeds; then the same box at L1/1 as the defect probe | the paired CI decides; an L0/3 null is the defect | 15 min |
| B2 | **the breadth hour** | reserve the reference arm (R2), then `todo123_loop --atlas ... --limit 10 --domains <digital> --hours 1` | a matched pair exists on ≥3 tasks | 1 h |
| B3 | **the promotion smoke** | one promoted cell → one claim candidate (R3) | a `tuned` row appears in a family map | 10 min |
| B4 | **the watchdog check** | one 1-epoch cell on `tile` with a 2× pilot watchdog (R4) | the cell is killed and recorded | 10 min |

## The remarkable result to aim at
One **replacement**, with A1–A5: a digital, non-backprop component matches the
reference on a cheap task and transfers to a second. The candidate is now
`thermodynamic_contrast + ortho_adam/recurrent` on split-MNIST: 0.972 with
13,122 parameters in 99 s and no gradient credit. It is n=1. The batch's job is
to make it n=5 at a pre-registered box, then to repeat it on a second task.

If it does not hold, the negative is a result when the power gate clears: the
design's MDE must be ≤ the margin. That is why R1 and R2 come first.

## Acceptance
- A claim: the paired CI clears the margin at the registered box, the audit
  replays, and the second task moves the same way.
- Or a negative: the null clears the power gate (`mde <= margin`) and the report
  names it.
- Every number carries its ruler, its box, and its n.
- `comp audit` GREEN; `ceec audit` clean; the nine locks green.

## Do not
- Do not report "no results": run the raw-data read (the principle) first.
- Do not raise `CLAIM_LIMIT` to fit more results: a sixth is a coordinate.
- Do not report a contrast without a reference at the same box.
- Do not quote `val_acc` for a regression task.
- Do not call a low cell a verdict: it is a defect or a knob.
- Do not run the hour before B0's nine locks are green.

## Read
`TODO123.md` (the raw-data findings), `AGENTS.experimenting.md` (the principle
and the rungs), `docs/pilot/todo123/HANDOFF.md` (the first turns),
`experiment/registry/seed.py` (R1), `experiment/registry/loop.py` (R2, R3),
`experiment/kernel/evaluate.py` (R4, R5).
