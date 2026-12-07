# Fresh-session handoff — TODO123

Read `TODO123.md` first (the report and progress), then this, then
`AGENTS.experimenting.md` (the methodology, revised 2026-12-07).

## Repo state
- `main` at `0d1553e1`: the methodology revision, the objectives-registry fix
  (D11), the unmeasured-hypothesis finding, the ruler per task, the GPU-share
  clamp, and the campaign supervisor as a tested library.
- The experiment is **not running**: the 1-hour breadth run finished at 61/60 min
  (9 chunks, 14 cycles, 0 failures). Stop by hand: `kill <supervisor>`.
- Recorded evidence: `results/todo123/hour1/loop.duckdb` (144 cells, 6 tasks,
  27 PASS, digital only), `surface.json`, `docs/pilot/todo123/report.html`.
- One pre-existing untracked file: `experiments/loop/defect_constraints.json`.
  It is not the plan's.

## What the raw data taught (the hour is not a science result)
- **55% of the cells (79/144) timed out before one epoch.** 36 ran; 27 cleared.
- The clock, not the algorithms: `tile` 8/8, `conv` 4/4, `local_adam` 24/28,
  `pepita` 22/28 timed out; `graph` 0/18 and `routing` 0/4 never did.
- One real candidate: `thermodynamic_contrast + ortho_adam/recurrent` **0.972**
  on split-MNIST, 13,122 params, 99 s, no gradient credit — **n=1**.
- Divergence is specific: `forward_tangent + lion` (1.6×10¹⁰), and
  `score_function + schedule_free` (2×10³).
- The surface has **0 contrasts**: no reserved reference arm per task.

## Fixed defects
The objectives registry is seeded on first read (`available: []` was every
objective); an unmeasured hypothesis records `unmeasured`, not a traceback; a
report row carries the task's own ruler and the frontier names it; the GPU share
is one worker's (`3 × 0.4` was an OOM); the campaign supervisor is a library
with nine locks (one owner, an owned child, a new-store preflight, the log beside
the state, the schedule in the state, a poisoned timeout, unbuffered output).

## Open defects (each with its next step)
1. **The reserved reference arm** — the search draws 3 gradient cells in 144, so
   a contrast cannot exist. Reserve one per task at its box; it decides whether
   the surface is measurable at all.
2. **A fixed seed set per box** — 226 boxes over 29 master seeds; pairing is
   impossible. Use `0..n-1` per box.
3. **The promotion bridge** — `claim_candidates` reads `map.json` ladders only;
   a loop cell cannot become a claim.
4. **The cell watchdog** — a `pendulum` cycle ran 7+ min at 99% CPU; the
   deadline is checked between rounds, not inside a cell (`limits.py` has no
   `cell_timeout_s`).
5. The CEEC export's package ledger; the calibration report's intervals;
   `one_hot` LongTensor (9 cells); the checkpoint registry's closed connection;
   `delayed_cue` and the 3-worker crash.

## The first turns (in order)
1. `uv run python scripts/probes/todo123_report.py` (the report reads the live
   store, or the last snapshot when a chunk holds the lock).
2. Replicate the split-MNIST cell: `--only thermodynamic_contrast --fidelity
   L0 --epochs 3`, 3 seeds (~5 min). If it holds, that is the claim.
3. Reserve the reference arm (defect 1) and fix the seed set (defect 2); then the
   surface has contrasts for the first time.
4. Wire the promotion bridge (defect 3); then a loop cell becomes a claim.
5. Add the cell watchdog (defect 4) before the next long run.
