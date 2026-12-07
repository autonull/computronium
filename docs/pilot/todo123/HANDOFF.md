# Fresh-session handoff — TODO123

Everything a fresh session needs to begin. Read `TODO123.md` first (it
starts with the report), then this, then the report itself.

## Repo state
- `main` at `e2a6c764` (the methodology fix: a low cell is a defect probe,
  not a refused claim). The plan is `TODO123.md`; the pilot's run contract
  is `docs/pilot/todo123/RUNBOOK.md`; the report is
  `docs/pilot/todo123/report.html` + `RESULTS.md`.
- One pre-existing untracked file: `experiments/loop/defect_constraints.json`.
  It is not the plan's.
- The experiment is **running now**: `todo123_campaign.py --hours 8
  --chunk-min 40 --workers 3 --threads 3`, PID **2375167** (supervisor) and
  PID **2407868** (the current chunk). Stop by hand: `kill 2375167` (the
  chunk follows). State: `results/todo123/run8h2/supervisor.json` and
  `results/todo123/run8h2/state/checkpoint.json`.
- The last supervisor state: 4 chunks, **13 min spent / 480**, failures 0,
  cycles 2–5 complete, 0/1 skipped (salvage), cycle 6 in progress. The
  first campaign (`run8h`) is archived: its cycle 1 was poisoned by the
  3-worker resume.

## The methodology correction (binding)
- **"Refused" is a box statement only** (infeasible at this geometry, over
  budget, or an ineligible registration). It is never a verdict on a claim,
  a mechanism, or a low cell. The report no longer says the confirmation
  "refused" the claim.
- **The L0 → L1 drop is a low cell → a defect probe first.** `local_contrastive`
  went **+0.1990 [+0.1157, +0.2958]** (L0 claim) → **+0.0578 [+0.0036,
  +0.1124]** (L1 coordinate, pre-registered). The verdict is a coordinate
  result; the **drop** is the defect probe.
- **The defect probe's test**: the same primitive at **L0 with three epochs**
  and the **L1 path at one epoch**. If the effect drops at L0/3, the epochs
  are the box and the L1 coordinate stands. If it does not, the L1 path
  (the fidelity path, not the epochs) is the defect.
- **The instrument**: `sec_claims` has `--fidelity {L0,L1,L2}` but no
  `--epochs`. Add `--epochs` to the claim CLI (a one-line override on the
  schedule) and its lock; the probe needs L0/3 and L1/1.

## The results (measured)
| what | the numbers | verdict |
|---|---|---|
| the claim | `random_projections` L1 **+0.6656 [+0.6316, +0.6961]**, L2 **+0.6629 [+0.6247, +0.6939]** | claim at both fidelities |
| the low cell | `local_contrastive` **+0.1990** → **+0.0578** | coordinate; **defect probe** |
| the frontier | `target_inversion + role_split` **0.850** vs gradient **0.739** on digits, +11.1 points, 49,642 vs 49,865 params | coordinate; the L2 claim is next |
| the ledger | audit **GREEN**, 5 recorded claims replay; CEEC **B-000014**, 14 beliefs / 38 evidence / 26 artifacts; 8/10 interval calibrations | the L2 claim is promoted |
| the loop | the pilot 3 cycles / 80 cells; the fresh run cycles 2–5 (about 80 more), 0/1 salvaged | the search |
| the baseline | `language_adam_mlp` on char_ngram: val_ppl 6.52, val_acc 0.418, 5.1 s | the language ruler |

## The defects
Fixed: the L1 claim box declared `n_seeds=2` (the achieved-seed export,
X12); the claim's gate stamp (X13); `record.task` → `record.schedule.task_id`
(X14); the char_ngram baseline (X15); the poisoned-cycle salvage (X6/R6);
the failed short chunk is a defect, not budget.
Open:
1. **The L1 drop** — the defect probe above (the first turn).
2. **The 3-worker exploit/resume crash** — exit 1 in ~30 s, no traceback;
   1 worker works. It killed the first campaign's cycle 1; the salvage skips
   it. The cause is not found.
3. **The `delayed_cue` crash** — cycle 3 of the first pilot stopped the
   loop; it is excluded from the task schedule.
4. **The CEEC export's package ledger** — the loop's export writes
   `packages/ceec-core/ceec/ceec.sqlite3` (0 rows), not the repo's
   `ceec/ceec.sqlite3` (14 beliefs). The claim probe writes the repo
   ledger; the loop's export is still wrong.
5. **The calibration report** — `ceec calibration-report` returns 0 because
   the ledger's predictions are intervals, not points (`mean_brier: null`).
   The 10 interval records are 8/10 supported; the report should read them.
6. **The `breast_cancer`/`wine` baselines** — the preflight warns; the loop
   records `baseline=no`. A finding, not a stop.

## The report (first turn)
- `uv run python scripts/probes/todo123_report.py` — it reads the live store,
  or the last `results/todo123/report.json` when a chunk holds the store's
  write lock; the footer names the snapshot.
- Review `results/todo123/report.html` (published:
  `docs/pilot/todo123/report.html`) and `RESULTS.md`: the three hero numbers,
  the five claims, the two figures, the ledger (B-000014), the defects,
  "what next".
- Iterate on the procedure: the sections, the figures, the numbers, the
  language. Only `todo123_report.py` changes; every number is read from an
  artifact.

## The run contract
```
uv run python scripts/probes/todo123_campaign.py --preflight
uv run python scripts/probes/todo123_campaign.py --hours X --chunk-min 40 \
    --workers 3 --threads 3 --state-dir results/todo123/<new>/state
kill <supervisor>        # stop by hand; the chunk follows; the state stays
```
- The budget is the **completed chunks**; a restart resumes; three short
  failures stop; a poisoned cycle is skipped and named. The preflight is the
  hard gate. Run in the background (a call is capped at 600 s).

## The traps
- Do **not** call a low cell "refused", "did not survive", or an algorithm
  verdict. It is a coordinate or a **defect probe**.
- Do **not** treat a snapshot report as live: the footer says so when the
  store is held.
- Do **not** re-baseline the prices or the locks. The measured prices:
  L0 claim 67–235 s; L1 claim 149–301 s; L2 claim 441–469 s.
- Do **not** add a command for the probe; `--epochs` is a one-line option
  on the claim CLI, and the probe is a run, not a new surface.
- Do **not** delete the state: the checkpoint is the resume.

## The first turns (in order)
1. Check the supervisor (`ps`, the state, the logs); stop it by hand when
   ready; let the store's lock release.
2. Re-render the report on the released store; review it; iterate.
3. Add `--epochs` to the claim CLI; run the L1-drop defect probe (L0/3,
   L1/1); triage the result: the epochs are the box, or the L1 path is the
   defect.
4. Claim the frontier at L2; wire the loop's export to the repo ledger.
5. Resume the loop from cycle 6; run the full eight hours in chunks.
