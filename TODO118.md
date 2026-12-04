# TODO118 — Defect-free primitives and HPO readiness at minimum cost

## Goal

The instrument, not the result: every declared primitive is **defect-free**
(rung 0 composes or refuses by name; no silent crash), every laddered knob is
**sweepable across versatile tasks**, and the experiment system is exercised
by use. No claims; no per-primitive training cells.

## Definition of done (≈10 min, one GPU)

```bash
uv run python -m pytest tests/unit/experiment/test_primitive_census.py -q   # 23 s CPU
uv run python scripts/probes/primitive_health.py --rung0-only --device cuda  # 75 rows, no cell
uv run python scripts/probes/primitive_health.py \
    --family vision --family sequence --family graph \
    --family continual --family lm --family neuromorphic --device cuda        # 6 cells
uv run python scripts/probes/optimizer_health.py --device cuda               # 5 cells, no claim
uv run python -m pytest tests/unit/experiment tests/property/test_ladder_record_lock.py -q
```

Measured 2026-12-03: census 8 passed (23 s); rung 0 **66 composed, 9
census refusals, 0 crashed, 0 defective** (9 s); family cells **6/6
measured at rung 1** (~25 s with loads), no `keeping the reference rung`
warning; optimizer **5 proposed = 5 stored = 5 progress lines**; the
unit/experiment + ladder gate 329 passed (36 s).

### Re-run 2026-12-04 (RTX 3080, fresh session) — reproduces, one defect closed

| Command | Measured today | Plan's value |
|---|---|---|
| census tests | 8 passed, 23.3 s | 8 passed, 23 s |
| rung 0 for all 75 | 66 composed, 9 census refusals, 0 crashed, 0 defective, exit 0, 9.4 s | same, 9 s |
| six family cells | 6/6 measured at rung 1, no `keeping the reference rung`, 7 s | same, ~25 s |
| optimizer health | 5 proposed = 5 stored = 5 progress lines, 13 s | same |
| unit/experiment + ladder lock | 329 passed, 36.2 s | 329 passed, 36 s |
| `test_backprop_step_parity_lock` + core/ontology | 42 passed, 11.5 s | P3b/P3c locks |

The census knobs re-derive at zero cost: **57 laddered, 0 without a sweep
domain, 0 single-family, 66/66 versatile**; **3 stability gaps** stay named
(`step_size` on `energy_minimization`, `instantaneous`, `lazy`).

**P5 defect (closed): the family run replaced the census artifact.** Both
commands defaulted to `results/todo118/primitive_health.json`, so the done
criteria left six family rows over the 75 census rows the plan cites; a
re-run was the only way back. The family cells now default to
`family_health.json` (`scripts/probes/primitive_health.py::_out_path`), and
`tests/unit/experiment/test_primitive_health.py` locks the split.

## How this is less effort, and does more

| Old route | New route | Saving / gain |
|---|---|---|
| One L0 cell per composed primitive (≈64 cells) | **Rung 0 for all 75** (compose + one dry step), then **one L0 cell per family** (6) | ≈10× fewer cells; covers *all* primitives, not only composed |
| 12 family bases × 75 primitives for readiness | The declared family bases once; domains from the harvested schema | Same answer, 25 s CPU |
| 57 knobs × families in the optimizer | **5 cells**, one per family, one varied knob | ≈10× less; the optimizer's defect surface is candidate/store/heartbeat |
| New locks per finding | None: rung 0 is the gate | No process overhead |

Rung 0 caught and closed **nine** real defects (below) with zero cells, and
the family cells caught the backprop rung's step parity (P3b), so the
expensive layer only needs family coverage. Lower dimensionality is the base
box itself (`hidden_dim=128`, one hidden layer); that is the declared base,
not a benchmark.

## State at handoff (2026-12-03, complete; backprop rung parity closed)

- Census: 75 primitives; **66 composed**; **57 laddered**; 9 composed/no
  numeric knob; **9 refused by a named rule**; 3 dynamics steps with no
  measured ceiling.
- HPO readiness: **57/57** laddered knobs have a declared sweep domain;
  **66/75** primitives compose in ≥2 declared families; **0** single-family.
- Health: rung 0 for all 75 — 66 composed, 9 refused by their census rule,
  0 crashed, 0 defective. One L0 cell per family — **6/6 measured at
  rung 1**, the backprop rung attached in every cell (vision 0.031,
  sequence 0.052, graph 0.114, continual 0.125, lm 0.0076,
  neuromorphic 0.031; diagnostics, not claims).
- P4: 5 proposed = 5 stored = 5 progress lines.
- Matched pilot, fixed inverse vs `gradient` (4 cells at L0/L1, 259 s):
  L0 0.7206 vs 0.9597, L1 0.8725 vs 0.9779, direction −0.1054 — a
  **coordinate**, recorded in `TODO115.md` P6 and
  `results/todo118/pilot_fixed_inverse_vs_gradient.json`. The claim is not
  launched.
- Instrument fixes landed: family geometry keys filtered by
  `allowed_geometry_keys`; a filtered key is reported in `dropped`, not
  refused; `rung_zero` dry-steps every credit; the health probe reports a
  census refusal as its own row (75 rows), and `--family` runs the family's
  declared base box (6 cells); `--rung0-only`, `--family`, `--primitive`,
  `--dry-run`. The backprop rung reproduces the composed step: the pseudo-
  gradient sign, the weights-only bias contract, the update rule's
  global-norm clip, and the coordinate's own `step_size` (P3b).
- Commits: `e24845dc`, `6b7d7ee8`, `f65b1f47`, `0d25221a`, `7f1ac19e`,
  `cb3a6cbf`, `ab954582`, `727cef1e`, `4ac699db`, `8319ce92`, `e3c93a7d`,
  `d5c8d567`, and the P1–P5 commit.
- Gates: 329 unit/experiment + ladder passed; 8 census tests; 40 targeted
  family/temporal/geometry tests; ruff/pyright clean on changed files.
  `test_thermodynamic_contrast` now passes (its stale fixture was rebuilt,
  P3c; 38 core/ontology tests). `cl_runner` is GPU-contention flaky and
  passes standalone. The long capability suite (20 min) passes 72/75; its
  3 × 300 s timeouts (`state_dynamics.lazy/diffusion/predictive_settling`)
  are 4-worker compile contention and pass standalone (`lazy` 41 s).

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
1). Measured: 6/6, no skipped family, every cell at rung 1 (the backprop rung
attached after step parity). A primitive that fails only here needs its own
base box, not a per-primitive sweep.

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
  those cells until its step parity is fixed; training is unaffected.

Gate: each row is measured or a declared capability with its test; no crash.

### P3b — The backprop rung reproduces the composed step (done, 6 cells)

The two declared-capability cells (vision, continual) were the backprop rung
failing step parity, not an unsupported backend. Three instrument defects,
closed at their source:

| Defect | Close | Where |
|---|---|---|
| the parity probe flattened a 1-D class-index target to `[B, 1]`; the rung read it as a dense one-hot row and cross-entropy raised `0D or 1D target tensor expected, multi-target not supported` | keep a 1-D target 1-D; flatten only a spatial target | `experiment/kernel/evaluate.py::_parity_probe` |
| `train_step` used `target - p` (ascent), and updated biases the reference never trains (the declared weights-only contract) | `p - target`; gate bias updates on `train_biases` | `acceleration/backprop_kernels.py` |
| `kernel_config_of` divided the backprop `step_size` by 20 for a "reference uses Adam" that is false (the update is euclidean), and carried neither `train_biases` nor `grad_clip`; the continual reference clipped a 2.06-norm gradient to 1.0 | use the update's own `step_size`; carry `train_biases` and `grad_clip`, and clip the weight gradients as the update rule does | `acceleration/coordinate.py`, `acceleration/backprop_kernels.py` |

Measured: vision and continual attach (cos 1.000 / 0.9999; max |Δ| 2.0e-4 /
6.5e-5 against the gate's 1e-3), and all six family cells run at rung 1 with
no `keeping the reference rung` warning.

Lock: `tests/property/test_backprop_step_parity_lock.py` compares one rung
step to autograd descent with and without biases, locks the default
weights-only bias contract, and keeps the probe's class-index target 1-D.

Residual: the vision rung's gradient magnitude is 12% above the reference
(cos 1.000, within the gate's 1e-3 delta tolerance). The direction is exact,
so a claim may proceed; revisit only if a claim's kernel rung diverges in
training.

### P3c — The stale unit fixture (done)

`tests/unit/core/test_ontology.py::test_thermodynamic_contrast` failed at
HEAD: its free/nudged states carried two activations for two learnable weights,
so the credit refused to skip the second rule by name (`no contrast rule for
learnable weight '2.weight'`). The fixture now carries the stack's input
activation and expects one pseudo-gradient per learnable weight; 38
core/ontology tests pass. The refusal is the contract working, not a defect.

### P4 — Exercise the optimizer (done, 5 cells, no claim)

`scripts/probes/optimizer_health.py` proposes one cell per family (one varied
axis, two primitives) from `iter_candidates`, composes and trains it once at
L0, writes its record through `record_sink` (creating the run) and one
`progress_writer` line. Measured: 5 proposed = 5 stored = 5 progress lines.

### P5 — Record and hand off (done; one artifact defect closed in the re-run)

Each defect is recorded in the module that owns it and in this file; commit.
P3b's measured defect demanded a lock. The 2026-12-04 re-run found a second:
the family cells overwrote the census artifact (`primitive_health.json`); the
modes now write `primitive_health.json` and `family_health.json`, with one
test locking the split.

## Remaining work (next session)

P0–P5 are closed and reproduce (2026-12-04). What is left is one decision
and three named gaps; none is an instrument defect.

- **Choose the next question — the plan's only open decision.** The fixed
  inverse vs `gradient` pilot is a coordinate (L1 0.8725 vs 0.9779, direction
  −0.1054, 259 s for four cells; `TODO115.md` P6 records it). Do not launch
  that claim: the P6 claim is against the transpose walk. `TODO115.md` names
  the candidate: `local_goodness` `readout_error`, a declared boolean whose
  law carries the target (L1 best 0.8417). Its ladder is a coordinate
  (TODO117), so a claim needs a new declared axis, one **positive** pilot
  cell and its own pre-registration. Nothing is launched here.
- **Named gaps — measured work only.** 9 primitives have no legal family
  base box (each row carries the space's rule), and 3 dynamics steps have a
  numeric `step_size` with no measured ceiling (`energy_minimization`,
  `instantaneous`, `lazy`). Closing one needs its own measured pilot that
  names the box or the bound; do not invent either and do not add a
  `STABILITY_CEILINGS` row from a guess.
- The backprop rung reproduces every family base box's step (P3b); a claim
  that uses it may treat rung 1 as measured, not declared.
- Watch the vision rung's 12% magnitude residual (P3b): it is inside the
  gate's 1e-3 delta tolerance; a claim's training divergence would promote
  it.
- Locks: one exists because a measured defect demanded it
  (`tests/unit/experiment/test_primitive_health.py`); add no others.

## Budget (measured)

- P0: 23 s CPU.
- P1: 9 s GPU, 75 primitives, no cell.
- P2: 6 cells, ~25 s including dataset loads.
- P3: static, no pilot spent (closed at rung 0).
- P3b: 6 family cells, ~15 s (no new cell beyond P2's six).
- P3c: 9 s CPU, static fixture.
- P4: 5 cells, ~1 min.
- P6 matched pilot: 259 s, four cells (L0/L1 × 2 arms), no claim spent.
- Re-run 2026-12-04: 23 s census CPU, 9 s rung 0, 7 s six families,
  13 s optimizer, 62 s unit/property gates.
- Total < 3 min on one GPU; no rung-3 cell.

## Fresh-session handoff

**First action.** Run the five commands above. All pass as of
2026-12-04 (re-run; the 2026-12-03 values reproduce). The census writes
`results/todo118/primitive_health.json` (75 rows) and the family cells write
`family_health.json` (6); neither replaces the other. To reproduce one
finding, run `primitive_health.py --primitive <name> --rung0-only` or
`--family <family>`.

**Read.** `TODO117.md` (rungs 0–2, `comp ladder`), this file,
`AGENTS.experimenting.md` (rungs, claim hardening), `computronium/
experiment/execution/primitive_census.py`, `computronium/experiment/
execution/claim_box.py` (`compose_box`, `refuse_phantom_box`),
`computronium/experiment/kernel/compose.py` (`allowed_geometry_keys`
filter, label channel), `scripts/probes/primitive_health.py`,
`scripts/probes/optimizer_health.py`, `tests/property/
test_backprop_step_parity_lock.py`.

**Do not.** Do not run one L0 cell per primitive (rung 0 catches those
defects). Do not chase results or kinds of results; they are byproducts. Do
not invent a ceiling or a knob. Do not write a new lock unless a measured
defect demands it. Do not spend a rung-3 cell.

**Next.** Do not run the fixed-inverse-vs-`gradient` claim: its pilot is a
coordinate (L1 −0.1054). The one open decision is the question; the plan's
candidate is `local_goodness` `readout_error` (see Remaining work), and it
needs a positive pilot and a pre-registration before any claim. The backprop
rung reproduces every family base box's step, so rung 1 is measured there.
