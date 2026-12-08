# TODO126 — The flywheel: make the loop turn without a human asking

**Opened 2026-12-07, after `TODO125`'s seven defects.** `TODO125` holds the
measurements; this file holds the structure that should have produced them
without a human asking "why is this at chance?".

## The purpose, stated once

`PURPOSE.md` names thirteen outcomes; they share one object: **the six-axis
space is the thing under study**, and the deliverable is an *atlas* of it —
which mechanisms work, where they fail, which interactions are real, which
trade-offs exist, which substrate→algorithm pairings are better than a port.
The value is not one algorithm. It is that combinations absent from the
literature get measured **under common rules**, and that the map keeps growing.

That makes the flywheel's job precise: **keep the atlas growing without a
human driving each cell.** Not autonomy, not a science claim per run — a loop
that finds its own next cell, measures it, classifies it, and records the
number where the next session will read it.

## Why it does not turn yet (measured, not motivational)

Every defect in `TODO125` (D1–D7) was found the same way: a human read a report,
saw a number at chance, and asked why. The loop's **FIND** step is a human.

| step (`AGENTS.experimenting.md`) | machine-side today | the gap |
|---|---|---|
| **FALSIFY** | `comp health --axis A` measures one axis, one task, one seed, and stops | no `comp sweep`: the 73-primitive matrix is not walked unattended, so the frontier is re-derived by hand each session |
| **TRIAGE** | `triage.py` classifies a cell it already ran; `_run_triage` records rung-3 rows | a health row does not become a defect row; nothing ranks the queue |
| **FIX** | nothing | the fix is my judgement in a chat, not a generated candidate |
| **VERIFY** | 72 lab tests, all on plumbing plus 3 outcomes | **no test fails when a primitive regresses**: `adam` could return to 0.083 and CI stays green |
| **RECORD** | measured numbers live in `TODO125.md` prose and in chat | the identity card and the constraint comment do not receive the number, so the next session re-measures it |

Two structural consequences:

1. **The repair loop has no memory.** `cascade_synapse` at 0.228 and
   `natural_gradient` timing out are known and unqueued. A fresh session reads
   a report and starts from scratch.
2. **The discovery loop does not exist.** The one finding that is not a
   coordinate — `geometry=attention` consistent on three tasks, I²=0.00 — was
   noticed by a human reading a pooled table. Nothing proposes the next
   interaction, and nothing turns a pattern into a pre-registered claim.

The reason I keep needing to be asked is therefore not effort; it is that
**FIND, VERIFY and RECORD are prose**. A rule that lives in a chat is a rule
that is rediscovered. Each row below becomes a command with an exit code.

## The four missing machine steps

### F1 — `comp sweep`: the unattended matrix

One command walks every primitive × every task × the seed floor, at each
task's `learning_floor`, and writes health rows. It resumes from the store, so
an interrupted sweep continues (the store already skips measured cells).

```bash
uv run comp sweep --tasks digits,copy_task,breast_cancer --seeds 5
```

- Writes `results/lab/health.json`: one row per `(axis, primitive, task)`.
- Refuses to start if the pilot price for the run's epoch count is missing
  (the watchdog is priced from a measurement, never guessed).
- **Lock**: `test_a_sweep_resumes_from_the_store` — a second invocation
  measures zero cells.

### F2 — `comp queue`: the ranked work list

Reads `health.json` + the defect table and prints what to fix, ordered by
**leverage**: how many cells a fix unblocks. A primitive broken on 3 tasks
outranks one broken on 1; a defect that blocks a whole axis outranks a single
primitive.

```bash
uv run comp queue            # the ranked list
uv run comp queue --json     # the same rows, for a script
```

Each row carries the three things a defect needs (`defects.Defect`): mechanism,
probe command, and the test that must exist. A health row that is `below_bar`
on every task becomes an **open defect automatically** — the flywheel's FIND
step, with no human in it.

- **Lock**: `test_a_broken_primitive_becomes_an_open_defect`.

### F3 — `comp health --check`: the regression gate

A committed baseline (`configs/lab/health_baseline.json`) records every
primitive's measured value and the box that produced it. `--check` fails when a
primitive that was healthy is no longer, naming the box, the old value and the
new one.

```bash
uv run comp health --check   # exit 1 on a regression, naming it
```

This is the row that makes "will it stay fixed?" answerable. Today the answer
is no: nothing compares to a baseline, so a fix is only as durable as the next
author's memory.

- **Lock**: `test_a_regressed_primitive_fails_the_check`.
- Baseline refresh is explicit (`--write-baseline`) and its diff is reviewed:
  a baseline updated inside the same commit as the fix is not a gate.

### F4 — `comp record`: the number goes where the mechanism lives

Generates the docstring/constraint line the methodology asks for, from the
measured row, and prints the exact patch site:

```
GradientCredit.deviations_from_literature +=
  "biases frozen at init cost 4 pp at 20 epochs (digits, 2026-12-07: 0.9222 vs 0.9639)"
```

- **Lock**: `test_a_recorded_number_cites_a_stored_row` — a recorded sentence
  must name a `(task, box, seed)` the store holds. A number with no row is a
  claim, and a claim with no row is what D3 was.

## The discovery loop (distinct from the repair loop)

Repair keeps the instrument honest. Discovery is a different loop, and it needs
two steps the lab does not have:

### G1 — `comp propose`: the next interaction, pre-registered

Reads the patterns table + the health matrix and proposes the highest-value
**two-axis** move: an interaction whose single-axis effects are already
measured and whose pooled direction is not saturated. It writes a
`registration.Registration` (margin from `stats.margin_for`, `n_max` = 5, arms
named) and refuses to propose from a task whose control is not clean.

```bash
uv run comp propose --tasks digits,copy_task,breast_cancer --top 3
```

The rule that makes a proposal a discovery rather than a fishing trip: **the
interaction must be pre-registered before its seeds**, and it must be
replicated on a second task family. A proposal that cannot name both is not
written.

### G2 — the replication gate

A claim from one task is a coordinate on that task. `comp claim` already
refuses an unclean control; it must also record whether the same registration
was run on a second task, and the report must read `replicated` /
`single-task`. The atlas entry is the replicated pair.

## Definition of done (the flywheel turns)

A fresh session, with no context, runs three commands and gets a plan:

```bash
uv run comp sweep --tasks digits,copy_task      # fills health.json
uv run comp queue                               # ranked, with probes and locks
uv run comp propose --top 3                     # registrations, ready to claim
```

and `uv run comp health --check` fails if any of it regressed. No human names
the defect; the defect names itself, carries its probe, and its fix is gated.

## Architectural state (measured 2026-12-07, after the lab landed)

The question this section answers: is the lab's shape right, and what should be
deleted before it grows?

| finding | evidence | consequence |
|---|---|---|
| **`computronium-lab` is a declared dependency whose every module is unimportable** | `import computronium_lab.synthesis` → `ModuleNotFoundError: computronium.experiment.execution.evaluate` (archived in TODO124); all 7 modules fail | a fresh session reads `pyproject.toml` and believes there are two labs; there is one working lab and 3,208 lines of dead weight |
| **the lock that guards it cannot fail** | `tests/property/test_lab_boundary_lock.py` passes 3/3 **while the package is unimportable**: it parses ASTs and never imports | a gate with no falsifier. Same defect class as D1–D7: the check was never run against reality |
| **its `synthesis` engine is the only existing "propose"** | `synthesis/predictor.py`: depth-matched viability model, decision tree + calibrated logistic, CV 0.892 over `data/icu_measurements.csv` | the discovery step TODO126 G1 asks for exists as **unreachable** code over a **static** corpus, not the store |
| **its `catalog.py` is a second source of truth** | a hand-kept mechanism table with Pareto metadata, 595 lines, beside `AXES_REGISTRIES` | the exact defect `AGENTS.md` forbids: a second table re-deriving what the registry declares |
| our lab is 4,687 lines; the dead one 3,208 | `wc -l` | the lab grew 2.6× past TODO124's 1,807-line budget while a dead lab sat beside it |

**Verdict: the lab's design is right; its perimeter is not.** Box / cell /
pool / store / report is measured and should stay. The architectural work is
**deletion and falsification**, not restructuring:

### A1 — a lock that imports every declared package

```bash
uv run pytest tests/property/test_declared_packages_import.py
```

Every workspace package in `pyproject.toml` must import. This one test would
have caught the dead dependency on the day its module was archived, and it is
the same rule as "a gate is a predicate the repository evaluates".

### A2 — retire `computronium-lab`, or revive it deliberately

Recommendation: **retire**. It cannot run, its catalog duplicates the
registry, and its predictor reads a frozen CSV. Port only the idea: a
viability model fitted over `store.results()` (the measured rows) is the G1
proposal engine, and it must be fitted on data the lab itself produced.

- Delete `packages/computronium-lab`, the workspace entry, the `scikit-learn`
  hard dependency, and `test_lab_boundary_lock.py`.
- Keep `data/icu_measurements.csv` if the predictor is ported; the port names
  it as a historical corpus, not a live input.

### A3 — take the pebble lesson literally in `patterns.py`

`pool()` hand-rolls inverse-variance pooling, Cochran's Q and I². That is a
solved problem: `statsmodels.stats.meta_analysis.combine_effects` is the
reference implementation, exactly as `pebble` was for the process pool.

- Add `statsmodels`, implement `pool()` as a thin adapter, and **verify it
  against the hand-rolled version on the stored rows** before deleting the
  latter (the falsifier, not the trust).
- Lock: `test_the_pooled_effect_matches_the_reference_implementation`.

### A4 — the store decision (surface, do not decide alone)

`store.py` is hand-rolled SQLite; `duckdb` is already a dependency and the old
layer used it for analytical queries over the corpus. The atlas is an
analytical workload (group by axis × task × seed, pool, rank). Two options:
keep SQLite for the append-only cell log and export to DuckDB for analysis, or
move the store. **Do not change this before F1–F4 land**: the flywheel needs a
store that is already proven, and the store is the one component with no
measured defect.

## Ordered work

1. **A1** — the import lock. Cheapest, and it is the guard for everything else.
2. **F1 `comp sweep`** — the matrix, resumable, priced. *Unblocks everything
   else: the queue has no input without it.*
3. **F2 `comp queue`** — health rows → ranked open defects.
4. **F3 `comp health --check` + baseline** — the regression gate.
5. **A2** — retire the dead lab (do it before the sweep, so the census counts
   one lab).
6. **Sweep the remaining four axes** on digits (`plasticity`, `credit`,
   `geometry`, `dynamics`) — the 73-primitive census, then repeat on
   `copy_task` for the cross-task column.
7. **The two known broken rules**: `cascade_synapse` (ladder its own knobs
   `cascade_up`/`cascade_down`/`cascade_levels`, not only the step) and
   `natural_gradient` (profile one cell; a 240 s timeout is a cost defect).
8. **A3** — the reference implementation for the pooling.
9. **F4 `comp record`** — the number into the identity card.
10. **G1 `comp propose`** — the interaction generator, with the
    pre-registration rule, fitted over the store (A2's port).
11. **G2 the replication gate** — `comp claim` records the second task.
12. **Then** the attention claim: consistent on three tasks, I²=0.00. Claim the
    *interaction* (`attention × substrate`), not attention alone.
13. **A4** — the store decision, after F1–F4.

## What I got wrong, so it is not repeated

- I built instruments per defect instead of one sweep that finds them all. D1–D7
  are seven instances of "a primitive does not train"; one matrix would have
  listed all seven on the first run.
- I trusted declarations. `train_biases=False` was "locked", the kernel's
  one-step parity "passed", a step size "carried". Each was a claim, and a
  claim needs a row.
- I optimised three primitives while five axes were unswept. The scope is 73
  primitives; the instrument must cover it, not my attention.

## Do not

- Do not refresh the baseline in the same commit as a fix.
- Do not propose an interaction from a task whose control is unclean, or from a
  saturated control (`xor` at 1.0000).
- Do not record a number without the row that produced it.
- Do not call a primitive broken from its declared default: ladder its own
  range first (D7).
