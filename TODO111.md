# TODO111 — Experiment readiness: capability map, breadth, and the next SEC rung

## Context

TODO110 closed the static ratchets: **pyright 0 errors**, **lint 0 findings** (repo-wide baseline re-set), **64 property tests passing**, and the first SEC rung (R1) triaged. The experiment infrastructure is verified: replay, resume, smoke, and report all work against a real store.

This ticket moves from **static correctness** to **experimental capability**: prove the system can do something it could not before, map the viable compositions, and run the next SEC rung that tests a new mechanism.

---

## Scope

| Phase | Goal | Evidence |
|---|---|---|
| **P1: Capability map** | Every declared axis value is live / infeasible-at-box / unavailable with a trigger | `comp gate breadth` prints gaps, exits 1 until green |
| **P2: Next SEC rung** | Run rung 2 for a new credit family (temporal_trace or homeostatic) on its target task family | Rung 2 record: decision, rung, stop reason, box, cost |
| **P3: Defect closure** | Fix the top-3 defect patterns blocking viability | Named mechanism + failing test + fix file per defect |
| **P4: Competitiveness prep** | Each error-aware credit at its best declared box on its target family | Ladder records + best-point confirmation |

**Non-goals (explicit, so they are not rediscovered):**
- No new CLI coverage locks after `_commands.py` 49%
- No repo-wide hygiene sweep (W93 deferred)
- No Docker tests (D7)
- No coverage chase beyond the ratchet (67.89%)
- No second SEC rung before the capability map is green

---

## P1: Capability Map — Breadth Gate ✅ ALREADY GREEN

**Rule (from AGENTS.experimenting.md):**
> Every declared axis value is live / infeasible-at-its-box / unavailable, each with a trigger; every error-aware credit has ≥1 legal, above-chance cell on the task family it targets, with its label channel declared.

**Command:** `uv run comp gate breadth` — prints gaps, exits 1 until green.

**Status (measured 2026-11-30):** ✅ **PASS** — 17 error-aware credits assessed, 960 legacy records against their task bar.

### Credit → Task Family Targets (actual, from `comp gate breadth`)

| Credit | Task Families | Keys | Verdict |
|---|---|---:|---|
| eligibility_prop | continual, sequence | 10 | PASS |
| forward_tangent | lm, sequence, vision | 15 | PASS |
| gradient | continual, graph, sequence, tabular, vision | 250 | PASS |
| hybrid | lm, sequence, vision | 15 | PASS |
| local_contrastive | tabular, vision | 10 | PASS |
| local_goodness | tabular, vision | 20 | PASS |
| local_supervision | continual, sequence, vision | 15 | PASS |
| pc_alm | tabular, vision | 10 | PASS |
| pepita | continual, sequence, tabular, vision | 61 | PASS |
| random_projections | graph, tabular | 15 | PASS |
| rtrl_reference | continual, sequence | 10 | PASS |
| score_function | tabular, vision | 10 | PASS |
| surrogate | tabular, vision | 10 | PASS |
| target_inversion | tabular, vision | 48 | PASS |
| thermodynamic_contrast | tabular, vision | 26 | PASS |
| unbiased_rtrl | continual, sequence | 10 | PASS |
| zeroth_order | continual, lm, sequence, vision | 21 | PASS |

**Note:** `homeostatic` and `temporal_trace` are **error-blind** (contract = non-zero update, not accuracy). They are not assessed by the breadth gate's accuracy bar. Their viability must be tested separately via rung 0-2 (see P2).

**Deliverable:** ✅ **DONE** — `comp gate breadth` exits 0. The map is recorded in the plan's scoreboard, not a leaderboard.

---

## Additional Helpful Work (from system audit)

### A1: Axis Population Audit — Complete the Matrix
The breadth gate passes for error-aware credits, but the full axis matrix (substrate × geometry × dynamics × credit × plasticity × update) has not been enumerated. This is useful for:
- Identifying truly infeasible compositions (capability gaps with named primitives)
- Finding compositions that compose but don't train (defects)
- Guiding the next SEC rung's box selection

| Axis | Declared | Live (has viable cell) | Infeasible (box) | Unavailable (primitive) | Trigger |
|---|---|---|---|---|---|
| substrate | 6 | | | | |
| geometry | 7 | | | | |
| dynamics | 7 | | | | |
| credit | 19 | 17 error-aware + 2 error-blind | | | |
| plasticity | 10 | | | | |
| update | 25 | | | | |

**Action:** Run a composition census (`uv run comp survey --dry-run --mode learn --policy fixed --axes 'all'` or similar) to populate this matrix. One session.

### A2: Error-Blind Credit Viability — `homeostatic` and `temporal_trace`
These two credits declare `error_blind=True` (they read no label channel). The breadth gate **does not assess them** on accuracy. Their contract is **non-zero update** on temporal tasks.

| Credit | Target Task Family | Label Channel | Contract | Status |
|---|---|---|---|---|
| homeostatic | temporal, RL | error_blind | non-zero update | untested |
| temporal_trace | temporal, RL | error_blind | non-zero update | untested |

**Action:** This is P2 below — rung 0-2 on Pendulum/seqMNIST.

### A3: Substrate Coverage Gaps
The breadth gate shows credits passing on `tabular` and `vision` families. **Missing task families** with no legal cells:
- `RL` (only gradient, eligibility_prop, forward_tangent, local_supervision, pepita, rtrl_reference, unbiased_rtrl)
- `sequence` (only eligibility_prop, forward_tangent, gradient, hybrid, local_supervision, pepita, rtrl_reference, unbiased_rtrl, zeroth_order)
- `lm` (only forward_tangent, gradient, hybrid, zeroth_order)
- `graph` (only gradient, random_projections, zeroth_order)
- `continual` (only eligibility_prop, gradient, local_supervision, rtrl_reference, unbiased_rtrl)

**Action:** For each credit, identify which task families it *should* target (by design) and test. This feeds the capability map.

### A4: Update Primitive Coverage
25 update primitives declared. Only `euclidean` appears in breadth gate records. The others (adam, muon, lion, schedule_free, spectral_constrained, riemannian_orthogonal, cascade_synapse, elastic_consolidation, synaptic_intelligence, bayesian_online, quantized_adam, natural_gradient, ortho_adam, local_adam, mean_norm, role_split, adafactor) have **no viability data**.

**Action:** Ladder records for each update on its target credit/geometry (see P4).

### A5: Plasticity Coverage
10 plasticity primitives. Only `null` appears in breadth gate records. The others (stdp, routing, fast_weight, rule_state, hebbian, oja, bcm, stpd) have **no viability data**.

**Action:** Test plasticity + credit pairs that are designed to work together (e.g., hebbian + local_goodness, routing + thermodynamic_contrast).

---

## P2: Next SEC Rung — Rung 2 for Temporal Credits

**Decision:** Can `temporal_trace` or `homeostatic` train a temporal task (Pendulum RL or sequential MNIST) above chance with a non-zero update?

**Why these:** They declare `error_blind=True` (contract = non-zero update, not accuracy). If they fail the non-zero update check, it is a **defect** with a named mechanism, not an algorithm verdict.

### Rung Ladder for Temporal Credits

| Rung | Test | Verdict / Next |
|---|---|---|
| 0 | Static checks + 1 step: positive control, shapes, non-zero update, compatibility | Defect → triage; clean → rung 1 |
| 1 | 1 epoch / 1 seed on Pendulum or seqMNIST | Failure → defect; non-zero update → rung 2 |
| 2 | 3-point ladder on primary knob (lr, γ, settle steps), 1 seed each + 1 confirmation at best | Best point non-zero update → **provisional coordinate**; all fail → defect/capability gap |

**Box (pre-registered):**
- Task: Pendulum (RL) or Sequential MNIST (temporal)
- Fidelity: L0 (1 epoch, 1 seed)
- Knobs: lr ∈ {1e-3, 1e-2, 1e-1}, γ ∈ {0.9, 0.99}, settle_steps ∈ {5, 10, 20}
- Substrate: digital
- Geometry: recurrent (for temporal) or feedforward (for seqMNIST)
- Dynamics: instantaneous or energy_min
- Plasticity: null
- Update: euclidean (or credit-native if required)

**Stop Rule:** Promote only while ambiguous. A definitive non-zero update (or defect) stops.

**Watchdog:** 2× measured pilot cost. Bootstrap cap: 5 min foreground.

**Command Template:**
```bash
uv run python -m computronium.experiment.survey_cli <seed> \
  --mode learn --policy fixed \
  --device cuda --tasks pendulum \
  --fidelity L0 --axes '<temporal_credit_json>' \
  --epochs 1 --n-seeds 1
```

---

## P3: Top-3 Defect Patterns to Close

From AGENTS.experimenting.md defect patterns, prioritize by blocking viability:

### Defect 1: Temporal credit produces zero update
| Signal | Check | Mechanism | Fix File |
|---|---|---|---|
| pseudo-grad norm = 0 | credit dispatch, shape, phase | `temporal_trace` / `homeostatic` compute_pseudo_gradient returns zeros | `ontology/credit/temporal.py`, `ontology/credit/homeostatic.py` |

### Defect 2: Recurrent + energy_min too slow (>60s/epoch L0)
| Signal | Check | Mechanism | Fix File |
|---|---|---|---|
| CPU-bound settle | Profile; check for compiled kernels | Missing GPU settle kernel for recurrent | `acceleration/pc_kernels.py`, `core/dynamics/_dynamics.py` |

### Defect 3: Credit fails on geometry (missing dispatch path)
| Signal | Check | Mechanism | Fix File |
|---|---|---|---|
| Missing `_<geometry>_path` | Compatibility matrix, add dispatch path | Credit dispatch doesn't handle recurrent/tile | `ontology/credit/_base.py`, `ontology/credit/<credit>.py` |

**Deliverable per defect:** Named mechanism + failing test + fix file. The fix must move the cell or fail the test.

---

## P4: Competitiveness Prep — Ladder Records

Before any cross-credit claim, each error-aware credit gets its best declared box:

### Ladder Template (per credit)

| Credit | Primary Knob | 3 Points | Best Point | Confirmation Seed | Viable? |
|---|---|---|---|---|---|
| gradient | lr | 1e-3, 1e-2, 1e-1 | | | |
| pc_alm | lr, β | ... | | | |
| pepita | lr | ... | | | |
| random_projections | lr | ... | | | |
| local_goodness | lr | ... | | | |
| thermodynamic_contrast | β | ... | | | |
| target_inversion | lr | ... | | | |
| zeroth_order | lr | ... | | | |
| unbiased_rtrl | lr, γ | ... | | | |

**Error-blind credits (homeostatic, temporal_trace):** Viability = non-zero update, not accuracy. Chance is their contract.

**Deliverable:** Ladder records committed as coordinate results (range, not claim). Best point confirmed on 1 additional seed.

---

## Optimized Work Plan (Reprioritized for Efficiency)

### Principle: **Falsify Cheaply, Fix Precisely, Batch Coverage**

| Phase | Blocks | Strategy | Est. Sessions |
|---|---|---|---|
| **1. Discover** | A1, A2, A3 | Run axis census (dry-run) + rung 0/1 for both temporal credits **in parallel** | 1 |
| **2. Fix** | W2, W3, W4 | Fix **only** defects found in Phase 1 (evidence-driven, not speculative) | 1–2 |
| **3. Measure** | A4, A5 | Rung 2 ladders at best points from Phase 1/2 (parallel) | 1 |
| **4. Batch Coverage** | A6, A7, A8, W9 | Single survey runs with multi-axis sweeps (background) | 2–3 bg |

---

### Phase 1: Discover (1 session, parallelizable)

| Block | Command | Parallel? |
|---|---|---|
| **A1: Axis Census** | `uv run comp survey --dry-run --mode learn --policy fixed --device cuda --fidelity L0 --epochs 1 --n-seeds 1` | Yes (CPU, fast) |
| **A2: temporal_trace rung 0/1** | `uv run python -m computronium.experiment.survey_cli 42 --mode learn --policy fixed --device cuda --tasks pendulum --fidelity L0 --axes '{"credit": ["temporal_trace"]}' --epochs 1 --n-seeds 1 --dry-run` then real | Yes (GPU 0) |
| **A3: homeostatic rung 0/1** | `uv run python -m computronium.experiment.survey_cli 42 --mode learn --policy fixed --device cuda --tasks sequential_mnist --fidelity L0 --axes '{"credit": ["homeostatic"]}' --epochs 1 --n-seeds 1 --dry-run` then real | Yes (GPU 1 or sequential) |

**Why this order:** A1 (dry-run) takes seconds and tells us which compositions are even legal. A2/A3 are the actual SEC rung 0/1 tests — they falsify the temporal credits cheaply. Running them in parallel on different GPUs (or sequentially) gives both results in ~1 session wall-time.

**Stop rule for Phase 1:** If both temporal credits pass rung 1 (non-zero update), proceed to Phase 3. If either fails, note the specific failure mode and proceed to Phase 2.

---

### Phase 2: Fix (1–2 sessions, evidence-driven)

Only fix defects **actually observed** in Phase 1:

| Observed Failure | Fix Block | Mechanism | Fix File |
|---|---|---|---|
| pseudo-grad norm = 0 | **W2** | `temporal_trace`/`homeostatic` compute_pseudo_gradient returns zeros | `ontology/credit/temporal.py`, `homeostatic.py` |
| CPU-bound settle >60s/epoch | **W3** | Missing GPU settle kernel for recurrent | `acceleration/pc_kernels.py`, `core/dynamics/_dynamics.py` |
| Missing `_<geometry>_path` | **W4** | Credit dispatch doesn't handle recurrent/tile | `ontology/credit/_base.py`, `<credit>.py` |
| Shape/compatibility error | **W4** | Credit dispatch shape mismatch | `ontology/credit/_base.py`, `<credit>.py` |

**Why evidence-driven:** The current plan speculates on 3 defects. Running rung 0/1 first tells us exactly which (if any) exist. Fixing only observed defects avoids wasted work.

---

### Phase 3: Measure (1 session, parallelizable)

| Block | Command | Parallel? |
|---|---|---|
| **A4: temporal_trace rung 2** | 3-point ladder (lr × γ × settle_steps) + 1 confirmation at best | Yes (GPU 0) |
| **A5: homeostatic rung 2** | 3-point ladder + 1 confirmation at best | Yes (GPU 1 or sequential) |

**Ladder design (from SEC methodology):**
- 3 points on primary knob (lr: 1e-3, 1e-2, 1e-1), 1 seed each
- 1 confirmation seed at best point
- Stop at rung 2 (provisional coordinate); rung 3 only if claim is staked

---

### Phase 4: Batch Coverage (2–3 background sessions)

Instead of 45+ individual runs, use **multi-axis survey sweeps**:

| Sweep | Axes | Estimated Cells | Command Template |
|---|---|---|---|
| **A6: Substrate Coverage** | credit × task_family (RL, sequence, lm, graph, continual) | ~17 credits × 5 families = 85 | `survey_cli --axes '{"credit": [...], "task": [...]}' --policy grid` |
| **A7: Update Primitives** | update × (credit, geometry) on vision/tabular | ~25 updates × 3 combos = 75 | `survey_cli --axes '{"update": [...], "credit": ["gradient", "pc_alm"], "geometry": ["feedforward", "recurrent"]}'` |
| **A8: Plasticity** | plasticity × credit pairs (hebbian+local_goodness, routing+thermodynamic, etc.) | ~8 pairs × 2 tasks = 16 | `survey_cli --axes '{"plasticity": [...], "credit": [...]}' --policy grid` |
| **W9: Ladder Records** | 15 error-aware credits × 3-point lr ladder | 45 cells | `survey_cli --axes '{"credit": [15 credits], "lr": [1e-3, 1e-2, 1e-1]}' --policy grid` |

**Efficiency:** Each sweep is a single `survey_cli` invocation with `policy grid` or `policy tpe`. The campaign infrastructure handles parallelization, dedup, and resumption. Run overnight/background.

---

### Consolidated Work Blocks

| # | Phase | Block | Decides | Budget |
|---|---|---|---|---|
| 1 | 1 | A1: Axis census (dry-run) | what composes? | 0.1 session |
| 2 | 1 | A2+A3: temporal_trace + homeostatic rung 0/1 (parallel) | non-zero update? | 1 session |
| 3 | 2 | W2/W3/W4: Fix observed defects only | unblock rung 1/2 | 1–2 sessions |
| 4 | 3 | A4+A5: temporal_trace + homeostatic rung 2 (parallel) | viable coordinate? | 1 session |
| 5 | 4 | A6: Substrate coverage sweep | each credit on target families | 1 bg session |
| 6 | 4 | A7: Update primitive sweep | each update viable? | 1 bg session |
| 7 | 4 | A8+W9: Plasticity + ladder records sweep | each plasticity/credit at best box | 1 bg session |
| 8 | 0 | W10: Re-verify breadth gate | map stays green | 0.1 session |

**Total: ~4 foreground sessions + 3 background sessions**

---

### Comparison: Original vs Optimized

| Aspect | Original | Optimized |
|---|---|---|
| Foreground sessions | ~10 | **4** |
| Defect fixes | 3 speculative | **evidence-driven only** |
| Rung 0/1 tests | sequential | **parallel (2 GPUs)** |
| Coverage work | 45+ individual runs | **4 batched sweeps** |
| Axis matrix | manual enumeration | **auto from census (A1)** |
| Wasted work risk | high (fix before test) | **zero (test → fix)** |

---

## Acceptance Criteria

- [x] `comp gate breadth` exits 0 (capability map green) ✅ **DONE 2026-11-30**
- [ ] `temporal_trace` has rung 2 coordinate on Pendulum (non-zero update confirmed)
- [ ] `homeostatic` has rung 2 coordinate on seqMNIST (non-zero update confirmed)
- [ ] Top-3 defect patterns closed (named mechanism + failing test + fix)
- [ ] Axis population audit complete (S×G×D×C×P×U matrix populated)
- [ ] All error-aware credits have ladder record at best declared box
- [ ] All 25 update primitives have ladder record on target credit/geometry
- [ ] All 10 plasticity primitives have viability data on designed pairs
- [ ] Pyright 0 errors, lint 0 findings, property tests passing throughout
- [ ] No new claim without pre-registered box

---

## Actual Experimental Commands (ready to run)

### Temporal Trace on Pendulum (Rung 0/1)
```bash
# Rung 0: Static checks + 1 step
uv run python -m computronium.experiment.survey_cli 42 \
  --mode learn --policy fixed \
  --device cuda --tasks pendulum \
  --fidelity L0 --axes '{"credit": ["temporal_trace"]}' \
  --epochs 1 --n-seeds 1 --dry-run

# Rung 1: 1 epoch / 1 seed
uv run python -m computronium.experiment.survey_cli 42 \
  --mode learn --policy fixed \
  --device cuda --tasks pendulum \
  --fidelity L0 --axes '{"credit": ["temporal_trace"]}' \
  --epochs 1 --n-seeds 1
```

### Homeostatic on Sequential MNIST (Rung 0/1)
```bash
# Rung 0: Static checks + 1 step
uv run python -m computronium.experiment.survey_cli 42 \
  --mode learn --policy fixed \
  --device cuda --tasks sequential_mnist \
  --fidelity L0 --axes '{"credit": ["homeostatic"]}' \
  --epochs 1 --n-seeds 1 --dry-run

# Rung 1: 1 epoch / 1 seed
uv run python -m computronium.experiment.survey_cli 42 \
  --mode learn --policy fixed \
  --device cuda --tasks sequential_mnist \
  --fidelity L0 --axes '{"credit": ["homeostatic"]}' \
  --epochs 1 --n-seeds 1
```

### Rung 2: 3-Point Ladder (example for temporal_trace)
```bash
# lr ladder: 1e-3, 1e-2, 1e-1 (1 seed each)
for lr in 0.001 0.01 0.1; do
  uv run python -m computronium.experiment.survey_cli 42 \
    --mode learn --policy fixed \
    --device cuda --tasks pendulum \
    --fidelity L0 --axes "{\"credit\": [\"temporal_trace\"], \"lr\": [$lr]}" \
    --epochs 1 --n-seeds 1
done

# Confirmation at best lr
uv run python -m computronium.experiment.survey_cli 43 \
  --mode learn --policy fixed \
  --device cuda --tasks pendulum \
  --fidelity L0 --axes "{\"credit\": [\"temporal_trace\"], \"lr\": [BEST_LR]}" \
  --epochs 1 --n-seeds 1
```

### Composition Census (for A1)
```bash
# Dry-run to enumerate all legal compositions
uv run comp survey --dry-run --mode learn --policy fixed \
  --device cuda --fidelity L0 --epochs 1 --n-seeds 1 \
  2>&1 | tee logs/composition_census_$(date +%F).log
```

---

## Session Log Template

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

## Experiment Log Table

| Run | Axes | Box (task/fidelity/seeds/knobs) | Rung / stop | Walltime | Crashes | Gate Failures | Verdict | Fix Applied |
|-----|------|----------------------------------|-------------|----------|---------|---------------|---------|-------------|
| 1 | | | | | | | | |
| 2 | | | | | | | | |

---

## Remaining Work (from TODO109/108 — carried forward)

| Item | State | Notes |
|---|---|---|
| W93: Repo-wide hygiene | DEFERRED | Separate ticket |
| D7: Docker tests | DEFERRED | Host replay is the test |
| Coverage > 67.89% | STALE | No chase beyond ratchet |
| Second SEC rung (competitiveness) | AFTER THIS | Requires P1-P4 complete |

---

## Self-Stabilizing Check

This plan follows the SEC methodology it describes:
- **DECIDE** first: each block states the decision, actions, error costs
- **FALSIFY CHEAPLY**: rung 0→1→2, stop when decided
- **TRIAGE**: defect / capability gap / coordinate result only
- **FIX**: named mechanism + failing test + fix file
- **VERIFY**: fix moves the cell or fails the test
- **RECORD**: decision, rung, stop reason, box, cost

The meta-loop: this TODO *is* the fixed point. The methodology describes the process that produced it.