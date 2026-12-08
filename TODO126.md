# TODO126 — The flywheel: keep the atlas growing without a human asking

**The single source of truth for development.** Supersedes `TODO125.md` (now a
stub; its measurements are merged below). `TODO124.md` holds what the lab was
built from and why.

Measured state, 2026-12-07 (second session): the flywheel's five machine steps
exist and are locked — `sweep`, `queue`, `health --check`, `record`, `propose` —
and the update axis is **17/17 healthy**. The first unattended sweep found two
more defects on its own (`graph`, `spatial_lattice`); the update axis's two
known failures were fixed from rows, not from memory. What remains is coverage:
the full 6 × 73 × 3 matrix has not been walked.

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

## Why it did not turn (measured, not motivational; now closed)

Every defect in this file's record was found the same way: a human read a
report, saw a number at chance, and asked why. **FIND was a human.** The table
is kept as the audit of what each step was missing, with its current state.

| step | machine-side before | now |
|---|---|---|
| FALSIFY | `comp health` measured **one axis, one task, one seed**, then stopped | `comp sweep` walks every axis × primitive × task at the task's floor, resumable from the store |
| TRIAGE | a health row never became a defect row; nothing ranked the queue | `comp queue` opens one defect per broken primitive, ranked by leverage, with probe and lock |
| FIX | the fix was judgement in a chat | still judgement — but the queue names the mechanism, and D8–D11 were fixed from rows, not from memory |
| VERIFY | 72 lab tests; **no test failed when a primitive regressed** | `comp health --check` against a committed baseline; 84 lab tests |
| RECORD | numbers lived in TODO prose and chat | `comp record` writes the sentence and its patch site, citing the stored row |

What is still open is coverage, not machinery: the matrix has been walked on
**one task's geometry axis and one task's update axis**, not on 6 × 73 × 3.

## The machine steps

### F1 — `comp sweep`: the unattended matrix — **done, one axis validated**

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
  failed; a second invocation measures zero cells.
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

**17 of 17 healthy after D10/D11.** The two failures were not step-size
problems, which is why laddering their knobs could not have fixed them:

| rule | before | after | cause |
|---|---|---|---|
| `cascade_synapse` | 0.228, ladder peaked there | **0.528** | D10: the cascade multiplied the step where Benna–Fusi divides it |
| `natural_gradient` | timeout at 240 s | **0.936** | D11: the clip looped over every element, 104.9 ms/step against 0.005 ms |

The other fifteen are unchanged: ortho_adam 0.986, adafactor 0.953, adam 0.942,
quantized_adam 0.933, role_split 0.931, muon 0.925, riemannian_orthogonal
0.925, mean_norm 0.922, lion 0.908, local_adam 0.847, bayesian_online 0.842,
synaptic_intelligence 0.831, schedule_free 0.786, spectral_constrained 0.783,
elastic_consolidation 0.783.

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

## Progress (2026-12-07, second session)

Steps 1–5 and 10–12 of the work list landed; the loop has its commands and its
locks. A fresh session runs `sweep` → `queue` → `propose` today.

| step | state | evidence |
|---|---|---|
| **A1** import lock | done | `tests/property/test_declared_packages_import.py` imports every workspace member; it failed on `computronium-lab` before A2 and passes after |
| **A2** retire `computronium-lab` | done | package (3,208 lines), workspace entry, `pyproject` dependency and `test_lab_boundary_lock.py` deleted; `uv lock` + `uv sync` clean; `data/icu_measurements.csv` kept as a historical corpus for the G1 port |
| **F1** `comp sweep` | done, **one axis validated** | walks every primitive × task at the task's floor, writes `results/lab/health.json`, resumes from the store (`test_a_sweep_resumes_from_the_store`); digits × geometry measured 11 cells, 2 recorded as `error` rows (`graph` needs `edge_index`, `spatial_lattice` needs `lattice_dims`) |
| **F3** baseline + `--check` | done | `comp health --write-baseline` / `--check`; `test_a_regressed_primitive_fails_the_check` names the old value, the new value and both boxes |
| **F2** `comp queue` | done | `comp queue [--json]` ranks by leverage and opens one defect per broken primitive, carrying mechanism, probe and lock (`test_a_broken_primitive_becomes_an_open_defect`) |
| **F4** `comp record` | done | `comp record --axis update --primitive adam` printed the sentence and its patch site from row `a6a057d0cc0f618ec51b` (`test_a_recorded_number_cites_a_stored_row`) |
| **G1** `comp propose` | done | proposes the two-axis crossing of a consistent pattern, refuses an unclean control, writes a `Registration` (`test_a_proposal_names_two_axes_and_a_second_task`) |
| **G2** replication gate | done | `Registration.replicate` + `registration.gate`; `comp claim` prints `replicated` / `single-task` (`test_a_claim_names_whether_it_replicated`) |
| **Fix the queue** | done for both known rules | `cascade_synapse` 0.131 → **0.528**, `natural_gradient` timeout → **0.936**, both on digits/L1/10 epochs (see D10–D11) |

Running the sweep and the two fixes produced five more defects, all the same
class: a claim nobody measured, deciding a cell's fate.

| # | defect | measurement | fix | lock |
|---|---|---|---|---|
| D8 | **a failed pilot aborted the sweep**: `pilot.price` raises when a box cannot train, and `_timeout` let that escape the walk | `comp sweep --axis geometry` died before one row, on a geometry that cannot run on `xor` | `_price` returns a fallback watchdog (`FALLBACK_WATCHDOG_S`), never caches it, and the cell records its own row | `test_a_failed_pilot_falls_back_instead_of_aborting` |
| D9 | **the pilot priced the reference for every box**: the cache key was `(task, fidelity, epochs)`, so a 21 s attention cell inherited a 4 s feedforward cap | digits: attention recorded `timeout` at 19.1 s; the same box runs 21.2 s | the box is part of the price key | same test; `sweep --primitive attention` now reads `+ 0.919` |
| D10 | **the cascade was a gain, not a brake**: `param − lr·g·(1 + c)` made a flipping synapse *more* plastic, the inverse of Benna–Fusi | digits: 0.131 against a 0.889 control; the new lock measured a flipped step as 0.00105 > 0.00100 | `param − lr·g/(1 + c)`; the identity card's equation and a `validated_limits` line updated with the row | `test_a_flipped_direction_brakes_the_next_step` |
| D11 | **a clip looped per element**: `torch.stack([torch.norm(g) for g in nat_grad.flatten()])` is ~50k kernels per step | measured on a 128² tensor: **104.9 ms/step** against **0.005 ms** for `torch.linalg.vector_norm`; the cell never finished in 240 s | one `vector_norm` | `test_a_clipped_step_costs_one_kernel` |
| D12 | **the queue could not be read on one task**: `propose` printed nothing and exited 0 when the store held no cross-task pattern | one-task store: 14 rows, 0 patterns, silent | names the missing seed floor and exits 1 | — (printed refusal) |

**Not done, in the plan's order:** the full 6-axis × 73-primitive × 3-task sweep
(F1's acceptance — one task's geometry axis is validated, the matrix is not), the
crashes under load, A3, A4 and the hygiene pass. `statsmodels` is not installed,
so A3 needs a dependency decision before it can be adopted.

## Ordered work

What remains, in dependency order. Each item is a command or a test; none is
"investigate". Done items are recorded under **Progress** above.

| # | item | why here | done when |
|---|---|---|---|
| 1 | **The full sweep** — `comp sweep --tasks digits,copy_task,breast_cancer --seeds 5`, all six axes | F1's acceptance is the whole matrix, not one axis of one task; everything downstream reads it | `health.json` covers 6 axes × 73 primitives × 3 tasks, and a second invocation measures zero cells |
| 2 | **Read the queue it produces** — `comp queue` | the first unattended FIND; expect the 73-primitive matrix to name defects D1–D11 did not | every ranked entry has a mechanism, a probe and a lock, and the top entry is claimed |
| 3 | **Crashes under load** — 4 `crash` rows, exit −9, at 3 workers × 2 threads on 31 GB | memory, not the law; blocks any unattended sweep | `Pool` charges the cell's measured peak and refuses a worker count that cannot fit |
| 4 | **`delayed_cue` under the lab** (old R10) | a death should be a readable `crash` row now | the 3-worker crash reproduces as a row, or does not occur |
| 5 | **A3** statsmodels pooling — **needs a dependency decision first**: `statsmodels` is not installed and is not a declared dependency | deletes hand-rolled statistics; verified against stored rows before deleting | pooled effect matches `combine_effects` on the stored rows |
| 6 | **The attention claim** — pre-register `attention × substrate` on digits, replicate on copy_task | consistent on three tasks, I²=0.00; the first discovery the loop can license | `comp propose` writes it, `comp claim` reads `replicated` on both tasks |
| 7 | **A4** store decision | after the flywheel; the store has no measured defect | a named choice, with the analysis path measured |
| 8 | **Ledger + dead refs** — `evidence/` decision; dead lazy imports in `validation/preregistration.py:235`, `schema/run_spec.py:251`, `schema/unified_config.py`, `kernel/search_space.py:1239,1314`, `execution/stage.py:29` | hygiene; nothing blocks | zero dead lazy references; `evidence/` either written or archived |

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
                                      # 84 passed, ~204 s
uv run comp preflight --task xor      # PREFLIGHT: READY
uv run comp sweep --tasks digits --axis geometry
                                      # 11 rows, 9 healthy, 2 error rows, resumable
uv run comp queue                     # 2 ranked entries, probes and locks
uv run comp health --axis update --primitive natural_gradient
                                      # + 0.936 (was a timeout)
uv run comp health --axis update --primitive cascade_synapse
                                      # + 0.528 (was 0.131)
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
- Do not refresh the health baseline in the same commit as a fix.
- Do not propose an interaction from an unclean or saturated control.
- Do not record a number without the row that produced it.