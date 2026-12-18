# TODO158 — qualify the digital substrate, close primitive-test debt, and speed the loop

## Why

`TODO156.md` closed on 2026-12-18 with 6 confirmed coordinates, 0 live
legal failure clusters, 0 open capability gaps and 496 of 500 result rows
spent. Its claim set stands. The digital qualification evidence still has
five gaps that one broad, cheap system-testing round can close.

1. **The digital exercise gate fails.** On 2026-12-18
   `scripts/probes/todo149_companion_catalogue.py` exits 1:
   `star catalogue: legal 1626, missing 10`,
   `companion repairs on digits: 8 unique cells for 10 primitives`,
   `missing digital primitives 2`. The two missing primitives are
   `diffusion_estimator` and `settle_aware_estimator`, both added in
   TODO156. Their unit capability tests pass, but neither has a measured
   legal cell. Companion repairs exist, so this is a qualification gap,
   not a missing mechanism. The all-substrate coverage gate still passes
   because it counts only the one-axis star, and
   `tests/unit/measure/test_companion_repair_systems.py` still hardcodes
   the older 8-value missing list instead of deriving it from the
   registry.
2. **Primitive rung-0 coverage has holes.** The registry has 77 specs:
   66 active digital primitives, 2 declared plasticity gaps
   (`rule_state`, `substrate_coupled`) and 9 non-digital substrate
   values. Rung 0 is the mandatory "is it wired?" check. The generic
   `tests/primitives/test_primitive_contract.py` was deleted while the
   per-axis contract docstrings and `test_primitive_kernel_parity.py`
   still cite it; `tests/primitives/parameter_update/` and
   `tests/primitives/substrate/` are empty. A new primitive can be
   registered without the case/seed/device/finite-output contract, and
   `update` and `substrate` have no axis contract at all.
3. **A resumed search under-spends its budget.** The full unit run on
   2026-12-18 stopped at its first failure after 896 passes:
   `tests/unit/measure/test_a_resumed_search_continues_its_study.py:32`
   asserts `second.spent == 4` and reads `3`. `_resumed_draws`
   (`computronium/measure/search.py:606`) draws
   `spec.trials - existing` systems; a duplicate success is skipped by
   `ExperimentBatch.append` (`computronium/measure/batch.py:490`) and is
   not replaced. The same path resumes at the short rung without
   promoting, so an interrupted bracket never reaches its longer rung.
4. **The report path is slow, and the gate cannot see current evidence.**
   The 2026-12-18 coverage run exits 0 with 1,626 legal one-axis pairs,
   but the full `comp report` takes about 4 minutes. The coverage core is
   not the cause: on the same store `scan_batches` takes 0.76s,
   `coverage_entries` 17.8s and `coverage_gate` 0.0s over 2,450 entries.
   The measured hot stage is `exploratory_comparisons` at 243.1s: it
   makes 1,622 `paired_stats` calls (1,193 unique difference vectors),
   and each call runs a 10,000-resample Python bootstrap. `evaluate_claims`
   costs 4.3s; the rest of the report is under 0.2s. Separately, no
   stored row carries HEAD's fingerprint: the newest batch carries
   `b37f61a3…`, while HEAD `0fa46ddd` computes `a1bf7321…`. The gate
   classifies history, not "does HEAD still pass?"
5. **The experiment frontier is narrow.** `acrobot` is the remaining
   direction-positive search candidate (paired common seeds 0 / 1 read
   +28.9 / +0.9 `mean_reward`; top search hash prefix `318598343ac4`,
   reference mean −107.2, treatment −79.3). The six TODO156 claims are
   confirmed at one axis value and L1, 4 epochs; none has a rung-4
   matched-box comparison, and the stored digital evidence has not been
   re-read across all 35 tasks under one frozen code version.

**Decision.** Work code-first, then measure under one frozen code
version. First close the search and primitive-rung-0 defects, move the
digital population and gap declaration into the library, replace the
hardcoded companion list with a registry-derived gate, and add a fast
gate path. Then run a current-version digital sweep over all 66 active
digital primitives, a reference smoke over all 35 tasks, and a best-arm
audit of all 12 task families. Spend the remaining experiment budget on
the `acrobot` confirmation and the `delayed_cue` rung-4 comparison.
Treat a low cell as a defect, a capability gap or a coordinate result,
never a mechanism verdict.

**Status: ready to run 2026-12-18.** Successor to `TODO156.md`.

## Design decisions (binding for this plan)

- **Primary population: the digital substrate.** The experiment
  population is every legal digital cell across all 35 tasks and the
  other five axes: 66 active digital primitives, one-axis star plus the
  minimal companion repairs. The 2 declared plasticity gaps and 9
  non-digital substrate values stay outside the new result budget, but
  they remain inside rung-0 contracts and the all-substrate coverage
  gate.
- **Two gates, one source.** `comp report --gate coverage` keeps its
  current all-substrate, two-seed meaning. A new digital qualification
  gate (library function plus CLI exit code) requires every active
  digital primitive to have at least one legal, primary-scored, `ok` row
  at an explicitly supplied frozen version. One seed qualifies; two
  seeds is the existing `measured` class. Companion repairs are selected
  by `companion_systems` from the registry, never by a hand-kept missing
  list. The active/declared-gap/other-substrate classification lives in
  one library function, not in a probe.
- **Current-code evidence only.** A stored `ok` row from an older code
  version is inventory, not a HEAD qualification. Make all source edits
  in passes 0–1 before the experiment passes; commit those edits so the
  frozen version names a reviewable tree, then freeze the version at the
  start of pass 2 and pass that string to every gate. A later fix retires
  the affected rows to a new batch and a new gate run. Reference rows are
  reused by `(task, box, code version)` and count once. The fingerprint
  includes commit, uncommitted code, dependencies, Python, torch and
  device availability, so the gate takes the version explicitly instead
  of recomputing it from the reading process.
- **Cheapest legal representative.** For each active digital primitive,
  choose the cheapest legal cell by stored `price_s`, then by task cost
  class, task id and cell key. Search the one-axis star across all 35
  tasks first; use `companion_systems` only where no star cell is legal,
  starting with `digits` and then the cheapest legal task class. Run one
  seed at L0 or L1, 1 epoch, with the reference at the same task and box.
  Only a positive or ambiguous signal climbs to rung 2 or 3; never rerun
  the full 1,626-pair catalogue for one new primitive.
- **Run policy.** Use CPU for cheap and medium cells, CUDA only when the
  measured price or memory profile requires it; one worker per GPU and
  no process pool on a single GPU. Set each cell's watchdog from a
  measured pilot at 2× its cost. A single foreground command stays at or
  below 5 minutes with streaming output; a longer run is split. Prove any
  stale supervisor dead before relaunch; use the `Supervisor` locks.
  Every cell writes its corpus record and one progress line; a heartbeat
  thread writes at most every 15s so heartbeat age is meaningful.
- **Rungs and pre-registration.** Static contracts and one step are
  rung 0; the current-code smoke is rung 1; a 3-point ladder is rung 2;
  a claim is rung 3 with a frozen header, fresh paired seeds, and
  `PairedComparison.mde <= margin`; rung 4 compares each arm at its best
  declared box. Stop when the decision is determined and record the stop
  reason (`verdict`, `n_max`, `exhausted`, `watchdog`).
- **Budget.** 250 TODO158 result rows, separate from the closed TODO156
  ledger: pass 2 at most 120, pass 3 at most 48, pass 4 at most 32, and
  pass 5 at most 50. Reused references count once. Defect, contract and
  gate work spends no result rows. A wall-clock target is used only for
  the gate optimization, never as an experiment stop rule.
- **Test tiers.** Run the affected tier per commit; the fast tier at
  pass close; the release tier and coverage ratchet at plan close. Keep
  new tests under about one second or declare their cost; a population
  test iterates the registry, not a copied count. Do not run
  `pytest tests/`.
- **Efficiency controls.** Reuse reference rows by
  `(task, box, version)`; deduplicate cells by `Coordinate.cell_key()`;
  batch by task and frozen version; run cheap cost classes first; stop a
  primitive at its first current-version primary-scored row; cache only
  legality work that repeats across gates, never a key that cannot hit
  within one scan; keep the fast gate path free of claims and
  exploratory analysis; measure expensive tasks at L0, 1 epoch, with a
  recorded `--batch-limit`; never rerun stored cells that the gate
  already reads.
- **Optimization acceptance.** Profile before changing a mechanism. The
  full report must name its hot stage; a cache must be scan-local and
  must not change classifications, gate counts or the existing fields'
  digest. The `ok_versions` addition is the one intended schema change.
  The fast gate path must produce the same gate block as the full
  report. Preserve L5 (the schedule is recomputed from files); caches are
  scan-local. Target: coverage core at most 30s, fast gate path at most
  60s, full report at least 4× faster or its slow stage documented.
- **Gates and records.** The coverage gate exits 0 after every result
  pass; the digital gate exits 0 after pass 2; live legal failure
  clusters stay 0; open capability gaps stay 0 unless a named failing
  test records one. Probes live in `scripts/probes/` with their measured
  regime and the plan they informed. Update this plan's Progress after
  each pass.

## Rung-0 test matrix

Rung 0 is mandatory for every registered primitive and every new
composition. It is static checks plus one step: positive control,
shapes, label channel, non-zero update and compatibility. The matrix is
the population the restored and new contracts must cover.

| axis | specs | rung-0 contract | existing test | action |
|---|---|---|---|---|
| credit | 21 | one pseudo-gradient per weight matrix; finite; not all zero; valid phases | `tests/primitives/credit_assignment/` | add generic contract |
| dynamics | 8 | settled composite state; input batch preserved; finite; seed-sensitive | `tests/primitives/state_dynamics/` | add generic contract |
| geometry | 12 | forward tensor; output shape; finite; seed-sensitive; kernel parity | `tests/primitives/geometry/`, `test_geometry_forward_contract.py`, `test_primitive_kernel_parity.py` | add generic contract |
| plasticity | 8 | plastic-state mapping; seed-independent schema; preserves named tensors; no-op empty; routing in [0,1] | `tests/primitives/plasticity/` | add generic contract; include the 2 declared gaps |
| update | 18 | updated params finite; same keys/shapes as input; zero-gradient step is a no-op or a declared regularizer; step size moves params; declared seed behavior | none | new `tests/primitives/parameter_update/` contract |
| substrate | 10 | forward/quantized tensors finite; device; declared seed behavior; `complex` refuses | none | new `tests/primitives/substrate/` contract |
| all | 77 | case type; config keys; seed determinism and variation; device; finite reference; `IMPOSSIBLE` refusal and necessity; every row measured or impossible | deleted | restore `test_primitive_contract.py` with its 10 tests |

The two declared plasticity gaps are not silent: each must carry an
unavailability test and a necessity test (the row is excluded for a
declared reason, and removing the reason makes it available).
`primitive.substrate.complex` is the one declared `IMPOSSIBLE` row; it
must be refused by a declared constraint, and removing the constraint
must make the case build.

## Task matrix

All 35 tasks get a rung-1 reference at L0, 1 epoch, one seed, under the
frozen version. The 12 families then get one best stored digital
treatment on the cheapest representative. Expensive tasks
(`cifar10`, `tiny_shakespeare`) use L0, 1 epoch and a recorded
`--batch-limit` so the cell stays inside its watchdog.

| family | tasks | cheapest representative | pass 3 box |
|---|---|---|---|
| analog | memristor_simulation | memristor_simulation | L0, 1 epoch |
| continual | copy_task, delayed_cue, split_mnist | copy_task | L0, 1 epoch |
| graph | citeseer, cora, graph_classification, proteins, pubmed | citeseer | L0, 1 epoch |
| lm | char_ngram, tiny_shakespeare | char_ngram | L0, 1 epoch |
| neuromorphic | dvs_gestures, spiking_mnist | dvs_gestures | L0, 1 epoch |
| photonic | optical_mnist_sim | optical_mnist_sim | L0, 1 epoch |
| quantum | quantum_circuit_learning | quantum_circuit_learning | L0, 1 epoch |
| rl | acrobot, cartpole, pendulum | cartpole | L0, 1 epoch |
| scientific | lorenz_state, pendulum_state | lorenz_state | L0, 1 epoch |
| sequence | char_ngram, copy_task, delayed_cue, synthetic_forecast, tiny_shakespeare | copy_task | L0, 1 epoch |
| tabular | breast_cancer, diabetes, iris, wine | breast_cancer | L0, 1 epoch |
| vision | cifar10, circles, digits, fashion_mnist, kmnist, mnist, sequential_mnist, spiral, split_mnist, usps, xor | circles | L0, 1 epoch |

## Planned passes

| pass | stage | question | population | expected rows | stop rule |
|---|---|---|---|---|---|
| 0 | contracts + defect | Do the search resume, generic primitive contract and complete digital registry pass at HEAD? | 77 specs; xor tests | 0 | failing tests pass; affected and fast tiers green |
| 1 | gate path + digital audit | Where does the report spend its time, and which digital primitives or tasks lack current evidence? | 35 tasks; 66 active digital primitives; 2,450 entries | 0 | fast gate path ≤60s, equal gate block; digital gate names the gap list |
| 2 | digital sweep | Does every active digital primitive run cleanly under HEAD at a cheapest legal cell? | 66 active digital primitives; 57 unique cells (49 star + 8 companion) | ≤120 | every primitive current-version primary-scored or named defect/gap; digital gate exit 0 |
| 3 | task + family audit | Does every task reference train, and every family still beat its reference? | 35 tasks; 12 families | ≤48 | every task current-version reference; every family best arm or named gap |
| 4 | claim + matched box | Does `acrobot` confirm, and does `delayed_cue` stay ahead at matched best boxes? | `acrobot`, `delayed_cue` | ≤32 | frozen power/claim verdict; frozen rung-4 threshold |
| 5 | optimize + iterate | What do the findings open, and which slow cells or remaining claims are worth the budget? | remaining budget | ≤50 | budget spent or decision determined |

### Pass details

**Pass 0 — primitive contracts and the search defect.**

- Fix `_resumed_draws` to keep drawing until the header budget is spent
  or the legal space is exhausted, to retry a skipped duplicate without
  charging a result, and to resume the successive-halving promotion
  rather than only the first rung. Add tests for a duplicate key, a
  refused draw, a promoted rung after resume, exhaustion, and the
  `max_results` hard cap.
- Restore the generic primitive contract under
  `tests/primitives/test_primitive_contract.py` over all 77 registry
  specs: case type, config keys read by the reference, seed
  determinism, seed variation except the declared seed-blind plasticity
  rows, tensors on the requested device, finite reference output, and
  refused `IMPOSSIBLE` rows with a necessary reason. Add the population
  test that every registered row is measured or impossible.
- Add `tests/primitives/parameter_update/` and
  `tests/primitives/substrate/` axis contracts. The update contract
  checks finite params, preserved keys and shapes, a zero-gradient
  step that is a no-op or a declared regularizer, and a step-size
  effect. The substrate contract checks finite forward and quantized
  tensors, device placement, declared seed behavior and the `complex`
  refusal.
- Move the active/declared-gap/other-substrate classification out of
  `scripts/probes/todo148_digital_exercise.py` into one library
  function (for example `computronium/measure/qualification.py`), and
  make the probe and tests consume it. Replace the hardcoded
  `MISSING_DIGITAL_VALUES` in `test_companion_repair_systems.py` with the
  registry-derived active digital set; assert every active primitive has
  a legal companion repair and that the star plus companions cover all
  66.
- Keep the existing declaration, ontology and wiring locks green over
  the 77-spec registry; a new primitive or a moved population entry must
  fail the lock before it can ship.

**Pass 1 — gate path and digital audit.**

- Add `ok_versions` to the coverage-entry data: the batch versions of
  `ok` rows carrying their primary metric. Keep `latest_version` for
  the latest attempt. Add `digital_gate(entries, version)` using the
  library population; one current-version primary-scored `ok` row
  qualifies a primitive, while the all-substrate gate keeps its existing
  two-seed `measured` rule.
- Add `comp report --gate digital --version <frozen>` and a fast gate
  path that computes only counts, coverage entries and the gate block,
  skipping claims, exploratory analysis, best-per-task, batch rows,
  disagreements and test history. Keep the default full report
  unchanged. Test the pass and fail paths, the stale-version case, the
  missing-metric case with synthetic entries, and equality between the
  fast path's gate block and the full report's gate block. Cover a
  missing primitive, a stale version, a missing primary metric and a
  passing population.
- Profile the full report stage by stage. The measured baseline is
  `scan_batches` 0.76s, `coverage_entries` 17.8s, `coverage_gate` 0.0s,
  `evaluate_claims` 4.3s and `exploratory_comparisons` 243.1s; the other
  sections are under 0.2s. The hot stage makes 1,622 `paired_stats`
  calls over 1,193 unique difference vectors, each with a 10,000-resample
  Python bootstrap. Vectorize `bootstrap_percentile_ci` to one
  `rng.integers` draw per call, and accept it only when an exact-equality
  test shows the same resamples and quantiles as the loop on a fixture.
  If the batched draw changes the stream, keep the per-iteration draws
  and vectorize only the resample means, or cache by content. Add a
  scan-local memo keyed by `(tuple(diffs), alpha, seed)` for the 429
  duplicate vectors. Accept only equal classifications, gate counts and
  the existing fields' output digest; the new `ok_versions` field is the
  one intended schema addition. Target: full report at most 60s.
- Profile the 2,450 `refusal_for` calls (about 10ms each; the digits
  micro-benchmark is 70 systems in 0.68s). Cache only a key that repeats
  across the full report and the fast gate path; if no key repeats,
  record 17.8s as the measured floor and add no cache. Target: coverage
  core at most 30s; fast gate path at most 60s.
- Record the digital audit from the JSON: 2,450 entries, 66 active
  digital primitives, 10 star-missing values, 8 companion cells, 2
  missing measured primitives, 1,381 legal digital cells and all
  historical. In the cheapest-price audit the 56 star-covered primitives
  collapse to 49 unique cells because several reference-valued
  primitives share one cell; with the 8 companion cells the plan is 57
  unique cells. Emit the cheapest representative per primitive and the
  deduplicated cell plan for pass 2 as a probe-owned JSON plan.

**Pass 2 — current-code digital primitive sweep.**

- Freeze the code version after pass 1. Build the cell plan from the
  registry and the audit: the cheapest-price audit collapses the 56
  star-covered primitives to 49 unique cells, and the 8 companion cells
  cover the other 10 primitives, so 57 unique cells cover all 66 active
  digital primitives; the two new estimator credits are in the companion
  set. Choose the cheapest legal cell across all 35 tasks, not only
  `digits`; use `digits` as the known companion cover and fall back to
  the cheapest task class only when the companion cell is cheaper there.
- Measure each unique cell at L0, 1 epoch, seed 0, with the task's
  reference at the same box. Reuse a reference row already created
  under this code version. Record `status`, primary metric, pass-bar
  clearance, finite values, walltime and cost. A cell whose stored price
  is high or missing gets a measured pilot and a 2× watchdog; use GPU
  only where the pilot requires it. The pass cap includes pilots and
  retries.
- Triage every non-ok or below-chance cell with the failure taxonomy
  below: a shape/compatibility failure is a defect with a failing test;
  a missing legal cell is a capability gap; a low trained cell is a
  coordinate result. The two estimator credits must produce
  current-version primary-scored rows before this pass closes.
- Run the digital gate; it must exit 0 with all 66 active primitives
  current-code qualified.

**Pass 3 — task and family audit.**

- Measure every one of the 35 tasks at its L0, 1 epoch, seed 0
  reference under the frozen version; reuse pass 2 references where the
  box matches. Expensive tasks use a recorded `--batch-limit` and stay
  inside the watchdog.
- For each of the 12 families, pick the cheapest representative and
  measure the best stored digital treatment from the TODO156 search at
  the same L0, 1 epoch box; reuse the reference row just measured and
  count it once. A representative shared by two families (for example
  `copy_task`) is measured once and read for both. Compare on the task's
  own primary ruler, pass bar and direction. A family whose L0 signal is
  ambiguous or below bar is promoted to its declared `learning_floor`
  (or L1 4-epoch) box with a fresh reference and treatment in pass 5,
  charged to that reserve.
- A family with no current-code success, a below-bar reference or a
  missing best arm is a named gap or defect. Do not turn one family's
  low cell into a mechanism verdict; promote only a family that needs
  the next rung.

**Pass 4 — one claim and one matched box.**

- `acrobot`: use the paired pilot to compute the smallest `n_max` whose
  `mde <= margin` at the task's `mean_reward` scale. Pre-register the
  margin as `max(0.05 × |reference mean|, 0.5 × paired-difference SD)`
  and freeze it in the header before the first new seed. If the budget cap cannot
  reach the margin, record a power result and spend no confirm rows. If
  it can, run the two fresh disjoint seed lists (12 rows), chosen by the
  existing fresh-seed helper rather than by hand, and evaluate the
  claim.
- `delayed_cue`: tune both arms on `update.step_size` over three
  declared points, one seed each (6 rows), then confirm each best point
  on one fresh seed (2 rows). Freeze a rung-4 header at the best points
  with a 2 pp `val_acc` superiority margin, alpha 0.05, six paired fresh
  seeds (12 rows). The TODO156 claim is +0.0612 `val_acc`, CI
  [0.0350, 0.0874]. Report effect, 95% interval, `mde`, walltime and both
  boxes. Never compare an under-tuned arm.

**Pass 5 — optimize and iterate.**

- From the current-code sweep, take the slowest legal digital cells and
  the families with the weakest signal. Profile one named hot spot at a
  time; prefer a correctness fix or a declared ceiling over a blind knob
  sweep.
- Spend the remaining rows only on a decision that changes code,
  capability or a claim: a family promoted to its declared floor, a
  second confirmation, a matched box for a second claim, or a cell that
  tests a named defect. Do not spend non-digital substrate rows.
- Re-run the affected gate and update the Progress table with the
  measured cost, stop reason and budget ledger.

## Failure taxonomy

| class | signal | action | artifact |
|---|---|---|---|
| defect | exception, shape/dtype/device error, non-finite value, zero update where a positive control is required, below-chance reference | file a failing test, fix, rerun in a new batch | test + row |
| capability gap | the declared space refuses every task and companion for a primitive | declare the gap; add refusal and necessity tests | gap row + test |
| coordinate | `ok`, primary-scored, but below the task bar or not above reference | record; promote only while the decision is ambiguous | result row |
| stale | `ok` row at an older version | not evidence; rerun at the frozen version | batch row |
| unattributed | `ok` row without a primary score | fix the metric or evaluator; add a test | test |
| timeout | watchdog kill or missing heartbeat | re-price; fix or name the cost | row + log |

## Success criteria

- **Search contract:** the previously failing resume test passes;
  resumed searches reach their header budget or name exhaustion, and
  promotion resumes after interruption. The affected and fast tiers are
  green.
- **Primitive contracts:** the generic contract covers all 77 specs;
  `parameter_update` and `substrate` have axis contracts; the digital
  companion test derives its population from the registry and includes
  the two TODO156 estimator credits.
- **Digital gate:** `comp report --gate digital --version <frozen>`
  exits 0 after pass 2 with all 66 active digital primitives qualified;
  the default all-substrate coverage gate still exits 0 with its
  existing counts.
- **All tasks and families:** all 35 tasks have a current-version
  primary-scored reference row; all 12 families have a current-version
  best-arm reading or a named gap.
- **Gate performance:** the full report names its hot stage; the fast
  gate path is at most 60s and the coverage core at most 30s, with
  identical legal, classification and gate output and no stored
  schedule.
- **Experiments:** `acrobot` has a frozen claim or power verdict;
  `delayed_cue` has a pre-registered matched-box verdict at each arm's
  best declared point.
- **Health and budget:** live legal failure clusters remain 0; open
  capability gaps remain 0 unless a named failing test records one; at
  most 250 TODO158 result rows are spent, with a ledger in Progress.
- **Hygiene:** `ruff format`, `ruff check` on changed files, strict
  `pyright` on new/rewritten modules and the release tier pass; probes
  and measured numbers are recorded where the mechanism lives.

## Plan-close checklist

- [x] `pytest tests/unit/measure/test_a_resumed_search_continues_its_study.py`
      passes, and the duplicate/refused/promoted/exhausted/cap cases pass.
- [x] `pytest tests/primitives` passes over all 77 specs, including the new
      `parameter_update` and `substrate` contracts.
- [x] `comp report --gate coverage` exits 0 with the baseline legal,
      classification and digest output.
- [ ] `comp report --gate digital --version <frozen>` exits 0 with all 66
      active digital primitives qualified.
- [x] The full report is at most 60s and the fast gate path at most 60s.
- [ ] All 35 task references and all 12 family readings are current-version
      or named gaps; live legal clusters and open capability gaps are 0.
- [ ] The result ledger totals at most 250 rows and every probe names its
      measured regime and the plan it informed.
- [ ] `ruff format`, `ruff check` on changed files, strict `pyright` on
      new/rewritten modules and the release tier pass.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-18 | pass 0–1 complete | Resumed search spends its whole budget: budget 4 gives a `(3, 1)` bracket, duplicate draws are replaced, and the promoted rung dedupes against stored successes; 9 search tests pass in 37s. Restored the generic case/reference contract (10 tests) plus the update (18 specs) and substrate (10 specs, `complex` refusal and necessity) axis contracts: `pytest tests/primitives` 767 passed / 138 skipped in 40.4s. Digital population moved to `computronium/primitives/population.py`: 66 active, 2 declared gaps, 9 other substrates. Coverage gate exits 0 in 22s (1,626 legal / 824 illegal pairs). Digital gate runs in 20s and reports 66 active / 0 qualified at HEAD, which pass 2 closes. Batched-mean bootstrap plus the scan-local statistic memo cut the full report from 4m06s to 23s. Ledger unchanged at 0/250. |
| 2026-12-18 | baseline and plan | TODO156 closed at 6 claims, 496/500 rows, 0 live legal clusters and 0 capability gaps. `todo149_companion_catalogue.py` exits 1: star legal 1,626, missing 10; 8 companion repairs; missing digital primitives `diffusion_estimator`, `settle_aware_estimator`. Coverage JSON: 2,450 entries (35 tasks × 70 cells), 1,381 legal digital cells, all historical; full `comp report` 4m06s baseline, and a later component run reads `scan_batches` 0.76s, `coverage_entries` 17.8s, `coverage_gate` 0.0s, `evaluate_claims` 4.3s and `exploratory_comparisons` 243.1s (1,622 bootstrap calls, 1,193 unique). Full unit run: 896 passed / 1 failed on resumed-search spend. `acrobot` pilot direction +28.9 / +0.9 `mean_reward` on common seeds 0 / 1. |

### Result ledger

| pass | cap | spent | remaining |
|---|---|---|---|
| 2 | 120 | 0 | 120 |
| 3 | 48 | 0 | 48 |
| 4 | 32 | 0 | 32 |
| 5 | 50 | 0 | 50 |
| total | 250 | 0 | 250 |

## Remaining work

- Pass 2 now gates the plan: the current version qualifies 0 of 66 active
  digital primitives, so the digital gate exits 1 until the sweep lands.
  Coverage spends 17.8s in `coverage_entries` with no cache (the 2,450
  `(task, cell_key)` keys are unique per scan); the 22s gate path is
  already inside the 60s target.
- Run pass 2: measure the 49 star cells and 8 companion cells (57 unique
  cells) covering all 66 active digital primitives, including the two new
  estimator credits; close the digital gate. Four active values cannot be
  legal on `digits`: the sequence credits `eligibility_prop`,
  `rtrl_reference` and `unbiased_rtrl` repair on `delayed_cue` (the only
  time-major task), and `geometry.graph` repairs on `cora`. That is a task
  fallback, not a capability gap.
- Run pass 3: measure all 35 task references and audit all 12 task
  families at their cheapest representative.
- Run pass 4: power and confirm `acrobot`; tune and compare `delayed_cue`
  at matched best boxes.
- Run pass 5: spend the remaining budget only on named defects,
  capability gaps or pre-registered decisions; update the ledger and close
  the plan when the criteria are met.
