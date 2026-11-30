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

## Work Blocks

| # | P | Block | Decides | Budget |
|---|---|---|---|---|
| W1 | 0 | **Breadth gate already green** — record as DONE | capability map complete? | ✅ DONE |
| A1 | 1 | Axis population audit — composition census | full S×G×D×C×P×U matrix | 1 session |
| A2 | 1 | Error-blind credit viability — rung 0/1 for temporal_trace on Pendulum | non-zero update? | 1 session |
| A3 | 1 | Error-blind credit viability — rung 0/1 for homeostatic on seqMNIST | non-zero update? | 1 session |
| W2 | 1 | Fix Defect 1: temporal credit zero update | temporal credits viable? | 1–2 sessions |
| W3 | 2 | Fix Defect 2: recurrent settle speed | rung 2 affordable? | 1 session |
| W4 | 2 | Fix Defect 3: credit dispatch gaps | all geometries supported? | 1 session |
| A4 | 1 | Rung 2 for temporal_trace (3-point ladder on lr, γ, settle_steps) | viable coordinate? | 1 session |
| A5 | 2 | Rung 2 for homeostatic (3-point ladder) | viable coordinate? | 1 session |
| A6 | 2 | Substrate coverage gaps — test credits on RL/sequence/lm/graph/continual | each credit on target families | background |
| A7 | 3 | Update primitive coverage — ladder records for 25 updates on target credit/geometry | each update viable? | background |
| A8 | 3 | Plasticity coverage — test plasticity+credit pairs (hebbian+local_goodness, routing+thermodynamic, etc.) | each plasticity viable? | background |
| W9 | 3 | Ladder records for remaining error-aware credits | each at best box? | background |
| W10 | 0 | Re-verify `comp gate breadth` exits 0 | map stays green | 1 session |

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