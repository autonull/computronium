# TODO152 — where does the spike-inversion cell peak inside the declared domain?

## Why

`TODO151.md` closed the rung-2 viability question for
`feedforward + spike_integration + target_inversion`: the 3-point ladder
read 0.086111 / 0.102778 / 0.219444 at `credit.feedback_scale`
0.001 / 0.01 / 0.1, and the best point 0.1 confirmed on seed 1 at
0.144444, above the 0.100 floor. The best point was the ladder's upper
edge, so the peak was not named. The declared domain for `feedback_scale`
runs from 0.001 to 10.0 on a log scale; this round extends the ladder
upward to find the best declared point without naming an optimum.

**Decision.** Is the cell's best declared point at the domain ceiling
`credit.feedback_scale=10`? Run a 3-point wider ladder (0.1 / 1.0 / 10.0)
at the same box, one seed each, then one confirmation seed at the best
point. A best point confirmed above the 0.100 floor is a provisional
coordinate; the reference is read at the same box. Stop when the wide
ladder and confirmation are measured. Error control: screening (rung 2).

**Status: closed 2026-12-16.** Successor to `TODO151.md`.

## Design decisions (binding for this plan)

- **The wider ladder is 0.1 / 1.0 / 10.0.** It extends TODO151's best
  point upward by ×10 twice to the declared domain ceiling 10.0. The 0.1
  point repeats under the current code to tie the two ladders together.
- **The box is held fixed.** Digits, L1, 4 epochs, seed 0, CPU, reference
  backend; `geometry.hidden_dim=64`, `geometry.num_layers=2`,
  `update.step_size=0.01`. Every point names the three params explicitly
  so each has its own cell key.
- **The knob is a multiplier on the credit's pseudo-gradient.** At the
  best point 10.0 the effective step is `feedback_scale * update.step_size
  = 0.1`, while the reference cell uses 0.01. The ladder is a knob
  coordinate at a fixed declared step, not a matched-effective-step
  comparison; a claim against the reference would have to match or declare
  that box.
- **The best declared point is the domain ceiling.** The declared domain
  ends at 10.0, so the widest point names the best declared point and
  not a peak beyond the domain. A claim or a wider domain is a separate
  decision.
- **The floor is the task's own primary bar.** `digits` reports `val_acc`
  with bar 0.100; every point is read against that floor.
- **Screening carries no claim.** Rung 2 confirms only that the cell is
  viable at its best declared point. A rung-3 claim needs paired seeds,
  a pre-registered margin and fixed-n (at least the five-seed floor) or a
  confidence sequence.

## Findings

| # | item | measured | triage |
|---|---|---|---|
| 1 | wide ladder (seed 0) | batch `todo152-spike-wide-ladder` (L1, 4 epochs, seed 0, CPU, reference, code `9c327f43d193`, 4 ok rows): reference 0.802778 (0.35 s); `credit.feedback_scale` 0.1 → 0.219444 (2.92 s, repeats TODO151), 1.0 → 0.788889 (2.95 s), 10.0 → 0.816667 (2.95 s) | the best of the three declared points is the domain ceiling 10.0; 0.1 repeats exactly under the current code |
| 2 | confirmation seed | batch `todo152-spike-wide-confirm` (same box, code `9c327f43d193`, 4 ok rows): best point 10.0 seed 0 0.816667 (3.03 s), seed 1 0.694444 (2.95 s); reference seed 0 0.802778 / seed 1 0.741667 | both seeds above floor 0.100: **provisional coordinate** at 10.0 (rung 2, screening), not a claim |
| 3 | triage | best point 10.0 is the declared domain ceiling; at 4 epochs it is at reference level on both seeds (0.8167 vs 0.8028; 0.6944 vs 0.7417); effective step 0.1 vs reference 0.01 | no peak inside the domain; no matched-box comparison; no defect named |
| 4 | probe | `scripts/probes/todo152_wide_feedback_ladder.py` exits 0 (best `feedback_scale=10`, floor 0.100, `above_floor=True`); log `logs/todo152_wide_feedback_ladder.log` | reads both batches and checks two seeds at the best point |
| 5 | live legal census | `todo148_live_legal_census.py` reads 1,077 clusters = 758 expected, 311 resolved, **8 live** (illegal 3, instrument 1, numerical 1, timeout 3); log `logs/todo152_live_legal_census.log` | TODO148's 10 live clusters are now 8: 3 validate-only PC-ALM boxes, 1 numerical `lazy + temporal_trace`, 1 instrument kill, 3 timeouts |

## Measured ladders (digits, L1, 4 epochs, CPU, reference backend)

| `credit.feedback_scale` | seed 0 val_acc | seed 1 val_acc | walltime s |
|---|---|---|---|
| 0.001 | 0.086111 | — | 2.89 |
| 0.01 | 0.102778 | — | 2.90 |
| 0.1 | 0.219444 | 0.144444 | 2.92 |
| 1.0 | 0.788889 | — | 2.95 |
| 10.0 | 0.816667 | 0.694444 | 2.95 / 2.95 |
| reference (`instantaneous + gradient`) | 0.802778 | 0.741667 | 0.35 / 0.29 |

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-16 | wide ladder | batch `todo152-spike-wide-ladder` (L1, 4 epochs, seed 0, CPU, reference, code `9c327f43d193`): 4 ok rows = reference 0.802778 + 0.1 0.219444 + 1.0 0.788889 + 10.0 0.816667; log `logs/todo152_spike_wide_ladder.log`. |
| 2026-12-16 | confirmation seed | batch `todo152-spike-wide-confirm`: 4 ok rows; best point 10.0 seed 0 / seed 1 = 0.816667 / 0.694444; reference 0.802778 / 0.741667; log `logs/todo152_spike_wide_confirm.log`. |
| 2026-12-16 | verdict + census + quality | Probe `todo152_wide_feedback_ladder.py` exits 0: best `feedback_scale=10`, floor 0.100, `above_floor=True`; log `logs/todo152_wide_feedback_ladder.log`. Live legal census is 8 clusters (3 illegal PC-ALM boxes, 1 numerical `lazy + temporal_trace`, 1 instrument, 3 timeouts); log `logs/todo152_live_legal_census.log`. `ruff format`, `ruff check`, `pyright` clean on the changed file. |

## Remaining work

None for TODO152's decision: the best declared point is the domain
ceiling 10.0, and it clears the 0.100 floor on two seeds. The cell is a
provisional coordinate at the reference's 4-epoch L1 level, not a claim.
The next round reads first:

- **Rung-3 claim or matched box if wanted.** A claim against the reference
  needs paired seeds (at least five), a pre-registered margin and a matched
  effective step (the 10.0 point has effective step 0.1 against the
  reference's 0.01). A peak search would need a declared domain above
  10.0 or a finer upper grid (e.g. 3.16 / 10.0); the current domain
  boundary is a box, not a peak.
- **The 8 live legal failure clusters.** 3 validate-only PC-ALM boxes
  (duplicate dual beta; `pc_alm` settle ceiling at/above 0.2) are legality
  declaration gaps (TODO128 R3's remaining decision); 1 numerical
  `digits` `lazy + temporal_trace` cell has non-finite losses; 1 old
  `instrument` kill of `pc_alm + thermodynamic_contrast` is superseded by
  the timeout repeat; 3 timeouts remain (`pc_alm + thermodynamic_contrast`
  on digits; ternary causal-transformer `zeroth_order + bayesian_online`
  on mnist and split_mnist).
- **Capability gap: a settle-aware estimator** remains from TODO150. The
  estimator family still has no O(1)-memory unbiased gradient for a
  settling dynamics.
- **Coverage of diffusion accuracy was read in TODO153.** The declared
  composition `recurrent + diffusion + target_inversion` is error-aware
  and reads the diffusion settle; its recurrent self-connection was a
  silent zero-gradient defect (fixed with a failing test), and after the
  fix the cell stays at chance on three seeds and the lower knob
  (train_acc ~chance, loss not falling). It is a capability gap, not an
  accuracy row.
- **The eight companion cells stay outside the one-axis coverage gate**
  from TODO149; a later round may add companion-repaired entries to that
  catalogue.
