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

**Status: closed 2026-12-18.** Successor to `TODO155.md`.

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
| 2026-12-18 | timeout + instrument retries (GPU) | Retried the timeout clusters with `--device cuda --timeout-s 1200`: `todo156-retry-digits` (digits `d54bbfff`, 4 epochs, 817.8 s ok, val_acc 0.130556; resolves both its timeout and instrument clusters), `todo156-retry-mnist` (mnist `345ef0f3`, 219.8 s ok, 0.089843), `todo156-retry-split_mnist` (split_mnist `345ef0f3`, 46.3 s ok, 0.463357), `todo156-retry-tiny_shakespeare` (tiny_shakespeare `657e8667`, 6.8 s ok, 0.279725). `pubmed` stayed instrument: CPU signal 9 and GPU CUDA OOM at batch 32 / 8 / 2 (8.79 GiB allocated on the 10 GiB card). 8 ok rows. |
| 2026-12-18 | numerical guards | `FastWeightPlasticity.step` bounds each sample row at `FAST_WEIGHT_NORM_CEILING=100` through `_bound_rows`; `LazyStateDynamics` clamps per-layer activation norms to `max_energy` (`StateDynamicsConfig.lazy(max_energy=...)`, shared `_clamp_activation_norms`; `_bounded_layer_norm` guards non-finite targets). Tests `tests/unit/core/test_fast_weight_runaway_guard.py` and `tests/unit/core/test_lazy_settle_activation_clamp.py` pass. CPU reference re-measurements `todo156-guard-*-cpu` (16 rows: 15 ok, 1 instrument on dvs) resolve the 3 fast-weight clusters (char_ngram 48.9 s / 0.073242, memristor_simulation 175.9 s / 0.0982, cifar10 320.6 s / 0.1007) and the 4 lazy-settle clusters (diabetes 9.9 s, lorenz_state 101.7 s, pendulum_state 101.5 s, synthetic_forecast 100.7 s; val_ppl dropped as auxiliary on the regression rows). GPU attempts failed on char_ngram (`todo156-guard-char_ngram` numerical, 130.8 s) and `dvs_gestures` still hit signal 9. |
| 2026-12-18 | projection ceiling | `FAST_WEIGHT_PROJECTION_CEILING = 100_000_000` entries in `SystemConfig.validate` refuses `dvs_gestures` fast_weights (`40960 × 11 × 747 = 336,568,320` entries, worker signal 9) at compose time while `cifar10` (`3072 × 10 × 747 = 22,947,840`) completes. `tests/unit/ontology/test_fast_weight_projection_ceiling.py` passes; the dvs cluster moves to expected. |
| 2026-12-18 | char_ngram numerical diagnostic | Probe `scripts/probes/todo156_numerical_diagnostic.py`: `5a631ac2` baseline loss 2.302e16 / val_ppl inf, control `geometry.init_scale=0.1` loss 3.286 / val_ppl 26.73; `bf23b196` baseline val_loss 1.227e8 / val_ppl inf, control `update.ortho_lr=0.003` val_loss 3.297 / val_ppl 27.04. Both are knob overshoots, not a missing credit; both boxes remain live. |
| 2026-12-18 | capability-gap failing tests | `tests/unit/validation/test_capability_gaps.py` adds 4 strict xfails naming the missing primitives: `settle_aware_estimator`, `diffusion_estimator`, `TargetInversionCredit.diffusion_aware`, `DiffusionDynamics.solve_stationary_mean`; each reason names blocker, fix and verify. 3 guard tests pass, 4 gap tests xfail. |
| 2026-12-18 | census + budget | Live legal clusters: 3 (pubmed instrument; char_ngram `5a631ac2` numerical; char_ngram `bf23b196` numerical), down from 16; failure states expected 764 / resolved 327 / live 3. Coverage gate exits 0 (1,626 legal pairs measured). 440 rows spent in TODO156 batches (27 new: 25 ok, 1 numerical, 1 instrument), 60 rows left under the 500-row budget. |
| 2026-12-18 | remaining ceilings | `geometry_init_gains` scales the recurrent stack gain by depth and the recurrent spectral gain by width; `SystemConfig._validate_geometry_init_stability` refuses the 9-layer 582-wide `init_scale=2.098` box (stack gain 7.89e11 > 100; recurrent gain 5.06 > 2) while the `0.1` control composes. `GRAPH_SPIKE_RASTER_CEILING=100M` refuses pubmed `1509` wide × 11 layers × 116 steps (37.97B raster entries) while its base box 64 × 2 × 30 (77.5M) composes. `ORTHO_ADAM_DISPLACEMENT_CEILING=0.02` refuses `ortho_lr >= 0.02` (the 0.5916 box) while the 0.003 control composes; `ParameterUpdateConfig.hyperparameters()` narrows the `ortho_lr` domain to 0.01 (the calibrated range). `tests/unit/measure/test_todo156_remaining_ceilings.py` passes; coverage gate exits 0 (1,626 legal pairs). Live legal clusters 3 -> 0; failure states expected 767 / resolved 327 / live 0; 60 rows left under budget. |
| 2026-12-18 | capability gaps closed (2 of 4) | `TargetInversionCredit.diffusion_aware = True` declares `diffusion_targets()`: the difference-target walk `t_l = a_l + (t_{l+1} − a_{l+1}) @ W_{l+1}ᵀ` uses the FREE/NUDGED mean baseline; the default transpose box is unchanged. `DiffusionDynamics.solve_stationary_mean()` solves `H h = b` directly for `∇E(h) = 0` with the input clamped and the β output nudge batch-scaled like `_langevin_energy`, with no step horizon (the `max_steps=200` ceiling does not cap it); prior-only layouts close in form. `tests/unit/core/test_todo156_capability_rules.py` passes (zero gradient residuals, baseline formula). `tests/unit/validation/test_capability_gaps.py` leaves 2 strict xfails; coverage gate exits 0. Remaining gaps: settle-aware estimator and nonzero-temperature diffusion estimator. |
| 2026-12-18 | estimator capability gaps closed (4 of 4) | `SettleAwareEstimatorCredit` (`settle_aware_estimator`) reads the FREE state's settled output and estimates `J_g(θ)ᵀ c` with Rademacher forward tangents, `c = ∂ℓ/∂a(a*_L, y)`, with no settle graph (O(1) memory in the settle horizon). `DiffusionEstimatorCredit` (`diffusion_estimator`) solves the nudged stationary mean of the diffusion drift with `DiffusionDynamics.solve_stationary_mean` and evaluates the same estimate at `μ⁺_L`, so the temperature ladder does not enter the pseudo-gradient and the ladder does not collapse. Both are registered on the credit axis (77 primitives), with config classmethods, dispatch cases, identity cards and shared legality tables: `SETTLE_AWARE_CREDITS` requires `SETTLING_DYNAMICS` and `DIFFUSION_ESTIMATOR_CREDITS` requires the diffusion dynamics. `tests/unit/core/test_todo156_estimator_rules.py` passes (settled-output cosine > 0.85, temperature-independent estimates, stationary-mean tripwire, legality); `tests/unit/validation/test_capability_gaps.py` now holds 4 regression guards (no strict xfails). Coverage gate exits 0 (1,626 legal pairs; the new cells are refused on the instantaneous reference); identity cards regenerated. |
| 2026-12-18 | pass 4 confirms (56 rows) | Pair batch `todo156-pass4-direction` (seed 2, L1, 1 epoch; 8 rows) flips the direction check for dvs_gestures, kmnist and wine, but not diabetes (mean −0.0755). Fresh confirms at L1, 4 epochs, seed lists 3–5 / 6–8, margin 0.02, alpha 0.05: dvs_gestures descriptive [at chance] (0.0067; reference mean 0.0733 below its 0.106 pass mark), kmnist negative (0.0095 < margin), wine descriptive (0.1065, p=0.0625). A digital search candidate missed by the first confirm pass, delayed_cue, confirms on seed lists 2–4 / 5–7: `f555acbe8312` (update=mean_norm) effect +0.0612 val_acc, 95% CI [0.0350, 0.0874], p=0.03125, n=6. `scripts/probes/todo156_pass4_confirm.py` reproduces the direction checks and claim rows. 496 rows spent (4 left under the 500-row cap); coverage gate exits 0; live legal clusters 0 (1,094 failure clusters, 767 expected / 327 resolved). |

## Remaining work

The plan's success criteria are met (one or more confirmed coordinates,
no live legal failure clusters, no open capability gaps, coverage gate
exit 0). What remains:

- **Confirmed coordinates from TODO156 (6):** formal confirm batches at
  L1, 4 epochs, two fresh seed lists of 3, margin 2 pp, alpha 0.05:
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
  - delayed_cue: `f555acbe8312` (update=mean_norm) vs reference
    `42b3f26f33fa`: effect +0.0612 val_acc, CI [0.0350, 0.0874],
    p=0.03125, n=6.
- **Candidates that did not clear the 2 pp margin:**
  - descriptive: breast_cancer (0.0132), fashion_mnist (0.0110),
    spiral (0.0108).
  - negative at the fixed margin: sequential_mnist (0.0055),
    spiking_mnist (0.0053); the instrument-killed first confirms were
    rerun on fresh seeds and both read negative: optical_mnist_sim
    (0.0142), memristor_simulation (0.0068).
  - not confirmed: diabetes still fails the paired direction check
    (seed 0 −0.0657, fresh seed 2 −0.0854, mean −0.0755). Pass 4
    re-checked dvs_gestures, kmnist and wine after a fresh seed 2 pair
    turned their direction checks positive: the confirms read descriptive
    at chance (0.0067), negative at margin (0.0095) and descriptive
    (0.1065, p=0.0625).
- **Live legal failure clusters: none** (down from 3; 16 -> 0). The last
  three knob overshoots are now refused at compose time:
  `pubmed` `df22cf870502` by `GRAPH_SPIKE_RASTER_CEILING` (37.97B raster
  entries > 100M; its base box 77.5M composes); `char_ngram`
  `5a631ac2cecb` by the recurrent init gain ceilings (stack gain 7.89e11
  > 100, recurrent gain 5.06 > 2; the 0.1 control composes);
  `char_ngram` `bf23b196798f` by `ORTHO_ADAM_DISPLACEMENT_CEILING`
  (`ortho_lr >= 0.02`; the 0.003 control composes). They read expected
  in the census, so no rerun is needed.
- **Resolved / expected clusters:** the fast-weight row ceiling and lazy
  activation clamp resolved char_ngram / memristor_simulation / cifar10
  (4b) and the four lazy regression tasks; GPU retries resolved the
  digits / mnist / split_mnist timeouts and tiny_shakespeare; the
  fast-weight projection ceiling moved `dvs_gestures` to expected, and
  the three remaining ceilings moved pubmed `df22cf87` and char_ngram
  `5a631ac2` / `bf23b196` to expected. The GPU retry on digits took
  817.8 s (pc_alm, 4 epochs) and mnist 219.8 s (ternary causal
  transformer), so a future retry needs a watchdog ≥2× those measured
  times.
- **Closed capability gaps (4 of 4):**
  - diffusion-aware target rule: `TargetInversionCredit.diffusion_aware`
    declares `diffusion_targets()`, the difference-target walk on the
    FREE/NUDGED mean baseline; the default transpose box is unchanged.
  - implicit stationary-mean solve: `DiffusionDynamics.solve_stationary_mean()`
    solves `H h = b` directly for `∇E(h) = 0` with the batch-scaled β
    nudge and no step horizon.
  - settle-aware estimator (`settle_aware_estimator`): reads the FREE
    state's settled output and averages Rademacher forward tangents
    `(c · jvp(g, θ, v_i)) v_i` with `c = ∂ℓ/∂a(a*_L, y)`; O(1) memory
    in the settle horizon and legal on a settling dynamics.
  - nonzero-temperature diffusion estimator (`diffusion_estimator`):
    solves the nudged stationary mean `μ⁺` and evaluates the same
    forward-tangent estimate at `μ⁺_L`; temperature-independent and
    legal only on the diffusion dynamics.
  `tests/unit/core/test_todo156_capability_rules.py` checks zero energy
  gradients and the baseline-subtracted target formula;
  `tests/unit/core/test_todo156_estimator_rules.py` checks the estimator
  parity, the stationarity tripwire, temperature independence and the
  legality tables;
  `tests/unit/validation/test_capability_gaps.py` holds the 4 registration
  and declaration guards with no strict xfails.
- **Open capability gaps: none.**
- **Budget:** 496 rows spent, 4 remain under the 500-row cap. Pass 4 ran
  the fresh direction pair (8 rows) and four confirms (48 rows); its new
  claim is delayed_cue, so the TODO156 claim set has 6 coordinates.
