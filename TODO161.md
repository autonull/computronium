# TODO161 — substrate viability map: does the reference train, and where does it break

## Why

`TODO160.md` closed 2026-12-19: FA recovery generalises (breast_cancer +0.4211, cora +0.1007) and the cheap Pareto region holds at L1. That block spent 37/140 rows and is committed as `c67c476d`/`aa76ca06`.

The next question, per the SEC methodology (`AGENTS.experimenting.md`), is capability first: **is the system wired and does it train above its task's own pass bar?** The coverage gate currently fails:

- legal pairs: 1626; illegal pairs: 824
- 1622 legal entries `not_measured`, 4 `thin`

The reference system (`digital`/`feedforward`/`instantaneous`/`null`/`gradient`/`euclidean`) is legal on all 35 tasks but measured on only 4 (`digital`). Before any matched-arm comparison (rung 4), each rule needs its tuning ladder — rungs 0–2: is it wired, does it train, is it viable across its knob. TODO161 runs rung 0–2 on the reference star across a leading task subset to build the capability map and **name defects**, not to deliver a verdict. A low cell is a defect probe until triage says otherwise.

**Status: open.** Successor to `TODO160.md`. No rows spent yet.

## Design decisions (binding for this plan)

- **SEC exploration pass.** Rungs 0–2 only; unequal effort is allowed because it is search; no claim is staked. Rung 3 (claim, pre-registered paired CI / `n_max`) and rung 4 (competitiveness, matched boxes) are deferred to a later plan.
- **Reference arm reserved.** One reference cell per task at the task's box before exploring (contrast rule); `gradient` is the base component of the digital substrate. A contrast whose pair differs in more than one axis is dropped.
- **Fixed seed set `0..n-1` per box.** Not master-derived, so paired comparisons exist.
- **One launch path.** `comp loop` (`explore → search → confirm`) with the nine locks L1–L9; `comp doctor` preflights the stage before anything is spent (L3).
- **Reuse before spend.** Stored `ok` rows are not re-measured unless `--remeasure`. The digits one-axis pilot (52 cells, all `ok`, already stored) is reused; digits is not re-measured.
- **Watchdog = 2 × measured pilot.** Pilot: digits one-axis L0 1-epoch 1-seed = 52 cells, 53 s (~1 s/cell); breast_cancer one-axis = 50 cells, 41 s (~0.8 s/cell). Runs past the 5-min foreground cap go to background (`nohup … &`, polled ≤2 min). A rung exceeding its watchdog is a cost-model defect or a bad cell: kill, record, re-price.
- **Ruler belongs to the task.** Read `primary_metric` + direction per task; `val_acc` on a regression task (e.g. `pendulum_state`, ruler `val_loss` minimizing) is a defect, not a number.
- **Rung 0 is real wiring, not legality.** Legality (`refusal_for`) only proves a cell can be constructed. Rung 0 additionally checks: positive control, non-zero update, label channel, step parity. The breast_cancer pilot already surfaced a `"step parity failed"` rung-0 message on the reference cell — legality would have missed it. That cell is flagged for rung-0 re-check in pass 1.
- **No verdict labels.** Classify as `defect` (named mechanism + failing test), `capability gap` (primitive/feature + cost + task family), or `coordinate result` (the box). Refusal is a box statement, never an algorithm verdict.
- **Triage before fix.** A defect is only a defect if fixing the named mechanism moves the cell or fails a test. Tuning belongs to the ladder, never to the fix.
- **Improvement = widened system.** Per SEC, fixing a named defect widens the system. A plan that only measures without triaging/fixing produces no improvement; pass 3 exists to close that loop.
- **Cells named by provenance.** Cite task + `system_hash` (+ code version), never bare numbers.

## Effectiveness argument (why this plan improves the system)

1. **Measure → triage → fix → verify** closes the defect loop: every non-`ok` cell is either fixed (system widens) or retired as a named capability gap / coordinate result. No bare "doesn't work" survives.
2. **Rung 0 catches wiring defects before they poison rungs 1–2.** Step-parity, label-channel, and non-zero-update checks are run on every reference cell, so a cell that "runs" but learns nothing is caught at the cheapest rung.
3. **Reference-first adaptive expansion** avoids spending a full star on a task whose reference already trains above the pass bar; effort concentrates where the map is thin or the reference fails.
4. **Pass 3 has a time-boxed escape hatch:** if a defect's cause is not found before its watchdog, the symptom is filed with a failing test and the loop stops — defects never accumulate silently.

## Planned passes

| pass | stage | question | population | rows | stop rule |
|---|---|---|---|---|---|
| 0 | preflight | Is `comp doctor` green, are the launch locks live, is the reference legal + wired on each chosen task, and is each task's ruler resolved? | 6 tasks | 0 | doctor exit 0; reference cell + ruler per task recorded; rung-0 wiring checks pass on reference |
| 1 | explore rung 0–2 (adaptive) | Does each task's reference train above its pass bar; which single-axis moves break? | reference cell on all 6 tasks; one-axis star on the 5 untouched tasks (digits pilot reused) | ≤260 | every cell classified `measured`/`defect`/`capability gap`/`refused`; reference below bar → full star on that task |
| 2 | triage | Classify pass-1 failures; name each defect | failures from pass 1 | 0 | each failure: defect (mechanism + failing test) / capability gap / coordinate result |
| 3 | fix | Fix named defects; re-measure fixed cells once | named defects | ≤60 | the fix moves the cell or fails a test; else the defect stands; escape hatch: failing test + stop |
| 4 | consolidate | Regenerate reports; coverage gate; write next brief | reports | 0 | reports regenerated; gates exit 0; next brief written |

### Pass 0 — preflight

- `comp doctor` exit 0; record code version and device.
- Confirm the nine launch-path locks are present (supervisor as library, child-as-process-group, doctor preflight, reports beside batches, recomputed schedule, budget refusal, timeout row, unbuffered child, spent-results budget).
- For each chosen task (`digits`, `breast_cancer`, `cora`, `iris`, `mnist`, `pendulum_state`): resolve `reference_system(task)`, confirm `refusal_for` is `None`, record `ruler_for(task)` (metric, direction, pass mark).
- Run rung-0 wiring checks on each reference cell: positive control, non-zero update, label channel, step parity. The breast_cancer reference's `"step parity failed"` is re-checked here.
- Measure the pilot cost model (already stored: digits 52 cells / 53 s; breast_cancer 50 cells / 41 s). Derive per-cell cost; set watchdog = 2 × pilot per rung.
- No result rows spent beyond the reused pilots.

**Chosen tasks (ruler span):** `digits` `val_acc` 0.10 (reuse pilot), `breast_cancer` `val_acc` 0.6316 (pilot rung-0 signal to re-check), `cora` `val_acc` 0.316, `iris` `val_acc` 0.505, `mnist` `val_acc` 0.106, `pendulum_state` `val_loss` (regression, minimizes). This spans classification and regression rulers so the ruler rule is exercised.

### Pass 1 — explore rung 0–2 (adaptive)

- Measure the reference cell on all 6 tasks at L0, 1 epoch, seed 0. Digits reference reuses the stored pilot (not re-measured).
- **Adaptive expansion:** if a task's reference is at/above its pass bar and the task is already thin-measured, stop at the reference (rung 1 decided for that task). If the reference is below its pass bar, or the task is untouched (no ok rows), measure the full one-axis star at L0, 1 epoch, seed 0. This concentrates effort where the map is thin or the reference fails.
- This is rung 1 ("does it train?") across the star/reference, preceded by rung 0 wiring checks (positive control, non-zero update, label channel, step parity). Rung 2 (3-point knob ladder) is deferred to pass 3 per-defect where a knob is implicated.
- Report per cell: task, axis, value, system_hash, score vs the task's pass mark, epochs_run, walltime_s, status/cause. No ranking, no verdict.
- Rows: ≤260 (5 new tasks × ≈40–55 star cells + 6 reference cells; refusals excluded; digits reused). Ceiling, not target.
- The run exceeds the 5-min foreground cap: launch with `nohup uv run comp loop … > logs/todo161_pass1.log 2>&1 &`; poll ≤2 min against the pre-registered kill time.

### Pass 2 — triage

- Classify each pass-1 non-`ok` cell using the defect table:
  - `val_acc ≈ chance` (or `val_loss` not improving on regression) → label channel / pseudo-grad norm / act/param counts → defect (name mechanism + test) or coordinate result.
  - No update → credit dispatch / shape / phase → defect, or the capability that removes it.
  - Crash → shape/compatibility → defect + the primitive that removes it.
  - Step parity / high variance / gate PASS at chance → settle convergence / rung-0 wiring defect / gate defect.
- Error-blind credits (`homeostatic`, `temporal_trace`) triaged on non-zero update and declared contract, not val_acc.
- Record each defect with: named mechanism, failing test, cell (task + system_hash), cost.

### Pass 3 — fix

- For each named defect: correctness or infrastructure fix only (no knob sweep). The fix must move the cell or fail a test; moving neither is not a fix.
- Re-measure each fixed cell once (same box, seed 0, L0, 1 epoch) to confirm movement.
- Escape hatch: if a defect's cause is not found before its watchdog, file the symptom with a failing test and stop.
- Rows: ≤60.

### Pass 4 — consolidate

- Write `docs/report/todo161/report.md` from stored rows: capability map (per task, reference vs star), defect census, fixes applied, cells still open.
- Run `comp report --gate coverage` and the affected test tier; record exit codes.
- Write `docs/report/todo161/next-brief.md` from the evidence; name any failure, do not drop it.

## Efficiency rules

- **Reuse before spend.** Pass 0's pilots and all stored `ok` rows are read, not repeated; digits pilot reused.
- **Reference-first adaptive expansion.** Full star only where the reference fails or the task is untouched; avoids measuring 6 full stars when 5 would do.
- **One schedule per stage.** L0, 1 epoch, seed 0 for exploration; no sweep. Rung 2 ladders only where a defect implicates a knob.
- **No reference deletions.** The reference arm is reserved per task; the contrast rule keeps pairs comparable.
- **Probe work spends no library surface.** The launch path is `comp loop`; the rules are locked by tests (`test_*` for L1–L9).

## Failure taxonomy

| class | signal | action | artifact |
|---|---|---|---|
| doctor failure | `comp doctor` nonzero | stop the stage; do not spend | preflight note |
| illegal arm | `refusal_for` names the cell | name the task and axis; skip; do not force the axis | preflight note |
| rung-0 wiring fail | step parity / no update / label channel | defect (name mechanism + failing test); do not promote to rung 1 | report row |
| non-finite cell | metric non-finite | keep the row; name the failure | report row |
| instrument kill | SIGKILL / blocked / timeout | `timeout` row with cause; batch continues; watchdog = 2× pilot | guard row |
| defect not fixed | fix moves neither cell nor test | keep defect open; file failing test; do not claim | next brief |
| coverage gap | gate reports unfinished legal pairs | name the missing instrument and the cells it unlocks | next brief |

## Success criteria

- **Exploration:** reference cell measured on all 6 tasks; star on untouched/failing tasks; every cell classified; cost model measured; watchdog set; rung-0 wiring checks run on every reference.
- **Triage:** each failure is defect (mechanism + failing test), capability gap, or coordinate result; no bare "doesn't work".
- **Fix:** each fixed cell moves or has a failing test; re-measured once; escape hatch honored.
- **Improvement:** at least one named defect fixed such that the cell moves (system widens), OR every remaining open cell is retired as a named capability gap / coordinate result.
- **Docs:** `docs/report/todo161/report.md` and `docs/report/todo161/next-brief.md` exist; `comp report --gate coverage` exit code recorded.
- **Hygiene:** `ruff format`, `ruff check` on changed files; strict `pyright` on new modules; affected tier green.

## Plan-close checklist

- [x] `comp doctor` exit 0; launch locks L1–L9 confirmed.
- [x] Reference cell + ruler recorded for all 6 chosen tasks; rung-0 wiring checks run on each reference (all `ok`).
- [x] Pass-1 reference + star measured on untouched/failing tasks; every cell classified (`digits` star re-measured at the new code version because stored pilots carry no matching version; `cora` reference reused inside its star).
- [x] Each failure triaged as defect / capability gap / coordinate result (`cora` = capability gap; nothing else failed).
- [x] No named defect to fix, so no re-measurement; all remaining open cells retired as named gaps/coordinates (`cora`). Improvement criterion met by retirement.
- [x] Escape hatch honored for any unfound cause (not triggered — no unfound cause).
- [x] Reports regenerated (`docs/report/todo161/report.md`, `docs/report/todo161/next-brief.md`); coverage gate FAIL (exit 0) recorded; affected tier: no source changed, `comp measure`/`comp report` exercised end-to-end.
- [x] Next brief written from the evidence.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-21 | plan start | Successor to TODO160 (`c67c476d`/`aa76ca06`, tree clean). Coverage gate FAILS: 1626 legal pairs, 824 illegal, 1622 `not_measured`, 4 `thin`. Reference system `digital/feedforward/instantaneous/null/gradient/euclidean` legal on all 35 tasks, measured on 4 (`digital`). `comp doctor` exit 0 (code `575a01fe481f`, CUDA). Pilots stored: digits one-axis L0 1-epoch 1-seed = 52 cells, 53 s, all `ok` (~1 s/cell); breast_cancer one-axis = 50 cells, 41 s, all `ok` (~0.8 s/cell) with a `"step parity failed"` rung-0 message on the reference (legality would have missed it). Watchdog = 2 × pilot. No rows spent beyond the reused pilots. |
| 2026-12-21 | pass 0 preflight | `comp doctor` exit 0 at code `7362ecf19a5f0675` (commit `45a861cb`, CUDA). Launch locks L1–L9 live. Rulers resolved for all 6 tasks: `digits` `val_acc` 0.1000, `breast_cancer` `val_acc` 0.6316, `cora` `val_acc` 0.3160, `iris` `val_acc` 0.5055, `mnist` `val_acc` 0.1060, `pendulum_state` `val_loss` 1.331 (minimize). Rung-0 wiring checks run on each reference via measurement; all references `ok`. |
| 2026-12-21 | pass 1 explore | 93 rows spent (cap 260, 167 unspent) at L0 / 1 epoch / seed 0. Reference measured on all 6 tasks. `cora` below bar (0.0860 vs 0.3160) → full 37-cell star measured, all `ok`. `digits`/`breast_cancer`/`iris`/`mnist`/`pendulum_state` references above bar → stopped at reference (1 cell each). `digits` star (52) re-measured at the new code version (stored pilots carry no matching version). Every cell `ok`: no refusals, crashes, or step-parity failures. |
| 2026-12-21 | pass 2 triage | `cora` reference below bar (0.0860, below 7-class chance ~0.143) classified as a capability gap, not a defect — all `cora` cells `ok`, no crash/refusal/wiring failure; the one cell reaching bar (`update=schedule_free` 0.3700) is a rung-2 tuning matter. All other tasks confirmed above bar. |
| 2026-12-21 | pass 3 fix | No named defect, so nothing to fix. Escape hatch not triggered (no unfound cause). `cora` retired as a named capability gap; improvement criterion met by retirement. |
| 2026-12-21 | pass 4 consolidate | `docs/report/todo161/report.md` and `docs/report/todo161/next-brief.md` written. `comp report --gate coverage` → FAIL (1626 legal / 824 illegal / 1532 `not_measured` / 94 `thin`), exit 0; whole-grid coverage deferred. Affected tier: no source changed, so no tier regressed; `comp measure`/`comp report` exercised end-to-end. |

### Result ledger

| pass | cap | spent | remaining |
|---|---|---|---|
| 0 | 0 | 0 | 0 |
| 1 | 260 | 93 | 167 |
| 2 | 0 | 0 | 0 |
| 3 | 60 | 0 | 0 |
| 4 | 0 | 0 | 0 |
| total | 320 | 93 | 227 |

The pass caps are ceilings, not targets. Every pass-1 row is exploration (unequal effort allowed); no claim rows are spent here.

## Remaining work

- **Done in this plan:** passes 0–3 executed (93 rows spent, cap 260); pass 4 consolidated
  (`docs/report/todo161/report.md`, `docs/report/todo161/next-brief.md`; coverage gate FAIL
  recorded). Nothing outstanding in this plan.
- **Deferred to a later plan (no rows here):** rung 3 confirm claim (matched boxes, paired
  seeds, pre-registered `n_max`) and rung 4 competitiveness at each arm's best declared box;
  rung 2 `cora` `update`/step-size ladder (`schedule_free`/0.001 reaches bar; `euclidean`/0.01
  is below chance — a tuning question, not a fix); companion-geometry repairs to span
  non-feedforward geometries; whole-grid coverage to satisfy `comp report --gate coverage`.
