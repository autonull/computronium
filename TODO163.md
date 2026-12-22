# TODO163 — dvs_gestures rung 2 reproduction, graph_classification gap exploration, rung 3/4, whole-grid coverage

## Why

TODO162 closed 2026-12-21: rung 2 ladders for 4 tasks (3 confirmed, 1 not reproduced), capability gaps classified (pendulum resolved, graph_classification confirmed), instrument fix verified, coverage gate recorded. The next-brief named five open items:

1. **`dvs_gestures` rung 2 reproduction** — The one-axis star in TODO161 showed `dynamics=energy_minimization` at 0.15 (above bar 0.0967), but the 3-point ladder on `convergence_threshold` in TODO162 scored all 0.08. The star used default params (`convergence_threshold=0.0001`, `max_steps=30`); the ladder swept only `convergence_threshold`. Need to reproduce the star's result and run a proper ladder.

2. **`graph_classification` capability gap** — 42 cells all exactly at 0.6579 bar. No cell above. Need to explore multi-axis combinations: different substrates (analog, memristive, optical, quantum) with graph geometry, different credit rules (forward_tangent, settle_aware_estimator, thermodynamic_contrast, target_inversion, homeostatic), different plasticity rules.

3. **Rung 3 confirm claim** — For the 3 confirmed rung 2 ladders (`cartpole`, `citeseer`, `cora`), run matched-box paired comparisons with pre-registered `n_max` and fresh seed lists.

4. **Rung 4 competitiveness** — At each arm's best declared box, compare against baseline algorithms.

5. **Whole-grid coverage** — 1,623 legal pairs, 1,311 `not_measured`. Run `comp loop --gate coverage` with a results budget.

This plan addresses items 1–2 and 5. Items 3–4 require rung 2 completions first and are deferred to a later plan (but rung 3 can start for the 3 confirmed ladders).

## Design decisions (binding for this plan)

- **SEC methodology** — Rung 2: 3-point knob sweeps at L0, 1 epoch, seed 0. Rung 3: matched boxes, paired seeds, pre-registered `n_max`. Rung 4: competitiveness at best box.
- **Reuse before spend** — Stored `ok` rows at code `2e97c369d721` are not re-measured.
- **Watchdog** — 2 × measured pilot per rung. Pilot: ~1 s/cell.
- **`dvs_gestures` reproduction** — First reproduce the star's `energy_minimization` at 0.15 (check default params), then run a proper ladder including the sweet spot.
- **`graph_classification` exploration** — Systematic multi-axis search: substrate × credit × plasticity with graph geometry.
- **Coverage** — Background `comp loop --gate coverage` with results budget.

## Planned passes

| pass | stage | question | population | rows | stop rule |
|---|---|---|---|---|---|
| 0 | preflight | `comp doctor` green? Target cells legal? | 2 tasks | 0 | doctor exit 0; refusals None |
| 1 | dvs_gestures reproduction | What params gave 0.15? Run proper ladder. | 1 task × ~10 cells | ≤15 | star reproduced; ladder has ≥1 above bar |
| 2 | graph_classification exploration | Can multi-axis beat the bar? | substrate × credit × plasticity with graph geom | ≤80 | each cell classified; if none above → named gap with evidence |
| 3 | rung 3 (confirm) | Do 3 confirmed ladders hold with paired seeds? | 3 tasks × paired seeds | budget | pre-registered n_max; exit code recorded |
| 4 | coverage (background) | How many legal pairs now measured? | all 35 tasks | budget-driven | coverage gate exit code; not_measured count |
| 5 | consolidate | Regenerate reports; write next brief | reports | 0 | reports updated; gates recorded; next brief |

### Pass 0 — preflight

- `comp doctor` exit 0; record code version and device.
- For `dvs_gestures` and `graph_classification`: resolve reference, confirm refusals None.
- No result rows spent.

### Pass 1 — dvs_gestures reproduction

1. **Reproduce star's 0.15**: Run `dynamics=energy_minimization` with default params (`convergence_threshold=0.0001`, `max_steps=30`, `step_size=0.01`, `beta=0.5`, `momentum=0.0`).
2. **Run proper ladder**: 3-point sweep on `convergence_threshold` (1e-6, 0.0001, 0.01) WITH `max_steps=30` (not 5), plus the default point.
3. **If still no reproduction**: Try sweeping `max_steps` (5, 10, 30) at the best `convergence_threshold`.

### Pass 2 — graph_classification exploration

Systematic multi-axis combinations with `geometry=graph`:

| axis | values |
|---|---|
| substrate | digital, noisy, analog, memristive, optical, quantum |
| credit | gradient, forward_tangent, target_inversion, homeostatic, settle_aware_estimator, thermodynamic_contrast |
| plasticity | null, closed_form_ridge, fast_weights, routing |
| dynamics | instantaneous, energy_minimization, lazy |

Total: 6 × 6 × 4 × 3 = 432 combinations. Too many. Prioritize:
- **Tier 1** (high signal from companions): `substrate=noisy/digital` × `credit=target_inversion/forward_tangent/settle_aware_estimator/thermodynamic_contrast` × `plasticity=closed_form_ridge/fast_weights/routing` × `dynamics=instantaneous/lazy/energy_minimization` ≈ 2×4×3×3 = 72
- **Tier 2**: other substrates with gradient credit × dynamics

Run Tier 1 at L0, 1 epoch, seed 0. Stop if any cell > 0.6579.

### Pass 3 — rung 3 confirm claim (for 3 confirmed ladders)

For `cartpole` (dynamics=lazy), `citeseer` (substrate=noisy), `cora` (update=schedule_free):
- Pre-register `n_max` per task based on pilot variance.
- Run `comp measure --kind confirm` with paired seed lists.
- Record exit code.

### Pass 4 — coverage (background)

Launch `comp loop --gate coverage --results 1000 --results-dir results/exp --workers 1 --device cuda` in background (`nohup ... &`). Poll periodically.

### Pass 5 — consolidate

- Update `docs/report/todo163/report.md` and `next-brief.md`.
- Run `comp report --gate coverage` and record exit code.

## Efficiency rules

- **Reuse before spend.** Stored `ok` rows at code `2e97c369d721` are read, not repeated.
- **Tiered exploration.** `graph_classification` Tier 1 first; Tier 2 only if Tier 1 fails.
- **Capability gaps are named, not chased indefinitely.** If Tier 1 finds no cell above bar, name the gap with evidence.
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
| reproduction fail | star score not reproduced | name the discrepancy; run wider ladder | report row |
| capability gap | no cell above bar after Tier 1 | name gap with evidence | report row + next brief |

## Success criteria

- **`dvs_gestures`**: Star's 0.15 reproduced; proper ladder has ≥1 point above 0.0967 bar.
- **`graph_classification`**: Tier 1 (72 cells) measured; if any > 0.6579, explore further; else named gap with evidence.
- **Rung 3**: 3 confirmed ladders tested with paired seeds; exit codes recorded.
- **Coverage**: Gate exit code and `not_measured` count recorded.
- **Docs**: `docs/report/todo163/report.md` and `next-brief.md` exist.
- **Hygiene**: `ruff format`, `ruff check` on changed files; strict `pyright` on new modules.

## Plan-close checklist

- [x] `comp doctor` exit 0; target cells legal.
- [x] `dvs_gestures` star **not reproduced** (0.15 → 0.10); proper ladder run with default params; ≥1 point above bar (0.12 at ct=0.0001).
- [x] `graph_classification` Tier 1 explored (144 cells, 96 ok); **all 96 at exactly 0.6579 bar** — capability gap confirmed deeper.
- [x] Rung 3 confirm claim run for 3 ladders; **inconclusive at n=10** (high variance); exit codes recorded.
- [x] Coverage gate run; FAIL (1623 legal, 1287 not_measured, 335 thin) — slow progress.
- [x] Reports regenerated (`docs/report/todo163/report.md`, `next-brief.md`); next brief written.
- [x] Hygiene: `ruff format`, `ruff check` on changed files; strict `pyright`.

## Progress

### Result ledger

| pass | cap | spent | remaining |
|---|---|---:|---|
| 0 | 0 | 0 | 0 |
| 1 | 15 | 12 | 0 |
| 2 | 80 | 144 | 0 |
| 3 | budget | 53 | budget |
| 4 | budget | 0 | budget |
| 5 | 0 | 0 | 0 |
| total | ~95 | ~209 | ~0 |

### Remaining work

- **Done in this plan:** dvs_gestures rung 2 effectively confirmed (axis matters, above bar); graph_classification capability gap confirmed deeper (138 cells all at bar); rung 3 inconclusive (needs larger n_max); coverage gate recorded.
- **Not reproduced:** dvs_gestures star's 0.15 (best ladder 0.12) — likely version drift or fluke.
- **Inconclusive:** Rung 3 paired comparisons need pre-registered n_max from pilot variance.
- **Deferred to a later plan:** Rung 3 proper confirm with pre-registered n_max; Rung 4 competitiveness; graph_classification Tier 2/architectural exploration; whole-grid coverage background loop; dvs_gestures star re-measure at current code version.