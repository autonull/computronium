# TODO118 — Every primitive answers rungs 0–2, a named gap, or a refusal

## Context

This plan began with one matched claim (fixed inverse vs `gradient`) and one
capability (`pc_alm`'s dual step). Both are instances of one question asked of
a single primitive. The corpus has **75 declared primitives** across six axes,
and rung 0 (`AGENTS.experimenting.md`) applies to all of them:

- a primitive either composes a legal cell in a declared family base, or the
  space refuses it by a named rule;
- a composed primitive either ladders a knob its law declares it reads, or its
  ladder is `unimplemented` with the knob it would need — never a silent
  axis-table fallback;
- a dynamics stability knob either has a **measured** ceiling, or it is a named
  gap with the pilot that closes it — never an invented bound.

## P0 — The primitive census (landed 2026-12-03, seconds, CPU)

`primitive_census.primitive_answers()` asks every declared primitive at every
declared family base (`BASE_BOXES`) through the space's own `_is_legal`, then
`ladder_knob`. No cell is trained. 75 primitives in 10.7 s.

```text
composed, laddered       55   (e.g. credit target_inversion → credit.feedback_scale)
composed, no numeric knob  9   (e.g. substrate digital, credit gradient, plasticity null)
refused by a named rule  11   (capability gaps, one rule each)
stability gaps            3   (dynamics step_size: energy_minimization, lazy, instantaneous)
```

The 11 refused primitives need a declared base box, not a repair:

| Gap | Rule that refuses it |
|---|---|
| `dynamics pc_alm`, `credit pc_alm` | `pc_alm_dynamics`, `pc_alm_credit_dynamics` |
| `dynamics diffusion` | `diffusion_dynamics_credit` |
| `dynamics error_predictive_coding`, `predictive_settling`, `spike_integration` | `predictive_settling_credit`, `spike_integration_credit` |
| `credit surrogate` | `surrogate_credit_requires_routing_geometry` |
| `credit pc_alm` | `pc_alm_credit_dynamics` |
| `plasticity conflict_adaptive`, `temporal_psi` | `readout_replacing_plasticity_gradient_*` |
| `geometry spatial_lattice` | `nonlayered_geometry_dynamics` |
| `substrate complex` | `complex_substrate_real_compute` |

Gate: `tests/unit/experiment/test_primitive_census.py` — every primitive
answers; every refusal names a rule; every composed primitive is laddered or
`unimplemented`; every stability knob has a ceiling or a gap; the gap list is
named and short.

### P1 — Close the base-box gaps (static, one row per gap)

Add the 11 missing family base boxes (e.g. `pc_alm` credit + `pc_alm` dynamics;
`surrogate` credit + routing geometry; `temporal_psi`/`conflict_adaptive`
plasticity bases; `spatial_lattice` + its dynamics; `complex` substrate with a
real compute) and re-run the census. A gap closes only when its primitive
composes **and** ladders a knob or is `unimplemented`. No cell.

Gate: `gap_answers()` is empty; the census test stays green.

### P2 — Stability ceilings: measured, never invented (one pilot per knob)

One row exists: `pc_alm.beta` 0.2 (0.5/0.2 non-finite at step 29, 0.05
completes; the bracket (0.05, 0.2) untested). The remaining numeric dynamics
steps are gaps:

| Dynamics knob | State | Close |
|---|---|---|
| `pc_alm.beta` | measured ceiling 0.2 | done; factory default 0.05 |
| `energy_minimization.step_size` | unmeasured | one L1 stability sweep, then a row |
| `lazy.step_size` | unmeasured | one L1 stability sweep, then a row |
| `instantaneous.step_size` | unmeasured, may be a phantom | one pilot: does the law read it? |

Gate: the census test's ceiling-or-gap check; a new ceiling is a new row in
`STABILITY_CEILINGS` only after its measurement.

### P3 — Pilots: one seed per arm, every credit (≈68 cells, batch)

For each of the 17 credits with a ladder knob, one L0/L1 pilot (one seed per
arm) against its made-control (gradient or the law's own box). Batched, it is
minutes to an hour on one GPU; a positive L1 direction launches one claim, a
negative direction records a coordinate. The matched fixed-inverse pilot is the
first instance: L1 −0.1054 → coordinate, no cell spent.

### P4 — Claims: positive pilot, committed registration, fixed-n

A claim is pre-registered before its first seed, five paired seeds per arm at
L2/20, no early stop. A positive pilot without a registration is a budget
leak; a claim within 1σ of its threshold is `marginal`, not met.

### P5 — Verdicts recorded where the mechanism lives

Each verdict goes to the primitive's identity card or docstring, not only to
the log; the plan and the corpus store carry the same number.

## Results so far

| Item | Verdict | Number |
|---|---|---|
| fixed inverse vs `gradient` | coordinate | L1 −0.1054 (4.1 min) |
| fixed inverse vs transpose (P6) | claim | +0.6316, dz +23.85 |
| `local_goodness` (`readout_error`) | coordinate (ladder) | off 0.9170 / on 0.9804; 3815 s projected |
| `pc_alm.beta` ceiling | capability | 0.2 refused; default 0.05 |

## Do not

- Do not claim a primitive whose pilot is not positive.
- Do not invent a ceiling: a measured row or a named gap.
- Do not let `for_axis` drop a knob silently, or an axis table choose it.
- Do not spend a rung-3 cell before a committed registration.

## Gates

| Phase | Gate | Status |
|-------|------|--------|
| P0 | primitive census: every primitive answers | PASS (75; 6 tests) |
| P1 | close the 11 base-box gaps | pending (rows) |
| P2 | stability ceiling or named gap per dynamics | PARTIAL (1 measured, 3 gaps) |
| P3 | one pilot per ladderable credit | IN PROGRESS (1 of 17) |
| P4 | claim only after positive pilot + registration | pending |
| P5 | verdict recorded per primitive | pending |

## Budget

- P0: 10.7 s, CPU, one sweep.
- P1: static; one sweep rerun per row batch.
- P2: one L1 stability sweep per dynamics (~2–5 min GPU each).
- P3: 17 credits × 4 cells (L0/L1 × 2 arms) ≈ 68 cells; minutes-to-an-hour.
- P4: 10 cells per claim at L2/20 ≈ 52 min on one GPU.

## First Steps

```bash
uv sync --dev --all-extras
uv run python -c "import optuna, scipy, torchvision, pytest"

uv run python -m pytest tests/unit/experiment/test_primitive_census.py -q
uv run python -m pytest tests/unit/experiment/test_matched_boxes.py -q
uv run python -m pytest tests/property/test_ladder_record_lock.py -q

# the census, printed
uv run python - <<'EOF'
from computronium.experiment.execution.primitive_census import (
    gap_answers, primitive_answers, stability_gaps,
)
answers = primitive_answers()
for a in answers:
    print(a.axis, a.primitive, a.status, a.family, a.knob, a.reason)
print("gaps", gap_answers(answers))
print("stability gaps", stability_gaps(answers))
EOF
```
