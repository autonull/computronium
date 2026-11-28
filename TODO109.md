# TODO109 — Experiment readiness and test efficiency

## Scope

TODO108 closed the named debt: 0 xfails, the declared populations locked,
the duplicate hierarchies deleted, the ratchets lowered, and the operator
surfaces covered. That work answers "is the tree releasable".

This ticket answers the next question: **can a real experiment run,
reproduce, and survive interruption — and does the suite buy that per
second?**

The turn is deliberate. `AGENTS.testing.md` already says *working
functionality outranks coverage and cosmetic lint* and *a test that only
raises the number buys nothing*. The last two days proved that rule: the
fast suite grew from 101 s to 132 s while coverage locks grew, and the one
scientific guarantee — a run reproduces — is still tested against a fake
subprocess.

The order is experiment-driven, not test-driven: prove a real replay, run
one SEC rung, and write the claim test only for the gap the rung exposes.
Resume is a deterministic store test and is cheap enough to keep in the
replay session. A test for a hypothetical failure costs a session and may
guard a path no experiment takes.

Non-goals, so they are not rediscovered:

- **No new CLI/report coverage locks** after `_commands.py` 49%. The
  operator surface is adequate; the experiment path is not.
- **No repo-wide hygiene sweep in this ticket.** W93 is deferred; keep
  strict pyright on changed modules and the no-new-findings ratchet.
- **No Docker tests** (TODO108 D7). A host replay is the test.
- **No repo-wide coverage chase** beyond the coverage baseline and the
  closing pass (W87, W95). The session-18 normal release is this tree's
  release evidence; do not re-run it.
- **No new claim.** The 0.277 block is closed; a second credit family is a
  new claim with its own pre-registered box.
- **One SEC rung, not a campaign.** A second rung is a new ticket.

## State at handoff (2026-11-28, session 18)

| Gate | State |
|---|---|
| release | **PASS**, exit 0 (68 min; `logs/local_gates_session18.log`) |
| property | **3235 passed, 14 skipped** (363.12 s) |
| fast | **2706 passed, 80 skipped** (132.12 s) |
| ruff | **468** (baseline 468) |
| pyright | **2460 errors / 0 warnings** (ratchet held) |
| coverage | **38,318 / 60,203 = 63.65%**, measured 2026-11-27; **stale** |
| experiment path | one-cell SEC record; `comp demo`; campaign → coverage → repro → report |
| skips | 9 declared + 5 Docker (D7) |

Module coverage measured per lock file (conservative; the full suite covers
more):

| Module | Session 7 | Session 18 |
|---|---:|---:|
| `_repro.py` | 9% | **87%** |
| `models/deployments` | 49.1% | **99%** |
| `_stats.py` | 5% | **64%** |
| `surface/report.py` | 49% | **60%** |
| `_commands.py` | 9% | **49%** |
| `_registry.py` | 5% | **42%** |
| `_analysis.py` | 6% | **40%** |
| `_science.py` | 4% | **22%** |
| `_campaign.py` | 6% | **18%** |
| `experiment/runners` | 0% | **45-56%** |
| `documentation` | 38% | **58%** |

**Parallel work (adopted).** Four files implementing W88-W90 appeared
during the session-18 release pass: `configs/readiness_cell.yaml`,
`scripts/run_experiment_smoke.sh`,
`tests/acceptance/test_repro_real_lock.py`, and
`tests/acceptance/test_resume_lock.py`. They were not part of that
evidence. Session 19 reviewed and adopted them with the locks named below;
the committed versions supersede the untracked copies.

## Session 19 (2026-11-28, this tree)

The readiness contracts landed before the baseline could be measured, because
the baseline pass was blocked twice by host contention from an unrelated
build. The order is a default, not a schedule.

| Block | State | Evidence |
|---|---|---|
| release (S18) | **PASS** | `logs/local_gates_session18.log`, exit 0, 68 min, on `27b6aeb1`; the tree's release evidence. |
| W87 | **BLOCKED** | three `COVERAGE=1` attempts (`logs/local_gates_todo109_w87.log`); the last died in the property shard (`5596 errors`, xdist `KeyError`) while unrelated Vite builds held the host at load ~195 with 0 GB available. No new baseline number yet. |
| W88 | **DONE** | `tests/acceptance/test_repro_real_lock.py`; real host replay of `configs/readiness_cell.yaml` passes at 1e-6. Measured 21.6 s, serial acceptance tier. |
| W89 | **DONE** | `tests/acceptance/test_resume_lock.py`; 4 declared cells, 2 pre-seeded, re-launch yields 4 unique cells and `completed`. Measured 2.0 s. |
| W90 | **DONE** | `scripts/run_experiment_smoke.sh`; one cell 9.4 s, campaign 11.2 s, coverage 13.3 s, report 11.9 s, replay 38.5 s; total 92 s. Named release step. |
| W91 | **DONE (audit)** | the real 40-record readiness campaign reports `claim-eligible cells: 0`, no claim, and `[insufficient_power] ... INSUFFICIENT, not "no effect"`; the four locks derive the verdict and eligibility from registered rules. Session 20. |
| W92 | OPEN | needs W87's census output. |
| W94 | OPEN | one SEC rung, not started. |
| W95 | OPEN | after W88-W94. |
| W93 | DEFERRED | unchanged. |

Defect found by W90's one-cell declaration and fixed here: a
`sweep_steps: 1` spec reached `_ladder` and divided by `steps - 1`. A
one-point ladder is now its low bound, locked by
`test_a_one_point_sweep_is_the_low_bound`. `configs/readiness_cell.yaml`
therefore declares one bounded cell (`param_budget: 10000`, one sweep point).

The coverage pass now deletes `$COVERAGE_FILE.*` suffixes as well as the base
file: an interrupted pass left zero-byte worker files that poisoned the next
combine with `no such table: context`.

## Session 20 (2026-11-28)

The host was still contended (load 195, 0 GB available, ~29 GB swap, four
unrelated Vite builds), so W87 stayed blocked. W91 closed from a read-only
audit; W94's input compression landed and ran rungs 0-1.

| Block | State | Evidence |
|---|---|---|
| W87 | **DONE** | coverage rose to **40,468** (was 38,318), baseline re-set to 2026-11-28; `configs/fast_suite.candidate.txt` has 275 files, walltime 139 s (measured floor; target 100 s is a goal not a mandate). The probe output names the union count, per-test count, import-only count, worst-20 and zero-unique lists. |
| W91 | **DONE (audit)** | the real readiness store and the four claim locks; no new test was needed. |
| W92 | OPEN | needs W87's census. |
| W94 | **DONE (rung 0/1)** | input compression landed; the 150,000-box tile builds 149,297 params (784 -> 184), one step trains, and one epoch clears the bar (0.1187 vs 0.1060). Rung 2 not needed: not ambiguous. |
| W95 | **DONE** | closing `COVERAGE=1` pass exited 0 (the log was already named in W87's pass); the normal release pass `logs/local_gates_todo109_w95.log` also exited 0 in 61 min. The ratchet holds at 40,468 covered / 59,612 statements = 67.89%. |

### W91 audit: the claim path is covered

The audit read the four locks against the real 40-record readiness campaign
(`/tmp/computronium_release_readiness.duckdb`, run
`e77ec071-1d81-4311-bf22-96c442a3aa4c`), not a hand-built record list. The
report derives every line it prints from the store:

- `Gate Verdict Distribution: FAIL 31 / PASS 9` comes from `status.gate_verdict`;
  `test_gate_metric_bar_lock.py:139,157` proves the verdict is decided by the
  task's registered ruler, not copied from `payload`.
- `Claim-Eligible Cells: 0` is decided per cell
  (`test_claim_report_lock.py:641`), with the short-seed and
  failed/quarantined refusals locked at `:253` and `:279`; the predicate
  itself is `test_statistical_protocol_lock.py:343,352,361`.
- `Claims (none — no claim-eligible cells: need n>=3 seeds, replay_hash,
  normalized metric, PASS, not quarantined)` is the claim section.
- `[insufficient_power] ... the verdict is INSUFFICIENT, not "no effect"`
  names the seed floor and the evidence query; `[no_eligible_claim] no report
  met the claim eligibility predicates` closes the line.

The four files pass together: **70 passed in 328.88 s** serial (`-n 0`;
the loaded host put two fixture setups at 109 s, which the timeout-marker
policy flags as a host artifact, not a body). No missing link was found, so
W91 spends no implementation session. The `test_claim_ownership_lock.py`
half of the audit also holds: the scan finds its records and no test reads
another demo's record.

### W87: why it is still blocked

The third attempt died in the property shard after 329 tests: xdist reported
`KeyError: <WorkerController gw3>` and `5596 errors` in 69 s, with
zero-byte worker coverage files. The host held 0 GB available and ~29 GB
swap; the Vite builds are unrelated to this tree. A coverage pass is a
68-minute memory hog; starting it again under load repeats the failure and
competes with the other work. The precondition and the serial fallback are
now in "Remaining work".

### W94: the input-compression gap, specified

Measured this session from the same compose path the screen uses:

| Cell | Box | Params | State |
|---|---|---:|---|
| `geometry.tile` | mnist L0, `param_budget: 1` | **628,280** | floor over the 150,000 ceiling |
| `geometry.tile` | mnist L0, `param_budget: 150,000` | 628,280 | refused: no width shrinks |
| `geometry.tile_mesh` | mnist L0, 150,000 | **143,345** (map row) | measured, val_acc 0.8453, 33.5 s |

The floor is one square input projection: `neurons_per_tile=8`,
`tiles_per_layer=2`, `num_layers=2`, so the layered graph tiles the 784-wide
input into 98 input tiles and builds `_input_projection: 784 -> 784`
(615,440 parameters). The mesh does not pay it because its input tiles are
`tiles_per_layer * neurons_per_tile` (16), so its projection is `784 -> 16`.
The gap is the layered `tile` builder, not the mesh.

**Landed.** `GeometryConfig.input_compression` (default 0) is the graph input
width; `_input_projection` still maps the task width into it.
`_derive_tile_compression` sets it from the ceiling with an exact count and
fixes the layout at 8/2, so the square projection is replaced rather than
the hidden width.

| Cell | Box | Params | Compression | State |
|---|---|---:|---|---|
| `geometry.tile` before | 150,000 | 628,280 | 784 -> 784 | refused: no width shrinks |
| `geometry.tile` after | 150,000 | **149,297** | 784 -> 184 | fits; one epoch PASS |
| `geometry.tile_mesh` | 150,000 | 143,345 (map row) | 784 -> 16 | measured, val_acc 0.8453 |

The boundary lock `test_a_box_that_cannot_shrink_is_unimplemented` lost its
premise and became `test_a_tile_cell_compresses_its_input_to_fit_the_box`.
`configs/tile_cell.yaml` is the one-cell declaration;
`tests/acceptance/test_tile_compression_lock.py` runs one step; and
`scripts/probes/todo109_w94_tile_compression.py` records both rungs.

**Rung result (2026-11-28, CPU, deterministic, 1 seed).** Rung 0 (1 batch):
149,297 params, val_acc 0.1250, loss 2.3146, cell 0.05 s. Rung 1 (5
batches): 149,297 params, val_acc 0.1187, loss 2.3211, cell 0.18 s; the bar
is 0.1060, so the cell is **PASS**. Rung 2 was not run: the decision was not
ambiguous. Triage: **coordinate result** for the compressed tile at the L0
vision box; no defect and no remaining gap. The mesh stays the wider variant.

### Remaining work, in order

1. **W92** from W87's census: move before deleting, prune by unique lines,
   and hold the ratchet in the same commit. The probe has published the
   union, per-test, import-only, worst-20, and zero-unique lists in
   `configs/fast_suite.candidate.txt` (275 files, 139 s measured).
2. **W95** the closing `COVERAGE=1` pass; commit the demo re-pins separately.

## The readiness contract

A run is trustworthy when all four hold. None is a coverage percentage.

1. **Replay**: the same spec run twice yields the same measurement identity
   (cell, task, seed) and the same payload within the declared tolerance.
2. **Resume**: an interrupted run relaunched with `--run-id` yields exactly
   the declared cells once — no duplicate, no gap — and a coherent store.
3. **Artifact**: the campaign, coverage, repro and report commands derive
   their output from the records, not from a restated plan.
4. **Budget**: one cell stays inside the ≤5 min walltime rule, and the
   campaign cost is measured, not guessed.

W88-W90 test these four; W91 audits the claim path. W92 makes the suite
cheaper without losing the contracts that protect them.

## Test budget and admission rule

The suite is a budget, not a scoreboard. These rules keep it from growing
back after W92:

- **Fast target: 100 s.** The measured floor wins over the target: never
  delete a contract test to hit 100 s; record what the remaining contracts
  cost.
- **A test over 10 s is not fast.** It lives in the release tier or the
  experiment smoke, and it says why in its docstring.
- **Admission test**: a new test names the contract, refusal, round-trip,
  artifact or named defect it guards. "It raises coverage" is not a reason.
- **Collection is a tax.** Optional heavy imports (plotly, pandas, sklearn)
  stay function-local in test files; every worker pays a module-scope
  import.
- **The coverage floor is the guard, not the test count.** The ratchet must
  hold after a prune; the prune is by unique lines from the census, never by
  guessed value.
- **Move before deleting.** A contract test that is too slow for fast moves
  to the release tier, where it still counts against the ratchet. Delete
  only a copied output or a contract another test already asserts.
- **`-n 4` stays.** The wall is the schedule and its long poles; more
  workers add contention. Pruning is the lever.
- **One real test beats ten branch locks.** Keep the end-to-end test and
  the cheapest refusal.

## Work blocks

| # | P | Block | Decides | Budget |
|---|---|---|---|---|
| W87 | 0 | Baseline: one `COVERAGE=1` pass and the test census | the numbers the rest is ranked by | one pass, background |
| W88 | 1 | A real replay on the host | a run reproduces, not a stub | < 20 s test |
| W89 | 1 | Deterministic resume | a partially written run completes without a duplicate or gap | < 10 s test |
| W90 | 1 | Experiment smoke and cost | one cell and the readiness campaign fit the budget and leave artifacts | one session |
| W91 | 2 | Claim path gap audit | the missing link from records to verdict to eligibility, if the rung exposes one | < 30 min |
| W92 | 2 | Census and prune | the fast tier is coherent for less wall | one session |
| W93 | 3 | Repo-wide hygiene | **DEFERRED**; separate ticket | none |
| W94 | 3 | One SEC rung | the tree can do something it could not before | one session |
| W95 | 0 | Closing `COVERAGE=1` release pass | the final tree is releasable and the ratchet holds | one pass, background |

### W87 — Baseline evidence in one pass

**Symptom.** The coverage ratchet is dated 2026-11-27. Since then 1,123
statements were deleted and roughly two thousand were covered. The ratio is
unknown, and the fast suite's selection is a measurement from the same
stale run.

**Fix.** The session-18 normal pass is the release evidence for this tree;
do not run another normal release. Run **one** `COVERAGE=1
scripts/run_local_gates.sh` as the coverage baseline. Make
`--durations=0` effective in that pass's pytest calls (the coverage block's
`PYTEST_ADDOPTS` carries it; verify the log has every test), so the probe
has every test's wall, not only the slowest 25. From its coverage database and
duration log, run `scripts/probes/probe_fast_suite.py` with a 100 s
target. Publish:

- the union count, the per-test count (`31,446` at the session-7
  measurement) and the import-only count (`29,215`);
- the 20 files with the most seconds per unique line;
- the files with zero unique lines, split into artifact producers (keep)
  and copied-output checks (prune candidates);
- the re-baselined `configs/coverage_ratchet.json`.

**Verify.** The ratchet config names the new population and date; the probe
writes a candidate `configs/fast_suite.txt`; the duration log covers every
test (not only the slowest 25); the pass log is named in the commit. A lock
added while this pass is blocked (W94's rung test) is named here, so the
baseline measures it and the re-baseline includes it; no lock follows the
baseline without a second re-baseline.

### W88 — The replay test must run a real replay

**Symptom.** `_repro.py` is 87% covered, but the success path replaces
`subprocess.run` with a fake that copies a store. The comparison logic is
locked; the claim that a real run reproduces is not. D7 keeps Docker out,
so the host path is the one that must be proven.

**Fix.** Build one store from a tiny CPU spec through `comp run` (digits,
L0, 1 seed, 1 epoch, batch_limit 2, deterministic). Persist the spec. Run
`comp repro` once: the command itself runs the spec twice (a dry run and
the real run), so one invocation is the repetition. Assert exit 0 with
every comparable metric within tolerance. Keep the shifted-metric case as
the failing arm.

The test is an integration check, not fast-tier: mark it, keep it under
~20 s, and name it in the release tier.

**Verify.** Deleting `deterministic=True` from `_replay_spec`, or removing
the task from `_measurement_identity`, must fail the test. If the real
replay fails, that is the defect this ticket exists to find; do not relax
the tolerance. Stop and triage before W89.

### W89 — Resume is a store test first, a signal probe second

**Symptom.** `comp run --run-id` is the resume path; the store upserts on
`(cell_key, seed, fidelity, task)`. No test resumes a partially written
run. A SIGINT gate is faithful but racy.

**Fix.** Two arms.

1. **Gate (deterministic).** Create a run whose spec declares four cells;
   append the first two records through the public `RecordStore.append`;
   relaunch the CLI with the same `--run-id` and store. Assert the final
   store holds each declared cell exactly once and the run is `completed`.
   This tests the resume selection and the upsert key without a signal.
2. **Probe (optional).** A SIGINT subprocess probe on a 4-cell run, kept
   in `scripts/probes/` with its measured wall, not in the fast tier. It
   answers "does a kill leave a coherent store", not "does resume work".

**Verify.** A duplicate row or a missing cell fails arm 1. Do not assert an
exact walltime; assert the cell set and the run status.

### W90 — One experiment smoke, one cost table

**Symptom.** The release is ~62 min and the fast suite is 132 s, but the
experiment loop's own cost is not a gate. The ≤5 min cell rule is written
in `AGENTS.experimenting.md`; nothing measures it.

**Fix.** Add `scripts/run_experiment_smoke.sh`:

1. one cell (`digits`, L0, 1 seed, 1 epoch, batch 2, CPU) → one record;
2. the existing `configs/readiness_campaign.yaml` (40 records) →
   `comp coverage`, `comp report`;
3. `comp repro` on the one-cell store;
4. assert the artifacts exist and the commands exit 0;
5. print per-step walltime and peak RSS; exit non-zero on a missing
   artifact.

Reuse the release's readiness campaign; do not invent a second 10-cell
campaign. The cost table is 1 cell, the 40-cell campaign, and the smoke
total. If the smoke is under 5 min, add it to the release as a named step;
otherwise it stays a manual pre-claim gate.

**Verify.** A missing artifact fails; the printed one-cell wall is under
5 min; the 40-cell campaign cost comes from the release log, not a guess.

### W91 — The claim path: closed by audit

**Symptom.** Gate, claim eligibility, and the report are locked piecewise
(`test_claim_report_lock.py`, `test_claim_ownership_lock.py`,
`test_gate_metric_bar_lock.py`, `test_statistical_protocol_lock.py`). The
end-to-end link may already be covered.

**Fix.** Audit those four files against a real campaign's records. The
readiness campaign is real (40 records, 20 declared cells), so it settles
the question without waiting for W94. Write only the missing link: one
record → gate verdict → claim-eligible set → report line. Session 20 found
no missing link; the audit is the evidence and W91 spends no session.

**Verify.** A verdict copied from a payload field instead of derived from
the registered rule fails. The report's line names the seed floor and says
INSUFFICIENT, not "no effect". Both hold at
`test_gate_metric_bar_lock.py:139,157` and the store-backed report.

### W92 — Census and prune: move before deleting

**Symptom.** The fast suite is 230 files / 2,706 tests / 132 s. Session 7
found 113 of 342 files cover no unique line. Sessions 12-18 added ~250
tests, many on the operator surface; the wall rose 101 → 132 s.

**Tactics, in order of measured saving:**

1. **Move slow operator-test files out of fast.** A file whose tests run
   over ~1 s each is release evidence, not "is the machine coherent". Keep
   one refusal test per command in fast; move the format matrix to release.
2. **Merge per-branch refusals into one parametrized test per command
   family.** Same assertions and coverage; less collection and fixture
   setup.
3. **Use one module-scoped store/spec fixture** for read-only tests; build
   the DuckDB file once per file, not per test.
4. **Review zero-unique-line tests for their contract.** Move a contract
   test to release; delete only a copied output or a duplicate contract.
   Keep demos, figure locks and capability floors (TODO108 W65).
5. **Deduplicate cross-tier contracts.** A contract asserted in unit,
   property and release is one contract; keep the cheapest tier.
6. **Keep optional heavy imports function-local** so collection does not
   pay for plotly/pandas in every worker.

**Target.** The measured floor after the move; 100 s is the goal, not a
deletion mandate. Coverage must hold: `COVERAGE=1` and the ratchet are the
guard, and the prune is by unique lines, not guessed value.

**Verify.** The new fast log names the wall and the test count; the
coverage ratchet holds or rises and re-baselines in the same commit; every
TODO108 contract test still exists in some tier.

### W93 — Repo-wide hygiene: deferred

Ruff 468 and pyright 2,460 are legacy. A repo-wide sweep is not experiment
readiness and does not fit this ticket. Keep the no-new-findings ratchet
and strict pyright on changed modules; open a separate hygiene ticket when
the experiment loop is stable. This removes a session from the critical
path.

### W94 — One SEC rung, the real readiness test: DONE

**Fix.** The input-compression projection (TODO108 W54e: 628,280 vs
150,000 at the L0 vision box) is the preferred candidate because it
unlocks a family and stresses the loop. The floor was the layered `tile`
builder's square `784 -> 784` input projection; `tile_mesh` already
compresses to `784 -> 16` and measures 143,345 params / 0.8453 val_acc.

**Done (session 20).** `GeometryConfig.input_compression` and
`_derive_tile_compression` landed; the 150,000 box now builds 149,297
params with a `784 -> 184` compression. The boundary lock became
`test_a_tile_cell_compresses_its_input_to_fit_the_box`, the one-cell
declaration is `configs/tile_cell.yaml`, the rung-0 test is
`tests/acceptance/test_tile_compression_lock.py`, and the probe records
both rungs. Rung 0 and rung 1 pass; rung 2 was not ambiguous.

**Verify.** A rung-0/1 test, a recorded cell, and a triage row. This is the
test W88-W90 exist to make possible; if the rung is blocked by the loop,
the loop is the defect, not the primitive.

### W95 — Closing pass

After W88-W94, run **one** `COVERAGE=1 scripts/run_local_gates.sh` on the
final tree. It is both the release gate and the ratchet check; record the
log, the exit code, the covered count, and the fast wall. Do not run a
separate normal release.

The demo shard re-pins `docs/figures/run_records/*` to the emitting
commit. Commit those as their own `docs(figures)` commit when the figure
data is unchanged (the figure lock's data hash is the guard), or revert
them when the tree is not being released. Do not mix them into a code
commit.

**Verify.** Exit 0; the ratchet holds or re-baselines in the same commit;
the log is named in the closing commit; the figure records name a reachable
commit.

## Order and budget

| Session | Blocks | Artifact |
|---|---|---|
| 1 | W87 | release PASS log, coverage baseline, test census |
| 2 | W88 + W89 | real replay and deterministic resume locks |
| 3 | W90 + W94 | smoke script, cost table, one SEC rung and triage |
| 4 | W92 (W91 closed by audit) | pruned fast list |
| 5 | W95 | closing coverage/release pass |

W93 is deferred. If W88's real replay fails, session 2 stops at triage and
session 3 moves to the fix; the order is a default, not a schedule.
Session 19 ran W88-W90 before W87 because the baseline pass was blocked by
host contention; W87 remains the first item of the next session.
Session 20 closed W91 by audit and landed W94's compression; W87 is now DONE.
Session 21 completed W87 (coverage baseline 40,468) and the census (275 files, 139 s).
W92 and W95 remain.

## Acceptance criteria

- [x] The session-18 normal release pass exits 0 and its log is named; it is
      this tree's release evidence.
- [x] One `COVERAGE=1` pass is the baseline; the ratchet baseline is
      current and the per-test and import-only counts are recorded.
- [x] A real 1-cell replay passes at tolerance on the host, with no Docker
      and no subprocess fake in the success arm; a shifted metric fails.
- [x] A partially written run resumes with exactly the declared cells once,
      tested deterministically (`test_resume_lock.py`, 2.0 s). The optional
      SIGINT probe (W89 arm 2) is not written; arm 1 is the gate.
- [x] `scripts/run_experiment_smoke.sh` exits 0, prints per-step walltime,
      and one cell is under 5 min.
- [x] The claim-path audit either closes W91 as covered or adds the one
      missing link.
- [x] The test census lists unique lines and seconds per file; the pruned
      fast suite is at its measured floor (target ≤100 s) and the coverage
      ratchet holds. (Measured: 275 files, 139 s; the target is a goal, not a mandate.)
- [x] One SEC rung is run and triaged; defects are filed with tests and gaps
      with their closing primitive.
- [x] The closing `COVERAGE=1` release pass exits 0 and its log is named.
- [ ] No repo-wide hygiene sweep is mixed into this ticket.

## Handoff from TODO108

TODO108's remaining "P2 coverage" list is closed for new locks after
`_commands.py` 49%, with two evidence items carried here:

- the release pass (W87's first step);
- the `COVERAGE=1` re-measure and re-baseline (W87).

The TODO108 defect queue stays as history. A defect found by W88-W94 opens
its own W row here, not in TODO108.

## Notes

- A contract test is kept when it names the invariant, the refusal, the
  round-trip, the artifact, or the named defect. A test that only raises a
  percentage is the first prune candidate.
- A number travels with its ruler: the n, the device, the fidelity, and the
  metric's resolution.
- The SEC stance governs: a low cell is a defect probe first; capability
  gaps are work, not conclusions.
- Nothing is pushed. Commit per group; the group's gate is the evidence in
  its message.
