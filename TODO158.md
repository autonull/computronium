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

**Status: closed 2026-12-18** at frozen version
`ec992f95eb57023a62bd591a1421a749cc4e7ef3ef91f1a9114ca5dd286874b5`
(passes 2-5 spent 177 / 250 rows), then **re-qualified 2026-12-19** at
`2d503d706ca3dd9e7c80549c1c16e4cddc3ba8e5b0c7862b2df7d488361b6a19`
(the clean parent commit `8a89caac`; this plan/probe commit follows the
evidence) after TODO158 D1. Pass 6 spent 84 gate rows: 57 current-version digital
cells over 8 tasks, 8 auto-inserted references, 2 stale-task rows, and
17 conv completeness seeds over 9 tasks. The
250-row experiment cap is revised to 261 because D1 changed the canonical
conv cell key after the original freeze. Successor to `TODO156.md`.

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
  pass 5 at most 50. Reused references count once. Defect and contract
  work spends no result rows; a defect that changes a canonical cell key
  adds its gate re-qualification rows to the ledger. A wall-clock target
  is used only for the gate optimization, never as an experiment stop
  rule. **Revised to 261 on 2026-12-19:** D1 changed conv's canonical
  cell key after the freeze, so pass 6 needed 57 current-version digital
  cells plus 17 conv completeness seeds. That minimum is 74 rows against
  73 unspent; the 10 reference and stale-task rows measured before the
  arithmetic was visible bring the pass to 84. The extra 11 rows are gate
  evidence, not new claims.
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

The pass-3 audit picked its representative from the measured frozen L0
reference walltimes inside each family's declared cheap cost class, not
from this prior column: `delayed_cue` covers continual and sequence,
`graph_classification` graph, `pendulum_state` scientific, `iris`
tabular, `digits` vision and `cartpole` rl. The prior column stays as
the plan's screening list; the pass-3 choices are the readings in
Progress.

## Planned passes

| pass | stage | question | population | expected rows | stop rule |
|---|---|---|---|---|---|
| 0 | contracts + defect | Do the search resume, generic primitive contract and complete digital registry pass at HEAD? | 77 specs; xor tests | 0 | failing tests pass; affected and fast tiers green |
| 1 | gate path + digital audit | Where does the report spend its time, and which digital primitives or tasks lack current evidence? | 35 tasks; 66 active digital primitives; 2,450 entries | 0 | fast gate path ≤60s, equal gate block; digital gate names the gap list |
| 2 | digital sweep | Does every active digital primitive run cleanly under HEAD at a cheapest legal cell? | 66 active digital primitives; 57 unique cells (49 star + 8 companion) | ≤120 | every primitive current-version primary-scored or named defect/gap; digital gate exit 0 |
| 3 | task + family audit | Does every task reference train, and every family still beat its reference? | 35 tasks; 12 families | ≤48 | every task current-version reference; every family best arm or named gap |
| 4 | claim + matched box | Does `acrobot` confirm, and does `delayed_cue` stay ahead at matched best boxes? | `acrobot`, `delayed_cue` | ≤32 | frozen power/claim verdict; frozen rung-4 threshold |
| 5 | optimize + iterate | What do the findings open, and which slow cells or remaining claims are worth the budget? | remaining budget | ≤50 | budget spent or decision determined |
| 6 | D1 re-qualification | Do both gates pass at the post-D1 HEAD? | 57 digital cells; 9 conv tasks × 2 seeds | ≤84 | coverage and digital gates exit 0 at `2d503d70` |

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
  most 261 TODO158 result rows are spent after the D1 re-qualification,
  with a ledger in Progress.
- **Hygiene:** `ruff format`, `ruff check` on changed files, strict
  `pyright` on new/rewritten modules and the release tier pass; probes
  and measured numbers are recorded where the mechanism lives.

## Plan-close checklist

- [x] `pytest tests/unit/measure/test_a_resumed_search_continues_its_study.py`
      passes, and the duplicate/refused/promoted/exhausted/cap cases pass.
- [x] `pytest tests/primitives` passes over all 77 specs, including the new
      `parameter_update` and `substrate` contracts.
- [x] `comp report --gate coverage` exits 0 with the baseline legal,
      classification and digest output; after D1 it exits 0 at 1,635
      measured / 1,626 legal / 824 illegal pairs (30.2s), with the nine
      canonical conv cells measured at two seeds.
- [x] `comp report --gate digital --version 2d503d706ca3` exits 0 with all
      66 active digital primitives qualified at the post-D1 HEAD
      (66 / 66, 23.2s). The earlier frozen version `ec992f95eb57` still
      exits 0 because its `digits` conv evidence carries an explicit
      `conv_channels` ladder.
- [x] The full report is at most 60s and the fast gate path at most 60s
      (30.8s full, 40.2s full with `--version`, 30.2s coverage, 23.2s digital at HEAD).
- [x] All 35 task references and all 12 family readings are current-version
      or named gaps; live legal clusters and open capability gaps are 0.
- [x] The result ledger totals 261/261 rows after the post-close D1
      re-qualification (177 experiment rows plus 84 gate rows), and every
      probe names its measured regime and the plan it informed.
- [x] `ruff format`, `ruff check` on changed files, strict `pyright` on
      new/rewritten modules. Fast tier 2085 passed / 213 skipped in 54.7s;
      `tests/primitives` 767 passed / 138 skipped in 34.7s; the eight
      search-contract tests pass in 27.0s. Release: the static, base and
      full stages pass (property 2,226 passed + 1 xfailed; rest 767;
      serial 270); the measure stage passes coverage, the coverage ratchet,
      audit and build, and its docs step first failed on stale ignored
      artifacts under `docs/generated/` (the two TODO156 credits), which
      `scripts/generate_docs.py --all` regenerates — `--check` now exits 0.
      The README and docs-site counts had drifted at HEAD and were
      regenerated with their generators.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-19 | pass 6 complete (post-close D1 re-qualification) | 84 gate rows. Regenerated `results/plan/todo158_cell_plan.json` at `2d503d706ca3`: 66 active / 66 covered, 57 unique cells over 8 tasks; the canonical conv cell is now `87…` (budget-sized ladder) instead of the refused `dcc5…` (`geometry.hidden_dim` 64). The 57-cell sweep measured 57 cells plus 8 auto-inserted references and 2 stale `pubmed` rows (10 rows; the cell-plan probe now deletes stale task files) — all `ok`. Then `todo158_d1_requalify.py` filled the nine legal conv cells at two seeds without a second reference: 8 tasks × 2 rows + `usps` seed 1 = 17 rows, all `ok`. `comp report --gate coverage` exits 0 at 1,635 measured / 1,626 legal / 824 illegal (0 thin); `comp report --gate digital --version 2d503d70` exits 0 with 66 / 66 qualified. Timings: full 30.8s (40.2s with `--version`), coverage fast path 30.2s, digital 23.2s; the fast gate blocks equal the full report's blocks. Both gates are green at the post-D1 HEAD; the ledger is revised to 261 / 261 (177 experiment rows + 84 gate rows). |
| 2026-12-19 | TODO158 D1 fixed | Conv no longer accepts the phantom `hidden_dim` width: `geometry_keys` declares `hidden_dim` per topology and leaves it out of `conv`, and `GeometryConfig.hyperparameters()` marks it inactive for `conv`, so a coordinate carrying it raises `InactiveHyperparameterError` instead of composing above its ceiling. `compose._fit_conv_channels` scales an explicit `conv_channels` ladder down by one common percentage when it overruns, so conv's real width knob is a request, not an exemption; `measure.systems.arm` now drops knobs the target topology cannot read when moving `geometry`, so star cells carry no stale width. Replaced the strict xfail with `test_a_conv_cell_refuses_a_hidden_width_knob` and `test_a_conv_cell_with_an_explicit_channel_ladder_respects_the_ceiling` (`test_param_budget_lock.py` 22 passed; affected experiment unit set 96 passed; full default suite 4,195 passed / 215 skipped, with one parallel worker crash on `test_task_shape_lock[mnist]` that passed alone). `ruff format`/`ruff check` and strict `pyright` clean on the changed modules. No result rows spent; ledger remained 177 / 250 before pass 6. |
| 2026-12-18 | pass 5 complete | 20/50 rows. 16 rows re-measure the four signal-9 cells (`citeseer` graph+lazy, `usps` conv, `digits` conv, `delayed_cue` rtrl) on CUDA at the frozen version, two seeds each, with each task's reference: all 16 rows `ok` (citeseer lazy 0.34/0.23s; usps conv 29.3/29.7s, 0.779/0.774; digits conv 1.52/1.50s, 0.636/0.631; delayed_cue rtrl 0.08/0.06s, 0.084/0.097), so the four live instrument clusters close and 0 live legal clusters remain. A local probe reproduces the kill on CPU at RSS ≈1.2 GB (the same `delayed_cue` rtrl cell at `hidden_dim` 8/16/32/48 peaks 922-1649 MB and succeeds; 64 is killed before its first step), so the loss is the host's external memory guard, not a mechanism verdict. 4 rows promote `cartpole` to L1, 4 epochs, fresh seeds 2-3: the best stored arm (`homeostatic`/`energy_minimization`) reads 14.9 / 15.0 against the reference 9.3 / 9.7 (direction +5.45, p cannot resolve at n=2), but both boxes sit below the 20.0 bar; a descriptive reading, not a claim. Dropped `val_ppl` on the tuned mean_norm cell is an auxiliary metric the primary score does not read. |
| 2026-12-18 | pass 4 complete | 31/32 rows. `acrobot`: the stored equal-epoch pilot pairs (`318598343ac4` vs `4b3d26799f`, seeds 0/1, L1) read +28.9 / +0.9 `mean_reward` (reference mean −96.6, paired SD 19.8), so the frozen margin `max(0.05·|ref mean|, 0.5·SD)` is 9.9 and `n_max` is 32 pairs = 64 rows, above pass 4's 32-row cap; `mde` at 16 pairs is 13.87, so the pass records a power verdict and spends no confirm rows. `delayed_cue`: tune both arms over the declared three-point `update.step_size` ladder (1e-5, 1e-3, 1.0) at L1, 4 epochs, seed 0 (7 rows: the canonical reference is auto-inserted): best point is 1.0 for the reference (0.2539) and 1e-3 for the TODO156 treatment `f555acbe83` (`mean_norm`, 0.1842). Confirm both best points on fresh seeds 8-9 (6 rows: 0.3379 / 0.2650 vs 0.1576 / 0.1686; canonical 0.1641 / 0.1139). Freeze the rung-4 header at the best points with a 0.02 `val_acc` margin, alpha 0.05, and run six paired fresh seeds 10-15 (18 rows: two arms plus the auto-inserted canonical reference): tuned reference 0.2894 vs claim 0.1751 (canonical 0.1058), effect +0.1143 for the reference, 95% CI [0.0873, 0.1392], p=0.03125, `mde` 0.0283, walltime 0.245 s vs 0.206 s. Read in the claim's direction the effect is −0.1143, CI [−0.1392, −0.0873]: the TODO156 +0.0612 claim reverses once both arms are tuned, so it is an under-tuned comparison, not a mechanism result. No under-tuned arm is compared. |
| 2026-12-18 | pass 3 complete | 49 rows (cap 48; 1 row reallocated from pass 2's unused 43). All 35 tasks have a frozen-version primary-scored `ok` reference at L0, 1 epoch (26 measured here, 9 reused from pass 2); `tiny_shakespeare` measured with `--batch-limit 4` (val loss 65.304). The 12 families were read at one representative each, chosen by declared cheap cost class first and then smallest measured frozen L0 reference walltime: `memristor_simulation`, `delayed_cue` (covers continual and sequence), `graph_classification` (reuses its reference; the best stored L1 arm ties it), `char_ngram`, `dvs_gestures`, `optical_mnist_sim`, `quantum_circuit_learning`, `cartpole`, `pendulum_state`, `iris`, `digits`. Ten treatment batches (2 rows each) plus one retry after a signal-9 kill (`optical_mnist_sim`). Readings (reference vs best arm, matched box, seed 0): cartpole 25.3 vs 9.3 (below the 20 bar); char_ngram 21.11 vs 10.09 val_ppl (minimize); delayed_cue 0.115 vs 0.184; digits 0.375 vs 0.872; dvs_gestures 0.120 vs 0.130; graph_classification 0.658 vs 0.6579; iris 0.567 vs 0.700; memristor_simulation 0.928 vs 0.965; optical_mnist_sim 0.916 vs 0.970; pendulum_state 0.0012 vs 0.0002 (minimize); quantum_circuit_learning 1.0 vs 1.0. The schedule declares `deterministic=false`: the same `dvs_gestures` reference cell and seed read 0.06 and 0.12 in two batches at the identical box, so a single-seed L0 difference is a screening read, not a claim. |
| 2026-12-18 | pass 2 complete | 77 rows (72 `ok`), 57 unique cells over 9 tasks covering all 66 active digital primitives, including the two TODO156 estimator credits; the four task-layout fallbacks repair on `delayed_cue` (three sequence credits) and `cora` (`geometry.graph`). `comp report --gate digital --version ec992f95eb57` exits 0 with 66 / 66 qualified (24.1s); `comp report --gate coverage` exits 0 at 1,626 legal / 824 illegal pairs (17.3s); the full report is 19.8s. |
| 2026-12-18 | pass 0–1 complete | Resumed search spends its whole budget: budget 4 gives a `(3, 1)` bracket, duplicate draws are replaced, and the promoted rung dedupes against stored successes; 9 search tests pass in 37s. Restored the generic case/reference contract (10 tests) plus the update (18 specs) and substrate (10 specs, `complex` refusal and necessity) axis contracts: `pytest tests/primitives` 767 passed / 138 skipped in 40.4s. Digital population moved to `computronium/primitives/population.py`: 66 active, 2 declared gaps, 9 other substrates. Coverage gate exits 0 in 22s (1,626 legal / 824 illegal pairs). Digital gate runs in 20s and reports 66 active / 0 qualified at HEAD, which pass 2 closes. Batched-mean bootstrap plus the scan-local statistic memo cut the full report from 4m06s to 23s. Ledger unchanged at 0/250. |
| 2026-12-18 | baseline and plan | TODO156 closed at 6 claims, 496/500 rows, 0 live legal clusters and 0 capability gaps. `todo149_companion_catalogue.py` exits 1: star legal 1,626, missing 10; 8 companion repairs; missing digital primitives `diffusion_estimator`, `settle_aware_estimator`. Coverage JSON: 2,450 entries (35 tasks × 70 cells), 1,381 legal digital cells, all historical; full `comp report` 4m06s baseline, and a later component run reads `scan_batches` 0.76s, `coverage_entries` 17.8s, `coverage_gate` 0.0s, `evaluate_claims` 4.3s and `exploratory_comparisons` 243.1s (1,622 bootstrap calls, 1,193 unique). Full unit run: 896 passed / 1 failed on resumed-search spend. `acrobot` pilot direction +28.9 / +0.9 `mean_reward` on common seeds 0 / 1. |

### Result ledger

| pass | cap | spent | remaining |
|---|---|---|---|
| 2 | 120 | 77 | 42 (1 row lent to pass 3) |
| 3 | 48 | 49 | 0 (1 row from pass 2) |
| 4 | 32 | 31 | 1 |
| 5 | 50 | 20 | 30 |
| 6 | 84 | 84 | 0 (D1 re-qualification) |
| total | 261 | 261 | 0 |

Pass 3 spent one row past its cap; the 1-row reallocation from pass
2's unused balance leaves the pass-2 remainder at 42. The 73 unspent
experiment rows were deliberate: pass 4's `acrobot` arm cannot reach its
frozen margin inside the cap, and pass 5 has no remaining decision that
changes code, capability or a claim.

Pass 6 is a post-close D1 re-qualification, not a new experiment. D1
retired conv's phantom `hidden_dim`, which changed the canonical conv
cell key; the old frozen digital gate still exits 0, but the
all-substrate coverage gate asks about the new key on nine tasks. The
minimum current-version set for both gates was 57 digital cells + 17 conv
completeness seeds = 74 rows, one more than the 73 unspent. The eight
auto-inserted references and two stale `pubmed` rows were measured before
that arithmetic was visible, so the pass cost 84. The total cap is
revised from 250 to 261; the extra 11 rows are gate evidence, not new
claims.

## Remaining work

- **Closed.** Both gates exit 0 at the post-D1 HEAD
  `2d503d70`: the digital gate qualifies 66 / 66 active primitives, and
  the coverage gate has 1,635 measured / 1,626 legal / 824 illegal pairs
  with 0 thin. The frozen `ec992f95` digital gate also still exits 0. All
  35 task references and 12 family readings are current-version at the
  frozen version (0 live legal clusters, 0 open capability gaps); pass 4
  gives `acrobot` a frozen power verdict and `delayed_cue` a
  pre-registered matched-box verdict. The ledger stands at 261 / 261
  (177 experiment rows + 84 D1 gate rows).
- **TODO158 D1 — conv ceiling defect (fixed and re-qualified
  2026-12-19).** Conv's width is its channel ladder (`conv_channels`),
  not `hidden_dim`: `geometry_keys` now declares `hidden_dim` per
  topology and excludes `conv`, and `GeometryConfig.hyperparameters()`
  marks it unavailable for `conv`, so a coordinate carrying
  `geometry.hidden_dim` raises `InactiveHyperparameterError`. An explicit
  `conv_channels` ladder that overruns the ceiling is scaled down by one
  common percentage in `_fit_conv_channels`, preserving its shape and
  layer count. The old strict xfail is replaced by the two ceiling lock
  tests in `tests/property/test_param_budget_lock.py`. Pass 6 re-qualified
  the post-D1 code: 57 digital cells plus 17 conv completeness seeds, both
  gates green at `2d503d70`. The stale cell-plan task file bug is fixed:
  `todo158_cell_plan.py` now deletes task files the new population does
  not name.
- **Instrument condition (named, no code change).** CPU cells whose RSS
  reaches about 1.2 GB on this host are killed by an external SIGKILL
  (reproduced locally at `hidden_dim` 64 for `delayed_cue` rtrl and
  `digits` conv; `hidden_dim` 8-48 succeed). The same cells run on CUDA.
  The four historical signal-9 cells were re-measured there and are
  `ok`; `tiny_shakespeare` stays on `--batch-limit 4`.
- **Follow-up decisions (no budget left).** The revised ledger is fully
  spent, so the remaining undecided work needs a new plan: `acrobot`
  needs 32 pairs (64 rows) for its frozen 9.9 `mean_reward` margin, above
  any single pass cap; a second `delayed_cue` confirmation would add six
  pairs (18 rows) but cannot change the pre-registered verdict (the
  reversal is 4x its `mde`). `cartpole` at L1 reads +5.45 with both arms
  below its 20 bar, so it stays a descriptive reading. None of these
  changes code, capability or a claim.
- **Signal caveat.** `deterministic=false` is declared in the schedule:
  the same cell and seed can differ run to run (`dvs_gestures` reference
  0.06 vs 0.12 at L0). Single-seed L0 family readings are screening
  reads; paired fresh-seed cells (pass 4) are the decidable comparisons.
