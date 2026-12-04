# TODO119 — The settle step's one declaration, and the ladder's ruler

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

## Budget (measured)

- Each cell 95–116 s (L0, 1 epoch, 11 cells).
- Verification: 2 cells, ~280 s.
- Gates: 101 s CPU. Total ~24 min on one GPU, no rung-3 cell, no claim.

## Rate (measured 2026-12-04)

| Signal | Value |
|---|---|
| defects closed this session | 5, all instrument |
| GPU cells | ~25 (~40 min) |
| distinct boxes measured | **7** (MNIST + 6 family bases at L0/1 epoch) |
| laddered knobs with a measured point | **4 of 56** (~7%) |
| breadth-gate cells (bar-cleared, >=2 task families) | **0 of ~38** |
| records in the experiment store | **0** (`comp coverage`: store absent) |

The last two turns spent **0 cells**: the instrument got cheaper and more
honest, and the capability map did not move. The limiter is the **record
path**. Six probes write `results/*.json` and none writes the store, so
`comp coverage`/`catalog`/`repro` see nothing and every session re-derives
from prose. Worse, the one probe that does record erases its own store at
start: `scripts/probes/optimizer_health.py:178-181` unlinks `optimizer.duckdb`
and its progress file before the run, so even five stored cells cannot
accumulate into ten.

## Synergy map (one fix, many areas)

| Shared path | One fix moves | Must never be re-derived by |
|---|---|---|
| `experiment/sec_loop.screen_coordinate` | the census, rung 0, the ladder, health, wave | a second legality table |
| `experiment/kernel/evaluate.evaluate_cell` | every probe and cell (ladder, family, optimizer, repro) | a probe-local trainer |
| `experiment/execution/claim_box.compose_box` | rung 0, the census, the ladder | a second composition |
| `experiment/schema/seed_registries.PRIORS` | every factory default and every space declaration | a literal default in a factory |
| `execution/backends.LocalBackend` + `execution/streams.record_sink` | the store, coverage, catalog, repro, defect, progress | a probe-local JSON writer |
| `surface/_cli/_ladder` | `comp ladder`, the dry run, every priced cell | a shell re-implementation |

Four of the six are single paths today. The record path is the one that
does not carry a measurement to the system, and it is the one every other
area reads.

## Task queue (next session, in leverage order)

| # | Task | Kind | Price | Stop rule |
|---|---|---|---|---|
| T1a | Add `--accumulate` to `optimizer_health.py` (default keeps the gate's fresh store at :178-181); lock two accumulated runs -> two records, the gate still reads 5 = 5 | capability (record) | CPU seconds | a second run's record is still there and the gate reads 5 = 5 |
| T1b | Route `primitive_health --family` through `LocalBackend.submit` + `record_sink` (the path `optimizer_health.py:130-156` already takes); `comp coverage report` names 6 cells | capability (record) | 6 cells, ~7 s | a cell is stored and coverage names it |
| T2 | `coverage` from records: one row per (family, task, fidelity, seed) with its ruler; `comp coverage report` reproduces the store | instrument | CPU seconds | report == store |
| T3 | One pre-registered breadth campaign: ~19 error-aware credits × 2 families, L2/n>=5, every cell priced by `comp ladder --dry-run` first, Halving order | capability | ~38 cells, ~5 h GPU | `comp gate breadth` exits 0, or the gap is recorded |
| T4 | The 9 refusals and 3 dynamics-without-ceiling: each needs a base box or a pilot, never a micro-fix | capability | one cell per gap | a named rule or a measured cell |
| T5 | Rung 0's 89 s first load (the task's dataset) against 0.1 s after: decide whether the dry step composes against a declared shape without data | cost | static + 2 cells | rung 0 is seconds |
| T6 | The **0.0089** spread at L0/1 epoch (same box, same seed, `deterministic=True`) is the ruler: state it beside every 1-epoch number; a fix needs its own measured cell | record | 2 cells | the spread is stated or removed |

**Stop.** Do not run T3 before T1 rolls it: a campaign with no record is
spent twice. Do not chase another per-primitive micro-fix while a
coverage/ladder record does not name one. Do not move the census number
again this round: it moved four times in one session (66/9 -> 57 -> 56
laddered), and a number that moves without a cell is bookkeeping.

### Recorded coordinates that stay (no action)

- The space's `0.0316` stays: within the run spread of the plateau.
- `lazy` keeps its named gap; `instantaneous` no longer ladders (P3).
- The census is **56 laddered of 66 composed**, all with a declared domain.
- `diffusion` 0.001 and `predictive_settling` 0.01 are the space's
  declarations, not measured optima; each needs a legal credit first.
- `local_goodness`'s `readout_error` (TODO117: 0.9170 off vs 0.9804 on,
  price 3815 s) is the claim candidate; the decision is open.

## Fresh-session handoff

**First action (T1a/T1b).** Make a measurement survive its own run:
run `uv run python scripts/probes/optimizer_health.py --device cuda` twice
with `--accumulate` (the default still unlinks `results/todo118/
optimizer.duckdb` at :180, because the gate reads 5 = 5), then
`uv run comp coverage report` must name the records from both runs. Then
route `primitive_health.py --family vision` through the same
`LocalBackend.submit` + `record_sink` path. Price every cell first with
`comp ladder --box <box> --dry-run --device cpu` (rung 0, ~1 s).

**Read.** `AGENTS.experimenting.md` (rungs, triage, the ladder),
`TODO118.md` (the instrument), this file, `computronium/ontology/
dynamics/_dynamics.py` (`SETTLE_STEP_DEFAULT`), `computronium/
experiment/schema/seed_registries.py` (`PRIORS`), `scripts/probes/
step_ceiling.py`.

**Do not.** Do not rewrite this plan on a number that moved without a cell.
Do not run a ladder or a family cell without pricing it (`--dry-run`). Do not
fix a primitive that no record names. Do not read the table's price as the
claim's (it is a floor until a cell anchors it). Do not change a space prior
on a difference inside the run spread. Do not spend a rung-3 cell here: this
file makes no claim.
