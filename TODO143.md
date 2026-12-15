# TODO143 — the loop cannot stop when it is decided

## Why

The SEC loop spends results until a clock or a frozen `n_max` says stop. It has
two instruments for the other question — *is the decision already made?* — and
neither works:

- **The claim interval is fixed-n.** `paired_comparison` bootstraps over the
  whole seed list, and the confirm stage builds every job before the first byte
  is written (`measure/loop.py:530-538`). A real effect pays all 2 × 5 rows; the
  store's two confirm batches both ran n = 10.
- **The heartbeat is written and never read.** A thread *in the child* writes
  the job's file every 15 s (`measure/runner.py:120-137`, started by
  `run_experiment` at `:178`), and the parent records the age at the kill
  (`:440-449`) — but nothing kills on it. Of 11 timeout rows, 8 carry an age of
  0.161–15.088 s: every one was still beating when the wall-clock watchdog cut
  it. The row at 406.647 s is a child whose beat thread stalled for 6.7 minutes
  while its process lived: the signal can see a wedge, and no rule reads it.

`AGENTS.experimenting.md` states both mechanisms as binding: *"Until a
confidence-sequence helper exists, `paired_comparison` is fixed-n"*
(:284-286) and *"the runner kills on a stale heartbeat as well as on its
watchdog"* (:307-308). One is a deferred capability, the other describes
code that is not there.

**Status: active, drafted 2026-12-14 at `b128b4e3`; items 1-6 landed the
same day and the release pass is green.** Successor to `TODO142.md`; the thin
block is 645 → 76 and the failure map is the open round.

## Done when

- [x] An always-valid interval exists for a paired metric difference, and its
      coverage lock passes: over 1,000 fixed-seed null sequences the fraction
      whose boundary ever excludes 0 is at most alpha; the boundary at `n_max`
      is not narrower than the fixed-n interval. 2,000 runs: 0.0235 normal
      and 0.044 skewed at `alpha = 0.05`; the look-4 decision on the stored
      digits claim; the final interval 1.63× the fixed-n width.
- [x] A confirm batch stops at the first seed pair whose boundary decides, and
      records `n`, the boundary and `stop_reason`; a batch whose boundary never
      decides runs to the frozen `n_max` and reports the same interval. The lock:
      7 passed (`test_a_confirm_batch_stops_when_decided.py`); a decisive
      effect stops after 2 looks (8 jobs of 20) and a null spends all 20.
- [x] `comp report --batch <confirm> --gate decision` is a predicate: exit 0
      when the interval is decided, 1 while it is not. The lock: 4 passed
      (`test_the_decision_gate_is_a_predicate.py`), including a batch with no
      confirm header (1) and a decided interval read from the JSON report (0).
- [x] A child whose beat thread stops is killed on its stale heartbeat; a
      child that keeps beating is not; the timeout row carries the beat age and
      names the stale cause. The lock: 4 passed
      (`test_a_wedged_child_is_killed_on_its_beat.py`) with real children and
      real signals; the killed child exits on -9 and the row names the age.
- [x] The two stored fixed-n claims keep their verdicts: this changes what a
      new claim may do, not what an old one said. Re-read at the store:
      `digits` claim (mde 0.0399, lo 0.1848) and `cifar10` descriptive
      (hi 0.0110), both `looks = 1` and `stop_reason = n_max`.
- [x] Code round green: `static` plus the fast suite; the release pass at the
      round close. Static PASS (107 tests); fast suite 2451 passed, 285 skipped
      (82 s, and 132 s on a re-run at the commit under host load). Release
      pass at `95c3a973`: property 2208 passed (112 s); primitives 128 passed,
      132 skipped (27 s); acceleration 266 passed, 75 skipped (233 s); unit 819
      passed (378 s); serial smoke ok; `local gates: PASS`. The serial smoke's
      `Coverage gate: FAIL` line is the demo store's data verdict (48
      `not_measured` entries), not the gate's status.

## Audit (2026-12-14 at `b128b4e3`)

Probe `scripts/probes/todo143_stop_instrument_census.py` reads `results/exp`
with the live instruments (`coverage_entries`, `coverage_gate`,
`evaluate_claims`) and the recorded heartbeat ages
(`logs/todo143_stop_instrument_census.log`):

```
store: 48 batches (explore 35, search 11, confirm 2); 4620 rows
       (ok 3668, refused 740, error 201, timeout 11)
coverage: legal 1562 (measured 874, thin 645, blocked 34, unattributed 9);
          illegal 818 (refused 739, not_measured 67, measured 12)
gate: FAIL (645 legal entries thin)
thin: 645 over 30 tasks; all-thin 4: char_ngram, circles,
      quantum_circuit_learning, spiral
claims: 2 confirm batches
  n 10; mde 0.032854 margin 0.010000 resolves False; verdict claim
  n 10; mde 0.004124 margin 0.010000 resolves True; verdict descriptive
heartbeat: 67 rows carry an age; timeout rows 11 (3 without, 8 in
           [0.161, 15.088]); max age any row 406.647; median 13.043
```

| # | instrument | what the code does | evidence | consequence |
|---|---|---|---|---|
| 1 | claim interval | bootstrap CI + sign-flip p over the whole list | `validation/preregistration.py:426-470` | a claim can only be read at `n_max` |
| 2 | confirm stage | freezes the header, then builds all 2 × 5 jobs | `measure/loop.py:530-538` | no pair is evaluated before the last is spent |
| 3 | always-valid interval | absent; the doc names it as the blocker | `AGENTS.experimenting.md:285-286` | a fixed-n CI read at k < n_max is not valid |
| 4 | power rule | `PairedComparison.resolves` has no caller; `claims._verdict_for` inlines `mde <= margin` | `preregistration.py:352`, `claims.py:826-831` | one rule, two homes, one of them dead |
| 5 | heartbeat | a thread in the child writes the file every 15 s; the parent records the age at the kill and never kills on it | `measure/runner.py:120-137, 178, 440-449` | a wedged child and a live one are cut the same way: at `--timeout-s` |
| 6 | per-epoch heartbeat | the doc claims one beat per epoch and a kill on staleness; the code beats every 15 s and never kills | `AGENTS.experimenting.md:87-88` | the kill rule the doc asserts has no reader |

The store's two claims are both `n = 10` because 10 is the floor
(`CONFIRM_PER_LIST = 5`, two lists), not because 10 decided anything. One of
the two resolves its 0.01 margin (`mde` 0.0041); the other does not (0.0329),
which is a statement about its spread, not about its verdict.

## Design decisions (binding for this plan)

- **Bounded differences only.** A metric difference is bounded when the ruler
  is: accuracy and F1 differences lie in [−1, 1] by construction. The interval
  takes the bound as an argument; a metric with no bound (a loss) refuses the
  sequential path and stays fixed-n. Refusing is a box statement, not a
  verdict.
- **Freeze the schedule, not the result.** The header declares alpha, the
  bound, the seed order and `n_max` before the first job. A boundary whose
  spending schedule was chosen after seeing a result is post-hoc and cannot
  carry a claim.
- **One interval per verdict.** The verdict, the power gate and the early-stop
  predicate read the same boundary object; `mde` is the boundary's width at
  `n_max`, not a second estimate.
- **A stopped claim says so.** `stop_reason` is `sequential` or `n_max`; a
  sequential stop is never rendered as a fixed-n CI, and a fixed-n claim is
  never re-read as sequential.
- **The boundary is the pre-registered group-sequential interval.** Each look
  is the two-sided Student-t interval at `1 - alpha / looks`, and the union
  bound over the frozen looks holds the whole sequence at `alpha`;
  `looks = 1` is the fixed-n interval, so one primitive serves both designs.
  Measured on the store's decisive claim: look 4 of 10 decides it (digits,
  a 0.076 lower bound against a 0.01 margin), and the final interval is 1.63×
  the fixed-n width. The spending is half the alpha per look, because the
  t model missed 0.0765 of a bounded skewed null at the full alpha; corrected,
  the same 2,000 fixed-seed runs miss 0.0235 (normal) and 0.044 (skew). The
  betting (hedged-capital) boundary was not needed: this one decides, and it
  needs no distributional bound to be valid.
- **The kill is a liveness signal, not a budget.** The beat stays at 15 s
  (one thread in the child, already written); a job is stale after two missed
  beats (`2 × HEARTBEAT_S`), which no live child reaches — the store's eight
  live kills were cut at 0.161–15.088 s. The wall-clock watchdog still caps
  the run, so a heartbeat that fires cannot extend a cell past its watchdog.
  The doc's "one heartbeat per epoch" sentence is corrected to the 15 s beat
  in the same change: a doc that names a mechanism the code does not have is
  the defect this plan is about.

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | always-valid interval | `statistics.py` has bootstrap/permutation/dz only | shipped as `confidence_sequence` + `ConfidenceSequence` in `core/statistics.py` (re-exported from `validation/statistics.py`): group-sequential t intervals at `1 - alpha/(2 * looks)`, `looks = 1` is fixed-n |
| 2 | coverage lock | no lock exists for a sequential interval | shipped as `tests/unit/validation/test_confidence_sequence_lock.py`: null coverage at every look, replay, fixed-n equivalence, decisive/never-decisive golden cases, look-count spending |
| 3 | harness | `paired_comparison` fixed-n; `resolves` dead | add `SequentialComparison` + `sequential=True`; `resolves` reads the same boundary; `_verdict_for` calls `resolves` instead of re-deriving it; amend the doc sentence that names the gap |
| 4 | claims + report | no `n`/boundary/stop-reason in the claim view | the claim row carries the interval, `n` and `stop_reason`; `--gate decision` exits 0 when decided, 1 while undecided |
| 5 | confirm stage | all jobs built before the first runs | evaluate pair by pair in seed order, stop at the first decided interval, record the stop; the frozen header declares the schedule either way |
| 6 | heartbeat | child-side beat, no kill | the parent kills a job whose age exceeds `2 × HEARTBEAT_S`, leaving a `timeout` row with `cause="stale heartbeat"` and the age; locks: a wedged fake child is killed, a slow but beating child survives |

## Non-goals (closed — do not re-litigate)

- No re-verdict of the two stored fixed-n claims: their interval was frozen
  before this plan.
- No second noise estimate: the boundary reads the same paired differences the
  verdict does.
- No knob tuning, no new task family, no new primitive: this plan adds
  instruments, not cells.
- No gate on the coverage report's thin block: measuring 645 entries is
  experiment work with its own cost, not a code change.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-14 | drafted | Census at `b128b4e3`: 2 fixed-n claims, 11 wall-clock timeouts with a parent-written heartbeat age; probe written (`logs/todo143_stop_instrument_census.log`). |
| 2026-12-14 | audit corrected | the heartbeat is written by the child, not the parent (`runner.py:178`); the divergence is the missing kill and the doc's per-epoch claim, not a parent-side beat. |
| 2026-12-14 | gates | static green (ruff format/check, pyright ratchet 0 errors); `tests/unit/validation` 137 passed; fast suite 2525 passed, 4 failed under host load (load average 20, a foreign `llama-server` holding 7.6 GB at 75% CPU), and the 4 pass in a serial step per `AGENTS.testing.md`'s contention rule. |
| 2026-12-14 | items 1-2 landed | `core/statistics.py`: `confidence_sequence` + `ConfidenceSequence` (group-sequential t intervals, `looks = 1` is fixed-n); lock `tests/unit/validation/test_confidence_sequence_lock.py` 9 passed; null type-I 0.0235 (normal) and 0.044 (skew) over 2,000 runs; the stored digits claim decides at look 4. |
| 2026-12-14 | item 3 landed | `SequentialComparison` + `sequential_comparison` read one boundary (`n`, interval, `stop_reason`, `resolves`); claims' `_combined` builds it from the frozen header's `looks`, and `_verdict_for` reads `decided`/`resolves` instead of re-deriving the power gate. Lock `test_sequential_verdict_lock.py` 7 passed; `looks = 1` equals the one-look interval exactly. |
| 2026-12-14 | item 4 landed | the claim row carries `looks`, `stop_reason`, `decided` and `side`; `report --gate decision` exits 0 on a decided interval and 1 otherwise; the report's claim table and batch list name the stop (`n=… stop=…`, `stopped at a decided look`). Lock `test_the_decision_gate_is_a_predicate.py` 4 passed. |
| 2026-12-14 | item 5 landed | the confirm pass freezes `looks = n_max` and `sequential` in the header, then runs one seed index per look and stops at the first decided look; `PassOutcome.stop_reason` and the loop's summary say which stop ran. Lock `test_a_confirm_batch_stops_when_decided.py` 7 passed. |
| 2026-12-14 | item 6 landed | the beat file names the child's pid; the parent polls it and kills a job older than `2 × HEARTBEAT_S`, writing `status=timeout`, `cause="stale heartbeat"` and the age, and discards the pool. `Pool(heartbeat_s=…)` makes the rule testable at 20 ms. Lock `test_a_wedged_child_is_killed_on_its_beat.py` 4 passed with real children and real signals. |
| 2026-12-14 | one p-value | `sign_flip_p` moved from `claims.py` to `core/statistics.py` (exact sign flips up to 20 pairs, sampled above); the claim path and the sequence read it, so the paired p has one home. |
| 2026-12-14 | docs corrected | `AGENTS.experimenting.md`: the fixed-n-only sentence now names `confidence_sequence`, the frozen `looks` and the stopped batch; the per-epoch heartbeat claim is corrected to the 15 s beat and the stale kill; `floor_for` → `primary_pass_bar`. |
| 2026-12-14 | gates | affected 1004 passed (48 s); static PASS (107 tests); fast suite 2451 passed, 285 skipped (82 s; 132 s re-run at the commit). The four new locks are not in `configs/fast_suite.txt` yet: that list is a measurement, regenerated at the next coverage run. |
| 2026-12-14 | committed | `ff113542`: items 3-6, one p-value and the doc corrections; gates green. |
| 2026-12-14 | release pass | `run_gates.py full` at `95c3a973` (load 1.97): property 2208 (112 s), primitives 128 passed/132 skipped (27 s), acceleration 266 passed/75 skipped (233 s), unit 819 (378 s), serial smoke ok; `local gates: PASS`, exit 0. Item 6 closes; the measurement rounds stay open. |
| 2026-12-14 | one seed per thin entry | `d19e550b`: `_classify` returns the scored seed ids, `_choose_pass` spends only the seeds an entry lacks. Lock `test_a_thin_entry_costs_one_seed` 4 passed; the score lock now reads the ids (`dfa8c55d`); live: 18 rows closed 18 thin entries where the old code spent 36 for 9. |
| 2026-12-14 | thin: the four all-thin tasks | 196 thin entries → measured with 420 rows (pre-fix behaviour: two rows each, 224 wasted); 49 measured + 19 refused per task. |
| 2026-12-14 | thin: the rest | 431 thin entries took 431 rows in one pass (ok 320), then 59 (ok 35); thin 645 → 76, measured 886 → 1455, rows 4620 → 5548, batches 48 → 55. The coverage gate's one reason is now `76 legal entries thin`. |
| 2026-12-14 | committed | `d19e550b` + `dfa8c55d`: the fix and its two locks; static PASS (107 tests); measure + validation 101 passed. |
| 2026-12-14 | thin: the last entries | 9 thin → 2: 76 rows closed 67 at 4 workers, then 9 rows closed 6. The 16-worker rows were kills (OOM), not measurements. |
| 2026-12-14 | thin: the failing cell | `tiny_shakespeare` / `credit=random_projections` raised a shape error on some runs only (feedback reused across geometries). `6cb68512` keys the cache and refuses an unsupported chain by name; the cell is `measured` at `[0, 1]`; fast suite 2529 passed, 207 skipped (88 s), static PASS. Thin 2: `acrobot`/`pendulum` `dynamics=lazy`, seed 1 timeouts at 120/300/400 s, seed 0 ok. |

## Remaining work

- **The thin block: 2 entries left of 645.** One more *scored* seed each
  makes an entry `measured`, and after the fix one row buys it. Closed:
  `char_ngram`, `circles`, `quantum_circuit_learning`, `spiral` (196 entries)
  and the five cheapest (`cora`, `iris`, `xor`, `graph_classification`,
  `citeseer`, 18); the general pass took 431 → 76 with 431 rows (ok 320) and
  59 (ok 35); a fourth pass at 4 workers closed 67 more.
  **The 16-worker passes read as failures, not measurements:**
  `journalctl -k` shows global OOM kills in the same hour and a foreign
  `llama-server` held 6.6 GB of this 31 GB box, so the thin rows carried
  `cause=instrument` (`signal 9 from outside`) and `timeout`. At
  `--workers 4` the same entries ran: 76 rows, ok 67.
  **`tiny_shakespeare` with `credit=random_projections` was a defect, not a
  slow cell:** it raised `mm: mat1 and mat2 shapes cannot be multiplied
  (4096x40 and 120x40)` in `_transformer_path` on some runs only — the FA
  feedback was built once per credit instance and reused across geometries.
  `6cb68512` keys the cache by weight names and widths (lock
  `test_the_feedback_walk_refuses_a_misaligned_chain`, 3 passed) and the
  cell is now `measured` at seeds `[0, 1]`.
  The 2 left are `acrobot` and `pendulum` with `dynamics=lazy`: seed 0 is
  `ok` (70 s and 112 s), seed 1 times out at 120/300/400 s. They are the
  failure map's next item, and a knob (the timeout and the worker count)
  before they are a defect.
- **The fast lane's list.** `configs/fast_suite.txt` predates five locks this
  plan landed — `test_confidence_sequence_lock`, `test_sequential_verdict_lock`,
  `test_the_decision_gate_is_a_predicate`, `test_a_confirm_batch_stops_when_decided`,
  `test_a_thin_entry_costs_one_seed` — and `test_a_wedged_child_is_killed_on_its_beat`.
  The list is a measurement, not a rule: regenerate it with
  `scripts/probes/probe_fast_suite.py` at the next coverage run;
  `configs/fast_suite.candidate.txt` is the pending proposal (193 files).
- **The failure map.** `comp report` names 1,111 failure rows in 1,018
  (cause × system × task) clusters over 44 causes and 0 fix tests: every cause
  has been recorded and none triaged into a failing test. That is a
  defect-triage round of its own (the `comp fix` path exists and has never run),
  and the 76 thin entries left above start it.
- **The archived campaign stores.** 50 DuckDB files under `results/` (636 MB)
  have no reader: `duckdb` is not in the environment. They are the retired v1
  surface's records, archived rather than analyzed.
- **The 12 illegal-but-measured entries** are the known legality drift, not a
  defect: `experiment/legality_drift.py` owns that census (TODO128 R3).
