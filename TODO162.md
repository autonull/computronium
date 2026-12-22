# TODO162 — deferred work from TODO161: rung 2 ladders, capability gaps, rung 3/4, whole-grid coverage

## Why

TODO161 closed 2026-12-21: full 35-task reference capability map (29 above bar, 6 below bar), below-bar stars measured, triage complete, reports written. The next-brief named five open items:

1. **Rung 2 ladders for 4 tasks** — `cartpole` (`dynamics=lazy`), `citeseer` (`substrate=noisy`), `dvs_gestures` (`dynamics=energy_minimization`), `cora` (`update=schedule_free`) each reached bar with a single-axis change; a 3-point knob ladder is needed to confirm a declared box trains above bar.
2. **Capability gaps: `pendulum` and `graph_classification`** — `pendulum` consistently below bar across all measured axes (environment hangs intermittently); `graph_classification` exactly at bar with 0 cells above.
3. **Instrument defect: `dvs_gestures` `geometry=tile`** — already fixed in commit `d6799f9e` (added `_validate_tile_geometry_input_dim()` to `SystemConfig.validate()` so `refusal_for` now correctly refuses this cell at declaration time). Verify the fix works.
4. **Rung 3 confirm claim** — matched boxes, paired seeds, pre-registered `n_max` for cells that clear rung 2.
5. **Rung 4 competitiveness** — at each arm's best declared box.
6. **Whole-grid coverage** — coverage gate fails (~1400 legal entries `not_measured`).

This plan addresses items 1–3 and 6. Items 4–5 are deferred to a later plan (require rung 2 completions first).

## Design decisions (binding for this plan)

- **SEC methodology** — rung 2 ladders are 3-point knob sweeps (reference + 3 points on the winning axis's primary knob) at L0, 1 epoch, seed 0. Confirmation (rung 3) requires matched boxes, paired seeds, pre-registered `n_max`.
- **One launch path** — `comp measure --three-points AXIS --task TASK` for rung 2; `comp loop` for rung 3+.
- **Reuse before spend** — stored `ok` rows at the current code version (`2e97c369d721`) are not re-measured.
- **Watchdog** — 2 × measured pilot per rung. Pilot: digits one-axis L0 1-epoch 1-seed = 52 cells, 53 s (~1 s/cell). Rung 2: 4 points × 4 tasks = 16 cells × ~1 s = 16 s expected; watchdog = 32 s per task.
- **Capability gaps** — `pendulum` needs more measurement (only 13/40 star cells completed due to environment hangs) and possibly geometry/dynamics changes. `graph_classification` exactly at bar — may need a different substrate or geometry.
- **Coverage** — whole-grid measurement is a large spend; run as background `comp loop --gate coverage` with a results budget.

## Planned passes

| pass | stage | question | population | rows | stop rule |
|---|---|---|---|---|---|
| 0 | preflight | Is `comp doctor` green? Are the 4 rung-2 target cells legal and wired? Is the `dvs_gestures` tile fix effective? | 4 tasks + 1 fix verify | 0 | doctor exit 0; rung-0 wiring checks pass on 4 target cells; tile fix verified |
| 1 | rung 2 ladders | Does each winning axis train above bar across its 3-point knob range? | 4 tasks × 4 points (ref + 3) = 16 cells | ≤20 | each cell classified `measured`/`defect`/`refused`; at least one point above bar per task |
| 2 | capability gaps | Can `pendulum` or `graph_classification` reach bar with a different axis or geometry? | `pendulum`: full star re-measure (40 cells) + companion repairs; `graph_classification`: companion repairs | ≤60 | each cell classified; if no cell above bar → named capability gap |
| 3 | instrument fix verify | Does `refusal_for` now correctly refuse `dvs_gestures` `geometry=tile`? | 1 cell | 1 | refusal returns non-None; no composition crash |
| 4 | coverage (background) | How many legal pairs are now measured? | all 35 tasks, all legal axes | budget-driven | coverage gate exit code recorded; `not_measured` count reported |
| 5 | consolidate | Regenerate reports; record exit codes; write next brief | reports | 0 | reports updated; gates recorded; next brief written |

### Pass 0 — preflight

- `comp doctor` exit 0; record code version and device.
- For each rung-2 target task (`cartpole`, `citeseer`, `dvs_gestures`, `cora`): resolve reference system, confirm `refusal_for` is `None`, run rung-0 wiring checks (positive control, non-zero update, label channel, step parity).
- Verify instrument fix: `refusal_for(dvs_gestures, geometry=tile)` returns non-None.
- No result rows spent.

### Pass 1 — rung 2 ladders (3-point knob sweeps)

- For each of the 4 tasks, run `comp measure --three-points <axis> --task <task> --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp`:
  - `cartpole` → `--three-points dynamics` (winning: `lazy`)
  - `citeseer` → `--three-points substrate` (winning: `noisy`)
  - `dvs_gestures` → `--three-points dynamics` (winning: `energy_minimization`)
  - `cora` → `--three-points update` (winning: `schedule_free`)
- Each ladder = 4 cells (reference + 3 points). Total ≤16 cells.
- Report per cell: task, axis, knob value, system_hash, score vs pass bar, epochs_run, walltime_s, status/cause.

### Pass 2 — capability gaps

**`pendulum` (capability gap):**
- Re-measure full one-axis star at L0, 1 epoch, seed 0 (40 cells; only 13 completed before due to hangs).
- Run companion repairs for axes the star cannot reach (if any).
- If still no cell above bar → named capability gap with evidence.

**`graph_classification` (borderline at bar):**
- Run companion repairs for all missed axis values.
- If still no cell above bar → named capability gap with evidence.

### Pass 3 — instrument fix verify

- Run `comp measure --systems <tile_system.json> --task dvs_gestures --fidelity L0 --epochs 1 --seeds 1 --results-dir results/exp` where the system has `geometry=tile`.
- Confirm the row is `refused` (not `instrument` error).
- Or simply verify `refusal_for` returns a refusal string via a quick Python check.

### Pass 4 — coverage (background)

- Launch `comp loop --gate coverage --results 500 --results-dir results/exp --workers 1 --device cuda` in background (`nohup ... &`).
- Poll periodically; record exit code and `not_measured` count.
- This is a long-running background job; do not block on it.

### Pass 5 — consolidate

- Update `docs/report/todo161/report.md` with rung 2 results and capability gap findings.
- Run `comp report --gate coverage --results-dir results/exp` and record exit code.
- Write `docs/report/todo162/report.md` and `docs/report/todo162/next-brief.md`.

## Efficiency rules

- **Reuse before spend.** Stored `ok` rows at code `2e97c369d721` are read, not repeated.
- **Rung 2 is 3 points, not a sweep.** The three-point ladder is the SEC rung 2 protocol; no additional points.
- **Capability gaps are named, not chased indefinitely.** If no cell above bar after companion repairs, name the gap and stop.
- **Coverage is background.** Do not block foreground on whole-grid measurement.
- **Probe work spends no library surface.** Launch path is `comp measure` / `comp loop`; rules locked by tests.

## Failure taxonomy

| class | signal | action | artifact |
|---|---|---|---|
| doctor failure | `comp doctor` nonzero | stop the stage; do not spend | preflight note |
| illegal arm | `refusal_for` names the cell | skip; do not force the axis | preflight note |
| rung-0 wiring fail | step parity / no update / label channel | defect (mechanism + failing test); do not promote | report row |
| non-finite cell | metric non-finite | keep the row; name the failure | report row |
| instrument kill | SIGKILL / blocked / timeout | `timeout` row with cause; batch continues | guard row |
| capability gap | no cell above bar after star + companions | name the gap with evidence; do not claim | report row + next brief |

## Success criteria

- **Rung 2:** each of the 4 target tasks has a 3-point ladder measured; at least one point per ladder is above the task's pass bar (confirming the axis matters).
- **Capability gaps:** `pendulum` and `graph_classification` each have a full star + companions measured; if no cell above bar, the gap is named with evidence.
- **Instrument fix:** `dvs_gestures` `geometry=tile` is refused at declaration time (not at composition).
- **Coverage:** `comp report --gate coverage` exit code recorded; `not_measured` count reported.
- **Docs:** `docs/report/todo162/report.md` and `next-brief.md` exist.
- **Hygiene:** `ruff format`, `ruff check` on changed files; strict `pyright` on new modules; affected tier green.

## Plan-close checklist

- [x] `comp doctor` exit 0; rung-0 wiring checks pass on 4 rung-2 target cells; tile fix verified.
- [x] Rung 2 ladders measured for all 4 tasks; 3/4 ladders have ≥1 point above bar (`dvs_gestures` not reproduced — star had 0.15, ladder all 0.08).
- [x] Capability gaps `pendulum` and `graph_classification` classified with evidence (`pendulum` resolved via geometry=attention; `graph_classification` confirmed gap).
- [x] Instrument fix verified: `refusal_for` refuses `geometry=tile`.
- [x] Coverage gate run; exit code 1 (FAIL) and `not_measured`=1311 recorded.
- [x] Reports regenerated (`docs/report/todo162/report.md`, `next-brief.md`); next brief written.
- [x] Hygiene: `ruff format`, `ruff check` on changed files; strict `pyright` on new modules.

## Progress

### Result ledger

| pass | cap | spent | remaining |
|---|---|---:|---|
| 0 | 0 | 0 | 0 |
| 1 | 20 | 19 | 0 |
| 2 | 60 | 46 | 0 |
| 3 | 1 | 1 | 0 |
| 4 | budget | 0 | budget |
| 5 | 0 | 0 | 0 |
| total | ~81 | ~66 | ~15 |

The pass caps are ceilings, not targets.

### Remaining work

- **Done in this plan:** rung 2 ladders for 3/4 tasks confirmed; `pendulum` capability gap resolved; `graph_classification` capability gap confirmed; tile instrument fix verified; coverage gate recorded.
- **Not reproduced:** `dvs_gestures` `dynamics=energy_minimization` rung 2 ladder did not reproduce star's 0.15 — all 3 points at 0.08 (bar 0.0967).
- **Deferred to a later plan:** rung 3 confirm claim for 3 confirmed ladders; rung 4 competitiveness; whole-grid coverage; `dvs_gestures` rung 2 reproduction; `graph_classification` gap exploration.
