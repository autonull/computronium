# TODO121 — The base lane: one release, every class closed, a claim that replicates

**Opened 2026-12-05.** TODO120 priced the territory and staked no claim; its
open rows (claims, defects, the atlas, the substrates, the policies) carry
here. This file adds the build lane those rows were waiting on: a base env
without a family package, one release command, and a defect queue that closes.

## Goal

TODO120 proved a cell is its seed's, priced it (~80 s at the cheap box, ~70 min
at the claim box), and left one named coordinate: no measured credit beats
`gradient` at L1. The system is now priced; the system itself is the weak part.
`uv sync --dev` installs 6.9 GB and every family's optional package, so no
command proves a base cell can run without the full tree, and the import lock
the last session added cannot go red with the packages present. GitHub Actions
is disabled on purpose (TODO107 D1): the release is one local script. This
file makes that release trustworthy — a base lane, every defect class closed, a
ratchet that only moves up — and prices the first claim that replicates.

## Measured (2026-12-05)

1. **The env is split.** `dev` keeps the toolchain, harness and the optional
   runtime deps that are not a family's; `test-full` names the six family
   packages and `pytorch-lightning`/`kademlia`/`fvcore`/`nvidia-ml-py`
   (`pyproject.toml`). `uv sync --dev` builds `.venv-base`: **5.9 GB**, 0 of 6
   family packages. `uv sync --dev --group test-full` is the binding's full
   env: **6.3 GB**, 6 of 6. The older `.venv` with `--all-extras` is 6.9 GB.
   AGENTS.md's binding is the group command; the base lane is
   `UV_PROJECT_ENVIRONMENT=.venv-base uv sync --dev`.
2. **The cell path imports no family dependency** (the lock: 8 tests, 9.1 s;
   `gymnasium` was the last leak, 54 modules). With the package installed the
   lock cannot fail; it is now run in `.venv-base` with 0 family packages and
   passes, so it guards the base lane.
3. **GitHub is off.** `.github/workflows.disabled/` holds six workflows;
   `tests/unit/test_github_workflows_disabled.py` locks the active path empty.
   The release is `scripts/run_local_gates.sh` (`set -e`, one sequence).
4. **The pre-commit hook is fast static locks** — ruff format/check, pyright on
   changed library files, identity cards, readme. Pyright is a ratchet
   (`configs/pyright_ratchet.json`): the release runs the ratchet, not a strict
   repo-wide check (TODO107 D4).
5. **The defect queue is 117 rows, 15 classes, 0 unregistered, a lock per
   class** (`comp defect cluster`, 8 s). 30 rows are status-less (a record gap)
   and 5 are `UNIMPLEMENTED`. Seven classes hold 2 rows each, the smallest
   closure; two hold 30.
6. **The ratchets are measured.** Coverage 67.89% (59,612 statements, 40,468
   covered, +150 slack, 2026-11-28); the fast suite is 181 files, green in both
   lanes (base: 2007 passed, 99 skipped, 54.8 s; full binding: 2196 passed, 80
   skipped, 107.3 s); one new test needed a 300 s budget (6.5 s), and the 5 s
   discovery is the queue.
7. **The claim box is priced.** L0, 1 epoch, 375 batches: 2 arms × 5 seeds ≈
   **80 s**. L2, 20 epochs: ≈ **4,189 s** (~70 min). The L0/L1 pilot is 108 s.
   The treatment must beat `gradient` at L1, and no measured credit does.
8. **The atlas is counted.** 3,790 measurements over 99 axis pairs; 28 pair
   gaps, 12 pair holes, 6 untouched tasks (`comp coverage report --corpus`,
   42 s).

## The scoreboard (the only measure of progress)

| column | 2026-12-05 | source |
|---|---|---|
| base lane: family packages installed | 0 of 6 in `.venv-base`; 6 of 6 in `.venv` (5.9 / 6.9 GB); binding env 6.3 GB | `du -sh .venv .venv-base`, `comp plan status` |
| base lane green (fast suite, 0 family packages) | yes — 2007 passed, 99 skipped, 54.8 s; import lock 8 passed, 9.1 s | `UV_PROJECT_ENVIRONMENT=.venv-base bash scripts/run_fast_gates.sh` |
| release command | one sequence, full env | `scripts/run_local_gates.sh` |
| DEFECT screens open | 117 in 15 classes | `comp defect cluster` |
| coverage ratchet | 67.89% | `configs/coverage_ratchet.json` |
| claims staked (rung 3, CI) | 0 | `configs/preregistrations` |
| atlas pair gaps | 28 | `comp coverage report` |

**Anti-drift rule.** Every session lands one row: a class closed with its lock
green, a ratchet step, a claim with CI, or a measured cell. An instrument row
(env, gate, probe) is allowed only when it unblocks a named row, and at most
one per session. A session that moves no column is instrument work and needs a
named, blocked row.

## Tracks

| # | Track | Cheapest falsifier | Capability row | Price | Stop |
|---|---|---|---|---|---|
| R1 | **Base lane** | `uv sync --dev`, then the fast suite: 0 family packages, green | a base env that installs, imports, and runs | one sync + fast suite | base lane green with 0 family packages |
| R2 | **One release** | `scripts/run_local_gates.sh` from the base lane: fails fast, one log | the release is one command, base-first | one release run | green from the base lane |
| R3 | **Defect queue** | one class: its lock red, then green; smallest first | a class closed with its lock green | one class per session | 117 → 0, 0 status-less, 0 unregistered |
| R4 | **Test optimality** | `COVERAGE=1` release: ratchet not lower; 0 tests over 5 s without a budget | a ratchet step, a fast suite under budget | one release run | ratchet ≥ 67.89%, 0 unmarked |
| R5 | **Claim readiness** | `update=muon` vs `euclidean` pilot at the `gradient` box (~110 s) | a claim with CI, or a named coordinate | pilot 110 s; claim 80 s; L2 4,189 s | verdict or `n_max` |
| R6 | **Atlas** | `comp coverage report --corpus`: every pair has a count | a recorded map row | 42 s | 0 pair gaps |
| R7 | **Outcome rows** | one rung-1 cell per refused substrate (6 s); one `Policy.propose` smoke | a substrate trains or its rule is named; a policy proposes a legal box | ~6 s/cell; minutes/policy | 6 substrates named, 4 policies legal |

Order: **R1 → R2 → R3 → R4 → R5 → R6 → R7.** R1 first because it makes every
other lane's env; R2 next because it keeps R1-R4 true; R3 before R5 because a
claim on a broken class is not evidence; R4 before R5 because a claim at an
untracked cost is not reproducible.

## R1 — the base lane (landed 2026-12-05)

1. **Split the env.** `dev` keeps the toolchain, harness and non-family
   runtime deps; `test-full` keeps the six family packages plus
   `pytorch-lightning`, `kademlia`, `fvcore`, `nvidia-ml-py`.
   AGENTS.md's binding is `uv sync --dev --group test-full`; the base lane is
   `UV_PROJECT_ENVIRONMENT=.venv-base uv sync --dev`.
2. **Two lanes, two envs.** `.venv-base` is **5.9 GB** with 0 of 6 family
   packages; the binding env is **6.3 GB** with 6 of 6. `uv sync` prunes an
   unselected extra, so one venv switches family lanes: `--extra rl`,
   `--extra graphs`.
3. **A family test declares its package.** 16 fast-suite modules declare
   `pytest.importorskip("torchvision" | "gymnasium" | "torch_geometric")` at
   module scope. The base lane skips by name (99 skips); a new family test that
   fails collection is the queue, not a skip.
4. **Locks.** `test_every_family_dependency_names_a_declared_extra` now covers
   `torchvision -> vision`; `test_the_cell_path_pulls_no_family_dependency`
   passes in the base lane with 0 packages (8 tests, 9.1 s);
   `computronium/stubs/` keeps pyright strict where a package is absent.
5. **The fast suite is green in both lanes** (base: 2007 passed, 99 skipped,
   54.8 s; full binding env: 2196 passed, 80 skipped, 107.3 s). The base lane
   exposed three pre-existing fast-suite failures, fixed at their source: the
   instantaneous dynamics assertion (inactive `step_size`, `max_steps` is
   recorded), the stale token-lane defect expectations
   (`token_capable_substrate`, `token_capable_dtype`), and the update contract
   (the reference step and the assertion now read the case's own geometry).
6. **Stop met.** The base lane is green with 0 family packages and its size
   recorded. The size is a measurement, not a target.
7. **Remaining (R2).** `scripts/run_local_gates.sh` still runs the full env
   first and does not run `.venv-base`. R2 lands: the base sync + fast suite +
   import lock at the head of the release, then the full env.

## R2 — one release (second)

## R2 — one release (second)

1. `scripts/run_local_gates.sh` is the release (TODO107 D1/D11): one command,
   fail fast, one log.
2. The base lane runs first: `UV_PROJECT_ENVIRONMENT=.venv-base uv sync --dev`,
   then `UV_PROJECT_ENVIRONMENT=.venv-base bash scripts/run_fast_gates.sh` and
   the import lock (`tests/property/test_layering_lock.py`). A red base stops
   the release before the full env pays the property shard. **Not wired yet:**
   the release script still starts the full env.
3. The per-commit hook runs the static locks only (TODO107 D12): ratchet,
   marker census, workflows-disabled lock, the changed-file smoke.
4. **Stop.** The release runs from the base lane, and a deliberately broken
   file fails it at the first step.

## R3 — the defect queue (third)

1. **Record gaps first.** 30 screens carry no status and 5 are
   `UNIMPLEMENTED`: give each a status, and each `UNIMPLEMENTED` a named
   refusal rule or an implementation. An unnamed status is a record gap, not a
   defect.
2. **Then one class per session**, in this order (smallest first):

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
4. **Stop.** 117 → 0, with 0 status-less and 0 unregistered.

## R4 — test optimality (fourth)

1. The coverage ratchet is the ruler: 67.89%, +150 slack. A pass that lowers
   it fails; a pass that raises it moves the baseline (TODO107 D4).
2. The fast suite (181 files) is the per-commit shard; the property shard is
   the release's first test batch.
3. The 5 s discovery is the queue: a test over 5 s declares
   `@pytest.mark.timeout(N)` and a `KNOWN_LONG` row. A budget added to hide a
   slow test is the defect.
4. **Stop.** Ratchet ≥ baseline, fast suite green, 0 unmarked tests over 5 s.

## R5 — claim readiness (fifth)

1. **The next candidate is a knob of the `gradient` reference:** `update=muon`
   vs `euclidean`, `geometry.hidden_dim` 128 vs 256, `update.step_size`.
2. **Pilot first.** 1 seed/arm at L0 and L1 (~110 s). A positive L1 direction
   registers the claim (`configs/preregistrations/<slug>.json`) before its first
   seed; the claim is 2 arms × 5 seeds at L0 (~80 s).
3. **If no knob passes, the box is L2** (20 epochs, ~4,189 s): price the GPU
   lane before the claim, and the claim is a GPU session.
4. **Stop.** A claim with CI, or a named coordinate; `n_max` 5; never a
   post-hoc margin.

## R6 — the atlas (sixth)

1. 28 pair gaps + 12 pair holes: every pair needs measured / refused-by-rule /
   defective. One 42 s pass writes the map row under `results/atlas/`.
2. **Stop.** 0 pair gaps; every axis pair has a count.

## R7 — the outcome rows (seventh)

1. Six refused substrates (`analog`, `complex`, `memristive`, `neuromorphic`,
   `optical`, `quantum`): one rung-1 cell at the legal box, ~6 s each. A cell
   that trains is the row; a refusal names its void rule.
2. Four policies: `Policy.propose` against one `RunSpec`, static + one
   composition each. A policy proposes a legal box.

## The command surface that batches the tracks

Every track's first action is two to five commands, and that sequence is the
interaction cost. A command is added only when it saves at least two steps of a
named track and its logic already lives in a module: the command is a thin
renderer, never a second implementation. `comp campaign` is already the matrix
runner (parallel, store, `--dry-run`, JSON); a second runner is the defect.

| command | track | today | one step | price |
|---|---|---|---|---|
| `comp plan status` | all | 5 sources: defect cluster, ratchet file, preregistrations, installed packages, corpus | one table | 5.7 s (measured) |
| `comp lane list` | R1 | pyproject + `pip list` | package, extra, installed | <1 s |
| `comp lane base` | R1 | `uv sync --dev` + fast suite + import lock | one command | one sync + suite |
| `comp claim pilot` | R5 | two box JSONs + the probe + read the direction | one command | 108 s |
| `comp claim register` | R5 | hand-write the registration | one command | 0 s |
| `comp claim run` | R5 | the probe + registration + pilot gate | one command | 80 s |
| `comp claim report` | R5 | the JSON + the CI | one command | 0 s |
| `comp defect next` | R3 | cluster + the class table + the lock's test | one command | 8 s |
| `comp defect close <class>` | R3 | the failing test, the rule, the lock | one command | one class |
| `comp test slow` | R4 | the end-of-run conftest report | one command | a run |
| `comp test ratchet` | R4 | `COVERAGE=1` + compare + update | one command | a run |
| `comp coverage atlas` | R6 | the report + the map row | one command | 42 s |

**Batch rules.**

1. **One manifest, one store, one progress file, one summary.** A matrix is a
   `comp campaign` YAML; the claim pair is `comp claim run`, which registers
   before the first seed. A probe is a one-off: when its matrix must run twice,
   it becomes a campaign file, not a new probe.
2. **One command per row per session.** The session's first command is
   `comp plan status`; the row's command is second; the plan's cell is the
   last edit. A session that types the scoreboard's five sources by hand has
   paid the cost the command removes.
3. **A command never parses the plan.** `comp plan status` measures the
   scoreboard's sources; the plan's prose is for a reader, not a parser. A
   number in the plan without a command that produces it is a number nobody
   can re-measure.
4. **`comp plan status` landed 2026-12-05** (5.7 s; README regenerated):
   it batches every track's first step, so the plan's next instrument row is
   already paid and each track lands its own row next.

## Do not

- Do not add a command that duplicates `comp campaign` or a probe's campaign
  logic; the command renders an existing module.
- Do not parse the plan in a command: the plan's numbers come from a
  measurement.
- Do not re-enable GitHub Actions (TODO107 D1; the lock asserts the active
  path is empty).
- Do not remove an optional package from `dev` without moving it to an extra
  and a lane.
- Do not skip a test to make a lane green: a skip is `importorskip` by package
  name, declared.
- Do not lower the coverage or pyright ratchet, or raise one to a number no run
  produced.
- Do not close a defect class in prose when its lock is red.
- Do not claim HPO readiness before the base lane is green with 0 family
  packages.
- Do not spend a claim at a box whose treatment loses the pilot.
- Do not report a claim without its box, its ruler and its cost.
- Do not repair a CI that does not run.

## First actions (rung 0, seconds)

```bash
uv run comp plan status                       # the scoreboard, 5.7 s
UV_PROJECT_ENVIRONMENT=.venv-base bash scripts/run_fast_gates.sh  # R1's row, 55 s
UV_PROJECT_ENVIRONMENT=.venv-base uv run pytest tests/property/test_layering_lock.py -q  # the lane's import lock, 9 s
uv run pytest tests/unit/test_github_workflows_disabled.py \
    tests/test_timeout_marker_policy.py -q     # the gate's own locks
uv run python scripts/check_pyright_ratchet.py # the type ratchet
uv run comp defect cluster --format json      # R3's queue, ~8 s
du -sh .venv .venv-base 2>/dev/null           # the lane's price
uv run comp coverage report --corpus --format json  # R6's counts, ~42 s
```

**Read.** `AGENTS.testing.md` (tiers, ratchet, markers),
`AGENTS.experimenting.md` (the SEC loop), `scripts/run_local_gates.sh` (the
release), `.github/workflows.disabled/README.md` (why off),
`pyproject.toml` (extras and groups), `computronium/_dependencies.py` (the
family table), `TODO119.md` (the class table), `TODO120.md` (the prices),
`configs/coverage_ratchet.json`, `configs/pyright_ratchet.json`.
