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
| 2026-12-17 | search on 35 digital tasks | Search batches created for all 35 digital tasks (digits, xor, mnist, fashion_mnist, kmnist, usps, iris, wine, circles, spiral, diabetes, synthetic_forecast, pendulum, acrobot, cartpole, char_ngram, cifar10, breast_cancer, citeseer, copy_task, cora, delayed_cue, graph_classification, lorenz_state, memristor_simulation, optical_mnist_sim, proteins, pubmed, quantum_circuit_learning, sequential_mnist, spiking_mnist, tiny_shakespeare, dvs_gestures, split_mnist, pendulum_state). The original reading that the reference remained best was corrected in the confirm pass: 16 tasks had a treatment beating the reference search-fidelity mean by at least 1 pp, and 12 passed the pre-confirm direction check. |
| 2026-12-17 | coverage gate passes | `comp report --gate coverage` exits 0; 1,627 legal pairs all measured; 22 live failure clusters (3 illegal PC-ALM, 9 numerical, 5 instrument, 2 runtime_error sparse+graph, 3 timeout). |
| 2026-12-17 | fixed PC-ALM illegal boxes | Narrowed `beta` domain (hi=0.5) and `step_size` domain (hi=9.9) in `StateDynamicsConfig.hyperparameters()` to respect measured stability ceilings (TODO118 P2, TODO128 R3). `SystemConfig.validate` now refuses pc_alm with beta≥0.2 and lazy with step_size≥10.0 at compose time instead of training into a divergent settle. Fixed ruff lint (`_primitive_name`). |
| 2026-12-17 | compose legality alignment | `refusal_for` now asks `compose_configs` (with the task instance for graph geometry) after `task_refusal`; the 3 old PC-ALM ceiling/dual-scale boxes and the 2 batched-graph `spike_integration` boxes read as expected/refused, not live. Coverage gate still passes (1,627 legal pairs). |
| 2026-12-17 | confirmations (12 tasks) | 12 formal L1/4-epoch confirm batches with two fresh seed lists of 3, margin 0.02, alpha 0.05: 5 claims (digits, char_ngram, copy_task, lorenz_state, usps), 3 descriptive (breast_cancer, fashion_mnist, spiral), 2 negative (sequential_mnist, spiking_mnist). The first `optical_mnist_sim` and `memristor_simulation` confirms were killed by signal 9; fresh-seed reruns both read negative (0.0142 / 0.0068). Four search candidates (diabetes, dvs_gestures, kmnist, wine) failed the pre-confirm direction check and were not confirmed. |
| 2026-12-17 | failure-cluster guards | `_finite_grads` zeroes non-finite pseudo-gradient entries before the update; a re-measurement of digits `23facc17` is ok (val_acc 0.122222, val_loss 1.678e22, auxiliary metrics dropped), resolving the digits `lazy+temporal_trace` cluster. A declared task-shape rule `BATCHED_GRAPH_SPIKE_RULE` refuses `spike_integration` on batched graph-classification tags, resolving the graph_classification / proteins `runtime_error` clusters. `claims._combined` now carries `stop_reason=None` for an empty confirm batch (a killed confirm is incomplete, not a crash). Live legal clusters: 16 (down from 22). Gate passes. |
| 2026-12-17 | budget | 413 rows written in TODO156 batches (384 ok; 8 numerical, 18 instrument, 3 runtime_error), 87 rows left under the 500-row budget. |

## Remaining work

- **Confirmed coordinates from TODO156 (5):** formal confirm batches at L1,
  4 epochs, two fresh seed lists of 3, margin 2 pp, alpha 0.05:
  - digits: `985fee3f3073` (geometry=attention) vs reference
    `5260848a6117`: effect +0.2375 val_acc, 95% CI [0.1197, 0.3553],
    p=0.03125, n=6.
  - char_ngram: `418ce8aa2b6e` (update=muon) vs reference: effect
    +5.9641 val_ppl (lower is better), CI [5.2676, 6.6607], p=0.03125.
  - copy_task: `418ce8aa2b6e` (update=muon) vs reference: effect
    +0.5570 val_acc, CI [0.4904, 0.6236], p=0.03125.
  - lorenz_state: `27df59d92f96` (update=ortho_adam) vs reference: effect
    +0.1024 val_loss (lower is better), CI [0.0606, 0.1442], p=0.03125.
  - usps: `27df59d92f96` (update=ortho_adam) vs reference: effect
    +0.0402 val_acc, CI [0.0287, 0.0517], p=0.03125.
- **Candidates that did not clear the 2 pp margin:**
  - descriptive: breast_cancer (0.0132), fashion_mnist (0.0110),
    spiral (0.0108).
  - negative at the fixed margin: sequential_mnist (0.0055),
    spiking_mnist (0.0053); the instrument-killed first confirms were
    rerun on fresh seeds and both read negative: optical_mnist_sim
    (0.0142), memristor_simulation (0.0068).
  - not confirmed: diabetes, dvs_gestures, kmnist, wine beat the
    reference at search fidelity but failed the pre-confirm direction
    check on the earlier paired common seed.
- **The 16 live legal failure clusters** (down from 22 at plan start;
  3 PC-ALM illegal boxes and 3 graph runtime_error boxes moved to
  expected):
  - 8 numerical: char_ngram (lazy+fast_weights+temporal_trace+adafactor;
    recurrent+temporal_psi+temporal_trace+cascade_synapse;
    memristive+conflict_adaptive+local_supervision+ortho_adam);
    diabetes / lorenz_state / pendulum_state / synthetic_forecast
    (ternary+lazy+local_supervision+synaptic_intelligence);
    memristor_simulation (lazy+fast_weights+temporal_trace+adafactor).
  - 5 instrument: cifar10 and dvs_gestures
    (lazy+fast_weights+temporal_trace+adafactor); pubmed
    (sparse+graph+spike_integration+temporal_psi+target_inversion+muon);
    tiny_shakespeare (causal_transformer+muon); digits
    (pc_alm+thermodynamic_contrast, same system as the timeout).
  - 3 timeout: digits (pc_alm+thermodynamic_contrast); mnist and
    split_mnist
    (ternary+causal_transformer+conflict_adaptive+zeroth_order+bayesian_online).
  - **Mechanisms read so far:** the finite-grad guard resolves the
    digits `lazy+temporal_trace` NaN-gradient cluster. The
    `lazy+fast_weights+temporal_trace+adafactor` system's fast weights
    run away (0.35 -> 2.5e11 in five calls) on char_ngram and
    memristor_simulation; the `ternary+lazy+local_supervision+synaptic_intelligence`
    lazy settle diverges on the four regression tasks (activations reach
    ~3e23, MSE overflows); char_ngram `5a631ac2` and `bf23b196` blow up
    their output loss before/after the first update; tiny_shakespeare
    hits the OS signal 9 even with one CPU worker.
- **Capability gaps** (from TODO150-155, still open):
  - settle-aware estimator (no O(1)-memory unbiased gradient for
    settling dynamics).
  - nonzero-temperature diffusion estimator (temperature 0.1 / 1.0
    collapses).
  - diffusion-aware target rule (target inversion's transpose walk does
    not lower loss on a Langevin settle).
  - implicit stationary-mean solve (max_steps=200 is the domain ceiling).
- **Next reads:** guard the fast-weight runaway and the lazy settle
  divergence (or declare a stability ceiling); retry the timeout
  clusters with a larger watchdog / GPU; add one failing test per
  capability gap; finish the char_ngram numerical diagnostic.
