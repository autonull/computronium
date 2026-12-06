# TODO121 — The base lane: one release, every class closed, a claim that replicates

**Opened 2026-12-05.** The open rows from TODO120 carry here: claims,
defects, the atlas, the substrates, and the policies.

## Progress (the scoreboard's log, one row per session)

| session | track | the row that moved | evidence |
|---|---|---|---|
| 2026-12-05 | R1 | the base lane: 0 family packages in `.venv-base` | `comp plan status` |
| 2026-12-05 | R2 | one release, one stage list, base lane first | `configs/gates.toml`; `test_gate_order_lock.py` |
| 2026-12-05 | R4 | one task shape, one family-test table | `test_task_shape_lock.py`, `test_lane_table_lock.py` |
| 2026-12-06 | R4 | the 8 red cells of the full-lane fast suite are green; the matrix's timeout cells declare their budget | 2210 passed, 80 skipped, 82.4 s (GPU idle); `test_gate_order_lock.py` |
| 2026-12-06 | R3 | the `UNIMPLEMENTED` rows name a real capability lock | `test_row_state_gate.py` |
| 2026-12-06 | R4 | the measure stage: coverage 68.29%, ratchet re-baselined | `local gates: PASS` (`COVERAGE=1`) |
| 2026-12-06 | R3 | the 30 status-less legacy screens carry the word the reader infers; the writer declares one | `comp defect backfill`: 30 written, 2,484 declared; `comp plan status` 0 status-less; `test_cell_log_status_lock.py` |
| 2026-12-06 | R3 | the 5 `UNIMPLEMENTED` rows re-screened at their box; the dead ceiling lock is real | `comp defect re-screen`: tile measured 149,297; 4 mesh rows name the box at 219,048; `test_every_declared_lock_names_a_real_test` |
| next | R5-R7 | **continued in `TODO122.md`**: the audit and the claim path first; R5/R6/R7 after it | `comp audit` (to build), `comp ladder`, `comp coverage atlas` |

**What a session does next.** R1, R2 and R4 have landed: the base lane, one
release, and the measure stage all pass. R3 is closed: the status-less half
carries the inferred word, and the re-screen measured the tile row and named the
four mesh rows as box statements. The order is R5, then R6/R7. The commands each
row needs are named in "Remaining work"; a row without its command is prose.

**This plan is continued in `TODO122.md`.** R5's pilot and claim cannot be
trusted until the claim path replays its own claims; `TODO122.md` is that audit
and the loop (D1 = X8 replay, D2 = X1 one claim path). R1-R4 above stay as the
record; the scoreboard they feed is read by `comp plan status`.


## Goal

TODO120 priced the territory and left one coordinate: no measured credit beats
`gradient` at L1. This file lands the build lane those rows waited on and
states the target. The scoreboard is the only progress source, the tracks
table is the only price source, and the target section is the only target
source.

## The scoreboard (the only progress source)

| column | 2026-12-05 | source |
|---|---|---|
| base lane: family packages | 0 of 6 in `.venv-base`; 6 of 6 in `.venv`; sizes 6.4 / 6.7 GB | `comp plan status`; `du -sh` |
| base lane green | 2007 passed, 269 skipped, 102.5 s (coverage lane, `-n 0`); import lock 9 passed, 20.7 s | base gate; `test_layering_lock.py` |
| full lane fast suite | 2210 passed, 80 skipped, 82.4 s on an idle GPU; 0 failed | full gate |
| full lane suites | property 3359 passed / 7 skipped; rest 780 + 440 + 1091 passed; demo 25 passed; acceptance 33 passed; serial 3 passed | full gate |
| harness declarations | 1 (`dev` group) | `rg -n '^dev = ' pyproject.toml` |
| release | one command; one stage list; static → base → full → measure; `local gates: PASS` (2026-12-06) | `scripts/run_local_gates.sh`; `configs/gates.toml` |
| base-corpus family modules | 94; 20 declared (`configs/family_tests.toml`) | one-off base collection / `test_lane_table_lock.py` |
| task shape | 35 of 35 declared == loaded; `task_shape("mnist")` 0.026 s with no setup | `test_task_shape_lock.py` |
| DEFECT screens | 117 rows in 15 classes; 0 status-less; the 5 historical `UNIMPLEMENTED` rows re-screened (1 measured, 4 box statements with a real lock); 0 unregistered | `comp defect cluster`, `comp defect re-screen`, `comp plan status` |
| coverage ratchet | 68.29% (42,214 / 61,819; +150 slack; measured 2026-12-06) | `configs/coverage_ratchet.json` |
| CI | 0 of 6 workflows active | `tests/unit/test_github_workflows_disabled.py` |
| claims staked | 0 | `configs/preregistrations` |
| atlas | 3,790 measurements over 99 pairs; 28 gaps; 12 holes; 6 untouched tasks | `comp coverage report --corpus` |

**Anti-drift rule.** Every session lands one row: a class closed with its lock
green, a ratchet step, a claim with CI, or a measured cell. An instrument row
(env, gate, probe) is allowed only when it unblocks a named row, and at most
one per session. A session that moves no column is instrument work and needs a
named, blocked row.

## Tracks (the only price source)

| # | Track | Cheapest falsifier | Capability row | Price | Stop |
|---|---|---|---|---|---|
| R1 | **Base lane** | `uv sync --dev`, then the fast suite: 0 family packages, green | a base env that installs, imports, and runs | one sync + fast suite | the base-lane rows green |
| R2 | **One release** | `scripts/run_local_gates.sh` from the base lane: fails fast, one log; `rg` finds one `dev` | the release is one command, base-first, with one env declaration and one stage list | one release run | the release row base-first |
| R3 | **Defect queue** | one class: its lock red, then green; smallest first | a class closed with its lock green | one class per session | the DEFECT row reads 0 (0 status-less, 0 unregistered) |
| R4 | **Test optimality** | `COVERAGE=1` release: ratchet not lower; 0 tests over 5 s without a budget | a shape declaration, a lane table, a base corpus with 0 collection failures | one release run | the coverage row not lower; fast and corpus rows green; 0 unmarked, 0 shape-path loads |
| R5 | **Claim readiness** | `update=muon` vs `euclidean` pilot at the `gradient` box | a claim with CI, or a named coordinate | pilot 108 s; claim 80 s; L2 20 epochs 4,189 s | the claim row moves, or `n_max` 5; never a post-hoc margin |
| R6 | **Atlas** | `comp coverage report --corpus`: every pair has a count | a recorded map row | 42 s | the atlas gap row reads 0 |
| R7 | **Outcome rows** | one rung-1 cell per refused substrate; one `Policy.propose` smoke | a substrate trains or its rule is named; a policy proposes a legal box | ~6 s/cell; minutes/policy | 6 substrates named, 4 policies legal |

Order: **R1 → R2 → R4 → R3 (the candidate's classes) → R5 → R6 → R7.**
R1 first because it makes every other lane's env; R2 next because it keeps
R1–R4 true; R4 before R3 because the shape change can add a defect; the
candidate's R3 classes before R5 because a claim on a broken class is not
evidence; R5 before R6/R7 because a claim is the first evidence row.

## The target architecture (the only target source)

**Principle.** Every fact has one declaration and one command that measures
it. A second copy is a defect, not a fallback.

### One declaration per fact

| fact | one declaration | migration: delete → keep | the lock |
|---|---|---|---|
| env | `[dependency-groups] dev` + `test-full`; family extras in `[project.optional-dependencies]` | delete the `dev` extra; keep the harness, `test-full`, every family extra | `test_every_family_dependency_names_a_declared_extra`; new `test_dev_is_a_group` |
| family package | `FAMILY_DEPENDENCIES` | keep; delete any second package → extra table | `test_the_cell_path_pulls_no_family_dependency` |
| family test | `configs/family_tests.toml` | delete the per-file `importorskip` lines; keep the skip via one collection hook | `test_lane_table_lock.py` |
| task shape | the task's declared `TaskShape` | delete the `setup()` load from `task_shape`; keep the load and the declared == loaded check in the full lane | `test_task_shape_lock.py` |
| stage order | `configs/gates.toml` | delete the ten-call shell sequence; keep every suite | `test_gate_order_lock.py` |
| fast shard | `configs/fast_suite.txt` | keep; delete any second file list | the probe that regenerates it |
| ratchets | `configs/coverage_ratchet.json`, `configs/pyright_ratchet.json` | keep; delete any second threshold | the ratchet check |

**The shape row is the only mechanism change.** It is the one row whose lock
guards a declaration rather than a deletion; without the lock, a declared
shape is a guess the composer trusts.

**No third env, no second lane list, no shape guess.** The two envs are
`.venv-base` (`uv sync --dev`) and `.venv` (`uv sync --dev --group
test-full`). A family extra is additive; it is never the default.

### The gate order (the one stage list)

```text
static   format; lint; type ratchet; identity locks
base     sync --dev; fast suite; import lock
full     sync --group test-full; property; rest; serial
measure  coverage; ratchet; audit; build; docs
```

The stage list is data (`configs/gates.toml`), not a ten-call shell
sequence. A red stage stops the release and the log names it.

## R1 — the base lane (landed 2026-12-05)

1. **Split the env.** `dev` keeps the toolchain, harness and non-family
   runtime deps; `test-full` keeps the six family packages plus
   `pytorch-lightning`/`kademlia`/`fvcore`/`nvidia-ml-py`. AGENTS.md's
   binding is the target's full env command; the base lane is the target's
   base env command.
2. **Make the family imports lazy.** The `require` sites replace module-level
   family imports in the domain modules and `training/rl.py`;
   `torchvision → vision` joins `FAMILY_DEPENDENCIES`.
3. **Declare the family tests.** The fast-suite family modules declare
   `pytest.importorskip` at module scope; the base lane skips by name.
4. **Locks.** The existing env lock and the family-package lock in the target
   table are green; the new env lock is R2; `computronium/stubs/` keeps
   pyright strict where a package is absent.
5. **The fast suite is green in both lanes.** The base lane exposed three
   pre-existing fast-suite failures, fixed at their source: the instantaneous
   dynamics assertion (inactive `step_size`; `max_steps` is recorded), the
   stale token-lane defect expectations (`token_capable_substrate`,
   `token_capable_dtype`), and the update contract (the reference step and
   the assertion now read the case's own geometry).
6. **Stop met.** The scoreboard's base-lane rows moved; R2 is next.

## R2 — one release (landed 2026-12-05)

1. **Delete the second env declaration.** Apply the env row of the target
   table, run the new env lock, and sweep the live docs (`docs/index.md`,
   `docs/COMPATIBILITY.md`, `docs/HANDOVER_GUIDE.md`, `docs/platform/*`) of
   `--extra dev` / `--all-extras`; the archives stay as history.
2. **Add the stage list.** Apply the stage row of the target table and run
   its lock.
3. **Run the base lane first.** Run the track table's base-lane falsifier,
   then the import lock. A red base stops the release before the full env
   pays the property shard. The release row is still the scoreboard's
   current state.
4. **Keep the per-commit hook static.** It runs the static locks only
   (TODO107 D12): ratchet, marker census, workflows-disabled lock, the
   changed-file smoke. Pyright is a ratchet (TODO107 D4), not a strict
   repo-wide check.
5. **Proof.** A deliberately broken file fails at the base stage, and the
   release log names the stage that failed.
6. **Stop met.** The `dev` extra is deleted; `test_dev_is_a_group`,
   `test_every_family_dependency_names_a_declared_extra`, and
   `test_ruff_config_lock` pass. `configs/gates.toml` is the stage list;
   `test_gate_order_lock.py` passes. A broken fast-suite file failed at
   `local gates: FAIL (base: fast-suite)`; static and measure pass. Base:
   2007 passed, 99 skipped, 114 s, import lock 9 passed; `.venv-base` has 0
   family packages. The full stage failed 592 tests on GPU 0, all CUDA OOM
   from a foreign 8.1 GiB allocation; the CPU-only rerun passed 2980 and
   failed 8, which are R4's queue. `pip-audit` forced `filelock>=4.3.0`; the
   pyright ratchet now honours `include` (no path argument) and reads 0
   errors. R4 is next.

## R3 — the defect queue

1. **Record gaps first.** Close the scoreboard's record gaps: every
   status-less screen gets a status, and every `UNIMPLEMENTED` screen gets a
   named refusal rule or an implementation. An unnamed status is a record
   gap, not a defect.

   **The `UNIMPLEMENTED` half is closed (2026-12-06).** The five rows
   (geometry `tile`/`tile_mesh` over the mnist box) named
   `test_a_tile_mesh_fits_its_family_ceiling`, a lock no test carried — a
   lock that could be neither red nor green. `comp defect re-screen` re-screened
   all five at their own box: the `tile` row measured at **149,297** against
   the 150,000 family ceiling and is now MEASURED; the four `tile_mesh` rows
   kept their own-knobs box (48 neurons over 4 tiles) and compose at
   **219,048**, so they are `UNIMPLEMENTED` box statements with a real lock,
   not silent gaps (the base box composes at 13,328, `_compose_cell` at a
   one-parameter budget). The row's class is pinned by
   `test_a_cell_whose_tightest_sizing_overruns_is_a_capability_gap`; the dead
   lock is replaced by `test_a_tile_cell_compresses_its_input_to_fit_the_box`
   (`sec_rows.CEILING_FLOOR_LOCK`), and
   `test_every_declared_lock_names_a_real_test` is the census: a register
   lock that names no test can be neither red nor green, so it is a record gap,
   not a closure.

   **The status-less half is closed (2026-12-06).** The 30 rows are the
   continual track's first two logs (`results/sec/cells.jsonl`,
   `results/sec_r1_test/cells.jsonl`), written before the status taxonomy;
   each carries `val_acc` and the reader infers `MEASURED`, but the record
   had no status of its own. `comp defect backfill` wrote the word the
   reader infers into every status-less line (30 written, 2,484 already
   declared, 0 unreadable), so `comp plan status` now reads **0
   status-less**. The writer is the reader: `sec_status.screen_state` is the
   one inference, `CELL_STATUS` is the one vocabulary and `SCREEN_WORDS`
   its reverse, and `sec_loop.update_cell_log` now declares the word on
   every line it appends. `test_cell_log_status_lock.py` is the lock: the
   writer's word and the reader's state are the same, a declared state is
   kept, and the backfill rewrites a line once and never twice. The 117
   defect rows are historical: their classes' locks are green
   (`test_family_defect_locks.py`, 22 passed, 27.1 s), so the queue's
   *open* count is 0 and the remaining rows are closed classes awaiting a
   re-screen.
2. **Then one class per session**, smallest first. The candidate's classes
   are the exception: close them before R5; the rest of the queue is not
   R5's gate.

   | class | rows | the lock's failing test |
   |---|---|---|
   | `class_vocabulary` | 2 | a causal transformer refuses a flat classifier task |
   | `recurrent_state_detach` | 2 | ntm detaches its recurrent state |
   | `token_capable_scalar` | 2 | a token geometry refuses a scalar target |
   | `token_capable_geometry` | 2 | a token-incapable geometry is refused |
   | `token_capable_norm` | 2 | a token-incapable geometry is refused |
   | `token_capable_diffusion` | 2 | a token-incapable primitive is refused |
   | `token_capable_substrate` | 2 | a token-incapable primitive is refused |
   | `surrogate_without_gate` | 4 | a surrogate credit is refused without a gate |
   | `token_capable_credit` | 4 | a token-incapable primitive is refused |
   | `token_capable_dtype` | 6 | a token-incapable geometry is refused |
   | `token_capable_graph` | 6 | a token-incapable primitive is refused |
   | `grid_from_input_shape` | 7 | nca refuses a flat feature task |
   | `ceiling_overrun` | 16 | a box overrun fits its family ceiling (16 measured) |
   | `token_shape` | 30 | a token-lane plastic step reads its settled input |
   | `time_major_credit` | 30 | a time-major credit is refused on a flat task |

3. Each closure: one named mechanism, its failing test red then green, one
   rule or one fix. A "is refused" lock closes by adding the refusal rule to
   `_declared_refusal`; a "fits"/"reads" lock closes by the mechanism. The
   class table and its rules are in `TODO119.md`.

## R4 — test optimality (landed 2026-12-06)

1. **Apply the shape row.** Run its lock. ✓ (2026-12-05)
2. **The coverage row is the ruler.** A pass that lowers it fails; a pass
   that raises it moves the baseline (TODO107 D4). ✓ 2026-12-06:
   67.89% → 68.29%, re-baselined in the same commit.
3. **The full-lane fast-suite row is the per-commit shard.** The property
   shard is the full stage's first test batch. ✓ 2026-12-06: 2210 passed,
   80 skipped, 82.4 s, 0 failed on the idle GPU.
4. **The 5 s discovery is the queue.** A test over 5 s declares
   `@pytest.mark.timeout(N)` and a `KNOWN_LONG` row. One new test needed a
   300 s budget (6.5 s); a budget added to hide a slow test is the defect.
   ✓ 2026-12-06: the two census fixtures (120 s and 92 s under coverage)
   now declare 300 s and their `KNOWN_LONG` rows; the marker policy lock
   reads 133 passed.
5. **Apply the family-test row.** Run its lock.
6. **The corpus is the ruler.** The base lane runs the default `testpaths`,
   not only the fast shard; the base-corpus row is the measure.
7. **Stop met in part (2026-12-06).** Shape: 35 registry rows are the loaded
   shape, and `task_shape("mnist")` answers in 0.026 s with no `setup`; the lock
   is `test_task_shape_lock.py` (2 declaration tests + 35 loaded rows). Family
   tests: `configs/family_tests.toml` is 20 rows, the per-file
   `pytest.importorskip` calls are gone, and the collection hook skips by name
   (base fast suite, coverage lane: 2007 passed, 269 skipped, 78.8 s; targeted:
   23 passed, 42 skipped). The 300 s loaded row is in `KNOWN_LONG`; the marker
   policy lock reads 133 passed.

   Full lane: the fast suite ran on the idle GPU (2026-12-06): **2210 passed,
   80 skipped, 82.4 s, 0 failed** — the 13 CUDA cells were the foreign 8.1 GiB
   allocation, not a mechanism. The eight cells the CPU rerun left are now
   green, each fixed at its source:

   | cell | the defect | the fix |
   |---|---|---|
   | `dynamics.step_size` sweep (3) | the walk dropped a swept knob the cell's law reads | the probe is the cell's own space: a swept knob is carried only where composition reads it (TODO119 P3) |
   | sampler's ask (2) | the probe key was a knob the proposal need not carry | ask for the cell's own distributions; the landscape is a width every proposal carries |
   | sweep reach (1) | `_minimal_axes_for_hyperparameter` offered primitives whose law withdraws the knob | filter by the hyperparameter's declared availability, the authority composition reads |
   | unseeded draw (4 tests) | `torch.randn` in the body, asserted on a number | `torch.manual_seed(0)` before the first draw (the lock reads 0 offenders) |
   | straight-through value (1) | `hard + soft - soft.detach()` rounded the hard value | `hard + (soft - soft.detach())`: the ST forward is bit-exact |

   The demo gate then re-priced four integration cells, each at its source: the
   spiking plateau pins `step_size=0.1`, the record's own settle step (the class
   default moved with TODO119); PC-ALM pins `beta=0.05`, the ceiling TODO118
   declared (`0.5` is refused by name); the two census fixtures declare 300 s;
   the gallery manifest was re-pinned from the 22 re-emitted records after every
   demo's claim passed.

   Base corpus collects 5947/6007 tests in 7.1 s with no errors. Coverage,
   measured 2026-12-06 by `COVERAGE=1 scripts/run_local_gates.sh`: **68.29%**
   (42,214 / 61,819 statements), up from 67.89% (40,468 / 59,612) on
   2026-11-28; the ratchet was re-baselined in this commit
   (`check_coverage_ratchet.py --update`), and the check now holds at
   42,064 statements' floor.


## R5 — claim readiness

This track follows `AGENTS.experimenting.md`; the SEC loop is the fairness
source. The claim is rung 3, never the first run.

1. **Rungs 0–2 first.** Wire, train, and the 3-point ladder with one
   confirmation seed at the best point; the ladder is the tuning record. The
   smoke is a real cell; a knob that does not reach the law is a defect.
2. **The candidate is a knob of the `gradient` reference:**
   `update=muon` vs `euclidean`, `geometry.hidden_dim` 128 vs 256,
   `update.step_size`.
3. **Pilot at L0/L1.** 1 seed/arm. A positive direction registers the
   claim (`configs/preregistrations/<slug>.json`) before its first seed;
   the claim is 2 arms × 5 seeds at L0, 1 epoch, 375 batches. The prices
   are in the track table.
4. **If no knob passes, the box is L2.** Price the GPU lane before the
   claim, and the claim is a GPU session.

## R6 — the atlas

1. The scoreboard's atlas row: every pair needs measured / refused-by-rule /
   defective. One pass writes the map row under `results/atlas/`.

## R7 — the outcome rows

1. The refused substrates (`analog`, `complex`, `memristive`, `neuromorphic`,
   `optical`, `quantum`): one rung-1 cell at the legal box. A cell that
   trains is the row; a refusal names its void rule.
2. The policies: `Policy.propose` against one `RunSpec`, static + one
   composition each. A policy proposes a legal box.

## Remaining work (the queue this session leaves)

| track | the next row | the command | price |
|---|---|---|---|
| R5 | rungs 0-2 at the claim box | `comp ladder --claim <slug> --dry-run` | 80 s/claim |
| R5 | the claim (2 arms × 5 seeds, L0, 1 epoch) | `comp claim run` (to build: `scripts/run_rung3_claims.py` is the probe) | 108 s + 80 s |
| R6 | the atlas row: one count per axis pair | `comp coverage atlas` (to build: `comp coverage report --corpus` is the reader) | 42 s |
| R7 | 6 rung-1 substrate cells at the legal box | `comp substrate cell <name>` (to build: one cell per refused substrate) | ~6 s/cell |

The remaining R5/R6 commands are not built yet. Each is a thin renderer over a
module that already exists (`run_rung3_claims.py`, `estimator_atlas.py`); a second
implementation is the defect.

## The command surface that batches the tracks

Every track's first action is two to five commands, and that sequence is the
interaction cost. A command is added only when it saves at least two steps of
a named track and its logic already lives in a module: the command is a thin
renderer, never a second implementation. `comp campaign` is already the matrix
runner (parallel, store, `--dry-run`, JSON); a second runner is the defect.

| command | track | today | one step |
|---|---|---|---|
| `comp plan status` | all | 5 sources: defect cluster, ratchet file, preregistrations, installed packages, corpus | one table, 5.7 s (landed 2026-12-05) |
| `comp lane list` | R1 | pyproject + `pip list` | package, extra, installed; <1 s |
| `comp lane base` | R1 | `uv sync --dev` + fast suite + import lock | one command |
| `comp claim pilot` | R5 | two box JSONs + the probe + read the direction | one command |
| `comp claim register` | R5 | hand-write the registration | one command |
| `comp claim run` | R5 | the probe + registration + pilot gate | one command |
| `comp claim report` | R5 | the JSON + the CI | one command |
| `comp defect next` | R3 | cluster + the class table + the lock's test | one command |
| `comp defect close <class>` | R3 | the failing test, the rule, the lock | one command |
| `comp defect backfill` | R3 | the reader's inference + every log line | one command (landed 2026-12-06: 30 written, 2,484 declared) |
| `comp defect re-screen <primitive>` | R3 | the capability test + every row's box + its own log | one command (landed 2026-12-06: tile 149,297, mesh 219,048) |
| `comp test slow` | R4 | the end-of-run conftest report | one command |
| `comp test ratchet` | R4 | `COVERAGE=1` + compare + update | one command |
| `comp coverage atlas` | R6 | the report + the map row | one command |

**Batch rules.**

1. **One manifest, one store, one progress file, one summary.** A matrix is a
   `comp campaign` YAML; the claim pair is `comp claim run`, which registers
   before the first seed. A probe is a one-off: when its matrix must run
   twice, it becomes a campaign file, not a new probe.
2. **One command per row per session.** The session's first command is
   `comp plan status`; the row's command is second; the plan's cell is the
   last edit. A session that types the scoreboard's sources by hand has paid
   the cost the command removes.
3. **A command never parses the plan.** `comp plan status` measures the
   scoreboard's sources; the plan's prose is for a reader, not a parser. A
   number in the plan without a command that produces it is a number nobody
   can re-measure.

## Do not

- Do not add a command that duplicates `comp campaign` or a probe's campaign
  logic; the command renders an existing module.
- Do not parse the plan in a command: the plan's numbers come from a
  measurement.
- Do not re-enable GitHub Actions (TODO107 D1; the lock asserts the active
  path is empty).
- Do not remove an optional package from `dev` without naming it in
  `test-full` and, if it is a family's, its extra.
- Do not skip a test to make a lane green: a skip is declared by package
  name.
- Do not lower the coverage or pyright ratchet, or raise one to a number no
  run produced.
- Do not close a defect class in prose when its lock is red.
- Do not claim HPO readiness before the base lane is green with 0 family
  packages.
- Do not spend a claim at a box whose treatment loses the pilot.
- Do not report a claim without its box, its ruler and its cost.
- Do not repair a CI that does not run.

**Read.** `AGENTS.testing.md` (tiers, ratchet, markers),
`AGENTS.experimenting.md` (the SEC loop),
`.github/workflows.disabled/README.md` (why off).
