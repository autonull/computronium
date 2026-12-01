# TODO112 — Capability closure: defect queue, coverage completion, second SEC rung

## Context

TODO111 closed the capability map (`comp gate breadth` → PASS, 17 error-aware
credits) and ran the first batch-coverage campaign. TODO110 left the static
ratchets clean (pyright 0, lint 0, 64 property tests). What remains is not
breadth but **depth and defect closure**: three coverage sweeps (A6/A7/A8)
produced a concrete, evidence-backed defect queue and a short list of
unmeasured combinations. This ticket closes that queue, completes coverage,
formalizes the ladder records, and stakes the second SEC rung.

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
| **Static ratchets** | pyright / lint / tests | — | 0 / 0 / 64 | — | `configs/*_ratchet.json` |

**Verdict carried forward:** A6/A7/A8 are **coverage maps**, not claims. A FAIL
is either a defect (the cell cannot compose / raises) or a coordinate result
(the cell runs but misses the bar at L0). The two must be separated before any
fix; a bar miss at 1 epoch is not a verdict on the primitive.

---

## Defect queue (observed, evidence-driven)

Every row names the exact defect string from the store. Fix only what the
sweep observed; no speculative repair.

| # | Defect string | Observed reproducer | Mechanism (hypothesis) | Fix file | Failing test to add |
|---|---|---|---|---|---|
| **D1** | `The size of tensor a (8) must match the size of tensor b (N)` | `fast_weights × hybrid` on feedforward copy_task (optical/noisy/analog substrates); `routing × unbiased_rtrl × natural_gradient` on recurrent delayed_cue (a=64) | The plastic `psi` state is shaped by `hidden_dim`; the credit delta (`hybrid` split, `unbiased_rtrl` factored Jacobian) is shaped by another width. Two width sources, no reconciliation. | `computonium/ontology/plasticity/`, `computonium/ontology/credit/_base.py` | One cell `plasticity=fast_weights, credit=hybrid, task=copy_task` runs one step without a shape error; `test_plastic_credit_shape.py`. |
| **D2** | `GradientCredit: no gradient reached target indices [2…]` | `temporal_psi × gradient` on copy_task (memristive/recurrent, digital/feedforward) and on mnist (sparse/conv) | **`temporal_psi` re-parameterizes/detaches the plastic weights**, so the loss graph no longer touches them. The exact-gradient choke point (`credit/__init__.py:3376`) fails loud by design. Either the pair is illegal or `temporal_psi` must keep the graph connected. | `computonium/experiment/legality/`, `computonium/ontology/plasticity/` | The declared space **refuses** `gradient × temporal_psi` by name, **or** `temporal_psi` keeps the graph connected; one of the two, tested. |
| **D3** | `zip() argument 2 is shorter than argument 1` | `quantum / recurrent / energy_minimization / routing / thermodynamic_contrast / schedule_free` on mnist | The step loop and the target loop have different lengths: a recurrent energy-min path produces a different number of steps than the target sequence (quantum substrate + routing). | `computonium/core/system_trainer/`, `computonium/ontology/dynamics/` | The offending cell runs one epoch without a zip length error; `test_sequence_step_alignment.py`. |
| **D4** | `'recurrent_weight'` (KeyError/AttributeError) | `ternary / recurrent / energy_minimization / temporal_psi / thermodynamic_contrast / role_split` on copy_task | A credit/dynamics path reads `_recurrent_weight`, which the composed geometry does not expose under `temporal_psi` + `role_split`. | `computonium/ontology/geometry/`, `computonium/ontology/credit/` | The recurrent-geometry cell resolves the weight by its declared name; test green. |
| **D5** | `CUDA error: device-side assert triggered` | `analog / graph / lazy / closed_form_ridge / target_inversion / schedule_free` on cora | An index (class id or node id) is out of range in a graph kernel under `lazy` dynamics; `cudaErrorAssert` masks the host-side cause. | `computonium/acceleration/` | Replay with `CUDA_LAUNCH_BLOCKING=1` to get the host assert; add the bounds check; cell passes or is refused. |

**Key correction from the store:** D2's common factor is the **`temporal_psi`
plasticity**, not a lazy/diffusion dynamics; D5 is a **graph + lazy** box, not
`thermodynamic_contrast × energy_min`. The reproducer cell is the source of
truth, not the first guess.

**Triage rule:** D1–D5 are **defects** (cell raises). D6–D9 below are
**coordinate results** (cell runs, misses the bar) and are *not* fixed — they
are measured at the fidelity where the claim lives.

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

## Work blocks

### P1 — Defect closure (evidence-driven, 1–2 sessions)

Fix D1–D5 only after a cheap reproduction. Each fix ships a failing test
that names the invariant, then the fix that moves it.

| Block | Defect | Reproducer (one cell) | Stop rule |
|---|---|---|---|
| **W1** | D1 shape mismatch | `plasticity=fast_weights, credit=hybrid, task=copy_task` | Cell runs one step; `test_plastic_credit_shape.py` green |
| **W2** | D2 detached graph | `plasticity=temporal_psi, credit=gradient, task=copy_task` | Space refuses the pair **or** the graph stays connected; one of the two, tested |
| **W3** | D3 zip length | `quantum/recurrent/energy_min/routing/thermodynamic_contrast/schedule_free` on mnist | One epoch runs; `test_sequence_step_alignment.py` green |
| **W4** | D4 recurrent_weight key | `ternary/recurrent/energy_min/temporal_psi/thermodynamic_contrast/role_split` on copy_task | Weight resolved by declared name; test green |
| **W5** | D5 CUDA assert | `analog/graph/lazy/closed_form_ridge/target_inversion/schedule_free` on cora, `CUDA_LAUNCH_BLOCKING=1` | Host assert → bounds check → cell passes or is refused |

### P2 — Coverage completion (2 background sweeps)

| Block | Sweep | Axes | Cells |
|---|---|---|---|
| **C1** | 6 untested credits × 5 families | `credit ∈ {eligibility_prop, homeostatic, local_supervision, pc_alm, pepita, surrogate}` × `task ∈ {cartpole, delayed_cue, tiny_shakespeare, cora, copy_task}` | ~30 |
| **C2** | update completion | `update ∈ {bayesian_online, natural_gradient}` × `credit ∈ {gradient, pc_alm}` × `geometry ∈ {feedforward, recurrent}` × 3 tasks | ~24 |
| **C3** | plasticity pair completion | `plasticity ∈ {closed_form_ridge, fast_weights, temporal_psi}` × `credit ∈ {hybrid, gradient}` on mnist/copy_task, plus the A8 0-pass cells re-run at the fixed box | ~18 |
| **C4** | cora bar location | gradient × cora at L1 / ≥20 epochs | 3–5 |

### P3 — Ladder records (W9 formalized)

Each error-aware credit needs a **3-point ladder** at its best declared box,
1 seed per point + 1 confirmation seed at best. Most are done in TODO111 P4;
the gaps are the ones below.

| Credit | Ladder state | Remaining |
|---|---|---|
| pepita / hybrid / score_function / forward_tangent / local_supervision / local_goodness / thermodynamic_contrast / local_contrastive / random_projections | ✅ done (mnist, 5 epochs) | none |
| pc_alm | ✅ done (demo settings, 76.4% mean) | none |
| gradient | ✅ done (15 tasks) | none |
| **target_inversion** | ⚠️ 24% @ lr=0.01 | 3-point lr ladder at its box (rung 2) |
| **natural_gradient** | ❌ 0/2 in A7 | ladder only after D8 triage |
| **zeroth_order** | ⏱️ timeout (FD too slow) | 1-step viability only; declare a cost ceiling |
| **unbiased_rtrl** | ⏱️ timeout (UORO too slow) | 1-step viability only; declare a cost ceiling |
| **surrogate / eligibility_prop / rtrl_reference** | no ladder | 3-point ladder at target family |

### P4 — Second SEC rung (competitiveness)

Only after P1–P3. The first rung proved *capability*; this rung proves
*relative* viability.

**Decision:** On a family where a non-gradient credit is viable (mnist vision,
copy_task continual), does that credit reach within a stated factor of the
gradient reference at the same box, with a non-trivial effort gap?

**Box (pre-registered):** digital / feedforward (or recurrent) / instantaneous /
null / `{gradient (reference), pepita, hybrid, forward_tangent}` / euclidean;
mnist + copy_task; L0 (1 epoch, 3 seeds) for the rung, L1 for the claim.

**Stop rule:** A credit that clears the task bar on ≥2 seeds is a
**coordinate result**; a credit below chance at every seed is a defect probe,
not an algorithm verdict.

---

## Acceptance criteria

- [ ] **D1–D5 closed**: each has a named mechanism, a failing test that now
      passes, and a file cited in the commit message. A D2 that resolves to a
      legality refusal is closed by the refusal test, not a runtime patch.
- [ ] **All 19 credits** have ≥1 legal, above-chance cell on the family they
      target (A6 + C1), each with a declared label channel.
- [ ] **All 18 update primitives** have viability data on a target
      credit/geometry (A7 + C2); `natural_gradient` and `bayesian_online`
      included.
- [ ] **All 8 plasticity primitives** have viability data on a designed pair
      (A8 + C3); `null` is the baseline, the 2 unavailable rows stay
      documented as unavailable.
- [ ] **cora bar located**: the graph family either clears its bar at the
      fidelity where it is claimed, or is recorded as a budget requirement
      (L1 / ≥20 epochs) with the measured gap.
- [ ] **Ladder records** complete for every error-aware credit at its best
      declared box; `zeroth_order`/`unbiased_rtrl` carry an explicit cost
      ceiling instead of a timeout.
- [ ] **Second SEC rung** run and triaged: one decision, one box, one stop
      reason, one number with its ruler.
- [ ] **`comp gate breadth` still exits 0** after every fix (W10).
- [ ] **Pyright 0, lint 0, property tests passing** after each commit.

---

## Order and budget

| Session | Blocks | Artifact |
|---|---|---|
| 1 | W1–W5 (defect reproduction + fix) | failing tests → green, fix files |
| 2 | C1 + C2 (coverage completion, bg) | two stores, viability tables |
| 3 | C3 + C4 (plasticity pairs, cora bar) | two stores, bar location |
| 4 | W9 (ladder gaps) | ladder records |
| 5 | P4 (second SEC rung) + W10 | rung record, breadth green |

Defects first: a fix can change which coverage cells compose, so run C1–C3
**after** W1–W5, not before. C4 (cora) is independent and may run in parallel.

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
