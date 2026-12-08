# TODO128 — Simplification: one fact, one place

**The single source of truth for simplification.** It continues `TODO127`
(whose measurements and queue stay valid); it is a plan of *deletion and
derivation*, not of new instruments. Its subject is not the ontology — the
six axes are the science — but the lab's foundation: the places where one
fact is written down twice.

## Why (measured, not felt)

Every defect closed in `TODO127` was the same defect:

| # | the duplicated fact | its symptom |
|---|---|---|
| D18 | a knob's range, in a lab table *and* in `hyperparameters()` | 40 cells measured the box they started at |
| I2 | the axis's declaration, unioned twice | a split that could never fire |
| D20/I4 | the matrix's rows, from a slice *and* from the store | a run shrank another run's matrix |
| I15 | the reference control, in one shared file | a tuned control silently lost |
| I17 | an artifact's path, from the report *and* from the store | a 3-row probe overwrote a 205-row matrix |
| 2f | a verdict's cause, from a message *and* from a type | a typo read as "the ontology refuses this box" |

Six instances, one class: **a fact written twice drifts, and the drift
reads as a verdict.** A rewrite would reproduce the class, because the class
is architectural — it lives in the *addresses* and *tables*, not in the
maths. The repair is derivation: one home per fact, and a lock that fails
when a second home appears.

The measured size of that drift:

```text
777 rows   "primitive.*" transcribed in primitives/registry.py
3207 lines experiment/schema/seed_registries.py — the same specs, transcribed
 84        @classmethod factories, each declaring its accepted names
  7        hyperparameters() definitions, 18 axis constants
 45        CLI flags declared for every subcommand, whether it reads them
 8         Path("results/...") literals outside the config
625        ruff: ignore comments (sanctioned debt, unmeasured as a class)
 18        modules with no importer
```

The 777 rows are the one that matters: they are the *same* 777 facts that
`AXES_REGISTRIES`, the primitive modules and the factories each hold. That
is why legality kept drifting: three homes, one fact.

## The plan's four principles

1. **One fact, one place.** A fact is derived from its owner or deleted; it
   is never transcribed. A second home is a defect, not a fallback.
2. **Address by owner.** Every artifact, path and row is named by the store
   or run that owns it. No artifact has a global default path.
3. **No capability lost means a lock proves it.** A simplification lands
   only with a lock that failed *before* the deletion, comparing the old
   answer to the derived one on every row, axis and task.
4. **A fix that adds a second copy is not a fix.** When a defect's cause is
   a duplicate, the repair deletes one copy. A new table, constant, path or
   registry entry is a defect by construction.

## The capability freeze (how "no capability lost" is checked)

Before any deletion, generate and commit `configs/lab/capability.json` —
derived, never hand-written:

| key | what it freezes |
|---|---|
| axes | six axes, their registered primitives, each one's `accepted_params` |
| configs | every factory classmethod's name and keyword signature |
| knobs | each axis's declared knob, range and scale, from `hyperparameters()` |
| tasks | each task's ruler, bar, learning floor, input shape |
| surface | the `comp` commands and the flags each one actually reads |

Every simplification round compares the regenerated file to the committed one.
A difference is either an intended, named change in the round's page, or a
capability regression — and then the round stops.

**The equivalence lock** (per round, planted): regenerate from the *old* code,
commit the output as the fixture, then swap the implementation and assert
the new one reproduces it row for row. The deletion happens only after that
lock passes with the old code gone.

## Ordered rounds

Each round is one batch under `TODO127`'s rules (plan before spend, ≤ 90 min,
two commits, one page). Rounds are ordered by *leverage per risk*: the
biggest duplication first, the acceleration layer last.

### S1 — the census (no code change)

Generate `results/simplify/census.md` from the source: every fact with more
than one home, each site cited, each proposed single source, each owner.

- Done when: every entry in the table above is located and named, plus the
  duplicate `hyperparameters()` readers, the 18 axis constants, the 8 literal
  paths, and the 18 orphan modules (with their import count).
- **Not** a fix round: the census writes no code, so it cannot regress one.

### S2 — the registries are derived

Delete the 777-row `primitives/registry.py` transcript and the 3207-line
`seed_registries.py` table; discover primitives from the module tree and
each spec from the class that owns it (`accepted_params` from the config
classmethod's own signature, availability from its own `hyperparameters()`
predicate).

- Lock: the derived table equals the transcript on **every** row (777) before
  the transcript is deleted; the capability freeze is byte-identical.
- Done when: no module-level table of primitive names remains, and the
  capability freeze is unchanged.
- This is the round that makes legality have one home.

### S3 — legality has one evaluator

Collapse `SystemConfig.validate`, the legality DSL's engines and the
constraint registry onto one evaluator over declared constraints; keep
`StructuralVoidError` as the one refusal type.

- Lock: a planted divergence between any two homes fails; every existing
  pairing in the capability freeze resolves the same verdict.
- Done when: one function answers "may this coordinate compose", and `grep`
  finds no second `_INCOMPATIBILITY` table.

### S4 — artifacts are addressed by their owner

Finish I17's rule everywhere: matrix, reference, pilot, report, patterns,
round pages and jobs all derive from the store (or run) that owns them;
`--pilot`/`--report` remain explicit overrides only.

- Lock: `test_an_artifact_belongs_to_its_store` extended to every artifact,
  with a plant per artifact; a scratch store's run writes nothing outside
  its own directory.
- Done when: no `Path("results/...")` literal exists outside
  `config.py`, and the scan fails on a planted literal.
- Also closes **I15**: references are per store, derived from its own rows.

### S5 — one command, one verb

Every `comp` subcommand declares the flags it reads (45 shared flags become
per-command declarations), `--json` everywhere, and no flag that a command
ignores. The shared parser is the reason every command accepted `--seeds`,
`--trials` and `--class` whether or not it read them.

- Lock: a table test asserting each command's accepted flags equals its
  declared argparse actions; a planted extra flag fails.
- Done when: `comp <cmd> --help` lists only what the command reads.

### S6 — statistics has one implementation

Adopt `statsmodels.combine_effects` (I12), verify it against the stored
rows of the hand-rolled pooling, then delete the hand-rolled version; the
report reads one function.

- Lock: the pooled numbers on the stored rows are identical before deletion,
  to the last digit, or the difference is recorded as a defect first.
- Done when: one pooling function exists and `hybrid_update` /
  `memory_frontier` compute nothing twice.

### S7 — instrument hygiene (the "doctor")

One command, `comp lab doctor`, answers *"can this environment produce
auditable rows?"* before any spend:

```text
baseline exists and is older than the fixes that touch it
every artifact path is owned by the store (S4)
the pilot prices the boxes in the plan (no fallback watchdogs silently)
the store's matrix matches its rows (no slice shrank it)
references are per store, and no reference was lost (I15)
registry == capability freeze (S2), legality == one evaluator (S3)
peak memory and worker count fit the box (I10), GPU free before a wide round
```

- Done when: a fresh directory fails doctor for each missing precondition,
  with the reason named, and a prepared directory passes.
- This is the direct answer to "reliably run experiments": a run refuses to
  spend when its rows would be unauditable, instead of discovering that
  afterwards.

### S8 — the acceleration layer, last

`acceleration/` is 16952 LOC, the largest area, and it is *capability* (speed),
not duplication: a Triton kernel and its torch fallback are two
implementations of one law, and that pair is legitimate. The round is limited
to what the census proves is a transcript:

- drop kernels whose fallback is never reached *and* whose measured speedup is
  under a stated bar (measured per kernel, not assumed);
- one dispatch table, derived (no per-backend hand-written branch lists);
- no kernel added without a measured speedup row and a parity lock.

- Done when: each retained kernel has a parity lock and a measured speedup
  row; each deleted kernel has the row that showed it earned nothing.

## What this plan refuses to simplify (and why)

| kept | because removing it changed a verdict |
|---|---|
| six axes and their legality | illegal-vs-broken is a real distinction: 10 of 15 `error` rows were refusals (D17) |
| per-task reference control | a shared control read `attention × substrate` as task-dependent (+0.0961, I²=0.86) where its own control pools consistent (+0.0395, I²=0.00) |
| preregistration before seeds | a post-hoc margin claimed; the gate exists because a claim was made |
| five paired seeds + CI + p | a two-seed contrast claimed in `TODO124` |
| planted locks (25 AST scans, 384 test files) | they are the *safety net* of every deletion above; a lock that cannot fail is not a lock |
| the pilot per box | a cap priced from the control's price killed healthy cells (D4) |
| the six-axis atlas itself | it is the deliverable |

The order matters: **locks first, deletion second.** Every round above
deletes only what its lock can prove equal, and adds no new instrument
except S7's doctor — which replaces a class of accidental discovery with a
named refusal.

## Bans (the defects this plan exists to prevent)

- Do not add a second table, constant, path or registry entry for a fact that
  already has a home: delete the older home or derive it.
- Do not copy `results/lab/...` into a module: an artifact's path comes from
  its owner.
- Do not hand-write a registry row, a capability list or a flag list: derive
  it, or freeze it in `capability.json`.
- Do not land a simplification without its equivalence lock failing first.
- Do not delete a module without its import count and its row.
- Do not "fix" a duplicate by making the two copies agree in a test: two
  homes agreeing today drift tomorrow.
- Do not simplify the measurement rules to make a number look better; that is
  the one simplification that loses capability.

## Definition of done

```text
uv run comp lab doctor            # READY on a fresh clone after `comp preflight`
uv run comp sweep --tasks digits,copy_task,breast_cancer --workers 1
                                  # 0 instrument-contaminated rows
uv run pytest tests/property tests/unit/lab   # green, locks unchanged
uv run python scripts/simplify/capability.py --check
                                  # capability freeze byte-identical
```

and a fresh session runs one experiment end to end — plan, run, close, page —
without a `fix:` commit in the round unless a measurement produced it.

**The measure of success is not fewer lines.** It is the ratio of rounds that
spend on measurement to rounds that repair an instrument. The repair rounds
exist because a fact had two homes; this plan deletes the second home, one
class at a time, each proven by the lock that failed before it.
