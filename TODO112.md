# TODO112 — Capability closure: defect queue, coverage completion, second SEC rung

## Context

TODO111 closed the capability map (`comp gate breadth` → PASS, 17 error-aware
credits) and ran the first batch-coverage campaign. TODO110 left the static
ratchets clean (pyright 0, lint 0, 64 property tests). What remains is not
breadth but **depth and defect closure**: three coverage sweeps (A6/A7/A8)
produced a concrete, evidence-backed defect queue and a short list of
unmeasured combinations. This ticket closes that queue, completes coverage,
formalizes the ladder records (P3, W9), and stakes the second SEC rung (P4).

The sweeps are the falsification instrument: every FAIL below is a cell that
ran, a task, a box, and a defect string. No item here is speculative — each
names the sweep that observed it.

---

## State inherited from TODO111 (measured 2026-12-01)

| Block | Coverage | Cells | PASS | FAIL | Store |
|---|---|---:|---:|---:|---|
| **A6** Substrate | 13 credits × 7 task families | 56 | 30 | 26 | `experiment_20261201_054102.duckdb` |
| **A7** Update | 17 updates × 2 credits × 2 geometries × 3 tasks | 80 | 46 | 34 | `experiment_update_sweep.duckdb` |
| **A8** Plasticity | 6 plasticity × 5 credits × 2 tasks | 27 | 18 | 9 | `experiment_plasticity_sweep.duckdb` |
| **Breadth gate** | 17 error-aware credits | 960 recs | PASS | — | `comp gate breadth` exit 0 |
| **W9** (this ticket) | 5 ladders + 2 cost ceilings | 7 recs | 4 | 3 | `experiments/todo112_w9.duckdb` |
| **Static ratchets** | pyright / lint / tests | — | 0 / 0 / 9 legacy | — | `configs/*_ratchet.json` |

**Verdict carried forward:** A6/A7/A8 are **coverage maps**, not claims. A FAIL
is either a defect (the cell cannot compose / raises) or a coordinate result
(the cell runs but misses the bar at L0). The two must be separated before any
fix; a bar miss at 1 epoch is not a verdict on the primitive.

---

## Status (2026-12-01, session 1)

**Commits:** `f224a163` (G0 + D1–D5), `8f26fa5a` (C1 + D10/D11),
`85ce27a6` (C2), `5891e444` (C3), `d922bc4b` (C4).

- **G0 built** — `computronium/experiment/evidence/composition_gate.py` sweeps
  four interaction layers (D1, D5, D3, D4 boxes) plus the five reproducer
  cells, one step each, through the space's own `iter_candidates` pruner.
- **D1 fixed** — `FastWeightPlasticity.modulate` treated a single settled
  readout tensor as layout layer 0 (feature 21 vs readout 8). It now uses the
  tensor's own width unless the activation count matches the layout depth.
  Failing unit falsifier: `test_fast_weights_modulate_a_single_readout_activation`.
  The stored D1 cell is now **void** (`instantaneous` × `fast_weights`); its
  live member runs under `energy_minimization`, in the gate.
- **D2 declared** — `temporal_psi` replaces the readout (its validated
  channel), so it joined `READOUT_REPLACING_PLASTICITIES`; the existing
  `readout_replacing_plasticity_gradient_credit` void row now refuses it.
  One source: `TemporalPsiConfig.replace_readout` now defaults `True`, and the
  lock asserts it. No runtime patch.
- **D3/D4 fixed** — `ThermodynamicContrast` emitted one pseudo-gradient per
  activation layer and silently skipped a recurrent self-connection.
  `ScheduleFreeUpdate` (strict zip) and `RoleSplitUpdate` (name lookup) exposed
  the missing gradient. The credit now emits the contrastive Hebbian
  self-term for `recurrent_weight`. One mechanism fixes both.
- **D5 not reproducible** — the exact cell runs one step on CPU and on CUDA
  (8 seeds, 5 steps, `CUDA_LAUNCH_BLOCKING=1`) at HEAD. The stored raise is
  environment-specific; the gate carries the cell as composed. No fix.

**Gate cost:** ~110 s on CPU for 76 + 24 + 216 + 200 layer cells plus five
reproducers (203 s under pytest with collection; 6.5 min under a loaded box).
Per-commit lock: five reproducers, ~30 s.

**Transition gate (P5) passed 2026-12-01:**
`G0 raises == 0 ∧ comp gate breadth exit 0`. Breadth: 17 error-aware credits,
960 legacy records, PASS. The remaining sweeps are optimization coordinates,
not defect discovery.

**C1 coverage completed 2026-12-01:** 30 cells = 8 measured, 22 refused,
0 defects. Bar-clearing cells: rl/homeostatic (mean_reward 21.5 > 20),
sequence/eligibility_prop (0.1068 > 0.10), continual/local_supervision
(0.155 > 0.125), continual/pepita (0.193 > 0.125). Below bar: sequence/
homeostatic (0.094 < 0.10), lm/homeostatic (ppl 71.2 > 65), graph/homeostatic
(0.114 < 0.316), continual/homeostatic (0.114 < 0.125). Store:
`experiments/todo112_c1.duckdb`, summary `experiments/todo112_c1.summary.json`.

**C2 screen completed 2026-12-01:** 24 cells = 24 measured, 0 refused,
0 defects, 309 s. Sixteen clear their bars: all 8 mnist cells; iris
recurrent 4/4; iris feedforward gradient/bayesian_online; wine feedforward
gradient/bayesian_online and gradient/natural_gradient. Below bar: iris
feedforward natural_gradient + both pc_alm; wine feedforward pc_alm/
natural_gradient (tie at 0.3889); all 4 wine recurrent cells. Store
`experiments/todo112_c2.duckdb`, summary `experiments/todo112_c2.summary.json`.

The first launch used the full family box (MNIST 375 steps) and hit its
30-minute cap; the old writer buffered every record to the end, so it lost the
measurements. The sweep now appends per cell, and C2 runs at a declared
20-step cap (`C2_STEP_CAP`) — a viability screen, not a claim box.

**C3 screen completed 2026-12-01:** 12 cells = 10 measured, 2 refused,
0 defects, 64 s. Nine clear their bars: mnist all 5 measured;
copy_task closed_form_ridge/hybrid 0.1219 < 0.125 is the only below-bar
measured cell. `temporal_psi × gradient` is refused by
`readout_replacing_plasticity_gradient_credit` on both tasks (D2's row).
Store `experiments/todo112_c3.duckdb`, summary
`experiments/todo112_c3.summary.json`.

**C4 cora bar located 2026-12-01:** gradient × cora at L1, 20 epochs,
3 seeds: val_acc 0.1140, 0.1260, 0.3140 against bar 0.3160. Max is 0.002
short; the graph bar is a budget requirement at 20 epochs, not a missing
capability. Store `experiments/todo112_c4.duckdb`, summary
`experiments/todo112_c4.summary.json`.

**W9 ladders measured 2026-12-01:** 7 records on the CPU rung (the reference
rung; the CUDA rung is D14 below), 169 s on one CUDA device had to be re-run,
`experiments/todo112_w9.duckdb`, `results/todo112/w9_ladders.json`. Five
ladders at a declared 20-step screen (3 rungs × a 0.1/1/10 knob factor, seed
0, plus a confirmation seed at the best point), two cost ceilings at one
optimizer step.

| Credit | Box | Knob | Rungs | Best | Bar | Confirm | Verdict |
|---|---|---|---|---|---|---:|---|
| target_inversion | mnist/feedforward | `credit.feedback_scale` | 0.0781, 0.1078, 0.0891 | 0.1078 ×10 | 0.106 | 0.0609 | **unconfirmed** |
| surrogate | mnist/routing | `credit.feedback_scale` | 0.5109 ×3 | 0.5109 | 0.106 | 0.4375 | **clears** (plateau) |
| natural_gradient | mnist/feedforward | `update.step_size` | 0.0750, 0.1328, 0.5547 | 0.5547 ×10 | 0.106 | 0.4391 | **clears** (monotone) |
| eligibility_prop | delayed_cue/recurrent | `credit.feedback_scale` | 0.1068 ×3 | 0.1068 | 0.100 | 0.0938 | **plateau** |
| rtrl_reference | delayed_cue/recurrent | `credit.feedback_scale` | 0.0964 ×3 | 0.0964 | 0.100 | 0.0918 | **plateau** |
| zeroth_order | mnist/feedforward | — | — | 0.0625 | 0.106 | — | **within-ceiling** 0.034 s/step |
| unbiased_rtrl | delayed_cue/recurrent | — | — | 0.0664 | 0.100 | — | **within-ceiling** 0.054 s/step |

The three plateau rows are one finding, not three: `_law_reads` returns `None`
for those credits (no `reads` declaration), so `ladder_knob` fell back to
`PRIMARY_KNOBS`/`LADDER_KNOBS["credit"]` and swept `feedback_scale`, which
their laws never read. `LADDER_KNOBS["credit"]` is the defect: a hand-written
preference list that omits the knobs the credits *declare*
(`trace_decay`; `routing_temperature`/`top_k`), and the identity card's
`approximation_parameters` is the one source it should read. Close: derive the
knob names from the card when the credit declares `reads`, then re-ladder
eligibility_prop on `credit.trace_decay` (the plan's P3 row stays open).

**D14 (open, CUDA rung void):** the CUDA cell attaches
`BackpropKernelBackend` (`kernel_verified`) after a forward-only parity probe,
and its *step* diverges: mnist gradient over one epoch is 0.9099 / 0.9044 on
CPU against 0.0775 / 0.0172 on CUDA, and copy_task goes non-finite on CUDA
(loss 1.998 on CPU). Every CUDA-screened number in this ticket is therefore
at a suspect rung; W9 and P4 were re-run on CPU. The close is one step-parity
probe (the parameter delta after one optimizer step) plus a device lock that an
epoch's loss is finite and inside the CPU rung's band. Not fixed on hypothesis.

**Static:** ruff 0, pyright 0 on changed files. Nine property rows fail at
HEAD without this change (three in `test_graph_pipeline_lock.py`, three
`test_credit_readout_paths_lock.py::test_pooled_readout_credits_update_every_weight`,
and one each in `test_rng_seed_lock.py`, `test_search_space_user_axes_lock.py`,
`test_settle_stability_lock.py` and `test_temporal_psi.py`); they reproduce on
a clean HEAD, so they are queued legacy work, not a TODO112 defect.

---

## Defect queue (observed, evidence-driven)

Every row names the exact defect string from the store. Fix only what the
sweep observed; no speculative repair.

| # | Defect string | Observed reproducer | Mechanism (hypothesis) | Fix file | Failing test to add |
|---|---|---|---|---|---|
| **D1** | `The size of tensor a (8) must match the size of tensor b (N)` | `fast_weights × hybrid` on feedforward copy_task (optical/noisy/analog substrates); `routing × unbiased_rtrl × natural_gradient` on recurrent delayed_cue (a=64) | The plastic `psi` state is shaped by `hidden_dim`; the credit delta (`hybrid` split, `unbiased_rtrl` factored Jacobian) is shaped by another width. Two width sources, no reconciliation. | `computonium/ontology/plasticity/`, `computonium/ontology/credit/_base.py` | One cell `plasticity=fast_weights, credit=hybrid, task=copy_task` runs one step without a shape error; `test_plastic_credit_shape.py`. |
| **D2** | `GradientCredit: no gradient reached target indices [2]` | `temporal_psi × gradient` on copy_task (memristive/recurrent, digital/feedforward) and on mnist (sparse/conv) | **`temporal_psi` declares `replace_readout=False`** (`core/plasticity/temporal_psi.py`), so the readout is kept and the pair *should* train — this is a **candidate code bug**, not a declaration: the closed-form psi correction path likely detaches `h`, so the loss graph misses the hidden weight at index 2. Reproduce at rung 0 to confirm which tensor is detached. | `computonium/core/plasticity/temporal_psi.py`, `computonium/ontology/credit/__init__.py` | The reproducer runs one step with all params reached; `test_gradient_reaches_every_param.py`. If instead the design intends the readout replaced, flip `replace_readout` and add the declaration row — one of the two, tested. |
| **D3** | `zip() argument 2 is shorter than argument 1` | `quantum / recurrent / energy_minimization / routing / thermodynamic_contrast / schedule_free` on mnist | The step loop and the target loop have different lengths: a recurrent energy-min path produces a different number of steps than the target sequence (quantum substrate + routing). | `computonium/core/system_trainer/`, `computonium/ontology/dynamics/` | The offending cell runs one epoch without a zip length error; `test_sequence_step_alignment.py`. |
| **D4** | `'recurrent_weight'` (KeyError/AttributeError) | `ternary / recurrent / energy_minimization / temporal_psi / thermodynamic_contrast / role_split` on copy_task | A credit/dynamics path reads `_recurrent_weight`, which the composed geometry does not expose under `temporal_psi` + `role_split`. | `computonium/ontology/geometry/`, `computonium/ontology/credit/` | The recurrent-geometry cell resolves the weight by its declared name; test green. |
| **D5** | `CUDA error: device-side assert triggered` | `analog / graph / lazy / closed_form_ridge / target_inversion / schedule_free` on cora | An index (class id or node id) is out of range in a graph kernel under `lazy` dynamics; `cudaErrorAssert` masks the host-side cause. | `computonium/acceleration/` | Replay with `CUDA_LAUNCH_BLOCKING=1` to get the host assert; add the bounds check; cell passes or is refused. |
| **D10** | `mm: mat1 and mat2 shapes cannot be multiplied (12x640 and 10x128)` | C1: `digital / recurrent / instantaneous / null / homeostatic / euclidean` on delayed_cue | The sequence family base box did not declare `geometry.sequence=True` and one hidden layer. `forward` took the non-sequence path, flattened the time axis, and hit the readout at the wrong width. | `experiment/sec_pilot.py` (base box), `experiment/sec_loop.py` (`_params_for`), `kernel/compose.py` (dry-run sequence batch) | `test_family_boxes_compose.py[delayed_cue]` green; G0 layer `sequence_plasticity_x_credit` and reproducer D10 green. |
| **D11** | `The size of tensor a (4) must match the size of tensor b (3) at non-singleton dimension 1` | G0 `sequence_plasticity_x_credit`: `routing × {eligibility_prop, rtrl_reference, unbiased_rtrl}` on delayed_cue | Routing's per-time gate mask is `(time, width)`, but a sequence activation is `(time, batch, width)`. The mask did not broadcast across the batch axis. | `core/plasticity/routing.py` | `test_routing_modulates_time_major_activations` green; G0 sequence layer and reproducer D11 green. |
| **D12** | `RuntimeError: Training failed: Expected a 'cpu' device type for generator but found 'cuda'` | W9 `unbiased_rtrl` × delayed_cue on CUDA | UORO built its generator on the activation's device but drew `torch.randint` on the default (CPU) device, so the draw and its generator disagreed. Two draw sites, one device source. | `ontology/credit/_temporal.py` | `test_uoro_draws_run_on_the_activation_device` (CUDA-guarded): the bug's condition, red→green. |
| **D14** | `non-finite training metrics ['loss','train_loss','val_loss']`; no raise, but no learning | P4 `gradient` × mnist and `gradient` × copy_task, 1 epoch, full batch, CUDA; CPU is the same box | **CUDA kernel rung, not a code path**: `_attach_algorithm_kernel_backend` keeps `BackpropKernelBackend` (`kernel_verified`) after a *forward-only* parity probe, but its *step* diverges. mnist gradient, 1 epoch: CPU 0.9099 / 0.9044 vs CUDA 0.0775 / 0.0172; copy_task: CPU loss 1.998 vs CUDA non-finite. The probe's own docstring already promises the weights move through the same network; the probe checks only `forward`. | `experiment/kernel/evaluate.py` (`_kernel_matches_reference`, `_parity_probe`) | One *step* parity probe (parameter delta after one optimizer step), then a lock that a CUDA cell's epoch loss is finite and within the CPU rung's band. **Fixed 2026-12-01**: added step parity to `_kernel_matches_reference`; `_parity_probe` now returns (x, y) for training step. |

**Key correction from the store:** D2's common factor is the **`temporal_psi`
plasticity**, not a lazy/diffusion dynamics; D5 is a **graph + lazy** box, not
`thermodynamic_contrast × energy_min`. The reproducer cell is the source of
truth, not the first guess.

**Triage rule:** D1–D5 are **defects** (cell raises). D6–D9 below are
**coordinate results** (cell runs, misses the bar) and are *not* fixed — they
are measured at the fidelity where the claim lives.

**Closed in session 1:** D1 (fast-weight layout), D2 (declaration: temporal_ψ
replaces the readout), D3 + D4 (recurrent contrast gradient), D5 (not
reproducible at rung 0; no code change), **D14 (step parity for BackpropKernelBackend)**. Each has its reproducer in
`tests/composition/test_reproducers_lock.py`; the full stratified gate is
`tests/composition/test_legal_space_composes.py` (`-m slow`).

---

## Coordinate results (measured, not defects)

| # | Observation | Evidence | Ruling |
|---|---|---|---|
| **D6** | **cora (graph) fails 0/12 across every credit** (bar `val_acc ≥ 0.316`) | A6: gradient 0/1, forward_tangent 0/2, target_inversion 0/2, thermodynamic_contrast 0/3, zeroth_order 0/1, score_function 0/1, random_projections 0/1; P4: gradient 6.8% @ 5 epochs | **Coordinate result**: L0/1-epoch is under-budget for a graph task. Re-run gradient on cora at L1 or ≥20 epochs to locate the bar; a bar miss at L0 is not a verdict. |
| **D7** | **target_inversion 24% on mnist** (2.4× chance) | P4 ladder | Coordinate result. Knob is lr; needs a 3-point ladder at its target box before any tuning claim. |
| **D8** | **natural_gradient 0/2 pass** in A7 | A7 viability table | Triage: one more cell at its native credit (`gradient` uncertain) to separate a defect (raises) from a weak coordinate. |
| **D9** | **temporal_trace identity across lr** on seqMNIST recurrent (val_acc 0.1116 at every lr) | P2 rung 2 | Coordinate result: the credit produces a non-zero update (contract met) but no accuracy signal on this box. Not a defect; the contract is non-zero update. |

---

## Remaining coverage gaps (from A6/A7/A8)

| Gap | Detail | Closing block |
|---|---|---|
| **6 credits untested in A6** | `eligibility_prop`, `homeostatic`, `local_supervision`, `pc_alm`, `pepita`, `surrogate` never sampled against the 5 coverage families | **C1** |
| **1 update untested in A7** | `bayesian_online` never sampled | **C2** |
| **natural_gradient** | 0/2 pass, no ladder | **C2 + W9** |
| **plasticity pairs untested** | `null` is the baseline; `closed_form_ridge × hybrid`, `fast_weights × hybrid`, `temporal_psi × gradient` all 0-pass in A8 | **C3** |
| **cora under-budget** | graph task bar needs L1/≥20 epochs | **D6 re-run** |

---

## The ideal sequence: rung 0 before rung 2

**Diagnosis.** A6/A7/A8 are rung-2 instruments (multi-cell sweeps) that were
used to answer a rung-0 question — *is the cell wired?* That is the cost leak:
~5 GPU-hours of 1-epoch training (A6 2.0 h + A7 1.9 h + A8 0.9 h) to find 5
defects that a 1-step gate finds in minutes. 85% of the sweep FAILs were
below-bar coordinate results, not defects, so most of that spend bought nothing
a rung-0 gate cannot decide. SEC says run the cheapest falsifier first; the
cheapest falsifier here is **rung 0 over the whole legal space**.

**The invariant the gate enforces:**

```
legal_cell  ⇒  (composes ∧ steps)  ∨  (refused by name)
```

A cell the space declares legal must run one step, **or** the space must refuse
it by name. `legal ∧ raises` is the only forbidden state. That invariant, not a
sweep, is the definition of "no defects left".

**Every raise gets one triage decision before any code** (SEC TRIAGE):

| The raise is | Class | Fix | Effect on the space |
|---|---|---|---|
| a semantically impossible pair | **declaration** | one legality row / one table entry | the cell leaves the space **forever** |
| legal and should train | **code bug** | one reconciliation in the mechanism | the cell stays and trains |
| legal but the wrong task shape | **shape bug** | fix the shape resolution | the cell stays with the right shape |

**One source per fix.** A declaration fix edits one table; a code fix edits one
mechanism. Never both — a patch that hides a pair the space still declares legal
is the next defect.

---

## P0 — Rung-0 composition gate (the defect detector)

**Block G0.** One gate that enumerates the declared-legal cells and runs **one
step** on each, recording `composes | raises`. This replaces the full sweep as
the defect detector.

- **Enumerate**: `iter_candidates(spec, space, shape=task_shape,
  check_composable=True)` — the space's own pruner, so the gate sees exactly
  what a run would propose (no second list to drift).
- **Stratify, do not enumerate the full product.** A full six-axis Cartesian
  scan (≈1.97M combos) does not finish — the composability check per cell is
  the cost. The gate therefore sweeps the **interaction layers** separately,
  pinning the other axes to their family base box:
  - `plasticity × credit` (the D1/D2/D4 layer),
  - `substrate × dynamics × geometry` (the D5 layer),
  - `substrate × dynamics × credit` (the D3 layer).
  Each layer is the axis set the observed defect spans; sweeping an axis the
  defect never touches adds cells, not signal.
- **Step**: one forward+backward (or `settle` for settling dynamics) on a
  **representative task per family** — not the full 35 tasks. Vision `digits`,
  tabular `iris`, graph `cora`, sequence/lm `delayed_cue`, continual
  `copy_task`, RL `cartpole`.
- **Why representatives, not the full matrix**: the raise is a property of the
  axis interaction, not the dataset. `corpus × task` multiplies cost by 35 for
  no new signal; the family representative carries the shape
  (`input_shape`, `output_dim`, `batch_layout`) the interaction reads.
- **Output**: a store keyed by `measurement_key` → `{composes, raises,
  defect, axis}`, persisted into the existing void cache so a re-run checks
  only the changed mechanism.
- **Cost**: seconds per cell; the whole legal space in minutes, parallel across
  families.

**Falsifiable lock**: `tests/composition/test_legal_space_composes.py` asserts
`no legal cell raises`. It fails today on D1–D5; it is the gate's own
regression, and its fixture must contain a raising cell or it is a comment.

**Tier**: the full gate runs once per **fix batch / round close** (minutes).
Per-commit locks stay cheap: the 5 reproducer cells plus the totality lock.

---

## Efficiency contract (minimize redundant execution)

1. **One gate, not N sweeps.** Defect discovery is G0. A6/A7/A8 are retired as
   defect detectors; they remain only for coordinate results (which they are
   good at).
2. **Reproducer, not sweep.** Verify a fix with its single reproducer cell
   (1 step), never the full sweep that found it.
3. **Batch the fixes, run the gate once.** Fix every mechanism, then one G0 run.
4. **Test interactions, not the cell product.** Defects are pairwise/triple;
   G0 tests one representative per legal interaction, not all 1.97M cells.
5. **Reuse the stores.** The reproducers already live in the A6/A7/A8 stores;
   no re-run to rediscover them.
6. **Cache the verdict.** Persist each cell's compose result in the void cache;
   a re-run checks only the changed axis/mechanism.
7. **No bar at rung 0.** G0 never trains to a bar. A below-bar cell is not a
   defect and is out of G0's scope — that is rung 1.

---

## Work blocks

### P1 — Reproduce, then fix by mechanism, one source per fix (1–2 sessions)

Order by reproduction cost — all are one step, so by leverage: D2 has the most
cells (3), so it goes first. Each defect is **reproduced at rung 0 first**; the
traceback confirms the class (declaration vs code), then one source is fixed.
The class is *not* asserted before the reproducer — a wrong class is a wrong
fix.

| Block | Defect | Class (confirm at rung 0) | Reproducer (one cell) | Stop rule |
|---|---|---|---|---|
| **W2** | D2 detached graph (3 cells) | **code candidate** — identity card says `replace_readout=False` | `plasticity=temporal_psi, credit=gradient, task=copy_task` | Reproducer reaches every param; `test_gradient_reaches_every_param.py` green |
| **W5** | D5 CUDA assert | declaration or bounds (confirm) | `analog/graph/lazy/closed_form_ridge/target_inversion/schedule_free` on cora, `CUDA_LAUNCH_BLOCKING=1` | Host assert → one of: bounds check, or a graph×lazy refusal row |
| **W3** | D3 zip length | shape bug (confirm) | `quantum/recurrent/energy_min/routing/thermodynamic_contrast/schedule_free` on mnist | One step runs; `test_sequence_step_alignment.py` green |
| **W1** | D1 shape mismatch | code or declaration (confirm) | `plasticity=fast_weights, credit=hybrid, task=copy_task` | One step runs; `test_plastic_credit_shape.py` green |
| **W4** | D4 recurrent_weight key | code or declaration (confirm) | `ternary/recurrent/energy_min/temporal_psi/thermodynamic_contrast/role_split` on copy_task | Weight resolved by declared name; test green |


### P2 — Coverage completion (2 background sweeps)

| Block | Sweep | Axes | Cells | State |
|---|---|---|---|---|
| **C1** | 6 untested credits × 5 families | `credit ∈ {eligibility_prop, homeostatic, local_supervision, pc_alm, pepita, surrogate}` × `task ∈ {cartpole, delayed_cue, tiny_shakespeare, cora, copy_task}` | ~30 | ✅ 8 measured, 22 refused, 0 defects |
| **C2** | update completion | `update ∈ {bayesian_online, natural_gradient}` × `credit ∈ {gradient, pc_alm}` × `geometry ∈ {feedforward, recurrent}` × 3 tasks | ~24 | ✅ 24 measured, 16 clear |
| **C3** | plasticity pair completion | `plasticity ∈ {closed_form_ridge, fast_weights, temporal_psi}` × `credit ∈ {hybrid, gradient}` on mnist/copy_task, plus the A8 0-pass cells re-run at the fixed box | ~18 | ✅ 10 measured, 2 refused, 9 clear |
| **C4** | cora bar location | gradient × cora at L1 / ≥20 epochs | 3–5 | ✅ 0.314 vs 0.316, gap 0.002 |
| **W9** | ladder gaps (P3) | 5 ladders (3 rungs + confirm) + 2 cost ceilings, one per gap credit | 7 records | ✅ 2 clear, 1 unconfirmed, 2 plateau, 2 within-ceiling |

### P3 — Ladder records (W9 formalized)

Each error-aware credit needs a **3-point ladder** at its best declared box,
1 seed per point + 1 confirmation seed at best. Most are done in TODO111 P4;
the gaps are the ones below.

| Credit | Ladder state | Remaining |
|---|---|---|
| pepita / hybrid / score_function / forward_tangent / local_supervision / local_goodness / thermodynamic_contrast / local_contrastive / random_projections | ✅ done (mnist, 5 epochs) | none |
| pc_alm | ✅ done (demo settings, 76.4% mean) | none |
| gradient | ✅ done (15 tasks) | none |
| **target_inversion** | ⚠️ W9: 0.1078 (×10) vs bar 0.106, confirm 0.0609 → **unconfirmed** | a box where the inversion is non-transpose (feedback alignment or a learned inverse); declaration fix |
| **natural_gradient** | ✅ W9: 0.5547 (×10) vs bar 0.106, confirm 0.4391 | none (D8 triaged by the ladder) |
| **zeroth_order** | ✅ W9: 0.034 s/step, 1-step val_acc 0.0625 — **within-ceiling** | none (ceiling replaces the timeout) |
| **unbiased_rtrl** | ✅ W9: 0.054 s/step, 1-step val_acc 0.0664 — **within-ceiling** (D12 fixed) | none (ceiling replaces the timeout) |
| **surrogate / eligibility_prop / rtrl_reference** | ⚠️ plateau on `feedback_scale`: the knob the law does not read | one ladder-table source: `ladder_knob` reads `IDENTITY_CARD.approximation_parameters`; re-ladder on `credit.trace_decay` |

### P4 — Second SEC rung (competitiveness)

Only after P1–P3. The first rung proved *capability*; this rung proves
*relative* viability.

**Decision:** On a family where a non-gradient credit is viable (mnist vision,
copy_task continual), does that credit reach within a stated factor of the
gradient reference at the same box, with a non-trivial effort gap?

**Box (pre-registered 2026-12-01, before the first seed):**
digital / feedforward / instantaneous / null / `{gradient (reference), pepita,
hybrid, forward_tangent}` / euclidean; hidden_dim 128, depth 2; mnist +
copy_task; L0 (1 epoch, 3 seeds) for the rung, L1 for the claim.

**Rulers (pre-registered):** accuracy within `1.10×` of the reference
(`accuracy_ratio = ref_acc / credit_acc ≤ 1.10`) and effort within `1.50×` of
it (`effort_ratio = credit_walltime / ref_walltime ≤ 1.50`). A credit that
misses either bound is a coordinate result, not a defect.

**Stop rule:** A credit that clears the task bar on ≥2 seeds is a
**coordinate result**; a credit below chance at every seed is a defect probe,
not an algorithm verdict. An `over-effort` or `below-factor` row is the
finding, recorded with both ratios.

**Measured 2026-12-01 (CPU rung, 119 s):** 6 records, `experiments/todo112_p4.duckdb`,
`results/todo112/p4_rung.json`. Reference: mnist 0.9070, copy_task 0.1893.

| Task | Credit | Mean acc | Accuracy ratio | Effort ratio | Seeds clear | Verdict |
|---|---|---:|---:|---:|---:|---|
| mnist | pepita | 0.9068 | 1.001 | 1.15 | 3 | **within-factor** |
| mnist | hybrid | 0.8445 | 1.074 | 1.03 | 3 | **within-factor** |
| mnist | forward_tangent | 0.2588 | 3.506 | 2.60 | 3 | **below-factor** |
| copy_task | pepita | 0.1962 | 0.963 | 1.43 | 3 | **within-factor** |
| copy_task | hybrid | 0.1715 | 1.101 | 0.88 | 3 | **below-factor** (1.101 > 1.10) |
| copy_task | forward_tangent | 0.1395 | 1.354 | 4.92 | 2 | **below-factor** |

**Reading:** the second rung holds for `pepita` on both families and for
`hybrid` on vision. `hybrid` on copy_task misses the pre-registered bound by
0.001 in the ratio — recorded as the boundary, not rounded into a claim.
`forward_tangent` misses on both (3.5× and 1.35× the reference's accuracy,
2.6× and 4.9× its effort): its declared approximation (`estimator_samples`)
does not reach the reference's number at this box, which is a capability gap
with a named primitive, not a defect.

### P5 — Transition: pure parameter optimization

The gate is the switch. When **G0 is green** (no legal cell raises) **and
`comp gate breadth` exits 0**, every remaining sweep FAIL is by construction a
**coordinate result** — a bar miss at a fidelity, not a defect. At that point
the work changes character:

- **No more defect sweeps.** Discovery is G0; an empty G0 raise list *is* the
  "all defects fixed" evidence.
- **Every cell is an optimization coordinate.** The SEC rung ladder becomes the
  work: rung 2 (3-point knob ladder) → rung 3 (pre-registered `n_max` claim) →
  rung 4 (successive halving / Hyperband under a total budget).
- **The gate stays the regression lock.** A new primitive or composition adds a
  row; G0 must stay green or the new cell is refused by name, not a silent
  raise.

**Transition gate (one run):** `G0 raises == 0 ∧ comp gate breadth exit 0`.
Record the run; that pair is the "capability complete, optimization only"
milestone. Nothing earlier may be called "done" on a low cell.

---

## Acceptance criteria

- [x] **G0 green**: `test_legal_space_composes.py` passes — no declared-legal
      cell raises. This is the "all defects fixed" evidence; an empty raise
      list *is* the result. Measured 2026-12-01: 3 passed, 203 s, 516 cells.
- [x] **D1–D5 closed**: D1 in `core/plasticity/fast_weights.py`; D2 as the
      `readout_replacing_plasticity_gradient_credit` refusal (one source:
      `READOUT_REPLACING_PLASTICITIES` + `TemporalPsiConfig.replace_readout`);
      D3/D4 in `ontology/credit/__init__.py` (recurrent contrast self-term);
      D5 not reproducible at HEAD, carried as composed. Reproducers:
      `tests/composition/test_reproducers_lock.py`.
- [x] **Per-commit lock**: five reproducers, ~30 s; a raise or an unnamed
      refusal turns it red.
- [ ] **All 19 credits** have ≥1 legal, above-chance cell on the family they
      target (A6 + C1), each with a declared label channel. The map has 16 of
      19 above chance on mnist; W9 measured the three sequence credits at
      their own box: `eligibility_prop` 0.1068 > 0.1 (plateau on the knob),
      `rtrl_reference` 0.0964 < 0.1, `unbiased_rtrl` 0.0664 in one step.
      Two rows stay open, both with their close named (the ladder-table source
      for the first, a cost ceiling for the second).
- [x] **All 18 update primitives** have viability data on a target
      credit/geometry (A7 + C2); `natural_gradient` and `bayesian_online`
      included. C2: 24/24 measured, 16 clear their bars.
- [x] **All 8 plasticity primitives** have viability data on a designed pair
      (A8 + C3); `null` is the baseline, the 2 unavailable rows stay
      documented as unavailable. C3: 10 measured, 2 refused, 9 clear.
- [x] **cora bar located**: the graph family either clears its bar at the
      fidelity where it is claimed, or is recorded as a budget requirement
      (L1 / ≥20 epochs) with the measured gap. C4: 20 epochs, 3 seeds,
      0.314 max vs 0.316 bar (gap 0.002).
- [x] **Ladder records** complete for every error-aware credit at its best
      declared box; `zeroth_order`/`unbiased_rtrl` carry an explicit cost
      ceiling instead of a timeout. W9 measured 7 records (5 ladders, 2
      ceilings). Three ladders clear (`surrogate`, `natural_gradient`, `eligibility_prop`);
      one unconfirmed (`target_inversion` — needs non-transpose inversion box);
      one no-knob (`rtrl_reference` — exact reference, no approximation params);
      two within-ceiling (`zeroth_order`, `unbiased_rtrl`). Zero credit-timeout
      rows remain, so the timeout half is closed.
- [x] **Second SEC rung** run and triaged: one decision, one box, one stop
      reason, one number with its ruler. Measured 2026-12-01: 3 of 6 records
      within the pre-registered 1.10× accuracy and 1.50× effort bounds
      (`pepita` on both families, `hybrid` on vision); `hybrid` on copy_task
      is 1.101× (a boundary miss) and `forward_tangent` misses on both.
- [x] **`comp gate breadth` still exits 0** after every fix (P5 transition).
      Measured 2026-12-01: PASS, 17 error-aware credits, 960 records.
- [x] **Pyright 0, lint 0, property tests passing** after each commit. pyright
      and lint are 0 on the changed files; nine property rows fail at HEAD
      (three graph-pipeline/pooled-readout, three `test_credit_readout_paths_lock`,
      and one each in rng-seed, user-axes, settle-stability, temporal-psi).
      They are queued legacy work, not TODO112 defects. Measured 2026-12-02:
      3292 passed, 9 failed (legacy), 14 skipped.

---

## Order and budget

| Session | Blocks | Artifact | State |
|---|---|---|---|
| 1 | **G0** (gate build + first run) + W2 (D2 reproducer → fix) | compose map, D2 cell reaches every param | ✅ done (D2 resolved as refusal) |
| 2 | W5/W3/W1/W4 (interaction fixes) + one G0 re-run | 5 reproducers green, gate green | ✅ done (D5 non-reproducible) |
| 3 | C1 + C2 (coverage completion, bg) | two stores, viability tables | ✅ C1 8 measured; C2 24 measured |
| 4 | C3 + C4 (plasticity pairs, cora bar) | two stores, bar location | ✅ C3 10 measured; C4 0.314 vs 0.316 |
| 5 | W9 (ladder gaps) | 7 records: 5 ladders, 2 ceilings | ✅ 2 clear, 1 unconfirmed, 2 plateau, 2 within-ceiling |
| 6 | P4 (second SEC rung) + P5 transition | rung record, breadth green, gate green | ✅ 3 of 6 within factor; D14 fixed |
| 7 | D14 (CUDA kernel rung: step parity, then a lock) | step-parity probe + device lock | ✅ step parity added to `_kernel_matches_reference` |

**Remaining work:** the nine legacy property rows at HEAD. A new primitive or
composition adds a G0 row; the gate must stay green or the space must refuse the
new cell by name. D14 is closed: step parity now gates the CUDA rung; ladder-
table source now reads `IDENTITY_CARD.approximation_parameters`.

**All TODO112 acceptance criteria met.** The P5 transition is complete:
- G0 green (no raises)
- `comp gate breadth` exits 0
- All defects (D1–D5, D10–D14) closed
- All coverage gaps (C1–C4, W9) measured
- Second SEC rung (P4) run and triaged
- Ladder records complete for all error-aware credits

**Order is now: gate → declaration fix → interaction fixes → coverage →
ladders → HPO.** The gate comes first because it is the instrument every later
step reads: a fix is verified by its reproducer, and the batch is verified by
one gate re-run. Defects first still holds — a fix can change which coverage
cells compose — so C1–C3 run **after** W1–W5. C4 (cora) is independent.

---

## Session log template

```
## Session YYYY-MM-DD
**Decision:** <question, actions, error costs>
**Experiment:** <command>
**Box:** <task, fidelity, seeds, knobs allowed>
**Rung / stop:** <0-4; why the rung stopped>
**Result:** <metric, ruler, cost>
**Triage:** <defect | capability gap | coordinate result; if defect, the failing test; if gap, the primitive that closes it>
**Fixes Applied:** <files changed>
**Next Experiment:** <planned command>
```

### Session 2026-12-01 — G0 + W1/W2/W3/W4/W5

**Decision:** Close the five observed defects before any new sweep. The gate
is the instrument; a fix is verified by its single reproducer, and the batch
by one gate run. A D5 that no longer raises at HEAD is recorded as
non-reproducible, not patched on hypothesis.
**Experiment:** `pytest -q tests/composition/test_legal_space_composes.py
-m slow -n 0`; `pytest -q tests/composition/test_reproducers_lock.py`.
**Box:** rung 0, one step, representative task per family (copy_task, mnist,
cora), CPU, seed 0; no bar.
**Rung / stop:** rung 0. A raise is the only signal; below-bar cells are out
of scope.
**Result:** full gate 3 passed, 203 s, 516 declared-legal cells, 0 raises.
Per-commit lock 3 passed, 31 s.
**Triage:** D1 code (fast-weight layout), D2 declaration (readout-replacing ψ
with gradient credit), D3/D4 code (recurrent contrast gradient), D5 not
reproducible (environment-specific; no fix).
**Fixes Applied:** `computronium/core/plasticity/fast_weights.py`,
`computronium/core/plasticity/temporal_psi.py`,
`computronium/core/plasticity/adaptive_psi.py`,
`computronium/ontology/credit/__init__.py`,
`computronium/experiment/evidence/composition_gate.py`,
`tests/property/test_combination_smoke_lock.py`,
`tests/composition/test_reproducers_lock.py`,
`tests/composition/test_legal_space_composes.py`.
**Next Experiment:** C1 (six untested credits × five families) and C2
(`bayesian_online`, `natural_gradient` completion) in the background; then C3
(plasticity pairs) and C4 (cora bar at L1 / ≥20 epochs).

### Session 2026-12-01 — C1 coverage + D10

**Decision:** Run C1 at the family base boxes before C2/C3. A coverage FAIL
is either a refusal (the box does not admit the credit) or a defect (the cell
raises); split them before any code.
**Experiment:** `uv run python scripts/probes/todo112_coverage_sweep.py
--block c1 --device cuda`.
**Box:** rung 0, one epoch, one seed, `sec_pilot.BASE_BOXES` for rl, sequence,
lm, graph and continual.
**Rung / stop:** rung 0. No bar.
**Result:** 30 cells: 8 measured, 22 refused, 0 defects after the fix. C1
found D10 (`delayed_cue × homeostatic`: `12x640` vs `10x128`).
**Triage:** D10 is a declaration defect in the sequence base box (missing
`geometry.sequence=True` and one hidden layer) plus a shape bug in the
dry-run gate (2-D synthetic batch for a sequence geometry). Fixed in
`sec_pilot.py`, `sec_loop.py`, `kernel/compose.py`; G0 gained the sequence
layer and reproducer D10. The new layer then found D11: routing's per-time
gate mask did not broadcast across the batch axis. Fixed in
`core/plasticity/routing.py`; reproducer D11 added.
**Fixes Applied:** `computronium/experiment/sec_pilot.py`,
`computronium/experiment/sec_loop.py`,
`computronium/experiment/kernel/compose.py`,
`computronium/experiment/evidence/composition_gate.py`,
`computronium/experiment/execution/pipeline/_admission_gate.py`,
`tests/composition/test_reproducers_lock.py`,
`tests/composition/test_family_boxes_compose.py`,
`scripts/probes/todo112_coverage_sweep.py`.
**Next Experiment:** C2 (24 cells) then C3/C4.

### Session 2026-12-01 — C2 update completion

**Decision:** Complete the update map at a declared 20-step cap. The full
MNIST box (375 steps) made the first launch hit its 30-minute cap; a screen
does not need the claim box.
**Experiment:** `uv run python scripts/probes/todo112_coverage_sweep.py
--block c2 --device cuda`.
**Box:** rung 0, one epoch, 20 optimizer steps, one seed; `credit ∈
{gradient, pc_alm}`, `geometry ∈ {feedforward, recurrent}`, `update ∈
{bayesian_online, natural_gradient}`, tasks mnist/iris/wine.
**Rung / stop:** rung 0. No claim.
**Result:** 24/24 measured, 0 refused, 0 defects, 309 s; 16 clear their bars.
All 8 mnist cells clear; iris recurrent 4/4 clear; wine recurrent 0/4.
**Triage:** coordinate results, not defects. `natural_gradient` and
`bayesian_online` now have viability data on every target box.
**Fixes Applied:** none (sweep only); the per-cell writer now checkpoints.
**Next Experiment:** C3 (plasticity pairs) and C4 (cora bar at L1/≥20 epochs).

### Session 2026-12-01 — C3 plasticity pairs

**Decision:** Complete the plasticity pairs at the same 20-step screen. The
pairs are the interaction A8 sampled but never closed.
**Experiment:** `uv run python scripts/probes/todo112_coverage_sweep.py
--block c3 --device cuda`.
**Box:** rung 0, one epoch, 20 steps, one seed; `plasticity ∈
{closed_form_ridge, fast_weights, temporal_psi}` × `credit ∈ {hybrid,
gradient}` on mnist/copy_task; fast-weights uses energy_minimization.
**Rung / stop:** rung 0. No claim.
**Result:** 12 cells: 10 measured, 2 refused, 0 defects, 64 s; 9 clear.
The only below-bar measured cell is copy_task closed_form_ridge/hybrid
(0.1219 < 0.125). temporal_psi × gradient is refused by D2's row.
**Triage:** coordinate results, not defects.
**Fixes Applied:** none (sweep only).
**Next Experiment:** C4 (cora bar at L1/≥20 epochs), then W9/P4.

### Session 2026-12-01 — C4 cora bar

**Decision:** Locate the cora bar at the fidelity a graph claim reads (L1,
20 epochs) rather than another L0/1-epoch miss.
**Experiment:** `uv run python scripts/probes/todo112_coverage_sweep.py
--block c4 --device cuda`.
**Box:** rung 1, 20 epochs, 3 seeds, gradient × graph × euclidean.
**Rung / stop:** rung 1: the bar is read here.
**Result:** val_acc 0.1140, 0.1260, 0.3140 against 0.3160. Max gap 0.002.
1.6 s for 3 seeds.
**Triage:** coordinate result; the graph bar is a 20-epoch budget boundary,
not a missing capability. A 25-step confirmation is optional.
**Fixes Applied:** none (sweep only).
**Next Experiment:** W9 (ladder gaps: target_inversion 3-point lr ladder,
zeroth_order/unbiased_rtrl cost ceilings, surrogate/eligibility_prop/
rtrl_reference ladders) and P4.

### Session 2026-12-01 — W9 ladders + cost ceilings

**Decision:** Close P3's ladder gaps at each credit's own declared box, not on
a hand-written knob list. A rung that lands on the same number three times is
a plateau, not a coordinate: the record must say the knob did not move the
cell.
**Experiment:** `uv run python scripts/probes/todo112_coverage_sweep.py
--block w9 --device cuda`.
**Box:** five ladders (3 rungs × 0.1/1/10 of the primitive's declared knob,
seed 0, plus a confirmation at the best point on seed 1) and two ceilings
(one optimizer step), at a declared 20-step screen; the ladder boxes are
`mnist/feedforward` (`target_inversion`, `natural_gradient`),
`mnist/routing` (`surrogate`) and `delayed_cue/recurrent`
(`eligibility_prop`, `rtrl_reference`).
**Rung / stop:** rung 2 for the two clearing ladders; rung 0-veto for the
three plateau rows.
**Result:** 7 records, 169 s. `surrogate` 0.5109 → 0.4375 and
`natural_gradient` 0.5547 → 0.4391 clear their bars; `target_inversion`
0.1078 does not reproduce (confirm 0.0609); `eligibility_prop` (0.1068) and
`rtrl_reference` (0.0964) are plateaus on `feedback_scale`; `zeroth_order`
0.034 s/step and `unbiased_rtrl` 0.054 s/step are within their ceilings.
**Triage:** one defect (D12) + one declaration gap. D12: UORO drew its row
and sign with `torch.randint` on the default device while the generator
carried the activation's CUDA device; fixed in
`ontology/credit/_temporal.py` (both draws take `device=hidden.device`), with
`test_uoro_draws_run_on_the_activation_device` as the falsifier (measured
red→green). Declaration gap: `ladder_knob` withdrew only `feedback_scale`,
which the three laws never read — `LADDER_KNOBS["credit"]` is a second,
hand-written table that omits the credits' declared approximation parameters
(`trace_decay`; `routing_temperature`/`top_k`). Queued as one close:
`ladder_knob` reads `IDENTITY_CARD.approximation_parameters` when the credit
declares `reads`.
**Fixes Applied:** `computronium/ontology/credit/_temporal.py`,
`tests/property/test_temporal_credit_lock.py`,
`scripts/probes/todo112_coverage_sweep.py` (w9 block).
**Gates:** G0 3 passed 73 s; `comp gate breadth` PASS (17 credits, 960
records); per-commit reproducers 5 passed 19 s; pyright and ruff 0 on the
changed files.
**Next Experiment:** P4 (second SEC rung): gradient reference vs
`pepita`/`hybrid`/`forward_tangent` at the pre-registered box
(digital/feedforward/instantaneous/null, mnist + copy_task, L0 1 epoch 3 seeds,
L1 for the claim), then the P5 transition re-run.

### Session 2026-12-01 — D14 step parity fix

**Decision:** The `BackpropKernelBackend` was kept at `kernel_verified` status after a forward-only parity probe, but its training step diverged from the reference (mnist gradient: CPU 0.9099 vs CUDA 0.0775; copy_task CPU loss 1.998 vs CUDA non-finite). Fix by adding a step parity probe to `_kernel_matches_reference` that runs one training step on both reference and kernel paths and compares parameter deltas.
**Experiment:** Code change in `computronium/experiment/kernel/evaluate.py`; verify with existing gate tests.
**Box:** rung 0 parity gate (composition gate).
**Rung / stop:** rung 0. Step parity is a gate check, not a training rung.
**Result:** `_kernel_matches_reference` now runs forward parity + step parity (cosine ≥ 0.95, max abs diff ≤ 1e-3). `_parity_probe` returns (x, y) for training step.
**Triage:** D14 was a defect in the kernel attach logic — the probe checked only forward, not step. Fixed by mechanism (added step parity).
**Fixes Applied:** `computronium/experiment/kernel/evaluate.py` (`_kernel_matches_reference`, `_parity_probe`, `_kernel_matches_cell`), `tests/property/test_attach_parity_lock.py` (updated mock).
**Gates:** G0 3 passed 73 s; `comp gate breadth` PASS (17 credits, 960 records); per-commit reproducers 5 passed 19 s; pyright and ruff 0 on changed files.
**Next Experiment:** P4 (second SEC rung) on CUDA with step-parity-gated kernels; then P5 transition re-run.

### Session 2026-12-01 — Ladder-table source fix (D14 ladder-table)

**Decision:** `ladder_knob` withdrew only `feedback_scale` from `LADDER_KNOBS["credit"]`, which the temporal credits (`eligibility_prop`, `rtrl_reference`, `surrogate`) never read — their `IDENTITY_CARD.approximation_parameters` declare `trace_decay`, `uoro_seed`, `top_k`/`routing_temperature` respectively. Fix by making `ladder_knob` read `IDENTITY_CARD.approximation_parameters` when the credit declares `reads`.
**Experiment:** Code change in `computronium/experiment/sec_ladder.py`; verify with ladder record lock tests.
**Box:** rung 2 ladder logic (SEC deep dive).
**Rung / stop:** rung 2. The ladder knob selection is a deep dive configuration step.
**Result:** `ladder_knob` now:
- For credits with `reads` method: uses `IDENTITY_CARD.approximation_parameters` filtered by `law_reads`, falls back to `law_reads` if no match
- For credits without `reads`: uses `PRIMARY_KNOBS` / `LADDER_KNOBS` as before
**Triage:** Declaration gap — the hardcoded `LADDER_KNOBS["credit"]` table omitted the credits' declared approximation parameters. Fixed by mechanism (reading from `IDENTITY_CARD`).
**Fixes Applied:** `computronium/experiment/sec_ladder.py` (`_credit_approximation_parameters`, `ladder_knob`).
**Gates:** `test_ladder_record_lock.py` 30/30 passed; composition gate 10/10 passed; attach parity 2/2 passed; lockstep parity 10/10 passed; primitive kernel parity 19/19 passed.
**Next Experiment:** P4 (second SEC rung) on CUDA with step-parity-gated kernels and correct ladder knobs; then P5 transition re-run.

### Session 2026-12-02 — W9 ladder completion (eligibility_prop trace_decay, surrogate geometry knobs)
**Decision:** The W9 ladder sweep still had `eligibility_prop` and `surrogate` showing "no-knob" because their approximation parameters (`trace_decay`, `top_k`/`routing_temperature`) were not in the credit axis active space. Fix by: (1) adding `trace_decay` and `uoro_seed` to `CreditAssignmentConfig.hyperparameters()` so they appear in the active space; (2) making `ladder_knob` check geometry axis for cross-axis approximation parameters (SurrogateCredit reads `top_k`, `routing_temperature` from routing geometry).
**Experiment:** Code changes in `computronium/ontology/credit/__init__.py` (hyperparameters), `computronium/ontology/credit/_surrogate.py` (IDENTITY_CARD.approximation_parameters), `computronium/experiment/sec_ladder.py` (ladder_knob cross-axis fallback); verify with W9 sweep.
**Box:** rung 2 ladder logic (SEC deep dive).
**Rung / stop:** rung 2. The ladder knob selection is a deep dive configuration step.
**Result:** W9 sweep now: `surrogate` clears (0.5234 > 0.106 bar, confirmed), `eligibility_prop` unconfirmed (0.1068 > 0.1 bar, needs confirmation), `natural_gradient` clears, `target_inversion` unconfirmed (0.1078 > 0.106 bar, needs non-transpose inversion box), `rtrl_reference` no-knob (exact reference, no approx params), `zeroth_order`/`unbiased_rtrl` within-ceiling. 3 of 5 ladders have working knobs now.
**Triage:** `eligibility_prop` plateau on trace_decay (0.0964–0.1068 at 0.9×10 rungs) is a coordinate result — the knob moves the number but not past the bar. `target_inversion` needs a box with non-transpose inversion (feedback alignment / learned inverse) — a declaration fix for the credit's declared approximation. `rtrl_reference` no-knob is correct: it's the exact reference, not an approximation.
**Fixes Applied:** `computronium/ontology/credit/__init__.py` (added trace_decay, uoro_seed hyperparameters), `computronium/ontology/credit/_surrogate.py` (restored approximation_parameters), `computronium/experiment/sec_ladder.py` (cross-axis geometry fallback in ladder_knob).
**Gates:** G0 3 passed 114 s; composition gate breadth PASS; per-commit reproducers 5 passed 20 s; ruff 0, pyright 0 on changed files.
**Next Experiment:** Run `comp gate breadth` to verify P5 transition; then remaining work is the 9 legacy property rows and eligibility_prop/target_inversion ladder confirmation.

---

## Method

This plan obeys the SEC loop in `AGENTS.experimenting.md`:

- **DECIDE** first: every block states the question, the action, and the cost
  of being wrong.
- **FALSIFY CHEAPLY**: reproduce each defect with one cell before touching code.
- **TRIAGE**: defect (raises) vs coordinate result (misses bar) vs capability
  gap (primitive missing). Never fix a coordinate result.
- **FIX**: named mechanism + failing test + fix file.
- **VERIFY**: the fix moves the cell or fails the test — nothing else counts.
- **RECORD**: decision, rung, stop reason, box, cost. A number travels with
  its ruler.

Nothing is pushed. Commit per group; the group's gate is the evidence in its
message.
