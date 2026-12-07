# Fresh-session handoff — TODO123

Everything a fresh session needs to begin. Read `TODO123.md` first (it
starts with the report and the progress), then this, then the report itself.

## Repo state
- `main` at the north-star turn (2026-12-07): the methodology north star,
  the power gate, the atlas schedule, the exploratory surface, and the
  `geometry.hidden_dim` defect fix. The plan is `TODO123.md`; the pilot's run
  contract is `docs/pilot/todo123/RUNBOOK.md`; the report is
  `docs/pilot/todo123/report.html` + `RESULTS.md`.
- The experiment is **stopped** (`run8h2`: 5 chunks, 56 min of 480, cycles
  2–6, 1 skipped). The first campaign (`run8h`) stays archived.
- A breadth run is **running now**: `todo123_loop.py --atlas
  results/coverage/atlas.json --limit 10 --hours 4 --cycles 12 --workers 3`
  (PID 3056738, `results/todo123/breadth2/`). Stop by hand: `kill 3056738`;
  the state dir is the resume. The first breadth run (`breadth/`) died on a
  `Domain(8, 8)` crash in `dvs_gestures`; that is fixed.
- One pre-existing untracked file: `experiments/loop/defect_constraints.json`.
  It is not the plan's.

## The north star (binding, `AGENTS.experimenting.md` §Stance)
A failure is a **defect or a hyperparameter, never a verdict**, until the box
is clean (implemented, ran, box matches, audit replays) and the design could
have seen the margin (`PairedComparison.mde <= margin`). Then a null is a
`negative`, and the report names it. Breadth is a gate, not the goal: the
claim path must span tasks (A3) and axes, and the schedule comes from the
atlas, not a hand-kept tuple.

## The results (measured)
| what | the numbers | verdict |
|---|---|---|
| the claim | `random_projections` L1 **+0.6656 [+0.6316, +0.6961]**, L2 **+0.6629 [+0.6247, +0.6939]** | claim at both fidelities |
| the low cell | `local_contrastive` **+0.1990** → **+0.0578** | coordinate; defect probe open |
| the power | MDE from the claims' own intervals at 5 seeds: **0.033 / 0.087 / 0.111** against a 0.010 margin | the design resolves 3–11 pp; a null is unattributed |
| the loop | 880 cells, **226 boxes, 29 seeds**, 596 PASS | no two boxes share a seed → no paired contrast |
| the surface | 19 unpaired (Welch) contrasts, n=1–2 per value | exploratory; names rows, decides nothing |
| the frontier | `target_inversion + muon` 1.000 on xor, 27,549 params | coordinate; the L2 claim is next |
| the ledger | audit **GREEN**; CEEC **B-000014**, 14/38/26; 8/10 interval calibrations | the L2 claim is promoted |
| the baseline | `language_adam_mlp` on char_ngram: val_ppl 6.52, val_acc 0.418, 5.1 s | the language ruler |

## The defects
Fixed: the L1 claim box (`n_seeds=2` → the achieved-seed export); the claim's
gate stamp; `record.schedule.task_id`; the char_ngram baseline; the poisoned
cycle salvage; a failed short chunk (a defect, not budget); the `--epochs`
override (L0/3, L1/1); `Domain(8, 8)` (`geometry.hidden_dim` below the floor
is not narrowed).
Open:
1. **The promotion bridge** — `claim_candidates` reads only `map.json`
   ladders; a promoted loop row never becomes a claim. Highest value.
2. **The paired design** — the loop's seeds are master-derived, so no two
   boxes share one. A fixed seed set per box (0..n-1) gives paired cells.
3. **The CEEC export's package ledger** — the loop writes
   `packages/ceec-core/ceec/ceec.sqlite3`, not the repo ledger.
4. **The calibration report** — intervals, not points (`mean_brier: null`).
5. **The `delayed_cue` crash** and the **3-worker exploit/resume crash**.
6. **The `breast_cancer`/`wine` baselines** — a finding, not a stop.

## The report (first turn)
- `uv run python scripts/probes/todo123_report.py` — reads the live store, or
  the last `results/todo123/report.json` when a chunk holds the write lock.
- Review `results/todo123/report.html` (published:
  `docs/pilot/todo123/report.html`) and `RESULTS.md`.
- Only `todo123_report.py` changes; every number is read from an artifact.

## The run contract
```
uv run python scripts/probes/todo123_campaign.py --preflight
uv run python scripts/probes/todo123_campaign.py --hours X --chunk-min 40 \
    --workers 3 --threads 3 --state-dir results/todo123/<new>/state
kill <supervisor>        # stop by hand; the chunk follows; the state stays
```
- The budget is the **completed chunks**; a restart resumes; three short
  failures stop; a poisoned cycle is skipped and named. Preflight is the gate.

## The traps
- Do **not** call a low cell "refused", "did not survive", or an algorithm
  verdict. It is a coordinate or a defect probe — first the bug hunt, then the
  knob.
- Do **not** treat a snapshot report as live: the footer says so when the store
  is held.
- Do **not** re-baseline the prices, the locks, or the atlas. Measured: L0
  claim 67–235 s; L1 claim 149–301 s; L2 claim 441–469 s.
- Do **not** add a command for the probe; `--epochs` is a one-line option.
- Do **not** delete the state: the checkpoint is the resume.

## The first turns (in order)
1. Check the breadth run (`ps`, the log, the state); stop it by hand when the
   report has what it needs; let the store's lock release.
2. Re-render the report on the released store; review the surface and the
   breadth rows; iterate.
3. Wire the promotion bridge (defect 1); then the fixed seed set (2).
4. Claim the frontier at L2; run the L1-drop defect probe (L0/3, L1/1).
5. Resume the loop from the checkpoint; run the budget in chunks.
