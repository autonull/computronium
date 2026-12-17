# TODO154 — does a mean-field diffusion settle train an error-aware credit?

## Why

`TODO153.md` left the diffusion-accuracy coverage question: `target_inversion`
is error-aware and reads the diffusion settle, but its deterministic transpose
walk sits at chance across seeds and the lower knob. The missing primitive was
a target-propagation or estimator rule that accounts for the diffusion noise
(or a box that refuses the composition). The Langevin settle is a sampler over
the geometry's Hopfield energy; its stationary mean is the zero-temperature
(mean-field) drift, so `dynamics.temperature=0` is an estimator rule for that
mean. The declared space refused `thermodynamic_contrast` beside `diffusion`
(`thermodynamic_contrast_dynamics`), so no measured cell existed.

**Decision.** Run `recurrent + diffusion + thermodynamic_contrast` at the
mean-field box (`dynamics.temperature=0`): measure rung 0 (wiring, deterministic
drift, non-zero pseudo-gradients), the dynamics `step_size` box, the primary-knob
ladder on `dynamics.temperature`, a `credit.beta` screen, and a confirmation
seed at the best point. Name the cell a defect with a failing test, a
provisional coordinate, or a capability gap. Error control: screening (rungs
0–2).

**Status: closed 2026-12-17.** Successor to `TODO153.md`.

## Design decisions (binding for this plan)

- **Temperature zero is the mean-field estimator.** `DiffusionDynamics` adds
  `temperature`; `noise_scale = sqrt(2·step_size·temperature)`. `temperature=0`
  removes the Langevin noise and runs the deterministic drift to its energy
  minimum, the stationary mean the noisy settle samples around. The default
  `1.0` preserves the noisy settle.
- **The primary knob is `dynamics.temperature`.** Its domain is
  `(0.0, 1.0, "linear")` and it is active for diffusion only. The ladder is
  0.0 / 0.1 / 1.0; the mean-field point is the lower boundary and the only
  measured training point.
- **Thermodynamic contrast is legal on diffusion.** `THERMO_CREDIT_DYNAMICS`
  gains `diffusion`; `ThermodynamicContrast` reads the FREE and NUDGED settles,
  and its contrast is the mean-field equilibrium-propagation gradient. The
  `thermodynamic_contrast_dynamics` rule now admits diffusion instead of
  refusing the composition.
- **Fixed box.** Digits, L1, 4 epochs, CPU, reference backend;
  `geometry.hidden_dim=64`, `geometry.num_layers=2`,
  `dynamics.temperature=0.0`, `dynamics.step_size=0.3`,
  `credit.beta=0.1`, `update.step_size=0.01`, update `grad_clip=1.0`.
  Rung 1 is the same cell at L0, 1 epoch.
- **The box selected `dynamics.step_size=0.3`.** The step box
  (0.03 / 0.1 / 0.3, temperature 0, beta 0.1, seed 0) read
  0.780556 / 0.861111 / 0.861111 val_acc; 0.3 had the best train_acc
  (0.896312) and loss (1.730874). At the default 0.01 the finite 30-step
  horizon leaves the first layer's pseudo-gradient near zero (probe:
  0.000338 vs 1.475906 at 0.3).
- **The floor is the task's own primary bar.** `digits` reports `val_acc`
  with bar 0.100; the cell's train_acc must also move with it, not only a
  validation read.
- **Screening carries no claim.** Rung 2 names a provisional coordinate; no
  margin is pre-registered and no claim-grade seeds are spent. The cell beats
  the task reference on seeds 0 and 1, but the reference is the task box
  (`feedforward + instantaneous + gradient`), not a matched recurrent/diffusion
  arm.

## Findings

| # | item | measured | triage |
|---|---|---|---|
| 1 | mean-field primitive + legality lift | `dynamics.temperature` added (0 = deterministic drift, 1 = noisy Langevin); `THERMO_CREDIT_DYNAMICS` now includes `diffusion`; `refusal_for` returns `None` on `recurrent + diffusion + thermodynamic_contrast` | **capability**: the declared space admits an error-aware credit on diffusion |
| 2 | rung-0 wiring | probe `logs/todo154_diffusion_mf_probe.log`: temperature 0, step 0.3 norms `0.weight` 1.475906, `2.weight` 4.103964, `4.weight` 5.031495, `recurrent_weight` 2.659963, total 7.170227; temperature 0 step 0.01 total 0.865401 with first layer 0.000338; temperature 0.1 step 0.3 total 458.254395 | all weights finite and non-zero at the selected box; the default step leaves the first layer near zero |
| 3 | rung 1 (L0, 1 epoch, seed 0) | batch `todo154-diffusion-mf-rung1` (code `18b6fc4b4085`): reference 0.375 val_acc, 0.225470 train_acc, 2.236624 loss; cell 0.583333, 0.324983, 2.178752 | the mean-field cell already clears the floor at one epoch; reference and cell both ok |
| 4 | step box (L1, 4 epochs, seed 0) | batch `todo154-diffusion-mf-step-box` (code `18b6fc4b4085`): reference 0.802778 / 0.764092 / 0.901277; 0.03 → 0.780556 / 0.750870 / 2.085928; 0.1 → 0.861111 / 0.847599 / 1.872256; 0.3 → 0.861111 / 0.896312 / 1.730874 | select `dynamics.step_size=0.3`: tied best val_acc, best train_acc and loss |
| 5 | beta screen (L1, 4 epochs, seed 0) | batch `todo154-diffusion-mf-beta` (code `18b6fc4b4085`): beta 0.1 → 0.861111 / 0.896312 / 1.730874; 0.3 → 0.850000 / 0.867084 / 1.803184; 0.5 → 0.813889 / 0.784273 / 2.002475 | fix `credit.beta=0.1`; the pseudo-gradient total 7.170227 is above `grad_clip=1.0`, so 0.1 is a clipped-box point, not an unclipped peak |
| 6 | temperature ladder (L1, 4 epochs, seed 0) | batch `todo154-diffusion-mf-ladder` (code `18b6fc4b4085`): reference 0.802778 / 0.764092 / 0.901277; temperature 0.0 → 0.861111 / 0.896312 / 1.730874; 0.1 → 0.091667 / 0.090466 / 2.869601; 1.0 → 0.097222 / 0.087683 / 5.995824 | **provisional coordinate**: the mean-field point is above floor and the reference; nonzero temperature collapses to chance and raises loss |
| 7 | confirmation seed | batch `todo154-diffusion-mf-confirm` (code `18b6fc4b4085`): reference seed 0 / 1 → 0.802778 / 0.741667 val_acc, 0.764092 / 0.601253 train_acc, 0.901277 / 1.268332 loss; cell seed 0 / 1 → 0.861111 / 0.911111 val_acc, 0.896312 / 0.885873 train_acc, 1.730874 / 1.703394 loss | both seeds above floor and the same-batch reference; rung 2 screening, not a claim |
| 8 | census + probe + gates | probe `scripts/probes/todo154_diffusion_mean_field.py` exits 0; live legal census 1,077 clusters = 758 expected / 311 resolved / 8 live (3 illegal, 1 instrument, 1 numerical, 3 timeout); `comp report --gate coverage` exits 0; logs `logs/todo154_diffusion_mf_probe.log`, `logs/todo154_live_legal_census.log`, `logs/todo154_coverage.log` | no new failure clusters; the new pair measured ok and the coverage gate passes |

## Measured rows (digits, CPU, reference backend)

| box | code | temperature | step_size | beta | seed | val_acc | train_acc | loss |
|---|---|---|---|---|---|---|---|---|
| reference (L0 1 epoch) | `18b6fc4b4085` | — | — | — | 0 | 0.375000 | 0.225470 | 2.236624 |
| rung 1 (L0 1 epoch) | `18b6fc4b4085` | 0.0 | 0.3 | 0.1 | 0 | 0.583333 | 0.324983 | 2.178752 |
| step box | `18b6fc4b4085` | 0.0 | 0.03 | 0.1 | 0 | 0.780556 | 0.750870 | 2.085928 |
| step box | `18b6fc4b4085` | 0.0 | 0.1 | 0.1 | 0 | 0.861111 | 0.847599 | 1.872256 |
| step box | `18b6fc4b4085` | 0.0 | 0.3 | 0.1 | 0 | 0.861111 | 0.896312 | 1.730874 |
| beta screen | `18b6fc4b4085` | 0.0 | 0.3 | 0.3 | 0 | 0.850000 | 0.867084 | 1.803184 |
| beta screen | `18b6fc4b4085` | 0.0 | 0.3 | 0.5 | 0 | 0.813889 | 0.784273 | 2.002475 |
| temperature ladder | `18b6fc4b4085` | 0.0 | 0.3 | 0.1 | 0 | 0.861111 | 0.896312 | 1.730874 |
| temperature ladder | `18b6fc4b4085` | 0.1 | 0.3 | 0.1 | 0 | 0.091667 | 0.090466 | 2.869601 |
| temperature ladder | `18b6fc4b4085` | 1.0 | 0.3 | 0.1 | 0 | 0.097222 | 0.087683 | 5.995824 |
| confirmation | `18b6fc4b4085` | 0.0 | 0.3 | 0.1 | 1 | 0.911111 | 0.885873 | 1.703394 |
| reference (L1 4 epochs) | `18b6fc4b4085` | — | — | — | 0 / 1 | 0.802778 / 0.741667 | 0.764092 / 0.601253 | 0.901277 / 1.268332 |

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-17 | mean-field primitive + legality | Added `dynamics.temperature` (`0` = deterministic drift) and lifted `THERMO_CREDIT_DYNAMICS` to admit diffusion. `tests/unit/core/test_diffusion_temperature.py` passes; focused legality/config/active-space locks pass (49 passed). |
| 2026-12-17 | rung 0 + rung 1 | Probe `todo154_diffusion_mean_field.py` exits 0 on the declared composition; rung-1 batch `todo154-diffusion-mf-rung1` (2 ok rows). |
| 2026-12-17 | step box + beta screen + temperature ladder + confirmation | Batches `todo154-diffusion-mf-step-box`, `todo154-diffusion-mf-beta`, `todo154-diffusion-mf-ladder`, `todo154-diffusion-mf-confirm` (code `18b6fc4b4085`), all ok rows as tabled. |
| 2026-12-17 | triage + quality | Temperature 0 clears the floor (0.861111 seed 0, 0.911111 seed 1) and the task reference; temperature 0.1 / 1.0 at chance. Live legal census remains 8 clusters; probe exit 0; coverage gate exit 0; `ruff format`, `ruff check`, `pyright` clean on changed production files and probe. |

## Remaining work

None for TODO154's decision: the mean-field diffusion settle trains
thermodynamic contrast above the task floor and the task reference on two
seeds; the cell is a provisional rung-2 coordinate, not a claim. The next
round reads first:

- **Consent to a rung-3 claim or a matched box.** The cell beats the task
  reference on seeds 0 / 1 (0.861111 / 0.911111 vs 0.802778 / 0.741667), but no
  margin is pre-registered and the reference is `feedforward + instantaneous +
  gradient` at the task box, not a matched recurrent/diffusion arm. A claim
  needs a frozen header, paired seeds, a pre-registered margin and a matched
  effective step; a matched box is a new decision.
- **Capability gap: a nonzero-temperature diffusion estimator.** The
  temperature ladder collapses at 0.1 / 1.0 (val_acc 0.091667 / 0.097222; loss
  2.869601 / 5.995824). The mean-field point is the only measured working
  box; an estimator for a stochastic Langevin settle (variance reduction over
  independent samples, a longer horizon or an implicit stationary-mean solve)
  remains the next primitive.
- **The finite-horizon frontier was read in TODO155.** At the default
  `dynamics.step_size=0.01`, temperature 0, beta 0.1, the first-layer probe
  norm grows 0.000369 / 0.011762 / 0.071537 at `dynamics.max_steps`
  30 / 100 / 200; the ladder reads val_acc 0.675000 / 0.794444 / 0.844444.
  The domain ceiling 200 confirms on seeds 0 / 1 at 0.844444 / 0.847222
  (reference 0.802778 / 0.741667): a provisional coordinate at the domain
  ceiling. A horizon beyond 200, an implicit stationary-mean solve or a
  matched box remains a new decision.
- **The clipped beta plateau.** `credit.beta=0.1` has total pseudo-gradient
  7.170227 against `grad_clip=1.0`; the beta screen lowers accuracy as beta
  rises (0.1 / 0.3 / 0.5 → 0.861111 / 0.850000 / 0.813889), so lower beta
  points are the same clipped update. A ladder on `update.grad_clip` or a
  lower-step update box remains from TODO153.
- **The 8 live legal failure clusters remain** (3 illegal PC-ALM boxes, 1
  numerical `lazy + temporal_trace`, 1 instrument, 3 timeouts), with the live
  legal census at 758 expected / 311 resolved / 8 live.
- **Capability gap: a settle-aware estimator** remains from TODO150. The
  mean-field box is the deterministic limit, not a variance-reduced gradient
  for a settling dynamics with nonzero noise.
- **Coverage of diffusion accuracy** is now read by the non-error-blind
  `thermodynamic_contrast` composition at the mean-field box; the noisy box
  remains the capability gap above.
- **The eight companion cells stay outside the one-axis coverage gate** from
  TODO149; a later round may add companion-repaired entries to that catalogue.
