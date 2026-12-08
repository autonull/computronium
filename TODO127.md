# TODO127 — The round: batch the work, publish one page, repeat

**The single source of truth for development.** Supersedes `TODO126.md` (now a
stub; its measurements and its open rows are merged below). `TODO124.md` holds
what the lab was built from and why.

## The loop, stated once

The loop turns a **round**, not an item. A round is one batch of measurement
and one batch of fixes, **planned before it spends**, closed with **one page**.
The page is the product: a claim with its numbers and its row citations, or a
map row with its reason. The object under study is unchanged: the six-axis
space, and the deliverable is the atlas plus the registered claims.

Why a round and not the next item: the last three sessions each spent a session
on one defect, and two of them (D20, 2f) were found by the same call. A batch
of one class is one lock, one verification and one commit set. Item-by-item is
what made the iteration granularity too fine.

## Where the loop stands (measured 2026-12-08)

| | state |
|---|---|
| machine steps | `sweep`, `queue`, `health --check`, `record`, `propose`, `claim` exist and are locked; `round --plan/--run/--close` do not exist yet, so rounds are hand-run |
| declarations | one primary knob per axis, read from the schema (`lab/knobs.py`); no range table in the lab, and one union (`harvest_schema`) |
| digits atlas | **439 cells, 67 rows: 40 healthy / 12 below bar / 10 illegal / 5 error** — stored before the refusal had a type, so a re-read classifies by type (7 of the store's 15 `error` cells are refusals) |
| update axis | **17/17 healthy**: `ortho_adam` 0.986, `adam` 0.953, `muon` 0.925, `cascade_synapse` 0.564 |
| credit axis | 2 healthy (`local_contrastive` 0.528, `pepita` 0.767), 11 below bar |
| lab locks | 100 tests (101 with the import lock); `tests/primitives` 128 passed, 132 skipped |
| defects | 21 recorded, 16 closed; open: D19's refusal (I9), D21's crash (I7) |
| health floor | `configs/lab/health_baseline.json`: 67 rows, 10 refusals, written alone |
| batch cost | a laddered pass: **68 cells in 25 min** at 3 workers; a full re-read: 0 cells in 6 min |
| publishable now | **three pages in hand** (P0); no claim yet: P1/P2 lack 5 reference cells |

## Round 1 (closed 2026-12-08): the integrity batch

The page: five rows closed, four by a lock and one by an artifact, and two
instrument rows left open.

| # | verdict | the row it cites | the number it carries |
|---|---|---|---|
| **I1** | a refusal is a type | `StructuralVoidError`; `_compose_cell` catches it, `SystemConfig.validate` and the geometry builders raise it | D17's 7 of 15 `error` rows are refusals; a typo stays an `error` row, which is work |
| **I2** | one declaration per knob | `test_one_declaration_lock`: a range outside `hyperparameters()`, a split on a primitive name, a second union | the second union (`acceleration.coordinate.sweep_hyperparameters`) deleted; 3 scans fail on a planted module |
| **I3** | the baseline is a floor | `configs/lab/health_baseline.json` + `test_the_committed_baseline_is_a_floor` | 67 rows, 10 refusals; `health --check` names no regression |
| **I4** | the matrix is the store's | `health.matrix`, `test_slice_does_not_shrink_the_matrix` | 67 rows over six axes, one task; a six-axis store writes six axes from a one-axis run |
| **I5** | a refusal names the cause | `propose._cause`, `test_a_refusal_names_its_cause` | `copy_task: no paired treatment against its reference` reaches `comp propose` |
| **I7, I9** | open | D21's crash; D19's refusal half (the clamp landed, the classification is round 3's) | — |

Four commits: the type, the lock + the write, the baseline alone, and this
page. The baseline could not ride with the fix (a floor moved under the batch
it verifies), and the page is not a fix.

**What round 1 did not walk.** The 67-row `health.json` was already the
store's matrix (checked against `sweep126.sqlite3`: the same 67 keys, the
same values), so no `--axis` run re-wrote it; the lock plants a one-axis
slice over a six-axis store instead. A measured `--axis` run of the credit
ladder is round 4's first cell, not this round's.

**What proved each lock.** Every scan was planted once and watched to fail:
a range outside `hyperparameters()`, a split inside one, a second union, a
one-axis slice written over a six-axis store, and a refusal that repeats the
verdict instead of the cause. A lock that passes today is not proven; it is
proven by the defect it rejects.

## The round (R1–R3)

One round = one plan, one run, one close. Three commands, in this order.

### R1 — `comp round --plan`: the batch is declared before it spends

```bash
uv run comp round --lane measure --tasks digits,copy_task --budget-minutes 90
uv run comp round --lane fix --class III --budget-minutes 45
```

- Reads `comp queue --json`, the atlas gaps and the publish queue, then prints
  the batch: each job, the cells it measures (or the defects it closes), its
  price from `pilot.json`, and the budget it spends.
- **Refuses to plan** without a baseline, without a priced pilot for every box
  in the batch, and without a job whose "done when" it can name.
- A plan is a **declaration**: it is written to `results/lab/round.md` before
  the first cell, so a stopped round still names what it intended.
- **Lock**: `test_a_round_declares_its_batch_before_it_spends`.

### R2 — `comp round --run`: the batch measures only what is missing

- The measure lane calls `_sweep_rows` at the batch's boxes; the store's keys
  make it resumable, so a stopped round resumes and a re-read measures nothing.
- The fix lane runs the class's lock and its verification, one class only.
- **Budget** stops the lane, not the round: a lane that hits `--budget-minutes`
  or `--budget-cells` closes with what it measured and names the rest.
- **Lock**: `test_a_round_measures_only_the_missing_cells`.

### R3 — `comp round --close`: one page and one next batch

```bash
uv run comp round --close        # writes results/lab/round.md, prints the next batch
uv run comp publish --atlas      # one map page: numbers, boxes, reasons
uv run comp publish --claim C1    # one claim page: numbers, CI, p, I^2, rows
```

- The close writes the page: the cells measured, the verdicts that moved, the
  defects closed, the row each number cites, and **the next batch**.
- **Lock**: `test_a_round_closes_with_one_next_batch`.
- Two commits per round at most: one `fix:` for the batch, one `docs:` for the
  page. A round that needs a third commit was two rounds.

## Batching rules (the granularity)

| rule | why it is a batch |
|---|---|
| **one class per fix batch** | one lock covers the class, and the verification is one command |
| **one task × all six axes per measure batch** | each axis pass re-prices the pilots; a matrix pass pays them once (68 cells / 25 min) |
| **seeds together, never seed by seed** | a seed is a replicate, not a batch: 5 seeds in one pool pass |
| **≤ 3 defects or ≤ 200 cells or ≤ 90 min** | the round's budget; a bigger batch is two rounds |
| **never fix in-flight** | a batch that finds more than 2 Class I/II defects stops and records them |
| **publish before instrument when a page is in hand** | a page is the product; an instrument is a means |

Priorities inside a batch, highest first: a **Class I** defect (a number changed
or a worker died) → a **page in hand** (P0) → a **Class II** defect (a verdict
that cannot be audited) → a measure batch that unblocks a claim → a Class
III/IV defect.

## The publish queue

A claim is publishable only with: **5 paired seeds**, a CI that excludes 0 at
the declared alpha, a **clean control** (`report.reference_clean`), a
pre-registered `Registration`, and a replicate on a second task family. A
single-task pattern is publishable as a **scope statement**, never as a claim.

| # | page | what it says | needs | state |
|---|---|---|---|---|
| **P0a** | the digits atlas | 67 rows, 40 healthy / 12 below / 10 illegal / 5 error, one reason per row | `comp publish --atlas` | **in hand** |
| **P0b** | a step belongs to its rule | update axis **7/18 → 17/18** once each rule carries its declared step | `comp publish --atlas --axis update` + `comp record` lines | **in hand** |
| **P0c** | a refusal is not a defect | 10 of 15 errors are refusals; the queue **27 → 17** work items | `comp queue --class` | **in hand** |
| **P1** | `attention × substrate` replicates | +0.0274 pooled, I²=0.00, three tasks, three domains | 5 reference cells on copy_task, then `propose` + `claim` (~2 h) | blocked on the 5 cells |
| **P2** | `closed_form_ridge` is task-dependent | +0.0250 / −0.0294 / +0.0123, I²=0.82: a single-task coordinate is wrong in one direction | the same 5 cells + a two-task claim | blocked on the 5 cells |
| **P3** | the three-task atlas | 6 axes × 73 primitives × 3 tasks; the coverage claim with its illegal rows classified | `comp sweep --tasks copy_task,breast_cancer` (3–8 h, unattended) | after P1's round |
| **P4** | the credit axis's working knob | `credit_norm` and `readout_error` move a credit rule where `feedback_scale` moves none | a categorical ladder (I8) | after I8 |

## The integrity queue

| # | class | item | size | blocks |
|---|---|---|---|---|
| — | — | **round 1 closed I1–I5** (page above); the queue keeps only what is open | — | — |
| **I6** | III | **one reference per task**: copy_task's 6 boxes carry digits' `update.step_size=0.0032`, so its reference at 0.1 was never measured (5 cells) | S | P1, P2 |
| **I7** | I | **D21: a declared floor crashes the worker**: `lazy` at `convergence_threshold=1e-6` ends the process (exit −9) and the pool records a `crash` | S | a crash-free round |
| **I8** | IV | **a categorical ladder**: `Knob` carries members, `_points` walks them, `credit_norm` and `readout_error` are laddered | M | P4, the 11 credit rows |
| **I9** | IV | **D19's refusal**: an out-of-domain point is `illegal` at compose, not a `runtime_error` inside training (the clamp landed) | S | clean `sparsity` rows |
| **I10** | V | **crashes under load**: measure peak RSS once per primitive into `pilot.json`, and `Pool` refuses a worker count whose measured sum cannot fit | S (was L) | unattended wide rounds |
| **I11** | V | **`delayed_cue` reproduces as a readable `crash` row** (old R10) | M | I10's reproducer |
| **I12** | — | **A3**: adopt `statsmodels.combine_effects`, verify against the hand-rolled pooling on the stored rows, then delete the latter | decision + S | the reference pooling |
| **I13** | — | **A4** store decision (SQLite log + DuckDB export, or move) | decision | — |
| **I14** | — | **`evidence/`**: state the role in the plan (keep it: `validation/preregistration.py` reads its `DEFAULT_MIN_SEEDS`) | text | — |

**Locks this queue adds**, each failing on the next one:

```bash
uv run pytest tests/unit/lab/test_a_settle_past_its_tolerance_times_out.py  # I7
uv run pytest tests/unit/lab/test_a_round_declares_its_batch.py  # R1
uv run pytest tests/unit/lab/test_a_round_measures_only_the_missing_cells.py  # R2
uv run pytest tests/unit/lab/test_a_round_closes_with_one_next_batch.py  # R3
```

## Ordered work (rounds, in dependency order)

| round | batch | why here | done when |
|---|---|---|---|
| **1** | **closed 2026-12-08**: the integrity batch, I1–I5 (the type, the lock + the write, the baseline alone, the page) | every later number is read through these three verdicts; I3 must be its own commit (never beside a fix) | `illegal` is a type; the one-declaration lock fails on a duplicated range; `health --check` has a baseline; `health.json` holds 67 rows after an `--axis` run |
| **2** | **publish batch**: the three `round` commands (written before the spend), then I6 (5 cells) → `propose` → `claim` → **P1** and **P2** pages | two pages are in hand when 5 cells land; no instrument work in the batch | `comp claim` prints `replicated` on both tasks; the two pages cite their rows |
| **3** | **scope batch**: I7, I9, then `comp sweep --tasks copy_task,breast_cancer` (unattended, 3–8 h) | the atlas is the coverage claim; a crash-free pass is a precondition | `health.json` covers 3 tasks and 6 axes; the round's page is **P3** |
| **4** | **categorical batch**: I8, then a credit claim | the credit axis's declared numeric knob moved 0 verdicts; its working knobs are categorical | one credit rule above the bar at `credit_norm`, and a claim over two tasks |
| **5** | **cost batch**: I10, I11, then a wide unattended round (6 axes × 3 tasks × 5 seeds) | only when a timeout or a crash is measured; the peak is priced per primitive | a wide round completes with no `crash` row and no inflated watchdog |
| **6** | **decisions**: I12, I13, I14 | they close the plan's own open decisions; none changes a number | one named choice per decision, with its row |

## Rules enforced in code

| rule | where | test |
|---|---|---|
| cheapest falsifier first (rungs 0–2 before 3) | `rungs.py`, `cli.py` | `test_rungs.py` |
| a low cell is a defect with a named mechanism | `triage.py` | `test_triage.py` |
| a defect needs a probe and a failing test | `defects.py` | `test_defects.py` |
| a registration is committed before the first seed | `registration.py` | `test_registration.py` |
| a post-hoc margin cannot claim | `registration.post_hoc` | `test_registration.py` |
| a claim needs five paired seeds + CI + p < alpha | `stats.py` | `test_stats.py` |
| a negative needs `mde <= margin` | `stats.py` | `test_stats.py` |
| the ruler belongs to the task | `cell._ruler`, `report.py` | `test_ruler.py` |
| every cell records its box, ruler and heartbeat | `cell.py`, `store.py` | `test_store.py` |
| a watchdog is 2× a pilot measured at the run's size | `pilot.py`, `cli._price` | `test_pilot.py` |
| the raw data is always analyzable | `report.py` | `test_report.py` |
| an unclean control claims nothing | `report.reference_clean` | `test_report.py` |
| a cell must learn its task at a workable box | `cell.run_cell` | `test_learning_lock.py` |
| a task declares its learning floor | `task_registry`, `cli._star_epochs` | `test_config.py` |
| an arm carries its own declared step | `space.arm` | `test_health.py` |
| health reads a primitive's best point | `health.health` | `test_health.py` |
| a declaration is the run (no silent drops) | `config.LabConfig` | `test_config.py` |
| a slice restricts one axis, keeps the rest | `cli._levels` | `test_patterns.py` |
| a pattern is pooled, with its heterogeneity | `patterns.pool` | `test_patterns.py` |
| breadth: the thinnest task leads | `breadth.py` | `test_end_to_end.py` |
| every declared package imports | `tests/property` | `test_declared_packages_import.py` |
| a sweep resumes from the store | `store.pending` | `test_sweep.py` |
| a failed pilot is a row, not an abort | `cli._price` | `test_pilot_fallback.py` |
| a price belongs to a box, not a task | `pilot.load` | `test_pilot_fallback.py` |
| a regressed primitive fails the check | `health.check` | `test_health_baseline.py` |
| a broken primitive becomes an open defect | `queue.record_defects` | `test_queue.py` |
| a recorded sentence cites a stored row | `record.measure` | `test_record.py` |
| a proposal names two axes and a second task | `propose.propose` | `test_propose.py` |
| a claim names `replicated` / `single-task` | `registration.gate` | `test_replication.py` |
| a watchdog charges the run's box and worker count | `pilot.Price.watchdog_for`, `cli._timeout` | `test_watchdog_shape.py` |
| every deferred import resolves | `tests/property` | `test_deferred_imports_lock.py` |
| **each axis declares the knob its ladder walks** | `lab/knobs.py`, `hyperparameters()` | `test_declared_knob.py` |

## The measurement record (what the runs found)

The numbers are the atlas; the defects are what each run cost to learn them.
Twenty-one defects are recorded and sixteen are closed; the open
instrument rows are I7's crash and I9's refusal half. The record's shape, in
one table:

| class | defects | what it taught | state |
|---|---|---|---|
| a primitive does not train on its declared default | D1–D7 | a declared default is a claim: seven laws read at chance at their own value | closed |
| a capability pairing is refused, not broken | D17 | 10 of 15 errors were refusals; the queue 27 → 17 work items | closed |
| a declaration narrower than the working point | D18, D19 | the ladder reads a declared range, and a point outside it is not a measurement | D18 closed, D19's refusal open (I9) |
| an artifact written from the slice | D20 | the file is the store's matrix, not the run's rows | closed (I4) |
| a cost model decides the run | D4, D8, D9, D13, D16 | a price belongs to the box that paid it; a cap never aborts a run | closed |
| a declared floor crashes the worker | D21 | the settle loop bounds its steps and records a `timeout` | open (I7) |
| a refusal has no reason | 2f | a refusal names the cause `patterns` already computed | closed (I5) |

## Definition of done (the loop turns unattended)

A fresh session, with no context, runs one round and gets a page:

```bash
uv run comp round --plan --lane measure --tasks digits,copy_task
uv run comp round --run
uv run comp round --close
```

and the close names the next batch, the page cites its rows, and
`uv run comp health --check` fails if any of it regressed. No human names the
defect; the defect names itself, carries its probe, and its fix is gated. A
round that cannot name its page is not a round.

## Verified state at handoff

```
uv run pytest tests/unit/lab tests/property/test_declared_packages_import.py
                                      # 101 passed, ~5 min (100 lab + the import lock)
uv run pytest tests/unit/lab tests/property/test_illegal_is_a_type.py \
  tests/property/test_one_declaration_lock.py
                                      # 105 passed, 5:08 (round 1's batch)
uv run comp preflight --task xor      # PREFLIGHT: READY
uv run comp sweep --tasks digits --seeds 1 --workers 3 --threads 2 \
  --store results/lab/sweep126.sqlite3
                                      # 439 cells, 67 rows: 40 healthy / 12 below
                                      # / 10 illegal / 5 error, 1 crash (D21)
uv run comp sweep --tasks digits --seeds 1 --workers 3 \
  --store results/lab/sweep126.sqlite3
                                      # a second invocation measures 0 cells (~6 min)
uv run comp queue --store results/lab/sweep126.sqlite3
                                      # 17 ranked entries (was 27 before D17)
uv run comp patterns --tasks digits,copy_task --store results/lab/campaign.sqlite3
                                      # attention +0.0444; copy_task "no paired
                                      # treatment against its reference" (I6)
uv run pytest tests/property/test_illegal_is_a_type.py          # 3 passed (I1)
uv run pytest tests/property/test_one_declaration_lock.py       # 3 passed (I2)
uv run pytest tests/unit/lab/test_slice_does_not_shrink_the_matrix.py  # 2 passed (I4)
uv run pytest tests/unit/lab/test_a_refusal_names_its_cause.py  # 2 passed (I5)
uv run pytest tests/unit/lab/test_health_baseline.py            # 2 passed: the floor (I3)
uv run python -c "from pathlib import Path; from computronium.lab import health; \
print(len(health.check(health.read(Path('results/lab/health.json')), \
health.read(health.BASELINE))))"
                                      # 0: no regression against the 67-row floor
uv run pytest tests/property/test_deferred_imports_lock.py   # 0 dead deferred imports
uv run pytest tests/unit/lab/test_declared_knob.py           # 5 declared-knob locks
uv run pytest tests/primitives        # 128 passed, 132 skipped
uv run comp record --task digits --axis update --primitive adam
                                      # sentence + patch site, citing the row
uv run ruff check computronium/lab    # clean
uv run pyright computronium/lab       # 0 errors
```

## What I got wrong, so it is not repeated

- **A lock that passes is not proven.** The three one-declaration scans pass
  on today's tree; each was planted once (a range outside `hyperparameters()`,
  a split inside one, a second union) and watched to fail before it landed.
- **A baseline is not a fix's passenger.** Its whole value is being older
  than the fix it verifies, so the commit that writes it holds no fix.
- **A round of one class is still four commits when one is a floor.** The
  type, the lock + the write, the baseline, the page: the two-commit
  aspiration is for rounds that do not move a floor.
- **A catch on a message is a verdict on a message.** `_compose_cell` caught
  `ValueError`, which read a typo as "the ontology refuses this box"; the
  class stayed invisible until 7 of the store's 15 `error` rows were read by
  hand (D17).
- **Instruments per defect instead of one sweep.** D1–D7 are seven instances
  of one class; one matrix would have listed all seven on the first run.
- **Trusting declarations.** A kernel parity "passed" at one step, a step size
  "carried", a boolean knob "reached": each was a claim, and a claim needs a row.
- **A lock that cannot fail.** `test_lab_boundary_lock` parsed ASTs and passed
  while every module it guarded was unimportable.
- **A ladder where the defect is a law.** `cascade_synapse` was queued as "needs
  its own knobs"; the cascade multiplied where Benna–Fusi divides.
- **A cost model with the power to abort.** `pilot.price` raising took the
  whole sweep down on a cell it could not price.
- **A cache key that is a claim.** `(task, fidelity, epochs)` said every box
  costs the same; a price belongs to the cell that paid it.
- **A ladder's resolution is an assumption.** Three points across four decades
  read `muon` 0.169 where five points read 0.761.
- **A parameter in a signature is not a parameter at the run.** `watchdog_for`
  took `workers`, charged it, had a test, and `cli._timeout` never passed it.
- **A law blamed for a call site.** `spectral_constrained` was queued as
  superlinear; the timeouts were `2 × solo` instead of `2 × solo × workers`.
- **A name a factory accepts is not a knob the rule reads.** `feedback_scale`
  is accepted by seven credit primitives and read by one; 35 cells moved no
  verdict.
- **A slice wrote the whole report.** `comp sweep --axis credit` wrote 18
  `health.json` rows over the 67-row matrix.
- **One round per defect.** Three sessions each spent a session on one row,
  and two of the rows (D20, I5) came from the same call. Batch the class.

## Do not

- Do not read a contrast as evidence while the control is at its bar
  (`report.reference_clean` names the gap).
- Do not lower the bar or the seed floor to make the run claim.
- Do not treat the `xor` reference at chance as a verdict on gradient: the
  chance was the kernel rung.
- Do not tune or run a contrast below the task's `learning_floor`.
- Do not trust a one-step parity gate for a training rung.
- Do not copy one knob across primitives: a step size belongs to the rule that
  declares it.
- Do not call a primitive broken from one cell: ladder its own range first —
  but if the ladder cannot lift it, read the law.
- Do not let a cost model abort a run: an unpriced cell gets a fallback cap
  and records its own row.
- Do not price a ladder from one of its points, or a pooled cell from a solo
  pilot.
- Do not read a ladder that misses the working range as a verdict on the
  primitive: five points is one decade per step, three is two.
- Do not refresh the health baseline in the same commit as a fix.
- Do not propose an interaction from an unclean or saturated control.
- Do not record a number without the row that produced it.
- Do not lock a knob's method instead of its call site.
- Do not read a one-cell row as a verdict on a primitive whose axis has no
  declared ladder.
- Do not call a pairing refusal a broken primitive: an illegal cell is work
  for the design.
- Do not read a factory's `accepted_params` as the knobs a rule reads.
- Do not write the matrix from the slice a run walked.
- Do not keep a range table beside the schema.
- Do not fix a single row when the class is one call away: batch it.
- Do not mix a fix batch with a measure batch in one round.
- Do not spend on a round that cannot name its page.
- Do not prove a lock by passing it: plant the defect once and watch it fail.
- Do not land a baseline in the commit of the fix it verifies.
- Do not read `except ValueError` around a compose as a refusal: the refusal
  is a type, and a typo is work.

## Open decisions (each needs one named choice)

| # | decision | options | owner |
|---|---|---|---|
| I12 | **A3** pooling | adopt `statsmodels.combine_effects` (a new wheel in the core install) and verify it against the stored rows before deleting the hand-rolled version | dependency + port |
| I13 | **A4** store | keep SQLite for the append-only cell log and export to DuckDB for analysis, or move the store | the store has no measured defect; decide after round 3 |
| I14 | **`evidence/`** | keep it: `validation/preregistration.py` reads its `DEFAULT_MIN_SEEDS` and `lab/stats.py` reaches `paired_comparison` through it; state the role (the durable claim/evidence record and the seed policy) here | the plan's own row |
