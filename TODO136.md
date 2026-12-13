# TODO136 — evidence verdicts: challenged refusals, full pricing, search outcomes

Status: **active plan, drafted 2026-12-12.** Successor to `TODO135.md`.
TODO135 is the record (architecture, rounds, campaign log). This file is
the queue. A fresh session reads this file first and TODO135 only for
evidence behind a cited row number.

## Why a new file

TODO135 reached 933 lines mixing decisions, history, progress evidence and
remaining work. The system it built is done; what remains is converting
evidence into verdicts. One short active plan accelerates that: no
relitigating settled decisions, no archaeology through campaign logs.

## Baseline (measured 2026-12-12, TODO135 rows 10-16)

- Evidence store `results/exp/`: 20 batches, 918 results (784 ok).
- Coverage gate **PASS** on xor/digits/split_mnist/mnist: 252 legal pairs,
  209 measured, 60 refused, 3 blocked, 0 thin.
- Best: xor 1.0, split_mnist 1.0, mnist 0.9687, digits 0.9444.
- Settled code state: fixed-count claims (planned looks declined,
  sequential sizing deleted); one training path; void constraints applied
  by `task_refusal`; node status cached; vision dataloader cache
  (`f7ff64db`); watchdog floor 30 s (`6d3a4887`).
- 11 commits ahead of `origin/main`, unpushed at drafting. Push needs an
  operator go-ahead. Nothing is running; no supervisor lock held.
- ovh stood down by the operator. Its node path is proven (fan-out,
  update, artifact + WAL recovery) at 0.33x local speed.

## Decisions already made (do not relitigate)

| decision | consequence |
|---|---|
| Claims are fixed-count; no planned looks, no sequential sizing | Confirm batches freeze full seed lists; `CONFIRM_PER_LIST = 5` house floor |
| CPU is the campaign device | GPU measured slower at current cell sizes (twice). Revisit only with a fresh benchmark |
| Digital substrate first (2026-12-12) | `digital` cells carry the verdicts (W2–W5, W7); other substrates stay priced/working as secondary coverage, but substrate-variant tuning waits until digital verdicts close |
| Probes run on xor/digits | mnist only to confirm a verdict, never to explore |
| Remote compute gets disjoint work or none | Identical fan-out duplicated 180/181 keys; idle duplication is waste |
| No code changes during a loop run | Fingerprint would invalidate the in-flight batch lineage |
| Refusals are hypotheses | Every refusal rule gets a bypass probe verdict before it is trusted or changed |

## Workstreams

### W1 — push and hygiene (operator-gated, minutes)

Next step: operator go-ahead, then `git push origin main`; re-run dev-env
smoke and the measure unit suite on arrival at the remote.

Done when: `origin/main` equals local HEAD and the tree is clean.

### W2 — C5: geometry x shape refusal audit (fast, digits/xor)

Fourteen refused rows sit in the store failure map. Enumerate the exact
geometry x task pairs, then probe each geometry directly through
`evaluate_cell` on digits/xor (pattern:
`scripts/probes/todo135_refusal_challenges.py`). For each pair, record:
rule source in `search_space.py`, probe outcome (trains / dies by same
rule / dies differently), verdict (confirmed / wrong / conditional).

Done when: every pair has a locked verdict test; any wrong rule is fixed
at its declaration with the probe as the failing case first.

**Verdict 2026-12-12 (done, `56ae215b`).** The 14 rows are xor×{conv,
nca, spatial_lattice, graph} (2 each) and graph×{digits, mnist,
split_mnist} (2 each), all `geometry × task shape disagreement`.
Probe (`scripts/probes/todo136_refusal_settle_probes.py`, bypass =
`task_refusal` patched out in-process): conv on xor/char_ngram dies in
training (tensor size mismatch) and graph on xor/digits dies demanding
`edge_index` — confirmed. NCA and spatial_lattice train bypassed on
xor/char_ngram (nca reshapes flat input onto its grid; a spatial
lattice projects any input width onto its sites) — rule wrong for
both. Fixed at the declaration: rank>=3 now applies to conv only
(`search_space._is_geometry_task_compatible`); locks in
`test_task_shape_refusal_lock`. Legal counts shift accordingly (flat
tasks gain legal nca/spatial_lattice entries) — re-derive the gate
after W4 re-measures under the new fingerprint. (Done for xor
2026-12-12: reference+nca+spatial_lattice measured ok under the new
fingerprint; its two stale refused-classified legal rows now read
measured.)

### W3 — C6: settle dynamics with their required partners

Startup paired settle dynamics with the reference credit/geometry, so
their 0-ok rows are pairing artifacts until proven otherwise. Enumerate
each dynamics' legal partner sets from the compose rule messages /
AxisSpecs (diffusion needs recurrent geometry; error_predictive_coding
and predictive_settling need equilibrium/forward_only/local_goodness/
thermodynamic credits; pc_alm dynamics needs pc_alm/thermodynamic
credits; spike_integration needs spiking/target_inversion/target_prop/
temporal_trace credits). Probe the legal matrix on digits; survivors go
to loop search.

Done when: each settle dynamics has at least one legal pairing measured
on digits (ok row or a named runtime defect with a lock), instead of an
uninformative startup death.

**Verdict 2026-12-12 (done, `56ae215b`).** Legal matrix on digits
(`task_refusal` over geometry×credit, digital/null/euclidean):
diffusion→recurrent×{forward_tangent, homeostatic, score_function,
target_inversion, temporal_trace, zeroth_order};
error_predictive_coding/predictive_settling→feedforward×{local_goodness,
thermodynamic_contrast} + recurrent×thermodynamic_contrast;
pc_alm→{feedforward, recurrent}×{pc_alm, thermodynamic_contrast};
spike_integration→feedforward×{target_inversion, temporal_trace}.
All five train on digits under one legal pairing each at a 4-batch
budget (probe script above; `val_acc` chance-level, matching the
energy_minimization control — trainability, not quality). No runtime
defect found. Locks pin one legal pairing per dynamics plus refusal
of the startup (feedforward+gradient) pairing. Survivors go to W5
search; quality verdicts belong there, not to this probe.

### W4 — pricing expansion to all registered tasks

Only four tasks are priced. List every registered task from the task
registry, group by cost class and loader type (cheap tabular/toy,
vision, sequence/RL/graph specials), and run
`comp loop --up-to explore` per group with a named result budget.
Reference vision cells now cost ~5 s amortized; settle cells still
40-300 s, so order groups cheap-first and let prices decide later
budgets. Store prices from before `f7ff64db` are stale-high for vision
entries — re-derive from new-version rows only.

Done when: every registered task is either priced (entries carry
`price_s`), classified refused/blocked per legal pair, or named blocked
with the blocking cause. The coverage gate then has a meaningful
all-task reading.

**Census 2026-12-12.** 35 registered tasks, 68 coverage entries each
(2,380 entries; 1,562 legal under the C5 fix). Only xor/digits/
split_mnist/mnist carry rows (209 measured / 60 refused / 3 blocked on
the old fingerprint); the other 31 are entirely `not_measured`, so the
all-task gate reads 1,360 legal entries not_measured. Reference
systems are legal on 34/35 tasks. Named blocked: **delayed_cue** —
0 legal one-axis entries (time_major task; the feedforward reference
is refused by the geometry×shape rule, and every one-axis variant
keeps either the wrong geometry or a flat credit), so it needs a
paired recurrent+sequence-credit reference before pricing. Groups,
cheap-first: G1 cheap tabular/toy (iris, wine, breast_cancer,
diabetes, circles, spiral, char_ngram) — running 2026-12-12 under
`56ae215b`, budget 600 results; G2 cheap synthetic/scientific
(lorenz_state, pendulum_state, synthetic_forecast,
quantum_circuit_learning, memristor_simulation); G3 vision
(fashion_mnist, kmnist, usps, cifar10, optical_mnist_sim,
sequential_mnist, spiking_mnist — data present locally); G4 specials
(graph corpora present locally; copy_task; tiny_shakespeare token
lane; dvs_gestures; RL cartpole/acrobot/pendulum deferred as costly —
a 4-batch cartpole probe took 5–120 s/cell).

**G1+G2 priced 2026-12-12 (under `56ae215b`, CPU, 4 workers).**
G1 (budget 600, spent 600): startup pass 476 written (340 ok / 136
refused), short pass 260 ok. Legal entries priced on all 7 tasks —
mean cell price: iris 0.04 s, wine 0.26, spiral 0.45, breast_cancer
0.57, diabetes 0.68, circles 0.68, char_ngram 2.4 (max 32.5). Thin
where budget ran out before the short stage (breast_cancer/circles/
spiral/char_ngram mostly thin; iris/wine/diabetes mostly measured).
G2 (budget 400, spent 400): startup 340 written (182 ok / 102 refused
/ 56 error-class), short 162 ok. lorenz_state mean 1.09 s,
pendulum_state 1.26, synthetic_forecast 1.32 — priced, measured+thin.
memristor_simulation priced but costly (mean 32.6 s, max 368 s; 7
legal entries blocked by instrument kills). **quantum_circuit_learning
named blocked:** all 49 legal cells error `numerical` (non-finite
loss, reference included) at startup settings. Priced-or-named-blocked
now: 16/35 tasks (incl. the original four, excl. delayed_cue).

**G3a priced 2026-12-12.** Loop on usps/fashion_mnist/kmnist
(budget 300, spent 300: startup 148 ok / 51 refused, short 147 ok).
usps cheap (mean 2.0 s/cell, 47/51 legal measured); fashion_mnist
mean 33.1 s (median 17.0, max 304) and kmnist mean 29.4 s (median
15.6, max 322) — priced, mostly thin. Accounted (priced or
named-blocked incl. delayed_cue): 20/35.

**G3b priced 2026-12-12.** Loop on cifar10/optical_mnist_sim/
sequential_mnist/spiking_mnist (budget 350, spent 350: startup 198 ok
/ 72 refused, short 150 ok). All four priced; mean cell price
24.4–37.4 s (median ~17–18 s, max 170–438 s), measured+thin, no
systemic error class. Accounted: 24/35. Remaining 11: the five graph
tasks, copy_task, tiny_shakespeare, dvs_gestures, and RL×3 (G4a
launched 2026-12-12 on the graph tasks + copy_task +
tiny_shakespeare, budget 550; dvs_gestures and RL split out as costly).

**G4a priced 2026-12-12.** Loop on the five graph tasks + copy_task +
tiny_shakespeare (budget 550, spent 550: startup 227 ok / 215 refused,
short 283 ok). Graph tasks cheap (mean 0.09–3.07 s/cell; pubs/transductive
best rows graph+gradient: cora 0.444, citeseer 0.262, pubmed 0.738,
proteins 0.6413, graph_classification 0.6579); copy_task mean 2.54 s
(best 0.592). tiny_shakespeare priced but extreme: mean 240 s/cell,
14/32 legal blocked by instrument timeouts, best 0.3613
(causal_transformer). Two graph tasks carry 6 unattributed runtime
errors each → insight 15 / F11. Accounted: 31/35 (dvs_gestures + RL×3
running as G4b, budget 400).

**F2 closed 2026-12-12 (fix + lock + re-price).** Root cause: quantum
was the only domain task treating `max_batches=0` as literal zero
(`domains/quantum.py` `is not None` check vs every sibling's truthiness
check for the system's unlimited convention) — validation evaluated
zero batches and returned infinite loss, killing all 49 legal cells
`numerical`. One-line fix at the declaration + lock in
`test_domains.py`; quantum re-measured every-option: 49 ok / 19 refused.

**F3 closed 2026-12-12 (paired probe + measure).** recurrent ×
{eligibility_prop, rtrl_reference, unbiased_rtrl} all train on
delayed_cue (probe, chance at 4 batches) and are measured ok into the
store (3 ok rows, epochs=2). The blocker was one-axis entry generation,
not the task; full delayed_cue pricing via paired entries remains
entry-generation work, but the paired core is priced.

**G4b priced 2026-12-12 — W4 complete.** Loop on dvs_gestures/
cartpole/acrobot/pendulum (budget 400, spent 400: startup 164 ok /
104 refused, short 232 ok). All far cheaper than feared: dvs_gestures
mean 1.93 s/cell (median 0.36), cartpole 1.89, acrobot 10.4, pendulum
19.8. RL tasks restrict to error-blind credits (11 `rl_credit_must_be_
error_blind` refusals each, 39 legal entries); their metric is return,
not accuracy — homeostatic holds the best row on all three RL tasks
(cartpole 144.0, acrobot −77.3, pendulum −505.2 spatial_lattice).
**Every registered task is now priced, classified, or named-blocked
(35/35).** All-task gate reads: 825 measured, 694 thin, 739 refused,
34 blocked, 21 unattributed, 67 not_measured (delayed_cue's refused
one-axis entries) of 1,562 legal pairs — thin entries are the short
stage budget remainder, priced but single-seed.

**F11 closed 2026-12-12 (per-graph broadcast landed + locks).**
Root cause, localized per class on graph_classification (570 nodes vs
32 graphs): (1) estimator credits re-ran the geometry functionally
with `(x,)` only — no `edge_index`/`batch` — so the graph geometry
fell back to node mode and produced 570 rows against 32 targets;
(2) the settle kernel assumed uniform rows while
`GraphGeometry.settle_blocks` returns node-rowed hidden acts under
graph-rowed logits; (3) `LazyStateDynamics.settle` dropped `**kwargs`
entirely, then hit the same pooled mismatch. Fix at the declarations:
the pipeline stamps filtered graph kwargs on settled states
(`SystemState.graph_kwargs`, `_run_phases`) and estimator credits
forward them on every functional call
(`_estimators._forward_kwargs`, gated on `accepts_graph_kwargs`);
`SubstrateSettleKernel` takes the geometry's `PoolContext` (one new
single-source lookup, `_utils.pool_context_of`, now also used by the
credit FA path): top-down errors are shared to nodes via the pool
transpose, the head consumes the pooled node stack, pseudo-gradient
correlations pool the head's pre-acts, and Hopfield interaction energy
contracts the pooled pre-act; lazy's sweep applies the same
share/pool and forwards kwargs to `forward_with_intermediates`.
Compiled-settle graph exclusion stays. Verified: graph×{forward_tangent,
score_function, zeroth_order} and graph×{energy_minimization, lazy}×
gradient all train on graph_classification (tiny budgets); estimator
update directions vs gradient on a synthetic batched graph:
score_function cos 0.97, forward_tangent / zeroth_order cos ≈0.20
(positive, noisy-unbiased as designed — not inert). Remaining matrix
failures are named void constraints (pepita/local_goodness geometry,
equilibrium/pc_alm/thermodynamic pairings, eligibility/RTRL
batch-layout) — declared refusals, not runtime defects. Locks:
`test_compiled_settle_falls_back_on_graph_geometry` (now trains eager)
and `test_batched_graph_estimator_credits_and_settles_train`.
Store consequence: graph_classification/proteins entries under these
credits/dynamics reclassify refused/unattributed → ok only after a
re-measure loop under the new fingerprint (cheap: graph tasks
0.09–3.07 s/cell — queued under Remaining work).

**F8 closed 2026-12-12 (no hollow accuracy + scored coverage).**
Diagnosis refined: the primary-metric plumbing was already correct
(regression rulers read `val_loss`/minimize; `_best_per_task` already
named min-loss systems). The hollow part was the `val_acc = 0.0`
sentinel emitted by both validate paths on every regression row
(112/112 diabetes rows), plus coverage counting any ok row as
measured regardless of a primary score. Fix at the declarations:
`SystemTrainer.validate` and `DomainTrainer._validate` omit `val_acc`
for floating targets (the tabular `evaluate()` already omitted its
`accuracy` the same way); the harvest best-snapshot consumer falls
back to `-val_loss` when `val_acc` is absent; `report._classify`
counts seeds only from ok rows with `score() is not None` (unscored
ok rows classify `unattributed`, never measured/thin). Verified:
diabetes reference cell metrics now carry `val_loss` with no
`val_acc` key; digits unchanged. Lock:
`test_regression_rows_name_a_best_by_loss`. Residual cosmetic item:
`train_acc` still emits on regression rows (epoch record) — no
consumer reads it as a quality signal; left as-is. Old store rows
keep their written `val_acc = 0.0` until re-measured; reports no
longer surface it as best/measured evidence.

**F10 analysis 2026-12-12 (paired table regenerated; candidates named).**
Probe `scripts/probes/todo136_paired_ablation.py` (same task/seed/
epochs/fidelity/batch pairing; numeric settings inside `params` still
vary, so deltas read as axis-at-its-settings — the update-axis
+0.44…+0.48 medians on digits are a settings effect, euclidean
starting step vs adaptive defaults, not a pure axis effect). Digits
paired medians (n≥2): geometry vs feedforward — attention +0.4667/5,
nca +0.2778/4, spatial_lattice +0.1694/6, ntm +0.1417/4; credit vs
gradient — random_projections −0.0083/5, pepita −0.0125/6 (parity),
score_function next below the top slice; dynamics vs instantaneous —
energy_minimization −0.0028/21, lazy +0.0069/12 (parity at paired
settings). Xor is saturated (all medians 0 except tile/ntm geometry
−0.49…−0.51) — confirms xor as smoke test only. Confirm candidates
for the M5 packet (sizing evidence only, all need fixed-settings
paired confirm batches): (a) attention vs feedforward on digits
(store best 0.9528; paired geometry lead); (b) pepita vs gradient on
cifar10 (store best 0.4321; digits parity makes it a substrate/task
interaction question); (c) predictive_settling+local_goodness vs
reference on digits (0.3306 forced pairing — the only above-plateau
settle lead). No confirm batch runs until the operator packet (W6).

**F9 verdicts 2026-12-12 (alignment audit, probe
`scripts/probes/todo136_gradient_alignment.py`).** Fixed real digits
batch (32 rows), digital/ff, seeded-identical init, exact CE backprop
as reference (gradient control cos 0.9999 validates ordering).
Aligned: pepita 0.949, hybrid 0.715, score_function 0.868 (0.960 at
256 samples). Weakly aligned / sample-starved unbiased estimators:
forward_tangent and zeroth_order cos 0.032 at 8 samples → 0.154/0.152
at 256 (√samples scaling — variance, not defect; norm ratios 6–45×,
bounded downstream by update clipping); random_projections 0.455
(norm 0.015× — aligned but tiny); local_supervision 0.407. Settle
family weakly aligned with a ~0.3 ceiling, descent-positive in every
variant: thermodynamic_contrast×energy_minimization 0.278 (beta→0.05
unchanged 0.277; long settle worse 0.104, small-step long 0.223 —
ceiling is truncation/symmetric-weight gap, not the beta limit),
local_goodness×predictive_settling 0.313, pc_alm×pc_alm 0.296 —
consistent with their partial-learning store rows, not tuning alone
and not defects by the descent criterion. Structurally not backprop
(by design): homeostatic 0.007 (descent yes incidentally),
temporal_trace×instantaneous 0.012 / descent NO (eligibility needs
temporal structure a static batch lacks), temporal_trace×diffusion
−0.066 / descent NO. Named gaps: (1) spike_integration defaults are
silently inert with temporal_trace — zero spikes fired (max hidden
|act| 0.60 < threshold 1.0) so the pseudo-gradient is exactly zero;
at threshold 0.2 it fires but stays orthogonal on static input
(cos 0.02) — default-threshold inertness is the named cause of the
chance-level spike store rows, and the knob is search-reachable
(domain 0.1–5.0); (2) target_inversion cos ≈0.000 / descent NO —
one-pass inversion at init is orthogonal; parity needs iterated
inversion to consistency (truncation gap, no iteration knob in the
starting config); (3) local_contrastive cos 0.019 with norm ratio
410× — orthogonal direction, unnormalized magnitude (bounded only by
update clipping). No family classified defect-by-code: every
non-aligned verdict has a named mechanism (variance, truncation,
temporal-structure requirement, threshold scale). Flat-family store
verdicts (W5) therefore read as: pepita-class mechanisms learn,
estimator class needs sample budget, settle class learns partially
at a ~0.3 alignment ceiling, temporal/homeostatic/target-inversion
class is not in the backprop family at these settings.

**F6 verdict 2026-12-12 (profiled; masked-draw fix; price rides
re-measure).** cProfile of a reference cell at campaign scale
(epochs=2, unlimited batches): 19.1s profiled / 12.4s unprofiled,
training 16.3s profiled — memristor cost is MNIST-scale training
cost (ff/settle cells on 784-dim inputs), not a loader pathology.
Setup ≈1.4s unprofiled, paid once per worker incarnation (tasks are
already cached per process in `evaluate._TASK_CACHE`), ≈11% of a
reference cell and ~3% amortized at chunk width 4. The one wasteful
tier: stuck-at fault values drawn as a full-shape `randint` over
47M pixels to serve the ~1% masked sites (~0.4s profiled per split).
Fixed at the declaration (`domains/analog.py`): values drawn only at
fault positions; distribution preserved, lock
`test_memristor_fault_semantics_after_masked_draw`. Before/after
reference-cell walltimes (unprofiled, same schedule): 12.39s/11.00s
→ 14.85s/11.51s (first/setup-cached) — within machine variance; no
speedup claimed beyond removing the wasted draws. The 32.6s mean /
368s max store prices are settle-training-bound like mnist's; full
re-price rides the queued re-measure loop (Remaining work item 5,
extended to memristor_simulation). Done 2026-12-12: memristor loop
short pass re-measured 88 entries ok under the new fingerprint;
coverage for the task reads 44 measured + 7 blocked (the G2
instrument-kill entries, unchanged).

**F7 closed 2026-12-12 (rung selectable + recorded; kernel speedup
measured).** Plumbing at the declarations: `Schedule.backend`
(auto/reference/kernel/triton, validated in `_SCHEDULE_VALUES`,
round-trips through to_dict/from_dict, splits `measurement_key`
only when non-default so historical auto keys are unchanged);
`evaluate._attach_algorithm_kernel_backend` takes the requested rung
and returns the rung actually run — `reference` never attaches, an
explicit kernel/triton request skips the promoted-status gate but
never momentum refusal or the parity probe, and an unavailable rung
(dispatch ValueError) falls back to reference *recorded*, via
`backend_requested`/`backend_rung` in the cell params (runner merges
params into row conditions, so every row names its rung);
`comp measure --backend` threads it through. `system_hash`
(`cell_key`, structural axes only) deliberately stays rung-invariant
— row identity splits by rung, system identity does not; recorded
deviation from the F7 row's first-draft "split system_hash" wording.
Native-compiled settle was already selectable per-coordinate
(`dynamics.compiled` param, recorded in system params/hash).
Benchmark (probe `scripts/probes/todo136_kernel_rung_bench.py`,
digits ff+gradient, CUDA, momentum=0 rows): kernel rung attaches
under parity lock and wins with size — epochs=2: 0.40s vs reference
0.53s; epochs=8: 0.79s vs 1.61s (2.0×), val_acc 0.4194 vs 0.3972
(one-batch parity gate; trajectories differ at fp noise level).
Momentum carries the standing tension, now quantified per row:
starting euclidean composes with momentum 0.9, kernel requests on
such cells record rung=reference (identical metrics), and the
momentum=0 kernel-eligible cells train far worse at epoch 2
(0.17–0.18 vs 0.46) — kernel coverage of competitive configs still
needs momentum in the kernel update. Compiled settle at the stated
size (digits EM, 8 batches): parity exact, no measurable speedup
after warmup ordering is controlled (eager 0.16s vs compiled 0.15s);
the earlier 48× reading was a first-cell calibration artifact.
Locks: `test_attach_parity_lock` (reference never attaches, kernel
named + recorded, unavailable falls back), `test_schedule_device_lock`
(backend round-trip/key-split/validation). Remaining F7-flavoured
work is the kernel-momentum gap above, not plumbing.

**F11 addendum 2026-12-12 (closed_form_ridge + re-measure).** The
re-measure surfaced a twelfth pooled-shape death in the same class:
closed_form_ridge plasticity received node-rowed hidden acts against
per-graph targets (65×570 vs 32×2 in its ridge solve; modulation
would have failed the same way). Fix: pipeline pools the plastic
read in `_step_psi` (geometry threaded in), `ActivationLayout` now
carries the pool map (graph geometry attaches it), and ridge
`modulate` pools before projecting. Lock:
`test_batched_graph_closed_form_ridge_trains`. Re-measure complete:
graph loop short pass 32 ok + targeted measure of the 12
unattributed entries (EM/lazy/estimators/ridge × graph_classification
+ proteins, all ok) — both graph tasks now read 30 measured + 6 thin,
zero unattributed. Loop explore does not revisit unattributed
entries; targeted `--systems` measure is the reclassification path.

### W5 — C7: search verdicts for flat families

homeostatic, pc_alm (credit), temporal_trace, target_inversion, and any
C6 survivors that train but score low are tuning questions, not defects.
Loop search passes wrote only 8 rows/task — too thin for verdicts. Run
`comp search` per task with a named trial budget: digits first (cheap),
then split_mnist, mnist only for finalists. A family gets a verdict only
after search at its own knobs: "tuned best X" or "still flat after
search", never a startup-settings judgement.

Done when: each flat family carries a tuned verdict row in the store
plus a one-line conclusion in the progress log below.

**Baseline 2026-12-12 (store bests, startup/short settings):**
homeostatic digits 0.108 / mnist 0.123; pc_alm (credit) digits 0.142 /
mnist 0.135; temporal_trace digits 0.142 / mnist 0.135;
target_inversion digits 0.150 / mnist 0.118 (split_mnist binary task
reads far higher for all four). C6 survivors join this list after
their legal-pairing probe rows exist in a store batch (W4/G1 puts none
on digits; the digits search below is their first store evidence).

**Digits search 1 verdicts 2026-12-12.** `comp search --task digits
--trials 64 --choices credit,dynamics --numeric-settings all` (CPU,
serial; 63 ok rows, best overall 0.5333 gradient). At their own numeric
knobs: homeostatic best 0.111 over 4 trials (baseline 0.108) — still
flat; temporal_trace best 0.131 over 13 trials (baseline 0.142) —
still flat; target_inversion best 0.097 over 6 trials (baseline 0.150)
— still flat. pc_alm (credit) was never sampled (0 trials) — no tuned
verdict from this run. Settle dynamics sampled: spike_integration best
0.097 (4 trials), error_predictive_coding 0.128 (3, thermodynamic
credit), pc_alm dynamics 0.061 (1); diffusion and predictive_settling
unsampled (diffusion cannot occur at the fixed feedforward geometry).
A second search with geometry varied follows for the unsampled rows.

**Digits search 2 + combined verdicts 2026-12-12.** Second run
`--trials 48 --choices credit,dynamics,geometry` seed 1 (48 rows: 42
ok / 6 error; best 0.9278 attention+gradient). Combined over both runs
(112 trials): homeostatic best 0.150 over 8 ok trials — still flat;
temporal_trace best 0.131 over 23 ok trials — still flat;
target_inversion best 0.097 over 6 ok trials (search 1 only) — still
flat. Diffusion best 0.117 over 4 ok trials (recurrent) — still flat.
predictive_settling 1 ok trial at 0.078 — flat (thin sample).
error_predictive_coding best 0.128 (3 trials, search 1) — flat.
spike_integration best 0.097 (4 trials, search 1) — flat. **pc_alm
(credit) unresolved:** sampled once in 112 trials; the trial died
`illegal` — "PC-ALM dual scale is declared twice: dynamics.beta !=
credit.beta. Name only dynamics.beta" — search samples the two betas
independently, so a tuned pc_alm-credit row needs a targeted trial
naming only `dynamics.beta`. No split_mnist/mnist search run: no flat
family became a finalist on digits.

**F1 outcome 2026-12-12 (probe + fix + lock).** Targeted digits trials
naming only `dynamics.beta` (0.05/0.1/0.18, ff; 0.1 recurrent) all train
(chance at 4 batches). Fix landed in `measure/search.py`: search no
longer offers `credit.beta` for the pc_alm dual pairing
(`_dual_beta_pairing`, keyed on the single-source `PC_ALM_DUAL_CREDITS`
set) in both ask and sample paths; lock
`test_pc_alm_dual_beta_is_never_offered_twice`. Quality verdict at
longer training remains F4/F5 scope.

**F4/F5 longer-training verdicts 2026-12-12.** Search run 3 (digits,
48 trials, 4 epochs, choices credit,dynamics,geometry, seed 2; 44 ok /
3 error / 1 timeout; best 0.9528 attention+gradient+momentum — new
store best on digits). Flat families at 4 epochs: homeostatic 0.097
(8 trials — worse than its 1-epoch best, still flat), temporal_trace
0.147 (6), target_inversion 0.144 (5 ok) — longer training does not
rescue any of them; verdicts strengthened. The sampler again starved
settle dynamics (diffusion/EPC/spike: 0 trials; predictive_settling:
2 ok at 0.0917 with sampled numerics; energy_minimization: 10 trials
peaking 0.097 under sampled settings), so settle legal pairings were
measured directly at 4 epochs (forced systems, 8 ok rows): predictive_
settling+ff+local_goodness **0.3306** (the only settle pairing above
plateau — partial learning, the live lead), pc_alm+ff+pc_alm 0.2028
(first pc_alm-credit store rows; recurrent pairing 0.0944), diffusion
0.1194, EPC 0.1056/0.0917, spike_integration 0.1333/0.1306 — the rest
at chance at starting numerics. Reference row same batch: 0.8028.

### W6 — confirm proposals (operator-gated, last)

Only after W2-W5 and the W7 fix-and-improve pass: prepare candidate
comparisons (treatment vs reference)
with pre-freeze sizing from earlier paired effects allowed as *sizing
only*, lists frozen fixed-count via `fresh_seed_lists`. Present the
packet (hypothesis, margin, expected cost at measured prices) and stop
for the operator decision. No confirm batch runs on inference.

Done when: the operator accepts or declines each proposal on the record.

**M5 packet, drafted 2026-12-12 (plain language first).** Everything in
TODO136 except this packet is done. The packet asks one question three
times: *should we run a final head-to-head test that can be quoted as a
claim?* A claim test means: both systems run at identical fixed settings
on fresh random seeds nobody has used for these systems (10 seeds per
system, in two groups of 5 that must both agree), and statistics decides
whether the lead is real or noise. Early store runs only *size* these
tests; they never count as claims.

| test | plain question | early evidence (sizing only) | est. cost | packet recommendation |
|---|---|---|---|---|
| (a) attention vs standard network, digits (handwritten numbers) | Does the attention layout beat the standard feedforward layout? | Attention reached 95.3%/94.7% accuracy vs 80.3% for the standard network in the same batch — a wide lead, but from search-tuned settings and one seed family | ~25 s total | RUN 2026-12-12 (operator biggest-contribution direction) — claim, see status below |
| (b) pepita learning vs standard backprop learning, cifar10 (photos) | Does the pepita credit rule beat gradient credit on this task? | One single run: 43.2% vs 40.8% for the standard — a lead of 0.024 on n=1, at mismatched training lengths; on digits pepita exactly ties gradient | ~6 min total | RUN 2026-12-12 on operator go — descriptive, effect below margin (see status below) |
| (c) settle learning (predictive_settling + local_goodness) vs standard, digits | Does this brain-inspired settle combo beat the standard network? | 33.1% vs 80.3% in the same batch — real learning (chance is ~10%) but nowhere near the standard | ~2 min total | DECLINED 2026-12-12 on operator go — direction preflight fails (see status below) |

Freeze terms if accepted (all three): treatments are the one-axis
variants of the task reference system (c: the two-axis forced pairing
above, at its forced-row numerics), so both arms share reference
settings and neither arm is search-tuned; L1 fidelity, batch 32;
epochs 4 (a, c) and 2 (b); margin 0.01 (`margin_for` on both tasks),
alpha 0.05; seed lists frozen at run time by `fresh_seed_lists`
(house floor: 2 lists × 5 seeds, `CONFIRM_PER_LIST`); verdicts read
only through `evaluate_claims`. Run shape per accepted test:
`comp measure --task <task> --kind confirm --systems <declared
systems JSON> --seeds 5 --epochs <n> --fidelity L1` (CPU, per the
standing device decision), treatments first and reference last in the
declared systems.

**Status 2026-12-12:** packet presented; the operator asked for this
plain-language clarification before deciding. Operator then directed
the largest correct-functioning/experiment-process contribution to be
chosen and achieved — that is test (a) plus the claims-gate repair it
forced:

- **(a) RUN — first claim in store history.** Batch
  `digits-confirm-20261213T012304` (20/20 ok, code `9d5243ad4a0a`):
  attention mean 0.9528 vs feedforward 0.7358 at 4 epochs L1; paired
  effect **+0.2169**, CI [0.1919, 0.2450], p=0.0020, n=10 fresh seeds
  ([2–6] +0.2278, [7–11] +0.2061); all eight claim checks pass;
  verdict `claim` (margin 0.01, alpha 0.05). Claim text: *on digits at
  reference numerics, the attention geometry beats feedforward.*
- **Gate repair (`b627314e`):** `_tuning_check` required both tuning
  amounts > 0, so the CLI default (0 vs 0) and every untuned axis
  comparison could never claim — synthetic tests masked it with
  hand-set [10, 10]. Equal declared amounts now count as matched
  (including 0 vs 0); one-sided tuning still defeats. Locks:
  untuned pair claims, (10 vs 0) does not. Consequence: the loop
  confirm stage's search-tuned best (reference tuning count 0 by
  construction) remains descriptive under this gate by design —
  claimable confirm treatments are untuned axes or equal-tuning
  declarations, not search-selected params vs the starting ruler.
- **(b) RUN on operator go — descriptive, no claim.** Batch
  `cifar10-confirm-20261213T013137` (20/20 ok): pepita 0.4296 vs
  gradient 0.4226 at 2 epochs L1; paired effect +0.0070,
  CI [0.0038, 0.0105], p=0.0039, n=10 fresh seeds ([2–6] +0.0072,
  [7–11] +0.0068); all eight checks pass, but the CI lower bound
  sits below the 0.01 margin and the upper bound (0.0105) misses a
  powered null by the same hair — verdict `descriptive`. Pepita is
  really ahead on cifar10 at these settings, by less than the
  smallest effect worth claiming.
- **(c) DECLINED on operator go, not run.** Preflight (same scan as
  (a)/(b) direction): `_direction_check` fails for the exact
  forced-pairing hash — every earlier paired seed favors the
  reference (sizing 0.3306 vs 0.8028 same batch), so a confirm batch
  could only ever read `descriptive`. Declined per packet
  recommendation; the settle lead remains partial-learning evidence,
  not a claim candidate.
- M5 packet complete: (a) claim, (b) descriptive, (c) declined —
  decisions and verdicts on the record either way.

### W7 — fix-and-improve opportunities

Every 2026-12-12 finding above is a work item, not a dead end. The
house pattern is fix-and-improve: reproduce smallest, fix at the
source, lock it, re-measure. Order within W7 follows the digital-first
decision: F1, F4, F5 run on the digital substrate (as all searches so
far have); F2/F3/F6 are task-path items whose reference cells are
already digital, so they stay in the digital pass too. Non-digital
substrate variants are priced by the group loops but get no tuning
budget until the digital verdicts close.

| # | opportunity | evidence | first step | done when |
|---|---|---|---|---|
| F1 | pc_alm credit tunability | 1 sample in 112 search trials, died on the dual-beta declaration (search samples `dynamics.beta`/`credit.beta` independently) | Targeted digits trials naming only `dynamics.beta` (probe first); then tie `credit.beta` to `dynamics.beta` in the search parameterization (`search.py` trial params) so `comp search` can sample pc_alm credit | A tuned pc_alm-credit row on digits, or a named defect with lock |
| F2 | quantum_circuit_learning non-finite loss | All 49 legal cells `numerical`, reference included (reference substrate is digital — the failure is in the task path, not a substrate variant) | Reproduce the reference cell at a tiny budget; localize the first non-finite value (loader targets/scale vs step size vs quantum substrate simulation) | Cause fixed at source with a lock; task re-priced under W4 |
| F3 | delayed_cue paired reference | 0 legal one-axis entries (time_major needs recurrent + sequence credit together) | Measure paired systems (recurrent geometry × sequence credits) directly on delayed_cue, or extend entry generation with a paired reference variant | delayed_cue priced or blocked by a named runtime cause |
| F4 | flat families at longer training | homeostatic/temporal_trace/target_inversion still flat after 112 one-epoch trials | `comp search` on digits with longer training (epochs 3–5 / L2), named budget (e.g. 64 trials), choices credit,dynamics,geometry | Tuned verdict at longer training per family — improved or still flat (the stronger verdict) |
| F5 | settle survivors at longer training | diffusion/EPC/predictive_settling/spike_integration flat in the same short searches | Same longer-training search as F4 (legal geometries included), settle steps at their own knobs | Quality verdict per dynamics, or a named defect with lock |
| F6 | memristor_simulation cost | Mean 32.6 s/cell, max 368 s (vision-shaped loader; cf. the mnist dataloader cache fix `f7ff64db`) | Profile one reference cell the C8 way; fix the low-effort tier (repeated loading/schema work) if present | Before/after cell walltimes recorded; price re-derived |
| F7 | kernel utilization as library surface (Triton/CUDA + compiled settle) | Goal (operator, 2026-12-12): Computronium as an ML library used for its reference implementations of primitives — the kernels are the parity-verified accelerated form of those references, selectable by library users, not only an internal campaign speedup. Parity-tested kernels exist and stay wired in: `evaluate_cell` attaches a promoted kernel rung only when forward+step parity holds (`test_kernel_equivalence`, `test_compiled_settle` locks); campaigns run CPU because GPU measured slower at current cell sizes (twice) | Audit which algorithm specs currently hold promoted status; fresh benchmark on this machine at campaign cell sizes *and* at larger sizes (bigger batches/param budgets, vision) where GPU should win; enable the kernel rung (device auto/cuda) for matching coordinates in measure campaigns under the existing parity locks. Make the rung dynamically selectable (native / native.compiled / kernel / triton): dispatch already names rungs (`auto`/`reference`/`kernel`/`triton`, `acceleration/dispatch.py`) and compiled settle is already a per-dynamics config flag, but `evaluate_cell` hard-codes `"auto"` (`evaluate.py:129`) and no rung is recorded per result. Plumb rung selection through the evaluate/measure path and record the rung on every row (no `system_hash` collisions between rungs of one coordinate), so rung comparison is a fixed coordinate×seed × rung matrix (digits/digital first: outcome parity + walltime), not anecdotal timing. This is the fresh benchmark the "CPU is the campaign device" decision requires for revisiting | At least one campaign-relevant algorithm runs its kernel rung under parity lock with a measured speedup at a stated cell size — or the benchmark confirms CPU still wins and the decision stands with fresh numbers; and the rung is selectable through the public library surface (backend choice on a composed system, parity locks as the contract), with promoted-kernel coverage prioritized by the primitives library users compose on the digital substrate first; rung selection dynamic per cell and recorded per row, so native vs compiled vs kernel/triton comparisons are like-for-like measurements |
| F8 | regression-task quality signal | diabetes/lorenz_state/pendulum_state/synthetic_forecast: every ok row carries `val_acc = 0.0` (112 rows on diabetes alone) — priced and classified measured, but no quality signal in the accuracy column | Inspect which metrics regression rows do carry (loss/R²); surface best-by-that-metric in the report/`_best_per_task` and qualify "measured" for continuous-target tasks | Reports name a real best system per regression task; coverage reading no longer overstates them |
| F9 | gradient-alignment audit per credit | Several credits sit at the inert plateau (digits best: local_goodness 0.144, homeostatic 0.150, target_inversion 0.150) where gradient learns 0.944 at the same settings — too low for mere mis-tuning, but pepita already beats gradient on cifar10 (0.4321) and score_function reaches 0.6083 on digits, so the gap is family-specific | On one fixed digits batch (digital, feedforward), measure each credit's pseudo-gradient vs the composed backprop gradient (cosine + norm ratio), sweeping settle steps / beta / step size; classify each family aligned-but-mistuned vs misaligned-defect vs structurally-not-backprop; defects go to mechanism tests in the routing-ladder style (finite-difference validated) | Alignment table recorded; every family classified; defect-classified families have a named implementation gap or a failing mechanism lock |
| F10 | paired two-axis ablation + confirm candidates | Paired digits deltas are thin (geometry n=2) and interactions dominate main effects (insight 11); store-best leads exist (attention+gradient digits 0.9444, pepita cifar10 0.4321) but at mixed fidelities | Paired ablation table (credit×dynamics, geometry×credit) on digits/xor from existing rows, then confirm-grade paired cells for the top hypothesis (attention vs feedforward on digits first) sized fixed-count | Candidate comparisons named with paired effects; feeds the M5 confirm packet with sizing evidence |
| F11 | graph-geometry runtime defects | graph_classification/proteins: 6 unattributed runtime errors each — batch-shape mismatches under forward_tangent/score_function/zeroth_order/lazy, Dynamo fake-tensor failure under energy_minimization (compiled settle × graph) | Reproduce smallest (graph_classification, graph+instantaneous+forward_tangent, tiny budget); localize the reshape assumption; compiled-path condition for graph geometry (exclude or fix) | Named defect fixed at source with lock, or graph×credit/dynamics refusals declared by name; G4a entries reclassified |

## Insights and concerns (store scan 2026-12-12, 3,496 rows)

Patterns in the accumulated evidence, each with its plan consequence:

1. **Regression tasks are hollowly "measured".** diabetes,
   lorenz_state, pendulum_state, synthetic_forecast: all ok rows have
   `val_acc = 0.0` (continuous targets). Coverage counts them measured;
   no quality ranking exists. → F8. (Closed 2026-12-12: primary
   plumbing was already `val_loss`; the sentinel emission and the
   unscored-row coverage counting were the defects — both fixed+locked.)
2. **Identical scores mark inert predictions.** xor 0.5125 across 10
   credits (42 rows), iris 0.3333 across 13 credits (62 rows) — the
   majority-class plateau. This explains identical pc_alm/
   temporal_trace bests (both often inert at startup settings).
   Verdicts must state best-vs-ruler (majority/chance baseline per
   task), and plateau-equal "bests" read as inert, not tuned.
3. **Reference dominance, with named exceptions.** ff+instantaneous+
   gradient holds the best row on 24/28 tasks with data. Exceptions
   worth watching as confirm candidates later: pepita on cifar10
   (0.4321), attention+gradient on digits (0.9444, the store best),
   routing on iris; score_function is the second credit on digits
   (0.6083) — non-gradient learning is real but capped well below
   gradient.
4. **Substrate matters only when the task is hard.** xor: all
   substrates except sparse at 1.0. digits: digital 0.944 vs the field
   at 0.28–0.43; sparse worst on every task checked. Non-digital
   clusters at identical values are plateau again. Evidence backs
   the digital-first decision; sparse-substrate entries are priced
   coverage only.
5. **Price is schedule×dataset, not difficulty — and result budgets
   are not time budgets.** Median cell ≈17–18 s on every 28×28 vision
   task; settle median 16.7 s vs instantaneous 0.83 s (20×);
   tiny_shakespeare best row 0.1796 at 261 s/cell is the worst value
   in the store. Future loop budgets should name an expected walltime
   (Σ `price_s` over legal entries once priced), not only a result
   count — the RL/dvs groups will otherwise surprise on time.
6. **Saturated tasks cannot discriminate.** split_mnist: 99 rows
   ≥0.9995 across credits; wine/circles/xor at 1.0. These are smoke
   tests, not verdict carriers; split_mnist search stays deprioritized
   (already: no finalists from digits).
7. **Search allocation is not evidence.** temporal_trace took
   24/112 digits trials (most of any credit) and stayed flat.
   Read search batches by best-of-trials per family, never by
   sampler attention.
8. **Settle-dynamics coverage is structurally thin.** Only
   energy_minimization (65 ok rows) and lazy (51) appear as ok
   dynamics besides instantaneous (2,561); diffusion/EPC/predictive/
   spike/pc_alm have no ≥20-ok-row presence because one-axis coverage
   entries pair them with the reference credit illegally. The legal-
   pairing measurements (W3 probes, W5 searches) are the only store
   evidence — F5's longer search (or paired entries as in F3) is the
   measuring instrument, not the loop's explore stage.
9. **Every settle-dynamics error row is `illegal`.** diffusion/
   EPC/predictive/spike: 7 errors each, all legality refusals dying in
   workers (pre-row-16 batches) or beta-sample refusals (search);
   pc_alm: 9/9 illegal. Zero runtime/numerical settle defects in the
   store. The defect class in this system is legality plumbing and
   parameterization coupling (F1 dual-beta), not settle kernels.
10. **The store is a backprop-family record.** instantaneous:
    2,571 ok rows of 3,320 total dynamics rows (91%). All other
    settle dynamics together: 17 ok rows (diffusion 4, EPC 3,
    predictive 5, spike 4, pc_alm 1). Non-backprop verdicts rest on
    probes + searches by construction; loop explore contributes
    almost nothing there (see 8).
11. **Interactions beat main effects.** Paired digits deltas
    (same other axes): zeroth_order median −0.208 under instantaneous
    pairings, yet its store best is 0.4611 under energy_minimization.
    Reading one-axis-at-a-time effects for credits misleads; credit×
    dynamics must be read jointly (F5's design already varies both;
    F9 alignment likewise per pairing).
12. **Geometry hypotheses from thin pairs.** Paired digits geometry
    deltas vs feedforward: ntm +0.151, routing +0.140, tile +0.101
    (n=2 pairs each) — hypothesis-grade only. The store-best digits
    row (attention+gradient, 0.9444; search best 0.9278 at 1 epoch
    with momentum 0.9) is the stronger geometry lead. → F10.
13. **The update axis is not the lever at the top.** mnist bests by
    update cluster 0.963–0.969 across euclidean/ortho_adam/
    quantized_adam/adafactor/riemannian/muon, and 88 mnist rows sit
    within 0.02 of the best. Cheapest near-best rows are ordinary
    gradient cells (digits 0.925 in 0.2 s). Tuning budget belongs to
    geometry/credit/dynamics, not update swaps. Note the F7 tension:
    the best digits search config uses momentum 0.9, and the kernel
    rung refuses momentum outright (measured kernel-with-momentum
    divergence 0.0778 vs 0.9639 detached) — kernel coverage of
    competitive configs needs momentum support in the kernel update
    or those configs stay reference-rung.
14. **Small-task seed swings are huge; medians are tight.** Same-
    system spread: median std 0.0097 over 573 groups, but tiny val
    sets swing ±0.2–0.3 (wine/xor/iris worst groups; groups mix
    startup/short stages, so read as stage+seed spread). Confirm
    sizing on small tasks must be driven by val-set size, and
    single-seed small-task rows are weak evidence. Related: xor
    plateau share is 100% for homeostatic/pc_alm/random_projections/
    target_inversion rows (all inert), vs 20/119 for gradient.
15. **G4a graph runtime defect class.** graph_classification and
    proteins each carry 6 `runtime_error` rows unattributed by the
    gate: batch-shape mismatches (570/944 nodes vs batch 32) under
    forward_tangent/score_function/zeroth_order/lazy credits, and a
    `torch.compile` Dynamo fake-tensor failure for energy_minimization
    (compiled settle) on graph geometry. Other graph tasks (cora
    34/36 measured, citeseer 28/36) are largely clean, so this is
    pairing-specific, not task-wide. → F11. (Closed 2026-12-12: pooled
   readout broadcast landed for estimators, settle kernel, lazy, and
   Hopfield energy; locks in `test_graph_pipeline_lock` /
   `test_compiled_settle`; store re-measure queued.) Also: tiny_shakespeare
    priced at mean 240 s/cell (14/32 legal blocked by instrument
    timeouts; best 0.3613 causal_transformer) — token-task startup
    cells are minutes each; walltime budgets (insight 5) are not
    optional there.

## Execution order

| milestone | contents | gate | status |
|---|---|---|---|
| M0 | W1 push | operator go-ahead | done 2026-12-12 (`origin/main` == `77f43bb0` verified; later commits await push) |
| M1 | W2 + W3 probes on digits/xor | verdicts locked | done 2026-12-12 (`56ae215b`) |
| M2 | W4 pricing expansion | all tasks priced or named-blocked | done 2026-12-12 (35/35; gate fails only on 694 thin short-stage remainders) |
| M3 | W5 search verdicts (digits -> split_mnist -> mnist finalists) | tuned conclusions recorded | done 2026-12-12: digits incl. 4-epoch run (F4), forced settle pairings (F5), pc_alm credit targeted beta sweep (best 0.2722 @ beta 0.1); no finalists for split_mnist/mnist |
| M4 | W7 fix-and-improve (F1–F11) | each item fixed+locked, tuned, or named-deeper-cause | done 2026-12-12: F1/F2/F3/F8/F11 fixes+locks (F11 incl. closed_form_ridge addendum), F4/F5/F9 verdicts, F6 profiled+fix, F7 rung plumbing+benchmark, F10 analysis+candidates. Residual named gaps: kernel momentum support, spike default-threshold inertness, EM ~0.3 alignment ceiling |
| M5 | W6 confirm packet | operator decision per comparison | done 2026-12-12: (a) claim (+0.2169 digits attention), (b) descriptive (+0.0070 cifar10 pepita, below 0.01 margin), (c) declined (direction preflight fails) — all decisions on the record |

## Remaining work (2026-12-12, after F8/F10/F11)

Ordered by the digital-first decision; each item names its first step.

1. **F9 gradient-alignment audit — done 2026-12-12** (probe
   `scripts/probes/todo136_gradient_alignment.py`; verdicts under W4
   F-blocks above).
2. **F6 memristor cost — done 2026-12-12** (profiled; masked-draw fix;
   re-price rides item 5's loop, extended to memristor_simulation).
3. **F7 kernel rung plumbing — done 2026-12-12** (`Schedule.backend`
   threaded into the attach site, actual rung recorded per row,
   rung split in `measurement_key`; `system_hash` stays
   rung-invariant by design — see F7 verdict above. Residual:
   kernel momentum support.)
4. **W5 pc_alm credit tuned row — done 2026-12-12**: targeted beta
   sweep measured into the store (digits, 4 epochs): ff beta 0.02 →
   0.1194, beta 0.1 → **0.2722** (best pc_alm-credit row; above the
   inert plateau, below predictive_settling's 0.3306 lead), beta 0.3
   refused by the declared stability ceiling (beta < 0.2, named
   rule), recurrent beta 0.1 → 0.0944; reference same batch 0.8028.
5. **Graph re-measure — done 2026-12-12**: loop short passes
   (graph_classification+proteins 32 ok; memristor_simulation 88 ok)
   plus targeted `--systems` measure of the 12 unattributed entries
   (loop explore does not revisit unattributed). Both graph tasks:
   30 measured + 6 thin, zero unattributed; memristor: 44 measured +
   7 blocked (G2 instrument kills).
6. **M5/W6 confirm packet** (operator-gated, last) — **done
   2026-12-12**: (a) run, first store claim (+0.2169, batch
   `digits-confirm-20261213T012304`) after tuning-gate repair
   `b627314e`; (b) run on operator go, verdict `descriptive`
   (+0.0070, CI [0.0038, 0.0105], batch
   `cifar10-confirm-20261213T013137`); (c) declined on operator go
   (direction preflight fails). Decisions on the record either way;
   see W6 status.
7. **Push debt** (operator-gated) — **discharged 2026-12-13.**
   TODO136's own pushes executed and verified 2026-12-12 on operator
   go (Progress). The TODO137 backlog (`2f35bab6..aaeb0680`), the
   2026-12-13 audit (`81560b56`), Phase 3 (`6123d198`), and this docs
   commit pushed same day on operator go ("keep going");
   `origin/main` verified == HEAD after push (W1 done-when, re-run
   per push). No push debt remains.
8. **Named residuals, not TODO136 blockers** — disposition audited
   2026-12-13. TODO136's Definition of done is fully checked
   (0 unchecked boxes across W1–W7); nothing below reopens it.
   Kernel momentum support itself is **closed by TODO137**; each
   residual names its owner and first step:

   | residual | owner | state (verified 2026-12-13) | first step |
   |---|---|---|---|
   | Momentum declared: backprop, FA/PC/SNN/Hebbian (+ThreeFactor by inheritance), FF/PEPITA (both seams), MEP, DFA, TP (weights only), O1MemoryEPv2; bound FastWeight/PC-ALM/TileMesh by construction | TODO137 (closed, Phase 3 2026-12-13) | Shared `heavy_ball` helper at each update seam; locks green (`test_kernel_momentum_lock.py` + `test_attach_parity_lock.py`, 21 passed 2026-12-13) | — |
   | Momentum refused: none — the refusal set was deleted (TODO137 Phase 10) | TODO137 closed | Phase 9 locked the refusals; Phase 10 (2026-12-13, operator direction: wire in or delete, no backwards compatibility) deletes them: `TileKernelBackend`, `O1MemoryEPv2KernelBackend`, `contrastive_kernels` + variant plumbing, `dfa_kernels`/`DFAKernelBackend` (dfa/tp/tile harness kernels rewired to bound factory attach; tp/tile steps dict-exact vs reference). EqProp closed Phase 7. Remaining named surface: dual-use unbound modes serving rung-parity tests — next purge phase, not kept for compatibility | — |
   | Real-cell kernel attach at momentum 0.9: FA+FF+PC+PEPITA — closed 2026-12-13 | TODO38 backend-reach (step parity) | All four bench cells attach on the kernel rung with zero parity warnings (families bench): FA/digits 0.34s vs 2.43s (`eabbeaa1`, cloned feedback + task loss, `_layered_path` mirror), FF/digits 0.50s vs 0.89s (`4d6799a6`, goodness-objective autograd), PC/digits 2.67s vs 5.35s (`39c56c81`, settled `forward` + layered-settle mirror), PEPITA/cifar10 11.31s vs 44.93s (`c9bc04c1`, modulated second-pass mirror; val_acc 0.3165 vs 0.3129 — B draw point differs per rung). PEPITA needed one reference fix: `PepitaCredit` now caches its drawn B (its documented one-fixed-B contract) instead of redrawing per call. Notes: legacy FF lockstep `train_step` keeps its locked lr=1.0 bespoke-rung semantics (only bound paths read config lr); legacy PC settle state stays stateful for unbound callers. TP/digits joins them 2026-12-13 (TODO137 Phase 4): `target_inversion` added to the single-source `PREDICTIVE_SETTLING_CREDITS` (TP's declared composition was void), bound TP kernel mirrors settle + transpose credit — diag cosine 0.896 → 1.0, families bench rung=kernel 1.05s vs 1.25s reference, val_acc identical 0.0806 ep2. Hebbian/digits joins 2026-12-13 (TODO137 Phase 5): bound rate-STDP mirror (both steps identically zero at starting equal gains; gate now passes identical zero steps) — rung=kernel 0.53s vs 0.66s, val_acc identical 0.1056 ep2. MEP/digits joins 2026-12-13 (TODO137 Phase 6): `kernel_config_of` beta-field threading fixed the NaN (beta rode in `extra` only, field defaulted 0.0); bound MEP mirrors nudged-output autograd + routing ψ/modulate, attach gate's reference step engages plasticity for joint systems — diag bitwise exact, rung=kernel 0.38s vs 0.62s, val_acc 0.3722 vs 0.3639 ep2 (batch-order RNG; step parity bitwise on identical batches). EqProp/digits joins 2026-12-13 (TODO137 Phase 7): bound settle+contrast mirror onto the euclidean update, legacy Adam kernel bypassed on bound cells — diag cosine 1.0 (max_abs 7.5e-09), rung=kernel 1.39s vs 2.05s reference, val_acc 0.6222 vs 0.6194 ep2 (accumulated eager-vs-compiled float divergence). SNN/digits joins 2026-12-13 (TODO137 Phase 8): bound LIF settle + timing-STDP mirror, gate replays the RNG snapshot per side — rung=kernel 2.86s vs 4.69s, val_acc identical 0.1611 ep2 (both inert at starting gains) | — |
   | 694 thin single-seed short-stage entries (M2 note) | Loop (TODO135 instrument) | Priced-or-named-blocked, so the DoD pricing box is met; thin/search rows are exploratory, never claims | Only if wanted: loop thickening passes spend; no code first step |

   Neither reopens W2–W5 or W7.

## Traps (measured, do not repeat)

- Mid-run code changes: new fingerprint, in-flight batch refuses writes.
- Search pool is serial by design (ask/tell) and churns a worker on each
  timeout discard; watchdog floors at 30 s. Long settle trials are the
  pace, not a hang — check the target batch's WAL before intervening.
- `walltime_s` in mixed chunks is collection latency; small-task prices
  from startup chunks are inflated. Prefer per-task batches for pricing.
- Identical fan-out to a slow node duplicates keys and adds a foreign
  fingerprint lineage that cannot thicken local coverage.
- Thin/search rows are exploratory evidence, never claims. Only confirm
  batches speak, and only through `evaluate_claims`.

## Definition of done

- [x] All commits pushed; tree clean. (2026-12-12, `b826342e`
      pushed; later commits pushed same day under "Proceed"; final M5 push
      verified 2026-12-12 on operator go, `origin/main` == `db0040b7`
      at verification, tree clean.)
- [x] Every refusal class in the store has a locked verdict (C1/C4 done
      in TODO135 row 16; C5 here, 2026-12-12).
- [x] Every settle dynamics measured under a legal pairing (C6,
      2026-12-12, probe-verified on digits).
- [x] Every registered task priced or named-blocked (W4, 2026-12-12;
      delayed_cue via paired core + classified refusals).
- [x] Every flat family has a tuned search verdict (C7). (Digits
      verdicts recorded incl. 4-epoch runs; pc_alm credit closed by
      targeted beta sweep 2026-12-12: best 0.2722 @ beta 0.1.)
- [x] Fix-and-improve opportunities F1–F11 attempted; each ends in a fix
      with a lock, a tuned verdict, or a named deeper cause (W7).
      (2026-12-12: all eleven closed — fixes+locks F1/F2/F3/F6/F7/F8/F11,
      verdicts F4/F5/F9, analysis F10.)
- [x] Confirm proposals presented; operator decisions recorded either way.
      (2026-12-12: (a) run — first store claim, +0.2169 on digits,
      batch `digits-confirm-20261213T012304`, after tuning-gate repair
      `b627314e`; (b) run on operator go — descriptive, +0.0070 on
      cifar10 below the 0.01 margin, batch
      `cifar10-confirm-20261213T013137`; (c) declined on operator go —
      direction preflight fails for the forced settle pairing.)

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-12 | drafted | This file; baseline from TODO135 rows 10-16. No code or store change. |
| 2026-12-12 | W1 push verified | `origin/main` == `77f43bb0` (12 ahead at drafting, synced during this session); tree clean at check. `56ae215b` and later await the next operator push. |
| 2026-12-12 | M1 verdicts locked (W2/W3) | C5: 14 rows enumerated; conv/graph refusals confirmed by bypass probe, nca/spatial_lattice rule wrong and fixed (rank>=3 = conv only). C6: legal matrices enumerated; all five settle dynamics train on digits under legal pairings. Probe `scripts/probes/todo136_refusal_settle_probes.py`; commit `56ae215b`. Also fixed stale `test_compose_dry_run_catches_failure` (pre-existing failure on HEAD: compose now refuses by rule name). |
| 2026-12-12 | W4 census + G1 launched | 35 tasks / 2,380 entries / 1,562 legal; delayed_cue named blocked (0 legal one-axis entries). Groups G1–G4 recorded under W4. G1 loop `--up-to explore` (iris,wine,breast_cancer,diabetes,circles,spiral,char_ngram; budget 600 results; CPU, 4 workers) running under `56ae215b`. |
| 2026-12-12 | W4 G1+G2 priced | G1: all 7 tasks priced (mean 0.04–2.4 s/cell), 600/600 spent (340 startup ok + 260 short ok). G2: lorenz_state/pendulum_state/synthetic_forecast priced (~1.1–1.3 s mean); memristor_simulation priced-but-costly (mean 32.6 s); quantum_circuit_learning named blocked (all 49 legal cells `numerical` non-finite loss). 16/35 tasks priced-or-named-blocked. Xor nca/spatial_lattice re-measured ok under new fingerprint. |
| 2026-12-12 | W5 digits search launched | `comp search --task digits --trials 64 --choices credit,dynamics --numeric-settings all` (CPU, serial), under `56ae215b`. |
| 2026-12-12 | W5 digits verdicts (2 searches, 112 trials) | homeostatic 0.150/8, temporal_trace 0.131/23, target_inversion 0.097/6 — all still flat at own knobs. Settle dynamics flat where sampled (diffusion 0.117/4, predictive_settling 0.078/1, error_predictive_coding 0.128/3, spike_integration 0.097/4). pc_alm credit unresolved: 1 sample died on dual-beta declaration (named cause; targeted trial is the next step). No finalists, so no split_mnist/mnist search. |
| 2026-12-12 | W4 G3a launched | Loop `--up-to explore` on usps,fashion_mnist,kmnist (budget 300, CPU, 4 workers) under `56ae215b`. |
| 2026-12-12 | W7 fix-and-improve planned | Operator direction: every named-block/flat finding is a fix-and-improve opportunity (F1 pc_alm dual-beta, F2 quantum non-finite loss, F3 delayed_cue paired reference, F4/F5 longer-training searches, F6 memristor cost). Added as milestone M4, before the confirm packet. |
| 2026-12-12 | Digital-first priority recorded | Operator direction: `digital` substrate carries the verdicts; other substrates remain working/priced secondary coverage, no tuning budget until digital closes. Decision row added; W7 order annotated (F1–F6 are all digital-reference items). |
| 2026-12-12 | F7 kernel utilization planned | Operator direction: eventually use the accelerated kernels. Verified still wired in — `evaluate_cell` parity-gated dispatch (promoted statuses only, momentum=0), `torch.compile` settle kernels, parity/equivalence locks present. F7 added to W7: audit promoted specs, fresh CPU-vs-GPU benchmark at campaign and larger cell sizes, enable kernel rung under parity locks (or re-confirm CPU with fresh numbers). Goal stated by operator: Computronium as an ML library used for its reference implementations of primitives — kernels are their parity-verified accelerated form, user-selectable; F7 done-when extended accordingly (public backend selection, digital primitives first). Operator direction: rungs dynamically selectable (native / native.compiled / kernel / triton) with the rung recorded per row, enabling systematic like-for-like performance comparison; dispatch already names rungs, `evaluate_cell` hard-codes `auto` — plumbing is the F7 step. |
| 2026-12-12 | W4 G3a priced | usps mean 2.0 s/cell (47/51 measured); fashion_mnist 33.1 s, kmnist 29.4 s (priced, mostly thin). 20/35 tasks priced-or-named-blocked; 15 remain. Store: 30 batches / 2,621 results. |
| 2026-12-12 | W1 push landed; G3b launched | Operator go-ahead ("Proceed"): pushed `77f43bb0..b826342e`; `origin/main` == local HEAD. G3b loop `--up-to explore` on cifar10,optical_mnist_sim,sequential_mnist,spiking_mnist (budget 350, CPU, 4 workers) running under `b826342e`. |
| 2026-12-12 | W4 G3b priced; G4a launched | cifar10/optical_mnist_sim/sequential_mnist/spiking_mnist all priced (mean 24–37 s/cell). 24/35 accounted. G4a loop on graph tasks + copy_task + tiny_shakespeare (budget 550) running. |
| 2026-12-12 | Insights collected | Store scan (3,496 rows) patterns written into "Insights and concerns": hollow regression "measured" (→F8), plateau/inert signatures vs ruler, reference dominance + pepita/attention/score_function exceptions, substrate hardness effect, price = schedule×dataset (name walltime budgets), saturated smoke-test tasks, sampler allocation ≠ evidence, structurally thin settle coverage. |
| 2026-12-12 | Backprop-parity question assessed; F9 planned | Operator question: closer backprop parity — tuning only, or defects? Assessment: mixed by family (parity-capable: pepita, equilibrium/predictive-coding/pc_alm in the settle limit, iterated target inversion; learning-but-not-parity: score_function variance, surrogate bias, local_goodness locality; wrong-target on flat tasks: homeostatic, temporal_trace). Chance-plateau results at settings where gradient learns suggest defects or truncation gaps in some, not tuning alone. F9 gradient-alignment audit added to separate the classes empirically. |
| 2026-12-12 | Deeper pattern search (insights 9–14) | Paired one-axis deltas, inert-plateau shares, seed/stage spread, cheapest-near-best, update-axis bests, settle error taxonomy: all settle errors `illegal` (no runtime defects); store is 91% instantaneous (17 ok rows for five settle dynamics combined); credit×dynamics interactions dominate (zeroth_order −0.208 paired instantaneous vs 0.4611 under energy_minimization); update axis saturated at mnist top (0.963–0.969 ×6 updates) and best digits config's momentum 0.9 conflicts with the kernel rung's momentum refusal (F7); small-task spreads ±0.2–0.3. F10 (paired two-axis ablation → confirm candidates) added. |
| 2026-12-12 | W4 G4a priced | Graph tasks cheap (0.09–3.07 s mean), copy_task 2.54 s, tiny_shakespeare 240 s mean (14/32 blocked). 31/35 accounted. Runtime-error class on graph_classification/proteins → insight 15/F11. |
| 2026-12-12 | F1/F2/F3 closed | F1: pc_alm beta-only trials train; search dual-beta fix + lock (`measure/search.py`). F2: quantum `max_batches=0` bug fixed at declaration + lock; task re-priced 49 ok / 19 refused. F3: delayed_cue recurrent×sequence-credit pairs train and are measured ok (3 rows). G4b (dvs_gestures + RL×3, budget 400) launched. |
| 2026-12-12 | W4 complete (G4b priced); F11 partial; F4/F5 search launched | dvs/RL cheap (means 1.9–19.8 s); 35/35 tasks accounted. F11: compiled-settle graph exclusion + lock landed (`ede79906` with F1/F2); per-graph error broadcast remains open. Longer-training digits search (48 trials, epochs=4, seed=2) running under `ede79906`. |
| 2026-12-12 | F4/F5 verdicts recorded | 4-epoch search: flat families still flat (homeostatic 0.097, temporal_trace 0.147, target_inversion 0.144); new digits best 0.9528 (attention+gradient). Forced settle pairings at 4 epochs measured ok: predictive_settling+local_goodness 0.3306 (only above-plateau settle pairing), pc_alm credit 0.2028 (first store rows), diffusion/EPC/spike at chance. F1/F2/F11 code fixes committed `ede79906`. |
| 2026-12-12 | F11 closed (broadcast fix + locks) | Reproduced per class on graph_classification: estimators re-ran the geometry without graph kwargs, settle kernel/lazy assumed uniform rows against the pooled readout. Fix: pipeline stamps graph kwargs on settled states; estimators forward them; kernel + lazy + Hopfield energy pool/share via `_utils.pool_context_of` (single source, credit FA path migrated). All dead pairings train; estimator directions vs gradient: score_function cos 0.97, forward_tangent/zeroth_order ≈0.20. Remaining matrix failures are named void constraints. Locks: `test_graph_pipeline_lock`, `test_compiled_settle`. |
| 2026-12-12 | F8 closed (no hollow val_acc + scored coverage) | Both validate paths omit `val_acc` for float targets (harvest falls back to `-val_loss`); coverage counts only scored ok rows. Best-per-task already named min-loss systems — locked. Diabetes cell verified: `val_loss` present, no `val_acc` key. |
| 2026-12-12 | F10 paired ablation + remaining-work list | Probe `scripts/probes/todo136_paired_ablation.py`: digits geometry attention +0.4667/5 paired (settings-confounded, caveat recorded), pepita credit parity (−0.0125/6), settle dynamics parity vs instantaneous; xor saturated. Confirm candidates named for M5: attention-vs-ff digits, pepita-vs-gradient cifar10, predictive_settling+local_goodness digits. Remaining work section added: F9 → F6 → F7 → pc_alm targeted sweep → graph re-measure → operator packet. |
| 2026-12-12 | F9 alignment audit done | Probe `scripts/probes/todo136_gradient_alignment.py` (fixed digits batch, exact backprop control cos 0.9999): aligned pepita 0.949/hybrid 0.715/score_function 0.868->0.960@256; FT/ZO sample-starved unbiased (0.032@8 -> 0.154@256); settle ceiling ~0.3 descent-positive (thermo x EM 0.278 beta-limit-proof, local_goodness x predictive 0.313, pc_alm 0.296); not-backprop by design homeostatic/temporal_trace; named gaps: spike default inertness (0 spikes, thr 1.0 > max act 0.60), target_inversion one-pass orthogonality, local_contrastive norm 410x. |
| 2026-12-12 | F6 memristor profiled + masked-draw fix | Campaign-scale reference cell 12.4s unprofiled: training-bound (setup ~1.4s once per worker, tasks already cached). Full-shape randint for 1% faults replaced by masked-only draws (`domains/analog.py`), semantics locked. 32.6s mean is settle-training cost like mnist's. |
| 2026-12-12 | pc_alm beta sweep measured (W5 closed); loops re-measure | Digits 4ep into store: ff beta0.02 0.1194 / beta0.1 **0.2722** / beta0.3 refused (stability ceiling <0.2), recurrent beta0.1 0.0944, reference 0.8028. Graph loop 32 ok + memristor loop 88 ok (gates PASS); targeted measure of 12 unattributed graph entries all ok -> graph tasks 30 measured + 6 thin, 0 unattributed. |
| 2026-12-12 | F11 addendum: closed_form_ridge pooled fix | Ridge plasticity died 65x570 vs 32x2 on batched graphs (same class). Pipeline pools the plastic read (`_step_psi` + geometry), `ActivationLayout` carries the pool map, ridge modulate pools before projecting. Lock `test_batched_graph_closed_form_ridge_trains`. |
| 2026-12-12 | F7 closed: rung plumbing + benchmark | `Schedule.backend` (validated, round-trips, splits measurement_key when non-default); attach returns actual rung (reference never attaches; kernel/triton skip promoted gate, never momentum/parity; unavailable falls back recorded in row conditions via cell params); `comp measure --backend`. Benchmark: backprop kernel attaches at momentum=0, ep8 0.79s vs reference 1.61s (2.0x), val_acc 0.4194 vs 0.3972; momentum0.9 cells record rung=reference. Compiled settle parity exact, no speedup at 8-batch size after warmup control. M3/M4 + DoD updated; only M5 (operator packet) remains. |
| 2026-12-12 | M5 packet drafted; remaining work clarified | Plain-language packet under W6: (a) attention/digits ~25s recommended, (b) pepita/cifar10 ~6min optional (n=1 evidence), (c) settle/digits ~2min skip-recommended (expected loss vs reference). Freeze terms fixed (one-axis reference variants, L1, margins 0.01, 2x5 fresh lists via `fresh_seed_lists`, verdicts via `evaluate_claims`). Presented same day; operator requested clarification before deciding — no accept/decline recorded, DoD box stays open. Remaining-work items 7-8 added: push debt (7 commits ahead of `origin/main` at drafting) and named non-blocker residuals (kernel momentum gap, 694 thin entries). |
| 2026-12-12 | M5(a) executed: first claim in store history | Operator direction: envision/achieve the largest correct-functioning + experiment-process contribution. Audit found 46 store batches, 0 confirm — the claim path never ran on real cells, and `_tuning_check` required both tuning amounts > 0, making every untuned comparison unclaimable (synthetic [10,10] test masked it; loop reference count is 0 by construction). Fix `b627314e`: equal declared amounts matched incl. 0 vs 0, one-sided still defeats; 2 locks added, 7/7 tests pass. Confirm (a) run as drafted (one-axis attention vs reference, L1 ep4, batch `digits-confirm-20261213T012304`, 20/20 ok): effect +0.2169 CI [0.1919, 0.2450] p=0.0020 n=10, all 8 checks pass, verdict claim — first claim ever produced by `evaluate_claims` on real rows. (b)/(c) remain pending operator decisions. |
| 2026-12-12 | M5(b) run descriptive; (c) declined; M5 complete | Operator go: (b) run as drafted (one-axis pepita vs reference, L1 ep2, batch `cifar10-confirm-20261213T013137`, 20/20 ok): pepita 0.4296 vs gradient 0.4226, effect +0.0070 CI [0.0038, 0.0105] p=0.0039, all 8 checks pass but CI straddles the 0.01 margin (lower below, upper above) — verdict descriptive, no claim and no powered null. (c) declined without running: preflight `_direction_check` fails for the exact forced-pairing hash (all earlier paired seeds favor reference), so no claim verdict was reachable. M5 packet closed; DoD confirm box checked. |
| 2026-12-12 | Push landed on operator go | `git push origin main`: `33dfee06..db0040b7`; `origin/main` verified == `db0040b7`, tree clean. This verification commit pushed same day. TODO136 Definition of done now fully checked. |
| 2026-12-12 | F7 kernel-momentum residual closed by TODO137 | `2f35bab6` + `TODO137.md`: backprop kernel declares `supports_momentum`, heavy-ball buffers mirror `EuclideanUpdate`; attach gate refuses non-euclidean outright, detaches momentum on incapable backends. Multi-step parity locks pass; CUDA benchmark digits momentum0.9 ep8 kernel 1.01s vs reference 1.90s at identical val_acc 0.9139, auto attaches. Remaining kernel families refuse momentum until each declares support (named residual, moved to TODO137). |
| 2026-12-12 | TODO137 phase 2: remaining families declare momentum seams | `b69f13ce`: FA/PC/SNN/Hebbian/FF/PEPITA/MEP buffer their update seams under a shared `heavy_ball` helper; bound backends declare by construction. Seam locks 10/10, suites 417 passed. Pepita/FA/FF/PC real cells still fall back at step parity (verified pre-existing at momentum=0) — attach there waits on step parity, not momentum. EqProp/TP/Tile/DFA/O1 still refuse. |
| 2026-12-13 | TODO137 Phase 3 landed; push executed | `6123d198`: DFA/TP/O1MemoryEPv2 declare momentum at their update seams (momentum+attach locks 21 passed, regression 54 passed, pyright clean); refusal set now EqProp (Adam semantics), Tile (delegate method missing tree-wide), contrastive variants (no KernelConfig path) — see TODO137 Phase 3. Disposition table updated. Push: `git push origin main` on operator go ("keep going"), range `bf21d7cc..HEAD` incl. this docs commit; `origin/main` verified == HEAD after push. TODO136 DoD remains fully checked; no item reopened. |
| 2026-12-13 | FA step parity closed (TODO38 first family) | `eabbeaa1`: bound `FAKernelBackend` clones `RandomProjectionsCredit` feedback matrices + task loss at bind and mirrors `_layered_path` (CE-autograd delta, no activation derivative, /batch, weights-only, global-norm clip). Diag probe (`scripts/probes/fa_digits_parity_diag.py`): cosine -0.2347 -> 0.999922, max_abs 2.5e-07. Families bench: FA/digits rung=kernel, 0.37s vs 2.59s reference, val_acc identical 0.1028 (ep2). Locks green (new stub-credit parity lock; momentum+attach 22 passed; FA suites 51 passed; pyright clean). FF/PC/PEPITA still fall back — bound-reference recipe is their first step. |
| 2026-12-13 | FF step parity closed (TODO38 second family) | `4d6799a6`: bound `FFKernelBackend` mirrors `LocalGoodnessCredit` (ff) — autograd on `sum(mean(free^2)-mean(nudged^2))` over the bound stack with beta-nudged output (gain-control cells stay legacy), weights-only, global clip via shared `clip_global_norm` helper (FA refactored onto it). Diag probe (`scripts/probes/ff_digits_parity_diag.py`): cosine -0.0083 -> 1.0, max_abs 3.7e-09. Families bench: FF/digits rung=kernel 0.45s vs 0.73s, val_acc identical 0.1028 ep2; FA still attaches. Locks green (new stub-credit FF parity lock; momentum+attach+FA+lockstep 31 passed; rung-parity+defect-audit 72 passed; pyright clean). PC/PEPITA remain. |
| 2026-12-13 | PC step parity closed (TODO38 third family) | `39c56c81`: bound `PCKernelBackend` gains `forward()` (plain stack unbound; free-phase layered settle when bound — composed `System.forward` is `run_forward`) and mirrors `PredictiveSettlingDynamics` layered settle (feedforward init, weights-only iterations, output beta-nudge after loop) + `LocalGoodnessCredit` goodness autograd. Diag probe (`scripts/probes/pc_digits_parity_diag.py`): forward cosine 1.0 (was AttributeError — no forward method), step cosine -0.2372 -> 1.0. Families bench: PC/digits rung=kernel 2.76s vs 5.46s, val_acc identical 0.2056 ep2; FA/FF still attach. Locks green (new stub-system PC parity lock incl. settled-forward assert; PC inference/contrastive/rung suites + momentum/attach 69 passed; pyright clean). PEPITA/cifar10 remains. |
| 2026-12-13 | PEPITA step parity closed — TODO38 residual complete | `c9bc04c1`: `PepitaCredit` caches its drawn feedback matrix (documented one-fixed-B contract; was redrawn per call, unmatchable by any kernel step); bound `PEPITAKernelBackend` clones B + gamma at bind and mirrors the modulated second pass (delta = one_hot - softmax, CE autograd grads, per-param credit clip then global clip on weights, biases unclipped). Diag probe (`scripts/probes/pepita_cifar10_parity_diag.py`): forward + step parity bitwise exact (max_abs_diff 0.0). Families bench: all four cells rung=kernel, zero parity warnings; PEPITA/cifar10 11.31s vs 44.93s reference. Locks green (new PepitaCredit cache lock + bound second-pass lock; pepita integration gate + credit/rung/momentum/attach suites 54 passed; pyright clean). TODO136 disposition residual closed; DoD remains fully checked. |
| 2026-12-13 | Audit: TODO136 closed, remaining work clarified | Fresh verification: 0 unchecked boxes (TODO136 DoD 7/7; TODO137 4/4); dev-env smoke ok; `test_kernel_momentum_lock.py` + `test_attach_parity_lock.py` re-run green (18 passed); tree clean before this commit, `main` ahead 4 (`2f35bab6..aaeb0680`, TODO137) awaiting operator push go. Remaining-work items 7–8 rewritten as a disposition table with owners and first steps: push gate is the only open TODO136 item; EqProp/TP/Tile/DFA/O1MemoryEPv2 momentum refusal stays with TODO137 follow-up (incl. the O1 lock-coverage gap at `mep_kernels.py:355`), FA/FF/PC/PEPITA real-cell attach waits on TODO38 step parity, 694 thin rows are loop-only. Docs-only audit; no W1–W7 item reopened. |
| 2026-12-13 | TODO137 Phase 4: TP cell composes + attaches | `target_inversion` added to single-source `PREDICTIVE_SETTLING_CREDITS` (TP spec/reference/preset/arm declare predictive_settling+target_inversion; the table made it void). Bound TP kernel adopts dynamics settle knobs, credit `feedback_scale`, geometry activation, threaded `learning_rate`, global clip + weights-only heavy ball, free-settle `forward` (legacy `lr` fallback kept). Diag cosine 0.896 → 1.0 (max_abs 1.8e-12); families bench tp/digits rung=kernel 1.05s vs 1.25s, val_acc identical 0.0806; FA/FF/PC/PEPITA still attach. Locks: new TP parity lock; momentum+attach+TP 22 passed, legality/search-space/backend-reach/audit/triton/system-spec suites green, pyright clean. Disposition row updated; EqProp/Tile/contrastive refusals and DFA/O1/SNN/Hebbian/MEP cell-off reasons recorded in TODO137 Phase 4. No W1–W7 item reopened. |
| 2026-12-13 | TODO137 Phase 5: Hebbian bound mirror attaches | Bound Hebbian kernel mirrors rate-STDP (geometry activation, `a_plus`/`a_minus`, credit clip, weights-only heavy ball); at starting equal gains reference and kernel steps are both identically zero — `_compare_deltas` passes identical zero steps (locked; zero-vs-nonzero still refuses). Diag forward exact (was cosine 0.8008); families bench hebbian/digits rung=kernel 0.53s vs 0.66s, val_acc identical 0.1056; FA/FF/PC/TP/PEPITA still attach. Locks: new Hebbian parity lock + gate lock; momentum+hebbian+attach 23 passed, backend-reach green, pyright clean. Disposition updated; remaining refusals in TODO137 Phase 5. No W1–W7 item reopened. |
| 2026-12-13 | TODO137 Phase 6: MEP attaches (beta fix + routing mirror) | `kernel_config_of` sets `KernelConfig.beta` from the credit config (extra-only threading left the field 0.0; beta-dividing backends NaN'd on composed attaches). Bound MEP kernel mirrors nudged-output autograd + routing ψ/modulate; attach gate reference step engages plasticity for joint systems. Diag bitwise exact (was NaN). Families bench mep/digits rung=kernel 0.38s vs 0.62s reference, val_acc 0.3722 vs 0.3639 ep2 (batch-order RNG artifact; step parity bitwise on identical batches, 3-step check). Locks: new MEP parity lock (gradient, routing by manual seeded arithmetic, beta threading); mep+momentum+attach 25 passed, backend-reach/attach/triton 39 passed, ruff/pyright clean. Disposition updated. No W1–W7 item reopened. |
| 2026-12-13 | TODO137 Phase 9: residual disposition closed | Tile legacy seam honest (fictional delegate removed; raw by-name apply, atomic refusal); contrastive variants and DFA/O1 locked unreachable-by-design (13-arm enumeration in `test_kernel_momentum_lock.py`). Disposition rows above corrected for Phases 7–9 (EqProp/SNN attach recorded; refusal set now Tile-legacy + contrastive only). Momentum+attach 28 passed; backend-reach/truth/audit/all-implementations 235 passed/75 skipped; triton 14 passed. No W1–W7 item reopened. |
| 2026-12-13 | TODO137 Phase 10: purge executed | Wire-in-or-delete per operator direction: deleted TileKernelBackend, O1MemoryEPv2KernelBackend, contrastive module + variant plumbing, DFA standalone backend, get_algorithm_kernels shim; dfa/tp/tile harness kernels bound via finish_with_backend. Disposition row above updated (refusal set now empty/deleted). Suites: momentum+attach+truth+triton 48 passed, backend-reach+rung-parity 41 passed, audit+all-implementations 190 passed/75 skipped. No W1–W7 item reopened. |
