# TODO128 — Simplification: make one experiment path reliable

> **Next phase: `TODO130.md`.** The HPO-driven self-repair loop starts
> from the experiment engine: every declared knob, the coverage schedule,
> a reference per task, the campaign supervisor, the first campaign and
> its first repair. The remaining rounds below are the defect supply, run
> inside that loop — not as a separate lane.

**The single source of truth for simplification.** It continues `TODO127`
(whose measurements and queue stay valid). It is a plan of **deletion,
derivation and one hard boundary** — not of new instruments. It breaks the
design where breaking it buys reliability. No backwards compatibility is kept:
old flags, old tables, old aliases and old artifact paths are deleted, not
deprecated.

Its subject is not the ontology — the six axes are the science. Its subject
is what stands between a session and a page.

## The two numbers this plan exists to move

```text
today    a 3-task sweep produced 205 rows, of which 37 of 43 `error` rows
         were GPU-memory failures read as broken primitives; the usable
         verdicts were 8 genuine differences out of 22
target   a 3-task sweep produces 0 instrument-classified rows, and every
         row it keeps is a verdict about a primitive
```

If a round does not move that first line, it is not this plan's work.

## Why the foundation fails (measured, not felt)

Every defect closed in `TODO127` was one defect: **a fact with two homes.**

| # | the duplicated fact | its symptom |
|---|---|---|
| D18 | a knob's range, in a lab table and in `hyperparameters()` | 40 cells measured the box they started at |
| I2 | the axis's declaration, unioned twice | a split that could never fire |
| D20/I4 | the matrix rows, from a slice and from the store | a run shrank another run's matrix |
| I15 | the reference control, in one shared file | a tuned control silently lost |
| I17 | an artifact's path, from report and from store | a 3-row probe overwrote a 205-row matrix |
| 2f | a verdict's cause, from a message and from a type | a typo read as a design refusal |

The size of that duplication, measured:

```text
 777   rows  "primitive.*" transcribed in primitives/registry.py
3207   lines experiment/schema/seed_registries.py — the same specs, again
  84   @classmethod factories, each declaring its accepted names
  45   CLI flags declared for every subcommand, read or not
   8   Path("results/...") literals outside the config
  18   modules with no importer
 625   ruff: ignore comments (sanctioned debt, unmeasured as a class)
```

And the boundary that makes deletion safe to argue, measured from the import
graph at `computronium.lab` + the kernel + the ontology:

```text
 204 of 584 modules are the experiment path's closure
 380 modules (81,870 LOC) are never imported by that closure — not one
  6.1 s  of import is paid by every single cell (median startup, all tasks)
```

So: experiments use 35% of the code, and the other 65% is not on the path.
The 6.1 s import is paid ~68 boxes × 5 points per task — about 35 minutes of
pure import per task matrix, on one core, before any measurement.

## Five principles

1. **One fact, one place.** Derive it or delete it; never transcribe it.
2. **Address by owner.** An artifact, a path, a row and a reference are named
   by the store or run that owns them. No global default path, ever.
3. **A capability is derived from the class that implements it** — legality,
   accepted names, knob ranges — not written down again.
4. **No loss without a lock.** A simplification lands only with a lock that
   failed *before* the deletion, comparing the old answer to the derived one
   over every row, axis and task.
5. **A repair that adds a second copy is not a repair.** When the cause is a
   duplicate, the fix deletes one copy. A new table, constant, path or
   registry entry is a defect by construction.

## The capability freeze

Commit `configs/lab/capability.json`, generated, never hand-written: the six
axes and each registered primitive, each primitive's `accepted_params`, every
factory's keyword signature, each axis's declared knob (range, scale), each
task's ruler, bar and learning floor, and the flags **each** `comp` command
actually reads. Every round regenerates it. A diff is either a named,
intended change in that round's page, or a capability regression — and the
round stops. **Landed 2026-12-08 (B3)**: `lab/capability.py` builds it,
`scripts/simplify/capability.py --check` verifies it byte-for-byte, and
`comp doctor` refuses a stale freeze.

## Ordered rounds (by what makes an experiment unauditable)

Each round is one batch under `TODO127`'s rules (plan before spend, ≤ 90 min,
two commits, one page). `refactor:` commits run beside the queue; they never
displace a Class I/II batch. **One round is in flight**: a round that is
landed but not verified blocks a new plan, and a second session works in its
own worktree (W2).

### R0 — instrument failures become a type (the one that unblocks everything) — in place

Today a GPU-memory failure, an OOM, or a kill under load is recorded as
`status=error, cause=runtime_error` and read as a broken primitive. Give it a
cause of its own and make the health matrix read it as an instrument row:

```text
cell.run_cell        classify CUBLAS/OOM/kill-under-load as cause="instrument"
health/triage        kind="instrument": never work, never a defect, never a bar
pool                 a lost worker under load is "instrument", not "crash"
lab doctor           refuse to start a lane whose measured memory cannot fit
```

- **Lock**: a planted `CUBLAS_STATUS_ALLOC_FAILED` row reads `instrument`,
  is not work, and opens no defect; a genuine `RuntimeError` stays `error`.
- **Also relied on**: `pilot.Price` already carries `measured`/fallback; the
  doctor refuses to price a lane it cannot fit (`I10`).
- **Landed**: `FailureCause.INSTRUMENT`, named once by
  `lab/instrument.py` from a device message or a torch/`MemoryError` type;
  `run_cell` writes it, the pool writes it for a worker killed by SIGKILL or
  SIGTERM, `health` and `triage` read it as `instrument`, and the queue does
  not count it as a measurement. The lock is
  `tests/unit/lab/test_an_instrument_failure_is_not_a_defect.py`: a
  CUBLAS row is not work and opens no defect, a genuine `RuntimeError`
  stays `error`, and a worker lost on its own signal stays `crash`.
  `tests/unit/lab/test_a_settle_past_its_tolerance_times_out.py` moved its
  D21 row from `crash` to `instrument`.
- Done when: the next 3-task sweep reports **0** CUBLAS/OOM rows as `error`,
  and today's 205-row matrix keeps its 8 genuine differences and drops 14
  contaminated ones at re-read.
- **Sweep landed 2026-12-08 (B6)**: `comp sweep --tasks
  digits,copy_task,breast_cancer --workers 1` into
  `results/lab/sweep128.sqlite3` — 1,294 cells; `status --json` prints
  `instrument: 0`, `verdict: 201`, ratio **`0:201`** (kinds: healthy 49,
  below_bar 12, illegal 13, error 127, crash 0, timeout 0, instrument 0).
  The plan's first number is met: zero instrument rows, and digits'
  95 errors are genuine verdicts (illegal pairings plus a real
  GradientCredit defect — no gradient reaches target indices). **Named
  defect, owed**: at copy_task's 51st cell a genuine CUDA device-side
  assert poisoned the single worker's context (sticky error 710); the
  following 825 cells (copy_task tail, all 442 breast_cancer rows) are
  instant fallout — `epochs=0`, `walltime_s=0`, `cause=None`, 0 `ok`
  after the assert — so those two columns are unattributed, not
  verdicts. The pool discards a broken worker but not a CUDA-poisoned
  one, and `run_cell` does not name an `AcceleratorError` assert;
  respawn-on-CUDA-error plus cause naming is the follow-up round, and
  the trigger cell's assert is a defect to name there. **Closed
  2026-12-09 (`3e66188b`)**: the pool schedules one worker-width at a
  time and discards the pool when a result names a CUDA-context fault
  (`instrument.is_cuda_context_error`); `cause_of` names the halves
  separately (sticky context = instrument, device-side assert =
  `runtime_error`); health's legacy re-read now covers uncaused rows,
  so sweep128 rereads at `123:78` instead of the false `0:201`. The
  repeat sweep (`sweep128b`, 1,270 cells) lands at **`1:200`** —
  healthy 114, below_bar 38, illegal 36, error 12, instrument 1 — with
  both previously poisoned tasks readable (copy_task 315 ok,
  breast_cancer 314 ok). The lane holds: 10 assert cells total (5 per
  task; each box's first seed `runtime_error`, its remaining seeds
  surfacing the assert async with sticky text and reading
  instrument), and 584 `ok` cells land after the first assert where
  sweep128 landed none. The single instrument coordinate is an
  asserting box's sticky-surfaced seed, named here rather than
  hidden: a trigger whose assert only surfaces at a later sync reads
  instrument by its text, and separating it from fallout needs the
  box's own seed-1 row, which the matrix already keeps apart.
- **Still owed (re-read half, landed at B5-remainder)**: the 205-row store is no longer in the tree
  (superseded by `sweep126`, 1,302 rows), and on that store the legacy
  contamination is measured — 381 stored errors decompose into 238
  `illegal`, 68 `runtime_error` and 75 uncaused, of which **8 carry CUBLAS
  text** (`CUBLAS_STATUS_ALLOC_FAILED`/`NOT_INITIALIZED`). `health._kind`
  now re-derives the instrument from the stored error text for
  `runtime_error` rows (one home: `instrument.is_instrument_text`, shared
  with `cause_of`); the 8 re-read as instrument coordinates, genuine
  runtime errors stay `error`. Lock:
  `test_an_instrument_failure_is_not_a_defect.py::test_a_legacy_runtime_error_row_rereads_as_instrument`.
  `lab doctor` is R1, so an instrument row probes `comp pilot --workers 1`
  today.

### R0b — the witness: the ratio is a query (one batch with R0c) — landed

No round can close until its number is printed. The store holds the rows; the
ratio is derived from them, never counted by hand:

```text
status --json    rows by kind (through health.matrix), and instrument : verdict
round --close    refuses a batch whose rows hold no verdict
```

- **Lock**: a stored 37 instrument rows and 8 verdict rows print `37:8`,
  equal to a hand count on the same rows; a close on a batch whose rows are
  all instrument is refused by name; a store with no instrument row prints
  `0:n`.
- Done when: `comp status --json | jq .kinds` prints every kind and the
  ratio, and `round --close` cites it.
- **Landed**: `health.kind_counts` (every kind, zero-filled, derived from
  `HealthKind`) and `health.instrument_ratio` — instrument rows against
  every non-instrument row, which is a verdict row because it says
  something about the primitive or its design. `status --json` prints
  `census`, `kinds`, `instrument`, `verdict` and `ratio`, all through
  `health.matrix`. `close_page` raises `RoundRefusalError` naming the
  ratio when the verdict side is empty; `round --close` prints `REFUSED`,
  exits 2 and writes no page; a close with verdicts cites
  `instrument : verdict` on its page. The lock is
  `tests/unit/lab/test_the_instrument_ratio_is_a_query.py`: 37 planted
  instrument rows and 8 verdict rows in a real store print `37:8`, equal
  to the hand count; an all-instrument close is refused by name (`2:0`)
  with the declared `round.md` untouched; a no-instrument store prints
  `0:n` and an empty one `0:0`.

### R0c — the debt is adopted with its number (same batch as R0b)

`test_lint_count_ratchet.py` fails at 4129 repo-wide findings against a
`BASELINE` of 0, and 44 property tests fail before this plan's first round.
A baseline of zero is a claim that the tree is cleaner than it is. Adopt the
measured numbers, then ratchet down:

- **Lock**: `BASELINE` equals the measured count and `RUFF_VERSION` the
  toolchain's, so the gate fails on 4130 and passes on 4129; the property
  set is recorded as a measured count that may not grow.
- Done when: the ratchet is green at the adopted number, and no done-when in
  this plan cites a suite state that was never true.
- **Landed**: `BASELINE = 4129`, measured 2026-12-08 with ruff unchanged at
  0.17.5 (`RUFF_VERSION` already matched the toolchain, so no version
  re-baseline was owed). The ratchet is green at 4129, fails on 4130
  (`measured <= BASELINE`), and `test_the_baseline_is_not_stale` keeps it
  within 10 of reality. **Superseded at B5**: `BASELINE` re-based
  4129 → 62 when `archive/` left the lint population (R6); the gate now
  fails on 63. Property set measured at `bccff27e` before B1's
  edits: **43 failed, 2199 passed, 7 skipped** (the lint ratchet among the
  43; 30 are `test_dashboard_keys_lock.py`). Adopted ceiling: **42 failed**,
  may not grow. Not re-run at B1 close per the test discipline above; the
  re-measure rides B6 / the round close.

### R1 — `comp doctor`, and one hard boundary — landed

`comp doctor` answers one question before any spend: *can this environment
produce auditable rows?* — baseline older than its fixes, artifacts owned by
their store, pilots priced (no silent fallbacks), matrix equal to its rows,
references per store, registry equal to the capability freeze, memory fits.

And the boundary is made executable: an import lock asserts that
`computronium.lab`'s closure imports only the 204-module core. The 380 modules
outside are **not experiment surface**; nothing in `comp` may import them.

- **Lock**: a planted import of `computronium.algorithms` from the lab fails;
  `comp doctor` fails by name for a missing baseline, a foreign artifact
  path, a stale matrix and an unpriced box.
- Done when: a fresh clone runs `comp preflight && comp doctor` and reads
  READY, or a named refusal with the reason.
- **Landed**: `comp doctor` (`lab/doctor.py:check`; `comp` is the lab's flat
  dispatch, so the plan's `lab` infix is corrected here, W1). Named refusals,
  no cell spent, nothing created: baseline missing or carrying an
  instrument-classified error row (`INSTRUMENT_TOKENS` is the one home —
  a baseline older than its fixes), matrix on disk unequal to
  `health.matrix(store)`, a stored box unpriced or fallback-priced in the
  pilot, a named report/pilot not beside the store, the store's reference
  unreadable, a requested `cuda` device absent, and the source boundary —
  `source_refusals` refuses any `results/` literal outside `config.py` and
  any `computronium.<top>` import outside `CORE_TOPS` (census of today's
  lab imports: core, experiment, lab, ontology, validation; the planted
  `computronium.algorithms` import fails by name). A missing store or
  artifact is not a refusal, so a fresh clone reads READY. The
  registry-vs-freeze check joins this one list in B3, when the freeze
  exists. The lock is `tests/unit/lab/test_the_doctor_refuses_by_name.py`.

### R2 — registries are derived, not transcribed — partially landed

Delete the 777-row `primitives/registry.py` transcript and the 3207-line
`seed_registries.py`; discover primitives from the module tree and each spec
from the class that owns it (`accepted_params` from the factory's own
signature; availability from its own `hyperparameters()` predicate).

- **Lock**: the derived table equals the transcript on all 777 rows before the
  transcript is deleted; the capability freeze is byte-identical after.
- Done when: no module-level table of primitive names exists, and legality has
  one home left to consolidate (R3).
- **Partially landed 2026-12-08**: the capability freeze exists and both
  derivations answer to it. The derived factory map equals
  `_CONFIG_FACTORIES` on all 75 registry ids by resolved identity (plus the
  transcript's one alias row, `photonic -> optical`); the derived ontology
  map equals `_ONTOLOGY_CLASSES` on the discovered axes (dynamics,
  geometry, update — via `ImplementationRegistry`), and that derivation
  caught `tile_mesh` naming the `TileBlockGeometry` protocol instead of
  the built `TileGeometry`: transcript corrected. The health kind is
  declared once (`health.KINDS`: work, measured, mark, rank, verdict word,
  legend, mechanism); matrix, queue (incl. its `MECHANISM` sentences) and
  render derive from it. Locks:
  `tests/unit/lab/test_the_capability_freeze_is_current.py`,
  `test_health.py::test_each_kind_is_declared_once_with_its_flags`.
- **Landed 2026-12-08 (`062510a1`)**: the kernel rung table is derived,
  not transcribed — `_kernel_entrypoint` reads `primitives.kernels`'
  public functions (its docstring already declared them the ten rungs);
  `kernels.py` dropped its top-level `REGISTRY` import (`_step` imports
  it lazily), which makes the derivation acyclic. The freeze did not
  move. `_COMPATIBLE_GEOMETRIES`, `_COMPATIBLE_DYNAMICS` and
  `_REQUIRES_READOUT_ERROR` (1,155 lines) are **deleted** with their
  `PrimitiveSpec` fields: census showed their only reader was the
  freeze itself (`capability.py`), and their values are not
  `SystemConfig.validate`'s verdicts (32/76 geometries match, 0/76
  dynamics) — a second legality home. The freeze pairings are now the
  one legality record; the regenerated freeze diff is exactly 225
  removals (3 keys × 75 primitives), kernel fields byte-identical.
- **Owed, with census**: `primitives/registry.py`'s prose dicts
  (summaries, invariants, capability cards, task families, kernel
  status reasons) stay — they are the one home for prose that classes
  do not carry, and they have live readers outside the freeze
  (`acceleration/registry.py` copies summary/invariants/task_families/
  capability_card/kernel_status_reason into `ImplementationSpec`;
  `primitives/cases.py` and `validation/preregistration.py` read task
  families). Deleting them means moving prose onto 75 classes or
  deleting the fields their readers use — a product decision, not a
  derivation. The credit/substrate/plasticity ontology maps likewise
  stay measured: substrate's `_SUBSTRATE_CLASSES` (9 rows) omits the
  existing `ComplexSubstrate`/`QuantizedSubstrate` classes, so
  discovery would change capability, not just derive it; credit and
  plasticity have no registry map to derive from. `seed_registries.py`
  stays for the same reason in part: its axis seeding is half-derived
  from `hyperparameters()`, but stages, policies, capabilities,
  objectives and priors have no deriving class (116 seed consumers);
  its constraints are R3's subject.
- **Also**: one health kind is declared once with its `work` flag, mark, rank
  and verdict, and the matrix, triage, queue and report derive from it. R0
  needed seven edits for one kind (`HealthKind`, `is_work`, rank, legend,
  mark, verdict, the `Triage` literal, `queue.measured`, the pool's signal
  set) — the duplicate this plan deletes, one level down.

### R3 — legality has one evaluator — partially landed

Collapse `SystemConfig.validate`, the legality DSL's engines and the constraint
registry onto one evaluator over declared constraints, with
`StructuralVoidError` as the one refusal type.

- **Lock**: two homes disagreeing on one pairing fails; every pairing in the
  capability freeze answers the same verdict before and after.
- Done when: one function answers "may this coordinate compose", and no
  `_INCOMPATIBILITY` table remains.
- **Partially landed 2026-12-08**: every two-axis pairing's verdict is
  probed through `SystemConfig.validate` into the freeze — 2284 pairings,
  1616 ok / 668 illegal / 0 errors, measured 2026-12-08 — and the freeze
  lock fails if any verdict moves.
- **Owed, with census**: the collapse itself. `SystemConfig.validate`
  (~30 named rules over the `ontology/system.py` frozensets, numeric
  checks included) is the cell path's evaluator; the legality DSL and
  `CONSTRAINTS_REGISTRY`, seeded from the same constants, evaluate the
  search space and availability predicates over params. Overlapping scope,
  different inputs: one evaluator means deriving one home from the other
  and deleting the seeded copy, with the freeze pairings as the lock.
  Census 2026-12-08: 31 `_validate_*` helpers over 17 frozensets in
  `ontology/system.py`; 42 DSL `ConstraintSpec`s in `seed_registries.py`
  importing those same constants (one-way seeding, no cycle — `system.py`
  names `seed_registries` only in a comment). Consumers split: the cell
  path reads `validate`, `experiment/legality/engine.py` and
  `experiment/kernel/search_space.py` read the DSL. The freeze's 2,284
  pairings lock only the `validate` side; a DSL-side probe (same pairings
  plus the task/param axes only the DSL sees) is owed before either home
  is deleted. **Counted 2026-12-09**: all 2,284 freeze pairings
  re-evaluated through the DSL's 29 structural void rules disagree
  with `validate` on **441 (19%)** — 145 `validate`-only illegal (every
  one in a credit-involving section: credit|update 54,
  geometry|credit 36, substrate|credit 24, plasticity|credit 21,
  dynamics|credit 10 — numeric/topology checks the structural DSL
  cannot see) and 296 DSL-only illegal (top rules:
  `readout_replacing_plasticity_gradient_credit` 86,
  `complex_substrate_real_compute` 56, `dynamics_plasticity_compatibility`
  51, `pc_alm_credit_dynamics` 49,
  `surrogate_credit_requires_routing_geometry` 49). Caveat: the probe
  is structural-only (void rules exclude param-reading predicates by
  design) at lab-default other axes, so the 441 is the structural
  disagreement, not the whole story.
- **The lock landed 2026-12-09 (`b35975b3`)**: `lab/legality_drift.py`
  is the one home for that measurement and
  `configs/lab/legality_drift.json` is its ratchet (441, both
  directions, per-section counts and a content hash, regenerated by
  `scripts/simplify/legality_drift.py --check`); a new disagreement
  fails `test_the_two_legality_homes_agree` by name, and a shrink
  re-baselines in the commit that landed it. `capability.build_config`
  is public so the probe and the census compose cells through one
  builder.
- **Why the collapse is a decision, not an edit (measured)**: 30 of the
  296 registry-only pairings (6 boxes) were actually run in the repeat
  sweep, and the two directions disagree in kind — `validate` holds
  numeric and topology checks a structural predicate cannot express,
  while the registry holds structural rules `validate` has no helper for
  (`dynamics_plasticity_compatibility`: instantaneous × fast weights;
  `complex_substrate_real_compute`). Deriving either from the other
  therefore changes a verdict both ways and re-classifies measured
  cells. The remaining work is the decision: make `validate` evaluate
  the registry's structural void rules (closing the 296 holes, whose
  verdicts move 296 freeze rows) and keep the numeric checks as the one
  home the registry cannot express — or the reverse.
- **Adjudicated by the sweep, 2026-12-09 (`a3c16b6d`)**:
  `scripts/probes/legality_drift_evidence.py` scores each declared void
  rule by its own outcomes — corroborated when the boxes it refuses ran
  and every cell failed, contradicted when they trained `ok`, untested
  when none ran. It reads the rules, not the census's disagreements, so a
  rule that leaves the census (both homes now refuse it) is still
  measured. Measured on `sweep128b`:

  ```text
    rule                                        boxes  rows  verdict
    readout_replacing_plasticity_gradient_credit     2    33  corroborated (error x33)
    surrogate_credit_requires_routing_geometry       1     9  corroborated (error x9)
    sequence_credit_requires_recurrent_geometry      3    27  corroborated (error x27)
    complex_substrate_real_compute                   1    21  contradicted (ok x21)
    pc_alm_credit_dynamics                           1     9  contradicted (ok x9)
    dynamics_plasticity_compatibility                1     9  contradicted (ok x9)
  ```

  Other corroborated rules the store exercised: `diffusion_dynamics_credit`
  24, `diffusion_dynamics_geometry` 24, `neuromorphic_substrate_dynamics`
  24, `pc_alm_dynamics` 24, `predictive_settling_credit` 48,
  `spike_integration_credit` 24, `thermodynamic_contrast_dynamics` 24.

  The first slice landed: `validate` evaluates the two corroborated
  rules over its own six declared names (derived from the registry, the
  refusal carrying the rule's name and description; the gate seeds the
  declared space first). Freeze diff exactly **135 ok → illegal**, no
  other pairing moved; drift re-baselined **441 → 306**. The three
  contradicted rules are deliberately not adopted: an `ok` row does not
  prove the primitive's contract held (a credit can silently degrade to
  autograd), so each is a semantics question for its own round — the
  evidence to collect is the credit's own activation, not its row's
  status.
- **Landed 2026-12-09 (the temporal-credit half, `e462a192`)**: the 145
  `validate`-only holes were not 145 facts — 144 were one rule.
  `sequence_credit_requires_recurrent_geometry` is now declared in the
  registry, its three credit names derived from `sequence_credit` (the
  credit class's own `requires_sequence` field, the same declaration the
  composer reads), and `validate` adopts it. The helper keeps only the
  numeric half the registry cannot read — the raw `geometry.sequence`
  flag on a recurrent geometry, so the composed path's contract and the
  raw config's flag are each declared once. Freeze **byte-identical**
  (no pairing moved: the 144 rows were already refused by the helper);
  drift re-baselined **306 → 165**. The four remaining `validate`-only
  rows are 3 raw recurrent `sequence=False` pairings and 1
  `pc_alm_credit_dynamics` (contradicted, a semantics question). Locks:
  `test_a_time_major_credit_without_a_recurrent_geometry_is_refused`
  (the refusal carries the rule's name),
  `test_the_raw_sequence_flag_stays_the_cell_paths_numeric_half` (the
  flag half still refuses), and the probe now prints the rule's own 27
  error rows.
- **Landed 2026-12-09 (the measured inert-axis rules)**: three rules
  `validate` could not see were adopted from their own stored
  measurements, not the sweep's row status — `local_goodness ×
  energy_minimization` (diverged, TODO88 N9), `random_projections ×
  attention/conv/ntm/spatial_lattice` (all-zero pseudo-gradients), and
  `ntm × every non-digital substrate` (digital-identical loss). Freeze
  diff exactly **12 ok → illegal** (1 + 4 + 7) and no other pairing
  moved; drift re-baselined **165 → 153**. Not adopted: the three
  contradicted rules (their boxes trained `ok`), and the complex
  substrate's `complex × ntm` pairing — the `complex()` factory declares
  `substrate_type=digital` (its own emulation), so `validate` cannot
  read the name the freeze pairs. Locks: each refusal carries its
  rule's name, and each rule's allowed side still composes. The
  generated-composability property's sample list lost its
  `energy_minimization × local_goodness` row, so the gate, not the
  list, answers that pairing.
- **Landed 2026-12-15 (the gated-mixture rule, TODO143)**: the
  `routing_geometry_random_projections` void declared from the digits
  runtime_error is adopted by `validate` (`_ADOPTED_DECLARED_RULES`); the
  cell path refuses it by name and gradient credit still composes. The
  capability freeze is current (also capturing the earlier `backend` flags
  and `target_inversion` legality) and the drift census is current at 153.
- **Landed 2026-12-15 (the pc_alm credit rule, TODO143)**: the stored
  digits/mnist/split_mnist/xor rows with `credit=pc_alm` under
  instantaneous dynamics stayed at chance while the starting system trained,
  so the status-only `ok` rows were not evidence the credit worked. The
  `pc_alm_credit_dynamics` void is adopted by `validate`
  (`_ADOPTED_DECLARED_RULES`); the freeze moves exactly 49 ok -> illegal and
  the drift census falls 153 -> 104.
- **Landed 2026-12-15 (the fast-weight rule removed, TODO143)**: the
  stored rows with `plasticity=fast_weights` under instantaneous dynamics
  trained at baseline and ran ~10x the wall time; the fast-weight update
  reads settled pre/post and does not depend on dynamics. The contradicted
  `dynamics_plasticity_compatibility` rule is removed from the registry;
  its 49 drift rows leave, and the census falls 104 -> 56 (52
  `complex_substrate_real_compute` plus 4 validate-only). The freeze is
  unchanged because `validate` already allowed the pairing.
- **Still owed**: 4 `validate`-only rows — 3 raw `sequence=False`
  pairings (the flag half, by design) and the `pc_alm` defaults beta
  mismatch. The remaining 52 registry-only pairings are the
  `complex_substrate_real_compute` decision: the retired `complex()`
  factory declares `substrate_type=digital`, so `validate` cannot read
  the name the freeze pairs; the `ntm_substrate_inert` rule is one of
  those 52 rows. The drift census is 56 (52 + 4).

### R4 — artifacts and references belong to their owner — landed

Finish `I17`'s rule for every artifact, and close `I15`: matrix, reference,
pilot, report, patterns, round pages and job records all derive from the store
or run that owns them; references are derived from each store's own rows.

- **Lock**: a scratch store's run writes nothing outside its own directory (one
  plant per artifact); a store with a foreign report still writes beside
  itself; a reference file is never shared across stores.
- Done when: no `Path("results/...")` literal exists outside `config.py`, and a
  scan fails on a planted literal.
- **Landed**: the one remaining literal, `pilot.DEFAULT_PATH`, deleted
  unused — `config.pilot_path` is the one home. A census of every lab write
  site found the rest already beside their owner (report, pilot, health
  matrix, reference, patterns, round page, heartbeat, preflight probe, node
  jobs/calibration; registrations stay committed declarations in
  `configs/lab`, by design). The lock is
  `tests/unit/lab/test_a_scratch_store_writes_nothing_outside_its_directory.py`:
  status, report, patterns, queue and round-close on a scratch store write
  only under its directory; the matrix writes beside the store under a
  foreign `--report`; a reference saved for one store reads `None` from
  another.

### R5 — one command, one verb

Every `comp` subcommand declares exactly the flags it reads; the shared
45-flag parser is deleted. Ignored flags are deleted with it (`--trials` where
the command has no search, `--class` where there is no fix lane).

- **Lock**: each command's accepted flags equal its declared argparse actions;
  a planted extra flag fails.
- Done when: `comp <cmd> --help` lists only what `<cmd>` reads.
- **Landed**: per-command subparsers built from one home in `cli.py`
  (`_COMMON_FLAGS`, the LabConfig overrides `_config` reads for every
  command, plus `_COMMAND_SPECIFIC` per command); the shared 45-flag loop
  is deleted. `--trials` lives only on `search`, `--class`
  (`fix_class`) only on `round`, `--knob` only on `ladder`/`search` (star
  and campaign pass a fake namespace, never the operator's), and the unread
  `--key` is deleted everywhere. `--pilot` is declared by the commands
  whose spec building prices cells through `pilot_path` (`_price`:
  ladder, star, claim, search, campaign, health, sweep) plus `pilot`,
  `round`, `node` and `doctor`, which read it directly. The freeze's
  derivation now reads the built parser's own actions
  (`capability._comp_flags_section`); regenerated, only the `comp_flags`
  section moved. The lock is
  `tests/unit/lab/test_each_command_declares_only_the_flags_it_reads.py`:
  each command's parser dests equal the freeze's, and a planted
  `--trials`/`--class`/`--key`/`--knob` on the wrong command exits 2
  before any handler runs.

### R6 — delete what the experiment path never imports — partially landed

Three sweeps, each with a measured list on the page, no exceptions:

1. **Orphans** (zero importers anywhere, including tests): delete the module
   and its tests.
2. **Duplicate experiment runners** outside the closure (`graph_trainer`,
   `rl_trainer`, `composite_adapter`, `deep_hebbian_native`,
   `diffusion_eqprop_native`, `lemma_native`, `momentum_eqprop_native`,
   `multiseed`, `research_native`, `rungbench`): delete where the lab's
   `sweep`/`round`/`campaign` is the supported path — the lab is what
   produces rows.
3. **Unreachable library surface** with no test and no importer: delete.

- **Lock**: an import scan asserts `comp`'s closure stays within the core,
  and the suite's collection is green after the deletion.
- Done when: 380 → only the modules the freeze names remain, and the suite is
  green with no skipped module tests.
- **Partially landed 2026-12-08 (B5)**: sweep 1 deleted 28 orphan modules and
  sweep 2 deleted 2 of its 10 named runners (`composite_adapter`,
  `rungbench`, with its sole test), plus the orphan overlap `multiseed` —
  30 modules and 6,615 lines with the test file. The census is AST imports
  (relative resolved, parents credited) minus three dynamic-import classes
  a static scan misses, each found the hard way: full-name string references
  (45 modules), convention discovery (`acceleration.registry` walks
  `primitives`/`algorithms` and imports every `.spec`/`.factory`/`.kernel`/
  `.cases` — 44 apparent orphans are registered machinery), and f-string
  stem imports (`acceleration.coordinate._variant` imports
  `bound_backends`; deleted in the first pass, restored when
  `test_backend_reach` failed — the census now excludes it by name).
  `lab.__main__` stays as an entrypoint. Two deletions needed parent-init
  cleanup (`evidence`'s lazy `__all__`/`_SUBMODULES` lost `model_registry`
  and `serializers`; `rules` lost `CompositeOptimizerAdapter`), and the
  root surface verifier forced the README sections that documented
  `microbench` and `grpc_worker` to be deleted in `docs/readme/*` and
  regenerated. Closure correction: the runtime cell closure is **147**
  modules (`import evaluate_cell`), not 204 — the plan's static measure
  both misses lazy imports and overcounts package-init reach. Collection
  is green (3,837 tests); lab/validation/acceleration/experiment/core/
  visualization/stability unit suites pass except pre-existing failures:
  `test_axis_metadata` (its generated dashboard JSON is absent at HEAD),
  `test_ruff_config_lock::test_the_lint_gate_parses_and_passes_on_the_checkout`
  (red at 4129 before B5, red at 62 now — the hygiene pass's work), and
  one xdist-flaky `test_task_shape_lock` parametrization that passes alone.
- **Sweep 2 closed 2026-12-08 (B5 remainder)**: 7 of the 10 named runners
  deleted (`composite_adapter`, `rungbench`, `multiseed` in the first B5
  pass; `diffusion_eqprop_native`, `lemma_native`, `momentum_eqprop_native`,
  `research_native` in the second — root lazy surface, `models/native`
  exports, README section and six shared test files' parameter lists
  surgically cleaned; collection green at 3,820). The other 3 are retained
  on measured evidence, closing the sweep's premise for them:
  `graph_trainer`/`rl_trainer` are selected lazily by task domain in
  `experiment/kernel/evaluate.py:943` (`_trainer_utils.py:129`
  special-cases them), graph/RL are registered lab-domains (cora, pendulum),
  and both locks pass (10 passed) — deleting them removes working domain
  capability, not duplication. `deep_hebbian_native` carries face 4
  (`_oja_readout`) of the shipped F1 failure-manifesto demo
  (`tests/integration/test_demo_failure_manifesto.py`, gallery manifest) —
  its deletion is a demo revision with re-measurement, owed as such.
- **Owed, with census; done-when re-scoped 2026-12-08**: the tested
  outside-closure surface (149 modules with importers by AST; 266
  outside the AST closure) stays. Re-measured AST census (553 modules
  under `computronium/`): 120 modules have no importer anywhere, but
  they are dominated by `algorithms.*` `.spec`/`.factory`/`.kernel`/
  `.cases` files that `acceleration/registry.py` discovers by
  `walk_packages` + dynamic import — registered machinery, not
  orphans; 25 modules are test-only surface. Sweeps 1 and 3 as written
  are the same set (no importer, no test), and both are now empty of
  unaccounted modules: what remains outside the closure is tested,
  shipped surface (gallery, stability, validation products), so
  "only the modules the freeze names remain" is withdrawn as a
  criterion — deleting a tested module is a per-module product
  decision with its tests, not this plan's completion gate.
  `deep_hebbian_native` (above) joins it as a demo revision.
- **Lint consequence**: the deletions flipped five I001 import-sort
  findings in frozen `archive/` files that import deleted modules. The
  baseline they land on was 98.5% archive (4,067 of 4,129 findings);
  `archive` now joins the ruff exclude list and `BASELINE` is deliberately
  re-based 4129 → 62 (the real tree), per the ratchet's own protocol.
  R0c's "fails on 4130" now reads "fails on 63".

### R7 — one statistics implementation — landed

Adopt `statsmodels.combine_effects` (I12), verify against the stored rows of
the hand-rolled pooling, then delete the hand-rolled version; `patterns` and
`report` read one function.

- **Lock**: pooled numbers on the stored rows are identical to the last digit
  before deletion, or the difference is recorded as a defect first.
- Done when: one pooling function exists; `hybrid_update`/`memory_frontier`
  compute no statistic twice.
- **Landed 2026-12-08 (B5)**: `lab.patterns.pool` delegates the pooling to
  `statsmodels.stats.meta_analysis.combine_effects` (new `ml` extra + dev
  dep, imported lazily like the scipy it sits beside); the hand-rolled
  inverse-variance/Q arithmetic is deleted. Verified before deletion on
  the three existing test cases: pooled, SE, Q and p identical to ~1e-16
  (summation order only). Two lab policies stay, named in the docstring:
  statsmodels reports I^2 unclamped, so the clamp at 0 is retained; and
  the interval keeps the lab's fixed-effect t critical value on
  within-task degrees of freedom (statsmodels' own t uses k−1 df, which
  at k=2 tasks is a 12.7 critical value — not this lab's interval). The
  lock is `test_patterns.py::test_pooled_numbers_match_the_hand_rolled_pool_to_the_last_digit`:
  golden values captured from the hand-rolled pool before deletion, green
  before and after. `hybrid_update`/`memory_frontier` verified to compute
  no Cochran/heterogeneity statistic at all (grep: no `chi2`, no
  inverse-variance pooling) — `patterns`/`report` read the one function.

### R8 — the cell pays 6.1 s of import; make it ≤ 2 s

Measured: every cell pays a median **6.1 s** of startup before its first
epoch (all four tasks), and a 68-box × 5-point matrix pays ~35 minutes of
pure import. Two causes are measurable and both are removable:

- `comp`'s imports pull the whole kernel/ontology at argument-parse time;
  parse first, import after the command is known (only that command's imports).
- `run_cell` imports torch and the world regardless of what the cell needs;
  import the trainer's own path only, and reuse a warm worker for a lane.

- **Lock**: the measured median `startup_s` in `pilot.json` is ≤ 2 s on this
  machine, and a lane's walltime falls by at least the startup it no longer
  pays.
- Done when: the same matrix re-reads with a measured startup row per box.
- **Landed**: measured on this machine before the round — `import
  computronium.lab.cli` 0.113 s, cold `evaluate_cell` import 4.83 s, cold
  pilot `startup_s` 6.31 s. Three package inits are now lazy (PEP 562,
  the `experiment/__init__` pattern): `lab` (parsing `comp` no longer
  pulls cell/pool/store/report), `experiment.kernel` (importing
  `kernel.evaluate` no longer pulls the evidence store/duckdb, resources
  or search space) and `experiment.learning` (importing `prior` no longer
  pulls `benchmark`). Cold `evaluate_cell` import: **3.18 s**; the rest is
  torch (1.19 s) and the ontology/trainer modules a composed cell
  genuinely needs. `Pool` is persistent per instance: its first `map`
  warms each worker (`_import_cell_deps`, outside every cell watchdog)
  and later maps reuse the workers; `close`/atexit stop them, and a
  broken pool is discarded and respawned next map. The CLI reuses one
  warm pool per lane (`_warm_pool`, keyed by workers/timeout; pilot
  pricing on a 1-worker warm pool), so `_run`/`_price` no longer spawn
  cold workers per ladder. Measured after: warm-lane pilot prices
  `startup_s` = 5.84 (first, incl. warmup), 1.09, 1.16 — **median
  1.16 s ≤ 2 s**. The lock is
  `test_pilot.py::test_a_warm_pool_pays_the_startup_once` (median ≤ 2,
  last < first; `KNOWN_LONG` row added). Honest remainder: the cold
  import (~3.2 s in-process) is paid once per lane by the pool's warmup,
  not per cell, and a worker replaced after a kill pays it inside that
  cell's watchdog (the 2x multiple remains). The done-when's matrix
  re-read rides B6, the one GPU sweep.

## The batches (the rounds, consolidated)

Nine rounds are six batches, ordered by information per minute: nothing
downstream can close until the number is printed, so the witness goes first,
and the only GPU sweep is one run that serves every round.

| batch | rounds | state | the gate that closes it | cost |
|---|---|---|---|---|
| B1 | R0b + R0c | done 2026-12-08 | `status --json` prints every kind and `instrument : verdict`, equal to a hand count; `BASELINE` = 4129, and 4130 fails | ~30 min, CPU |
| B2 | R1 + R4 | done 2026-12-08 | doctor READY or a named refusal; a scratch store writes nothing outside its own directory | ~90 min, CPU |
| B3 | R2 + R3 | partial 2026-12-08/09 (`062510a1` kernel rungs derived, compatibility tables deleted; `b35975b3` drift census and ratchet; `a3c16b6d` the corroborated voids adopted; `e462a192` the temporal-credit rule declared, drift 306 → 165; the three measured inert-axis rules adopted, drift 165 → 153) | the derived registry equals the 777-row transcript; one kind declared once; every pairing answers the same verdict — drift 441 → 153, with 4 validate-only rows left by design (3 raw `sequence=False` pairs and the contradicted PC-ALM rule); the 149 registry-only pairings are the remaining decision (R3) | ~90 min, CPU |
| B4 | R5 + R8 | done 2026-12-08 | each command's accepted flags equal its declared actions; median `startup_s` ≤ 2 s | ~90 min, CPU |
| B5 | R6 + R7 | partial 2026-12-08 (sweeps 1–2 closed; done-when re-scoped) | `comp`'s closure stays in the core (doctor lock); pooled rows identical to the hand-rolled ones (golden lock); 34 orphan/runner modules deleted, collection green — sweep 2 closed (7 deleted, graph/rl/deep_hebbian retained on evidence); tested outside-closure surface is shipped surface, deletion per-module (R6 census) | ~90 min, CPU |
| B6 | R0's numbers | done 2026-12-09 (`sweep128b` after `3e66188b`: 1,270 cells, ratio `1:200`) | legacy re-read names instrument rows instrument (sweep126's 8 CUBLAS rows measured); the repeat 3-task sweep reports **1 instrument coordinate** (an asserting box's sticky-surfaced seed) with all three tasks readable — the sticky-poison defect is closed by pool discard-on-CUDA-context-error (R0) | ~1 h, one GPU lane |

R0 is in place
(`tests/unit/lab/test_an_instrument_failure_is_not_a_defect.py`).

**One GPU lane, five CPU batches.** B1–B5 need no device and can run in
parallel worktrees; B6 is the only sweep, and a round that needs a sweep
waits for it instead of starting its own.

**Test discipline (the tired-of-re-running rule).** A batch declares its gate
before it starts and runs it once, at close:

```text
while editing     node ids of the touched lock only (seconds)
after a failure   `--lf` on the touched file, never the whole suite
at close          the batch's gate, once
never             an already-red suite as evidence: 44 property tests and
                  4129 ruff findings fail at HEAD, so re-running them
                  measures the tree, not the change
```

Measured 2026-12-08 in R0: ~40 min of suite time, of which ~7 min carried
the evidence (the property replay against `53809259`) and ~30 min confirmed
what was already known. The star runs are B4's own subject: until `startup_s`
is measured they are a nightly row, not a per-commit gate.

**Where R0 stopped.** The classification is in place and three locks hold
it; what it has not yet moved is the plan's own number, because a sweep is
~1 h and R0b has to print it before any round can close. One measured row for R8 on the
way: `tests/unit/lab/test_end_to_end.py`'s two star runs hit their 300 s
marker at 308 s and 349 s under two workers — the startup this plan pays
per cell, seen in the suite.

**The suite is red before this plan starts.** `pytest tests/property` at the
round's start: 44 failed, 2198 passed, 7 skipped. Replaying the same 43 ids
at `53809259` fails 42 identically (`test_dashboard_keys_lock.py` alone is
30), so the drift predates R0. The 43rd is a stored Hypothesis example in
`test_eqprop_locality.py::test_thermodynamic_contrast_scale_free_property`
(gradient ratio 1.0337 against 2.25, direction cosine 0.706); a fresh
database passes it, so the example stays and is a defect in the claim or in
the dynamic — not a flake to delete. R0c adopts the measured count and
ratchets it; the plan's done-when then cites the adopted number, not a green
suite that never was.

## What the last three days teach (measured)

```text
 389  commits in 14 days, of which 63 `plan:` and 65 `fix:` — a plan per fix
  29  TODO plans in the tree, 11,398 lines, against 166,392 lines of code
 2/5  TODO127 rounds closed; the other three are re-declared here as R0-R8
 −91k  net lines in 14 days: 107k deleted on 12-07, 3k added on 12-08
  44  property tests red at 53809259, 30 of them in one file
 4129 repo-wide ruff findings against a `BASELINE` of 0
   1  round (R0) written twice by two sessions in one worktree; 1 stash left
```

The design converges: three times in three days a verdict moved from a
message to a type (`illegal`, a refusal, `instrument`), and the codebase lost
91k lines. The queue does not: a round's done-when names a sweep and a suite,
and nothing reads either one. The plan's own witness was fiction —
`comp status --json` does not exist, and `census` counts row **statuses**,
not kinds, so the ratio this plan exists to move could not be printed today.

Two rules follow:

- **W1 — a done-when cites a command that exists and prints the number.**
  Measured 2026-12-08: the definition of done cited `comp status --json |
  jq .census`, and neither the flag nor the key existed. A round whose
  witness is fiction is not a round.
- **W2 — one round is in flight.** A round that is landed but not verified
  blocks a new plan; a second session works in its own worktree. R0 was
  written twice in one worktree in one afternoon, and the two halves
  composed only because each needed the member the other declared.

## What this plan refuses to simplify (each with the row that proves it)

| kept | because removing it changed a verdict |
|---|---|
| six axes and their legality | `illegal` is a real distinction: 10 of 15 `error` rows were refusals (D17) |
| per-task reference control | a shared control read `attention × substrate` as task-dependent (+0.0961, I²=0.86); its own control pools consistent (+0.0395, I²=0.00) |
| preregistration before seeds | a post-hoc margin claimed |
| five paired seeds + CI + p | a two-seed contrast claimed in `TODO124` |
| planted locks | they are the safety net for every deletion above |
| the pilot per box | a cap priced from the control killed healthy cells (D4) |
| the six-axis atlas | it is the deliverable |

## The census comes first (measured the hard way)

Round R0 was implemented twice in one afternoon by two sessions in one
worktree: `lab/instrument.py` and its `FailureCause.INSTRUMENT` were written
beside mine, `pool.py` classified a killed worker beside a health branch I
had just added, and one test file was overwritten by the other. Both halves
happened to compose (30 tests green), because one expected the enum member
the other supplied. That is luck, not design.

Two rules follow, and they are the plan's own principles turned on the
process:

- **S1's census is mandatory before any round that derives or deletes.**
  `grep` for the fact you are about to introduce: a classifier, a constant, a
  path, a flag. If it exists, the round extends it; it does not re-create it.
- **One worktree, one session.** Two agents in one tree is two writers, one
  fact — the defect class this plan deletes, one level up. A second session
  works in its own worktree and merges by the capability freeze.

## Bans (enforced by scan, not by intention)

- No second table, constant, path or registry entry for a fact that has a home.
- No `Path("results/...")` outside `config.py`.
- No `command.add_argument` outside a command's own parser.
- No module-level `{name: "primitive.<axis>.<name>"}` mapping.
- No `except ValueError`/message matching where a type exists.
- No `comp` import outside the 204-module core.
- No "fix" that makes two copies agree in a test: delete one copy.
- No simplifying a measurement rule to make a number look better.

## Definition of done

```text
uv run comp preflight && uv run comp doctor     # READY on a fresh clone
uv run comp sweep --tasks digits,copy_task,breast_cancer --workers 1
                                                    # 0 instrument rows, ~1 h
uv run python scripts/simplify/capability.py --check   # freeze byte-identical
uv run pytest tests/property tests/unit/lab          # green at B5's re-based number (62)
uv run comp status --json | jq .kinds                 # kinds, the ratio
```

and one fresh session runs an experiment end to end — plan, run, close, page —
producing its report without a `fix:` commit the round did not earn.

## The success metric

Not fewer lines. Two ratios, reported on every page:

```text
rounds that spend on measurement : rounds that repair an instrument
rows classified `instrument`     : rows classified `verdict`   (target 0)
```

Today the second ratio is 37:8 in the sweep and the first was 1:1 across three
sessions. This plan is finished when a week of rounds contains no instrument
repair at all — because the instrument names itself before it spends.
