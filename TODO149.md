# TODO149 — the companion-repaired digital exercise

## Why

`TODO148.md` closed with 1,627 legal measured pairs and 0 tasks without
legal coverage, but its one-axis catalogue could not see 8 active digital
primitives. Their laws step their digital micro-case and they had task-level
rows, but every measured row was refused: a declared void rule needs a
companion axis. The eight are `dynamics` = `diffusion`,
`error_predictive_coding`, `pc_alm`, `predictive_settling`,
`spike_integration`; `credit` = `pc_alm`, `surrogate`,
`thermodynamic_contrast`.

**Decision.** Can the digital exercise cover all 64 active digital
primitives when the minimal companion repairs are measured? This is a
capability/instrument question. The cheap falsifier is rung 1: derive one
legal companion cell per missed primitive, compose it, and measure L0 at one
epoch, one seed, on the cheapest task (`digits`). Stop when every missed
primitive has a legal measured cell, or name a defect with a failing test.
Error control is screening (rungs 0–2).

**Status: closed 2026-12-16.** Successor to `TODO148.md`.

## Design decisions (binding for this plan)

- **The one-axis catalogue stays one-axis.** Companion repairs form a
  separate catalogue; the every-option catalogue and its coverage gate do
  not inflate with two-axis cells.
- **A companion repair moves the fewest axes.** The target axis is held at
  the missed value; companion axes move in registry order, non-substrate
  axes before the substrate, so the digital base stays in place when it can.
- **One cell can cover two primitives.** `dynamics=pc_alm` and
  `credit=pc_alm` share the `feedforward + pc_alm + pc_alm` cell; the
  catalogue deduplicates by cell key.
- **The exercise gate counts measured ok legal cells.** A primitive is
  covered only when a current-code legal cell has an ok row, whether or not
  the cell is in the one-axis star.
- **A rung-1 at-chance row is a coordinate, not a verdict.** These cells
  passed composition, stepping and finite metrics; viability is the next
  rung, not a negative claim.

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | companion repair | `companion_repair` / `companion_systems` in `computronium/measure/systems.py`; lock `tests/unit/measure/test_companion_repair_systems.py` | 7 unique legal repairs on `digits` cover the 8 missed primitives |
| 2 | rung-1 measurement | batch `todo149-companion-digits-explore` (L0, 1 epoch, seed 0, CPU, reference backend, code `5447944cc120`) | 8 rows = reference + 7 repairs, all ok |
| 3 | exercise gate | `scripts/probes/todo149_companion_catalogue.py`; log `logs/todo149_companion_catalogue.log`; `comp report --gate coverage` exit 0 (`logs/todo149_coverage_gate.log`) | star legal 1,627 missing 8; measured legal ok cells 318, axis values 71, missing digital primitives 0; exercise gate True, exit 0; coverage gate exit 0 |
| 4 | triage | batch metrics | diffusion val_acc 0.086 and spike_integration 0.078 at chance after one epoch: rung-1 coordinate rows, not viability claims |

## Measured cells (L0, 1 epoch, seed 0, CPU, reference backend)

| cell | walltime s | val_acc |
|---|---|---|
| reference: feedforward + instantaneous + gradient | 0.2 | 0.375 |
| companion: feedforward + pc_alm + pc_alm | 106.1 | 0.150 |
| companion: routing + instantaneous + surrogate | 1.0 | 0.331 |
| companion: feedforward + energy_minimization + thermodynamic_contrast | 3.4 | 0.183 |
| companion: recurrent + diffusion + forward_tangent | 3.5 | 0.086 |
| companion: feedforward + error_predictive_coding + local_goodness | 0.3 | 0.128 |
| companion: feedforward + predictive_settling + local_goodness | 23.6 | 0.175 |
| companion: feedforward + spike_integration + target_inversion | 0.8 | 0.078 |

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-16 | companion catalogue + rung-1 measurement | `companion_repair`/`companion_systems` added to `measure/systems.py`; lock `test_companion_repair_systems.py` passes (6.6 s). Batch `todo149-companion-digits-explore`: 8 rows, all ok. `todo149_companion_catalogue.py` gate reads 318 unique ok legal cells, 71 axis values, 0 missing active digital primitives; exit 0. `comp report --gate coverage` exit 0. |
| 2026-12-16 | quality | `ruff format`, `ruff check`, `pyright` clean on changed files; focused measure locks 3 passed. |

## Remaining work

None for TODO149's decision: all 64 active digital primitives have a
current-code legal measured cell through the companion exercise gate. The
next round reads first:

- **The 2 at-chance rung-1 cells were read in TODO150.** `recurrent +
  diffusion + forward_tangent` (0.086) was a defect: the estimator credit
  ignores the settle, so the rule `estimator_credit_requires_instantaneous_dynamics`
  now refuses it, and the diffusion companion is `recurrent + diffusion +
  homeostatic` (batch `todo150-diffusion-homeostatic-explore`, 2 ok rows).
  `feedforward + spike_integration + target_inversion` reads the dynamics
  (pseudo-gradients move with the settle); its rung-2 ladder was read in
  TODO151 (best `credit.feedback_scale=0.1` at 0.219444 / 0.144444 vs floor
  0.100), a provisional coordinate.
- **The 10 live legal failure clusters from TODO148** remain unchanged:
  3 `illegal` `digits` `pc_alm` parameter boxes (`TODO128` R3),
  2 `numerical` `digits` `lazy` cells, 3 `timeout` clusters and
  2 old `instrument` kills superseded by the repeats.
- **The eight companion cells stay outside the one-axis coverage gate.**
  This plan chose the exercise gate; `comp report --gate coverage` still
  counts the one-axis catalogue (1,627 legal pairs). A later round may add
  companion-repaired entries to that catalogue if the gate should see them.
