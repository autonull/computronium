# TODO151 — is feedforward + spike_integration + target_inversion viable?

## Why

`TODO149.md` measured the companion cell
`feedforward + spike_integration + target_inversion` at chance after one
epoch (0.078). `TODO150.md` then showed its credit reads the settle: the
pseudo-gradients move with `spike_integration` (max abs difference
0.0028904308565 vs `instantaneous`), so the cell is not a defect in the
credit. The remaining question is the rung-2 one: does the cell clear its
task floor across its primary knob, or is the at-chance row a defect or a
capability gap?

**Decision.** Run the rung-2 ladder for `feedforward + spike_integration +
target_inversion` on digits: three points on its primary knob
`credit.feedback_scale` (0.001 / 0.01 / 0.1) at 1 seed each, then one
confirmation seed at the best point. A best point above the task floor
0.100 is a provisional coordinate; all points at or below it would be a
defect or capability gap. Stop when the ladder and confirmation are
measured. Error control: screening (rung 2).

**Status: closed 2026-12-16.** Successor to `TODO150.md`.

## Design decisions (binding for this plan)

- **The primary knob is `credit.feedback_scale`.** It is the one knob
  `TargetInversionCredit.reads` declares on the default transpose box
  (`learned_feedback=False`); the measured S9e probe showed the
  pseudo-gradient norm moves ×10 with it. `beta` is phase selection only,
  not the knob.
- **The 3-point ladder is 0.001 / 0.01 / 0.1.** It is ×10 around the
  default 0.01, matches the TODO114 transpose ladder on mnist, and the
  rung-1 cell's default box read 0.078 after one epoch. All points use the
  default box `geometry.hidden_dim=64`, `geometry.num_layers=2`,
  `update.step_size=0.01`; the 0.01 point is explicit so each point has
  its own cell key.
- **The ladder is L1, 4 epochs, seed 0.** The prior L1 4-epoch row at the
  default 0.01 read 0.1306, above the floor; the rung-2 question is
  viability at a measured training length, not one-epoch chance.
- **The floor is the task's own primary bar.** `digits` reports `val_acc`
  with bar 0.100; every point is read against that bar, not against the
  reference cell.
- **A best point above the floor is a provisional coordinate, not a
  claim.** Rung 2 is screening; no margin is pre-registered and no
  claim-grade seed count is spent. The best point at the upper edge of
  the ladder names the best of the three points, not an optimum.
- **The reference is the same-batch control.** `comp measure` inserts the
  task's reference system at the same box; it shows the cell is still far
  below the reference, so the coordinate supports no competitiveness
  statement.

## Findings

| # | item | measured | triage |
|---|---|---|---|
| 1 | ladder (seed 0) | batch `todo151-spike-ladder` (L1, 4 epochs, seed 0, CPU, reference, code `d6714712de81`, 4 ok rows): reference `feedforward + instantaneous + gradient` 0.802778 (0.36 s); `credit.feedback_scale` 0.001 → 0.086111 (2.89 s), 0.01 → 0.102778 (2.90 s), 0.1 → 0.219444 (2.91 s) | the knob reaches the cell; the best of the three points is 0.1 |
| 2 | confirmation seed | batch `todo151-spike-confirm` (same box, code `d6714712de81`, 4 ok rows): best point 0.1 seed 0 0.219444 (2.92 s), seed 1 0.144444 (2.93 s); reference seed 0 0.802778 / seed 1 0.741667 | both seeds above floor 0.100: **provisional coordinate** (rung 2, screening), not a claim |
| 3 | probe | `scripts/probes/todo151_spike_inversion_ladder.py` exits 0; log `logs/todo151_spike_inversion_ladder.log` | reads both batches, best `feedback_scale=0.1`, floor 0.100, `above_floor=True` |
| 4 | triage | at 4 epochs the best point is far below the reference (0.219 vs 0.803 on seed 0; 0.144 vs 0.742 on seed 1); the best point is the upper edge of the ladder | coordinate at the best measured point; no peak named, no defect named, no capability gap claimed |

## Measured ladder (digits, L1, 4 epochs, CPU, reference backend)

| `credit.feedback_scale` | seed 0 val_acc | walltime s | seed 1 val_acc | walltime s |
|---|---|---|---|---|
| 0.001 | 0.086111 | 2.89 | — | — |
| 0.01 | 0.102778 | 2.90 | — | — |
| 0.1 | 0.219444 | 2.91 | 0.144444 | 2.93 |
| reference (`instantaneous + gradient`) | 0.802778 | 0.36 | 0.741667 | 0.29 |

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-16 | rung-2 ladder | batch `todo151-spike-ladder` (L1, 4 epochs, seed 0, CPU, reference, code `d6714712de81`): 4 ok rows = reference 0.802778 + 3 points 0.086111 / 0.102778 / 0.219444; log `logs/todo151_spike_ladder.log`. |
| 2026-12-16 | confirmation seed | batch `todo151-spike-confirm`: 4 ok rows; best point 0.1 seed 0 / seed 1 = 0.219444 / 0.144444; reference 0.802778 / 0.741667; log `logs/todo151_spike_confirm.log`. |
| 2026-12-16 | verdict + quality | Probe `todo151_spike_inversion_ladder.py` exits 0: best `feedback_scale=0.1`, floor 0.100, `above_floor=True`; log `logs/todo151_spike_inversion_ladder.log`. `ruff format`, `ruff check`, `pyright` clean on the changed file. |

## Remaining work

None for TODO151's decision: the best ladder point is above the floor on
two seeds, so the cell is a provisional coordinate, not a claim. The next
round reads first:

- **Rung 3 or wider ladder if wanted.** The wider ladder was read in
  TODO152 (0.1 / 1.0 / 10.0): the best declared point is the domain
  ceiling 10.0 at 0.816667 / 0.694444 on seeds 0 / 1 (reference 0.802778 /
  0.741667), so no peak inside the declared domain is named. The 10.0 point
  has effective step 0.1 against the reference's 0.01; a rung-3 claim needs
  paired seeds, a pre-registered margin and a matched box, a separate
  decision. The current row is a coordinate, not a competitiveness result.
- **Capability gap: a settle-aware estimator** remains from TODO150. The
  estimator family still has no O(1)-memory unbiased gradient for a
  settling dynamics.
- **Coverage of diffusion accuracy** remains from TODO150: `homeostatic`
  is error-blind, so its row cannot support an accuracy claim.
- **The live legal failure clusters from TODO148 are now 8** (census in
  TODO152): 3 `illegal` `digits` `pc_alm` parameter boxes (`TODO128`
  R3), 1 `numerical` `digits` `lazy + temporal_trace` cell, 1 old
  `instrument` kill and 3 `timeout` clusters.
- **The eight companion cells stay outside the one-axis coverage gate**
  from TODO149; a later round may add companion-repaired entries to that
  catalogue.
