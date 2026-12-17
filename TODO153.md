# TODO153 — does an error-aware credit train on a diffusion settle?

## Why

`TODO150.md` and `TODO152.md` left the diffusion-accuracy coverage
question: `homeostatic` is error-blind, so its 0.100 diffusion row is its
contract and cannot support an accuracy claim. A non-error-blind credit
that reads the diffusion settle is the capability question. The declared
space allows `recurrent + diffusion + target_inversion` (TODO94's matrix
names that pairing); `refusal_for` returns `None`, but no measured cell
existed. Target inversion is error-aware and reads the settled
activations, so it is the first candidate.

**Decision.** Run the new composition `recurrent + diffusion +
target_inversion` at its default box: measure rung 0 (wiring, shapes, label
channel, non-zero update, compatibility), then the primary-knob ladder on
`credit.feedback_scale`, and a confirmation seed at the best point. Name
the cell a defect with a failing test, a provisional coordinate, or a
capability gap. Error control: screening (rungs 0–2).

**Status: closed 2026-12-16.** Successor to `TODO152.md`.

## Design decisions (binding for this plan)

- **Target inversion is error-aware and reads the settle.**
  `TargetInversionCredit.error_blind` is `False`, it reads
  `states[Phase.NUDGED]`, and diffusion writes the nudged activation stack
  with the target pull. The declared space permits the pair on recurrent
  geometry.
- **The recurrent self-connection is a defect probe.** The geometry applies
  `recurrent_weight` after every hidden layer; `_weight_acts` names it a
  surplus self-connection with pre = post = the last hidden layer. Before
  this round `compute_pseudo_gradient` zeroed every weight at or after
  `n_trans`, so the learnable `recurrent_weight` received a zero
  pseudo-gradient. The self-term rule gives it the last hidden layer's
  propagated target: `ΔW_rec = (h − t_h)ᵀ h / batch`, with
  `t_h = targets[n_trans − 1]`. Tile/ragged surplus weights still receive
  zero. The identity card declares the rule; the failing test is
  `TestTargetInversionRecurrentSelfConnection::test_the_recurrent_self_connection_gets_a_target`.
- **The primary knob is `credit.feedback_scale`.** `TargetInversionCredit.reads`
  declares it on the default transpose box (S9e measured the
  pseudo-gradient norm ×10 with the scale). It is a multiplier on the
  pseudo-gradient, so it is an effective step-size knob, not a mechanism
  switch.
- **The update clip saturates the knob above ~0.04.** The composed update
  has `update.grad_clip = 1.0` and `update.step_size = 0.01`. The probe
  reads total pseudo-gradient norm 0.227465 at 0.01 and 2.274651 at 0.1;
  the clip starts at about 0.044. The 0.1 / 1.0 / 10.0 points are
  clipped into the same update, so the fair knob ladder is the lower one
  (0.01 / 0.03 / 0.05); the clipped ladder is a box statement, not a
  learning signal.
- **Fixed box.** Digits, L1, 4 epochs, CPU, reference backend;
  `geometry.hidden_dim=64`, `geometry.num_layers=2`,
  `dynamics.step_size=0.01`, `update.step_size=0.01`, `dynamics` runs
  `max_steps=30`. `refusal_for` returns `None` on the composed cell.
- **The floor is the task's own primary bar.** `digits` reports `val_acc`
  with bar 0.100; a single seed above it is not a learning signal when
  training accuracy stays at chance and the loss does not fall.
- **Screening carries no claim.** Rung 2 names a coordinate or a
  capability gap; no margin was pre-registered and no claim-grade seeds
  were spent.

## Findings

| # | item | measured | triage |
|---|---|---|---|
| 1 | rung-0 wiring + defect | before the fix, the composed cell's pseudo-gradient norms were `0.weight` 0.103544, `2.weight` 0.140338, `4.weight` 0.046237, `recurrent_weight` **0.0** (batch 8, seed 11); shapes finite; label channel live on the layered weights | **defect**: the learnable recurrent self-connection used by the forward pass got a zero pseudo-gradient from the surplus-weight branch |
| 2 | failing test → fix | `test_the_recurrent_self_connection_gets_a_target` failed (`assert tensor(0.) > 0`); after adding the self-term rule to `TargetInversionCredit._transpose_grads` and declaring it on the identity card, the test passes; 5 target-inversion test classes, 8 tests pass | the credit gives `recurrent_weight` the last hidden layer's propagated target; tile/ragged surplus weights stay zero |
| 3 | post-fix probe | `todo153_diffusion_target_inversion.py` exit 0: scale 0.01 norms `0.weight` 0.102366, `2.weight` 0.137536, `4.weight` 0.04478, `recurrent_weight` 0.142618, total 0.227465; scale 0.1 total 2.274651 > `grad_clip` 1.0 | the fix moved the failing test and the pseudo-gradient; the 0.1 point is clipped |
| 4 | lower ladder (seed 0, L1, 4 epochs) | batch `todo153-diffusion-target-unclipped-ladder` (code `13075295cfe9`): reference 0.802778; `feedback_scale` 0.01 → 0.088889, 0.03 → 0.086111, 0.05 → 0.086111; train_acc 0.095338 / 0.093946 / 0.095338; loss 2.566106 / 2.563122 / 2.562793 | all three at the 0.100 floor/chance; no above-floor seed-0 point |
| 5 | seed spread at 0.01 | batch `todo153-diffusion-target-unclipped-seeds` (code `e1eb593cbb85`): seeds 0 / 1 / 2 val_acc 0.088889 / 0.130556 / 0.100000; train_acc 0.095338 / 0.095338 / 0.105776; loss 2.566106 / 2.569280 / 2.551014; free energy 39.49 / 39.36 / 39.35 | mean val_acc 0.106481, but train_acc and loss stay at chance; the seed-1 read is validation noise, not a learning signal: **capability gap / at-chance coordinate** |
| 6 | clipped ladder | batch `todo153-diffusion-target-fixed-ladder` (code `13075295cfe9`): 0.1 / 1.0 / 10.0 all read 0.086111 with identical metrics (train_acc 0.095338, loss 2.562861); pre-fix batch `todo153-diffusion-target-ladder` (code `4363700c8ea7`) had the same 0.086111 and train_acc 0.094642 | the clip saturates `feedback_scale` above ~0.04; the 0.1 / 1 / 10 points are one clipped update, not a knob sweep |
| 7 | census + probe | live legal census: 8 clusters (illegal 3, instrument 1, numerical 1, timeout 3), unchanged by this round; log `logs/todo153_live_legal_census.log`; probe log `logs/todo153_diffusion_target_probe.log` | no new failure clusters; the new cell rows are all ok |

## Measured rows (digits, L1, 4 epochs, CPU, reference backend)

| box | code | `feedback_scale` | seed | val_acc | train_acc | loss |
|---|---|---|---|---|---|---|
| default L0 1 epoch | `4363700c8ea7` | 0.01 | 0 | 0.094444 | 0.099513 | 2.657636 |
| pre-fix ladder | `4363700c8ea7` | 0.1 / 1.0 / 10.0 | 0 | 0.086111 | 0.094642 | 2.561410 |
| post-fix clipped ladder | `13075295cfe9` | 0.1 / 1.0 / 10.0 | 0 | 0.086111 | 0.095338 | 2.562861 |
| lower ladder | `13075295cfe9` | 0.01 / 0.03 / 0.05 | 0 | 0.088889 / 0.086111 / 0.086111 | 0.095338 / 0.093946 / 0.095338 | 2.566106 / 2.563122 / 2.562793 |
| seed spread | `e1eb593cbb85` | 0.01 | 0 / 1 / 2 | 0.088889 / 0.130556 / 0.100000 | 0.095338 / 0.095338 / 0.105776 | 2.566106 / 2.569280 / 2.551014 |
| reference | current | — | 0 / 1 / 2 | 0.802778 / 0.741667 / 0.763889 | 0.764092 / 0.601253 / 0.663883 | 0.901277 / 1.268332 / 1.123414 |

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-16 | new composition + defect probe | Declared space admits `recurrent + diffusion + target_inversion` (`refusal_for` None; TODO94's matrix). Batch `todo153-diffusion-target-rung1` (L0, 1 epoch, seed 0, code `4363700c8ea7`): 2 ok rows, reference 0.375, cell 0.094444, loss 2.657636. Probe found `recurrent_weight` pseudo-gradient 0.0. |
| 2026-12-16 | failing test + fix | `TestTargetInversionRecurrentSelfConnection::test_the_recurrent_self_connection_gets_a_target` failed before the fix; `TargetInversionCredit._transpose_grads` now gives the recurrent self-connection the last hidden layer's target, the identity card declares the self-term rule, and the focused target-inversion tests pass (8 passed). |
| 2026-12-16 | ladders + seed spread | Lower ladder, clipped ladder, and seed spread batches as tabled; probe `todo153_diffusion_target_inversion.py` exits 0 (recurrent norm 0.142618, total 0.227465 at 0.01; 2.274651 at 0.1 vs clip 1.0); log `logs/todo153_diffusion_target_probe.log`. |
| 2026-12-16 | triage + quality | Cell reads the diffusion settle but sits at chance across seeds and the unclipped knob (train_acc 0.095338 / 0.095338 / 0.105776, loss not falling); capability gap, not a claim. Live legal census remains 8 clusters; `ruff format`, `ruff check`, `pyright` clean on the changed production module and probe; the legacy `tests/unit/core/test_credit.py` keeps its 8 pre-existing pyright errors with none in the new class. |

## Remaining work

None for TODO153's decision: the error-aware credit reads the diffusion
settle, the recurrent self-connection defect is fixed with a failing test,
and the new composition sits at chance across its lower knob and three
seeds. The next round reads first:

- **The diffusion-aware estimator was read in TODO154.** A mean-field
  diffusion settle (`dynamics.temperature=0`) with `thermodynamic_contrast`
  trains above the floor and the task reference on seeds 0 / 1 (0.861111 /
  0.911111 vs 0.802778 / 0.741667). The target-inversion transpose walk
  remains at chance, and a nonzero-temperature estimator remains the
  capability gap.
- **The knob meets the update clip.** `credit.feedback_scale` is clipped
  above ~0.044 at this box (`update.grad_clip=1.0`); a ladder on
  `update.grad_clip` or a lower-step update box is a new decision, not a
  defect. The 0.01 / 0.03 / 0.05 ladder is the current lower box.
- **Rung 3 or a matched box from TODO152** remains if wanted; the 8 live
  legal failure clusters remain (3 validate-only PC-ALM boxes, 1 numerical
  `lazy + temporal_trace`, 1 instrument, 3 timeouts), and the eight
  companion cells stay outside the one-axis coverage gate.
- **Capability gap: a settle-aware estimator** remains from TODO150.
  Coverage of diffusion accuracy is now read by the non-error-blind
  thermodynamic-contrast mean-field cell (TODO154); the target-inversion
  chance row still cannot support an accuracy claim.
