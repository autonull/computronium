# TODO119 — The settle step's one declaration, and the ladder's ruler

**Closed 2026-12-05.** T1-T7 are done: the instrument's queue is empty.
The capability program (claims, defects closed, substrate rows, the atlas,
the performance track) is `TODO120.md`; this file stays as the record of
the instrument's last cut.

## Goal

Keep hunting defects and suboptimal hyperparameters with the cheapest cell
that decides. This session ran the first ladder on a dynamics knob that
TODO118 named as a gap, and triaged two outcomes: a **defect** (one knob,
two declarations) and a **coordinate** (the plateau, inside the run spread).
No claim is staked, and no ceiling is invented.

## Decision (before the run)

- **Question.** Does `energy_minimization`'s settle step cost accuracy at
  the declared vision base box, and is the step declared once?
- **Actions.** (1) A ladder of `dynamics.step_size` at the base box;
  (2) compare the factory's declared default with the experiment space's
  `dynamics_step_size_default` prior.
- **Error costs.** Changing a space default on noise-level evidence (the
  wrong direction for every composed cell) against keeping a collapsed
  default in the factory (one path).
- **Stop rule.** Stop when a cell fails to compose, when the ladder's
  differences fall inside the run spread, or when a cheaper rung decides.
  Records carry `verdict` or `n_max`, never a minute.

## Cell

```bash
uv run python scripts/probes/step_ceiling.py \
    --dynamics energy_minimization --values 0.003,0.01,0.03,0.05,0.07,0.08,0.09 \
    --task mnist --device cuda            # one cell per value, ~100 s each
uv run python scripts/probes/step_ceiling.py \
    --dynamics energy_minimization --values 0.07 --seed 1 --task mnist --device cuda
```

**Box.** vision/MNIST, feedforward 1×128, digital, `gradient` +
`euclidean`, L0, 1 epoch, seed 0 (seed 1 at 0.07), `batch_limit=0`;
`dynamics.step_size` is the only varied knob; every other axis at the
declared base.

## Measured ladder (2026-12-04, RTX 3080)

| `dynamics.step_size` | val_acc (seed 0) | walltime |
|---|---|---|
| 0.003 | 0.9008 | 95.6 s |
| 0.01 | 0.9034 | 102.4 s |
| 0.03 | 0.9119 | 101.0 s |
| 0.05 | 0.9242 | 105.2 s |
| 0.07 | 0.9246 | 107.7 s |
| 0.08 | 0.9240 | 105.9 s |
| 0.09 | 0.9151 | 105.5 s |
| 0.1 | 0.8065 | 102.4 s |
| 0.3 | 0.4722 | 101.7 s |
| 1.0 | 0.2103 | 115.7 s |

Rung 2 (3-point ladder) did not stop the climb: the curve is not monotone,
so it was extended to nine points; 0.07 also ran at seed 1 (0.9268).

## Triage

1. **Defect: the settle step has two declarations, and they disagree.** The
   factory `StateDynamicsConfig.energy_minimization()` declared 0.1 while
   the composed box ran the space's prior, 0.0316 — a 3× gap, and 0.1 is the
   collapsed cell: **0.8065** against **0.9171** at the composed default
   (same box, same seed; both full epoch). A user who builds the config
   directly, as `core/dynamics/adapters.py` does, trains the collapsed box.
   The gap is ~10× the run spread (below), so it is a defect, not noise.
2. **Coordinate: the plateau.** 0.05/0.07/0.08 land in 0.9240–0.9268 (two
   seeds at 0.07: 0.9246 / 0.9268), while the space's 0.0316 sits 0.0071
   below the plateau's low end. That difference is inside the run spread
   (**0.0089**: the identical box at the same seed gave 0.9171, then
   0.9082, in two processes), so the space default is **not** changed: a
   ladder at this ruler cannot resolve its own plateau's interior. Recorded
   as the tuning coordinate, not a fix.
3. **Ruler: an L0/1-epoch cell resolves only differences ≥ ~0.02.** The
   same box and seed reproduced to 0.0089 across processes; the ladder's
   0.001-scale ordering (0.05/0.07/0.08) is therefore not resolvable at one
   seed. A finer ladder needs a bigger val split or more epochs, and one
   seed is not enough for a plateau claim.
4. **No ceiling exists here.** 0.1/0.3/1.0 stay finite (0.8065 / 0.4722 /
   0.2103), so `STABILITY_CEILINGS` cannot name a `step_size` bound for
   `energy_minimization`; the census keeps it as a named gap. The ladder is
   the record, not a refusal rule.
5. **`digits` is not a ladder ruler at L0/1 epoch.** The same ladder on
   `digits` returned 0.0833 at every stable point (train_acc 0.1002, at
   chance): 56 steps of SGD is under-trained, so the cell cannot separate
   ladder points. The ladder ran on `mnist`.

## Fix (the defect only)

- `computronium/ontology/dynamics/_dynamics.py`: `SETTLE_STEP_DEFAULT`
  (0.0316227766), the factory's `step_size` default, with the ladder
  measured in the comment.
- `computronium/experiment/schema/seed_registries.py`: the
  `dynamics_step_size_default` prior's center **is** that constant, so the
  two declarations are one object.
- `computronium/experiment/kernel/compose.py`: the dead
  `_config_default_step_size` (it always returned a literal 0.1, because the
  dataclass field carries no default) is deleted; the fallback is the
  constant.
- `tests/unit/experiment/test_settle_step_lock.py`: the prior row must
  reference the factory's constant (`is`), and the factory must take it.

## P2 — The class-wide alignment (done, no cell)

The energy_min fix exposed the same shape on every other factory: each
declared 0.1, while every composed cell ran the space's prior. The check is
static and a direct construction was the only path that differed, so the fix
moves no measured cell.

| dynamics | factory before | space (composed) |
|---|---|---|
| `energy_minimization` | 0.1 → **0.0316** | 0.0316 |
| `predictive_settling` | 0.1 → **0.01** | 0.01 |
| `diffusion` | 0.1 → **0.001** | 0.001 |
| `spike_integration`, `instantaneous`, `lazy`, `pc_alm`, `error_predictive_coding` | 0.1 → **0.0316** | 0.0316 |

One declaration: `SETTLE_STEP_DEFAULT` (shared), `SETTLE_STEP_CALIBRATED`
(the two calibrated rows) and `settle_step_default()`; every factory takes
its default from it, and every prior row's center **is** that object (`is`).

**Gate.** 403 `tests/unit/core` (118 s), 361 experiment + ladder +
integration (42 s), 49 ontology/dynamics (28 s): passed.
`test_a_ladder_runs_at_its_rows_box` pins the row's declared step instead of
the stale 0.1 (the row's box carries the space's declaration).
`test_settle_step_lock.py` now covers all eight factories and the three
prior rows.

**No composed cell moved.** After the alignment the census is 66 composed /
9 refused / 0 crashed and the six family cells are bit-identical to the
recorded values (0.03125, 0.05208, 0.114, 0.125, 0.00757, 0.03125).

## P3 — The phantom dynamics knob (done, 3 cells, no claim)

`instantaneous` is a single forward pass, yet the axis schema declared it a
numeric settle step and the census laddered it. Measured 2026-12-04 at the
vision base box (one batch, L0): the composed cell's loss is
**bit-identical** at `step_size` 1e-5/0.1/1.0 (2.3092026710510254) while
only the contraction probe moves (0.99998 / 0.786/ −1.138). The ladder swept
a knob the law does not read: three identical numbers on an unwired knob are
not a capability boundary (the same shape as TODO117's credit withdrawal).

- `computronium/ontology/dynamics/_dynamics.py`: `step_size`'s availability
  now excludes `instantaneous` (`dynamics != "instantaneous"`); the axis schema
  is the single declaration.
- `tests/property/test_ladder_record_lock.py`:
  `test_the_ladder_withdraws_a_dynamics_knob_its_law_does_not_read` pins
  `instantaneous → None`, `energy_minimization → dynamics.step_size`, and
  `diffusion → 0.001`.
- Census: **66 composed, 56 laddered, 9 refused** (was 57 laddered). HPO
  readiness loses a knob that could never have moved: 56/56 declared sweep
  domains, not a capability. No cell was spent (the ladder's own counts are the
  test).

## P4 — Price the claim before the ladder (done, no cell)

The ladder ran rungs 1-2 before it printed the rung-3 price, so a session paid
~8 min to decide against a claim that can cost ~64 min. `comp ladder
--dry-run` spends **rung 0 only** (composition plus one dry step, 0.9 s) and
prints the knob, its points and the claim's price; one path does both, so the
plan and the run cannot drift.

- `computronium/experiment/sec_ladder.py`: `_ladder_plan` (rung 0, coordinate,
  schedule, price) and `_ladder_points` (explicit, off/on, or the factors) are
  the one path both `run_box_ladder` and the new `plan_box_ladder` take.
- `BoxLadderPlan` carries the box, rung 0, the knob, the points and the
  price, and `to_dict` is the JSON record.
- `comp ladder --dry-run` prints it; exit 1 when the box is refused or the
  law does not read the knob, else 0.
- `tests/unit/experiment/test_ladder_plan.py` locks the three cases (a
  composed box with a price, `local_goodness`'s `credit.readout_error`
  two-point ladder, a refused `surrogate` box with no knob).
- Measured: the `gradient` box's claim is priced at **17 s** and its ladder
  declares no knob (unimplemented), so the dry run answers before a cell.
  TODO117's `local_goodness` price was 3815 s: that is where the dry run pays.

## P5 — The price is a floor until a cell measures (done, no cell)

Measured 2026-12-04: the table priced `local_goodness`'s claim at 17 s where
its measured L1 cell (TODO117: 19.9 s) priced it at 3815 s, 224× more. A
floor printed as the price decides the claim the wrong way.

- `BoxLadder.price_is_anchored`: the price is the measured cell's only when
  rung 2 ran and a best point exists. `BoxLadderPlan.price_is_floor`: the dry
  run's price is the table's floor by construction.
- The CLI prints `price>=` for a floor and `price=` for an anchor.
- Locks: `test_the_plan_prices_a_floor_until_a_cell_measures` and
  `test_a_refused_ladder_price_is_not_anchored`.

### The frontier sweep (dry run over `configs/candidate_boxes`, ~1 s each)

| box | ladder knob | points |
|---|---|---|
| `todo115_pc_alm_beta` | `dynamics.beta` | 0.005, 0.05, 0.5 |
| `todo115_target_inversion_reconstruction` (`_on`) | `credit.feedback_scale` | 0.001, 0.01, 0.1 |
| `todo117_local_goodness` | `credit.readout_error` | off, on |
| `todo118_gradient_matched` | none (unimplemented) | — |
| `todo118_target_inversion_fixed_inverse` | `credit.feedback_scale` | 0.001, 0.01, 0.1 |

Every claim is priced at the table's 17 s floor; the measured cell anchors it
at rung 2. **Named cost gap:** the sweep's first rung 0 was **89.3 s** (the
task's first load; the other five were 0.1 s), so rung 0 is the task's load,
not composition — it is not the seconds the plan claims. The next session
should decide whether the dry step can compose against a declared shape
without the dataset, or whether rung 0 must pay the load once.

## Verification

- Fast cell at the factory's new default (mnist, 1 batch): contraction
  0.9324, `train_loss` 1.864 — the 0.0316 signature (the 0.1 box: 0.7855 /
  1.851), identical across processes.
- Full epoch at the same box: **0.9082** (the 0.1 box: 0.8065; the +0.10
  move is 11× the run spread).
- `tests/unit/experiment` + ladder lock + settle equivalence: **343
  passed** (36 s). Ontology + dynamics + census: **72 passed** (65 s).

## Correction (2026-12-04, after reading the record path)

The previous verdict, "0 records, the map did not move", was the **surface's**
not the system's. `results/sec/cells.jsonl` — **one directory's** log, since
the repo holds 28 (see "The record path" below) — holds **1398 screens**:

| status | cells |
|---|---|
| MEASURED | **579** |
| UNAVAILABLE | 735 |
| DEFECT | **61** |
| (no status) | 20 |
| UNIMPLEMENTED | 3 |

Measured cells by task: mnist 245, char_ngram 104, iris 86, copy_task 56,
tiny_shakespeare 31, cartpole 23, spiking_mnist 19, cora 9, lorenz_state 6.
My "7 boxes" was **my session's** sample; the system's map is 579 measured
cells wide. The defect is not that nothing is recorded: it is that **five
surfaces read the DuckDB store (0 records) while the map is JSONL**. Two
record formats, one reader — a One-Source-of-Truth violation, and the reason
`comp coverage` says "store absent" after 1398 screens.

## The rung plan (SEC, cheapest falsifier first)

| Rung | Decision | Test (the repo's own command) | Verdict / next | Price |
|---|---|---|---|---|
| 0 | Is it wired? | `comp gate breadth` (exit 1 until green), `comp coverage report` + `comp capabilities verify`, `comp coverage unmeasured` | a named gap -> T1/T2; clean -> rung 1 | CPU seconds |
| 1 | Does it train? | `comp ladder --box <b> --dry-run` (rung 0, ~1 s) then `comp ladder --box <b>` (rung 1, one L0 cell) | failure -> defect; above chance -> rung 2 | one measured pilot |
| 2 | Viable across its knob? | the ladder's 3 points + 1 confirmation seed; `comp verify -p primitive.<axis>.<name> -s <slice> -m results/sec/map.json` | a best point above chance -> **coordinate**; all fail -> defect or capability gap | pilot × 4 |
| 3 | Is the effect real? | a pre-registered claim at `n_max` (5 seeds), `comp parity --config-a <kernel> --config-b <reference>` | CI decision or `n_max` -> claim/coordinate | per-seed × n |
| 4 | Is it competitive? | matched boxes at each arm's best declared point, pre-registered threshold | verdict | budgeted HPO |

Rungs 0–2 are mandatory for a new rule or a new composition. Rung 3 is the
first rung that may carry a claim; `inconclusive` at `n_max` is a coordinate,
not a claim. No rung starts without its price (`comp ladder --dry-run`).

## The one reader (T0, first cut — done 2026-12-04)

One module reads the two formats, and the surfaces that read a format open the
module instead: `evidence.reader.read_corpus(root)` returns the screens of every
`results/*/cells.jsonl` and the records of every `experiments/*.duckdb`, and
`corpus.read_stores` is its one store loop (the coverage instrument's too).
`repair_boxes` reads the log through the reader; no surface parses a log line.

| Surface | Read before | Reads now |
|---|---|---|
| `comp coverage report` | the root store (`Store not found`, exit 1) | the reader: 28 logs, 2514 screens, 585 stores, 9520 records |
| `comp gate breadth` | its own store loop | `read_corpus(root).records`; verdict unchanged (PASS, 960 legacy assessed) |
| `comp defect list` | the constraint registry (0 rows) | + the reader's 117 `DEFECT` screens, 101 unfiled |
| `comp defect cluster` | the store's failures (`Store not found`, exit 1) | the screens clustered by mechanism; the store's clusters when it exists |
| `comp verify -m map.json` | the census map (75 rows, 2026-11-29) | **T0b, done**: the census rows merged with the log rows, per slice family |
| `comp capabilities verify` | the capability registry | the same (the plan's row was wrong: it never read a store) |
| `comp catalog list/search/export` | one store (`--store` required) | **T0c, done**: 808 runs, 9520 records from the corpus; `--store` still reads one |
| `comp repro` | one store's run | unchanged: a log carries records, not the RunSpec, so T2 backfills first |

The shared paths that must stay single: `sec_loop.screen_coordinate` (legality),
`kernel/evaluate.evaluate_cell` (the cell), `claim_box.compose_box`
(composition), `schema/seed_registries.PRIORS` (the defaults),
`execution/backends.LocalBackend` + `execution/streams.record_sink` (the store),
`validation/*` (`cells.jsonl` writers), `evidence.reader.read_corpus` (the
records), `evidence.corpus.read_stores` (the store loop) and
`sec_rows.map_row` (the row projection the census writer and the reader both
call). A second copy of any of them is the defect, not a fallback.

**Rung 0, measured (CPU seconds, this session):** `coverage report` 46 s
(585 stores + 28 logs), `gate breadth` 46 s, `defect list` 8 s, `defect
cluster` 8 s (logs only), `capabilities verify` ~0 s, `verify` 14 s (the
census import, then 0.4 s for 28 logs).

**T0b, done (2026-12-04).** `comp verify` reads the map the reader produces:
`sec_extension.merge_screens(map_data, screens, family)` — the row that holds
a slice is the strongest of the census row and every logged screen, rated by
the slice family first, then measured, then the box's fidelity, then the seeds;
the published row wins a tie, so a re-run never displaces it. Measured
2026-12-04: `-s vision` holds the census mnist row (0.903, replay
`a1298ce6…`); `-s tabular` holds the log's iris cell (0.9667, replay
`30814de5…`) — a row the census never wrote. The row projection is
`sec_rows.map_row` (moved out of `sec_loop`), so the writer and the reader
build one row shape; the writer keeps the clock (`last_screened`), and a
projected log row names `None`.

## The record path (read 2026-12-04)

The plan's "1398 screens" was **one directory's** log. The repo holds **28**
`results/*/cells.jsonl` — 2514 screens: `measured` 1000 (+30 legacy rows
without a status), `UNAVAILABLE` 1362, `DEFECT` 117, `UNIMPLEMENTED` 5 — and
**585** readable `experiments/*.duckdb` stores holding **9162** records (9150
distinct `record_id`; 1021 log lines carry a record, 370 distinct — the same
cells re-run). The reader merges the two to **9520** records. The same lesson
as TODO118's correction: the surface was one path, the system is every path.

## The defect queue (117 rows, 15 classes, 0 unregistered — T1 done)

The plan's "101 unfiled" was a **key-name** bug: a screen that raised keeps
its traceback in `screen.error` and its class in `screen.cause`, and the
reader read `defect`/`reason` only. With `error` read, **every** row names a
symptom (0 unfiled) and 91 of 117 land in a declared class:

| class | rows | primitives | families | lock |
|---|---|---|---|---|
| `time_major_credit` | 30 | eligibility_prop, rtrl_reference, unbiased_rtrl | 4 | ✓ |
| `token_shape` | 30 | 10 credits/geometries | char_ngram, tiny_shakespeare | ✓ |
| `ceiling_overrun` | 16 | score_function, surrogate, attention, routing, tile | 4 | ✓ |
| `grid_from_input_shape` | 7 | nca | copy_task, mnist | ✓ |
| `surrogate_without_gate` | 4 | surrogate | tiny_shakespeare | ✓ (filed 2026-12-04) |
| `class_vocabulary` | 2 | causal_transformer | copy_task | ✓ |
| `recurrent_state_detach` | 2 | ntm | cartpole | ✓ |
| `token_capable_*` (8 classes) | 26 | 13 primitives | cartpole, tiny_shakespeare | ✓ (T1) |

The 26 unregistered rows are **not stale**: the token-lane rule landed
2026-11-20 and the three logs holding them are 2026-11-20/21/29. They come
from `_screen_entries` → `_iter_legal_coordinates(own_knobs=True)`: the space
refuses each primitive's *base* box by name (`_is_legal` → "token-lane
disagreement", checked with and without a `TaskShape`), but an own-knob box
composes, trains, and raises. `_train_nearest`'s contract is right ("a
compose-legal box can still fail at training time"); the defect is that the
space accepts a cell its kernel cannot train, so each mechanism is a
**declared-space gap**, filed by adding its refusal rule to
`_declared_refusal` and landing the lock that asserts the refusal by name —
the pattern the three existing rules (`_token_lane_rule`,
`_batch_layout_rule`, `_target_lane_rule`) already set. That is T1's real
queue; none of the 26 is a knob. The mechanisms, each needing its rule and
test: `"normal_kernel_cuda" not implemented for
'Long'` 2, `0D or 1D target tensor expected` 4, `RNN input dtype` 2, `a
Tensor with 4 elements cannot be converted to Scalar` 2 (cartpole), `graph
node-mode forward got 32 rows for a 2-node static edge index` 6, `linalg.
vector_norm: Expected a floating point … tensor` 2, `mat1 and mat2 must have
the same dtype, but got Long and Float` 6, `only Tensors of floating point
dtype can require gradients` 2. Six of the eight name one mechanism — an integer token
tensor reaching a float-only op — but each is a separate primitive, so each
needs its own rule and test; the cartpole pair is a target-shape rule, not a
token-lane one. Each is a **capability row** (a primitive that cannot train on
its family), never a knob.

## Task queue (in leverage order; T1-T4 done, T5 next)

| # | Task | Kind | Price | Stop rule |
|---|---|---|---|---|
| T1 | **Done 2026-12-04.** Filed the **26 unregistered rows**: `token_capable` (one declaration), `_token_capability_rule` (one rule), 8 register rows + 3 locks | capability | 8 register rows, 14 lock cases, no new cell | met: `comp defect cluster` 117 rows, 0 unfiled, 0 unregistered |
| T2 | **Done 2026-12-05.** Wrote the 1030 MEASURED records and their 10 runs into `experiment.duckdb`, each with a declaration rebuilt from its identity | instrument | 10 runs + 1030 records, ~5 CPU minutes | met: `coverage` 2514 screens / 9530 records; `comp repro` compares 9 metrics |
| T3 | **Done 2026-12-05.** The breadth campaign is met by the record: 17 error-aware credits, each on >=2 families with a legal, bar-cleared L2/n>=5 cell | capability | 0 cells (the plan's ~38 cells / ~5 h GPU unspent) | met: `comp gate breadth` exits 0 (59 s) |
| T4 | **Done 2026-12-05.** The 9 refusals name their void rule (no cell); 2 settle knobs had no ceiling, 1 measured, 1 stays a gap | capability | 16 small cells, ~20 CPU minutes | met: a named rule or a measured cell |
| T5 | **Done 2026-12-05.** Rung 0 composes the task's declaration, not its data: the 89.3 s first rung 0 was `setup`, and composition no longer reaches it | cost | static + a lock, no cell | met: rung 0 is seconds without the dataset |
| T6 | **Done 2026-12-05.** The 1-epoch spread is the box's: 0.0000 at `batch_limit=375` (two processes, bitwise), 0.0089 at the full-epoch box | record | 2 cells, 17 s | met: the spread is stated with its box |
| T7 | **Done 2026-12-05.** The lint gate ran the PATH's stale ruff (0.15.9), which rejects the config the toolchain's ruff (0.17.5) accepts: the config was never broken | cost | static + 1 lock file | met: `uv run ruff check` exits 0 on the checkout |

**T2, done (2026-12-05).** `comp coverage backfill` writes the declarations
`comp repro` needs:

- `RunSpec.from_record` (`schema/run_spec.py`) rebuilds a run's declaration
  from its record's identity: the schedule's task/fidelity/seeds/epochs and
  the six pinned axes, with the record's params pinned as one swept domain.
  A bare record's spec is the record's cell, not a fresh sweep (the
  auto-narrowed `hidden_dim` 8..188 composed a cell the screen never wrote).
- `evidence/backfill.py` groups the logs' measured records by run, rebuilds
  the 30 legacy screens (an R1 box with no record) through the screen's own
  path, and skips a record a store already holds. `--all-stores` sets the
  missing declaration of every `experiments/*.duckdb` run instead.
- **Measured:** `comp coverage backfill --dry-run` 10 runs, 1030 records, 0
  already in the store, 0 refused. Written: 10 runs + 1030 records into
  `experiment.duckdb`. `comp coverage report` 2514 screens (measured 1030,
  refused 1362, defective 117, unimplemented 5), 9530 records from 586
  stores; the 10 new record identities are the cells no other store held.
- `comp repro --store a.duckdb --run-id <run>` now finds the declaration
  and the cell, compares 9 metrics, and reports the numeric spread
  (train_loss 1.9e-3, val_acc 1.6%): the replay is not bitwise, which is
  T6's ruler. A *logged* cell's params (`update.lr`, `geometry.depth`)
  predate the current compose (`update.step_size`, `geometry.num_layers`), so
  its cell key is not reproducible by the space: a named identity gap, not
  a knob.
- **Defects fixed:** `RecordStore.update_run_spec` used `RETURNING` on a row
  a foreign key references, which DuckDB refuses; it reads the cursor's row
  count. The pipeline's stage context required a deadline the context
  declares optional; a bounded replay has none. The dry-run formatted a
  categorical param with `:g`; it formats by type. `_walk` composed a
  candidate without the family base box's params; it merges the screen's one
  source. `comp repro` gives a declaration with no clock
  `REPRO_BUDGET_SECONDS` (3600).
- **Remaining:** T1-T6 are done; T7 (the lint gate's config) is filed. The
  logged-cell identity gap keeps its queue: either the compose's version is
  recorded in the identity, or the old cells are retired.

**T3, done (2026-12-05).** The breadth campaign is met at rung 0:

- `comp gate breadth` exits **0** in 59 s: 17 error-aware credits, each
  holding **>=2** declared task families and a legal, bar-cleared L2/n>=5
  cell. 960 legacy records are re-assessed against their task bar; 43
  unbarred and 63 refused cells are excluded. The thinnest credit holds 10
  measurement keys across its two families.
- The campaign the queue priced at ~38 cells / ~5 h GPU spends **0 cells**:
  every family a red row would fill is already filled, so a cell here would
  re-measure a row that clears its ruler. Ruler: L2, n>=5, the task's
  declared pass bar. A row that turns red names the credit and its families,
  and the next session spends one cell on it, never a re-run of a green row.

**T4, done (2026-12-05).** The refusals are rules; two settle knobs had no
ceiling:

- Rung 0, 18 s CPU: `primitive_answers()` answers all **75** declared
  primitives — **66 composed, 9 refused** — and every one of the 9 names a
  declared void rule: `complex_substrate_real_compute`,
  `nonlayered_geometry_dynamics`, `diffusion_dynamics_credit`,
  `predictive_settling_credit` (2 rows), `pc_alm_dynamics`,
  `pc_alm_credit_dynamics`, `spike_integration_credit`,
  `surrogate_credit_requires_routing_geometry`. A refusal that names its
  rule is a capability gap, not a missing base box, so no cell is spent on
  it.
- `stability_gaps()` names **2** numeric settle knobs, not 3:
  `energy_minimization.step_size` and `lazy.step_size`. The plan's third,
  `instantaneous`, is withdrawn by P3 (its law reads no knob), so "3 dynamics"
  is stale.
- The pilots (16 small cells, ~20 CPU minutes, no GPU): full epoch, L0, seed
  0, the vision base box.

| dynamics | 0.3 | 1.0 | 3.0 | 10.0 |
|---|---|---|---|---|
| `energy_minimization` | 0.5179 | 0.1986 | - | 0.1842, `val_ppl` non-finite |
| `lazy` | - | 0.1504 | 0.0892 | **crashed** (non-finite loss) |

A screen at `batch_limit=8` (10 points, 57 s) fires earlier — `lazy` drops
its energies at 3.0, `energy_minimization` at 1.0 — but the declared box
decides: at L0/1 epoch/full batch, 3.0 and 1.0 complete.
- **Measured: `lazy.step_size` = 10.0** (`ontology/system.py`), the smallest
  observed failure (10.0 and 100.0 fail, 3.0 completes; bracket (3, 10)
  untested). One declaration: `_validate_settle_ceiling` reads the table by
  the knob it holds — it hardcoded `beta`, so a `step_size` row was dead
  data.
- **Kept a gap: `energy_minimization.step_size`.** 10.0 still trains
  (0.1842) and only its derived `val_ppl` overflows: that is the metric's
  scale, not the settle diverging, so no ceiling is invented (bracket (10,
  next) untested).
- **Fixed: a dropped metric is the cell's record.** `_validate_metrics_finite`
  returned `None`, so the dropped keys lived in a log line only and a diverged
  settle that still trained looked like a clean cell — the ceiling's own ruler
  was unreadable. `CellEvaluation.nonfinite_metrics` carries them, and the
  probe records them per point.
- **Locks:** `test_the_lazy_settle_ceiling_is_the_measured_one` (3.0
  composes, 10.0 refused by name, `energy_minimization` still a gap) and
  `test_a_dropped_metric_is_the_cells_record` (a non-finite auxiliary is
  dropped and returned; a non-finite training metric still fails). 44 passed
  in 23 s; pyright 0 errors on the four changed files.
- **Filed (T7):** this session's first `ruff check` ran the PATH binary
  (0.15.9), which rejected the config (`Unknown rule selector:
  line-too-long`) that the toolchain's 0.17.5 accepts. The config was
  never broken; the caller was stale (see T7).

**T5, done (2026-12-05).** Rung 0 composes the task's declaration, not its
data:

- The sweep's 89.3 s first rung 0 was `setup`, not composition:
  `coordinate_for_box` → `task_shape` → `_task` called it for every box, and
  only the first paid. `create_task` reads the class's declared input shape,
  layout and loss in ~0 s; `setup` reads the dataset.
- `_declared_task` (the declaration, cached) and `_task` (the declaration
  set up once, tracked by `_TASK_SETUP`) split the two paths, and
  `task_shape` takes the declaration: composition never reaches the load.
  `task_instance` still sets up, because a geometry that reads task data
  needs the data.
- **Measured:** a fresh-process `comp ladder --dry-run` for the mnist box
  still spends 0.2 s at rung 0 (the data is prepared on this machine, so
  the 89 s is not reproducible here); `_declared_task("mnist")` is < 0.01 s
  and `setup` is 0.03 s warm. The 89 s is the dataset's first prepare, and
  the lock is what proves rung 0 cannot pay it again.
- **Lock:** `test_the_shape_is_the_declaration_not_the_set_up_task` patches
  `_task` to raise and still answers the mnist shape; and
  `test_the_data_is_set_up_once_per_process` counts one `setup` for two
  calls.

**T6, done (2026-12-05).** The 1-epoch spread is the box's, not a constant
of L0/1 epoch:

- Measured with `scripts/probes/same_box_spread.py` (2 cells, 17 s, CPU):
  the vision base box (`batch_limit=375`: 375 batches,
  `num_workers=0`, `deterministic=True`, seed 0) gave **0.5230 and 0.5230**
  in two processes — bitwise identical, spread **0.0000**.
- The **0.0089** pair (0.9171 / 0.9082) was the *full-epoch* box: 375
  batches against 1875, at the same seed and `deterministic=True`.
- So the ruler is the box's batch budget, not a number beside every 1-epoch
  cell: a 1-epoch number states its box, and 0.0089 applies to the
  full-epoch box alone. A 0.001-scale ordering at 375 batches is readable;
  the same ordering at a full epoch is not.
- **No claim moved:** T4's comparisons are 0.06–0.33 wide (7–37x the wider
  spread), so the ceiling verdicts hold under either ruler. A *constant*
  spread in the instrument would assert one ruler for every box, which is
  the defect this row found, so the box stays the declaration.

**T7, done (2026-12-05).** The lint gate's ruff is the toolchain's, not the
PATH's:

- `[tool.ruff.lint]` selects by rule *name* (`line-too-long`,
  `no-self-use`) under `preview`, which is RUF201's preferred form. Ruff
  0.15 rejects the whole file (`Unknown rule selector: line-too-long`, exit
  2) and lints nothing; 0.17.5 accepts it.
- The session's first `ruff check` used `~/.local/bin/ruff` (0.15.9), so a
  *stale caller* read as a broken config: no rule had run in the repo and
  the checkout's own lint state was unknown, while `pre-commit` already
  called the toolchain's binary.
- **Measured:** `uv run ruff check` — **0 findings in 0.4 s** over the whole
  checkout; `uv run ruff format --check` — 1787 files formatted. The code
  was clean; the gate was failing on its caller.
- **Fixed:** `ruff>=0.17` in the dev extra (`>=0.6` allowed a release that
  cannot parse the file), carried into `uv.lock` (one line, `uv lock
  --check` green). Locks:
  `test_the_lint_gate_parses_and_passes_on_the_checkout` runs the venv's
  ruff (never the PATH's) over the checkout, and
  `test_the_declared_floor_parses_the_config` pins the floor at 0.17.

**T1, done (2026-12-04).** The 26 rows are filed by three declarations and
one rule:

- `AxisSpec.token_capable` (`schema/axis.py`) is the one declaration. The
  seven primitives whose kernel casts a token task's ids
  (`local_supervision`, `temporal_trace`, `diffusion`,
  `energy_minimization`, `lazy`, `spike_integration`, `neuromorphic`) are
  `TOKEN_INCAPABLE` in `schema/seed_registries.py`. The five token
  geometries (`ntm`, `recurrent`, `routing`, `tile`, `tile_mesh`) need no
  second flag: `reads_tokens=False` already refuses them, and
  `causal_transformer` on `cartpole` is the same token-lane rule from the
  flat direction. No per-primitive function and no second table.
- `_token_capability_rule` (`kernel/search_space.py`) is the refusal.
  `sec_loop._declared_refusal` reads it after the geometry rule and before
  the void rules, so a refusal names the measured token-lane mechanism
  instead of a void constraint that happened to subsume it (measured: the
  seven previously returned void reasons, not their token lane).
- Eight `sec_rows.DEFECT_LOCKS` rows match the eight runtime symptoms. The
  locks are `test_a_token_incapable_primitive_is_refused` (7 cases),
  `test_a_token_incapable_geometry_is_refused` (5 cases) and
  `test_a_token_geometry_refuses_a_scalar_target`. Each reads a hand-built
  `TaskShape`, so a lock never loads a dataset.
- **Measured:** `comp defect cluster` 117 rows, 0 without a symptom,
  **0 unregistered**, 15 classes. `comp gate breadth` PASS (960 assessed,
  43 excluded, 63 refused). `test_family_defect_locks.py` 22 passed in 69 s
  (45.5 s is the NTM fix lock; the new 14 cases are < 0.2 s). The 13
  affected capability rows passed in 147 s. `coverage report` unchanged:
  2514 screens, 117 defective.

**T1, first cut (2026-12-04).** The first cut named the queue: 117 rows, 0
without a symptom, 91 filed by the register's 7 classes, 26 unregistered in 8
mechanisms. `surrogate_without_gate` was filed from a lock that already
existed (`test_a_surrogate_credit_is_refused_without_a_gate`), so the register
gained a row and no prose. The remaining 26 were not stale (the rule predates
the logs) and not knobs: each was a declared-space gap. They are filed above;
widening an existing class's symptom list would have been a class named in
prose, which `defect_lock` refuses.

**T0c, done (2026-12-04).** `comp catalog list/search/export` read the corpus
when `--store` is absent: 808 runs and 9520 records at 47 s, the same total the
reader counts. The extraction is record-based (`_catalog_entry`), so a store run
and a logged run are counted one way; a logged run's name and time are `None`
and its commit is the record's provenance. `comp repro` stays store-scoped by
construction: a log carries records, not the `RunSpec` a re-run needs.

**Stop.** T1-T7 are done; the logged-cell identity gap is the only named
queue left in this file. Do not chase a per-primitive micro-fix while a defect
has no register row. Do not move the census again this round; it moved four
times in one session without a cell. Do not rewrite `results/sec/map.json`
outside `sec_loop.update_map`: it is the census layer, and the reader merges it.

## Session log template (commit body, never the TODO)

```
## Session YYYY-MM-DD
**Decision:** <question, actions, error costs>
**Experiment:** <the repo's command>
**Box:** <task, fidelity, seeds, knobs allowed>
**Rung / stop:** <0-4; why the rung stopped>
**Result:** <metric, ruler, cost>
**Triage:** <defect | capability gap | coordinate; if defect, the failing test; if gap, the primitive that closes it>
**Fixes Applied:** <files changed>
**Next Experiment:** <planned command>
```

## Budget (measured)

- Rung 0: CPU seconds. Measured this session: `coverage report` 46 s, `gate
  breadth` 46 s (585 stores + 28 logs; 59 s on 2026-12-05), `defect
  list`/`cluster` 8 s (logs only), `verify` 1 s. T1's filing: `cluster` 8 s,
  the 14 lock cases < 0.2 s, the affected capability rows 147 s (13 rows,
  two workers). T2's backfill: dry run 110 s, write 105 s, `repro` of one
  cell ~55 s. T3: the gate exit 59 s, 0 cells. T4: the census 18 s, the
  screen 57 s (10 points at `batch_limit=8`), 6 full-epoch points 1064 s
  CPU, the new locks 23 s. T5: a dry run 9 s (the process floor), the
  declaration < 0.01 s, `setup` 0.03 s warm; no cell. T6: 2 full-L0 cells
  17 s (`batch_limit=375`), no cell at a full epoch. T7: `uv run ruff
  check` 0.4 s (0 findings, 1787 files formatted).
- Rung 1: one L0 cell, 95–170 s at the vision box (CPU: 99–364 s at the
  same box; the task's first `setup` adds its data prepare, 89 s once).
- Rung 2: 4 cells, ~320 s + one confirmation seed.
- Rung 3: pre-registered `n_max`, per-seed × n.
- Rung 4: budgeted HPO, pre-registered total.
- Watchdog: 2× the measured rung cost; a cell with no pilot uses the 5-min
  foreground cap as the bootstrap.

## Fresh-session handoff

**First action (rung 0, seconds).** Run the repo's predicates and record
what they name:
```bash
uv run comp gate breadth --format text
uv run comp coverage report
uv run comp capabilities verify
uv run comp coverage unmeasured
uv run comp defect cluster
uv run comp coverage backfill --dry-run
```
**T1-T7 are done; the logged-cell identity gap is the remaining queue.**
The queue is named (117 rows, 15 classes, 0 unregistered) and
`experiment.duckdb` holds the 10 runs and 1030 records `comp repro`
compares. The breadth exit is green (17 credits, 0
cells), `STABILITY_CEILINGS` holds 2 measured rows (`pc_alm.beta`,
`lazy.step_size`) with `energy_minimization.step_size` a named gap, rung 0
composes the task's declaration without its data, and a 1-epoch number
carries its box (0.0000 at 375 batches, 0.0089 at a full epoch), and the
lint gate runs the toolchain's ruff, not the PATH's. The one
row projection is `experiment/sec_rows.map_row`; the one reader is
`computronium/experiment/evidence/reader.py` (`read_corpus`); the one store
loop is `evidence/corpus.read_stores`. The first cell after that is priced
with `uv run comp ladder --box <box> --dry-run --device cpu` (rung 0, ~1 s).

**Read.** `AGENTS.experimenting.md` (DECIDE/FALSIFY/TRIAGE/FIX/VERIFY/RECORD,
rungs 0–4, the tuning ladder, claim hardening), `TODO118.md` (the instrument),
`computronium/experiment/evidence/reader.py` (the one reader),
`computronium/validation/*` (the `cells.jsonl` writers), `computronium/
experiment/execution/streams.py` (`record_sink`), `computronium/experiment/
execution/backends.py` (`LocalBackend`), `scripts/probes/optimizer_health.py`
(the shared record path), `scripts/probes/step_ceiling.py` (the ladder).

**Do not.** Do not read a surface's "store absent" as the system's state: the
map is 2514 screens across 28 logs. Do not run a campaign the surface cannot
read. Do not tune a knob to make a cell pass before the triage verdict. Do not
call a low cell evidence against an algorithm before its defect probe and fix.
Do not report a number without its ruler, rung, and cost. Do not spend a rung-3
cell here: this file makes no claim.
