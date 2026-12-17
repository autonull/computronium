# TODO155 — does a longer mean-field diffusion horizon reach every layer at the default step?

## Why

`TODO154.md` made `dynamics.temperature=0` the mean-field estimator and
closed the accuracy question at `dynamics.step_size=0.3`: the
`recurrent + diffusion + thermodynamic_contrast` cell trained above the
0.100 floor and the task reference on seeds 0 / 1 (0.861111 / 0.911111 vs
0.802778 / 0.741667). It left a finite-horizon frontier. At the default
`dynamics.step_size=0.01` the 30-step probe read the first layer's
pseudo-gradient near zero (0.000338 vs 1.475906 at 0.3), and the default
step was not batched. `dynamics.max_steps` is declared with domain
`(1, 200, "int")` and default 30; a horizon ladder at the default step can
say whether the near-zero layer is a finite-horizon box or a defect.

**Decision.** Run `recurrent + diffusion + thermodynamic_contrast` at the
mean-field box (`dynamics.temperature=0`, `credit.beta=0.1`) and the
default `dynamics.step_size=0.01` over `dynamics.max_steps` 30 / 100 / 200:
measure rung 0 (wiring, finite non-zero pseudo-gradients through every
layer, deterministic drift), rung 1 (L0, 1 epoch, seed 0) at the best
horizon, and a confirmation seed at the best L1 point. Name the cell a
defect with a failing test, a provisional coordinate, or a capability gap.
Error control: screening (rungs 0–2).

**Status: closed 2026-12-17.** Successor to `TODO154.md`.

## Design decisions (binding for this plan)

- **The primary knob is `dynamics.max_steps`.** Its domain is
  `(1, 200, "int")` with default 30. It is already declared and
  `DiffusionDynamics` reads it; this round is a finite-horizon box
  measurement, not a new production primitive. The ladder is
  30 / 100 / 200; 200 is the domain ceiling and 30 is the default.
- **The step is the default declared step.** `dynamics.step_size=0.01`
  stays fixed across the ladder and the confirmation; the round does not
  repeat TODO154's 0.3 box. Temperature 0 removes the Langevin noise, so
  the settle is the deterministic mean-field drift.
- **Fixed box.** Digits, L1, 4 epochs, CPU, reference backend;
  `geometry.hidden_dim=64`, `geometry.num_layers=2`,
  `dynamics.temperature=0.0`, `dynamics.step_size=0.01`,
  `credit.beta=0.1`, `update.step_size=0.01`. Rung 1 is the best horizon
  at L0, 1 epoch, seed 0.
- **The horizon costs linearly and does not flag convergence.** The
  settle runs all `max_steps` (`settle_steps_used` 30 / 100 / 200,
  `settle_converged=0.0`); walltime rises 16.73 → 51.11 → 101.62 s for the
  cell against 0.48 s for the reference. The best point is the domain
  ceiling, not an interior peak.
- **The floor is the task's own primary bar.** `digits` reports `val_acc`
  with bar 0.100; the cell's `train_acc` is read beside it.
- **Screening carries no claim.** The cell beats the same-batch reference
  on seeds 0 / 1, but the reference is the task box
  (`feedforward + instantaneous + gradient`) at a different effective
  step and walltime, and no margin was pre-registered. Rung 2 names a
  provisional coordinate, not a claim.

## Findings

| # | item | measured | triage |
|---|---|---|---|
| 1 | rung-0 wiring + horizon boundary | probe `scripts/probes/todo155_diffusion_horizon.py`: declared composition `refusal=None`; seed-7 step 0.01 temperature 0 pseudo-gradient norms at `max_steps` 30 → `0.weight` 0.000369, `2.weight` 0.025751, `4.weight` 0.952386, `recurrent_weight` 0.014074, total 0.952839; 100 → 0.011762, 0.228207, 2.278507, 0.124771, total 2.293333; 200 → 0.071537, 0.678175, 3.165755, 0.376761, total 3.260213 | all weights finite and non-zero; the first-layer norm grows ×194 from 30 to 200, so the longer horizon reaches every layer at the default step |
| 2 | rung 1 (L0, 1 epoch, seed 0) | batch `todo155-diffusion-horizon-rung1` (code `3ea450c2791b`): reference 0.375 val_acc, 0.225470 train_acc, 2.236624 loss, 0.42 s; cell `max_steps=200` 0.400000, 0.257481, 2.234147, 44.46 s | the best horizon already clears the floor 0.100 and the reference at one epoch |
| 3 | horizon ladder (L1, 4 epochs, seed 0) | batch `todo155-diffusion-horizon-ladder` (code `3ea450c2791b`): reference 0.802778 / 0.764092 / 0.901277 (0.48 s); 30 → 0.675000 / 0.679889 / 2.194649 (16.73 s); 100 → 0.794444 / 0.761308 / 2.072491 (51.11 s); 200 → 0.844444 / 0.818372 / 1.960963 (101.62 s) | val_acc and train_acc rise with the horizon; 200 is the best declared point and the domain ceiling; the default 30 clears the floor |
| 4 | confirmation seeds (L1, 4 epochs) | batch `todo155-diffusion-horizon-confirm` (code `3ea450c2791b`): seed 0 reference 0.802778 / 0.764092 / 0.901277 (0.53 s), cell 0.844444 / 0.818372 / 1.960963 (117.47 s); seed 1 reference 0.741667 / 0.601253 / 1.268332 (0.44 s), cell 0.847222 / 0.810021 / 1.927631 (106.67 s) | both seeds above floor 0.100 and above the same-batch reference: **provisional coordinate** at the domain ceiling, not a claim |
| 5 | census + probe + gates | probe exits 0; live legal census 1,077 clusters = 758 expected / 311 resolved / 8 live (3 illegal, 1 instrument, 1 numerical, 3 timeout); `comp report --gate coverage` exits 0; logs `logs/todo155_diffusion_horizon_probe.log`, `logs/todo155_live_legal_census.log`, `logs/todo155_coverage.log` | no new failure clusters; the new rows measured ok and the coverage gate passes |

## Measured rows (digits, CPU, reference backend)

| box | code | max_steps | step_size | temperature | beta | seed | val_acc | train_acc | loss |
|---|---|---|---|---|---|---|---|---|---|
| rung 1 reference | `3ea450c2791b` | — | — | — | — | 0 | 0.375000 | 0.225470 | 2.236624 |
| rung 1 cell | `3ea450c2791b` | 200 | 0.01 | 0.0 | 0.1 | 0 | 0.400000 | 0.257481 | 2.234147 |
| ladder reference | `3ea450c2791b` | — | — | — | — | 0 | 0.802778 | 0.764092 | 0.901277 |
| ladder | `3ea450c2791b` | 30 | 0.01 | 0.0 | 0.1 | 0 | 0.675000 | 0.679889 | 2.194649 |
| ladder | `3ea450c2791b` | 100 | 0.01 | 0.0 | 0.1 | 0 | 0.794444 | 0.761308 | 2.072491 |
| ladder | `3ea450c2791b` | 200 | 0.01 | 0.0 | 0.1 | 0 | 0.844444 | 0.818372 | 1.960963 |
| confirmation reference | `3ea450c2791b` | — | — | — | — | 0 / 1 | 0.802778 / 0.741667 | 0.764092 / 0.601253 | 0.901277 / 1.268332 |
| confirmation cell | `3ea450c2791b` | 200 | 0.01 | 0.0 | 0.1 | 0 / 1 | 0.844444 / 0.847222 | 0.818372 / 0.810021 | 1.960963 / 1.927631 |

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-17 | rung-0 wiring + rung 1 | Probe `todo155_diffusion_horizon.py` exits 0: all learnable weights non-zero and finite at the default step 0.01 over `max_steps` 30 / 100 / 200; first-layer norm 0.000369 → 0.071537. Rung-1 batch `todo155-diffusion-horizon-rung1` (2 ok rows): reference 0.375, cell 0.400000. |
| 2026-12-17 | horizon ladder + confirmation | Batches `todo155-diffusion-horizon-ladder` (4 ok rows) and `todo155-diffusion-horizon-confirm` (4 ok rows): val_acc 0.675000 / 0.794444 / 0.844444 at 30 / 100 / 200; 200 confirms on seed 1 at 0.847222 (reference 0.741667), seed 0 0.844444 (reference 0.802778). |
| 2026-12-17 | triage + quality | Best point is the domain ceiling 200 at the default step; provisional coordinate, not a claim (walltime 101.62 s vs reference 0.48 s, unmatched box, no pre-registered margin). Live legal census remains 8 clusters; probe exit 0; coverage gate exit 0; `ruff format`, `ruff check`, `pyright` clean on the probe. |

## Remaining work

None for TODO155's decision: a longer mean-field horizon reaches every
layer at the default step and trains above the floor and the same-batch
reference on two seeds. The best point is the domain ceiling, so no peak
inside the declared domain is named. The next round reads first:

- **Consent to a rung-3 claim or a matched box.** The cell beats the task
  reference on seeds 0 / 1 (0.844444 / 0.847222 vs 0.802778 / 0.741667),
  but no margin was pre-registered and the reference is the task box
  (`feedforward + instantaneous + gradient`) at effective step 0.01 and
  0.48 s, while the cell runs a 200-step settle at 101.62 s. A claim needs
  a frozen header, paired seeds, a pre-registered margin and a matched
  effective step or walltime; a matched box is a new decision.
- **A horizon beyond 200 or an implicit stationary-mean solve.** The
  `dynamics.max_steps` domain ends at 200 and `settle_converged` stays
  0.0. A longer horizon needs a widened domain; an implicit solve or a
  convergence-stopped settle that reaches the stationary mean without a
  fixed horizon remains the next primitive.
- **Capability gap: a nonzero-temperature diffusion estimator.** The
  temperature ladder collapses at 0.1 / 1.0 (val_acc 0.091667 / 0.097222;
  loss 2.869601 / 5.995824). The mean-field point is the only measured
  working box; an estimator for a stochastic Langevin settle (variance
  reduction over independent samples, a longer horizon or an implicit
  stationary-mean solve) remains the next primitive.
- **The clipped beta plateau.** `credit.beta=0.1` has total pseudo-gradient
  7.170227 against `grad_clip=1.0`; the beta screen lowers accuracy as beta
  rises (0.1 / 0.3 / 0.5 → 0.861111 / 0.850000 / 0.813889), so lower beta
  points are the same clipped update. A ladder on `update.grad_clip` or a
  lower-step update box remains from TODO153.
- **The 8 live legal failure clusters remain** (3 illegal PC-ALM boxes, 1
  numerical `lazy + temporal_trace`, 1 instrument, 3 timeouts), with the
  live legal census at 758 expected / 311 resolved / 8 live.
- **Capability gap: a settle-aware estimator** remains from TODO150. The
  mean-field box is the deterministic limit, not a variance-reduced gradient
  for a settling dynamics with nonzero noise.
- **The eight companion cells stay outside the one-axis coverage gate**
  from TODO149; a later round may add companion-repaired entries to that
  catalogue.
