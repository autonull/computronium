# Experimenting methodology

How this repository decides an experiment, spends evidence on it, and records
the result. This is the single source for experimenting: the loop
(`comp loop`: explore → search → confirm stages), its rungs, the evidence
rules, the launch contract, the log template, and the rule for running a long
batch. The nouns are TODO135's: a **system** is a declared `Coordinate`, an
**experiment** is a system on a task with one seed and one training length,
and a **result** is one attempt recorded as one row in an ExperimentBatch
file. `AGENTS.md` carries one reference to this file.

A run's number belongs in its log and the plan, not here: the numbers below
are policy defaults (a budget share, a step count, a watchdog multiple) or
historical decisions recorded with their date, and a rule that needs a
measurement names where it lives.

## Stance

Be skeptical of low-performing experiments; this could indicate an implementation defect to fix.

**The north star: a failure is a defect or a hyperparameter, never a verdict —
until the system is clean and the power is adequate.** A run that scores low is
first a bug hunt, then a knob to optimize. That rule is binding, and it has one
guard, because a rule with no falsifier is a rule that cannot lose:

- **Before the system is clean**, a low result is *unattributed*. Do not report
  it as a negative, and do not report it as a coordinate either: name the defect
  or the knob and fix it.
- **A system is clean** when the primitive is implemented on that task, the pair
  ran, the row's system is the header's declared system, and the audit replays
  the verdict.
- **The power gate**: a null is a *negative* only when the design could have
  seen the frozen margin — `PairedComparison.mde <= margin`
  (`validation/preregistration.py`). Below that, the failure is unattributed, and
  the defect is the margin or the seed count, not the mechanism.

The gate reads the same interval the verdict reads, so it needs no second noise
estimate and a replay derives the same number. Effect sizes are quoted as
points above the task's own floor (`primary_pass_bar`, from the task's gate bar),
so a 1 pp effect on a 10-way task and on a 3-way task are not confused.

**Breadth is a gate, not the goal.** The claim path must span tasks (A3 is
transfer) and axes; the schedule comes from the coverage table
(`measure/report.py`: `coverage_entries`, ordered by `order_entries`), not from
a hand-kept tuple, so an untouched or thin task leads the next cycle
(`comp report --gate coverage` exits nonzero while legal pairs remain). A catalogue of
coordinates is the report's floor, never its peak: the finding is the
interaction — does an axis's advantage depend on geometry, dynamics or task
family — and it is pre-registered before the seeds that test it.

## The launch contract (binding, 2026-12-07)

The launch path is the one thing that must be boring. An hour of compute that
produced **zero usable contrasts** was not an algorithm result: it was seven
startup and lifecycle defects that every session rediscovered by running.

The supervisor is a **library component** (`computronium.measure.loop.Supervisor`),
not a probe script. A lane supplies only its decisions: the stage's command
line, the tasks, and the budget. A launch path rule that lives only in a probe
has no lock, and a launch path with no lock is rediscovered.

| # | The guarantee | The mechanism | The lock |
|---|---|---|---|
| L1 | **One owner** | the results directory's pid lockfile; a second supervisor refuses while the first lives, and a stale pid is taken over | `test_a_second_supervisor_is_refused` |
| L2 | **The supervisor owns its child** | the child is killed as a process group at its deadline; a normal exit leaves no orphan | `test_a_fake_child_runs_and_a_sleeping_child_is_killed` |
| L3 | **A loop preflights itself** | `doctor` failures stop the stage before anything is spent; an unwritable results directory refuses | `comp doctor` (exit code) |
| L4 | **Reports live beside the batches** | each pass writes md/json/html beside its ExperimentBatches in the results directory | `test_the_loop_writes_reports_not_tables` |
| L5 | **The schedule is recomputed, never stored** | coverage entries are scanned from the files each pass, so a resume cannot drift onto stale state | `test_the_scan_needs_no_rebuild` |
| L6 | **A stage refuses what it cannot pay for** | a confirm stage under its result budget names the short budget instead of spending | `test_a_claim_needs_fresh_confirmation_seeds` |
| L7 | **A timeout is a result row** | a worker killed at its limit leaves a `timeout` row with its cause; the batch continues | `test_a_crash_is_a_result_row` |
| L8 | **The child speaks unbuffered** | `PYTHONUNBUFFERED=1`; a killed child's partial output is in the log | the L2 lock |
| L9 | **The budget is spent results** | a refused draw spends no result; three failed parts stop the loop | `test_a_refusal_spends_no_measurement` |

**Launch rule:** a new launch path gets these nine locks before its first hour.
A whole pass runs with fake children in a fraction of a second, so a startup
regression fails in a test instead of in a session.

## Observability (binding, 2026-12-07)

**Every result row records its system, its metric, and a heartbeat — including
a row that fails.** Of 144 cells, 79 timed out and their records carried **no
box parameters**, so the question "what was it doing when it hung?" had no
answer. A silent failure is not evidence; it is a blind spot with a cost.

- A result row carries the metric name, direction, pass mark, `system`, the
  epochs actually run, the per-epoch curve and the walltime — on every status.
- A long run writes one progress line per experiment and a heartbeat file
  every 15 s from a thread in the child; the runner kills a job whose beat is
  stale (two missed beats) and writes the age in the row, as well as killing
  it at its watchdog.
- A failure names its `cause` and the system it was running.

## The raw data is always analyzable (binding, 2026-12-07)

**A missing comparison is a missing instrument, not a missing result.** When
the surface returned `0 contrasts`, the session first reported "nothing to learn".
That was wrong: the same 144 cells answered four questions in one read of the
raw records, and the answers were the most useful output of the hour.

Before reporting that a store/run/experiment "cannot be compared" or "produced
nothing", read the raw records and answer, in this order:

1. **The outcome census.** Every cell's `status.cause` and `defect`, counted.
   The 2026-12-07 hour: 79 timeout (55%), 27 unknown, 23 divergence, 13
   runtime error, 2 numerical. That is the run's first finding.
2. **Did the cell run at all?** `epochs_run`, `walltime_s`, the heartbeat.
   36 of 144 completed an epoch — the experiment was measuring the clock.
3. **The distribution per task.** Best, worst, median, and n, with the task's
   own ruler. This found the two `0.000` rows that were really 0.431/1.331 and
   0.067/0.516.
4. **The clustering.** Group the outcome or the number by each axis value.
   Timeouts were not uniform: `tile` 8/8, `conv` 4/4, `local_adam` 24/28,
   `gradient` 0/3, `graph` 0/18. That is a mechanism with a shape.
5. **The extreme cells, named.** The best and the worst cell in the store,
   with their box. The 0.972 split-MNIST cell was n=1 and unreplicated; the
   1.6×10¹⁰ divergence was two named credit×update pairs.
6. **The gap that produced the "cannot".** Name the missing instrument, its
   cost, and the cells it would unlock. Do not stop at the gap.

**Never write "no results" before 1–5.** A store with records has findings: a
distribution is a result, a failure census is a result, a divergence family is a
result. "Cannot compare" is a statement about the instrument; report it beside
the findings, never instead of them.

## The ruler belongs to the task (binding, 2026-12-07)

**A task's number is read with the task's own primary metric and direction.**
A regression task graded on `val_acc` prints 0.000 and hides a real gain: one
run's two best cells reported `0.000` on `pendulum_state` and
`synthetic_forecast` while their graded ruler was `val_loss` at 0.431 against a
1.331 bar and 0.067 against a 0.516 bar. Both cells were good; the report
said they were zero.

- The report, the surface, the frontier figure and the Pareto all read
  `payload["primary_metric"]` and its direction; `val_acc` is never a default.
- A cross-task table states the ruler beside every number, and never mixes two
  rulers in one column or one figure axis.

## A contrast needs a reference arm (binding, 2026-12-07)

**An axis contrast compares a treatment cell with a reference cell at the same
task, fidelity, and box.** Leaving the reference to policy sampling produced
**0 contrasts from 27 passing cells**: the search drew 3 gradient cells in 144,
all on one task. A surface with no reference is a catalogue of coordinates.

- The search reserves one reference cell per task at the task's box before it
  explores; `gradient` is the base component of the digital substrate.
- A contrast whose pair differs in more than one axis is dropped: it is not an
  axis's effect.

## A fixed seed set per box (binding, 2026-12-07)

**A box's seeds are `0..n-1`, not master-derived.** Master-derived seeds gave
226 boxes over 29 seeds: no two boxes shared a seed, so no paired comparison
existed and the interval had to be unpaired. Pairing is a design property, not
an analysis choice.

## A hypothesis is a pre-registration (binding, 2026-12-07)

**A hypothesis that names an objective the run cannot measure is a finding, not
a traceback.** `H4_plasticity_catastrophic_forgetting` declared
`forgetting_rate`; no measurement produces it (`objective_metric` raises by
design), and the loop printed the same traceback every cycle. The entry is
classified `not_measured` in the coverage report, with its reason, beside the
results.

## Running a batch

- **Run walltime**: a single foreground command runs **≤5 min** with streaming
  output (never pipe a long run through `tail`/buffering). A longer run goes to
  background before launch: `nohup uv run comp … > logs/<name>.log 2>&1 &`, and
  is polled at ≤2-min intervals against a pre-registered kill time.
- **A run's cost is measured, not assumed**: a run that overran its cycle
  budget ran **7+ minutes at 99% CPU** in one run. The watchdog is `2 ×` the
  measured pilot, per rung; the deadline is injected into the worker, not
  checked between experiments.

## The Suspicious Experiment Cycle (SEC)

**Name:** SEC — Suspicious Experiment Cycle
**Status:** working framework for a general validation methodology; this repo is the first case study.
**Principle:** Every run answers a decision. Be skeptical of low performance, but
a defect is a claim that needs a named mechanism and a test; otherwise a low cell
is a coordinate result, not an algorithm verdict. Spend the cheapest evidence
that can decide the question, and stop when the decision is determined — not when
an arbitrary clock expires.

**Capability first (binding amendment 2026-11-17).** The deliverable is the
system's ability to do something it could not do before: a new primitive, a new
task family, a constraint met. A measurement that ends in a negative is not a
deliverable; a **defect** is, because fixing it widens the system. A low cell is
therefore a **defect probe** first, and "refused" is only a statement about a box
(infeasible at this geometry, or over budget), never a verdict on a mechanism. A
mechanism may be parked as a **capability gap**: the primitive or feature that
closes it, its cost, and the task family it unlocks. That row is work, not a
conclusion. A measurement verdict is never final for a mechanism; a fix attempt
is the next rung. **Every rule here is a default:** a named reason and a working
capability override it; write the reason where the number lives.

**When to use:** Any validation with multiple algorithm/architecture combinations where "doesn't work", "is broken", and "is unoptimized" are live possibilities.

**Scope: capability → tuning → comparison.** The validation phase produces a
**capability map**, not a leaderboard. Tune each rule to its best declared box,
then compare at matched boxes: an under-tuned comparison is not evidence, and a
low cell is a defect probe first. A comparison is made after tuning, never
instead of it.

**Exploration and confirmation are two loops.** The map is explored adaptively:
unequal effort is allowed because it is search. A claim is confirmed at fixed
effort: pre-registered, paired seeds, matched systems. Exploration records never
enter a confirmation's interval; a confirmation runs at its frozen header's
systems on data the exploration did not use. The wall between them is the
fairness mechanism, not a promise.

**A claim needs two records.** The defect probe cleared its named test (parity,
positive control, or mechanism removal) and a tuning record at the arm's best
declared system. An open defect debt or tuning debt leaves the result
descriptive, not a claim.

**The SEC decision loop (no wall-clock target):**

0. **DECIDE** — Write the decision, the two actions, the error costs, and the
   stop rule. If the decision is "X beats Y", it is competitiveness and needs
   matched boxes; if it is "is this wired?", it is validation.
1. **FALSIFY CHEAPLY** — Start at the lowest rung that can decide. Climb only
   while ambiguous. Never run a more expensive rung to confirm a cheaper
   definitive result.
2. **TRIAGE** — Classify: **defect** (named mechanism + failing test),
   **capability gap** (the primitive/feature that closes it + its cost + the task
   family it unlocks), or **coordinate result** (record the box). A low number is
   none of these until triage says so. "Refused" is a box statement
   (infeasible, or over budget); it never closes a mechanism. A stored
   refusal is retired with the rule that made it: when `refusal_for` no longer
   refuses the pair, the loop queues the legal pair again and the coverage
   gate counts the old refusal as unfinished until it is retried. A legal
   `blocked` (instrument kill) or `unattributed` (error/timeout with no scored
   ok row) entry is unfinished too: the gate counts it, and the loop retries it
   once while the latest attempt predates the current code; a repeat failure
   under the current code is a live defect or capability gap, not a permanent
   blocked row. For run-level symptoms (task count, fidelity count, worker
   crashes, dedup), use `comp report` — its failures view names each
   cluster's state: **live** legal failures, **resolved** clusters with a
   later ok row, and **expected** illegal refusals (a box statement, not a
   live failure). Its findings count only live legal clusters; its tests
   view names the fix outcomes.
3. **FIX** — Only a named defect. Correctness or infrastructure, never a knob
   sweep: tuning belongs to the ladder, not to the fix. If the cause is not
   found before the rung watchdog, file the symptom with a failing test and stop.
4. **VERIFY** — The fix must move the cell or the failing test. Moving neither
   is not a fix.
5. **RECORD** — Commit the decision, rung reached, stop reason, box, and cost;
   write the measured number where the mechanism lives (constraint comment,
   identity card, lock docstring), not only in the log. `unconcluded` is allowed
   only before a claim is staked; after a claim, a negative is a coordinate
   result or a capability gap.

**The rung ladder (cheapest falsifier first).**

| Rung | Decision | Test | Verdict / next | Cost model |
|---|---|---|---|---|
| 0 | Is it wired? | static checks + 1 step: positive control, shapes, label channel, non-zero update, compatibility | defect → triage; clean → rung 1 | seconds |
| 1 | Does it train? | 1 epoch / 1 seed | failure → defect; above chance → rung 2 | measured pilot × 1 |
| 2 | Is it viable across its knob? | 3-point ladder, 1 seed each + 1 confirmation seed at the best point | best point above chance → **provisional** coordinate; all fail → defect or capability gap | measured pilot × 4 |
| 3 | Is the effect real? | pre-registered `n_max`, paired CI | CI decision or `n_max` → claim/coordinate | measured per-seed × n |
| 4 | Is it competitive? | matched boxes at each arm's best declared point | pre-registered threshold → competitive verdict | budgeted HPO |

Rungs 0–2 are **mandatory** for a new rule **or a new composition** (a matched
arm that changes which mechanism runs, even if every primitive exists): they are
the minimum fair chance, not optional HPO. Rung 3 is the first rung that may
carry a claim; it reports **equivalent / superior / inferior / inconclusive**,
and `inconclusive` at `n_max` is a coordinate result, not a claim. Rung 4 is
competitiveness and requires each arm at its best declared box. VoI decides
promotion beyond rung 2, not whether a new rule gets rungs 0–2.

Repo example for a screening run: `uv run comp measure --task <task> --epochs 1 --one-axis --seeds 1 --device cuda`, or `comp fix --test <path> --systems <file>` for a single-system check. The result row's key is its identity.

**Stopping rule.** Promote only while the decision is ambiguous and
`P(next rung changes the decision) × cost of a wrong decision > cost of the rung`.
The rung ladder is the cheap approximation of that rule. A definitive outcome
(defect, capability gap, coordinate, or claim) stops the loop; otherwise promote.
Record the stop reason: `verdict`, `watchdog`, `superseded`, or `n_max` — never
the minutes.

**Watchdog, not timebox.** Rung cost is `fixed startup + pilot × rung size`; kill
a rung 0–3 at `2 ×` that measured cost. A cell with no pilot uses the
environment's 5-min foreground cap as a **bootstrap cap**: measure that first
run, then set the 2× watchdog. A rung that exceeds its watchdog is a cost-model
defect or a bad cell: kill, record, re-price. Rung 4 uses the pre-registered HPO
budget, not a per-run clock. Do not use a global 5/10/25-minute budget as the
primary control; the watchdog is a safety cap, not the methodology. A long run
(rung 3+) needs a named claim, a box, a pre-registered `n_max`, and a stop rule;
otherwise it is not a run, it is a budget leak.

**Error control.** Screening (rungs 0–2) may stop freely. A claim (rung 3) must
use either a pre-registered `n_max` with a fixed-n CI and no peeking, or a
sequential/always-valid confidence sequence. Never stop a fixed-n comparison
early and report its CI as if it were sequential. `confidence_sequence` is the
primitive: each look is a two-sided interval at `1 - alpha / (2 * looks)`, the
union bound holds the whole sequence at `alpha`, and `looks = 1` is the
fixed-n interval read once at the data's length. A confirm batch declares
`looks` in its frozen header and stops at the first look whose interval
clears the margin; a batch whose interval never clears it spends the frozen
`n_max` and says `stop_reason = n_max`. `SequentialComparison` is the one
reader: the verdict, the power gate (`resolves`, from the same boundary's
width) and the early stop cannot describe three instruments.
A confirm header is frozen (`freeze_confirm`) **before** the first
seed: a margin frozen with its result is **post-hoc** and cannot carry a claim.
A gate is a predicate the repository evaluates (`comp report --gate coverage`,
`comp report --gate decision`, `comp loop --gate coverage` — exit codes), not a
sentence a session asserts; if
it cannot be run as a check with an exit code, it is not a gate.

**Claim hardening (binding amendment 2026-12-02, TODO115).** A rung-3 claim is
expensive and fixed-n, so it gets five cheap safeguards; the seed floor and the
knob guard are hard, the rest are defaults a named reason may override.
- **Direction before claim.** A claim is preceded by a fidelity pilot at L0/L1
  (≤5 epochs), one seed per arm, at the same box. The pilot reports the effect
  direction; a direction ≤0 records a coordinate and does not launch the claim.
  The pilot is another box and never replaces the claim.
- **Five seeds and spread.** Five is the claim floor. The verdict carries mean,
  CI, minimum and maximum; a single-seed ladder can choose a knob that the seed
  spread does not support.
- **Smoke is a real cell.** A dry run checks the plan only. The smoke runs the
  full builder, evaluation, box comparison and store write at one epoch; a missing
  axis or a self-comparing box check can survive every dry run and fail only in a
  real cell.
- **A beating cell, not a tail line.** A cell writes its corpus record and one
  progress line per cell, and its beat thread writes a file every 15 s; the
  runner kills a child whose beat is stale (two missed beats) and names the
  age in the row. The wall-clock watchdog still caps the run, so a heartbeat
  that fires cannot extend a cell past its watchdog.
- **A knob must reach the law.** A pilot's treatment is composed, not asserted:
  if the treated law's `reads` does not name the knob, both arms are the same
  cell and the pilot refuses it as a defect. Declare the knob at the box that
  selects it (TODO115 P6: `adaptive_feedback` without `learned_feedback` was a
  phantom, and its flat pilot was a defect, not a coordinate).

**The tuning ladder (minimum fair chance).** Before a cross-credit comparison,
each rule gets its best declared box:

- one legal completion on one cheap task;
- a **3-point ladder** on its primary knob (lr, γ, `readout_error`, settle
  steps), 1 seed each, plus one confirmation seed at the best point;
- its label channel declared (`error_blind`, `readout_error`, ...);
- a non-zero update and above-chance val_acc at the best ladder point
  (**error-blind credits are exempt**: chance is their contract; viability is a
  non-zero update, not accuracy).

No point above chance → triage as defect or capability gap, not an algorithm
verdict. Best point above chance, confirmed on one more seed → that is the
coordinate for a matched comparison. The ladder is **not** competitiveness HPO:
3 points, 2 seeds at the best point, one cell, recorded as a range, never as a
claim.

**Defect triage (before a verdict).**

| Signal | Check | If it fails | If all pass |
|---|---|---|---|
| val_acc ≈ chance | label channel? pseudo-grad norm > 0? act/param counts match? | defect (name mechanism + test) | coordinate result (box) |
| No update | credit dispatch, shape, phase | defect, or the capability that removes it | — |
| Crash | shape/compatibility | defect + the primitive that removes it | — |
| High variance | settle convergence, seeds | coordinate result; n insufficient | — |
| Gate PASS at chance | gate has no metric bar | gate defect | — |

A defect is only a defect if fixing the named mechanism changes the cell or
fails a test. Otherwise it is a coordinate result.

Error-blind credits (`homeostatic`, `temporal_trace`) never fail on accuracy:
triage them on a non-zero update and their declared contract, not on val_acc.

**SEC invariants (universal).**

1. **Decision first.** No run without a stated decision and stop rule.
2. **Cheapest falsifier first.** A cheap rung that decides stops the climb.
3. **Stop when decided.** Evidence, not wall-clock, ends a rung; claims use
   sequential or fixed-n-with-no-peeking error control.
4. **Every negative names a defect, a capability gap, or a coordinate result.**
   A refusal is a system statement (infeasible or over budget), never an
   algorithm verdict; a mechanism that cannot train is a defect until a fix is
   tested.
5. **The system is part of the result.** No point estimate without its scope.
6. **Breadth before optimization.** Map viability first; HPO is successive
   halving/Hyperband under a total budget, not a per-run clock.
7. **A watchdog is a safety cap, not a budget.** It is priced from a measured
   pilot.
8. **Record the decision, rung, stop reason, and cost.** Time is an outcome.
9. **Error control scales with the claim.** Screening controls cost; claims
   control error.
10. **Measurement identity is reproducibility.** Seed, key, and replay hash travel
    with the number.

## Operator rules (binding, 2026-12-07)

The session's own errors cost more than the code's. They were avoidable:

- **Never `pkill -f <pattern>` when the pattern appears in your own command
  line.** It kills the shell that runs it, and the tool reports "gave no exit
  code", which reads like a broken environment. Kill by pid, or use a pattern
  that cannot match itself (`[t]odo123_loop`).
- **Read the loop's own files** before reporting that something is not running:
  the supervisor lockfile (the owning pid) and the latest pass report
  (md/json/html beside the batches).
- **Prove a kill before relaunching**: `ps -p <pid>` after the kill. A relaunch
  over a live orphan fights the supervisor lockfile and produces a second,
  silent run.
- **A dispatcher that cannot be proved dead is a dispatcher that is still
  writing.**
- **`pkill` of a supervisor is not a stop**: the child follows only if the
  supervisor owns it (L2).

## What worked (keep)

- **The rung ladder.** Cheap rungs first decided the question every time; the
  expensive rung never should have run first.
- **The power gate from the verdict's own interval.** It correctly marked
  `local_contrastive`'s +0.058 as a defect probe, not a negative: the design's
  MDE was 0.087 against a 0.010 margin.
- **`primary_pass_bar`.** It made a 1 pp effect on a 10-way task and on a 3-way
  task comparable.
- **The coverage order.** It chose untouched tasks first, which is the only
  reason the hour covered six task families instead of six views of one.
- **The defect patterns table.** Every crash in this session matched a row:
  `Domain(8, 8)`, `one_hot`, and the divergences.
- **Question Excluded Possibilities.** It named the alternatives a fix should try
  before calling a mechanism unfixable.
- **The probe convention.** Throwaway scripts under `scripts/probes/`, with a dry
  run and measured numbers in the docstring, kept the campaign path clean.
- **The loop supervisor as a tested library.** Its locks run fake children in a
  fraction of a second, so the next startup regression fails in a test.

## Never

- Accept "this algorithm doesn't work" without the tuning ladder, triage, and a
  tested fix.
- Record a verdict that closes a mechanism: a low cell is a defect probe.
- Gate a primitive behind a negative measurement: primitives are admitted by the
  capability they add.
- Use a wall-clock budget as the primary stop rule (the watchdog is a safety cap).
- Run a cell without a measured cost model (the watchdog is 2× that model).
- Stop a fixed-n comparison early and report its CI as sequential.
- Climb a rung after a cheaper rung has decided the question.
- Report a result without its rung, stop reason, and cost model.
- Report a number without its ruler: `val_acc` on a regression task is a defect.
- Compare two systems without a reference at the same system.
- Run a launch path without its nine locks.
- Skip the positive control gate.
- Commit without targeted tests passing.
- Freeze a confirm header with its result known and call it pre-registered.
- Close a gate in prose when the repo has no check for it.
- Use `ProcessPoolExecutor` on single GPU.
- Price waves from an L0 positive control.
- Hardcode task names in execution paths.
- Let auxiliary NaNs discard valid cells.
- Run with `convergence_threshold < 1e-3` for energy_min.
- Accept `max_steps=30` default for energy_min.
- Close a ticket that landed a capability or fixed a blocking defect on "no number moved".
- Call a result "met" when it sits within 1 σ of its threshold.
- Rank credit families on an under-tuned comparison.
- Call a low cell evidence for/against an algorithm before the defect probe and the fix.
- Call something a defect without a named mechanism and a failing test.
- Use "unconcluded" as a permanent verdict after the ladder has run.
- Report a point estimate without the system it is conditional on.
- Tune a knob to make a run pass before the triage verdict.
- Relaunch a loop before proving the previous supervisor is dead.
