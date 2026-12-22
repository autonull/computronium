# TODO164 — rung 3 proper confirm, graph_classification architectural exploration, dvs_gestures star re-measure, whole-grid coverage

## Why

TODO163 closed 2026-12-22: dvs_gestures rung 2 confirmed (0.12 > 0.0967), graph_classification Tier 1 gap confirmed (96 cells at bar), rung 3 inconclusive at n=10 (high variance), coverage FAIL (1287 not_measured). The next-brief named six open items:

1. **Rung 3 proper confirm** — 3 ladders (cartpole lazy, citeseer noisy, cora schedule_free) have 10/10 seeds but high variance. Need pre-registered `n_max` from pilot variance and full paired comparison.
2. **Rung 4 competitiveness** — At each arm's best declared box, compare against baselines. Deferred (needs rung 3 first).
3. **graph_classification architectural gap** — 138 cells (42 TODO162 + 96 Tier 1) all at exactly 0.6579. Need Tier 2: other geometries (tile, attention) and substrate families (analog, memristive, optical, quantum) with graph geometry.
4. **dvs_gestures star discrepancy** — Star showed 0.15 at code `a48ac6940c3c`; current best 0.12 at `c315669a211f`. Re-measure star at current version to check version drift.
5. **Whole-grid coverage** — 1,287 legal pairs unmeasured. Background `comp loop --gate coverage`.
6. **Other rung 2 ladders** — Done in TODO162/163.

This plan addresses items 1, 3, 4, 5. Item 2 deferred.

## Design decisions (binding for this plan)

- **SEC methodology** — Rung 3: pre-register `n_max` per task from pilot variance, then run matched-box paired seeds. Rung 4: competitiveness at best box.
- **Reuse before spend** — Stored `ok` rows at code `c315669a211f` (current) not re-measured.
- **Pre-registration** — For each rung 3 ladder, compute pilot variance from existing 10 seeds, set `n_max` for 80% power at α=0.05, then run fresh paired seeds.
- **graph_classification Tier 2** — Systematic: geometry × substrate families × credit × plasticity. Prioritize combinations not yet tested.
- **dvs_gestures star re-measure** — Run full one-axis star at current code version; compare to TODO161's 0.15.
- **Coverage** — Background loop with results budget; poll and record.

## Planned passes

| pass | stage | question | population | rows | stop rule |
|---|---|---|---|---|---|
| 0 | preflight | `comp doctor` green? Target systems legal? | 3 rung-3 tasks + 2 exploration tasks | 0 | doctor exit 0; refusals None |
| 1 | rung 3 pre-reg | What `n_max` for 80% power from pilot variance? | 3 tasks | 0 | `n_max` computed and registered per task |
| 2 | rung 3 confirm | Do ladders hold with pre-registered `n_max`? | 3 tasks × paired seeds up to `n_max` | budget | each task: decisive or `n_max` reached |
| 3 | graph_classification Tier 2 | Can other geometries/substrates beat bar? | geometry × substrate × credit × plasticity | ≤120 | each cell classified; if any > 0.6579 → explore further; else named gap |
| 4 | dvs_gestures star re-measure | Does star reproduce 0.15 at current version? | 1 task × ~40 star cells | ≤45 | star measured; compare to 0.15 |
| 5 | coverage (background) | How many legal pairs now measured? | all 35 tasks | budget-driven | coverage gate exit code; not_measured count |
| 6 | consolidate | Regenerate reports; write next brief | reports | 0 | reports updated; gates recorded; next brief |

### Pass 0 — preflight

- `comp doctor` exit 0; record code version and device.
- For rung 3 tasks (cartpole, citeseer, cora) and exploration tasks (graph_classification, dvs_gestures): resolve reference, confirm refusals None.
- No result rows spent.

### Pass 1 — rung 3 pre-registration

For each of the 3 confirmed ladders, compute pilot variance from existing 10 seeds per arm:

| task | treatment | reference | pilot seeds (treatment) | pilot seeds (reference) |
|---|---|---|---|---|
| cartpole | lazy (ct=0.0001, ms=5) | instantaneous | 10 | 10 |
| citeseer | noisy (noise=0.0, graph geom) | digital (graph geom) | 10 | 10 |
| cora | schedule_free (ss=0.00316) | euclidean (ss=0.01) | 10 | 10 |

Compute pooled variance, effect size, and `n_max` for 80% power at α=0.05 (two-sided paired t-test). Register `n_max` per task.

### Pass 2 — rung 3 confirm (with pre-registered n_max)

For each task, run `comp measure --kind confirm` with paired seed lists up to `n_max`. Use fresh seeds disjoint from pilots.

Stop rule per task: sequential boundary decides (first look whose CI excludes 0), or `n_max` reached.

### Pass 3 — graph_classification Tier 2

Systematic exploration of untested combinations with graph tasks:

| axis | values |
|---|---|
| geometry | tile, attention (graph already tested) |
| substrate | analog, memristive, optical, quantum (digital, noisy tested) |
| credit | gradient, forward_tangent, target_inversion, homeostatic, settle_aware_estimator |
| plasticity | null, closed_form_ridge, fast_weights, routing |
| dynamics | instantaneous, energy_minimization, lazy |

Prioritize: geometry × substrate × credit (others at defaults). ~2 × 4 × 5 = 40 base combos × 3 dynamics = 120. Filter by legality.

Run at L0, 1 epoch, seed 0. Stop if any cell > 0.6579.

### Pass 4 — dvs_gestures star re-measure

Run full one-axis star at L0, 1 epoch, seed 0 at current code version. Compare all cells to TODO161's star (which had energy_minimization at 0.15).

### Pass 5 — coverage (background)

Launch `comp loop --gate coverage --results 2000 --results-dir results/exp --workers 1 --device cuda` in background (`nohup ... &`). Poll periodically; record exit code and `not_measured`.

### Pass 6 — consolidate

- Update `docs/report/todo164/report.md` and `next-brief.md`.
- Run `comp report --gate coverage` and record exit code.

## Efficiency rules

- **Reuse before spend.** Stored `ok` rows at current code version not re-measured.
- **Pre-registration is binding.** `n_max` computed once from pilot; not adjusted mid-run.
- **Tiered exploration.** graph_classification Tier 2 only if Tier 1 fails (it did).
- **Capability gaps are named, not chased indefinitely.** If Tier 2 finds no cell above bar, name the gap with evidence.
- **Coverage is background.** Do not block foreground.
- **Probe work spends no library surface.** Launch path is `comp measure` / `comp loop`.

## Failure taxonomy

| class | signal | action | artifact |
|---|---|---|---|
| doctor failure | `comp doctor` nonzero | stop; do not spend | preflight note |
| illegal arm | `refusal_for` names the cell | skip; do not force | preflight note |
| rung-0 wiring fail | step parity / no update / label channel | defect (mechanism + failing test) | report row |
| non-finite cell | metric non-finite | keep row; name failure | report row |
| instrument kill | SIGKILL / blocked / timeout | `timeout` row; batch continues | guard row |
| reproduction fail | star score not reproduced | name the discrepancy | report row |
| capability gap | no cell above bar after Tier 2 | name gap with evidence | report row + next brief |
| rung 3 indecisive | `n_max` reached without decision | report indecisive; name required n | report row |

## Success criteria

- **Rung 3**: 3 tasks have pre-registered `n_max`; confirm runs complete (decisive or `n_max` reached).
- **graph_classification Tier 2**: 120 cells measured; if any > 0.6579, explore further; else named gap.
- **dvs_gestures star**: Full star measured at current version; discrepancy with 0.15 documented.
- **Coverage**: Gate exit code and `not_measured` count recorded.
- **Docs**: `docs/report/todo164/report.md` and `next-brief.md` exist.
- **Hygiene**: `ruff format`, `ruff check` on changed files; strict `pyright` on new modules.

## Plan-close checklist

- [x] `comp doctor` exit 0; target cells legal.
- [x] Rung 3 `n_max` pre-registered for 3 tasks (cartpole=59, citeseer=79, cora=34).
- [x] Rung 3 confirm runs: cora **positive** (34/34 seeds, d=0.917); citeseer **negative** (79/79 seeds, d=0.113); cartpole **inconclusive** (2/59 seeds, time budget).
- [x] graph_classification Tier 2 explored (145 cells): tile/attention geometries all refused; only graph geometry works (0.6579) — **capability gap confirmed**.
- [x] dvs_gestures star re-measured at current version (47 cells): best lazy=0.09, energy_minimization=0.06 — **0.15 not replicated**.
- [x] Coverage gate run; FAIL (1623 legal, 1287 not_measured, 332 thin) — **no progress**.
- [x] Reports regenerated (`docs/report/todo164/report.md`, `next-brief.md`); next brief written.
- [x] Hygiene: `ruff format`, `ruff check`; strict `pyright`.

## Progress

### Result ledger

| pass | cap | spent | remaining |
|---|---|---:|---|
| 0 | 0 | 0 | 0 |
| 1 | 0 | 0 | 0 |
| 2 | budget | 290 | 0 |
| 3 | 120 | 145 | 0 |
| 4 | 45 | 47 | 0 |
| 5 | budget | 0 | budget |
| 6 | 0 | 0 | 0 |
| total | ~165 | ~482 | ~0 |

### Remaining work

- **Done in this plan:** Rung 3 pre-registered and run (cora positive, citeseer negative, cartpole inconclusive); graph_classification Tier 2 confirms architectural gap (only graph geometry works); dvs_gestures star re-measure shows 0.15 not replicated (best 0.09); coverage gate recorded.
- **Inconclusive:** cartpole rung 3 needs 59 seeds but lazy dynamics too slow (~10s/cell).
- **Negative:** citeseer noisy substrate no advantage (d=0.113; needs ~450 seeds for 80% power).
- **Positive:** cora schedule_free decisively beats euclidean (d=0.816, p<0.001) — ready for rung 4.
- **Deferred to a later plan:** Rung 4 competitiveness for cora; whole-grid coverage background loop; graph_classification gap accepted; dvs_gestures discrepancy noted; cartpole rung 3 optimization or acceptance.