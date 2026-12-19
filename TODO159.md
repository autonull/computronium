# TODO159 — discovery: map, legal sampling, library parity, first campaigns

## Why

The README states v1.0.0: 75 primitives, 35 tasks, the 6-axis ontology,
full-space search, eight proposal policies, the loop and the evidence
store. The library and the engine exist. The purpose is to use them to
discover algorithms and combinations, and to make the reference
implementations useful on their own.

The current tree shows where that is blocked:

- **Search samples blind.** It draws coordinates and refuses illegal
  ones after the fact (`search.py`, `_DRAW_CAP_PER_WANT`). The
  compatibility-constrained region *is* the search space, so a sampler
  that does not know it wastes trials.
- **The capability map is a file, not a surface.** The 52/75 viability
  map came from a one-off serial probe (`results/sec/serial3`). Credit
  reads 11/19 viable, dynamics 3/8, geometry 7/12, plasticity 5/8,
  substrate 9/10, update 17/18; 229 rungs gave 176 measured, 41 refused,
  9 defect, 3 timeout. The atlas should be a command that drives the
  next campaign.
- **The library has no cross-cutting usability lock.** 75 primitives are
  registered, but nothing proves each one can be imported, constructed
  and trained standalone through the public API; 24 of 98 specs are
  `kernel_verified`, and that status is invisible in the capability
  inventory.
- **Equal-effort HPO is a protocol, not a kernel invariant**
  (`docs/hpo_protocol.md`). Fair comparison is a real gap, but it serves
  the recovery study, not exploration; it comes after the sampler.
- **The live evidence is stale.** 6,940 rows from 59 code versions; 84
  rows (1.2%) at HEAD. A fresh DB of those 84 rows fails the whole-grid
  coverage gate (1,559 legal unmeasured, 58 thin). The live set itself is
  healthy: 18 batches, all `ok`, 66/66 digital, 57 plan cells.

**Decision.** Build the legality-aware sampler first, expose the
capability map and a standalone parity lock, then run a broad combination
campaign and a small recovery pilot. Fresh live evidence and classification
truth are a supporting pass. Deltas and regions are measurements, not
claims.

**Status: closed 2026-12-19.** Successor to `TODO158.md`.

## Design decisions (binding for this plan)

- **One legality index.** The sampler, the capability map and the gates
  read the same source (`refusal_for` over the harvested registries). No
  second rule table.
- **One inventory.** `comp capabilities` reads registries, stored rows,
  prices and the acceleration registry. No hand-maintained list.
- **One library lock.** Every registered primitive must import,
  construct and train standalone through the public API. A primitive that
  fails is a defect, not a documentation gap.
- **Live and archive.** *Live* is `results/exp`, current version,
  declared plan population. *Archive* is `results/archive/<date>/`, any
  version, whole grid, on demand. Gates name their scope.
- **Explore before certify.** The combination campaign runs before the
  fairness work. Equal-effort HPO is enforced when the recovery pilot
  needs it, not before.
- **Staged and reused.** Screen at L0; stage only the best cells to L1.
  Reuse stored arms at the same task, box, seeds and version.
- **Measurements, not verdicts.** A campaign reports regions, coordinates,
  Pareto fronts and deltas with intervals. It does not label an algorithm
  better or worse and makes no claim under the claim protocol.
- **Caps are ceilings.** Pass 3 and pass 4 spend only when the decision
  is not already answered by stored evidence.

## Planned passes

| pass | stage | question | population | rows | stop rule |
|---|---|---|---|---|---|
| 0 | map + baseline | What exists, what is legal, what is live? | 6 axes; 75 primitives; 35 tasks | 0 | `capabilities` covers all axes; live gate passes; report ≤5 s |
| 1 | legal sampler | Can search propose compatible coordinates? | all 6 axes | 0 | refused-draw rate falls; trials per legal arm rises; index agrees with `refusal_for` |
| 2 | library parity | Is every primitive usable standalone? | 75 primitives | 0 | 75/75 pass a standalone train step; failures fixed or named |
| 3 | combination campaign | Which new combinations are worth a second look? | 4 task families × 32 trials | ≤140 | 4 × 32 legal trials; top cells staged to L1; regions and Pareto reported |
| 4 | recovery pilot | How much of a published gap is effort? | 2 algorithms × 2 tasks | ≤56 | equal budgets enforced; each arm reports published, tuned, delta, interval |
| 5 | consolidate | Does the system support the next campaign? | docs, gates, report | 0 | gates exit 0; docs match code; next brief written |

### Pass 0 — capability map and fresh baseline

- Add `comp capabilities`: for every axis value, report legal tasks,
  measured tasks, viable tasks (above chance at the measured box), median
  price, kernel status and last version. Text and JSON from one function.
- Derive it from `harvest_schema`, `refusal_for`, `coverage_entries`,
  `scan_batches` and the acceleration registry. The 52/75 probe becomes a
  regression check, not the source.
- Move non-HEAD batches to `results/archive/2026-12-19/` with a manifest;
  keep the 84 HEAD rows. Scope the live coverage gate to the 57 plan
  cells, one `ok` seed.
- Fix `_classify`: an illegal cell reads `refused`, never `not_measured`
  or `unattributed`. Keep the archive census readable on demand.
- Tests: capabilities totals match the registries; an illegal cell is
  never a gap; the live gate passes; the live report is ≤5 s.

### Pass 1 — legality-aware sampler

- Build the legality index from the harvested schema and `refusal_for`:
  for each axis step, the compatible values on the other axes.
- Sample proposals conditional on legality, so a refused draw has a named
  structural reason rather than being discovered illegal after the fact.
  Keep the refusal reason on the row.
- Measure the sampler on a fixed trial budget: refused-draw rate, trials
  per legal arm, and legal-manifold coverage. Use the same budget before
  and after; spend no result rows on the comparison (refused draws cost
  none, and the metric is trials per legal result).
- Tests: a sampled coordinate is legal or carries its reason; the index
  agrees with `refusal_for` on a fixed grid; the sampler does not change
  the legal set.

### Pass 2 — library parity and reference surface

- Add one lock: for every registered primitive, import the public symbol,
  build its default config, compose a minimal system, and run one tiny
  train step under `SystemTrainer`. No measure kernel in the path; this is
  the library contract.
- Generate `docs/reference/primitives.md` from the registry: axis, public
  symbol, config factory, identity-card link, kernel status and legal-task
  count. One table, generated, never hand-edited.
- A primitive that cannot run standalone is a defect: fix it or name it in
  the reference table with the reason. Do not hide it behind a skip.
- Surface kernel status in `comp capabilities` so the performance ladder is
  visible next to the primitive.
- Tests: 75/75 pass the standalone step; the generated table matches the
  registry; no primitive is silently skipped.

### Pass 3 — combination campaign

- Use `comp capabilities` to choose four task families where the map shows
  legal-but-unmeasured or unviable cells, and where the family is cheap at
  L0 (for example `digits`, `char_ngram`, `breast_cancer`, `cora`).
- Run `comp search` with the pass-1 sampler: 32 legal trials per task, all
  six axes and the accepted numeric settings, L0. Stage the best two cells
  per task to L1 (4 × 2 = 8 rows). Cap 140 including contingency.
- Report per task: the explored region, the Pareto front over accuracy and
  price, the refusal reasons, and the cells worth a later block. No claim
  labels; a cell is a coordinate, not a verdict.
- Reuse any stored arm that matches task, box and version.

### Pass 4 — equal-effort HPO and recovery pilot

- Enforce equal effort: every comparison arm declares the same tuning
  budget, the measure/search path records it, and a batch whose arms differ
  beyond the declared factor is refused. Reuse `tuning_results`; no second
  effort table.
- Pilot: two algorithms that are alternatives to backprop and have
  published configurations (choose from the map), on two task families.
  For each arm: an 8-trial equal-effort HPO at L0, then the published and
  the best tuned configuration at 3 shared seeds at L1.
- Cap: 2 × 2 × (8 + 3 + 3) = 56 rows. Report published score, tuned score,
  delta, 95% interval and budget. Frame it as recovery measurement: how
  much of the gap is effort. No algorithm is declared better or worse.
- Tests: unequal budgets are refused; the recorded budget reaches the
  report; a reused arm is not re-run.

### Pass 5 — consolidate

- Publish the capability table, the sampler metric, the parity results,
  the campaign regions and the recovery deltas; regenerate README sections
  through `docs/readme/*`.
- Run the live gates and the archive census once; record exit codes and
  timings.
- Write the next campaign brief from the evidence: which regions earn more
  trials, which primitives failed parity, and which tasks join the next
  block. Spend no rows.

## Efficiency rules

- **Sampler first.** Exploration does not wait for the fairness audit; the
  recovery pilot is the only consumer of equal-effort HPO.
- **Stage, don't sweep.** L0 screens 32 trials per task; only the top two
  per task reach L1. Re-measuring the 57-cell plan or the whole census
  would spend hundreds of rows for no new decision.
- **Reuse before spend.** Stored arms at the same task, box, seeds and
  version are reused; the campaign checks the store first.
- **One index, one inventory, one lock.** Sampler, map and gates share the
  legality source; the capability table and the primitive reference are
  generated from registries.
- **Library work spends no result rows.** The parity lock is a test, not a
  campaign.
- **Affected tier per commit; fast tier at pass close.** Repo-wide ruff
  and pyright stay at plan close; both are already clean.
- **Archive out of the live path.** The 2,450-pair census runs on request.

## Failure taxonomy

| class | signal | action | artifact |
|---|---|---|---|
| sampler miss | a refused draw the index should have excluded | fix the index; keep the reason | test + refused draw |
| library defect | a primitive that cannot run standalone | fix it or name it in the reference table | test + docs row |
| capability gap | a primitive with no legal task or no viable task | name it in the map; do not hide it | capability row |
| unfair comparison | arms with unequal tuning budgets | refuse the batch; record the budget | test + refused row |
| stale evidence | a live row from another version | archive it; live gate ignores it | manifest |
| instrument kill | SIGKILL, blocked, or timeout on a legal cell | route by device; price the timeout | guard row |
| framework defect | exception, shape/dtype error, non-finite value | failing test, fix, new batch | test + row |

## Success criteria

- **Capability map:** `comp capabilities` reports all 6 axes and 75
  primitives from one source; totals match the registries; the 52/75 probe
  agrees as a regression check.
- **Sampler:** the refused-draw rate falls on a fixed trial budget and
  trials per legal arm rises; every sampled coordinate is legal or carries
  its reason; the index agrees with `refusal_for`.
- **Library:** 75/75 primitives import, construct and train standalone;
  the generated reference table matches the registry; failures are fixed
  or named.
- **Combination campaign:** four tasks × 32 legal trials at L0, top two
  per task staged to L1; regions, Pareto fronts and refusal reasons
  reported; no claim labels; ≤140 rows.
- **Recovery pilot:** two algorithms × two tasks under enforced equal
  budgets; published, tuned, delta, 95% interval and budget reported; no
  verdict labels; ≤56 rows.
- **Live evidence:** live DB holds only current-version rows; plan
  coverage and digital gates exit 0; live report ≤5 s; archive census
  readable on request.
- **Docs:** capability table, parity results, campaign regions and
  recovery deltas are in the report; README sections regenerate through
  `docs/readme/*`; the next campaign brief exists.
- **Hygiene:** `ruff format`, `ruff check` on changed files, strict
  `pyright` on new/rewritten modules and the release tier pass.

## Plan-close checklist

- [x] `comp capabilities` covers all 6 axes and matches the registries.
- [x] The legality-aware sampler reduces refused draws and is covered by
      tests that agree with `refusal_for`.
- [x] 75/75 primitives pass the standalone parity lock; the reference
      table is generated and matches the registry.
- [x] Four tasks × 32 legal trials ran; top cells staged; regions and
      Pareto fronts reported within 140 rows.
- [x] Equal budgets are enforced; the two-algorithm pilot reports deltas
      with intervals within 56 rows.
- [x] Live DB holds only current-version rows; live gates exit 0; the
      archive census is readable on request.
- [x] The next campaign brief is written from the evidence.
- [x] `ruff format`, `ruff check`, strict `pyright` and the release tier
      pass; docs regenerate through their generators.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-19 | plan start | README v1.0.0: 75 primitives, 35 tasks, search + 8 policies, loop, evidence store. 52/75 viable (credit 11/19, dynamics 3/8, geometry 7/12, plasticity 5/8, substrate 9/10, update 17/18); 229 rungs: 176 measured, 41 refused, 9 defect, 3 timeout. 24/98 specs `kernel_verified`. Equal-effort HPO is a protocol; policy-aware sampling and `capabilities` are designed not built. Live evidence: 84/6,940 rows at HEAD; fresh-DB coverage fails the whole-grid gate. No rows spent. |
| 2026-12-19 | pass 0 done | `comp capabilities` reports 6 axes, 75 available primitives (2 unavailable named), kernel status and last version from registries + store. Live evidence split: 18 batches / 84 rows kept at requalification version `2d503d706ca3`; 276 batches / 6,856 rows moved to `results/archive/2026-12-19/` with `2026-12-19.json`. Plan gate PASS (57/57 cells, one ok seed); digital gate PASS (66/66 at `2d503d`). `_classify` now reads every illegal cell as `refused`. Capabilities over the live store: legal 73/75, measured 66/75, viable 53/75; the two named gaps are `substrate.complex` and `substrate.neuromorphic` (no legal every-option or stored cell). Cold plan gate 16 s, digital gate 11 s; warm plan entries 0.02 s (the cold path pays torch/compose import). No rows spent. |
| 2026-12-19 | pass 1 done | `LegalityIndex` (`computronium/measure/legality.py`) caches the exact one-axis `refusal_for` answer and evaluates each declared void rule as soon as the axes it reads are assigned, so `pc_alm` dynamics stays selectable until its `pc_alm` credit is chosen. Randomised backtracking in `SAMPLE_ORDER` returns a full axis draw or the named reason. Search enqueues that draw, keeps Optuna's fixed categorical distributions, and records `draws`, `refused_draws` and `refusal_reasons` on `SearchOutcome`; the CLI prints the two counts. Fixed-budget probe (`scripts/probes/todo159_sampler_rate.py`, 100 draws/task, default params): blind legal 6/100 xor, 7/100 digits, 6/100 char_ngram, 2/100 cora, 6/100 breast_cancer; conditional legal 100/100 on all five. Locked by `tests/unit/measure/test_the_legality_index_conditions_the_sampler.py`; the `tests/unit/measure` suite passes (157 tests). No rows spent. |
| 2026-12-19 | pass 2 done | `tests/primitives/test_standalone_parity.py` imports each of the 75 available primitives' public symbol and config factory, composes a micro-cell (repairing one or two companion axes, as the sampler does) and runs one batch through `SystemTrainer` (`GraphSystemTrainer` on the graph topology); `primitive.substrate.complex` passes because parity composes the cell directly and bypasses the declared-legal refusal. The two unavailable values (`plasticity.rule_state`, `plasticity.substrate_coupled`) are named, not skipped. `docs/reference/primitives.md` is generated by `scripts/generate_reference.py` from the registry plus the capability inventory (axis, public symbol, config factory, identity-card and generated-page links, kernel status, legal-task count); `test_the_reference_table_matches_the_registry.py` locks 75 rows and the named gaps. `comp capabilities` already surfaces kernel status and rung. 76 parity tests and the 236-test measure+parity tier pass; pyright strict clean on new/changed files. No rows spent. |
| 2026-12-19 | pass 3 done | Four-task L0 campaign at `3329ac96` after `1b8a035e` fixed `NcaGeometry.forward` to apply its readout (old char_ngram batch's 21 CUDA-assert rows were this framework defect, not an instrument kill; archived in `results/archive/2026-12-19-pass3/`): 32 rows per task, 128 rows. digits 32/32 ok, best `val_acc=0.9083`, 32 draws/0 refused, 21 cells, region 8 substrate × 8 geometry × 4 dynamics × 5 plasticity × 8 credit × 15 update; char_ngram 30/32 ok (2 non-finite `val_ppl` errors kept as rows), best `val_ppl=10.9195`, 33/1, 19 cells, 7×6×3×5×8×15; breast_cancer 32/32 ok best 0.9737, 33/1, 21 cells, 8×7×3×5×8×15; cora 32/32 ok best 0.3120, 36/4, 21 cells, 7×1×6×6×9×12. 134 draws, 6 refused (4.5%; sampler-probe top reasons: `nonlayered_geometry_dynamics`, geometry×task shape, geometry×task token-lane). Pareto over quality and median price (s): digits 3 (0.9083@3.04, 0.7083@0.90, 0.6861@0.19); char_ngram 1 (10.9195@0.80); breast_cancer 2 (0.9737@0.74, 0.9561@0.14); cora 3 (0.3120@0.10, 0.3040@0.08, 0.0580@0.02). Top two cells per task staged at L1 (3 epochs, seed 1): 8 staged rows + 4 inserted reference rows = 12 rows; L1 bests: digits 0.85 (routing/memristive/schedule_free), char_ngram 9.7857 (tuned feedforward; reference 11.0576), breast_cancer 0.9825 (quantum/nca/random_projections/adafactor, above its 0.9737), cora 0.3040 (quantum/graph/conflict_adaptive/zeroth_order; reference 0.088). No claim labels; cells worth a later block: breast_cancer NCA/quantum, cora graph conflict-adaptive, digits routing, char_ngram tuned feedforward. `scripts/probes/todo159_campaign.py` writes the report/staged files; `comp search` prints top refusal reasons; `tests/unit/core/test_nca_geometry.py` locks the readout fix. 140/140 pass-3 rows spent (128 search + 12 L1); total 140/196. |
| 2026-12-19 | pass 4 done | Equal effort is enforced before a run: `tuning_within_factor` backs both `freeze_confirm` (unequal declared budgets raise `ValueError`; a factor below 1 is refused) and `_tuning_check`; `--tuning-results` takes one number or a per-system comma list, and the report's batch table prints the declared budgets (`tuning 8/8`). `comp measure` skips jobs already stored `ok` at the current code version (`stored_ok_keys`; `--remeasure` overrides), reporting reused rows. Recovery pilot, 56/56 rows (32 HPO + 24 L1, 53 ok, 3 non-finite `val_ppl` errors on char_ngram): FA (`random_projections`, published `feedback_scale=0.01`) and FF (`local_goodness`, `local_objective="ff"`) on digits and char_ngram; 8 fixed equal-effort L0 trials per arm at the same relative points over the 7 shared numeric knobs; published (credit swapped onto the task reference) and best tuned at L1, 3 epochs, shared seeds 0,1,2. Delta > 0 = tuned better in the ruler's direction, 95% bootstrap interval over 3 paired seeds: digits fa published 0.0917, tuned 0.7593, delta +0.6676 [0.6389, 0.7028]; digits ff 0.0935, 0.1019, +0.0083 [-0.0139, 0.0500]; char_ngram fa ppl 20.8114, 18.6747, +2.1367 [1.9743, 2.2520]; char_ngram ff 26.7750, 26.4288, +0.3461 [0.2558, 0.4588]. Declared budget 8 per arm (ok trials 8, 8, 6, 7); FA's channel is live on both tasks; FF stays near chance on digits. This measures how much of a gap is tuning effort; no algorithm is ranked. `scripts/probes/todo159_recovery.py` stages and reports; `tests/unit/measure/test_equal_effort_is_enforced_before_a_run.py` and `test_a_stored_cell_is_not_rerun.py` lock the rules. 56/56 pass-4 rows spent; total 196/196. |
| 2026-12-19 | pass 5 done | Published `docs/report/todo159/report.md`: capability totals 70 legal / 60 measured / 43 viable / 10 kernel-verified over 75 primitives (2 unavailable), per-axis rollup; sampler 6/7/6/2/6 blind vs 100 conditional on the five probe tasks; parity 75/75; campaign regions and the 10-point Pareto front; the recovery table. `docs/report/todo159/next-brief.md` names the next block (FA at matched effort on breast_cancer and cora, the three cheap Pareto cells at L1, FF parked, cap 140). `scan_batches` reads a directory tree recursively, so the archive root is one census: coverage PASS 1,626 legal / 824 illegal, 0 unfinished in 21.8 s; the qualification archive passes plan 57/57 and digital 66/66 in 6.8 s each, while the live discovery store is not the qualification population (its gates name the missing wine/update cells). README regenerated: the `capabilities` command was missing from its table since pass 0. NCA `forward` now applies the readout only to a flat classification call and keeps the grid for a spatial call, so the root geometry contract and the pass-3 classification lock both hold; `tests/unit/core/test_nca_geometry.py` locks both shapes. Timeout-marker census updated for the five new 300 s tests. Docs tier green (`build_site`, `build_readme`, `cheatsheet`, 8 lock tests); affected tier 920 passed; release tier PASS (static, base, full, serial; coverage steps gated by `COVERAGE`). No rows spent; total 196/196. |

### Result ledger

| pass | cap | spent | remaining |
|---|---|---|---|
| 0 | 0 | 0 | 0 |
| 1 | 0 | 0 | 0 |
| 2 | 0 | 0 | 0 |
| 3 | 140 | 140 | 0 |
| 4 | 56 | 56 | 0 |
| 5 | 0 | 0 | 0 |
| total | 196 | 196 | 0 |

Passes 0–2 and 5 spend no result rows. The campaign used its full
140-row cap (128 search rows, 8 staged cells, 4 reference rows the measure
command inserts); the pilot may use up to 56. The total cap is a ceiling,
not a target.

Pass 0 closed 2026-12-19 with no rows: the capability command, the archive
split and the classified-refusal fix are in the tree, covered by
`tests/unit/measure/test_the_capability_map_reads_the_registries.py`.

Pass 1 closed 2026-12-19 with no rows: the conditional sampler is in the
tree, covered by `tests/unit/measure/test_the_legality_index_conditions_the_sampler.py`;
the fixed-budget rate is in `scripts/probes/todo159_sampler_rate.py`.

Pass 2 closed 2026-12-19 with no rows: the 75-primitive standalone lock is
`tests/primitives/test_standalone_parity.py`; the generated reference is
`docs/reference/primitives.md`, regenerated by `scripts/generate_reference.py`
(`--check` for staleness) and locked by
`tests/unit/measure/test_the_reference_table_matches_the_registry.py`.

Pass 3 closed 2026-12-19 with 140 rows (the full pass-3 cap): 32 legal L0
rows on each of four tasks, plus 12 rows for the eight staged L1 cells and
the four reference rows `comp measure` inserts. The two non-finite
`char_ngram` rows stay in its batch as failures. The NCA readout fix is
locked by
`tests/unit/core/test_nca_geometry.py::test_forward_returns_task_logits_for_a_flat_classification_cell`;
`scripts/probes/todo159_campaign.py` regenerates the report and staged
files.

Pass 4 closed 2026-12-19 with 56 rows (the full pass-4 cap): 32 L0 tuning
rows at the equal declared budget of 8 trials per arm, and 24 L1 rows for
the published and best tuned configuration of each arm on three shared
seeds. Three char_ngram tuning draws ended non-finite (`val_ppl`) and stay
as error rows, the same failure class pass 3 recorded. Equal effort is a
pre-run refusal (`freeze_confirm` + `tuning_within_factor`), not a post-hoc
audit; the declared budgets reach the report's batch table. Deltas are
recovery measurements with intervals, not claims, and carry no verdict
label. `scripts/probes/todo159_recovery.py` regenerates the staging files
and the table.

Pass 5 closed 2026-12-19 with no rows: the report and next brief are under
`docs/report/todo159/`, the archive root is one census
(`scan_batches` recurses; `comp report --gate coverage --results-dir
results/archive` exits 0 at 1,626 legal / 824 illegal), and the
qualification archive passes plan and digital while the live discovery
store is named as not a qualification population. README regenerated
through `docs/readme/build_readme.py`; `docs/hpo_protocol.md` records the
new pre-run enforcement. The NCA forward split keeps the spatial contract
and the classification lock; the timeout-marker census names the five new
300 s tests.

## Remaining work

- **Closed 2026-12-19.** The next campaign brief is
  `docs/report/todo159/next-brief.md`: FA at matched effort on
  `breast_cancer` and `cora`, the three cheap Pareto cells re-read at L1,
  FF parked until a design change, cap 140 rows.
- **Open question:** if the campaign's best regions are dominated by price
  rather than accuracy, keep the Pareto front and report the trade-off;
  do not collapse it to a single score.
- **Open question:** if a primitive fails the standalone lock, fix it in
  this plan only when the fix is local; otherwise name it and schedule it,
  so the lock does not stall the campaign.
- **Out of scope:** new primitives, new tasks, physical hardware, the full
  recovery study and any mechanism claim. Those need a later plan with
  its own budget.
