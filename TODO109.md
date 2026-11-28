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

Non-goals, so they are not rediscovered:

- **No new CLI/report coverage locks** after `_commands.py` 49%. The
  operator surface is adequate; the experiment path is not.
- **No per-session ruff groups.** One hygiene pass with a named scope
  (W93), not a session per rule.
- **No Docker tests** (TODO108 D7). A host replay is the test.
- **No repo-wide coverage chase** until the `COVERAGE=1` re-measure (W87).
- **No new claim.** The 0.277 block is closed; a second credit family is a
  new claim with its own pre-registered box.

## State at handoff (2026-11-28, session 18)

| Gate | State |
|---|---|
| release | the session-18 pass is in flight (`logs/local_gates_session18.log`); the first session records its exit code |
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

W88-W91 test these four. W92 makes the suite cheaper without losing the
contracts that protect them.

## Test budget and admission rule

The suite is a budget, not a scoreboard. These rules keep it from growing
back after W92:

- **Fast tier cap: 100 s and ~2,600 tests** measured after the W92 prune.
  The cap is the rule; a new fast test either stays under ~1 s or replaces
  one. The release and experiment tiers are not capped by this number.
- **A test over 10 s is not fast.** It lives in the release tier or the
  experiment smoke, and it says why in its docstring.
- **Admission test**: a new test names the contract, refusal, round-trip,
  artifact or named defect it guards. "It raises coverage" is not a reason.
- **Collection is a tax.** Optional heavy imports (plotly, pandas, sklearn)
  stay function-local in test files; every worker pays a module-scope
  import.
- **The coverage floor is the guard, not the test count.**
  `configs/coverage_ratchet.json` must hold after a prune; the prune is by
  unique lines from the census, never by guessed value.
- **`-n 4` stays.** The wall is the schedule and its long poles; more
  workers add contention, not throughput. Pruning is the lever.
- **One real test beats ten branch locks.** When a branch lock and an
  end-to-end test assert the same contract, keep the end-to-end test and
  the cheapest refusal.

## Work blocks

| # | P | Block | Decides | Budget |
|---|---|---|---|---|
| W87 | 0 | Evidence: release, coverage re-measure, test census | the numbers the rest of the ticket is ranked by | one release pass + 15 min |
| W88 | 1 | A real replay on the host | a run reproduces, not a stub | < 20 s, one session |
| W89 | 1 | Interrupt and resume | a killed run leaves no duplicate or gap | < 30 s, one session |
| W90 | 1 | Experiment smoke and cost probe | one cell and a 10-cell campaign fit the budget and leave artifacts | one session |
| W91 | 2 | Claim path from a campaign's records | a verdict and a claim-eligible cell come from the records | < 30 s, one session |
| W92 | 2 | Test census and prune | the fast tier stays coherent for less wall | one session |
| W93 | 3 | One hygiene pass | legacy static debt moves once, not per session | one session |
| W94 | 3 | One SEC rung | the tree can do something it could not before | one session |

### W87 — Evidence first: release, coverage, census

**Symptom.** The coverage ratchet is dated 2026-11-27. Since then 1,123
statements were deleted (the duplicate reporters) and roughly two thousand
were covered (deployments, CLI, replay, analysis). The ratio is unknown;
the fast suite's selection is a measurement from the same stale run.

**Fix.** Run `COVERAGE=1 scripts/run_local_gates.sh` once on the final tree.
From its coverage database and `--durations=0` log, run
`scripts/probes/probe_fast_suite.py` with a 120 s target. Publish:

- the union and per-test split (`31,446` test-executed vs `29,215`
  import-only at the session-7 measurement);
- the 20 files with the most seconds per unique line;
- the files with zero unique lines, split into artifact producers (keep)
  and pure checks (prune candidates);
- the re-baselined `configs/coverage_ratchet.json`.

**Verify.** The ratchet config names the new population and date; the probe
writes the new `configs/fast_suite.txt`; the release log is named in the
commit. No new lock is added before this lands.

### W88 — The replay test must run a real replay

**Symptom.** `_repro.py` is 87% covered, but the success path replaces
`subprocess.run` with a fake that copies a store. The comparison logic is
locked; the claim that a real run reproduces is not. D7 keeps Docker out,
so the host path is the one that must be proven.

**Fix.** Build one store from a tiny CPU spec through `comp run` (digits,
L0, 1 seed, 1 epoch, batch_limit 2, deterministic). Persist the spec. Run
`comp repro` on it and assert exit 0 with every comparable metric within
tolerance. Run it a second time and assert the same result. Keep the
shifted-metric case as the failing arm.

The test is an integration check, not a fast-tier test: mark it, keep it
under ~20 s, and name it in the release tier.

**Verify.** Deleting `deterministic=True` from `_replay_spec`, or removing
the task from `_measurement_identity`, must fail the test. If the real
replay fails, that is the defect the ticket exists to find; do not relax
the tolerance to make it pass.

### W89 — Interrupt and resume the same run

**Symptom.** `comp run --run-id` is the resume path; the store upserts on
`(cell_key, seed, fidelity, task)`. No test kills a run and relaunches it.

**Fix.** Launch a 4-cell spec in a subprocess, wait for the first record,
send SIGINT, then relaunch with the same `--run-id` and store. Assert the
final store holds each declared cell exactly once, the run is `completed`,
and the second launch measures only what the first did not.

**Verify.** A duplicate row or a missing cell fails. Do not assert an exact
walltime; assert the cell set and the run status.

### W90 — One experiment smoke, one cost table

**Symptom.** The release is ~62 min and the fast suite is 132 s, but the
experiment loop's own cost is not a gate. The ≤5 min cell rule is written
in `AGENTS.experimenting.md`; nothing measures it.

**Fix.** Add `scripts/run_experiment_smoke.sh`:

1. one cell (`digits`, L0, 1 seed, 1 epoch, batch 2, CPU) → one record;
2. a 10-cell campaign → `comp coverage`, `comp report`, `comp repro`;
3. assert the artifacts exist and the commands exit 0;
4. print per-step walltime and peak RSS; exit non-zero on any missing
   artifact.

Run it before a claim, not in the fast tier. Add a probe for 1/10/40 cells;
record the table (device, walls, RSS) in the plan. If the smoke is under
5 min, add it to the release as a named step; otherwise it stays a manual
pre-claim gate.

**Verify.** A missing artifact fails; the printed wall for one cell is
under 5 min; the 40-cell campaign is budgeted from measurement, not guess.

### W91 — The verdict and the claim from the records

**Symptom.** Gate, claim eligibility, and the report are locked piecewise.
No test starts from a campaign's records and follows one record to a gate
verdict and a claim-eligible cell.

**Fix.** A two-arm, one-seed campaign with a known difference. Assert:

- the gate verdict for each record is the one its payload and status imply;
- the claim-eligible set excludes the single-seed arms;
- the report's line names the seed floor and says INSUFFICIENT, not "no
  effect";
- raising the seed plan changes the eligibility, not the measured value.

**Verify.** A verdict that is copied from a payload field instead of
derived from the registered rule fails the test.

### W92 — Test efficiency: measure, then prune

**Symptom.** The fast suite is 230 files / 2,706 tests / 132 s. Session 7
found 113 of 342 files cover no unique line. Sessions 12-18 added ~250
tests, many on the operator surface; the wall rose 101 → 132 s.

**Tactics, in order of measured saving:**

1. **Move > 1 s operator tests out of fast.** The report/CLI locks are
   release evidence, not "is the machine coherent". Keep one refusal test
   per command in fast; move the format matrix to release.
2. **Merge per-branch refusals into one parametrized test per command
   family.** Same assertions and coverage; less collection and fixture
   setup.
3. **Use one module-scoped store/spec fixture** for read-only tests; build
   the DuckDB file once per file, not per test.
4. **Delete zero-unique-line pure checks** from the census. Keep demos,
   figure locks and capability floors: their value is the artifact or the
   floor, not the line (TODO108 W65).
5. **Deduplicate cross-tier contracts.** A contract asserted in unit,
   property and release is one contract; keep the cheapest tier.
6. **Keep optional heavy imports function-local** in test files so
   collection does not pay for plotly/pandas in every worker.

**Target.** Fast ≤ 100 s after the first prune; ≤ 60 s only if the
experiment loop needs it. The aggregate coverage must not fall:
`COVERAGE=1` and the ratchet are the guard, and the prune is by unique
lines, not by guessed value.

**Verify.** The new fast log names the wall and the test count; the
coverage ratchet holds (or rises and re-baselines in the same commit); no
contract test named in TODO108 was deleted.

### W93 — One hygiene pass, not a session per rule

**Symptom.** Ruff 468 and pyright 2,460 are legacy. Per-session group
retirement moves a cosmetic number while experiment tests wait.

**Fix.** One pass with a named scope: experiment- and test-facing modules
first; archived code stays excluded; pyright repo-wide once to classify
(not to fix all 2,460); the remaining ruff groups in one commit that names
the rules. Re-baseline both ratchets in that commit with the scope written
beside the number. No feature work mixed in.

**Verify.** Both ratchets lower once; the experiment-facing findings are
fixed, the legacy remainder is classified with its scope; no behavior
change.

### W94 — One SEC rung, the real readiness test

**Fix.** Pick one new composition or primitive. Run rungs 0-2 from
`AGENTS.experimenting.md`: one-step wiring, one epoch/seed, a 3-point
ladder. Triage every low cell as defect, capability gap, or coordinate.
File the gaps with the primitive that closes them and its cost.

**Verify.** A rung-0/1 test, a recorded cell, and a triage row. This is the
test W88-W91 exist to make possible; if the rung is blocked by the loop,
the loop is the defect, not the primitive.

## Order and budget

| Session | Blocks | Artifact |
|---|---|---|
| 1 | W87 | release PASS log, coverage baseline, test census |
| 2 | W88 + W89 | real replay and resume locks |
| 3 | W90 + W91 | smoke script, cost table, claim-path lock |
| 4 | W92 | pruned fast list, wall ≤ 100 s, coverage held |
| 5 | W93 + W94 | one hygiene commit, one SEC rung and triage |

## Acceptance criteria

- [ ] `scripts/run_local_gates.sh` exits 0 on the final tree and the log is
      named in the commit.
- [ ] `COVERAGE=1` is re-measured once; the ratchet baseline is current; the
      per-test/import-only split is recorded.
- [ ] A real 1-cell replay passes at tolerance on the host, with no Docker
      and no subprocess fake in the success arm; a shifted metric fails.
- [ ] A SIGINT run resumes with exactly the declared cells once.
- [ ] `scripts/run_experiment_smoke.sh` exits 0, prints per-step walltime,
      and one cell is under 5 min.
- [ ] The test census lists unique lines and seconds per file; the pruned
      fast suite is ≤ 100 s and the coverage ratchet holds.
- [ ] One hygiene pass has lowered the static ratchets once, with a named
      scope.
- [ ] One SEC rung is run and triaged; defects are filed with tests and gaps
      with their closing primitive.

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
