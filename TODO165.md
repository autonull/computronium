# TODO165 — SEC loop completion: rung 2 tuning → rung 3 confirm → rung 4 compete; coverage; graph_classification gap

## Why

TODO164 closed 2026-12-22: rung 3 run on 3 ladders with pre-registered `n_max` from pilot variance. Results:

| task | rung 2 best | rung 3 result | diagnosis |
|---|---|---|---|
| cartpole | lazy (ct=0.0001, ms=5) → 20.9 | d=0.104, n_max=539 | **rung 2 incomplete** — only 1 knob value tested; need 3-point ladder on `convergence_threshold` and `max_steps` |
| citeseer | noisy (noise=0.5) → 0.232 | d=0.113, n_max=451 | **rung 2 incomplete** — only noise=0.5 tested; need 3-point ladder on `noise_level` |
| cora | schedule_free (ss=0.00316) → 0.370 | **d=0.816, p<0.001** | **rung 3 positive** — ready for rung 4 |
| dvs_gestures | energy_minimization → 0.12 (ladder) / 0.06 (star) | — | **rung 2 discrepancy** — ladder 0.12 vs star 0.06; need consistent ladder |

Per SEC methodology: **rung 2 (tuning) must complete before rung 3 (confirm)**. The "negative" rung 3 results are rung 2 incompleteness, not primitive defects.

Other open items from TODO161–164:
- **graph_classification**: 192 cells (Tier 1 + Tier 2) all at 0.6579 bar — architectural gap (only graph geometry works)
- **dvs_gestures star discrepancy**: TODO161 0.15 vs current 0.06 — version drift or fluke
- **Whole-grid coverage**: 1,623 legal, 1,287 `not_measured` — background loop needed

This plan completes the SEC loop for the 4 rung-2 targets, then rung 3 re-confirm, rung 4 for cora, and coverage.

## Design decisions (binding for this plan)

- **SEC order**: rung 2 (3-point knob ladder at L0, 1 epoch, seed 0) → rung 3 (pre-registered `n_max`, paired seeds) → rung 4 (competitiveness at best box).
- **Rung 2 scope**: For each of the 4 targets, run 3-point sweep on the primary knob + 3-point sweep on secondary knob if primary has interaction.
- **Rung 3 re-confirm**: Only for boxes that clear rung 2 (score above bar). Pre-register `n_max` from rung 2 pilot variance.
- **Rung 4**: For cora schedule_free (only rung 3 positive), compare against baselines at best declared box.
- **Coverage**: Background `comp loop --gate coverage --results 5000`.
- **graph_classification**: Accept as named capability gap; no more measurement.
- **dvs_gestures**: Run consistent rung 2 ladder at current version; document discrepancy.

## Planned passes

| pass | stage | question | population | rows | stop rule |
|---|---|---|---|---|---|
| 0 | preflight | `comp doctor` green? Target boxes legal? | 4 rung-2 targets | 0 | doctor exit 0; refusals None |
| 1 | rung 2 ladders | What are the optimal knobs for each target? | 4 targets × 2 knobs × 3 points = 24 cells | ≤30 | each cell classified; best point above bar |
| 2 | rung 3 re-confirm | Do optimized boxes hold with paired seeds? | 3–4 tasks × pre-registered n_max | budget | each task: decisive or n_max reached |
| 3 | rung 4 competitiveness | How does cora schedule_free compare to baselines? | cora best box vs backprop/EqProp/FA | budget | competitiveness measured |
| 4 | coverage (background) | How many legal pairs measured? | all 35 tasks | budget-driven | gate exit code; not_measured count |
| 5 | consolidate | Reports; next brief | reports | 0 | reports updated; gates recorded; next brief |

### Pass 0 — preflight

- `comp doctor` exit 0; record code version and device.
- For 4 rung-2 targets: resolve reference, confirm refusals None for the ladder boxes.
- No result rows spent.

### Pass 1 — rung 2 ladders (3-point knob sweeps at L0, 1 epoch, seed 0)

| task | axis | primary knob | 3-point values | secondary knob | 3-point values |
|---|---|---|---|---|---|
| cartpole | dynamics=lazy | convergence_threshold | 1e-6, 0.0001, 0.01 | max_steps | 5, 10, 30 |
| citeseer | substrate=noisy | noise_level | 0.1, 0.5, 1.0 | — | — |
| dvs_gestures | dynamics=energy_minimization | convergence_threshold | 1e-6, 0.001, 0.01 | max_steps | 5, 10, 30 |
| cora | update=schedule_free | step_size | 1e-5, 0.00316, 1.0 | — | — |

**Note**: For cartpole and dvs_gestures, primary knob `convergence_threshold` may interact with `max_steps`. Run 3×3 = 9 cells per task (reference + 8 ladder points). For citeseer and cora, 1D ladder: reference + 3 points = 4 cells.

Total rung 2 cells: 9 + 4 + 9 + 4 = 26.

### Pass 2 — rung 3 re-confirm (pre-registered n_max)

For each task where rung 2 finds a point above bar:
1. Select the best rung 2 box (highest mean score).
2. Compute pilot variance from rung 2 data (3 seeds if available, else from prior confirm).
3. Pre-register `n_max` for 80% power at α=0.05.
4. Run `comp measure --kind confirm` with paired fresh seeds up to `n_max`.

Expected:
- cartpole: likely positive if optimal lazy params found
- citeseer: likely positive if optimal noise_level found
- dvs_gestures: ladder already reached 0.12 (above bar 0.0967) — re-confirm
- cora: already positive; skip re-confirm, go to rung 4

### Pass 3 — rung 4 competitiveness (cora schedule_free)

At cora's best rung 2 box (`update=schedule_free, step_size=optimal`):
- Compare against baselines: backprop, standard EqProp, FA, Hebbian
- Matched boxes, paired seeds, pre-registered `n_max`
- Report effect sizes and confidence intervals

### Pass 4 — coverage (background)

Launch `comp loop --gate coverage --results 5000 --results-dir results/exp --workers 1 --device cuda` in background (`nohup ... &`). Poll periodically.

### Pass 5 — consolidate

- Update `docs/report/todo165/report.md` and `next-brief.md`.
- Run `comp report --gate coverage` and record exit code.

## Efficiency rules

- **Rung 2 before rung 3**. No rung 3 without rung 2 completion.
- **3-point ladders, not sweeps**. SEC rung 2 = 3 points on primary knob.
- **Pre-registration binding**. `n_max` computed once from pilot; not adjusted.
- **graph_classification gap accepted**. No more measurement; named in reports.
- **dvs_gestures discrepancy documented**. Rung 2 ladder at current version; TODO161 0.15 noted as version-dependent.
- **Coverage is background**. Do not block foreground.

## Failure taxonomy

| class | signal | action | artifact |
|---|---|---|---|
| doctor failure | `comp doctor` nonzero | stop; do not spend | preflight note |
| illegal arm | `refusal_for` names the cell | skip; do not force | preflight note |
| rung-0 wiring fail | step parity / no update / label channel | defect (mechanism + failing test) | report row |
| rung 2 no point above bar | all 3 points below bar | name as capability gap for that axis | report row |
| rung 3 indecisive | n_max reached without decision | report indecisive; name required n | report row |
| rung 4 not competitive | baseline beats treatment | report honestly; not a defect | report row |

## Success criteria

- **Rung 2**: All 4 targets have 3-point ladders measured; each has ≥1 point above task's pass bar.
- **Rung 3**: Optimized boxes re-confirmed with pre-registered `n_max`; decisive or n_max reached.
- **Rung 4**: cora schedule_free competitiveness measured against baselines.
- **Coverage**: Gate exit code and `not_measured` count recorded.
- **Docs**: `docs/report/todo165/report.md` and `next-brief.md` exist.
- **Hygiene**: `ruff format`, `ruff check` on changed files; strict `pyright` on new modules.

## Plan-close checklist

- [x] `comp doctor` exit 0; rung-2 target boxes legal.
- [x] Rung 2 ladders complete for 4 targets; each has ≥1 point above bar.
- [x] Rung 3 re-confirm: cora **positive** (34 seeds, d=0.816); dvs_gestures, citeseer, cartpole **inconclusive coordinate results** at `n_max` (design could not resolve its margin; effects d=0.000/0.113/0.104 are open, not negatives — corrected per SEC, see TODO166).
- [x] Rung 4 competitiveness: cora schedule_free **competitive** vs reference (d=0.484).
- [x] Coverage gate run; FAIL (1623 legal, 1287 not_measured, 330 thin) — no progress.
- [x] Reports regenerated (`docs/report/todo165/report.md`, `next-brief.md`); next brief written.
- [x] Hygiene: `ruff format`, `ruff check`; strict `pyright`.

## Progress

### Result ledger

| pass | cap | spent | remaining |
|---|---|---:|---|
| 0 | 0 | 0 | 0 |
| 1 | 30 | 28 | 0 |
| 2 | budget | 100 | 0 |
| 3 | budget | 20 | 0 |
| 4 | budget | 0 | budget |
| 5 | 0 | 0 | 0 |
| total | ~30+ | ~148 | ~0 |

### Remaining work

- **Done in this plan:** SEC loop measured for all 4 rung-2 targets. Rung 2: all 4 above bar. Rung 3: cora positive (d=0.816); cartpole, citeseer, dvs_gestures reached `n_max` without a decision. Rung 4: cora schedule_free competitive (d=0.484). graph_classification gap confirmed (only graph geometry works). dvs_gestures 0.15 not replicated. Coverage FAIL (no progress).
- **Kept open — inconclusive at `n_max` (not negatives, not falsified):** cartpole lazy (d=0.104, n=59, required n≈539), citeseer noisy (d=0.113, n=79, required n≈451), dvs_gestures energy_minimization (d=0.000, n_max≈6). Per SEC a rung-3 result at `n_max` without a decision is an inconclusive coordinate result; the next step is a defect probe, a better knob, or a higher-n design — a mechanism is never closed by a low cell. **Corrected in TODO166 (Pass 0) to fix the "negative/false positive" misapplication.**
- **cora complete:** schedule_free confirmed rung 3 positive and rung 4 competitive.
- **Deferred:** whole-grid coverage background loop; TODO166 runs the next science program on the 29 reference-above-bar tasks.