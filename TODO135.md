# TODO135 — measure: ExperimentBatches of experiments, full search, continuous loop

> Replaces `computronium/lab/` (33 modules, ~13.6k lines, 27 commands)
> with `computronium/measure/`, built to do one job continuously:
> **measure every legal system on every task it can run on, fix what
> fails, tune what works, confirm what survives — and print the
> evidence at every step.**

## Words used here

The nouns for measured things. Each is defined once here; other words are ordinary English or code names.

| word | means |
|---|---|
| **System** | six choices (substrate, geometry, dynamics, plasticity, credit, update) plus their numeric settings. In code this is `experiment.schema.Coordinate`. A system alone cannot be run. |
| **Experiment** | one system, on one task, with one seed and one training length (epochs/fidelity). In code: a `Coordinate` plus a `Schedule`. This is the smallest runnable unit. |
| **ExperimentBatch** | one file of experiments done together: a header row (what was declared, the seeds, the kind, the max number of results, the code version) followed by one result row per attempt. An ExperimentBatch never mixes code versions. |
| **Result** | one attempt at an experiment, recorded as one row. A retry after a crash is another result for the same experiment; a retry after a code fix goes in a new ExperimentBatch. |
| **Metric** | a task's measured number, its direction (higher or lower is better), and its pass mark. Each task has one primary metric. |

There are no stored comparisons, issues or verdicts. A defect is a named
mechanism plus the failing test that proves it; a fix is proven by that
test passing plus a green experiment in a new ExperimentBatch.

## Decisions (grilled 2026-12-11)

| question | decision |
|---|---|
| What code survives? | `computronium/experiment/` `schema/`, `legality/`, `registry/task_registry` and `kernel/` (`evaluate_cell`, `compose_cell_system`, `search_space.task_refusal`). They already hold the single copy of: which systems are legal on which tasks, every numeric setting's range, each task's metric, and the one training path. Measure imports them. |
| What is stored before running? | The ExperimentBatch header row. Nothing else: no plan table, no comparison table. No result can be written into an ExperimentBatch without one. |
| Comparisons | Not stored. A comparison is a calculation over results (matched by seed), done in reports when asked. |
| Claims | Only ExperimentBatches of kind `confirm` may support a claim, and only through the checks below. Freshness is checked by scanning earlier ExperimentBatch files, not by trusting timestamps. |
| Search | The full space: every choice on all six axes, and every numeric setting the chosen system accepts, with ranges from the declared domains. The search's own state (Optuna) lives in the ExperimentBatch file. The budget is a number of results, not minutes. Any other program can instead write a list of systems and call `measure` — the results and their identity are the same whoever chose the systems; only the header records who proposed them. |
| After a fix | A new ExperimentBatch. Every ExperimentBatch records its code version (git commit + uncommitted code changes + library versions + device) and refuses results written under a different one. |
| Defects | No defect table. The named mechanism plus its failing test are the record; `comp fix` re-runs that test plus probe experiments in a new ExperimentBatch. Failures nobody has explained yet are result rows, listed in reports grouped by cause. |
| Old lab data | Frozen on disk, never read by measure, never deleted here. Measure starts empty. |
| Workers and node | Worker processes with time limits, a supervisor for long jobs, and the HTTP node are kept, ported slim. Pushing commits to nodes (`update`) landed 2026-12-12, superseding the original "dropped until a multi-node setup needs it"; multi-node task assignment remains open (see Remaining). The dashboard's separate DuckDB store was removed with DuckDB on 2026-12-12; the measure dashboard is the only dashboard. |

## Why the previous draft of this page was wrong

- It stored experiments as *pairs* (one control system, one changed
  system). A pair is only the final confirmation step. The real work —
  checking every system on every task, walking numeric settings,
  searching, fixing failures, pooling results across tasks, finding
  two-choice combinations that work — is not a pair.
- It forbade running the same experiment twice, which made the
  post-fix re-measure it requires impossible.
- Failed results carried no metric, no progress curve and no
  explanation, so a failed hour could not be analyzed afterwards.
- Its size budget hid most of the system it depended on.
- It had no answer for three things that decide whether results mean
  anything: thousands of comparisons at once produce false positives;
  repeating a measurement on a fresh set of seeds often disagrees
  with the first set; and nobody had said how the *next* question is
  chosen. Storage alone produces no reports.

## The model

```text
which systems are legal where, every numeric range, every task's metric
        (from computronium.experiment — imported, not rebuilt here)
                          │
System ──can it run on this task?──► yes | no (reason)
                          │
ExperimentBatch file: header row + one row per result        code version on every ExperimentBatch
                          │
Reports and the loop scan all ExperimentBatch files directly (no index to go stale)
                          │
Reports + dashboard: counts · comparisons · best systems · coverage · failures · tests
                          │
Loop: coverage table (top entries first) → run the cheapest deciding
ExperimentBatch → report → repeat
```

The best measured system for a task is a question (`best(task, metric)`
over successful results; the first legal system when nothing is measured
yet). It is not a file. Every ExperimentBatch that measures a task also
includes that task's reference system — the task's starting system (the
base choices adjusted to the task's shapes; if the legality code refuses
it, the first legal system in registry order) —
measured on that task in the same ExperimentBatch (in an every-option
scan, the starting system is that reference). A comparison therefore
always has its anchor in the same file.

### One code version per ExperimentBatch (the load-bearing rule)

Each ExperimentBatch records its code version. Writing a result under a different
code version is refused with one line: *start a new ExperimentBatch*. Documentation
and test-only changes do not change the version; changes to dependency
declarations (`pyproject.toml`, `uv.lock`) do, even with no code change. A fix always changes
it, so data before and after a fix can never sit in one ExperimentBatch, and a
report never has to guess which rows are comparable. Retries inside one
code version (a crashed worker, a timed-out result) are extra results of the
same experiment; only the first successful result counts as the measurement.
Code versions expire *claims*, not knowledge: a result measured under an
older code version remains usable exploratory evidence, labelled with the
version that produced it. The coverage table therefore records which
version classified each entry, and an entry is measured again only when
code relevant to it changed since (the diff between the two versions
touches its axis's code) or when a later stage needs it. Confirmation,
by contrast, always happens inside one ExperimentBatch under one code
version, with starts-up results from that same version.
The header row is written once when the ExperimentBatch is created and
never updated, and result rows are append-only. A header that could be
edited afterwards would prove nothing about what was declared beforehand.

## How results are allowed to become claims

Three kinds of ExperimentBatch, declared in the header before anything runs:

| kind | used for | seeds |
|---|---|---|
| `explore` | first checks, short experiments, setting walks, one-axis changes, every-option scans | `0..n-1`, the same for every system, so results can be paired by seed |
| `search` | tuning systems before any claim | recorded in the header; never reused for confirmation of the same systems |
| `confirm` | the final measurement behind a claim | listed in the header; at least two disjoint lists, none used by any earlier ExperimentBatch for the same system on the same task |

**The measured number.** A `confirm` ExperimentBatch freezes, before its first
run: the task's primary metric and direction, the smallest effect
worth claiming (the margin: at least 1 percentage point, or one
resolvable unit at that metric), the error rate (alpha), the systems
compared, and how many seeds per list. Later changes to the task
registry do not move a claim already frozen. Effects are printed in
metric units and in percentage points above the task's chance level.
Only the primary metric can carry a claim; other metrics are
exploratory.

**Confirmation seeds.** One list of seeds is not enough: measured
results on a fresh seed list often disagree with the first list, beyond
what the first list's own uncertainty suggests. A claim therefore needs
the same direction of effect on at least two disjoint confirmation
seed lists, the combined uncertainty interval clearing the margin, and
the disagreement between the lists printed. The number of seeds per
list is chosen so the smallest detectable effect is below the margin,
using the variance of earlier results for the same systems — or, if
there are none, a first measurement round at confirmation conditions
run as `explore` first (the floor of 5 per list is a house rule, not
statistics). Identical results on every seed carry no information and
can never support a claim or a negative result.

**No peeking.** The seed count is fixed in the header. Until every
list is complete at exactly that count, no claim may be reported;
interim reports print the count reached and the current smallest
detectable effect. A tested sequential-stopping function exists
(`validation.statistics.sequential_decision`, 2026-12-12) and confirm
sizing already uses it pre-freeze (post-6 row 4: sized lists freeze in
the header as `seed_sizing`). Frozen lists stay fixed-count and every
claim check is unchanged; adopting planned looks inside the frozen
claim checks remains open (see Remaining).

**Many comparisons at once.** Scans make thousands of comparisons;
applied naively, some will look significant by chance. Scan results
are descriptive only, and tables of exploratory comparisons print
q-values (Benjamini–Hochberg) beside p-values. A `confirm` ExperimentBatch
declares one main comparison (or a named set with the error rate split
among them). Pooling an effect across tasks additionally requires the
tasks to agree: Cochran's Q and I² are printed, and if I² > 0.5 the
reported result is "the effect depends on the task" — not a failed
average.

**Checks before a claim.** A comparison may be reported as a claim
only when all of these hold in its ExperimentBatch file. Freshness is
checked by scanning every earlier ExperimentBatch file at report time —
the scan is the record, and there is no index that could be stale and
miss an earlier use of the confirmation seeds.

- the reference system ran successfully and beat the task's pass mark
  (a reference at chance level makes the comparison descriptive only,
  labelled `[at chance]`);
- every selected result has status ok and produced a finite primary metric;
- each system has a starts-up result recorded under the same code version
  (a successful confirm result of at least one epoch also satisfies this):
  it composes, trains one epoch and makes a nonzero update, and — unless
  the system is declared error-blind in code (its label-channel contract),
  where chance-level
  accuracy is expected and the nonzero update is the whole check — it
  scores above chance. A starts-up result from older code says nothing
  about today's system;
- a cheap direction check (one seed per system at low fidelity)
  pointed the same way before the confirm ExperimentBatch started.

A null result that passes every check *and* had the power to see the
margin is a negative result. A null without the power is unattributed:
the report names the missing instrument (usually more seeds) and what
it costs.

**Fair tuning.** When two systems are compared as competitors, each is
measured at its own best found settings. The header records where
each was tuned and how many results that took; the amounts must match
within the factor declared in the ExperimentBatch (equal by default). Tuning
seeds are never confirmation seeds, and confirmation happens at the full
training length, not the short length used while tuning. A comparison
where one side was never tuned is descriptive only.

**What a claim covers.** Every claim states where it was measured:
one task; several tasks pooled (at least three tasks, at least two
task families, tasks agreeing as above); or pooled plus a fresh task
family named in the header and measured only for the confirmation.
Claims never extend to tasks that were not measured.

## Continuous discovery: coverage and the loop

Storage produces nothing by itself. The loop chooses what to measure
next, from scanning all ExperimentBatch files, the legal systems and the 35 tasks. Legal (system × task) pairs are computed from the
legality code, never from a hand-kept list.

**Coverage table** — recomputed each loop pass. Each entry is one of:
measured successfully · refused (with reason) · failed, not yet
explained (grouped by cause) · blocked (the missing capability — or the
metric nobody measures yet — and its cost named) · deferred (legal and
measurable, but priced beyond the current budget; the price is named) ·
thin (measured, but too few seeds) · not measured yet.
Rows of the table:

1. **every option on every task** — one result per choice on each axis,
   per task, at that task's starting settings (other choices at the
   starting system, numeric settings at the sampled option's defaults);
2. **one-axis changes** — each legal single-axis change from a task's
   reference system, at matched seeds;
3. **numeric ranges** — three points across each option's main numeric
   setting, skipping settings the sampled system does not read (a walk
   over a setting nothing reads measures the starting point three times);
4. **search** — systems searched per task, and the best found so far;
5. **claims** — confirmed results, by what they cover (above);
6. **two-choice combinations** — pairs of choices crossed, ranked by
   the single-choice results (cross the strongest effects; never from
   a reference system that is broken or saturated);
7. **longer training** — whether short experiments predict long ones for the
   systems already measured briefly.

A newly added option enters this table automatically — legal systems come
from the harvested registries, not a list kept here — starting as not
measured yet, so the loop reaches it early in its first pass. Its
starts-up check, short run and three-point walk are its minimum fair
chance: no comparison involving it means anything before those exist.

The loop reads the table top-down. Order: what a fix would unblock
first (an option failing on three tasks outranks one failing on one),
then untouched tasks, then thin ones, cheapest first. Cost is the
measured time of similar results in earlier ExperimentBatches — the
first task in the registry takes 115 s per result and is *not* first.
The order is recomputed each pass and stored nowhere.

**One loop pass** (`comp loop --results N`, run by the supervisor):
coverage table, top entries first → take the top items at the cheapest stage
that can decide the question (starts-up check → two-seed short experiment →
three-point setting walk → one round of search → a confirm ExperimentBatch whose
header was written before its results) → write them as ExperimentBatch files →
count and group the failures → write the report in all three formats
(plus an HTML snapshot of the pass) →
repeat until the result budget is spent or the table has no entries left
at the chosen stages. An entry advances one stage at a time and only
while its answer is still unclear: a failure to start stops that entry
(it stays listed, grouped by cause, until a code change starts new
ExperimentBatches); a short run at chance at the starting settings does not
stop it — the three-point walk comes next, and only if every point sits
at chance is the entry parked as unattributed. A clear pass moves it to
the next stage. Entries
already measured successfully under the current code version are not
measured again while still valid under the rule above — earlier results
count from earlier ExperimentBatches — while each ExperimentBatch remains
self-contained for audit.

**Report.** One data structure, built by scanning every ExperimentBatch
file plus the legal systems and tasks, rendered as markdown or JSON files, and served live as the dashboard
(HTML over HTTP, below). The loop archives
`results/exp/reports/<pass>.md` and `.json` each pass, plus an `.html`
snapshot of the same pass.
`comp report` rebuilds and renders the same structure on demand; the
formats differ only in rendering, never in content. Two halves:

- **State.** Outcome counts by cause; whether the experiments actually
  ran (epochs and times); per-task results at each task's own metric;
  clustering by axis choice; best and worst results named; every
  option's class on every task (measured, refused, unattributed,
  blocked, deferred, thin, not yet) with the code version behind each
  classification; per-task and per-axis rollups (the quality summary: how
  many pairs are measured, refused, unattributed, blocked, deferred, thin
  or not yet); the failure map — per option and task, causes counted with
  one representative error each, first and last code versions seen, and
  evidence keys; the test map — every test recorded in a fix
  ExperimentBatch header, latest outcome and code version first, tests
  never run under a version shown as unknown, never assumed passing;
  priced deferrals; the coverage gate's verdict; tools state from
  doctor checks (environment imports, entry point, writable store,
  device); each ExperimentBatch's
  declared question and why it stopped (results budget spent, declared
  work complete, or failures stopped it); and cross-ExperimentBatch
  disagreement flags (same experiment, same code version, different
  primary metrics — any difference when deterministic, beyond the
  named tolerance otherwise: a defect to explain, not two results to
  average). Every item names its ExperimentBatch file.
- **Progress.** What changed since the previous report (entries newly
  classified, classifications lost to code changes, gate movement) and
  the findings accumulated: measured effects, pooled patterns, best
  trade-offs (metric against results spent and time), capability gaps,
  unexplained failures, and — from round 4 — claim-checked results.
  Each names its ExperimentBatch file and result keys. A comparison
  asked for on the command line is appended here with its statistics
  and checks.

The loop never writes code or tests: an unexplained failure in the
report is where a person (or a coding agent) picks up, and the code
change that follows starts new ExperimentBatches, whose results
reclassify those entries.

**Finished** means `comp report --gate coverage` exits 0: every legal
(system × task) pair classified — measured successfully, refused,
unattributed failure, blocked with its cost named, or deferred with its
price named — and every axis with a confirmed result on at least two task
families. Thin entries and not-measured-yet entries fail the gate: thin
means more seeds are owed before that entry's stage is complete.
A classification counts whatever code version produced it (its version
is printed beside it); only claims require one version. Nothing is
skipped silently: a deferral is a line in the report, with a price,
not an omission.

**Dashboard.** `comp report --serve [--host H] [--port N]` serves that
same report data as an interactive HTTP page — not a second system and
not a file dump: every request rescans the ExperimentBatch files
(read-only; the server never writes ExperimentBatches), so the page
always reflects the latest loop pass, fix or search with no
regeneration step. Drilldown views: overview (the quality rollup —
how much of the legal space is measured, refused, broken, blocked or
deferred — headed by the gate verdict, doctor/tools state and the
latest progress highlights); state map (per axis, options × tasks with
their classes — select an option to see its per-task classes, failure
causes with representative errors, priced deferrals and evidence;
select a task likewise); failures (ranked clusters by cause × option ×
task → the result rows behind them → one result's full record: system,
conditions, metrics, curve, error); tests (per test: latest outcome,
code version, attempt history from fix headers; unrun tests shown
unknown); progress (the pass timeline from archived reports — delta
per pass: newly classified entries, gate movement, claims gained —
each pass selectable to view its full report). From round 4 the
progress view gains claim-checked results. This page is how an
operator sees at a glance what is broken, what is unoptimized, what is
ready, and what was learned lately. (The older interactive dashboard
over the DuckDB demo store was deleted with DuckDB on 2026-12-12; this
page covers its job.) Round 5's node may serve the same dashboard;
there is one implementation.

## Reliability

- **One training path.** Workers call `evaluate_cell` from
  `experiment.kernel`; the parity check in `validation/` calls the
  same function. There is no second copy of the training code.
- **Workers and time limits.** Experiments execute in separate worker
  processes. Each experiment's time limit is twice its measured time from a
  first timed result (fallback: 600 s; a first result that hits the fallback
  gives no measured price, so the fallback applies again), and an experiment
  that stops reporting
  progress is killed by the same limit. A crash or timeout is a result
  row, and the worker is replaced. Budgets count results, not minutes.
  An experiment with no timed measurement yet gets the 5-minute foreground
  limit once, and is priced from that.
- **One supervisor** for long jobs: a single owner (a second is
  refused while the first lives), the child is killed at its deadline
  and on any normal exit, the header is persisted (a
  resumed job cannot drift onto other tasks), output is unbuffered,
  and only completed results spend budget — three failed parts in a row stop
  the loop (a part is one stage's worth of work). Tests with a fake child
  run a whole campaign in under a second.
- **Resume.** At most one successful row per experiment key (enforced
  in the schema). Measuring again with the same header adds only the missing
  results.
- **Files.** One writer per ExperimentBatch file (the supervisor or the direct
  command), checkpointing on close; reports open ExperimentBatch files read-only and scan them
  directly — there is no index file to corrupt or go stale (tested: an
  ExperimentBatch added between two reports appears in the second with no
  rebuild step).
- **Reproduction check.** The same declared experiments and conditions
  under the same code version reproduce the same metrics (exactly, when
  the experiment declares
  itself deterministic; otherwise within a named tolerance). This is
  the check that the system measured is the system declared.
- **Node** kept: jobs (`measure`, `search`, `loop`, `fix`) over HTTP,
  artifacts are ExperimentBatch files and report files.

## Schema (one ExperimentBatch file)

```sql
PRAGMA journal_mode = WAL;

CREATE TABLE experiment_batches (
    id          TEXT PRIMARY KEY,     -- the file name without extension
    header      TEXT NOT NULL,        -- JSON, see below
    version     TEXT NOT NULL,        -- code version
    created     TEXT NOT NULL
);

CREATE TABLE results (
    key         TEXT NOT NULL,        -- hash of system + task + seed + schedule (`measurement_key`)
    system      TEXT NOT NULL,        -- JSON: six choices + numeric settings
    system_hash TEXT NOT NULL,
    task        TEXT NOT NULL,
    seed        INTEGER NOT NULL,
    attempt     INTEGER NOT NULL DEFAULT 0,   -- 0, 1, … retries within this code version
    status      TEXT NOT NULL,        -- ok | error | timeout | crash | refused
    cause       TEXT,                 -- failure kind; NULL when ok
    error       TEXT,
    metric      TEXT NOT NULL,        -- the task's primary metric name, copied onto the row
    direction   TEXT NOT NULL,        -- maximize | minimize
    bar         REAL,                 -- the task's pass mark, copied onto the row
    metrics     TEXT NOT NULL,        -- JSON {} unless ok
    curve       TEXT NOT NULL,        -- JSON per-epoch values (also on failure)
    epochs_run  INTEGER NOT NULL,
    conditions  TEXT NOT NULL,        -- JSON training length, fidelity, device, …
    param_count  INTEGER NOT NULL,
    walltime_s  REAL NOT NULL,
    nonfinite   TEXT NOT NULL,        -- JSON list
    heartbeat_age_s REAL,             -- NULL if the run reported normally to the end
    trial       INTEGER,              -- search trial number; NULL outside search ExperimentBatches
    created     TEXT NOT NULL,
    PRIMARY KEY (key, attempt)
);
CREATE UNIQUE INDEX results_one_ok ON results(key) WHERE status = 'ok';
CREATE INDEX results_task ON results(task);
CREATE INDEX results_system ON results(system_hash);
```

ExperimentBatch header (JSON): `{question, proposed_by, kind, declared: {systems | built-in list |
search}, tasks, seeds: [...], epochs, fidelity, max_results, test?: {path, passed},
confirm?: {metric, direction, margin, alpha, tuning_factor,
confirm_seeds: [[...], [...], ...],
systems: [{system, tuning_file?, tuning_results?}], replicate_families: []}}`.

For `confirm`, the top-level `seeds` list is absent and `confirm_seeds`
carries the lists the checks read. `fix` ExperimentBatches always carry
`test` — path and outcome, pass or fail — the only place test outcomes
are recorded; a failed fix attempt is still written as an
ExperimentBatch, so the failure stays visible on the map. `declared.search` carries which choices
and numeric settings to sample, the results budget, and the training
lengths to promote through.

Search ExperimentBatches also contain the search library's own tables
(`optuna_*`) in the same file; only the parent process writes trials.
The schema check allows exactly those tables and no others.

Cross-file questions (coverage, seed freshness, best-so-far, measured
prices) are answered by scanning ExperimentBatch files. At hundreds of
files a scan costs seconds against hours of experiments, and the scan
can never disagree with the files. If file counts ever make scans the
bottleneck, an index cache can be added then — with this scan as its
fallback and its proof.

## Commands (`comp` → `computronium.measure.cli:main`)

`comp` is `computronium.measure.cli:main` (switched in round 6);
`python -m computronium.measure …` runs the same surface.

```text
comp measure --task T --seeds N --epochs E [--one-axis | --three-points AXIS | --every-option | --systems FILE] [--kind explore|confirm] [--question TEXT] [--proposed-by NAME]
comp search  --task T --trials BUDGET [--choices all|a,b,…] [--numeric-settings all|names,…] [--eta 2] [--question TEXT]
comp loop    [--results BUDGET] [--up-to explore|search|confirm] [--gate coverage]
comp report  [--ExperimentBatch FILE|DIR] [--compare SYSTEM_A SYSTEM_B] [--gate coverage] [--format md|json|html] [--out PATH] [--serve [--host H] [--port N]]
comp fix     --test PATH --systems FILE [--task T --seeds N --epochs E] [--question TEXT]
comp doctor
comp node    {serve|call} …
```

`measure` is the only command that runs declared systems. With no list
flag it measures the task's reference system only. `--one-axis`,
`--three-points` and `--every-option` select built-in lists of systems
or experiments; the starts-up check is `measure` at one seed and one
epoch. `search` defaults to the full space — every choice
on all six axes, and every numeric setting the sampled system accepts
within its declared range; narrowing it is recorded in the header.
Refused draws cost no result. Successive halving promotes the best
systems to longer training; the budget counts results. A search can also
start from the best system already measured for its task.

`report` never writes results. It prints the report described above — state
first, then progress, then what was asked for — in markdown, JSON or
HTML; the formats differ only in rendering, and `--serve` presents the same
data as the interactive dashboard
page. `fix` runs the named test — recording its path and outcome in the new
ExperimentBatch's header, pass or fail — plus the given systems, and
exits 0 only when both pass. `doctor` spends nothing: it
checks the environment, the code version and that `results/exp/` is
writable. Foreground `measure` and `search` are for short
ExperimentBatches; long work goes through `loop` or `node`, under the
supervisor. `loop --gate coverage` exits nonzero unless the coverage
check passes when its budget ends. `--compare` takes two system JSON
files; comparisons spanning ExperimentBatches or code versions are
descriptive only — a claim requires one confirm ExperimentBatch.

## The rounds

Ordered by payoff, not by component: datapoints first, defect fixes
second, tuning third — each round ends with a measurement, not just
code. Proven mechanisms are moved, not rewritten: the workers, the
search's promotion to longer training, the paired statistics and the
supervisor
come from the lab with their tests, adapted only where the new nouns
require it. Rewriting them would rediscover defects the lab already
paid for. The supervisor is pulled forward to round 2 because the loop
needs it; the node comes last among builders because it depends only
on the command surface, which is frozen by round 3, so it can start
there in parallel with round 4. Claims (round 4) can likewise start
once the results schema lands in round 1: its statistics are ported
from `validation`, not new mathematics. Rounds are merge order, not
staffing order — with porting, round 1 is days of work and the first
live proof is the next overnight loop, replaying the cheap end of the
old serial campaign schedule and comparing classifications against
the frozen map in `results/sec/serial3` (52 of 75 viable). Deletion
is per-module as each replacement lands, not one big bang at the end:
a lab module whose replacement and locks are in is deleted in that
round, and round 6 is only the entry-point switch and the docs.

| round | work | done when | lock |
|---|---|---|---|
| **0** | this page | five nouns, two tables per file, the claim checks, the coverage check, deletion scope | `test_the_model_has_two_tables.py` |
| **1** | **Datapoints + defect fixes.** ExperimentBatch file + writer (code-version guard), `measure` for listed systems, workers with time limits, starts-up check, counts report, `fix`; parity check calls `evaluate_cell` directly | a cheap task is measured briefly, reported, and lands in the ranges the frozen lab reports recorded for the same systems; a named failing test plus green results in a new ExperimentBatch closes a fix; a killed worker still leaves its result row; measuring twice gives one successful row; a code change is refused, a documentation change is not; nothing in core or validation imports the lab | `test_a_result_is_one_row.py`, `test_a_file_refuses_a_new_code_version.py`, `test_a_fix_is_a_new_experiment_batch.py`, `test_a_crash_is_a_result_row.py`, `test_a_fix_records_its_test_outcome.py`, `test_no_lab_imports.py` |
| **2** | **The loop, explore stages only.** Built-in lists (every-option, one-axis), coverage table and ordering, supervisor (9 locks), `doctor` as loop preflight, `loop` up to short experiments and one-axis changes, interactive dashboard server (`report --serve`, drilldown views) | **first live proof:** one supervised overnight-scale loop pass over the cheapest task family — the same shape as the old serial campaign — writes ExperimentBatches and a report with a measured effect and every failure it met classified (capability gap, unexplained, or refused), its classifications agreeing with the frozen serial map where both measured the same pairs; a new ExperimentBatch changes the next report with no rebuild step; a second supervisor is refused while the first lives | `test_the_scan_needs_no_rebuild.py`, `test_a_refusal_spends_no_measurement.py`, `test_a_second_supervisor_is_refused.py`, `test_the_loop_writes_reports_not_tables.py`, `test_the_dashboard_serves_the_report.py`, `test_drilldown_reaches_a_result_row.py` |
| **3** | **Tuning.** `search` over the full space, study in the ExperimentBatch file, promote best to longer training, warm start from earlier results; three-point setting walks; the loop gains its search stage | a search on a real task beats its starting system at the same fidelity, with its budget recorded; a numeric setting is only offered when the sampled system accepts it; a refused draw costs no result; a resumed search continues its study | `test_a_setting_the_system_refuses_is_never_offered.py`, `test_the_study_lives_in_the_experiment_batch_file.py` |
| **4** | **Claims.** Confirm ExperimentBatches and their checks in reports, plus requested comparisons and best-trade-off views; the loop gains its confirm stage: fresh confirmation seed lists (checked by scanning earlier ExperimentBatches), q-values, pooled-task agreement, coverage check; report progress gains claim-checked results and the gate verdict | disagreement between confirmation seed lists defeats a claim; exploratory tables carry q-values; the coverage check counts legal pairs from the legality code and exits nonzero while gaps remain | `test_a_claim_needs_fresh_confirmation_seeds.py`, `test_the_coverage_check_counts_legal_pairs.py` |
| **5** | **Node** on the frozen command surface: jobs (`measure`, `search`, `loop`, `fix`) over HTTP | a node job produces an ExperimentBatch file and report artifacts end-to-end | `test_a_node_job_produces_an_experiment_batch.py` |
| **6** | Finish deletion (modules already deleted per round as replaced), switch `comp`, update AGENTS.experimenting.md and the README — including its start-here commands, whose `run demo`/`dashboard` entries do not exist in today's CLI either and must be corrected to measure's commands, not carried over | lab code gone, lab data untouched, whole suite green, locks carried over | `test_no_lab_imports.py` (whole repo) |

One commit per round. Measure never imports `computronium.lab` in any
round. Lab modules are deleted in the round that replaces them; round 6
only switches the entry point and finishes.

## Deletion scope (round 6)

```text
computronium/lab/                          33 modules
tests/unit/lab/                            78 files (locks that still matter moved in rounds 1-5)
computronium/visualization/lab_report.py   and its lab fixtures/tests
scripts/reports/todo131_report.py
scripts/simplify/capability.py, scripts/simplify/legality_drift.py
                                       switch to the harvested registries (they import the lab today);
                                       capability.json is regenerated in the new format (its lab-defects
                                       section has no source any more) and the freeze updated with it
pyproject.toml: comp = "computronium.measure.cli:main"
configs/lab/                               left frozen with the data; old registrations are not migrated
docs/report/todo131/, docs/pilot/todo131/  kept as history
results/lab/                               UNTOUCHED (untracked, frozen data)
```

Named leftovers, with the event that triggers removing each:

- **Remove DuckDB.** Done 2026-12-12 (operator chose retire over a
  SQLite port). Deleted: `evidence/store/` (9 modules), `evidence/mirror.py`,
  the DuckDB `ArtifactStore` in `evidence/artifacts.py` (pure artifact
  types + filesystem external adapter kept), and the dead lab-era scripts
  that only existed to drive the store (`showcase.py`, `showcase_v2.py`,
  `launch_demo_campaign.py`, `dashboard_capture.py`, `scripts/demos/_support.py`
  + its five dependent demo scripts - all already unimportable). Learning
  persistence retired in place: `claims.compute_and_store_uncertainty`
  became `compute_cell_uncertainty(records)` (CI attached to payloads,
  no store write) and `claim_eligible_by_achieved_seeds(record, store)`
  became `(record, achieved_seeds)`; icu `ingest_measurements`/`load_records`/
  `to_records`, reasoning `hypothesis_record`/`literature_record`/`load_records`,
  surrogate takes `training_records` iterable, benchmark store params
  dropped (already unused). Kernel/evidence `__init__` store re-exports
  removed; `duckdb` dropped from core/search/dev dependencies (`uv.lock`
  regenerated, duckdb v2.0.0 removed). Store-only locks deleted
  (schema-init, dashboard-mirror + its `dashboard_store` helper,
  dedup, atomic-append, schema-forward-tolerance, serialization
  round-trip, single-writer, `test_experiment_invariants` - the last
  also removes `run_gates.py`'s special-cased second property suite);
  the single-writer intent survives inverted as `test_no_duckdb_imports`
  beside `test_no_lab_imports`. Fixture-user locks repointed to record
  lists (icu ingestion, schedule-device, wp10, statistical validity/
  protocol, scientific validity); `TestStoreIntegration` in the
  statistical-protocol lock deleted with its subject. README generators
  (`gen:store_method_count`) and snippets repointed; README rebuilt.
  Deleting the dependency changed ruff's first-party classification
  for 27 historical probe scripts - import blocks re-sorted, lint
  ratchet back to 0. Gates: static+base PASS, full PASS (property
  2161, primitives 128, acceleration 357, unit 768, serial smoke),
  measure PASS; pyright 0/0 on changed modules.
- Private training copies in `validation/*_ladder.py` — substrate done
  2026-12-12: `substrate_ladder` trains through `evaluate_cell` (composed
  `Coordinate` at the declared box: uniform 784-32-10 feedforward;
  `dynamics.max_steps`/`beta`/`step_size`, `credit.beta`,
  `update.step_size`/`grad_clip` plumbed and probe-verified against the old
  `_build_system` — `param_count` 25450 both ways; live cells on cuda:
  ternary energy-min settle 10 `val_acc` 0.8194, backprop control 0.9222,
  both above `FLOOR`, forward-equivalents 20.0/2.0, equal declared train
  state 203432 B). Deleted with it: `_build_system`, `_substrate`,
  `_CappedLoader`, `_accuracy`, `_one_forward_flops`, the quick-mode
  loaders. Declared instrument changes: registry mnist task instead of
  quick-mode loaders, VAL-split `val_acc`, settling as composed
  (`dynamics.compiled` is not an accepted composed param; the settling step
  stays the factory default). Locks in
  `tests/unit/validation/test_substrate_ladder.py` (12 passed; validation
  126 passed; layering 9 passed; pyright 0/0):
  `test_a_cell_trains_through_evaluate_cell_and_maps_its_metrics`,
  `test_a_failed_cell_is_a_refusal_row`,
  `test_the_ladder_coordinate_refuses_what_composition_cannot_say`.
  Routing and plasticity ladders are not training copies: routing probes
  the STE gradient gap mid-training on a bespoke `RoutingNet`, plasticity
  reads continual-stream BWT/forgetting via `core.continual` — neither is
  expressible through `evaluate_cell` today. The probe hook landed
  2026-12-12 (`step_probe`, post-6 row 6); routing still needs the
  composed router surface, plasticity still needs a composed local
  plasticity (the continual schedule itself landed 2026-12-12, post-6
  row 8)
  on the one training path.
- Old probe scripts under `scripts/probes/` that import the lab —
  done 2026-12-12 (post-6 row 9): the 9 offenders deleted (they import
  lab types this page abolished — `Box`, `CellSpec`, `Store`, defects —
  so no measure repoint exists; git history retains them, and the
  historical TODO/pilot docs that mention them stay as history). The
  lab import ban now covers `scripts/probes/` too.
- Running on physical hardware instead of simulated substrates — trigger:
  hardware is available to run on. Measure runs simulations; reports say
  so wherever the distinction matters.
- Early-stopping statistics — function done 2026-12-12:
  `sequential_decision` in `validation/statistics.py` (group-sequential
  t-intervals, Bonferroni alpha split over the planned looks;
  positive/negative/equivalent stop, continue while planned looks
  remain, undecided when they are exhausted; 19 locks in
  `tests/unit/validation/test_statistics_sequential.py`). Wiring done
  2026-12-12 (pre-freeze only): `claims.sized_seed_lists` sizes confirm
  lists from earlier paired effects through `sequential_decision` — a
  stopped rule sizes to its stop point (house floor 5/list applied), an
  undecided rule plans the full look budget (10/list), no paired diffs
  keep the floor. The loop confirm pass budgets by the sized lists and
  the sizing provenance freezes in the header (`seed_sizing`). Frozen
  lists stay fixed-count and every claim check is unchanged: sizing
  spends seeds where earlier effects were hard to read, it cannot
  weaken a claim. Locks:
  `test_confirm_lists_are_sized_from_earlier_effects` (4 passed). Live
  proof: `_confirm_pass` on alternating-effect explore rows froze
  [10, 10] lists with `seed_sizing.state=undecided` (job execution in
  the sandbox pool failed environmentally — crash-as-row, 40/40; job
  execution itself is covered by the loop suites under pytest).
- Pushing commits to nodes — done 2026-12-12: `node call update` pushes
  the committed tree (`git archive HEAD` of `computronium/` +
  `pyproject.toml` + `uv.lock`, ~1.5 MB gzipped); `POST /v1/update`
  validates every member (package/dependency allowlist, no links, no
  traversal, all-or-nothing) before writing, refuses 409 while a job
  runs, answers with the new code version, then exec-restarts the serve
  process in place (`-m computronium.measure`, same PID). The dead lab
  `/v1/update` seam is gone. Locks in
  `tests/unit/measure/test_an_update_pushes_the_committed_tree_to_a_node.py`
  (5 passed; existing node suite 8 passed; capability freeze unchanged).
  Live proof: a subprocess node in a scratch tree updated over HTTP —
  code version changed, same PID alive, landed tree byte-identical to
  `git show HEAD:computronium/measure/cli.py`. ovh itself was not pushed
  to from this host (its allowlist admits only the operator's IP); the
  operator runs `node call update` from an admitted client.
- Importing frozen lab results as exploratory evidence, labelled with
  their unknown old code version — trigger: round 2 pricing shows
  re-measuring every legal system on every task exceeds the compute
  budget. Claims are unaffected either way: they always require confirm
  ExperimentBatches under the current code version with fresh seeds.
- Profiling the release gate before trimming it further - done
  2026-12-12 (trigger met at round-6 close). Suite costs from the
  round-6 gate logs (non-coverage): property 140 s, acceleration
  317 s, unit 203 s at `-n 2`, primitives 28 s, fast-suite 49 s,
  serial smoke + measure (audit/build/docs) the remainder; coverage
  population (serial) comparable. Slowest-files aggregation over the
  suites' slowest-25 lists: `test_legality_compile_lock` 95 s summed,
  `test_task_shape_lock` 84 s, `test_dynamics` 63 s, measure tests
  ~206 s combined (resumed-search 62 s and node-job 51 s are real
  subprocess measurement - intrinsic training work, not harness).
  cProfile (`-n0`, in-process) of the legality compile lock: 43-77M
  calls into the predicate lambdas in
  `experiment/kernel/search_space.py:92-112`, driven by
  `test_no_declared_row_is_a_constant` evaluating every params-free
  void rule over the full 2,068,416-combo product. Trim landed: the
  lock now projects each rule onto the axes its Vars name and stops
  once both answers appear - same assertions (a compiled rule reads
  only its Vars; answer sets over the full product and the projection
  verified identical for all 29 rules, offline full-product check),
  6.6 s at `-n0` (file total; the single test dominated the ~37 s
  standalone runtime). No other trim taken: remaining top costs are
  training work or already-parallel suites; demos stay out of the
  gate (figure lock guards them). Re-profile after the DuckDB
  migration changes suite membership.
## Definition of done

- [x] One file per ExperimentBatch; header + results tables (plus the search
      library's tables in search ExperimentBatches, which the schema check
      allows by name).
- [x] An ExperimentBatch refuses results under a different code version;
      documentation-only changes do not trigger this.
- [x] No `Box`, `CellSpec`, `Registration`, `Comparison`, `Issue`,
      `Defect` or `Finding` types in measure. `Coordinate` and
      `Schedule` are imported from `experiment.schema`, not recopied.
- [x] Every result row, whatever its status, carries the metric name,
      direction, pass mark, failure cause where there is one, epochs
      actually run, the per-epoch curve, and the time taken.
- [x] `search` defaults to the full space, budget counted in results.
- [x] Whether a comparison may be called a claim is computed from the
      ExperimentBatch files: two fresh confirmation seed lists, reference system
      above its pass mark, starts-up results under the current code version,
      enough power for the margin, tuning amounts recorded and
      matched, tasks agreeing before anything is pooled.
      Exploratory tables carry q-values.
- [x] `loop` runs unattended under the supervisor and writes reports
      naming their evidence; `--gate coverage` is a command with an
      exit code, not a sentence in a document.
- [x] The dashboard is the same report data served live by
      `report --serve`: interactive drilldown from overview through
      option/task state, failure clusters and tests down to individual
      result rows, rescanned per request; `--format html` writes the same
      data as a snapshot file. One report system, no second derivation.
      Its failure map and test map come from result rows and fix headers;
      tests never run under a code version are shown as unknown, never
      as passing.
- [x] Nothing under `computronium/` imports `computronium.lab`.
- [x] Lab code deleted, lab data untouched, node kept, suite green.

```bash
uv run python -c "import optuna, scipy, torchvision, pytest"
uv run python scripts/simplify/capability.py --check
uv run python -m pytest tests/unit/measure
uv run python -m pytest tests/unit/measure/test_the_model_has_two_tables.py
uv run python -m pytest tests/unit/measure/test_a_file_refuses_a_new_code_version.py
uv run python -m pytest tests/unit/measure/test_a_claim_needs_fresh_confirmation_seeds.py
uv run python -m pytest tests/unit/measure/test_no_lab_imports.py
```

## Success metric

```text
before   lab: 33 modules, 78 test files, 27 commands, dozens of
         campaign files, three places recording conclusions,
         the next question chosen by hand-kept lists
after    measure: at most 8 modules, importing the existing
         legality/tasks/training code, 2 tables per ExperimentBatch file,
         7 commands, every ExperimentBatch from one code version, search over
         the full space with its study in the ExperimentBatch file, a coverage
         check over every legal system × task pair, an interactive dashboard
         served live showing every option's state and the latest highlights,
         and a loop that keeps measuring — reporting what it found and what
         is next — until every pair is measured or priced
```

The binding limits are things, not lines: two tables per file, seven
commands, no stored conclusions, one training path. A round that
needs a third table or an eighth command has the wrong design.

## Progress

| round | status | evidence |
|---|---|---|
| 0 | **done 2026-12-11** | this page |
| 1 | **done 2026-12-11** | `computronium/measure/` (`batch`, `systems`, `runner`, `report`, `cli`): ExperimentBatch file + writer with code-version guard (docs/test changes excluded, dependencies included), `measure` for listed systems with the reference anchored in-file, worker pool (timeout/crash/instrument rows, heartbeat), starts-up check, counts `report`, `fix` (test outcome in the new batch's header); parity calls `evaluate_cell` directly. Locks in `tests/unit/measure/` (27 passed): `test_the_model_has_two_tables`, `test_a_result_is_one_row`, `test_a_file_refuses_a_new_code_version`, `test_a_crash_is_a_result_row`, `test_a_fix_is_a_new_experiment_batch`, `test_a_fix_records_its_test_outcome`, `test_no_lab_imports`. Live proof: xor reference, seeds 0–1, 1 epoch → `val_acc` 1.0/1.0, inside the frozen lab empty-box 1-epoch range [0.465, 1.000] (29 rows across `results/lab/{lab,run1,run2,sweep126}.sqlite3`); conv on xor recorded `refused` (`geometry × task shape disagreement`, 0 epochs, no measurement spent) beside the reference's ok row. Deferred narrow fix: `tests/test_timeout_marker_policy.py` KNOWN_LONG census needs rows for the new measure timeout markers (test skipped, not chased). |
| 2 | **done 2026-12-11** | `computronium/measure/loop.py`: coverage table (every-option entries classified measured/thin/refused/blocked-by-instrument/unattributed/not-measured, priced from measured walltimes, ordered unblock-first → untouched → thin → cheapest) and `Supervisor` (pid lockfile, second refused while first lives, `run_child` kills the process group at deadline, unbuffered). `loop` runs explore stages (starts-up → two-seed short) under the supervisor after a doctor preflight, one ExperimentBatch + md/JSON/HTML report per pass, result budget counting non-refused rows, three failed parts stop the loop. `report` grows the full state/progress structure (failure map by cause×task, fix-header test map, best per task, cross-batch disagreement flags, coverage gate as exit code) and `--serve` serves the same data live with drilldown (overview/state/failures/tests/progress/result, rescanned per request). Locks in `tests/unit/measure/`: `test_the_scan_needs_no_rebuild`, `test_a_refusal_spends_no_measurement`, `test_a_second_supervisor_is_refused`, `test_the_loop_writes_reports_not_tables`, `test_the_dashboard_serves_the_report`, `test_drilldown_reaches_a_result_row`. Live proof: supervised loop on mnist (budget 4) wrote 2 batches + pass reports, best reference `val_acc` 0.9633, one refusal classified by rule; geometry screen (12 systems, 1 epoch) vs frozen serial3 map: agree measured on attention/conv/nca/tile_mesh (4/7 overlap); routing/tile read serial `defect` but train under our short screen, spatial_lattice read serial `refused` but trains under our starting settings — stage-definition disagreements, named not hidden. |
| 3 | **done 2026-12-11** | `computronium/measure/search.py` (`SearchSpec`, `run_search`): full space by default — named axes vary, numeric settings offered only from the sampled system's harvested active space (task-shaped dims excluded), refused draws (task rules + void rules, compiled once) told FAIL and cost no result. The Optuna study lives in the ExperimentBatch file (its real table names: `studies`, `trials`, … — no prefix knob exists); only the parent writes trials, one per result row including promotions. Successive-halving bracket ported from the lab (`halving_sizes`, rung epochs `[e, max(3, e+1)]`), warm start enqueues the best measured system (else the reference) at its effective values so the anchor arm reproduces exactly; resume by batch id continues the study under the header's total budget. `measure --three-points AXIS` walks the axis's declared primary knob (collapses to the reference when the sampled system does not read it); `loop --up-to search` gains the search stage once explore pending is exhausted. Locks: `test_a_setting_the_system_refuses_is_never_offered` (active-space oracle + refused draw costs no row), `test_the_study_lives_in_the_experiment_batch_file`, `test_a_resumed_search_continues_its_study`. Live proof: digits search, trials 16, batch-limit 8 → spent 15, rung-0 best `val_acc` 0.1406 (trial 26) beats the starting-system anchor 0.1133 at the same fidelity, budget recorded in the header; xor `--three-points update` measured 4/4 systems. |
| 4 | **done 2026-12-11** | `computronium/measure/claims.py`: `freeze_confirm` (metric/direction/margin/alpha/tuning frozen in the header, batch validation refuses a thin confirm block), `evaluate_claims` computed by scanning every file — freshness of the ≥2 disjoint lists against all earlier batches, completeness/no-peeking, identical-diffs refusal, reference above its pass mark (`[at chance]`), same-version starts-up, pre-batch direction check, tuning matched within the declared factor, lists agreeing, pooled-task Cochran Q/I² with the ≥3-task/≥2-family pooled rule — verdicts claim/negative/descriptive/incomplete reusing `validation` bootstrap, sign-flip permutation, MDE and Benjamini-Hochberg. Reports gain claims, exploratory comparisons with q-values, best trade-offs (metric vs results/time) and `report --compare` requested comparisons; the dashboard progress view shows archived claim checks. Coverage entries carry `legal` from `task_refusal`, and `coverage_gate` counts legal pairs (gate fails while a legal pair is thin/not-measured). `loop --up-to confirm` gains the confirm stage: fresh lists scanned from earlier files, tuning counted from search batches, a short budget named instead of spent. Locks: `test_a_claim_needs_fresh_confirmation_seeds` (fresh claim, reused seeds defeat, disagreeing lists defeat, q-values, loop budget refusal), `test_the_coverage_check_counts_legal_pairs`; the deferred KNOWN_LONG census rows for all measure timeout markers landed here too, closing round 1's seam. Live proof: xor direction batch (seeds 0–1, analog-substrate treatment vs digital reference) then a real confirm batch (lists 10,11;20,21, 8/8 ok) reported descriptive, effect −0.0638 [−0.0819, −0.0469], p=0.125, failing exactly `direction_check_before` + `lists_agree`; gate named 58 legal pairs not measured. Loop confirm pass exercised directly: 20/20 ok on fresh lists [[2–6],[7–11]], descriptive on `tuning_matched` + `lists_agree` (no search tuning on record). |
| 5 | **done 2026-12-11** | `node serve|call` in `computronium/measure/cli.py` (no new module): stdlib HTTP, optional `--token-file` (created on serve, required as `X-Node-Token` when set — 401 without), one job at a time (409 while one runs), jobs are child processes of the frozen commands (`measure`/`search`/`loop`/`fix`) with `--results-dir` forced to the node's directory, persisted record + log under `node-jobs/`, cancel kills the process group, artifacts are the batch files and reports the job actually wrote (mtime-diffed), downloadable at `/v1/artifacts/<name>` with traversal refused. `node call run` posts, polls and exits with the job; `node call status` prints health + records. Dropped from the lab node by design: calibration, shard merge, LAN discovery — measure artifacts are self-contained files. Lock: `test_a_node_job_produces_an_experiment_batch` (401, 409+cancel, HTTP measure job → batch + persisted record + artifact download, `node call` end-to-end). Live proof: `node serve` on 127.0.0.1:8791 + `node call run loop --results 2 --tasks xor` → done, returncode 0, artifacts = 2 loop-pass ExperimentBatches + pass-0000/pass-0001 reports in md/json/html; a watcher-thread serialization defect found by this proof (job record not persisted) is fixed and locked by the persisted-record assertion. Post-round-5 hardening (2026-12-11, after stranger IPs appeared in a serve log): `node serve --allow-from CLIENT` (alias `--auth-host`) accepts connections only from listed IPs/CIDR ranges/hostnames (hostnames resolved at startup; an unresolvable entry refuses to serve, fail closed), checked at accept time before the token so a tokenless node still refuses unlisted peers; refusals are logged (`node: refused connection from <ip>`) and the socket closed with no handler run. The flag is named for the source it allows (`--allow-from`, nginx-style), with the requested `--auth-host` kept as an alias. Live proof: allow-from 192.0.2.1 → call gets connection closed + server log names 127.0.0.1 refused; `--auth-host 127.0.0.1` (no token) → status ok and reports its allow_from. |
| 6 | **done 2026-12-11** | Lab deleted (`computronium/lab/` 33 modules, `tests/unit/lab/` 75 files, `visualization/lab_report.py` + its tests/conftest, untracked `scripts/reports/todo131_report.py` removed from disk); 3 non-lab tests moved to `tests/unit/ontology/`; `results/lab/` untouched, `configs/lab/` frozen (capability/drift regenerated). `comp` = `computronium.measure.cli:main`. Freeze engines moved verbatim to `computronium/experiment/capability.py` + `legality_drift.py` (parser → `measure.cli._parser`, defaults → `DEFAULT_AXES`); `capability.json` regenerated with only `comp_flags` changed (27 lab commands → 7 measure commands; all other sections byte-identical), drift census identical except measured date (153, same hash). Dashboard gaps closed: stale fix tests read `unknown` under a foreign code version, failure clusters ranked by count with option named, HTML snapshot carries failures/tests/batches, state page shows error/refusal/price, overview shows gate reasons, result page shows provenance. Locks: `test_a_stale_test_is_shown_as_unknown`, `test_the_cli_table_matches_the_parser`, `test_readme_build_lock` (restored), `test_no_lab_imports` now whole-repo (`computronium/`, `tests/`, `scripts/reports/`); task-shape lock retargeted off the lab (ledger test dropped with the lab). README rebuilt from snippets (start-here/cli/kernel/dashboard/what-is/cheatsheet/developers corrected to measure; `build_readme` generators re-pointed at the measure CLI table + harvested schema); `AGENTS.experimenting.md` pointers re-pointed (supervisor, locks, gates, confirm headers). Pre-existing gate rot fixed en route: dead `comp run` readiness step and acceptance suites removed from `run_gates.py` (serial step now a measure smoke), stale layering exemptions and surface-population entries retired, evidence `__init__` TYPE_CHECKING imports added (pyright ratchet 0/0 restored), probe import sorting after the lab reclassification (lint baseline stays 0), dead lane-table rows and fast-suite entries pruned, dashboard-keys lock retired with its deleted TypeScript subject, stability `measure_guard_overhead` gained warmup iterations (cold ratio 0.39 → warmed 2.48; failed at HEAD too). Affected tier: 477 passed. **Close-out (2026-12-11):** one clean full release pass green (`scripts/run_local_gates.sh`: static format/lint/pyright-ratchet 0/0 + identity locks 97; base fast-suite 1334 passed/171 skipped + import-lock 9; property 2189 passed, experiment invariants 7 skipped by design; rest primitives 128, acceleration 357, unit 778 at `-n 2`; serial measure smoke; audit/build/docs). `COVERAGE=1` population (full+measure stages) all suites passed; ratchet re-baselined 61819->38638 statements, 42214->26387 covered (68.29% both, slack 150, measured 2026-12-11), re-check held. Two close-out fixes: `run_gates.py` coverage cleanup pointed at `logs/.coverage*` while coverage writes root `.coverage` (stale appended data named the long-deleted `benchmarks/algorithm_migration.py` and failed the coverage-json step); baseline population text updated to the post-deletion selection. Transient host GPU/CPU contention failed individual unrelated tests on later attempts (CUDA alloc/OOM vs foreign processes holding the GPU; each passed standalone and in the green pass) - not tree defects. `docs/report/todo131/*` regeneration included in this commit (last regeneration before its generator's deletion; +90 spiral cells already in the frozen stores); demo `run_records` provenance-only churn reverted. ovh: node shut down by the operator 2026-12-11; `/v1/update` cannot move a lab node to this tree (smoke imports the deleted `computronium.lab.node`, restart re-enters the deleted lab serve) - relaunching it as a measure node needs shell access there (see Remaining). |
| post-6 | **leftover done 2026-12-12** | substrate ladder trains through `evaluate_cell` (private `_build_system`/`SystemTrainer` copy deleted; live ternary/control cells above FLOOR, forward-equivalents 20.0/2.0); DuckDB removed and the release gate profiled the same week — evidence in the Deletion-scope leftovers below. |
| post-6 | **leftover done 2026-12-12 (2)** | sequential seed-stopping statistics landed as a tested function (`sequential_decision`, 19 locks); claims wiring and node push remain open (see leftovers). |
| post-6 | **leftover done 2026-12-12 (3)** | node commit-push landed: `node call update` + guarded `/v1/update` with exec restart, live subprocess proof; sequential-stopping claims wiring remains open. |
| post-6 | **leftover done 2026-12-12 (4)** | confirm lists sized from earlier paired effects via `sequential_decision` (pre-freeze only; frozen claim checks unchanged), `seed_sizing` in the header, live `_confirm_pass` freeze proof. |
| post-6 | **plan clarified 2026-12-12 (5)** | Remaining-work audit (docs only, no code change): stale statements reconciled with landed work (node-push decision row, no-peeking paragraph, DuckDB dashboard sentence, round 5–6 seam on pushing); every named leftover below now carries its trigger, next concrete step and acceptance condition in "Remaining work, clarified 2026-12-12". Census measured 2026-12-12: 298 files under `scripts/probes/`, 9 import the deleted `computronium.lab`; coverage over the local (empty) `results/exp` is 2380 entries / 2024 legal pairs / 356 illegal / 0 priced, gate failing on the 2024 not-measured — the frozen-lab-import trigger (priced re-measurement exceeding budget) is still unmet and currently unevaluable (no prices, no operator budget named). |
| post-6 | **leftover done 2026-12-12 (6)** | Routing step-probe hook landed on the one training path: `SystemTrainerConfig.step_probe` / `step_probe_every_n_steps` (`core/system_trainer/config.py`, following the `deadline_check` precedent), invoked in `SystemTrainer.train_epoch` after the update with `(system, x, y, global_step)`, plumbed from `evaluate_cell(params={...})` through `_create_trainer_config`; `None`/0 (the default) changes nothing. Locks in `tests/integration/test_step_probe.py` (4 passed, `KNOWN_LONG` rows added in the same commit): fires at declared steps [3, 6, 9] with the trainer's system and batch, silent by default and at a zero interval, a read-only probe leaves the epoch history bit-identical to a no-probe run, and the params plumbing lands both fields. Regressions: limit-batches + timeout-policy suites and trainer resources/metric/substrate-ladder adjacent tests green (98 + 26 passed); pyright 0/0 and ruff clean on changed files. Remaining for routing: the composed router surface (trigger in the clarified table below). |
| post-6 | **leftover done 2026-12-12 (7)** | Multi-node fan-out landed ahead of a second physical node: `node call --also HOST:PORT` (repeatable, validated at parse) directs one request at `--host/--port` plus every `--also` node — a run posts one job per node and polls them concurrently (`_run_node_jobs`, records annotated per node; a refused submission exits 2, any failed job 1), `status` reports per node, `update` pushes in turn; single-node output/exit codes unchanged. Fan-out exposed a cross-node defect: job ids are `job-{stamp}-{counter}` (`cli.py:528`), so two nodes mint identical ids within one second and the first pending map lost a job (`KeyError`); pending state is now keyed by node. Locks beside the node-job suite (`KNOWN_LONG` row added): `test_a_run_fans_out_over_two_nodes` (one call, two nodes, both ExperimentBatches ok), `test_a_malformed_also_node_is_refused_at_parse`. En route: README rebuilt — post-6 row 6's two config fields had drifted the harvested field count (34 → 36), failing `test_readme_build_lock`. Node suite 9 passed; capability freeze and CLI-table lock unaffected (no new command); pyright/ruff clean on changed files. Routing investigation recorded in the clarified table: no composed routing geometry exists — that half is a new ontology primitive. |
| post-6 | **leftover done 2026-12-12 (8)** | Continual schedule on the one training path: `Schedule.continual_tasks` (0 = ordinary cell; part of `measurement_key` only when > 0, so ordinary cells keep their keys; in `to_dict`/`from_dict` and the non-negative validation). `evaluate_cell` segments through the task's declared sub-tasks (`set_task`) on one composed system and one `SystemTrainer` — provider swapped per segment, `max_epochs` advanced per segment, `val_acc` read on every sub-task seen so far after each segment (`_run_continual_training` in `experiment/kernel/_trainer_utils.py`; a task without sub-tasks, or an RL/graph trainer, is refused typed `illegal` before training). Metrics: `cl_acc_{i}_{j}` for measured entries plus `backward_transfer`/`avg_forgetting`/`mean_final_acc`/`last_task_acc`, the transfer definitions extracted as pure functions in `core/continual/metrics.py` and shared with the runner's `compute_cl_metrics` (refactored onto them, behaviour identical). Locks in `tests/integration/test_continual_evaluate_cell.py` (3 passed, `KNOWN_LONG` row added): split_mnist 2-task matrix + formula consistency, xor refusal, key separation + serialization round-trip. Regressions: plasticity/substrate ladders, plasticity unit, timeout census, param-budget and schedule-device locks (140 + 25 passed); capability freeze current. Remaining for the ladder itself: a composed local plasticity (registry check in the clarified table) — the backprop arm already composes as the substrate ladder's control. |
| post-6 | **leftover done 2026-12-12 (9)** | Historical probes resolved by deletion: the 9 scripts under `scripts/probes/` importing `computronium.lab` (`lazy_tolerance`, `legality_drift_evidence`, `sparsity_out_of_domain`, `todo130_candidates`, `todo130_library_audit`, `todo130_v4_retest`, `todo130_v9_audit`, `todo131_raises`, `todo131_retest` — AST census, exactly 9 of 298, all on abolished types: `Box`, `CellSpec`, `Store`, defect/quarantine tables, lab triage/pool) are deleted; no measure repoint exists by design, no living code or doc referenced them (historical TODO127/128/130 + `docs/pilot/` mentions stay as history, git history retains the files), and no other probe imports them. `test_no_lab_imports` now covers `scripts/probes/` and passes over the remaining 289; capability freeze unaffected. |
| post-6 | **simplification done 2026-12-12 (10)** | Operator simplicity pass (planned looks judged unnecessary micromanagement): pre-freeze sequential sizing deleted — `sized_seed_lists`/`seed_sizing` in `measure/claims.py`, `sequential_decision` in `validation/statistics.py`, both lock files; confirm lists are fixed-count at the house floor via `fresh_seed_lists` (loop confirm pass simplified accordingly). Routing audit corrected: `RoutingGeometry` already exists on the geometry axis and trains through `evaluate_cell` (xor probe ok) — no new primitive; `router_parameters()` added to `RoutingGeometry` with composed gate locks (surface identity; soft reference finite-difference-validated within `REFERENCE_TOL`) plus an `evaluate_cell` routing-cell lock. Plasticity ladder migrated: `_run_cell` builds all four arms (pepita/gradient x euclidean/elastic_consolidation) via `_arm_coordinate` through `evaluate_cell(continual_tasks=5)` — the `local` arm is PEPITA credit, not a missing plasticity primitive; `CLConfig`/`run_continual_learning` no longer used by the ladder, verdict logic unchanged. |
| campaign | **first campaign run 2026-12-12 (11)** | Local loop explore on xor+digits, budget 48 (plus 21 rows kept from a cancelled first attempt): 3 batches, 77 results (48 ok / 17 error / 12 refused), 70s walltime. Best: xor val_acc 1.0, digits 0.9306. Coverage on the two tasks: 124 legal pairs — 48 thin, 59 not-measured, 29 refused; gate FAIL as expected. All 136 entries priced (sum price_s 203s for these two tasks; full-campaign cost still needs priced batches on the expensive tasks). Fan-out: local node serve + `node call --also ovh:8765` posted the same loop job to ovh after pushing HEAD (542 files, restart ok); ovh then stopped answering HTTP (TCP connects, no response) with its job possibly still running — artifacts not yet retrieved, needs an operator restart/check on ovh. Local node stopped after its job. Note: ovh's code-version fingerprint is constant across updates (no `.git` on ovh, so the fingerprint ignores code content; pushed code still runs). |
| post-6 | **ovh wedge fixed 2026-12-12 (12)** | Root cause of ovh unresponsiveness during campaign (11): node `status` rescanned every batch file and ran a fresh `git status` (two subprocesses, up to 30s each) on EVERY poll; the fan-out client polls in a loop, so on the slow ovh box under 4 loop workers responses passed client timeouts and handler threads piled up in git scans — TCP accepts, HTTP never answers. The `BrokenPipeError` traceback was the symptom (timed-out clients disconnecting mid-response in handler threads; the server survives those), not the crash. Fix: `_NodeJobs` caches batch/result counts (mtime signature + 2s TTL) and the code version (10s TTL); `_send` swallows client disconnects. Lock: `test_a_status_poll_is_cached_and_survives_a_disconnecting_client`. ovh artifacts from (11) recovered 2026-12-12 after operator restart: fix pushed via `node call update`; batch `loop-pass-0000-20261212T144005` (31 results: 19 ok / 8 error / 4 refused) fetched via `/v1/artifacts` including its `-wal`/`-shm` sidecars (killed mid-pass, rows lived in the WAL), checkpointed into the local store. Combined campaign store: 4 batches, 108 results (67 ok), best xor 1.0 / digits 0.9306. |
| campaign | **scaled campaign 2026-12-12 (13)** | Fan-out loop explore, budget 240/node, tasks xor/digits/split_mnist/mnist, cpu, 4 workers. Local DONE in 37 min: store 7 batches / 356 results (281 ok), best mnist 0.9664, split_mnist 0.9995, digits 0.9306, xor 1.0; coverage on the 4 tasks: 252 legal pairs — 27 measured, 182 thin, 60 refused, 3 blocked, gate fails only on thin. Entry prices sum 4187s (mnist 3592s dominates); full 2024-pair cost still needs the remaining tasks priced. ovh closed without waiting (operator decision: ovh contribution is insignificant; its value is pathfinding extra compute): pass-0 snapshot fetched via `/v1/artifacts` incl. `-wal` (150 rows, 99 ok) merged into the local store and the ovh job cancelled; WAL-signature fix pushed to ovh after. Combined store: 8 batches / 506 results (380 ok), best mnist 0.9687 (an ovh row), split_mnist 0.9995, digits 0.9306, xor 1.0. Local node stopped; ovh idle on fixed code. Side fix landed mid-campaign: status scan signature now includes `-wal` sidecars (counts went stale for whole passes). |
| campaign | **local continuation 2026-12-12 (14)** | Loop `--up-to search` budget 240 (xor/digits/split_mnist/mnist, cpu): spent entirely in the short stage — 1 pass, 239 ok / 1 timeout. Store now 9 batches / 746 results (619 ok); coverage on the 4 tasks: 252 legal — 147 measured (was 27), 62 thin (was 182), 60 refused, 3 blocked; gate fails only on thin. Best: split_mnist now 1.0 (seed-1 row), mnist 0.9687, digits 0.9306, xor 1.0; seed variance visible (digits seed-1 best 0.8722 vs seed-0 0.9306). Search stage still pending: the next loop run clears the remaining thin entries, then enters search. ovh stood down by the operator; remote compute deferred (fan-out path proven, needs disjoint work + faster nodes). |

### Open challenges (recorded 2026-12-12, from campaign rows 11-14)

Defects, wrong assumptions and tuning debt found by the first campaigns.
Rule: a refusal is a hypothesis (declared AxisSpec flag applied by
`task_refusal`, `experiment/kernel/search_space.py:517`), not a fact —
challenge each by composing the refused cell directly on a tiny task and
observing train-or-die; fix wrong rules at the declaration. All probes run
after the in-flight loop finishes (mid-run code changes invalidates the
batch fingerprint).

| # | problem | evidence | next step | done when |
|---|---|---|---|---|
| C1 | eligibility_prop / rtrl_reference / unbiased_rtrl refused on flat tasks by static `sequence_credit` bool (`search_space.py:391`) | 8 refusals each, 0 ok rows | Bypass probe: compose each credit on xor flat batches directly; if it trains, the flag is stale | Verdict locked: rule confirmed, narrowed to settings, or flag corrected |
| C2 | surrogate + thermodynamic_contrast: `illegal` errors, never an ok row | 5 errors each on mnist/digits | Reproduce smallest case (xor); defect vs legality-should-refuse-upfront | Fix landed with failing-test lock, or legality refuses pre-run |
| C3 | gradient credit x specific dynamics: `illegal` errors on image tasks | 37 errors, feedforward+gradient | Enumerate (dynamics, task) pairs from store; reproduce smallest per pair | Same as C2 per pair class |
| C4 | causal_transformer token-lane refusal vs conv reshape accommodation | 2 refusals; builder vision patch mode exists (`_geometry_builders.py:825`), rule admits only rank>=3 declared shapes (`search_space.py:340`) | Probe patch mode on digits-shaped (rank-2) input; decide task-shape declaration vs builder reshape | Consistent treatment locked by test either way |
| C5 | geometry x shape refusals, 14 rows | store failure map | Enumerate pairs; probe each builder's reshape path | Per-pair verdict locked |
| C6 | settle dynamics 0 ok on image tasks (diffusion, predictive_settling, spike_integration, error_predictive_coding); lazy/energy_minimization fine | 0-for-3 each at starting settings | Search-stage verdict first (in-flight loops); if still 0 after tuning, challenge defaults/legality | Tuned result or defect lock |
| C7 | trained-but-flat credits at starting settings (homeostatic 0.072, pc_alm/temporal_trace 0.142, target_inversion 0.150 best on mnist/digits) | short-stage rows | Search stage owns this bucket; revisit only if tuned results stay flat | Search verdict recorded |
| C8 | per-cell overhead unknown: mnist ok cell mean 53s CPU vs digits 0.95s | walltimes in store | Profile one mnist `evaluate_cell` after campaign (sampling profiler, idle machine); fix low-effort tier only (syncs, dataloader, repeated schema work), report rest ranked | Hotspot list + low-effort fixes landed with before/after cell walltimes |

Solutions established by the same campaigns (do not regress): fixed-count
claims, planned looks declined and sequential sizing deleted (rows 10-14);
one training path (plasticity ladder migrated, routing surface exposed);
node status caching + WAL-signature fix (rows 12-13); artifact recovery
incl. `-wal` sidecars after a kill (rows 12-13). Fan-out lesson: identical
jobs per node duplicate work (180/181 ovh keys already measured locally) —
extra compute must receive disjoint tasks/entry slices to pay.


| campaign | **search stage + gate PASS 2026-12-12 (15)** | Local loop `--up-to search` (after C8 dataloader fix, watchdog floor, CPU device): explore stages exhausted under prior batches, one search pass per task (8 rows each, 30 ok / 1 timeout / 1 genuine long settle trial). Store: 20 batches / 918 results (784 ok). Coverage gate PASS on xor/digits/split_mnist/mnist: 252 legal — 209 measured, 60 refused, 3 blocked, 0 thin. Best: xor 1.0, split_mnist 1.0, mnist 0.9687, digits 0.9444 (search improved digits from 0.9306; search mnist best 0.9650 feedforward/gradient/ortho_adam). Notable: thermodynamic_contrast produced an ok xor row under search (recurrent/predictive_settling, 0.5275) in a killed run's batch — its startup `illegal` errors are task/settings-scoped, feeding challenge C2. Loop stopped on stage exhaustion, not budget (spent 32/240). |
| challenge probes | **C1-C4 verdicts + void-refusal wiring 2026-12-12 (16)** | Probes on xor/digits (`scripts/probes/todo135_refusal_challenges.py`): C1 confirmed — sequence credits die at compose even with task_refusal patched out (`sequence_credit_requires_recurrent_geometry`); implementations cannot consume flat batches. C4 confirmed — causal_transformer trains on digits (rank-3 declared shape, vision patch mode) and the token-lane refusal is correct on flat tasks. C2/C3 root-caused: every `illegal` error in the store is a cross-axis void rule (surrogate->routing, thermodynamic->settle dynamics, diffusion->recurrent, settle dynamics->their credit sets, readout-plasticity x gradient) enforced at compose but missing from `task_refusal`, so cells died in workers instead of refusing — this also explains C6's settle-dynamics 0-ok startup rows (paired with the reference by the one-axis sweep, never with their required credits/geometries). Fix: `task_refusal` now applies the compiled void constraints (cached compile; single source remains the legality registry, which `System.validate` already evaluates). Correct pairings verified legal + trainable; locks in `test_task_shape_refusal_lock`. C8 done (f7ff64db). Remaining open: C5 pair enumeration, C6 settle pairings trainability, C7 tuned verdicts. |
| post-6 | **handoff 2026-12-12 (17)** | Plan updated for a fresh session: state snapshot, resume checklist, ordered next work (C5, C6, C7, widen tasks, confirm on operator decision), and measured constraints (CPU>GPU here, fingerprint lineage, ovh stood down at 0.33x with disjoint-work requirement). 10 commits unpushed pending operator go-ahead. |
## Remaining

**Resume checklist (round-6 close-out) - done 2026-12-11 except the ovh tail:**
1. [x] `scripts/run_local_gates.sh` green (numbers in the round-6 row above).
2. [x] `COVERAGE=1` population run; ratchet re-baselined (`--update` from
   `logs/coverage.json`, 38638 statements / 26387 covered) and re-checked held.
3. [x] Round-6 row closed with final numbers; last Definition-of-done box
   checked; committed. `docs/report/todo131/*` regeneration included (see
   the round-6 row); demo `run_records` churn reverted.
4. [x] `git push origin main` - pushed `533ae432` 2026-12-11 (operator
   go-ahead).
5. [x] ovh as measure node - done 2026-12-12: relaunched by the operator
   (`comp node serve`, `--allow-from 71.182.163.12`, no token; status ok).
   Proven end to end: `node call status`, real `measure --task xor` jobs
   (done, rc 0), batch artifacts downloaded and read back, header version
   matching the node's `code_version` fingerprint. The first job's row
   recorded `error` (vision extra missing on the node, 0 epochs - the
   crash-as-row design working); after the operator synced the extra and
   restarted the node, the rerun row is `ok`, `val_acc` 1.0 at 1 epoch.
   The lab `/v1/update` mechanism cannot apply a lab-era tree to it
   (smoke imports the deleted `computronium.lab.node`; restart re-enters
   the deleted lab serve) - not needed: the node already runs measure
   code.

Nothing beyond that in the rounds table. Round 6 (above) finished the deletion,
switched `comp` to `computronium.measure.cli:main`, updated
`AGENTS.experimenting.md` and the README, and re-pointed
`scripts/simplify/capability.py` / `legality_drift.py` at the harvested
registries. Done since round-6 close: DuckDB removal and release-gate
profiling (leftovers above), ovh as measure node (checklist item 5),
the substrate ladder's switch to `evaluate_cell`, sequential-stopping
sizing of confirm lists (removed 2026-12-12, row 10), and node
commit-push. What remains is the named leftovers above; each now
carries its trigger, next concrete step and acceptance condition in
"Remaining work, clarified 2026-12-12" at the end of this section. The
frozen-lab-results trigger is still unmet (census in post-6 row 5).

Round 5–6 seams, by design:

- Node job records persist under `<results-dir>/node-jobs/` (the node's
  own state, like the lab's); they record no conclusions — artifacts
  lists are recomputed from file mtimes at job finish, and `/v1/status`
  rescans the ExperimentBatch files per request.
- A node serves one job at a time and binds `--host` as given (default
  loopback). `--allow-from` (alias `--auth-host`) restricts accepted
  clients by IP/CIDR/hostname at connection level, before any token
  check; with neither token nor allowlist the node trusts its bind
  address only — binding beyond loopback without one of them is the
  operator's explicit choice. Multi-node assignment landed 2026-12-12
  as client-side fan-out (`node call --also`, post-6 row 7); pushing
  commits landed the same day.
- The loop confirm seam from round 4 stands: confirm fires only after
  explore+search are exhausted in a run and needs 20 results; pooled
  claims need ≥3 tasks/≥2 families with I² ≤ 0.5.
- The timeout-marker census is closed (round 4); new marked tests add
  their KNOWN_LONG row in the same commit.

### Resume here (handoff 2026-12-12, rows 10-16 landed)

**Active successor: `TODO136.md`** (drafted 2026-12-12). This file is now
the record; TODO136 is the queue. Start there in a fresh session.

State at handoff: HEAD `3a0cc65b`, **10 commits ahead of `origin/main`, not
pushed** (push needs operator go-ahead, as before). Working tree clean; no
loop or node process running; no supervisor lock. Evidence store
`results/exp/`: 20 batches / 918 results (784 ok) at the row-15 report;
coverage gate **PASS** on xor/digits/split_mnist/mnist (252 legal: 209
measured, 60 refused, 3 blocked, 0 thin). Best: xor 1.0, split_mnist 1.0,
mnist 0.9687, digits 0.9444.

Resume checklist:

1. Dev-env smoke (`uv run python -c "import optuna, scipy, torchvision,
   pytest"`) and `git status` / `git log --oneline -5`.
2. Operator decision: push the 10 unpushed commits.
3. Pick next work from the ordered list below; the challenge table
   (C1-C8) above rows 10-16 records verdicts already reached.

Next work, in order:

1. **C5** geometry x shape refusals (14 rows): enumerate exact pairs from
   the store failure map; probe each on digits/xor via direct
   `evaluate_cell` (bypass pattern in
   `scripts/probes/todo135_refusal_challenges.py`).
2. **C6** settle pairings with their *required* partners (diffusion +
   recurrent + its credit set; error_predictive_coding /
   predictive_settling + equilibrium/local_goodness credits; pc_alm
   dynamics + pc_alm credit; spike_integration + temporal_trace): now
   legal cells after row 16, so small direct probes first, then let loop
   search reach them.
3. **C7** flat credits (homeostatic, pc_alm, temporal_trace,
   target_inversion) under a real search budget: loop search passes wrote
   only 8 rows/task; use `comp search` per task with a named trial budget
   for verdicts.
4. **Widen tasks:** loop `--up-to explore` over the remaining registered
   tasks to price them (only xor/digits/split_mnist/mnist are priced).
   Reference mnist cells now cost ~5 s amortized after `f7ff64db`;
   settle cells still 40-300 s.
5. **Confirm stage** only on operator decision (claim-grade semantics).

Constraints and measured facts a fresh session must not relearn:

- **Device: CPU.** GPU measured slower at these cell sizes (5.47 s vs
  5.26 s profile cell; 8.6 s vs 4.75 s full epoch amortized). Relaunches
  used `OMP_NUM_THREADS=4 MKL_NUM_THREADS=4`.
- **Fingerprint:** any code change starts a new version lineage (old rows
  stay exploratory evidence); docs/tests do not enter it. Prices stored
  for mnist predate the dataloader fix — re-derive from new-version rows.
- **Probes on digits/xor;** mnist only to confirm. Direct `evaluate_cell`
  probes persist nothing.
- **ovh stood down** by the operator (serve stopped on that machine). If
  reused: restart serve, `node call update` first (ovh is behind by the
  perf/watchdog/void commits; its fingerprint is constant across updates
  — no `.git` there), and give it **disjoint** work: identical fan-out
  duplicated 180/181 keys. Measured ovh speed: 0.33x local.
- **Search-stage pool is serial by design** (ask/tell; one worker, churn
  on timeout discard). Watchdog floors at 30 s (`6d3a4887`).
  `walltime_s` in mixed chunks is collection latency, not pure execution
  — small-task prices in mixed startup chunks are inflated.
- Claim semantics are fixed-count (planned looks declined, sequential
  sizing deleted, row 10). Do not rebuild them without an operator request.


### Remaining work, clarified 2026-12-12

Nothing below is blocking: the rounds and the Definition of done are
closed. Each item states the event that starts it, the next concrete
step, and how completion is recognised. Items needing an operator
decision say so; do not start them on inference.

| leftover | trigger | next concrete step | done when |
|---|---|---|---|
| Routing ladder on the one training path (`validation/routing_ladder.py`: bespoke `RoutingNet`, `_gradient_gap` probed mid-training at declared `PROBE_STEPS`) — **composed surface done 2026-12-12** (post-6 row 10) | Audit correction: `RoutingGeometry` already exists on the geometry axis and trains through `evaluate_cell` (xor probe ok) — no new primitive was needed; the earlier 'no routing geometry' verification was wrong. Structural remainder: the composed geometry has one gate, so the bespoke depth stack (1->8 selections, `GROWTH_DELTA`) has no composed equivalent and stays as the depth instrument | Done: `RoutingGeometry.router_parameters()`; locks beside the routing-ladder tests (gate surface; STE-vs-soft gap on the composed gate with the soft reference finite-difference-validated within `REFERENCE_TOL`) and an `evaluate_cell` routing-cell lock. No numeric match to the bespoke net is claimed — different architecture, different data |
| Plasticity ladder on the one training path (`validation/plasticity_ladder.py` via `core.continual.run_continual_learning`, arms from `_ARM_BUILDERS`) — **done 2026-12-12** (post-6 row 10) | Audit correction: the `local` arm is PEPITA *credit* (credit axis), not a missing plasticity primitive; all four arms compose (pepita/gradient x euclidean/elastic_consolidation) and train continual cells through `evaluate_cell` (probe: accuracy matrix + BWT/forgetting metrics) | Done: `_run_cell` builds arms via `_arm_coordinate` and calls `evaluate_cell(continual_tasks=5, batch_size=1)`; `LadderCell` fields map from cell metrics (`state_mb` from `auxiliary_mb`); verdict logic unchanged; `CLConfig`/`_ARM_BUILDERS` now serve only the runner's own suites | Landed locks: `_arm_coordinate` mapping for all four arms beside the ladder verdict locks; continual `evaluate_cell` matrix locks (post-6 row 8) cover the path |
| Claims adopt planned looks — **declined 2026-12-12** (post-6 row 10) | Operator decision: judged unnecessary experiment micromanagement. The pre-freeze sequential sizing that already used `sequential_decision` was removed in the same pass; confirm lists are fixed-count at the house floor (`CONFIRM_PER_LIST`) via `fresh_seed_lists` | None. Do not rebuild planned looks or seed sizing without a new operator request | Fixed-count claim checks unchanged; `sized_seed_lists`, `seed_sizing`, `sequential_decision` and their locks deleted; existing claim locks green |
| Frozen lab results as labelled exploratory evidence (`results/lab/*.sqlite3`, unknown code version) | Round-2 pricing shows re-measuring every legal pair exceeds the compute budget. Still unmet and unevaluable on 2026-12-12: coverage is 2024 legal pairs with 0 priced (local `results/exp` empty) and no budget hours named | Operator names a budget in hours; once at least one priced batch per task exists, sum `price_s` over legal entries from `coverage_entries`. Only if that total exceeds the budget: add a report-only reader that imports lab rows labelled with their unknown version. Claims are unaffected either way | Either the priced total fits the named budget (trigger closed, nothing imported) or the importer ships with a lock proving lab rows can never enter a claim check |
| Historical probe scripts importing the deleted lab — **done 2026-12-12** (post-6 row 9): the 9 deleted, ban extended | Decision taken under the standing "get it all working" instruction: delete, do not repoint — all 9 import abolished lab types (`Box`, `CellSpec`, `Store`, defect tables) with no measure equivalents; repointing would rewrite historical experiments against the system that replaced them. No living doc or code referenced them (only historical TODO127/128/130 and `docs/pilot/` records, kept as history); git history retains the files | Done: `test_no_lab_imports` covers `scripts/probes/` and passes over the remaining 289 probes; capability freeze unaffected |
| Multi-node task assignment — **done 2026-12-12** (post-6 row 7) | Implemented ahead of the second physical node: `node call --also HOST:PORT` (repeatable) fans one request out over `--host/--port` plus every `--also` node; a run posts one job per node and polls them concurrently, `status` reports per node, `update` pushes to each in turn. Single-node output and exit codes unchanged | — | `test_a_run_fans_out_over_two_nodes` beside the node-job locks: one call, two nodes, both produce an ok ExperimentBatch; a malformed `--also` is refused at parse. Fan-out exposed a real defect: node job ids (`job-{stamp}-{counter}`) collide across nodes within one second, so client pending state is keyed by node, not job id |
| Physical hardware runs (measure currently runs simulated substrates) | Hardware is available to run on | Serve a node on the hardware; its batches already record the device in the header/code version, so no schema change is expected | A batch from the hardware node shows the physical device and trains; reports keep stating simulated vs physical wherever the distinction matters |
