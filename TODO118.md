# TODO118 — Primitives free of defects, HPO-ready for versatile tasks

## Context

Results are byproducts; the target is the instrument. This stage has three
jobs, in order:

1. every declared primitive is **free of defects** — it composes, trains one
   cell without a crash, and its ladder answers honestly;
2. every laddered knob is **sweepable across versatile tasks** — a declared
   domain and ≥2 declared families, so hyperparameter optimization can
   generalize;
3. the **experiment system is defect-free through use** — candidate
   generation, one step, store and heartbeat are exercised over all primitives,
   and each defect is fixed or declared as a capability.

No claim is needed for any of this. A claim is a byproduct of a good
instrument; the instrument comes first.

## P0 — The primitive census (landed 2026-12-03, 10.7 s, CPU)

`primitive_census.primitive_answers()` asks every declared primitive in every
declared family base: 75 primitives, 55 laddered, 9 composed with no numeric
knob, 11 refused by a named rule, 3 dynamics steps with no measured ceiling.
Every refusal names its rule; every composed primitive names its family, task
and knob.

## P1 — Health by use: one L0 cell per composed primitive

`scripts/probes/primitive_health.py` spends one L0 cell (1 epoch, 1 seed) per
composed primitive at its declared family base and records `measured`,
`crashed` (with the reason) or `refused`. This is the defect list, produced
by using the experiment system, not by reading it.

First sweep (credit + dynamics, one process, GPU), then geometry:

| Finding | Primitive | Evidence |
|---|---|---|
| defect: resource | `credit rtrl_reference` | CUDA OOM, 1.19 GiB request, standalone process — the full RTRL Jacobian exceeds the box; the close is a declared resource ceiling (refuse before allocating) or a truncated/block RTRL |
| defect: composition | `geometry nca` | rung 0: "NcaGeometry expects states (B, C, 16, 16), got (2, 1, 28, 28)" — the vision base is flat; the NCA needs a grid base box |
| defect: composition | `geometry routing` | rung 0: "GradientCredit: no gradient reached target indices [1]" — the routing geometry crushes the target; it needs a routing-compatible base |
| defect: base box | `geometry graph` | rung 0 refusal: `credit.lr` is named by the graph base and declared by no credit primitive |
| capability warning | `local_goodness`, `pepita`, `random_projections`, `temporal_trace`, `thermodynamic_contrast` | "keeping the reference rung (kernel step failed)" — the attached kernel backend's step fails and the reference is used; name it once as a declared capability or fix the backend |

Defects found by using the instrument, and fixed:
- a family base's geometry keys (`geometry.input_hw`, `in_channels`) were
  passed to a topology that does not read them; `compose_configs` now filters
  them by `allowed_geometry_keys`;
- a filtered key was *refused* by `compose_box`; it is now reported in
  `dropped`, while a key no axis primitive declares (`credit.betas`) is still
  refused;
- `rung_zero` now dry-steps every credit, so NCA's shape mismatch and the
  routing gradient are rung-0 defects (no cell spent), not training crashes.

The per-axis sweep (substrate, geometry, dynamics, plasticity, credit, update;
each in its own process) is the P1 gate: every composed primitive has a row,
every crash/defect names a reason, and no row is silently missing.

Gate: the health record covers every composed primitive; a crash names its
reason; a fixed defect changes its row from `crashed` to `measured`.

### P2 — HPO readiness for versatile tasks (landed 2026-12-03, 26 s, CPU)

A knob can be optimized only if it has a declared domain, and it can
generalize only if its primitive composes in more than one declared family.
The census now carries `families` and `sweepable` per primitive:

```text
laddered knobs with a declared sweep domain: 55 / 55   (hpo_gaps == ())
primitives composing in >=2 families:      64 / 75
laddered primitives with one family:        0           (single_family == ())
```

Gate: `tests/unit/experiment/test_primitive_census.py` — `hpo_gaps` is empty,
`single_family` is empty, and every laddered primitive is versatile.

### P3 — Exercise the optimizer over all primitives

Run the search space (`iter_candidates`, Hyperband, the store, the heartbeat)
across the 55 laddered knobs and their families. The defects are the system's,
not the primitives': a candidate that cannot compose, a cache that goes stale,
a record without its progress line, a worker that leaks. Fix each or name its
capability. No claim.

Gate: every proposed cell composes and runs one step; the store has one record
per cell; a defect names its layer and reason.

### P4 — Record defects and fixes

Write each defect where it lives (the primitive's identity card, the runner's
docstring, the store's schema), update this file, and commit. No new lock
unless a measured defect demands one.

## Historical results (still valid, not the current aim)

| Item | Verdict | Number |
|---|---|---|
| fixed inverse vs `gradient` | coordinate | L1 −0.1054 (4.1 min) |
| fixed inverse vs transpose (P6) | claim | +0.6316, dz +23.85 |
| `local_goodness` (`readout_error`) | coordinate (ladder) | off 0.9170 / on 0.9804 |
| `pc_alm.beta` ceiling | capability | 0.2 refused; default 0.05 |

## Do not

- Do not chase a particular result or kind of result; measure what the cells do.
- Do not invent a ceiling or a knob: a measured row or a named gap.
- Do not let `for_axis` drop a knob silently, or an axis table choose it.
- Do not add a lock unless a measured defect demands it.
- Do not spend a rung-3 cell on this stage.

## Gates

| Phase | Gate | Status |
|-------|------|--------|
| P0 | primitive census: every primitive answers | PASS (75; 8 tests) |
| P1 | health by use: one L0 cell per composed primitive | IN PROGRESS (rtrl OOM; 2 rung-0 defects; 1 base-box refusal; 5 kernel warnings) |
| P2 | HPO readiness: domain + ≥2 families for every knob | PASS (55/55; 64/75; 0 single-family) |
| P3 | optimizer exercised over all primitives | pending |
| P4 | defects recorded and fixed | pending |

## Budget

- P0: 10.7 s CPU.
- P1: one L0 cell per composed primitive; 0.1–15 s each; ≈10–20 min GPU for
  all axes, one process per axis.
- P2: 26 s CPU (the families sweep composes each family base).
- P3: the cheapest search-space run that proposes and steps each cell;
  no rung-3 cells.

## First Steps

```bash
uv sync --dev --all-extras
uv run python -c "import optuna, scipy, torchvision, pytest"

# P0/P2, seconds
uv run python -m pytest tests/unit/experiment/test_primitive_census.py -q

# P1, per axis, one process each
uv run python scripts/probes/primitive_health.py --only credit --device cuda
uv run python scripts/probes/primitive_health.py --only dynamics --device cuda
# a suspect primitive, isolated
uv run python scripts/probes/primitive_health.py --primitive rtrl_reference --device cuda

# P3, the optimizer over the declared space
uv run comp coverage combinations --task mnist --task delayed_cue --budget 20
```
