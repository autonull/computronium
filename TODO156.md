# TODO156 — broad digital substrate exploration: search + confirm on all digital tasks

## Why

The one-axis coverage gate passes for all 33 tasks (1,627 legal measured
entries on digital substrate). The search stage has run on a subset of
tasks (digits, xor, mnist, fashion_mnist, kmnist, split_mnist, etc.),
finding mostly the reference system as best. The confirm stage has not
run because no treatment clearly beats the reference at the search
fidelity (L1, 1 epoch). The 8 live legal failure clusters remain
(unfixed PC-ALM parameter boxes, lazy+temporal_trace numerical, 3
timeouts). Capability gaps from TODO150-155:
- settle-aware estimator (no O(1)-memory unbiased gradient for settling)
- nonzero-temperature diffusion estimator (temperature 0.1/1.0 collapses)
- diffusion-aware target rule (target inversion's transpose walk doesn't
  lower loss on Langevin settle)
- implicit stationary-mean solve (max_steps=200 is domain ceiling)

**Decision.** Run the full loop (explore → search → confirm) on a broad
set of digital tasks with a generous result budget. The search stage
will run 3-point sweeps on each axis's primary knob; the confirm stage
will run paired seeds with a pre-registered margin on any treatment that
beats the reference at search fidelity. In parallel, fix the 8 live
legal failure clusters where feasible. Name the outcome: a set of
confirmed coordinates, a set of capability gaps with failing tests, or
a defect census. Error control: the launch contract (L1–L9 locks) and
the coverage gate.

**Status: open 2026-12-17.** Successor to `TODO155.md`.

## Design decisions (binding for this plan)

- **Scope:** digital substrate only (all 33 tasks that have a digital
  reference). The loop's task list is every registered task; non-digital
  references will be measured but not the focus.
- **Budget:** 500 result rows total across the run (spent on ok + timeout
  rows, refused rows free). This is ~15 rows/task on average, enough
  for search + one confirm per task.
- **Fidelity:** search at L1, 1 epoch, seed 0; confirm at L1, 4 epochs,
  two fresh seed lists of 3 (6 paired runs per confirm).
- **Margin:** confirm uses the task's primary metric with its own
  `primary_pass_bar` as the floor; the pre-registered margin is 2 pp
  above the reference's search fidelity mean.
- **Search strategy:** 3-point sweeps on each active numeric setting
  (Hyperband η=2, promotion from 1 to 3 epochs), plus all categorical
  axes. This is the default `run_search` behavior.
- **Confirm candidates:** any treatment that beats the reference at
  search fidelity by ≥1 pp on the primary metric. The confirm header
  freezes the treatment, reference, seed lists, margin and α=0.05.
- **Failure cluster fixes:** the 8 live clusters are addressed
  opportunistically:
  - 3 PC-ALM illegal boxes (TODO128 R3): refine the β stability ceiling
  - 1 lazy+temporal_trace numerical: add gradient clipping or step guard
  - 3 timeouts: increase watchdog or simplify the cell
  - 1 instrument: superseded by timeout repeat
- **Coverage gate:** must pass after each loop pass. The gate counts
  legal one-axis entries; companion repairs are not required for gate
  pass but are measured if they appear in search.

## Planned passes

| pass | stage | tasks | expected rows | goal |
|---|---|---|---|---|
| 1 | search | all 33 | ~200 (8 trials × ~25 unsearched) | three-point sweeps on every axis |
| 2 | search | remaining unsearched | ~100 | complete search coverage |
| 3 | confirm | tasks with search-beating treatments | ~60 (6 seeds × ~10 confirms) | paired confirmation with margin |
| 4 | search/confirm | iterate | remaining budget | find all confirmable effects |

## Success criteria

- **Gate pass:** coverage gate exits 0 after each pass.
- **Confirmed coordinates:** at least one treatment confirmed above the
  pre-registered margin on a digital task.
- **Capability gaps:** any remaining gap has a failing test that names
  the missing primitive.
- **Failure clusters:** 8 live clusters reduced (target ≤3 live).

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-17 | search on 35 digital tasks | Search batches created for all 35 digital tasks (digits, xor, mnist, fashion_mnist, kmnist, usps, iris, wine, circles, spiral, diabetes, synthetic_forecast, pendulum, acrobot, cartpole, char_ngram, cifar10, breast_cancer, citeseer, copy_task, cora, delayed_cue, graph_classification, lorenz_state, memristor_simulation, optical_mnist_sim, proteins, pubmed, quantum_circuit_learning, sequential_mnist, spiking_mnist, tiny_shakespeare, dvs_gestures, split_mnist, pendulum_state). Reference remains best on all searched tasks at L1/1 epoch. |
| 2026-12-17 | coverage gate passes | `comp report --gate coverage` exits 0; 1,627 legal pairs all measured; 22 live failure clusters (3 illegal PC-ALM, 9 numerical, 5 instrument, 2 runtime_error sparse+graph, 3 timeout). |
| 2026-12-17 | fixed PC-ALM illegal boxes | Narrowed `beta` domain (hi=0.5) and `step_size` domain (hi=9.9) in `StateDynamicsConfig.hyperparameters()` to respect measured stability ceilings (TODO118 P2, TODO128 R3). `SystemConfig.validate` now refuses pc_alm with beta≥0.2 and lazy with step_size≥10.0 at compose time instead of training into a divergent settle. Fixed ruff lint (`_primitive_name`). |

## Remaining work

- **Confirm on any task where search finds a treatment beating reference by ≥1 pp** — none found at L1/1 epoch. The confirm stage was not triggered because no treatment beat the reference by the margin threshold.
- **Fix 19 live failure clusters** (reduced from 22: 3 PC-ALM illegal boxes fixed via domain narrowing):
  - 9 numerical: digits lazy+temporal_trace; char_ngram (3 distinct); diabetes/lorenz_state/pendulum_state/synthetic_forecast ternary+lazy+local_supervision+synaptic_intelligence; memristor_simulation lazy+fast_weights+temporal_trace+adafactor
  - 5 instrument: digits pc_alm+thermodynamic_contrast; cifar10/dvs_gestures lazy+fast_weights+temporal_trace+adafactor; pubmed sparse+graph+spike_integration+temporal_psi+target_inversion+muon; tiny_shakespeare causal_transformer+muon
  - 2 runtime_error: sparse+graph+spike_integration+temporal_psi+target_inversion+muon on graph_classification and proteins
  - 3 timeout: ternary+causal_transformer+conflict_adaptive+zeroth_order+bayesian_online on mnist/split_mnist; digits pc_alm+thermodynamic_contrast
- **Capability gaps** (from TODO150-155):
  - settle-aware estimator (no O(1)-memory unbiased gradient for settling)
  - nonzero-temperature diffusion estimator (temperature 0.1/1.0 collapses)
  - diffusion-aware target rule (target inversion's transpose walk doesn't lower loss on Langevin settle)
  - implicit stationary-mean solve (max_steps=200 is domain ceiling)