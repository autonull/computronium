# TODO121 — The base lane: one release, every class closed, a claim that replicates

**Opened 2026-12-05.** The open rows from TODO120 carry here: claims,
defects, the atlas, the substrates, and the policies.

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
| base lane green | 2007 passed, 269 skipped, 101.8 s (1 worker; GPU 0 held a foreign 8.1 GiB allocation); import lock 9 passed, 11.1 s | base gate; `test_layering_lock.py` |
| full lane fast suite | CPU-only: 181 files, 2117 passed, 141 skipped, 79.5 s; 13 failed (require CUDA); GPU run blocked by a foreign 8.1 GiB allocation | full gate |
| harness declarations | 1 (`dev` group) | `rg -n '^dev = ' pyproject.toml` |
| release | one command; one stage list; static → base → full → measure | `scripts/run_local_gates.sh`; `configs/gates.toml` |
| base-corpus family modules | 94; 20 declared (`configs/family_tests.toml`) | one-off base collection / `test_lane_table_lock.py` |
| task shape | 35 of 35 declared == loaded; `task_shape("mnist")` 0.026 s with no setup | `test_task_shape_lock.py` |
| DEFECT screens | 117 rows in 15 classes; 30 status-less; 5 `UNIMPLEMENTED`; 0 unregistered | `comp defect cluster` |
| coverage ratchet | 67.89% (40,468 / 59,612; +150 slack; 2026-11-28) | `configs/coverage_ratchet.json` |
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

## R4 — test optimality (shape + family test landed 2026-12-05)

1. **Apply the shape row.** Run its lock.
2. **The coverage row is the ruler.** A pass that lowers it fails; a pass
   that raises it moves the baseline (TODO107 D4).
3. **The full-lane fast-suite row is the per-commit shard.** The property
   shard is the full stage's first test batch.
4. **The 5 s discovery is the queue.** A test over 5 s declares
   `@pytest.mark.timeout(N)` and a `KNOWN_LONG` row. One new test needed a
   300 s budget (6.5 s); a budget added to hide a slow test is the defect.
5. **Apply the family-test row.** Run its lock.
6. **The corpus is the ruler.** The base lane runs the default `testpaths`,
   not only the fast shard; the base-corpus row is the measure.
7. **Stop met in part.** Shape: 35 registry rows are the loaded shape, and
   `task_shape("mnist")` answers in 0.026 s with no `setup`; the lock is
   `test_task_shape_lock.py` (2 declaration tests + 35 loaded rows). Family
   tests: `configs/family_tests.toml` is 20 rows, the per-file
   `pytest.importorskip` calls are gone, and the collection hook skips by
   name (base fast suite: 2007 passed, 269 skipped, 101.8 s; targeted: 23
   passed, 42 skipped). The 300 s loaded row is in `KNOWN_LONG`; the marker
   policy lock reads 154 passed. Full lane:
   CPU-only fast suite 2117 passed, 141 skipped, 13 failed (all CUDA); the
   GPU run is still blocked by a foreign 8.1 GiB allocation. Base corpus
   collects 5947/6007 tests in 7.1 s with no errors; coverage is not
   measured. Close those three on an idle GPU, then R3.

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
