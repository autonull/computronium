# TODO126 — The flywheel: keep the atlas growing without a human asking

**The single source of truth for development.** Supersedes `TODO125.md` (now a
stub; its measurements are merged below). `TODO124.md` holds what the lab was
built from and why.

Measured state, 2026-12-07 (fourth session): the flywheel's five machine steps
exist and are locked — `sweep`, `queue`, `health --check`, `record`, `propose` —
and **digits now has its whole matrix**: all six axes, 67 rows (the 73 registered
primitives minus the six reference values a one-axis move cannot measure):
**40 healthy, 12 below bar, 10 illegal, 5 error**. The update axis is
**17/17 healthy**, including `spectral_constrained` (0.783). Its open row was
**not** a superlinear cost: `Price.watchdog_for(workers)` existed and was
tested, but `cli._timeout` never passed `workers`, so every pooled cell ran on
a solo-priced watchdog (D16). With that wired, no cell timed out in a 3-worker
pool.

Measured state, 2026-12-08 (fifth session): **every axis now declares the knob
it ladders**, and the lab reads that declaration instead of keeping a table.

- **D18's decision is a declaration, not a reflection.** Each axis marks one
  primary knob in its `hyperparameters()` row, with the range its ladder
  walks; the update axis declares **one** range, `step_size` 1e-5..1.0, after
  five rules read 0.80–0.88 at 1.0. The old per-primitive split named four of
  them and could never fire: harvest passes the axis name (`"update"`), not a
  primitive, so every rule was declared 1e-5..0.1 and read its working point
  out of its own declared range (D19's class).
- **The whole matrix was re-walked with the declarations** (`comp sweep
  --tasks digits`, 68 new cells, 439 stored): the verdicts did not move —
  **40 healthy / 12 below bar / 10 illegal / 5 error** — but two axes now
  have a ladder where they had one cell: the geometry ladder took
  `recurrent` 0.644 → 0.792 and `tile` 0.814 → 0.822, and the clamped
  update ladder reads `muon` 0.925 (was 0.761), `ortho_adam` 0.986,
  `adam` 0.953.
- **The dynamics ladder crashed one worker** (D21): `lazy` at
  `convergence_threshold=1e-06`, the tight end of its declared range, ended
  the process (``Abnormal termination``, exit −9) and the pool recorded a
  `crash` row. The row is readable — the instrument's part worked — so the
  defect is the declaration's floor, not the settle loop's report.
- **The credit axis was re-walked, and its declared knob was refuted.**
  `credit.feedback_scale` (1e-3..10, five points, the seven primitives whose
  row accepts it) moved nothing above noise: `local_goodness` 0.0805 → 0.086,
  `homeostatic` 0.1028 → 0.108, `target_inversion` 0.131 → 0.131,
  `forward_tangent` 0.272, `local_supervision` 0.467 — 0 above the bar. The
  credit axis's working knobs are categorical (`credit_norm`,
  `readout_error`), so the ladder it can walk is not the knob that explains
  it: the next move is a **categorical ladder**, not a wider range.

The matrix then named one instrument defect and refuted one proposed fix:

- **D17 is fixed.** 10 of the 15 `error` rows are boxes the ontology refuses
  (D17): five PC/spike dynamics with gradient credit, `neuromorphic` substrate
  with instantaneous dynamics, `graph`/`spatial_lattice` without topology, and
  `thermodynamic_contrast` on a continuous target. `_compose_cell` now raises
  `EvaluationError(FailureCause.ILLEGAL)`, the row carries `cause`, health
  reads the cause and records `illegal`, and the queue skips it: **27 → 17
  work items, with no probe or lock spent on a primitive that cannot compose
  that way.**
- **D18's proposed fix was measured and refuted.** Laddering "the primitive's
  own first continuous factory parameter" (the `declared_step_size` pattern,
  generalised) cost 205 cells and reported: `credit.beta` is declared by seven
  factories and **inactive** for six primitives (30 `illegal` rows);
  `credit.gamma` (hybrid/pepita) is not a schema hyperparameter at all, so
  the compose **silently dropped** it and five cells per primitive measured
  the same box (pepita 0.764-0.767, all one config); `lazy`'s
  `convergence_threshold` ladder did lift it (0.083 → 0.336, still below
  bar); the rest moved nothing above noise. The schema's declared domains are
  the other candidate, and they are too narrow: `update.step_size` is declared
  1e-5..0.1 while five update rules *worked* at 1.0 (D7), so a ladder over
  the declared domain would call them broken — D12's class one level up. D18
  therefore needs a declared primary knob **and** a declared working range
  that contains the measured working point; both are decisions, and neither is
  a reflection over a factory. The code was reverted; the rows stay as the
  measurement that refuted it.

## The purpose, stated once

`PURPOSE.md` names thirteen outcomes; they share one object: **the six-axis
space is the thing under study**, and the deliverable is an *atlas* — which
mechanisms work, where they fail, which interactions are real, which trade-offs
exist, which substrate→algorithm pairings beat a port. The value is that
combinations absent from the literature get measured **under common rules**,
and that the map keeps growing.

The flywheel's job: **keep the atlas growing without a human driving each
cell.** Not autonomy, not a claim per run — a loop that finds its own next
cell, measures it, classifies it, and records the number where the next
session reads it.

## Where the lab stands

`computronium/lab` implements `AGENTS.experimenting.md` as commands over one
store.

| command | rung | what it does |
|---|---|---|
| `comp preflight --task T` | 0 | one 2-epoch cell: legal, composes, moves its loss |
| `comp probe --task T` | 0→1 | rung 0, then one training cell, then triage |
| `comp ladder --task T --knob K:lo:hi` | 2 | 3 points + 1 confirmation seed, best point named |
| `comp star --task T --seeds 5` | 3 | tunes the control **and each arm**, then the contrasts |
| `comp campaign --config C` | 3 | the star over `tasks`, thinnest first |
| `comp claim --registration R` | 3 | the pre-registered fixed-n paired claim |
| `comp search` | 4 | TPE over the knobs, then one promotion pass |
| `comp health --axis A` | 2 | one laddered cell per primitive per task |
| `comp sweep --tasks T --seeds 5` | 2 | **the unattended matrix**: every axis, resumable, writes `health.json` |
| `comp health --check` / `--write-baseline` | — | **the regression gate**: exit 1 on a primitive that stopped training |
| `comp queue [--json]` | — | **the ranked work list**, one open defect per broken primitive |
| `comp record --axis A --primitive P` | — | **the number into its identity card**, citing the stored row |
| `comp propose --top 3` | — | **the next interaction**, pre-registered, two axes, two tasks |
| `comp patterns` | — | pools each move across tasks, tests heterogeneity |
| `comp pilot` / `triage` / `defects` / `report` / `status` | — | cost, classification, defects, rendering, census |

Rules enforced in code, each with a test:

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
| a watchdog charges the run's box and worker count | `pilot.Price.watchdog_for`, `cli._timeout` | `test_watchdog_shape.py` (`test_the_cell_timeout_charges_the_run_worker_count`) |
| every deferred import resolves | `tests/property` | `test_deferred_imports_lock.py` |

## Why it did not turn (measured, not motivational; now closed)

Every defect in this file's record was found the same way: a human read a
report, saw a number at chance, and asked why. **FIND was a human.** The table
is kept as the audit of what each step was missing, with its current state.

| step | machine-side before | now |
|---|---|---|
| FALSIFY | `comp health` measured **one axis, one task, one seed**, then stopped | `comp sweep` walks every axis × primitive × task at the task's floor, resumable from the store |
| TRIAGE | a health row never became a defect row; nothing ranked the queue | `comp queue` opens one defect per broken primitive, ranked by leverage, with probe and lock |
| FIX | the fix was judgement in a chat | still judgement — but the queue names the mechanism, and D8–D11 were fixed from rows, not from memory |
| VERIFY | 72 lab tests; **no test failed when a primitive regressed** | `comp health --check` against a committed baseline; 87 lab tests |
| RECORD | numbers lived in TODO prose and chat | `comp record` writes the sentence and its patch site, citing the stored row |

What is still open is coverage, not machinery: the matrix has been walked on
**one task's geometry axis and one task's update axis**, not on 6 × 73 × 3.

## The machine steps

### F1 — `comp sweep`: the unattended matrix — **done, one task validated**

Walks every primitive × every task × the seed floor at each task's
`learning_floor`, resuming from the store (measured cells are skipped).

```bash
uv run comp sweep --tasks digits,copy_task,breast_cancer --seeds 5
```

- Writes `results/lab/health.json`: one row per `(axis, primitive, task)`,
  each a **laddered** best point (rung 2 per primitive — a declared default is
  a claim; D7).
- Covers all six axes by default; `--axis` narrows it.
- Priced: refuses to start without a pilot at the run's epoch count.
- **Acceptance**: all 6 axes × 73 primitives × 3 tasks measured or recorded as
  failed; a second invocation measures zero cells. Measured 2026-12-07: digits
  walked all six axes (145 cells) and a second invocation measured zero
  (1 min 15 s, pilots cached). copy_task and breast_cancer are not walked.
- **One declared knob per axis** (2b): every axis names its primary knob and
  the range its ladder walks in `hyperparameters()`; `lab/knobs.py` reads that
  row, ladders only a knob the primitive's row accepts, and clamps the span to
  the declared range. No table of ranges lives in the lab: the last one
  declared `update.step_size` 1e-4..1e-1 while the rules' working point was
  1.0 (D18), and a partial sweep no longer widens a ladder past its
  declaration (D19).
- **Lock**: `test_declared_knob.py` (5 tests: one knob per axis, no degenerate
  log ladder, `1.0` inside `update.step_size`'s range, a knob is read only by a
  row that accepts it, an out-of-domain span is clamped).
- **Lock**: `test_a_sweep_resumes_from_the_store`.

### F2 — `comp queue`: the ranked work list — **done**

Reads `health.json` + the defect table, prints what to fix ordered by
**leverage** — how many cells a fix unblocks. A primitive broken on 3 tasks
outranks one broken on 1; a defect blocking a whole axis outranks a single
primitive.

```bash
uv run comp queue            # the ranked list
uv run comp queue --json     # for a script
```

A `below_bar` health row on every task becomes an **open defect
automatically**, carrying mechanism, probe and the test that must exist.

- **Lock**: `test_a_broken_primitive_becomes_an_open_defect`.

### F3 — `comp health --check`: the regression gate — **done**

A committed baseline (`configs/lab/health_baseline.json`) records each
primitive's value and the box that produced it; `--check` fails when a healthy
primitive is no longer, naming old value, new value and box.

```bash
uv run comp health --check   # exit 1 on a regression, naming it
```

- **Lock**: `test_a_regressed_primitive_fails_the_check`.
- Baseline refresh is explicit (`--write-baseline`), and **never in the same
  commit as the fix** — that is not a gate.

### F4 — `comp record`: the number goes where the mechanism lives — **done**

Generates the docstring/constraint line from a measured row and prints the
patch site:

```
GradientCredit.deviations_from_literature +=
  "biases frozen at init cost 4 pp at 20 epochs (digits, 2026-12-07: 0.9222 vs 0.9639)"
```

- **Lock**: `test_a_recorded_number_cites_a_stored_row` — a sentence must name
  a `(task, box, seed)` the store holds.

### G1 — `comp propose`: the next interaction, pre-registered — **done**

Reads the patterns table + the health matrix, proposes the highest-value
**two-axis** move, and writes a `registration.Registration` (margin from
`stats.margin_for`, `n_max` = 5, arms named). It refuses to propose from an
unclean or saturated control. Fitted over `store.results()`, never a frozen
CSV.

```bash
uv run comp propose --tasks digits,copy_task,breast_cancer --top 3
```

The rule that makes a proposal a discovery: **pre-registered before its
seeds**, and replicated on a second task family. A proposal that cannot name
both is not written.

### G2 — the replication gate — **done**

`comp claim` records whether the same registration was run on a second task;
the report reads `replicated` / `single-task`. The atlas entry is the
replicated pair.

## Architectural state (measured 2026-12-07)

The lab's shape is right; **its perimeter is not.** The work is deletion and
falsification, not restructuring.

| finding | evidence | consequence |
|---|---|---|
| `computronium-lab` is a declared dependency whose **every module is unimportable** | `import computronium_lab` → `ModuleNotFoundError: computronium.experiment.execution.evaluate` (archived in TODO124); 7/7 modules fail | `pyproject.toml` says there are two labs; there is one live and 3,208 dead lines |
| **the lock that guards it cannot fail** | `tests/property/test_lab_boundary_lock.py` passes 3/3 *while the package is unimportable*: it parses ASTs, never imports | a gate with no falsifier — the D1–D7 class again |
| its `synthesis` predictor is the only existing "propose" | depth-matched viability model, decision tree + calibrated logistic, CV 0.892 over `data/icu_measurements.csv` | the G1 step exists as **unreachable** code over a **static** corpus |
| its `catalog.py` is a second source of truth | hand-kept mechanism table with Pareto metadata, 595 lines, beside `AXES_REGISTRIES` | the exact defect `AGENTS.md` forbids |
| our lab 4,687 lines; the dead one 3,208 | `wc -l` | the lab grew 2.6× past TODO124's 1,807-line budget beside a dead sibling |

### A1 — a lock that imports every declared package — **done**

```bash
uv run pytest tests/property/test_declared_packages_import.py
```

Every workspace package in `pyproject.toml` must import. This one test would
have caught the dead dependency the day its module was archived.

### A2 — retire `computronium-lab` — **done**

Deleted `packages/computronium-lab` (3,208 lines, 7 unimportable modules), the
workspace member, the `computronium-lab` dependency, and
`test_lab_boundary_lock.py`. `uv lock` and `uv sync` are clean and the import
lock passes. The port is `propose.py`: a proposal is fitted over
`store.results()`, not a frozen CSV. `data/icu_measurements.csv` stays as the
historical corpus that named the interaction surface, and `scripts/analysis/`
still reads it.

### A3 — take the pebble lesson literally in `patterns.py`

`pool()` hand-rolls inverse-variance pooling, Cochran's Q and I².
`statsmodels.stats.meta_analysis.combine_effects` is the reference
implementation — adopt it, then **verify against the hand-rolled version on
the stored rows** before deleting the latter.

- **Lock**: `test_the_pooled_effect_matches_the_reference_implementation`.
- **Blocker**: `statsmodels` is neither installed nor a declared dependency.
  Adopting it is a dependency decision (a new wheel in the core install), not
  a refactor; make that call before writing the lock.

### A4 — the store decision (surface, do not decide alone)

`store.py` is hand-rolled SQLite; `duckdb` is already a dependency and the
atlas is an analytical workload. Options: keep SQLite for the append-only cell
log and export to DuckDB for analysis, or move the store. **Do not change
before F1–F4 land**: the store is the one component with no measured defect.

## The measurement record

### What the runs found (D1–D7)

| # | defect | measurement | fix | lock |
|---|---|---|---|---|
| D1 | **the kernel rung trained a different network**: `BackpropKernelBackend.update_weights` is plain SGD while the composed update carries momentum 0.9 — identical at step 1, divergent at step 2; the parity gate probes one step | digits/L1/lr 0.05/20 ep: **kernel 0.0778**, detached **0.9639** | `evaluate` refuses the rung when `update.momentum != 0` | `test_a_gradient_cell_learns_its_task` |
| D2 | **a boolean knob could not cross the box**: `Box.params` stores floats, so `credit.train_biases=1.0` died in the worker | one cell, `status=error` | `compose._typed_kwargs` casts to the factory annotation | `test_a_boolean_knob_reaches_the_config` |
| D3 | **the star tuned its control at 1 epoch** and persisted the noise winner in `reference.json` | digits' control picked `1e-4` and read **0.13**; at 0.05/10 ep, **0.8772 ± 0.0349** | `TaskSpecEnriched.learning_floor`; tune and run at `max(epochs, floor)`; a tune clearing no bar is not persisted | the star report's clean control |
| D4 | **the watchdog extrapolated per-epoch from a 1-epoch pilot** | `copy_task`'s attention cell costs 19 s/epoch vs 2.4 s/epoch feedforward; 5 cells killed at 112 s | the pilot is measured at the run's own epoch count | `test_pilot.py` |
| D5 | **a declaration was silently dropped**: `LabConfig` had no `tasks` field, so a campaign file's `"tasks"` was ignored | one campaign ran `xor` instead of the declared three | `extra="forbid"`, `tasks`, and a validator refusing a `task` outside `tasks` | `test_config.py` (6 tests) |
| D6 | **the star copied one step size onto every update rule**: a gradient-relative lr for euclidean, a per-element displacement for adam/adafactor/lion | digits/L1/10 ep: adam **0.908 at 1e-3**, **0.083 at the control's 0.1**; adafactor **0.919 vs 0.083** | `space.arm` seeds each arm with its own declared step; `_best_arm` ladders two decades around it | `test_an_update_arm_carries_its_own_declared_step` |
| D7 | **a declared default is a claim, not a measurement**: 5 of 18 update rules sit at chance at their own default | bayesian_online 0.08 → **0.80 at 1.0**; spectral_constrained 0.09 → **0.88**; elastic 0.09 → **0.88** | health and the star ladder each primitive's own range (rung 2) | `test_health_reads_the_best_point_not_the_first_cell` |

### Results

**Update axis after D6/D7** (`comp health --axis update`, digits, L1/10
epochs, 5-point ladder, 1 seed): 15 of 17 healthy, from 8 before.

**16 of 17 healthy** on the unattended sweep (`comp sweep --tasks digits --axis
update`, 5-point ladder, 1 seed, 3 workers), from 15 of 17:

| rule | before | after | cause |
|---|---|---|---|
| `cascade_synapse` | 0.228, ladder peaked there | **0.564** | D10: the cascade multiplied the step where Benna–Fusi divides it |
| `natural_gradient` | timeout at 240 s | **0.928** | D11: the clip looped over every element, 104.9 ms/step against 0.005 ms |
| `muon` | 0.169, then `timeout` | **0.761** | D12: a 3-point ladder jumped two decades at a time and missed 0.1 |
| `ortho_adam`, `riemannian_orthogonal`, `role_split` | `timeout` | **0.983 / 0.925 / 0.931** | D9: each was priced from the reference's box |

The rest: adafactor 0.953, adam 0.939, quantized_adam 0.933, mean_norm 0.922,
lion 0.908, synaptic_intelligence 0.864, local_adam 0.847, bayesian_online
0.842, schedule_free 0.786, elastic_consolidation 0.783.

**`spectral_constrained` is healthy: 0.783** at its 1.0 point, in a 3-worker
pool, no timeout (measured 2026-12-07, fourth session). The open row was a
cost-model defect, not a superlinear law: `Price.watchdog_for(workers)` charged
the pool correctly, and `cli._timeout` never passed `workers`, so every pooled
cell ran at `2 × solo` instead of `2 × solo × workers` (36.9 s against a 111 s
price for this rule). The earlier "five orthogonalization steps per update" was
wrong twice over: `SpectralConstrainedUpdate` ignores `ortho_steps` and does
one `matrix_norm` per matrix per step. With the charge wired, the same five
ladder points all completed; the three `timeout` rows were a solo-priced cap,
not the rule's cost.

**Full digits matrix** (`comp sweep --tasks digits --seeds 1`, all six axes,
145 cells, 3 workers): 40 healthy / 12 below bar / 15 error. **Re-walked
2026-12-08 with one declared ladder per axis** (68 new cells, 439 stored):
**40 healthy / 12 below bar / 10 illegal / 5 error**, and the values moved
where a ladder now exists — `recurrent` 0.644 → 0.792, `tile` 0.814 → 0.822,
`muon` 0.761 → 0.925, `ortho_adam` 0.983 → 0.986.

| axis | healthy | below bar | error | notes |
|---|---:|---:|---:|---|
| update | 17 | 0 | 0 | every rule healthy at its own laddered step |
| geometry | 9 | 0 | 2 | `graph`, `spatial_lattice` need topology the cell does not supply |
| substrate | 8 | 0 | 1 | `neuromorphic` requires temporal dynamics (illegal single-axis pairing) |
| plasticity | 3 | 0 | 2 | `conflict_adaptive`, `temporal_psi`: no gradient reaches the target indices |
| dynamics | 1 | 1 | 5 | 5 illegal pairings (PC/spike need their own credit); `lazy` 0.083 |
| credit | 2 | 11 | 5 | 3 errors are task-shape mismatches (`eligibility_prop`, `rtrl_reference`, `unbiased_rtrl` read a sequence) |

`comp queue` opened **27 defects** from those 27 work rows. The top 16 are
credit, and 15 of them are one cell with no ladder: the matrix violates its own
rule "do not call a primitive broken from one cell" on every axis whose knob is
undeclared (D18). The queue is the first unattended FIND at full-primitive
scope; its ranking is only as good as the instrument that produced it.

**Geometry axis, first unattended sweep** (`comp sweep --tasks digits --axis
geometry`, 11 primitives, 1 seed): **9 of 11 healthy**, 2 recorded as `error`
rows rather than dropped.

| healthy | error | why |
|---|---|---|
| conv 0.978, ntm 0.972, nca 0.961, causal_transformer 0.961, routing 0.958, tile_mesh 0.950, attention 0.919, tile 0.814, recurrent 0.644 | `graph` | raises `graph topology requires edge_index`: a topology the cell does not supply |
| | `spatial_lattice` | raises `spatial_lattice topology requires lattice_dims`: same class |

Both entered the queue automatically, with a probe and a lock. That is the
first FIND the machine did without a human reading a report.

**Cross-task patterns** (`comp patterns`, digits + copy_task + breast_cancer,
5 seeds, `substrate:digital` slice):

| move | digits | copy_task | breast_cancer | pooled | I² | verdict |
|---|---:|---:|---:|---:|---:|---|
| geometry=attention | +0.0444 | +0.0275 | +0.0158 | +0.0274 | 0.00 | **consistent** |
| plasticity=closed_form_ridge | +0.0250 | −0.0294 | +0.0123 | −0.0239 | 0.82 | **task-dependent** |
| update=adafactor | −0.7694 | −0.0524 | −0.5211 | −0.2149 | 1.00 | artifact (D6: the arm ran the control's lr) |

The attention row is the first finding that is not a coordinate: same
direction, above its own noise, on three tasks in three domains. The ridge row
is its complement: the effect reverses between tasks, so a single-task
coordinate would have been wrong in one direction or the other. The adafactor
row is a defect the pooling exposed, not a result: re-run after D6.

A task is **not pooled** when its control sits at the ceiling: `xor`'s control
reaches 1.0000 at its floor, so all six moves measure 0.0000 there. The report
says so under "Tasks not pooled" instead of biasing every move downward.

**The credit axis re-walked at its declared knob** (`comp sweep --tasks digits
--axis credit`, `credit.feedback_scale` 1e-3..10, five points, 1 seed, 3
workers, 10 epochs):

| credit | before | after | above bar |
|---|---:|---:|---|
| `local_goodness` | 0.0806 | **0.0861** | no |
| `homeostatic` | 0.1028 | **0.1083** | no |
| `target_inversion` | 0.1306 | **0.1306** | no |
| `forward_tangent` | 0.2722 | **0.2722** | no |
| `random_projections` | 0.1306 | **0.1306** | no |
| `temporal_trace` | 0.1306 | **0.1306** | no |
| `thermodynamic_contrast` | illegal | illegal | — (D17 refusal) |

Seven primitives accept the name and six of them do not read it: `reads()`
declares `feedback_scale` for `target_inversion` alone. So the axis's declared
numeric knob is inert by construction, and the re-walk measured it: **0 rows
changed verdict**. The credit axis's working knobs are categorical
(`credit_norm` 3 readers, `readout_error` 1), and a categorical ladder is the
next instrument, not a wider range.

## Progress (2026-12-07/08, sessions two through five)

Steps 1–5, 6 and 10–12 of the work list landed; the loop has its commands and
its locks, and a fresh session runs `sweep` → `queue` → `propose` today. The
hygiene pass (step 8's dead references) landed with them, because the sweep
could not be trusted while `primitives/cases.py` could not build a case.

| step | state | evidence |
|---|---|---|
| **A1** import lock | done | `tests/property/test_declared_packages_import.py` imports every workspace member; it failed on `computronium-lab` before A2 and passes after |
| **A2** retire `computronium-lab` | done | package (3,208 lines), workspace entry, `pyproject` dependency and `test_lab_boundary_lock.py` deleted; `uv lock` + `uv sync` clean; `data/icu_measurements.csv` kept as a historical corpus for the G1 port |
| **F1** `comp sweep` | done, **two axes validated** | walks every primitive × task at the task's floor, writes `results/lab/health.json`, resumes from the store (`test_a_sweep_resumes_from_the_store`); digits × geometry measured 11 cells and digits × update measured 17, every failure a row (`graph` needs `edge_index`, `spatial_lattice` needs `lattice_dims`); a second invocation measures zero cells |
| **F3** baseline + `--check` | done | `comp health --write-baseline` / `--check`; `test_a_regressed_primitive_fails_the_check` names the old value, the new value and both boxes |
| **F2** `comp queue` | done | `comp queue [--json]` ranks by leverage and opens one defect per broken primitive, carrying mechanism, probe and lock (`test_a_broken_primitive_becomes_an_open_defect`) |
| **F4** `comp record` | done | `comp record --axis update --primitive adam` printed the sentence and its patch site from row `a6a057d0cc0f618ec51b` (`test_a_recorded_number_cites_a_stored_row`) |
| **G1** `comp propose` | done | proposes the two-axis crossing of a consistent pattern, refuses an unclean control, writes a `Registration` (`test_a_proposal_names_two_axes_and_a_second_task`) |
| **G2** replication gate | done | `Registration.replicate` + `registration.gate`; `comp claim` prints `replicated` / `single-task` (`test_a_claim_names_whether_it_replicated`) |
| **Fix the queue** | done for both known rules | `cascade_synapse` 0.131 → **0.564**, `natural_gradient` timeout → **0.928**, both on digits/L1/10 epochs (see D10–D11); `spectral_constrained` is open |
| **Item 8: dead lazy references** | done | 74 → **0**; `tests/property/test_deferred_imports_lock.py` fails on the next one. Two archived subsystems were ported rather than deleted: the micro-case builder (`primitives/cases.py`, now reading `Coordinate.from_axes`) and the parity probe (`_ProbeDriver`, the lab's own `run_cell`). The port also repaired the primitive contract suite: **42 failing → 0** |
| **Item 0: `spectral_constrained`** | done | 0.208 → **0.783 healthy** in a 3-worker pool; the cause was D16 (the watchdog's worker charge was never passed at the call site), not a superlinear cost |
| **Item 1: digits matrix** | done (1 of 3 tasks) | all six axes, 145 cells, 67 health rows, 40 healthy / 12 below bar / 15 error; re-walked 2026-12-08 at one declared ladder per axis: 439 stored cells, 68 new, 40 / 12 / 10 illegal / 5 error; a second invocation measured zero cells in 1 min 15 s |
| **Item 2: the queue** | done for digits | 17 work items: 14 credit (no declared ladder), 1 dynamics (`lazy` 0.336), 2 plasticity; D17's 10 refusals are not work |
| **D16: the watchdog's worker charge** | done | `cli._timeout` now passes `config.workers`; a fallback cap is not inflated (`Price.measured`); `test_the_cell_timeout_charges_the_run_worker_count` |
| **D17: a refusal is not a defect** | done | `_compose_cell` raises `EvaluationError(FailureCause.ILLEGAL)`, `CellResult.cause` is stored, `Health.kind="illegal"`, the queue skips it; **27 → 17 work items**; 4 locks in `test_illegal_box.py` |
| **D18: a ladder per axis** | measured, refuted, then declared | 205 cells: the factory's first float is inactive (30 illegal rows) or not a schema parameter (silently dropped, 10 inert cells); the schema's domains are too narrow (step_size 0.1 against the measured 1.0). Reverted; the decision landed as 2b below |
| **2b: each axis declares the knob it ladders** | done | one `primary` row per axis in `hyperparameters()`; `lab/knobs.py` reads the declaration (no table of ranges), ladders only a knob the primitive's row accepts, and clamps the span to the declared range; `update.step_size` is one range, 1e-5..1.0, and the per-primitive split that could never fire is deleted; **credit axis re-walked: 0 rows changed verdict** (`feedback_scale` is read by one of the seven primitives that accept it) |

Running the sweep, the two fixes and the hygiene pass produced eight more
defects. Six were the same class — a claim nobody measured, deciding a cell's
fate — and two were the same class as A1: a lock that could not fail.

| # | defect | measurement | fix | lock |
|---|---|---|---|---|
| D8 | **a failed pilot aborted the sweep**: `pilot.price` raises when a box cannot train, and `_timeout` let that escape the walk | `comp sweep --axis geometry` died before one row, on a geometry that cannot run on `xor` | `_price` returns a fallback watchdog (`FALLBACK_WATCHDOG_S`), never caches it, and the cell records its own row | `test_a_failed_pilot_falls_back_instead_of_aborting` |
| D9 | **the pilot priced the reference for every box**: the cache key was `(task, fidelity, epochs)`, so a 21 s attention cell inherited a 4 s feedforward cap | digits: attention recorded `timeout` at 19.1 s; the same box runs 21.2 s | the box is part of the price key | same test; `sweep --primitive attention` now reads `+ 0.919` |
| D10 | **the cascade was a gain, not a brake**: `param − lr·g·(1 + c)` made a flipping synapse *more* plastic, the inverse of Benna–Fusi | digits: 0.131 against a 0.889 control; the new lock measured a flipped step as 0.00105 > 0.00100 | `param − lr·g/(1 + c)`; the identity card's equation and a `validated_limits` line updated with the row | `test_a_flipped_direction_brakes_the_next_step` |
| D11 | **a clip looped per element**: `torch.stack([torch.norm(g) for g in nat_grad.flatten()])` is ~50k kernels per step | measured on a 128² tensor: **104.9 ms/step** against **0.005 ms** for `torch.linalg.vector_norm`; the cell never finished in 240 s | one `vector_norm` | `test_a_clipped_step_costs_one_kernel` |
| D12 | **a ladder's resolution was a hidden assumption**: 3 points across four decades step two decades at a time, and `muon`'s only working step (0.1) fell between them | digits: muon 0.169 at the 3-point ladder, 0.761 at five points | `ladder_points = 5` — one decade per step across the two decades each way | — (a declared resolution; the measurement is the table above) |
| D13 | **the sweep charged one box's price for every ladder point**: `_best_arm` priced the whole ladder from the arm's declared default | `muon`/`spectral_constrained` recorded `timeout` at 3 of 5 points; the same points run in 12-30 s alone | `_per_box_specs` gives each point its own watchdog | — (measured; `spectral_constrained` still open, below) |
| D14 | **`propose` printed nothing and exited 0** when the store held no cross-task pattern | one-task store: 14 rows, 0 patterns, silent | names the missing seed floor and exits 1 | — (printed refusal) |
| D15 | **74 dead deferred imports** pointed at modules archived with the SEC loop | `comp` ran, so nothing failed until a path touched one; pyright saw only two of them | 74 → 0; the micro-case builder and the parity probe were ported to live sources, `unified_config` and two unused helpers deleted | `test_every_deferred_import_resolves` |
| D16 | **the watchdog's worker charge was never passed at the call site**: `Price.watchdog_for(epochs, workers)` charged the pool and had a test, but `cli._timeout` called `watchdog_for(epochs)` | `spectral_constrained`'s 1.0 point read 0.783 solo but timed out at 36.9 s in a 3-worker pool — exactly `2 × 18.5 s`, not `2 × 18.5 s × 3`; three of its five ladder points timed out | `cli._timeout` passes `config.workers`; a fallback cap is not inflated (`Price.measured=False`) | `test_the_cell_timeout_charges_the_run_worker_count` |
| D17 | **an illegal or inapplicable cell reads as a broken primitive**: `Health.kind` has no `illegal`/`not_applicable`, so a single-axis move that the ontology refuses opens a defect | digits: 5 dynamics + `neuromorphic` substrate + `thermodynamic_contrast` are pairing refusals; `eligibility_prop`/`rtrl_reference`/`unbiased_rtrl` read a sequence (registry declares them `sequence`/`rl`) | open — the health cell needs a declared companion axis for a primitive whose legality depends on another axis, and the queue must not open a defect for a refusal | — (recorded; the next session's first item) |
| D18 | **the matrix calls a primitive broken from one cell on every axis without a declared ladder**: `_knobs` declares only `update.step_size`, so `_best_arm` ladders update rules and nothing else | digits: 16 credit work rows, 15 of them one cell at the inherited knobs; the same rule "ladder its own range first" is enforced for update and skipped for credit/dynamics/plasticity/substrate | **measured and refuted**: the factory's first float is inactive (`beta`, 30 illegal rows) or not a schema parameter (`gamma`, silently dropped, 10 inert cells); the schema's domains are too narrow (`step_size` 1e-5..0.1 against a measured 1.0). Code reverted | — (the decision is item 2b) |
| D19 | **a ladder point outside the primitive's declared range manufactures a defect**: `sparse.sparsity` is declared 0..0.99 and the two-decade ladder reached 5.0 and 50.0; both compose, then fail inside training (`GradientCredit: no gradient reached`) as `runtime_error` | digits: 2 rows on `sparse` at sparsity 5/50, blamed on the substrate | open — clamp the ladder to a declared domain, and refuse an out-of-domain point at compose as `illegal` | — (recorded) |
| D20 | **a partial sweep rewrites the whole matrix**: `_run_sweep` writes `health.json` from the rows it just walked, not from the store's matrix | `comp sweep --axis credit` wrote **18 rows** over a **67-row** matrix, and the file is the artifact every later reader opens | open — write the store's matrix (its tasks and axes), so a slice narrows the run and not the report | — (recorded; the next session's item 2e) |
| D21 | **a declared tolerance's tight end crashes the worker**: `lazy` at `dynamics.convergence_threshold=1e-06` ends the process (exit −9, `Abnormal termination`), and the pool records a readable `crash` row | 1 of 5 ladder points; the cell never settles inside its own declared range | open — the settle loop bounds its own step count and records a `timeout` row, or the declared floor is the tolerance the loop can reach (measured: 1e-5 settles, 1e-6 aborts) | — (recorded; item 3's evidence) |

**Not done, in the plan's order:** the remaining two tasks of the matrix
(digits is walked: 6 axes × 73 primitives, 67 rows), D19's refusal at compose,
the categorical ladder (2d), D20's partial-sweep write, the crashes under load,
A3, A4 and the `evidence/` decision. `statsmodels` is not installed, so A3 needs a dependency decision
before it can be adopted. The committed health baseline
(`configs/lab/health_baseline.json`) is still absent: F3's code and lock exist,
but no baseline was ever written. It must be written from the digits matrix
**in a commit of its own**, after the D16 fix has landed (the plan's own rule:
never refresh the baseline in the same commit as a fix).

Two of these are the plan's own error, recorded so the next session does not
repeat them:

- **A1's lock was not the whole story.** "Every declared package imports" is
  satisfied by a package whose deferred imports all point at nothing — which is
  exactly what 74 of them did. The lock now covers deferred imports too.
- **`spectral_constrained` is not a step-size problem.** Its ladder reads 0.208
  because its 1.0 point costs 12.9 s alone and overflows a pooled watchdog:
  five orthogonalization steps per update compete for the same CPU. The
  watchdog now charges the worker count, which is linear, and this rule's cost
  is not. It needs its cost bounded, not its knobs laddered.

## Ordered work

What remains, in dependency order. Each item is a command or a test; none is
"investigate". Done items are recorded under **Progress** above.

| # | item | why here | done when |
|---|---|---|---|
| 0 | **`spectral_constrained`** — **done** | its open row was D16, not a superlinear law: the watchdog never charged the workers | healthy in a pooled sweep: **0.783**, no timeout (digits, 3 workers) |
| 1 | **The full sweep** — **digits done; copy_task and breast_cancer remain** (`--tasks copy_task,breast_cancer --seeds 5`, all six axes) | F1's acceptance is the whole matrix; everything downstream reads it. A laddered pass measured 68 cells in 25 min at 3 workers, so each remaining task is one pass at that size | `health.json` covers 6 axes × 73 primitives × 3 tasks, and a second invocation measures zero cells |
| 2 | **Read the queue it produces** — **done for digits**: 27 defects | the first unattended FIND at full scope; it named D17/D18, which the partial matrix could not | every ranked entry has a mechanism, a probe and a lock, and the top entry is claimed |
| 2a | **D17: classify a refusal, not a defect** — **done** | 10 of the 15 digits errors were boxes the ontology refuses; the queue called them broken | `FailureCause.ILLEGAL` → `CellResult.cause` → `Health.kind="illegal"`; 27 → 17 work items; `test_illegal_box.py` |
| 2b | **D18: a declared knob *and* a declared range** — **done** | 14 credit work rows were one cell; the matrix broke its own "ladder its own range first" rule; `update.step_size` was declared 1e-5..0.1 against a measured 1.0 | `primary: True` on one row per axis, `lab/knobs.py` reads it (no table of ranges), `update.step_size` is one 1e-5..1.0 range, and the credit axis was re-walked: 0 rows changed verdict (`test_declared_knob.py`) |
| 2c | **D19: a ladder point outside the declared range** — **half done**: the clamp landed with 2b, the refusal at compose has not | `sparse.sparsity=5.0` composes and fails inside training (`GradientCredit: no gradient reached`); the row lands as `runtime_error` | a knob's domain clamps its ladder (**done**: `knobs.clamp`), and an out-of-domain point is refused at compose as `illegal` |
| 2d | **A categorical ladder** — `credit_norm`'s five members, `readout_error`, `plasticity.trace_decay_schedule` | the credit axis's declared numeric knob is inert (2b's re-walk: 0 verdicts); its working knobs are categorical | `credit_norm` is walked over its five members and moves at least one credit rule above the bar |
| 2e | **D20: a partial sweep rewrites the whole matrix** — `comp sweep --axis credit` wrote 18 `health.json` rows where the matrix held 67 | the artifact is the store's matrix, not the slice the run walked; the next reader sees a smaller atlas with no row saying so | `health.json` holds every task and axis the store holds after any `--axis` run (`test_a_slice_does_not_shrink_the_matrix`) |
| 3 | **Crashes under load** — 4 `crash` rows, exit −9, at 3 workers × 2 threads on 31 GB, plus D21's 1 `crash` row from a ladder point | memory and a declared floor, not the law; blocks any unattended sweep | `Pool` charges the cell's measured peak and refuses a worker count that cannot fit; a settle loop past its declared tolerance records a `timeout`, not a `crash` |
| 4 | **`delayed_cue` under the lab** (old R10) | a death should be a readable `crash` row now | the 3-worker crash reproduces as a row, or does not occur |
| 5 | **A3** statsmodels pooling — **needs a dependency decision first**: `statsmodels` is not installed and is not a declared dependency | deletes hand-rolled statistics; verified against stored rows before deleting | pooled effect matches `combine_effects` on the stored rows |
| 6 | **The attention claim** — pre-register `attention × substrate` on digits, replicate on copy_task | consistent on three tasks, I²=0.00; the first discovery the loop can license. Measured 2026-12-08: one store is not enough — `results/lab/campaign.sqlite3` holds digits and copy_task at L1/10 epochs and 5 paired seeds, and `patterns` still refuses the pair: **copy_task has no paired treatment against its reference** (all six of its boxes carry the digits reference's `update.step_size=0.0032`, and the copy_task reference at 0.1 was never measured) | `comp propose` writes it, `comp claim` reads `replicated` on both tasks. Cost: 5 reference cells, then a `claim` over 12 boxes × 5 seeds × 2 tasks (~2 h at 3 workers) |
| 2f | **`propose` names the pattern's shape, not its cause** — three refusals read "single-task, not a consistent effect" while `patterns` names the actual cause on the same rows ("no paired treatment against its reference") | the refusal is the queue's next item when it becomes a defect: the reason is already computed one call away | the refusal carries `patterns`' "tasks not pooled" reason |
| 7 | **A4** store decision | after the flywheel; the store has no measured defect | a named choice, with the analysis path measured |
| 8 | **`evidence/` decision** — **keep** `computronium/experiment/evidence` | it is not a second lab: `validation/preregistration.py` imports its `DEFAULT_MIN_SEEDS`, and `lab/stats.py` reaches `paired_comparison` through it. Its lazy surface already exports only what resolves | the role is stated here: the durable claim/evidence record and the seed policy, one store the lab's claims read through |

## Definition of done (the flywheel turns)

A fresh session, with no context, runs three commands and gets a plan:

```bash
uv run comp sweep --tasks digits,copy_task      # fills health.json
uv run comp queue                               # ranked, with probes and locks
uv run comp propose --top 3                     # registrations, ready to claim
```

and `uv run comp health --check` fails if any of it regressed. No human names
the defect; the defect names itself, carries its probe, and its fix is gated.

## Verified state at handoff

```
uv run pytest tests/unit/lab tests/property/test_declared_packages_import.py
                                      # 96 passed, ~5 min (95 lab + the import lock)
uv run comp preflight --task xor      # PREFLIGHT: READY
uv run comp sweep --tasks digits --seeds 1 --workers 3 --threads 2 \
  --store results/lab/sweep126.sqlite3
                                      # 439 cells, 67 rows: 40 healthy / 12 below
                                      # / 10 illegal / 5 error, 1 crash (D21)
uv run comp queue --store results/lab/sweep126.sqlite3
                                      # 17 ranked entries (was 27 before D17)
uv run comp sweep --tasks digits --axis credit --seeds 1 --workers 3 \
  --store results/lab/sweep126.sqlite3
                                      # 7 primitives laddered at feedback_scale,
                                      # 0 verdicts changed (D18's knob is inert)
uv run pytest tests/property/test_deferred_imports_lock.py
                                      # 0 dead deferred imports (was 74)
uv run pytest tests/unit/lab/test_declared_knob.py
                                      # 5 locks: one declared knob per axis
uv run pytest tests/primitives        # 39 primitive contract tests, 0 failures
uv run comp record --task digits --axis update --primitive adam
                                      # sentence + patch site, citing the row
uv run ruff check computronium/lab    # clean
uv run pyright computronium/lab       # 0 errors
```

## What I got wrong, so it is not repeated

- **Instruments per defect instead of one sweep.** D1–D7 are seven instances of
  "a primitive does not train"; one matrix would have listed all seven on the
  first run.
- **Trusting declarations.** `train_biases=False` was "locked", the kernel's
  one-step parity "passed", a step size "carried". Each was a claim; a claim
  needs a row.
- **Optimising three primitives while five axes were unswept.** The scope is
  73 primitives; the instrument must cover it, not my attention.
- **A lock that cannot fail.** `test_lab_boundary_lock` parses ASTs and passed
  while every module it guarded was unimportable.
- **A ladder where the defect is a law.** `cascade_synapse` was queued as
  "needs its own knobs"; no step size could fix a cascade that multiplied
  where Benna–Fusi divides. Read the equation before laddering the knob.
- **A cost model with the power to abort.** `pilot.price` raising took the
  whole sweep down on a cell it could not price. A watchdog's job is to bound
  a cell, never to decide whether the run continues.
- **A cache key that is a claim.** `(task, fidelity, epochs)` said every box
  costs the same. A price belongs to the cell that paid it.
- **A ladder's resolution is an assumption.** Three points across four decades
  step two decades at a time; muon's only working step fell between them, and
  the rule read 0.169 instead of 0.761. A ladder that cannot represent the
  primitive's working range reports a property of the ladder.
- **A parameter in a signature is not a parameter in the run.** `watchdog_for`
  took `workers`, charged it, had a test, and the one caller that matters
  (`cli._timeout`) never passed it. The lock tested the method, not the call
  site — the same shape as `test_lab_boundary_lock`: a gate on the wrong half.
- **A law was blamed for a call site.** `spectral_constrained` was queued as
  "superlinear under contention; five orthogonalization steps per update". The
  rule does one `matrix_norm` per matrix and ignores `ortho_steps`; the timeouts
  were `2 × solo` instead of `2 × solo × workers`. Read the call path before
  writing the mechanism.
- **A lock narrower than the failure.** "Every declared package imports" passed
  while 74 deferred imports pointed at archived modules. An import is a
  module *and* a name; the lock checked the first half.
- **A name a factory accepts is not a knob the rule reads.** The credit row
  for `feedback_scale` accepts it on seven primitives and `reads()` declares
  it on one (`target_inversion`); laddering all seven cost 35 cells and moved
  no verdict. The declaration says a name is taken, the rule says it is used,
  and only the second one is a knob.
- **A slice wrote the whole report.** `comp sweep --axis credit` wrote 18
  `health.json` rows over the 67-row matrix (D20). The artifact is the
  store's matrix; a slice narrows the run, not the file.


## Do not

- Do not read a contrast as evidence while the control is at its bar
  (`report.reference_clean` names the gap).
- Do not lower the bar or the seed floor to make the run claim.
- Do not treat the `xor` reference at chance as a verdict on gradient: the
  chance was the kernel rung.
- Do not tune or run a contrast below the task's `learning_floor`: at 1 epoch a
  step-limited task's control is noise, and a persisted noise winner poisons
  every later run.
- Do not trust a one-step parity gate for a training rung: momentum and a
  kernel can agree on step 1 and diverge on step 2.
- Do not copy one knob across primitives: a step size belongs to the rule that
  declares it (7 of 18 read at chance under the control's value, 0.78–0.99
  under their own).
- Do not call a primitive broken from one cell: ladder its own range first —
  but if the ladder cannot lift it, read the law. D10's ladder peaked at 0.228
  because the cascade was a gain, not because the step was wrong.
- Do not let a cost model abort a run: an unpriced cell gets a fallback cap and
  records its own row.
- Do not price a ladder from one of its points, or a pooled cell from a solo
  pilot: the watchdog belongs to the cell that pays it.
- Do not read a ladder that misses the primitive's working range as a verdict on
  the primitive: five points is one decade per step, three is two.
- Do not refresh the health baseline in the same commit as a fix.
- Do not propose an interaction from an unclean or saturated control.
- Do not record a number without the row that produced it.
- Do not lock a knob's method instead of its call site: `watchdog_for(workers)`
  charged the pool and had a test while `_timeout` never passed `workers` (D16).
- Do not read a one-cell row as a verdict on a primitive whose axis has no
  declared ladder (D18): the matrix ladders update and nothing else.
- Do not call a pairing refusal a broken primitive (D17): an illegal cell is
  work for the design, not for the primitive.
- Do not read a factory's `accepted_params` as the knobs a rule reads: it says
  which names the call takes, and `reads()` says which knobs the rule uses.
- Do not write the matrix from the slice a run walked: the store holds the
  matrix, and `--axis` narrows the run (D20).
- Do not keep a range table beside the schema: one declaration names the
  knob and its range, and the lab reads it (2b).