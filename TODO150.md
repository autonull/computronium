# TODO150 — do estimator credits read a settling dynamics?

## Why

`TODO149.md` closed with all 64 active digital primitives covered, and
named two rung-1 cells at chance: `recurrent + diffusion + forward_tangent`
(0.086) and `feedforward + spike_integration + target_inversion` (0.078).
The north star says a low cell is a defect probe first. The cheap rung-0
question is whether each cell's credit reads the dynamics axis at all.

**Decision.** Do the at-chance companion cells' credits read a settling
dynamics? Compare the same geometry, credit and seed with
`dynamics=instantaneous` and with a settling dynamics; a non-estimator
control (`target_inversion` with `spike_integration`) separates a true
defect from an under-trained coordinate. Stop when each cell is named as a
defect with a failing test or as a coordinate row. Error control: screening
(rung 0).

**Status: closed 2026-12-16.** Successor to `TODO149.md`.

## Design decisions (binding for this plan)

- **The estimator family is the geometry's forward closure.** Its identity
  card says its objective is the task loss at the geometry forward; it reads
  `(x, y)`, not a settled state. A settling dynamics is therefore not an
  estimator arm.
- **The compatibility is declared once.** `ESTIMATOR_CREDITS` and
  `INSTANTANEOUS_DYNAMICS` are the shared tables; the registry row projects
  them and `SystemConfig.validate` adopts the same row (`_ADOPTED_DECLARED_RULES`).
- **A refused cell is replaced, not hidden.** The diffusion companion repair
  moves to the next legal credit that reads the settle
  (`recurrent + diffusion + homeostatic`).
- **A keyword guard matches whole words.** `score_function` is a credit
  primitive name, not a performance metric; the boundary lock's scan uses
  word boundaries so it still catches `score`, `loss`, `accuracy` and
  `metric` as words.
- **An error-blind cell's chance accuracy is its contract.** The
  `homeostatic` credit is error-blind; its 0.100 val_acc is not a failure,
  and the cell is a coverage cell, not an accuracy claim.
- **A control that reads dynamics is a coordinate, not a defect.**
  `target_inversion` reads the settle (its pseudo-gradients move with
  `spike_integration`); its rung-1 at-chance row remains a coordinate.

## Findings

| # | cell | measured | triage |
|---|---|---|---|
| 1 | estimator credits (all three) + `diffusion` on recurrent geometry | max abs pseudo-gradient difference vs `instantaneous` = **0.0**; forward_tangent norms 18.151297 / 18.132013 / 7.125009 / 18.165281 on both arms; score_function 2.074164 / 2.633627 / 2.205375 / 3.463733; zeroth_order 16.45647 / 16.445337 / 6.445947 / 16.509691 | **defect**: `_EstimatorCredit._closure` evaluates the geometry forward and ignores the settle; the dynamics axis is inert in the update |
| 2 | `target_inversion` + `spike_integration` on feedforward geometry | max abs difference vs `instantaneous` = 0.0028904308565; instantaneous norms 0.056743 / 0.011509 / 0.003526, spike norms 0.045564 / 0.008747 / 0.003431 | coordinate: the dynamics reaches the credit; the rung-1 accuracy row is not a defect |
| 3 | fix | declared rule `estimator_credit_requires_instantaneous_dynamics`; `ESTIMATOR_CREDITS` = forward_tangent, score_function, zeroth_order, surrogate; `INSTANTANEOUS_DYNAMICS` = instantaneous; adopted by `validate` | estimator + settling dynamics is refused at the declared space and at `SystemConfig.validate` |
| 4 | diffusion companion replacement | batch `todo150-diffusion-homeostatic-explore` (L0, 1 epoch, seed 0, CPU, reference backend, code `05e4ab1d06e9`): 2 rows ok (reference 0.2 s / 0.375 val_acc; `recurrent + diffusion + homeostatic` 3.9 s / 0.100 val_acc) | coverage restored; homeostatic is error-blind, so 0.100 is its contract |
| 5 | exercise gate | `todo149_companion_catalogue.py` after the rule and new batch: star legal 1,627 missing 8; companion repairs 7 unique cells; measured legal coverage 71 axis values, 0 missing active digital primitives; exit 0 | all 64 active digital primitives still covered |

## Measured probe numbers (digits, batch 8, seed 7 init, seed 11 estimator)

| credit | dynamics arm | pseudo-gradient norms | max abs diff |
|---|---|---|---|
| `forward_tangent` | instantaneous / diffusion | 18.151297, 18.132013, 7.125009, 18.165281 | 0.0 |
| `score_function` | instantaneous / diffusion | 2.074164, 2.633627, 2.205375, 3.463733 | 0.0 |
| `zeroth_order` | instantaneous / diffusion | 16.45647, 16.445337, 6.445947, 16.509691 | 0.0 |
| `target_inversion` (control) | instantaneous | 0.056743, 0.011509, 0.003526 | — |
| `target_inversion` (control) | spike_integration | 0.045564, 0.008747, 0.003431 | 0.0028904308565 |

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-16 | defect probe + rule | Probe `scripts/probes/todo150_estimator_dynamics.py` (exit 0; log `logs/todo150_estimator_dynamics.log`) shows three estimator credits bit-identical across `instantaneous` / `diffusion`, and target_inversion moving with `spike_integration`. Rule `estimator_credit_requires_instantaneous_dynamics` declared and adopted; locks `test_estimator_credit_requires_instantaneous_dynamics.py`, `test_legality_single_source_lock.py` and `test_companion_repair_systems.py` pass (23 focused tests). |
| 2026-12-16 | replacement measurement + gate | `todo150-diffusion-homeostatic-explore`: 2 rows ok. `todo149_companion_catalogue.py` exit 0, 0 missing active digital primitives. |
| 2026-12-16 | boundary guard + quality | `test_legality_boundary_lock.py` keyword scan now matches whole words, so `score_function` is not read as the metric `score`; 59 focused legality/measure locks pass. `ruff format`, `ruff check`, `pyright` clean on changed files. |

## Remaining work

None for TODO150's decision: the estimator family refuses a settling
dynamics, the invalid cell is replaced, and the exercise gate still covers
all 64 active digital primitives. The next round reads first:

- **Viability of `spike_integration + target_inversion` was read in
  TODO151.** The rung-2 ladder on `credit.feedback_scale` (0.001 / 0.01 /
  0.1, digits, L1, 4 epochs) read 0.086111 / 0.102778 / 0.219444 on seed
  0 and confirmed the best point 0.1 on seed 1 at 0.144444, both above the
  0.100 floor. The cell is a provisional coordinate, not a claim; the best
  point is at the ladder's upper edge.
- **Capability gap: a settle-aware estimator.** The estimator family has
  O(1)-memory unbiased gradients only for `instantaneous` dynamics. A
  differentiable settle or implicit-function estimator would unlock a
  non-instantaneous dynamics at that memory cost; that is a new primitive
  or capability, not this rule.
- **Coverage of diffusion accuracy.** `homeostatic` is error-blind, so its
  coverage row cannot support an accuracy claim. A non-error-blind credit
  that reads the diffusion settle is the next capability question if one is
  wanted.
- **The 10 live legal failure clusters from TODO148** remain unchanged:
  3 `illegal` `digits` `pc_alm` parameter boxes (`TODO128` R3),
  2 `numerical` `digits` `lazy` cells, 3 `timeout` clusters and
  2 old `instrument` kills superseded by the repeats.
