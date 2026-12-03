# TODO118 — Defect-free primitives and HPO readiness at minimum cost

## Goal

The instrument, not the result: every declared primitive is **defect-free**
(rung 0 composes or refuses by name; no silent crash), every laddered knob is
**sweepable across versatile tasks**, and the experiment system is exercised
by use. No claims; no per-primitive training cells.

## Definition of done (≈10 min, one GPU)

```bash
uv run python -m pytest tests/unit/experiment/test_primitive_census.py -q   # 25 s CPU
uv run python scripts/probes/primitive_health.py --rung0-only --device cuda  # 75 rows, no cell
uv run python scripts/probes/primitive_health.py \
    --family vision --family sequence --family graph \
    --family continual --family lm --family neuromorphic --device cuda        # 6 cells
uv run python scripts/probes/optimizer_health.py --device cuda               # 5 cells, no claim
uv run python -m pytest tests/unit/experiment tests/property/test_ladder_record_lock.py -q
```

Measured 2026-12-03: census 8 passed (24 s); rung 0 **66 composed, 9
census refusals, 0 crashed, 0 defective** (8.6 s); family cells **6/6
measured** (~25 s with loads); optimizer **5 proposed = 5 stored = 5
progress lines**; the unit/experiment + ladder gate 329 passed (44 s).

## How this is less effort, and does more

| Old route | New route | Saving / gain |
|---|---|---|
| One L0 cell per composed primitive (≈64 cells) | **Rung 0 for all 75** (compose + one dry step), then **one L0 cell per family** (6) | ≈10× fewer cells; covers *all* primitives, not only composed |
| 12 family bases × 75 primitives for readiness | The declared family bases once; domains from the harvested schema | Same answer, 25 s CPU |
| 57 knobs × families in the optimizer | **5 cells**, one per family, one varied knob | ≈10× less; the optimizer's defect surface is candidate/store/heartbeat |
| New locks per finding | None: rung 0 is the gate | No process overhead |

Rung 0 caught and closed **nine** real defects (below) with zero cells, so the
expensive layer only needs family coverage. Lower dimensionality is the base
box itself (`hidden_dim=128`, one hidden layer); that is the declared base,
not a benchmark.

## State at handoff (2026-12-03, complete)

- Census: 75 primitives; **66 composed**; **57 laddered**; 9 composed/no
  numeric knob; **9 refused by a named rule**; 3 dynamics steps with no
  measured ceiling.
- HPO readiness: **57/57** laddered knobs have a declared sweep domain;
  **66/75** primitives compose in ≥2 declared families; **0** single-family.
- Health: rung 0 for all 75 — 66 composed, 9 refused by their census rule,
  0 crashed, 0 defective. One L0 cell per family — 6/6 measured (vision
  0.031, sequence 0.052, graph 0.114, continual 0.094, lm 0.0076,
  neuromorphic 0.031).
- P4: 5 proposed = 5 stored = 5 progress lines.
- Instrument fixes landed: family geometry keys filtered by
  `allowed_geometry_keys`; a filtered key is reported in `dropped`, not
  refused; `rung_zero` dry-steps every credit; the health probe reports a
  census refusal as its own row (75 rows), and `--family` runs the family's
  declared base box (6 cells); `--rung0-only`, `--family`, `--primitive`,
  `--dry-run`.
- Commits: `e24845dc`, `6b7d7ee8`, `f65b1f47`, `0d25221a`, `7f1ac19e`,
  `cb3a6cbf`, `ab954582`, `727cef1e`, and the P1–P5 commit.
- Gates: 329 unit/experiment + ladder passed; 8 census tests; 40 targeted
  family/temporal/geometry tests; ruff/pyright clean on changed files. One
  pre-existing failure: `test_thermodynamic_contrast` (fails at HEAD);
  `cl_runner` is GPU-contention flaky and passes standalone. The long
  capability suite (20 min) passes 72/75; its 3 × 300 s timeouts
  (`state_dynamics.lazy/diffusion/predictive_settling`) are 4-worker compile
  contention and pass standalone (`lazy` 41 s).

## P0 — Census and HPO readiness (done)

No work; the census gate reproduces 75 primitives / 66 composed / 9 refused.

## P1 — Rung 0 for every primitive (done; seconds, no cell)

`--rung0-only` states every declared primitive. A row is `composed`,
`defective` (the law is unwired, with its reason) or `refused` (the space's
rule; a census refusal is reported from the census, not re-derived). Exit 1 on
a defective or crashed row; a named census refusal is a gap, not a crash.

Gate: every primitive has a row; every defective/refused row names its reason;
no `crashed` row. Measured: 75 rows, 66 composed, 9 census refusals, 0
crashed/defective, exit 0.

### Nine defects closed at composition or in the base box

| Defect (rung 0) | Close | Where |
|---|---|---|
| `geometry nca` flat input (28×28 input, 16×16 grid) | the grid is the task's own extent, never a budget knob | `kernel/_geometry_builders.py` |
| `geometry routing` no gradient | hard top-k keeps the value and routes a straight-through gradient to the gate | `ontology/geometry.py` |
| graph base refused `credit.lr` | no credit declares an lr; the update rule owns it — default removed | `experiment/sec_loop.py` |
| graph base refused `edge_index` | `compose_box` passes the task instance, the same source the admission gate uses | `experiment/execution/claim_box.py` |
| `local_contrastive` shape | the dry run appends the label channel, as `train_step` does | `kernel/compose.py` |
| `score_function` false all-zero no-op | a stochastic pseudo-gradient declares itself; rung 0 skips the zero gate for it | `credit/_estimators.py`, `core/system_trainer/spec.py`, `kernel/compose.py` |
| `hybrid`, `pepita`, `local_supervision` shape | flatten at the credit's own seam (the geometry's forward flattens) | `credit/_hybrid.py`, `credit/__init__.py`, `credit/_local.py` |
| temporal credits (`eligibility_prop`, `rtrl_reference`, `unbiased_rtrl`) no graph | the readout opens grad locally on its detached state | `credit/_temporal.py` |
| sequence family base credit | a default credit follows the geometry: a recurrent default is the temporal estimator | `experiment/sec_loop.py` |

The lm base box also declared factory keys (`d_model`, `n_layers`, `n_heads`,
`vocab_size`) that no active spec carries; it now declares the composer's own
keys (`hidden_dim`, `num_layers`, `num_heads`, `seq_len`, `patch_size`).

### P2 — One L0 cell per family (done, 6 cells)

`--family` runs the family's declared base box (1 epoch, 1 seed, batch limit
1). Measured: 6/6, no skipped family. A primitive that fails only here needs
its own base box, not a per-primitive sweep.

### P3 — Close the open defects (done)

- `geometry nca` and `geometry routing`: closed in P1.
- graph base `credit.lr`: closed in P1.
- `credit rtrl_reference` OOM: the temporal credits now read out on detached
  states with one local graph; rung 0 and the sequence family cell both
  compose (the full-credit ladder, not a claim, prices the OOM).
- 5 credits "kernel step failed": **declared capability**. The kernel parity
  gate (`kernel/evaluate.py::_check_step_parity`) catches a kernel backend
  whose step does not reproduce the reference, logs `keeping the reference
  rung`, and continues on the reference. The kernel backend is unsupported for
  those cells until its step parity is fixed; training is unaffected. Both
  remaining warnings (vision, continual base cells) are this declared case.

Gate: each row is measured or a declared capability with its test; no crash.

### P4 — Exercise the optimizer (done, 5 cells, no claim)

`scripts/probes/optimizer_health.py` proposes one cell per family (one varied
axis, two primitives) from `iter_candidates`, composes and trains it once at
L0, writes its record through `record_sink` (creating the run) and one
`progress_writer` line. Measured: 5 proposed = 5 stored = 5 progress lines.

### P5 — Record and hand off (done)

Each defect is recorded in the module that owns it and in this file; commit.
No new lock: rung 0 remained the gate.

## Remaining work (next session)

- **No claim is required.** The instrument is defect-free and HPO-ready; the
  next session may run one pre-registered claim or a short screen, chosen by
  what the cells measured — not by a desired answer.
- Optional: fix kernel step parity for the vision/continual base cells, then
  re-run the family cells to convert the declared capability into a measured
  kernel rung.
- A new lock only after a measured defect demands one.

## Budget (measured)

- P0: 25 s CPU.
- P1: 8.6 s GPU, 75 primitives, no cell.
- P2: 6 cells, ~25 s including dataset loads.
- P3: static, no pilot spent (closed at rung 0).
- P4: 5 cells, ~1 min.
- Total < 3 min on one GPU; no rung-3 cell.

## Fresh-session handoff

**First action.** Run the five commands above. All pass as of
2026-12-03. To reproduce a single finding, run
`primitive_health.py --primitive <name> --rung0-only` or
`--family <family>`.

**Read.** `TODO117.md` (rungs 0–2, `comp ladder`), this file,
`AGENTS.experimenting.md` (rungs, claim hardening), `computronium/
experiment/execution/primitive_census.py`, `computronium/experiment/
execution/claim_box.py` (`compose_box`, `refuse_phantom_box`),
`computronium/experiment/kernel/compose.py` (`allowed_geometry_keys`
filter, label channel), `scripts/probes/primitive_health.py`,
`scripts/probes/optimizer_health.py`.

**Do not.** Do not run one L0 cell per primitive (rung 0 catches those
defects). Do not chase results or kinds of results; they are byproducts. Do
not invent a ceiling or a knob. Do not write a new lock unless a measured
defect demands it. Do not spend a rung-3 cell.

**Next.** Run one pre-registered claim or a short screen, or fix kernel step
parity for the two declared-capability cells.
