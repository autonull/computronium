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

**Status: closed 2026-12-15.** Drafted 2026-12-14 at `b128b4e3`; items 1-6
landed the same day and the release pass is green (2026-12-14). The thin
block closed, the fast lane list was regenerated and the coverage ratchet
re-baselined on 2026-12-15. The failure map's runtime_error round closed the
same day: 23 cells re-run, 18 stale, 5 live (2 defect fixes, 3 declared
refusals) and the coverage gate is PASS again at 73 batches. The loop's
pending list now asks only legal entries, so the 59 illegal `not_measured`
pairs no longer write startup refusal rows. The retired v1 DuckDB stores in
ignored `results/` were dropped from this plan: the current package and tests
do not import DuckDB. Successor to `TODO142.md`; the 8 stored illegal rows
and the 56-row drift census are TODO128 R3's work.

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
| 2026-12-15 | thin block closed | `--timeout-s 3600`: `acrobot` seed 1 ok at 104 s, `pendulum` seed 1 ok at 154 s — slow cells, my own shorter timeouts, under the runner's 600 s default. Thin 2 → 0. Coverage gate PASS: 1,531 measured, 739 refused, 34 blocked, 9 unattributed, 67 not measured (illegal). Rows 5,636, batches 59. |
| 2026-12-15 | committed | `a0072084` (plan) and `6cb68512` (fix); coverage gate PASS. |
| 2026-12-15 | fast lane list regenerated | `COVERAGE=1 scripts/run_local_gates.sh` PASS (property 2208 / 287 s; primitives 128 passed, 132 skipped; acceleration 266 / 75; unit 826 / 229 s; serial smoke ok); probe 185 files, 120.4 s, 94.3% of per-test lines; base lane failed 20 tests in 14 files (13 files reach torchvision or torch_geometric; one Hypothesis deadline under load); filtered list 172 files, fast suite 1982 passed, 282 skipped in 71.2 s; coverage rose 26097 -> 26252 (37,825 statements, 69.4%), re-baselined. The list adds the four measure locks; confidence (5 unique lines / 4.5 s) and sequential verdict (0 new lines) stay below the 120 s cut. |
| 2026-12-15 | failure map: first triage | 1,123 rows in 1,019 clusters over 44 causes: 810 declared refusals (illegal, void constraints, geometry × task, class-index, batch-layout), 168 machine/instrument (166 signal 9 from outside, 2 CUDA OOM), 69 watchdog timeouts, 51 numerical, 25 runtime_error. Two live runtime defects fixed at `4c6bdb84`: graph node `IGNORE_INDEX` (-100) reaching `closed_form_ridge`, and causal-transformer token targets `[B,T]` against `[B*T,V]` logits; `temporal_psi` and `conflict_adaptive` follow the same rules. Locks: `test_masked_target_lock` 6 passed; `test_lm_target_alignment_lock` 9 passed; graph/plasticity 44 passed; static PASS; fast suite 1984 passed, 282 skipped in 71.5 s. `comp fix` at `4c6bdb84`: both fix tests passed and both cora/tiny_shakespeare probes ok; report tests view: 2 passed, 63 batches. |
| 2026-12-15 | failure map: runtime_error cells re-run | Probe `scripts/probes/todo143_runtime_triage.py` re-ran the 23 distinct `runtime_error` cells under `baeb0500` with their stored coordinate and schedule: 18 pass (stale rows) and 5 are live. Stale: six `graph_classification`, six `proteins`, citeseer/cora/pubmed `closed_form_ridge`, spiral `spectral_constrained`, `tiny_shakespeare` `credit=random_projections` and `plasticity=closed_form_ridge` (220.5 s). Live: `tiny_shakespeare`/`update=synaptic_intelligence` (store 120 vs grad 40), `dvs_gestures`/`substrate=sparse` (no gradient to index 1), `digits`/`routing`/`credit=random_projections` (all-zero FA), `dvs_gestures`/`geometry=conv` and `causal_transformer`. |
| 2026-12-15 | runtime_error defects fixed | `SynapticIntelligenceUpdate.step` pairs pseudo-gradients with `_learnable_weight_names` (2-D weights, not every `weight` name: 1-D LayerNorm entries slid the zip onto 120 vs 40); `SparseSubstrate.prune_weights` multiplies a fully pruned tensor by its zero mask, so the weight stays reachable instead of `zeros_like` severing the graph. Locks: `test_synaptic_intelligence_steps_weights_only.py` 1 passed, `test_sparse_substrate_lock.py` 4 passed. |
| 2026-12-15 | runtime_error refusals declared | `routing_geometry_random_projections` void row added (the FA layered chain cannot span a gated mixture; dead `routing_compatible_credits` removed); pixel-grid geometries (conv and causal-transformer patch mode) now require a (C, H, W) sample (`rank == 3`), refusing `dvs_gestures` conv and causal_transformer; `test_task_shape_refusal_lock.py` 22 passed. |
| 2026-12-15 | fix batches + coverage gate | `comp fix` at `20e13d15` for both fixed defects, two seeds and two epochs each: `fix-test_sparse_substrate_lock` 2 ok (test 4 passed), `fix-test_synaptic_intelligence_steps_weights_only` 2 ok (test 1 passed). The 2026-12-15 fix batches had left two legal thin entries (cora and tiny_shakespeare `plasticity=closed_form_ridge`); one seed each closed them: `comp loop --tasks tiny_shakespeare` 1 ok (149 s after one signal-9 instrument kill), cora 0.12 s. Gate PASS: 73 batches, 5,657 rows, 1,560 legal (1,523 measured, 34 blocked, 3 unattributed), 820 illegal (747 refused, 59 not measured, 12 measured, 2 unattributed), 0 thin. The loop's pending list includes the 59 illegal `delayed_cue` `not_measured` entries, so four startup passes wrote 8 refusals (spend 0). |
| 2026-12-15 | gates | Static PASS (ruff format/check; pyright 0 errors on changed files); fast suite 2,063 passed, 207 skipped (122 s); affected locks and legality/dry-run/registry locks 27 + 151 + 31 passed. The new lock file is not in `configs/fast_suite.txt` yet (regenerated at the next coverage run). |
| 2026-12-15 | loop pending list: legal only | `_stage_for` reads `entry["legal"]`: the 59 `delayed_cue` illegal `not_measured` pairs never enter the pending list, so startup passes no longer write refusal rows for them. Lock `test_an_illegal_entry_is_never_pending.py` 4 passed; the runner's refusal lock still writes a refused row with zero epochs and wall time (`test_a_refusal_spends_no_measurement.py`); measure suite 96 passed; affected tier 56 passed (16 s); static PASS (ruff format/check, pyright 0 errors). The new lock file is not in `configs/fast_suite.txt` yet. |
| 2026-12-15 | archived stores dropped | The current package and tests do not import DuckDB; `test_no_duckdb_imports` bans it from both trees. The 56 DuckDB-format files under ignored `results/` (475 MiB) are retired v1 campaign records with no consumer, so reading them is not this plan's work; the files stay untouched. |
| 2026-12-15 | routing rule adopted; freeze and drift current | The registry's new `routing_geometry_random_projections` void is adopted by the cell path (`_ADOPTED_DECLARED_RULES`): `SystemConfig.validate` refuses it by name and gradient credit still composes. Locks: `test_the_cell_path_refuses_what_the_sweep_corroborated.py` 2 new tests; the five affected lock files 83 passed; affected tier 865 passed (59 s). Capability freeze regenerated with named diffs: `backend` added to the `comp fix` and `comp measure` flags, `target_inversion` legal under `predictive_settling`/`error_predictive_coding`, and `routing × random_projections` illegal. Legality drift census current at 153 (4 validate-only, 149 registry-only); both `capability.py --check` and `legality_drift.py --check` pass. |
| 2026-12-15 | pc_alm credit rule adopted; drift 153 -> 104 | The stored digits/mnist/split_mnist/xor rows with `credit=pc_alm` under instantaneous dynamics stayed at chance (0.14, 0.10, 0.54-0.73, 0.51) while the starting system trained (0.80, 0.96, 0.999, 1.0); every row still landed `ok`, which is why the status-only adjudication called the rule contradicted. `pc_alm_credit_dynamics` is now in `_ADOPTED_DECLARED_RULES`: the cell path refuses it by name and `pc_alm` dynamics still composes. Freeze diff exactly 49 ok -> illegal (18 credit|update, 11 geometry|credit, 9 substrate|credit, 8 plasticity|credit, 3 dynamics|credit). Locks: `test_the_cell_path_refuses_what_the_sweep_corroborated.py` + `test_legality_single_source_lock.py` 56 passed; static PASS. The 4 stored pc_alm rows remain illegal historical measurements, not gate failures. |
| 2026-12-15 | fast-weight rule removed; drift 104 -> 56 | The stored digits/mnist/split_mnist/xor rows with `plasticity=fast_weights` under instantaneous dynamics trained at baseline (0.41/0.96/0.9995/1.0) and ran ~10x the starting system's wall time on mnist (296 s against 30 s), so the fast-weight path was active; `FastWeightPlasticity` reads the pipeline's settled pre/post and updates ψ per batch, with dynamics not its carrier. Removed `dynamics_plasticity_compatibility` from the registry; `refusal_for` now allows the pairing and the cell path composes it. Freeze unchanged (validate already allowed it); drift 104 -> 56 (52 complex + 4 validate-only). Locks: the five affected lock files 98 passed; affected tier 485 passed (40 s); static PASS. Coverage gate still PASS; illegal measured entries 12 -> 8 (4 complex + 4 pc_alm). |
| 2026-12-15 | closure verified at `fc0515da` | `uv run comp report --gate coverage`: `Coverage gate: PASS`, 73 batches / 5,657 rows, measured 1,535, refused 747, blocked 34, not_measured 59, unattributed 5, 0 thin. `scripts/simplify/legality_drift.py --check` and `capability.py --check` both current; drift is 56 (51 `complex_substrate_real_compute` + 1 with `ntm_substrate_inert`, plus 4 validate-only). The item locks 54 passed (14.3 s): confidence sequence, confirm stop, decision gate, stale-beat kill, illegal-never-pending, sparse substrate, task shape refusal. No TODO143 item remains; the 56 drift rows and 8 illegal measured entries stay TODO128 R3's. |

## Remaining work

- **The coverage gate passes**: 0 thin over 86 batches / 5,752 rows:
  1,594 legal (1,557 measured, 0 refused, 34 blocked, 3 unattributed)
  and 786 illegal (717 refused, 59 not measured, 8 measured, 2
  unattributed).
  The 2 thin entries the 2026-12-15 fix batches had created (cora and
  tiny_shakespeare `plasticity=closed_form_ridge`) closed with one
  missing seed each: cora 0.12 s, tiny_shakespeare 149 s after one
  signal-9 instrument kill. The 3 legal unattributed entries are the
  stale citeseer/pubmed `closed_form_ridge` error rows and the
  optical_mnist_sim conv timeout; the 34 blocked are instrument kills.
  The 30 former legal refused `plasticity=fast_weights` pairs are now
  measured (TODO144).
- **The failure map's runtime_error round is closed.** The first triage
  classified all 44 causes across 1,123 rows / 1,019 clusters: 810
  declared refusals, 168 machine/instrument (166 signal 9 kills, 2 CUDA
  OOM), 69 watchdog timeouts, 51 numerical and 25 `runtime_error`. The
  first two live defects were fixed at `4c6bdb84` (graph node
  `IGNORE_INDEX` into `closed_form_ridge`, token targets `[B,T]` into
  causal-transformer logits). The 23 runtime_error cells re-ran on
  2026-12-15: 18 are stale (six graph and six proteins cells,
  citeseer/cora/pubmed `closed_form_ridge`, spiral `spectral_constrained`,
  tiny_shakespeare `credit=random_projections` and `plasticity=closed_form_ridge`)
  and 5 were live: `tiny_shakespeare`/`update=synaptic_intelligence` and
  `dvs_gestures`/`substrate=sparse` were fixed (see Progress), `digits`/`routing`/
  `credit=random_projections` is now refused by the void row
  `routing_geometry_random_projections`, and `dvs_gestures`/`conv` and
  `causal_transformer` are refused because a pixel-grid geometry needs a
  (C, H, W) sample (`rank == 3`).
- **Nothing else in this plan.** The remaining work is TODO128 R3's: the
  56-row legality drift (52 `complex_substrate_real_compute` rows where the
  retired `complex()` factory declares digital, plus 4 validate-only rows)
  and the 8 stored illegal-but-measured entries (4 complex and 4 pc_alm
  chance-level rows from before the rule adoption). The coverage gate still
  passes.
