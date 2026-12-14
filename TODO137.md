# TODO137 — kernel rung carries euclidean momentum (TODO136 F7 residual)

## Why

TODO136 F7 left one named gap: kernel requests on momentum cells record
rung=reference, because every kernel backend's `update_weights` is plain
SGD while the composed euclidean update carries a heavy-ball buffer.
Measured consequence (TODO136 F7): the best digits search config uses
momentum 0.9; momentum=0 kernel-eligible cells train far worse at epoch 2
(0.17–0.18 vs 0.46) — so competitive configs cannot use the accelerated
rung at all. The attach guard refuses momentum outright
(`experiment/kernel/evaluate.py`): its first step matches, later steps
diverge, and the one-batch parity probe cannot see the buffer.

## Design (one source of truth)

Momentum is update-rule state, declared in exactly one place:
`EuclideanUpdate` semantics (`buf ← μ·buf + clipped g; p −= lr·buf`,
biases through the same transform unclipped).

- `kernel_config_of` already threads `learning_rate`/`grad_clip` from the
  update config into `KernelConfig.extra`; add `momentum` the same way,
  euclidean only (0.0 otherwise).
- `BackpropKernelBackend` declares `supports_momentum = True` (capability
  flags are declared, never inferred) and applies heavy-ball buffers in
  `update_weights`, mirroring the reference order: clip (existing
  weights-only `_clip` in `train_step`) → buffer → step.
- The attach gate refuses momentum unless the update is euclidean **and**
  the attached backend declares `supports_momentum`; non-euclidean
  updates never match the kernel's plain-SGD lr semantics and refuse the
  rung outright. Other backend families keep refusing momentum until
  each declares support — no inferred coverage.

## Done when

- [x] Backprop kernel with momentum 0.9 attaches under parity and matches
      the composed euclidean trajectory over multiple steps (lock).
- [x] Gate locks: incapable backend + momentum detaches; non-euclidean
      update refuses; momentum=0 behavior unchanged.
- [x] Benchmark on digits ff+gradient, momentum 0.9, CUDA: kernel rung
      attaches, walltime at/above the momentum=0 kernel speedup class,
      accuracy comparable to reference (probe under `scripts/probes/`).
- [x] `TODO136.md` residual reclassified as closed-by-TODO137.

## Phase 2 (2026-12-12, same day) — remaining families declare at their seams

- Shared `heavy_ball` helper in `kernel_backend.py` (backprop refactored
  onto it): per-name buffer, zero re-init on shape/device divergence,
  raw gradient at momentum 0.
- Declared + buffered: FA, PC, SNN, Hebbian (+ThreeFactor by
  inheritance), FF and PEPITA (both the `update_weights` seam and the
  `apply_contrast` lockstep path), MEP (via `_apply_gradient`).
  Bound backends (FastWeight/PC-ALM/TileMesh) declare by construction:
  their step runs the composed system's own update rule.
- Still refusing (no declaration): EqProp (updates live inside its
  contrastive step, no seam), TP, Tile (delegates to its tile algorithm),
  DFA (no dispatch arm), O1MemoryEPv2 (no dispatch arm), and every
  contrastive variant. (Superseded by Phase 3 below.)
- **Real-cell outcome, honestly:** pepita/cifar10, FA, FF, PC kernel
  requests at momentum 0.9 all still fall back to rung=reference at the
  step-parity gate (`scripts/probes/todo137_kernel_families_bench.py`).
  Verified momentum-independent: momentum=0 requests fall back too.
  The blocker for these families is the pre-existing step-parity gap
  (TODO38 backend-reach finding), not momentum — declarations are
  seam-true and locked, and parity keeps correctness until each
  family's step reproduces the composed step. (All four bench
  families closed 2026-12-13 via the bound-reference recipe:
  `eabbeaa1` FA + `4d6799a6` FF + `39c56c81` PC + `c9bc04c1`
  PEPITA — see TODO136 disposition row.)

## Phase 3 (2026-12-13) — DFA/TP/O1 declare; refusal reasons sharpened

- Declared + buffered (`6123d198`): DFA at `update_weights` (`sub`,
  weights+biases, mirrors FA), TP at `_apply_updates` (`sub`, weights
  only — the reference trains no TP biases), O1MemoryEPv2 at
  `_apply_gradient` (`add` with baked sign, `transition.{idx}.{attr}`
  buffer names, mirrors MEP). Locks: momentum+attach suites 21 passed;
  defect-audit + triton-availability suites 54 passed; pyright clean on
  changed files. Momentum=0 step unchanged (`heavy_ball` returns the
  raw gradient, buffers reset in `initialize`).
- Still refusing, with precise reasons:
  - EqProp: inner `EqPropKernel.train_step` applies Adam
    (`adam_update`, `acceleration/kernels.py:660`), not euclidean SGD —
    a heavy-ball declaration would be false. Revisit only if its update
    rule becomes euclidean.
  - Tile: `update_weights` delegates to `_tile_algo.apply_weight_updates`,
    a method that exists nowhere in the tree (dormant seam) — nothing
    seam-true to buffer. Bound TileMesh still declares by construction.
  - Contrastive variants (`contrastive_kernels.py`): separate
    `ContrastiveConfig`, never constructed under `computronium/`; no
    `KernelConfig.extra` momentum threading path (`kernel_config_of`
    builds `KernelConfig`). Buffering `apply_updates` alone would
    declare a seam no caller can feed.

## Phase 4 (2026-12-13) — TP cell composes, bound step attaches at momentum 0.9

- Legality (single source): `target_inversion` joins
  `PREDICTIVE_SETTLING_CREDITS` in `ontology/system.py` (the seed registry
  imports the same table). The TP spec, reference, preset and dispatch arm
  all declare predictive_settling + target_inversion; the table excluding
  it made the coordinate void, so Phase 3's TP declaration had no reachable
  cell. error_predictive_coding + target_inversion becomes legal with it.
- Bound alignment (the PC recipe in `tp_kernels.py`): at `bind_system` the
  kernel adopts the dynamics settle knobs (max_steps, step_size, nudge
  beta), the credit's `feedback_scale`, and the geometry's own activation —
  transpose box only; learned/fixed/reconstruction boxes keep the legacy
  path and the parity gate decides. `lr` now reads the threaded
  `learning_rate` (legacy `lr` extra remains the fallback for the
  algorithm.tp kernel step); pseudo-gradients are scaled, global-norm
  clipped, then heavy-balled weights-only. `forward()` is the free settle.
  Before: diag cosine 0.896, kernel norm 12.8x reference (missing
  feedback_scale 0.01 vs legacy lr 0.001, tanh vs composed relu, no
  `forward`). After: cosine 1.0, max_abs 1.8e-12, forward 3e-08
  (`scripts/probes/tp_digits_parity_diag.py`).
- Real cell: families bench `tp/digits` rung=kernel at momentum 0.9,
  1.05s vs reference 1.25s, val_acc identical 0.0806 (ep2). FA/FF/PC/PEPITA
  still attach in the same run. Locks: new
  `test_tp_reference_parity_lock.py` (manual settle + transpose walk,
  2-step heavy ball, biases untouched); momentum+attach+TP locks 22
  passed; legality/search-space/backend-reach/audit/triton/system-spec
  suites 67+46+34 passed; pyright clean on changed source files.
- Still refusing / unreachable, with first steps (diag measured
  2026-12-13): EqProp (inner kernel is Adam; its bound step diverges,
  cosine 0.03 — declare only if mirrored onto the euclidean update), Tile
  (delegate method missing tree-wide), contrastive variants (no
  KernelConfig path). Declared but cell-off: DFA/O1 (no dispatch arm —
  FA's arm claims DFA's coordinate), SNN/Hebbian (reference first-step
  delta is zero on digits; kernels move — parity cannot hold until the
  stateful trace step is mirrored), MEP (kernel step produces NaN on the
  routing cell — diagnose `contrastive_update` before any parity claim).

## Phase 5 (2026-12-13) — Hebbian bound mirror; parity gate zero-step agreement

- Bound alignment (the PC/TP recipe in `hebbian_kernels.py`): at
  `bind_system` the kernel adopts the geometry's activation,
  `a_plus`/`a_minus` and the credit clip from the composed credit config
  (instantaneous + temporal_trace, feedforward stack, no homeostatic
  scaling). The aligned step computes the rate-STDP correlations
  faithfully (causal − anti-causal), per-parameter credit clip, global
  update clip, weights-only heavy ball. At the starting equal gains
  (`a_plus == a_minus == 1.0`) causal ≡ anti-causal, so reference and
  kernel steps are both identically zero — measured forward exact
  (max_abs 0), step zero-vs-zero (`scripts/probes/hebbian_digits_parity_diag.py`;
  before: forward cosine 0.8008, legacy kernel moved every parameter).
  The preset's unequal gains (1.0/0.5) move parameters, so backend-reach
  holds; the lock pins the nonzero step by manual arithmetic.
- Gate fix (`experiment/kernel/evaluate.py` `_compare_deltas`): identical
  zero steps now pass — cosine is undefined at zero norm (reads 0.0) and
  rejected a perfect agreement. Zero-vs-nonzero still refuses. Lock:
  `test_identical_zero_steps_pass_the_parity_compare`.
- Real cell: families bench `hebbian/digits` rung=kernel, 0.53s vs
  reference 0.66s, val_acc identical 0.1056 (ep2; both inert at equal
  starting gains). FA/FF/PC/TP/PEPITA still attach in the same run.
  Locks: new `test_hebbian_reference_parity_lock.py`; momentum+hebbian+
  attach 23 passed, backend-reach green in the same 26-test run;
  pyright clean on changed source files.
- Still refusing / unreachable, sharpened: EqProp (Adam inner kernel;
  bound mirror onto the euclidean update is the first step), Tile
  (delegate missing), contrastive variants (no KernelConfig path),
  DFA/O1 (no dispatch arm), SNN (spike settle mirror + Bernoulli
  rate-encoded spikes make one-step parity RNG-dependent), MEP (kernel
  step NaN on the routing cell — bisect `contrastive_update` first).

## Phase 6 (2026-12-13) — MEP NaN fixed (beta threading), bound mirror with routing

- Defect fix (single source): `kernel_config_of` now sets the
  `KernelConfig.beta` field from the credit config. Beta rode only in
  `extra` while the field defaulted to 0.0, so every beta-dividing
  backend (MEP/O1/Tile/contrastive) read 0.0 on composed attaches and
  the legacy MEP step produced NaN deltas (0/0 on identical free/nudged
  hidden acts). Locked in `test_mep_reference_parity_lock.py`.
- Bound alignment (PC/FA recipe in `mep_kernels.py`): exact task-loss
  autograd at the dynamics-nudged output (the pipeline's NUDGED phase),
  weights global-norm clipped, biases (``train_biases`` only) unclipped,
  heavy ball throughout. The routing P-axis is constitutive for this
  coordinate (the dispatch arm selects MEP only under routing
  plasticity), so the bound kernel adopts the bound law + context and
  mirrors ψ-step-then-modulate (modulation reads gate_logits only —
  deterministic in x; the Gumbel active_routes feed nothing downstream).
- Gate fix (`experiment/kernel/evaluate.py` `_check_step_parity`): the
  reference step now engages plasticity for joint systems (fresh ψ +
  context, as `JointSystem.train_step` does). Before, the gate compared
  kernels against a plasticity-free step the composed system never
  takes. FastWeight-arm cells get the same like-for-like comparison
  (their bound delegate already runs the full pipeline).
- Measured: diag bitwise exact with routing engaged (cosine 1.0,
  max_abs_diff 0; 3 repeated-batch steps identical), routing lock by
  manual seeded-projection arithmetic. Families bench: `mep/digits`
  rung=kernel, 0.38s vs reference 0.62s; val_acc 0.3722 vs 0.3639 ep2 —
  step parity is bitwise on identical batches, so the val gap is
  batch-order RNG (gate probe + per-step Gumbel draws shift the
  trainer's shuffle between rungs), recorded honestly rather than as
  comparability. Suites: mep locks (3) + momentum/attach 25 passed,
  backend-reach/attach/triton-availability 39 passed; ruff/pyright
  clean on changed files.
- Still refusing / unreachable: EqProp (Adam inner kernel — bound
  mirror onto the euclidean update is the first step), Tile (delegate
  missing), contrastive variants (no KernelConfig path — note beta
  threading now reaches them via `kernel_config_of` should a variant
  arm ever dispatch), DFA/O1 (no dispatch arm), SNN (spike settle
  mirror + Bernoulli rate-encoded spikes make parity RNG-dependent).

## Phase 7 (2026-12-13) — EqProp bound mirror; legacy Adam kernel bypassed on bound cells

- Bound alignment (PC/TP recipe in `eqprop_kernel_backend.py`): at
  `bind_system` the kernel adopts the dynamics settle knobs
  (`max_steps`, `step_size`, nudge `beta`, convergence start/threshold,
  compiled flag + chunk size, `max_energy`), the credit `beta`
  (contrast divisor, distinct from the nudge beta), the geometry's
  activation and residual flag. The aligned settle mirrors the
  substrate-kernel relaxation (bottom-up + top-down, per-step output
  nudge) under the bound dynamics' own driver — chunked-compiled permits
  stopping only at chunk boundaries on the last-step delta, eager
  checks per step (first check at step index `convergence_start`) with
  the energy clamp. Contrast `(free − nudged)/β/batch`, weights only
  (the credit declares no bias gradients), global-norm clipped, heavy
  ball. `forward()` is the free settle. Alignment is refused (legacy
  Adam path retained, parity gate decides) for recurrent geometry,
  settle momentum ≠ 0, `credit_norm ≠ none`, and non-digital substrates.
- Declaration: `EqPropKernelBackend.supports_momentum = True`; the
  momentum-lock refusal set is now Tile only. The eqprop spec note no
  longer claims reference-only on a relu cell (TODO107 D5 discharged
  for bound feedforward cells).
- Measured: diag before — forward cosine 0.340, step cosine 0.031
  (Adam over the kernel's private tanh stack; only the head was synced
  back, hidden layers moved nothing). After — forward max_abs_diff
  3e-08, step cosine 1.0, max_abs_diff 7.5e-09
  (`scripts/probes/eqprop_digits_parity_diag.py`). Families bench:
  `eqprop/digits` rung=kernel, 1.39s vs reference 2.05s; val_acc
  0.6222 vs 0.6194 ep2 — a one-sample gap from accumulated
  eager-vs-compiled float divergence over training (probe-batch parity
  is cosine 1.0 at 7.5e-09), recorded honestly. PEPITA/FA/FF/PC/TP/
  Hebbian/MEP still attach in the same run.
- Locks: new `test_eqprop_reference_parity_lock.py` (manual settle +
  contrast arithmetic; compiled chunk driver stops after the first
  5-step chunk, eager after step index 5 — both pinned; 2-step heavy
  ball; biases untouched). Suites: eqprop+momentum+attach+
  backend-reach+triton-availability 54 passed; defect-audit +
  all-implementations 191 passed, 75 skipped; ruff/pyright clean on
  changed source files (probes exempt per pyright config, as with
  prior phases' diags).
- Still refusing / unreachable: Tile legacy backend (delegate method
  missing tree-wide; the bound TileMesh arm already attaches by
  construction, so the refusal is registry-only), contrastive variants
  (no cell path — `variant="contrastive"` has no caller in the tree),
  DFA/O1 (no dispatch arm: the FA arm serves the `random_projections`
  coordinate; O1 has no ontology coordinate), SNN (spike settle mirror
  + Bernoulli rate-encoded spikes make one-step parity RNG-dependent).

## Phase 8 (2026-12-13) — SNN bound mirror; gate replays RNG snapshot per side

- Bound alignment (PC/TP recipe in `snn_kernels.py`): at `bind_system`
  the kernel adopts the spike dynamics knobs (`max_steps`, `step_size`,
  `threshold`) and the credit's STDP gains (`a_plus`/`a_minus`,
  `tau_pre`/`tau_post`, per-parameter `grad_clip`). The aligned settle
  mirrors the layerwise LIF loop (constant per-layer current,
  spike-and-reset, per-step rasters); the timing credit is mirrored
  step for step — eligibility traces per layer, first-layer
  pre-synaptic rasters Bernoulli(sigmoid(x)) draws in raster order —
  weights only, global-norm clipped, heavy ball. `forward()` is the
  settled membrane output (the legacy backend exposed no `forward` at
  all, so the gate detached it on sight). Alignment is refused
  (legacy simulation retained) for recurrent geometry, homeostatic
  scaling, and non-digital substrates.
- Gate fix (`experiment/kernel/evaluate.py` `_rng_snapshot`/`_rng_restore`):
  the parity probe snapshots the ambient (CPU+CUDA) RNG state before
  the reference forward/step and restores it before the kernel side.
  A stochastic step draws from the ambient stream; without replay the
  kernel side samples the next stream position and the probe compares
  two different steps (factory-shape cell measured: unmatched draws
  cosine 0.979 vs replayed 1.0). Locked in
  `test_step_parity_replays_the_rng_snapshot_for_the_kernel_side`.
- Measured: diag before — no `forward`, kernel delta norms
  5.26/5.47/0.28 against an identically zero reference step (zero
  spike rasters at starting gains). After — forward max_abs_diff 0,
  step identically zero on the digits cell. On a nonzero-spike factory
  cell the mirror delta is exact under replay (cosine 1.0, max_abs 0).
  Families bench: `snn/digits` rung=kernel, 2.86s vs reference 4.69s,
  val_acc identical 0.1611 ep2 (both inert at starting gains); all
  other bench families still attach in the same run.
- Locks: new `test_snn_reference_parity_lock.py` (manual LIF settle +
  trace arithmetic, seeded Bernoulli draws matched per side, 2-step
  heavy ball, biases untouched) + gate replay lock above. Suites:
  snn+momentum+attach+backend-reach+triton-availability 54 passed;
  ruff/pyright clean on changed source files.
- Still refusing / unreachable: Tile legacy backend (delegate method
  missing tree-wide; bound TileMesh arm attaches by construction —
  registry-only refusal), contrastive variants (no cell path; the
  `variant="contrastive"` argument has no caller), DFA/O1 (no dispatch
  arm: FA serves the `random_projections` coordinate, O1 has no
  ontology coordinate). These three have no reachable cell left to
  close; disposition is a documentation/cleanup decision, not a parity
  mirror.

## Phase 9 (2026-12-13) — residual disposition: Tile seam honest, refusals locked

- Tile legacy (`tile_kernels.py` `TileKernelBackend`): `_tile_algo` is
  now initialized in `__init__` (unset before — an unbound `train_step`
  raised `AttributeError`). Unbound `train_step`/`update_weights` raise
  `RuntimeError` (the bound-backend precedent; no fabricated zero step).
  Bound `update_weights` no longer delegates to the nonexistent
  `apply_weight_updates`: it applies the raw `lr·g` step by bound
  parameter name, validating every name first (unknown name → `KeyError`,
  nothing applied). No heavy ball and no declaration — composed tile
  cells train through the bound TileMesh arm. Diag
  (`scripts/probes/todo137_residual_disposition_diag.py`): before, both
  unbound `train_step` and bound `update_weights` raised `AttributeError`;
  after, bound step moves `W_in.weight` by exactly `lr·g` (0.0250 at
  lr 0.1, g 0.25) and the unknown-name refusal is atomic.
- Contrastive variants: measured and locked, not mirrored. All ten
  classes expose no `bind_system`/`train_step` and declare no momentum;
  `variant="contrastive"` resolves op-level only (FA arm →
  `FAContrastiveKernel`, refused by `_attachable`; tile_mesh arm → `None`,
  because sibling derivation is by backend class name and
  `TileMeshContrastiveKernel` does not exist — consequence nil, since no
  contrastive class can attach either way).
- DFA/O1: arm enumeration over the 13 armed coordinates is locked in —
  no arm selects `DFAKernelBackend`, `O1MemoryEPv2KernelBackend`, or
  `TileKernelBackend`. DFA's composed coordinate is the FA arm's
  coordinate (identical preset + credit in `algorithms/dfa/reference.py`
  and `algorithms/fa/reference.py`); O1 has no ontology coordinate. Their
  seam-true momentum declarations stay: standalone harnesses feed them,
  the attach gate simply never sees them.
- Locks: Phase 9 disposition tests in `test_kernel_momentum_lock.py`
  (Tile seam by-name/atomic refusal, contrastive surface, arm
  enumeration, variant resolution); momentum+attach 28 passed;
  backend-reach + kernel-truth + defect-audit + all-implementations
  235 passed, 75 skipped; triton-availability 14 passed; ruff/pyright
  clean on changed source files.
- Disposition closed: every family either attaches at momentum 0.9 on
  its bench cell (Phases 1–8, bound arms by construction) or is locked
  unreachable-by-design here. No reachable cell remains open under
  TODO137.

## Phase 10 (2026-12-13) — purge: wire in or delete, nothing kept for legacy sake

Operator direction: no backwards compatibility — every legacy surface is
wired in or deleted. Phase 9 locked the refusals in place; Phase 10
removes them instead (Phase 9's Tile-seam polish is deleted with the class).

- Deleted (~3,600 lines): `TileKernelBackend` + `TileShardedBackend`
  (`tile_kernels.py` keeps its launchers as the tile family's compile
  surface); `O1MemoryEPv2KernelBackend` (`mep_kernels.py`);
  `contrastive_kernels.py` (ten classes) with the `_variant` machinery
  and `variant=` plumbing in `coordinate.py`/`dispatch.py`;
  `dfa_kernels.py` + `DFAKernelBackend`; the `O1MEMORY` and
  `*_CONTRASTIVE` `AlgorithmFamily` members and their registry rows;
  `get_algorithm_kernels()` (its docstring called it a backwards-
  compatibility shim — tests enumerate `KernelRegistry` now).
- Wired in: `algorithms/{dfa,tp,tile}/kernel.py` harness steps now build
  the reference system and `finish_with_backend(..., "kernel")` — the
  bound arm trains the composed system instead of a private stack.
  Measured (`scripts/probes/todo137_phase10_purge_diag.py`): tp/tile
  kernel dicts exactly equal the reference dicts; dfa reports the bound
  FA backend's `{loss, accuracy}` (free loss 1.5287, acc 0.5) vs the
  reference pipeline dict (nudged loss 1.4295, acc 0.5) — same step,
  different metrics surface, as the deleted standalone DFA reported.
  All 13 armed coordinates still resolve (diag arm table).
- Locks: momentum+attach+truth+triton-availability 48 passed;
  backend-reach + rung-parity 41 passed; defect-audit +
  all-implementations 190 passed, 75 skipped (grid census 14 → 13 with
  the DFA tiled kernel gone); ruff/pyright clean on changed source
  (test-file pyright errors pre-existing: 45 at HEAD, 31 after).
- Remaining legacy surface, named — not kept for compatibility: the
  dual-use backends' unbound modes (`set_model_ref` private stacks)
  still serve the rung-parity/lockstep tests, and availability gating
  still probes standalone launchers. Deleting those is the next purge
  phase. (Deleted in Phase 11 below.)

## Phase 11 (2026-12-13) — purge: unbound modes + launcher-gated availability

Operator direction unchanged (no backwards compatibility). This is the
purge Phase 10 named. Before (`scripts/probes/todo137_phase11_purge_diag.py`):
all eleven dual-use classes exposed `set_model_ref`, six unbound
`train_step`s trained private stacks (the rest raised incidental errors),
and `resolve_available_rung` compile-probed standalone launchers. After:
no `set_model_ref` anywhere, every unbound/unaligned `train_step` raises
`RuntimeError` ("not bound"), and rung selection is spec-declared.

- Backends bound-only: `set_model_ref` deleted from all eleven classes;
  `bind_system` is the only layer source. `initialize` no longer builds
  private stacks (dims/feedback draws deleted). Legacy standalone
  branches deleted per family: FA `backward`/`backward_contrastive`, PC
  settle cluster (`settle`/`init_states`/`compute_energy`/`backward`),
  Hebbian Oja cluster (`hebbian_update`/`backward*`), SNN
  `simulate`/`stdp_update`/`backward_contrastive`, FF/PEPITA lockstep
  rung (`lockstep_contrasts`/`apply_contrast`/`LayerContrast` +
  store-all helpers + bespoke `kernel_train_step`), TP bespoke DTP
  cluster, MEP legacy EP cluster + Muon/Dion/Fisher wrappers (ops remain
  in `triton_kernels.MEP_TritonOps`), EqProp numpy-Adam cluster
  (`EqPropKernel` sync paths, `contrastive_step`, `predict`). Unregistered
  `ThreeFactorKernelBackend` deleted with the Hebbian legacy cluster.
  EqProp gains a real name-based `update_weights`; its placeholder
  `backward` is deleted.
- Attach-time honesty: `finish_with_backend` now detaches a backend
  whose bound mirror refused the cell at bind (`_reference_aligned`
  False), logs it, and keeps the reference rung (explicit requests
  raise ``ValueError``). This surfaced two factories composing recurrent
  geometries (`recurrent_weight` moves under the reference step) whose
  plain-stack PC/EqProp mirrors correctly refuse: `test_backend_reach`
  records pc/eqprop as the named unaligned factories instead of masking
  them with legacy partial-stack steps.
- Trainer: `dispatch_train_step`'s bespoke/contrastive kernel branch
  deleted; composed systems consume the attached backend in their own
  `train_step`. No production caller used the bespoke surface (no model
  in the tree exposes the `kernel_train_step` contracts).
- Availability gating deleted: `resolve_available_rung` +
  `_availability_family_from_spec` + `RungResolution` removed from
  dispatch (selection is `resolve_rung`; runtime fallback is the
  alignment detach above and the parity gate, both logged);
  `is_available()` probes removed from all 21 `algorithms/*/kernel.py`
  (3 bound harness steps run unconditionally, 18 delegate to reference
  as both branches did); `primitives._common.kernel_availability`
  deleted (no callers); `backends.kernel_available` + `CupyChecker`/
  `TritonChecker` compat section deleted with their exports.
  `availability.py` remains as the reporting census (status/regressions)
  — it measures, it no longer gates.
- Lockstep claim withdrawn: `test_lockstep_parity.py` and
  `test_fa_activation_contract.py` deleted with their surfaces;
  FF/PEPITA `complexity_verified` True → False and `docs/BENCHMARKS.md`
  §2.2 + rows marked withdrawn (the HybridCredit lockstep trunk §2.3 is
  a different mechanism, untouched). Tests migrated to bound fakes
  where the surface was bound-path (defect-audit backprop leg, truth
  lock, backprop parity lock); new truth-lock census: no registered
  backend exposes `set_model_ref`, unbound `train_step` raises.
- Measured: diag before/after (`todo137_phase11_purge_diag.py`: all
  eleven `set_model_ref=False`, unbound raises, bound spot-check steps).
  Families bench at momentum 0.9, digits/cifar10 CUDA ep2: all nine
  families rung=kernel — pepita/cifar10 9.01s vs 40.25s reference
  (val_acc 0.3094 vs 0.3129), fa 0.32 vs 2.43 (0.1028 =), ff 0.55 vs
  0.78 (=), pc 2.56 vs 6.35 (=), tp 1.04 vs 1.17 (=), hebbian 0.35 vs
  0.47 (=), mep 0.42 vs 0.64 (0.3722 vs 0.3639, batch-order RNG as
  recorded in Phase 6), eqprop 1.34 vs 1.98 (0.6222 vs 0.6194, Phase 7
  float divergence), snn 2.48 vs 3.90 (=).
- Locks: parity locks (9 families) 13 passed; momentum+truth+backprop+
  trainer-dispatch 40 passed; attach+hebbian-spec 16 passed;
  ladder+triton-availability+attach+momentum+truth 68 passed;
  backend-reach+rung-parity+all-implementations+fa-triton 199
  passed/75 skipped; acceleration suite (minus audit) 291 passed/75
  skipped; audit census + root-exports + undefined-name 13 passed;
  hybrid/trainer batch 24 passed on rerun (first run: 3 CUDA-peak/async
  flakes under xdist, each green standalone and on rerun). Ruff clean,
  pyright clean on changed source. Net ≈ −3,600 lines.
- Remaining named surface: the unwired standalone `@triton.jit`
  launchers in `*_kernels.py` remain as the availability census's
  compile surface (TODO36 §2/§4.5 owns their wiring or deletion; they
  are measured ops with GPU spec tests, not a dispatch gate any more).
  (Disposed of in Phase 12 below.)

## Phase 12 (2026-12-13) — wire the launchers in, delete the counterpart-free

Operator choice (#2 wire, over delete-all / keep-census): every
standalone launcher is wired into a production bound step where its
maths matches that step, and deleted where it does not. Diag before
(`scripts/probes/todo137_phase12_launcher_diag.py`): 32 kernels,
~1,698 body lines, zero production-reachable. After: 533 body lines,
every remaining kernel launched by a production path (counting locks
below prove the calls; the diag's external-ref method undercounts
same-module wrappers).

- Wired: FA (outer + feedback projection), TP (transpose — fallback
  bug `target @ W.T` fixed — + outer), Hebbian plain outer (new
  `hebbian_update_triton`; Oja branch deleted), PC prediction
  (autograd.Function wrapper, analytic backward, `none` activation
  variant; init + settle), FF goodness (autograd wrapper, analytic
  backward), PEPITA `delta@B` (via the FA projection launcher), SNN
  LIF (constant-current kernel variant into the settle loop), PCALM
  fused dual+primal (eager settle branch, clips=0/no-checkpointing
  only; dual list mutated in place for warm-start persistence —
  regression caught by the PCALM energy test), EqProp step (tanh
  hidden layers), Muon NS5 GEMMs (via core `newton_schulz5`, the
  single source for all Muon callers).
- Deleted (no bound-step counterpart; they encode superseded local
  rules the composed references no longer implement, so wiring them
  would change the trained algorithm and fail step parity): PC
  error/contrastive, FF contrastive, PEPITA modulation/contrastive,
  Hebbian three-factor/contrastive, SNN STDP pair + phase helper,
  tile (7 kernels + 3 wrappers; bound tile step is autograd backprop,
  two launchers buggy — module shell kept as the tile_mesh rung's
  declared acceleration module), complex tanh/matmul (never launched;
  matmul slower than cuBLAS, batch-guard bug), triton_kernels
  layered/ep_settle/fisher (sqrt(F+λ) ≠ reference sqrt(F)+ε)/dion.
  Spec files deleted with their kernels (pepita, contrastive-update,
  snn-stdp); census fixtures 17 → 7, baseline regenerated,
  `GPU_TESTED` = TP pair only, tiled-grid census 13 → 3.
- Locks: per-family counting/dispatch tests in the nine parity-lock
  files (FA CUDA calls outer=2/feedback=1; TP transpose=2/outer=2;
  Hebbian outer per layer; PC wrapper grads CPU+CUDA; FF goodness
  grads CPU+CUDA; PEPITA projection calls=1; SNN LIF multi-step
  dispatch; EqProp tanh settle call; PCALM fused counting +
  warm-start persistence). Suites: parity/momentum/truth/attach
  locks 71 passed; acceleration (minus audit) 233 passed/75 skipped;
  audit + all-implementations + trainer + kernel-equivalence 194
  passed/79 skipped; PCALM dynamics + energy tracking green (3
  pre-existing `test_pc_alm_validation` config failures verified at
  the pre-Phase-12 base, untouched). Ruff/pyright clean.
- Measured (`todo137_kernel_families_bench.py`, momentum cells, CUDA
  ep2): all nine families rung=kernel, val_acc identical/comparable
  (pepita/cifar10 11.85s vs 42.01s, 0.3228 vs 0.3129 — float divergence
  class as Phase 11). Focused re-bench
  (`todo137_phase12_bench.py`, warm compile cache): pc 4.79s vs 5.57s
  reference (analytic backward + per-settle W.T cache; 11.59s before
  that fix), fa 1.61 vs 2.92, tp 1.18 vs 1.20. First-launch Triton
  compile time lands in short-cell walls; it amortizes over training.
- Remaining: none for launchers. The census is now wired-only compile
  evidence; `acceleration/kernels.py:EqPropKernel` remains as a
  torch/cupy standalone trainer (test callers only, no triton kernel
  of its own after the layered deletion — `step_layered_cupy_torch`
  kept). Deleted code preserved at operator request: git branch
  `archive/todo137-phase12-deleted-launchers` @ `11a990ea` plus
  snapshots + resurrection notes in
  `docs/archive/todo137_phase12_deleted/`.
  (The `EqPropKernel` remainder is disposed of in Phase 13 below.)

## Phase 13 (2026-12-13) — standalone EqProp trainer cluster deleted

Phase 12 named one remainder: `acceleration/kernels.py:EqPropKernel`
remains as a torch/cupy standalone trainer (test callers only). Diag
before (`scripts/probes/todo137_phase13_purge_diag.py`): a 1,021-line
module whose `EqPropKernel` refs are itself plus
`test_memory_o1.py`; `EqPropKernelBPTT` +
`compare_memory_autograd_vs_kernel` audit-uncalled (no consumer);
helper wrappers duplicating `core.utils.activations`
(`get_backend`/`to_numpy`/`spectral_normalize`, the last already a
wrapper over the activations one), a CUDA-path import side effect,
and a `_TritonOps` protocol for `step_layered_cupy_torch` /
`step_linear_cupy`, whose only production caller was `EqPropKernel`.

- Deleted `acceleration/kernels.py` whole: `EqPropKernel` (numpy/CuPy
  Adam trainer — superseded maths, not the euclidean bound step; the
  bound `EqPropKernelBackend` is the production rung),
  `EqPropKernelBPTT`, `compare_memory_autograd_vs_kernel`, the
  duplicated wrappers, and the import-time CUDA-path detection.
- `TritonEqPropOps`: deleted `step_layered_cupy_torch`,
  `step_linear_cupy`, `step_linear`, `clear_cache`, `_torch_cache`
  (only callers were `EqPropKernel` and their spec tests).
  `step()` (bound backend, Phase 12 counting lock) and
  `is_available()` remain; the `HAS_CUPY` import/`__all__` entry left
  with the cupy surface (single source stays `backends.HAS_CUPY`).
- `tanh_deriv` moved to `core/utils/activations.py` (the canonical
  numpy-primitive home, + `__all__`);
  `tests/property/test_kernels.py` repoints all four imports there.
- Tests deleted with their surfaces: `test_memory_o1.py`,
  `TestCuPyEquivalence`, the linear/cupy triton-kernel tests.
  `test_verify_backend.py` repoints kernels → backends.
  Defect-audit twin census drops `kernels.py` from both module lists
  (conftest + test); UNCALLED loses the BPTT/compare rows (9 → 7).
- Friction found + fixed: the repo-wide lint ratchet was red at base
  (5 findings in the untouched `fa_digits_parity_diag.py`:
  code-spelled `SLF001` suppressions, landed after the 0 baseline).
  Spellings fixed (`private-member-access`); baseline unchanged at 0.
- Locks: kernels + eqprop-parity + momentum 22 passed; triton +
  kernel-equivalence + defect audit 41 passed/2 skipped;
  backend-reach + attach + ratchet 28 passed; undefined-name 10
  passed. Ruff/pyright clean on changed source. Net −1,285 lines
  over 11 files (plus the diag probe).
- Measured: diag after — zero refs to every deleted name, bound
  backend untouched (`supports_momentum` True, `step` present).
  Families bench (`todo137_kernel_families_bench.py`, momentum 0.9,
  CUDA ep2): all nine rung=kernel — eqprop 1.40s vs 2.36s
  (0.6222 vs 0.6194), pepita/cifar10 11.71s vs 43.27s
  (0.3228 vs 0.3129), digits families at Phase 12 class.
- Remaining: none. TODO137 closed, now without a named remainder.

## Phase 14 (2026-12-13) — uncalled contrastive twins deleted; census empty

Phase 13 left the defect-audit twin census at 7 rows: torch twins in
`acceleration/contrastive_primitives.py` whose callers Phases 11/12
deleted. Diag before (`scripts/probes/todo137_phase14_purge_diag.py`):
each twin's only refs are its definition, `acceleration/__init__`
re-export (5 of 7), and its audit row — zero production/test callers,
no string-based dispatch (`lif_step` in `triton_launch.py` is the
`_lif_step_kernel` compile-fixture key, unrelated). Their maths lives
in the bound steps (Phase 12 counting locks): SNN settle, PC settle,
FF goodness, PEPITA second pass, TP target step.

- Deleted all seven: `lif_step`, `phase_encode`, `conductance_matmul`,
  `forward_forward_goodness`, `pepita_error_modulation`,
  `target_propagation_target`, `predictive_coding_inference_step`
  (~190 lines) + `acceleration/__init__` imports/`__all__` entries.
  `contrastive_primitives` keeps its five called primitives
  (`batched_outer_product` ← backprop bound step, `contrastive_delta`
  ← `contrastive_hebbian_update`, `spectral_norm_power_iteration`,
  `contrastive_hebbian_update`, `stdp_update`).
- Defect-audit census: `UNCALLED` empty, table row updated to 0 —
  the census lock now forbids a caller-free twin landing unnoticed.
- Locks: twin census 1 passed (full AST walk); nine family parity
  locks + backprop + momentum + ratchet + undefined-name 51 passed.
  Ruff/pyright clean on changed source.
- Measured: diag after — zero refs outside definition/audit for
  every deleted name; families bench all nine rung=kernel at
  momentum 0.9, val_acc identical to Phase 13 (pepita/cifar10
  11.75s vs 58.31s, 0.3228 vs 0.3129; eqprop 1.47 vs 2.53s).
- Remaining: none. The acceleration kernel surface now has no
  uncalled twin, no unwired launcher, and no standalone trainer.

## Phase 15 (2026-12-13) — empty tile shell retired; declaration honest

Phase 12 kept `acceleration/tile_kernels.py` as an empty shell
because `primitives.kernels` declared it as the tile_mesh rung's
acceleration module and the availability census listed it. Diag
before (`scripts/probes/todo137_phase15_purge_diag.py`): shell
exports nothing, contributes zero discovered kernels, while the
tile kernel backend (`TileMeshKernelBackend`) lives in
`acceleration/bound_backends`.

- `primitives.kernels`: tile_mesh declaration repoints
  `tile_kernels` → `bound_backends` (the module that actually
  carries tile's kernel backend; `_acceleration("tile_mesh")`
  import side effect unchanged in kind).
- Deleted `acceleration/tile_kernels.py`; removed from the
  availability census `_KERNEL_MODULES`.
- Locks: grid-convention + triton-availability + momentum 31
  passed; rung-parity + backend-reach 32 passed. Ruff/pyright
  clean on changed source. Discovered-kernel count unchanged
  (9 before and after); tiled census still 3.
- Remaining: none. Every declared acceleration module now
  carries the kernel it declares.

## Phase 16 (2026-12-13) — package-root re-exports deleted; doc inventories aligned

AST scan (all `*.py` in computronium/tests/scripts/examples/packages):
zero imports of names through the package root — all 8 root-import
sites import submodules. The 34-name re-export layer in
`acceleration/__init__.py` had no in-tree consumer; canonical homes
are the defining submodules (`backends`, `compile`, `availability`,
`kernel_backend`, `core.utils.activations`).

- `acceleration/__init__.py` stripped to registration-only: the
  `KernelRegistry` binding call stays (submodule imports execute
  package init first — diag: 10 families / 80 entries before and
  after), all re-export imports and `__all__` deleted.
- Doc module inventories aligned with deleted surfaces (TODO137
  P10–P15): `docs/readme/acceleration.md` table (kernels.py,
  contrastive_kernels.py, tile_kernels.py rows out; bound_backends
  in; multi-GPU tile bullet out) + README regenerated via
  `build_readme.py` (readme-build lock green);
  `docs/api/acceleration.md` tree + Tile/Contrastive sections
  rewritten to bound-backend reality; both
  `kernel_backend_guide.md` copies' module list updated (kept
  byte-identical).
- Locks: backend-reach + attach + momentum + undefined-name +
  ratchet 49 passed; twin census 1 passed (still empty);
  readme-build + root-exports 3 passed. Ruff/pyright clean.
- Remaining (named, bounded): `kernel_backend_guide.md` protocol
  prose still describes the pre-P11 surface (`kernel_train_step`,
  `dispatch_train_step`, `set_model_ref`, bespoke `_resolve_model_
  activation`) that Phase 11 deleted — a guide rewrite to the
  bound-only protocol is its own pass. `docs/api/acceleration.md`
  feature prose (Dion/Fisher/3-factor claims) likewise predates
  the purge beyond the module inventory fixed here.

## Phase 17 (2026-12-13) — kernel docs rewritten to the bound-only protocol

Phase 16's named remainder: the prose. Diag before
(`scripts/probes/todo137_phase17_docs_diag.py`): 23 stale-term hits
across the three hand-maintained acceleration docs — the guide
described two trainer consumption routes, `kernel_train_step`,
`dispatch_train_step`, `_run_kernel_train_step`,
`_resolve_model_activation`, lazy `get_algorithm_kernels`
registration, three test files that no longer exist, and a MEP
triton toggle with Dion/Fisher/EP-settle ops; the API doc listed
deleted enum families (O1MEMORY, CONTRASTIVE), a wrong
`KernelRegistry.register` signature, root imports deleted in P16,
an `export.py` that never existed, and `CoreTrainer(use_kernel=…)`
examples for a trainer branch deleted in P11.

- `kernel_backend_guide.md` rewritten to the bound-only protocol
  (both copies byte-identical): current `KernelBackend` fields
  (incl. declared `supports_momentum`, `available`/
  `unavailable_reason`), explicit registration in
  `acceleration/__init__` + bound-rung dispatch arms, the one
  consumption route (`bind_system` → `finish_with_backend` →
  parity/momentum gates → composed system's own step), settle
  telemetry as `dict | None`, the real parity-lock set (§4 names
  the nine reference-parity locks + gate locks + reach/audit
  suites), MEP section reduced to Muon NS5 via `newton_schulz5`.
- `docs/api/acceleration.md`: protocol block gains `bind_system` +
  `supports_momentum`; `AlgorithmFamily` block corrected to the
  actual 12; `KernelRegistry` block corrected to real signatures
  (`register(family, hardware, cls)`, `get_best`, `list_for`/
  `list_all`) with submodule imports; Hebbian/SNN/MEP/EqProp
  sections rewritten to bound-step reality; Export Pipeline
  section replaced with its deletion note; Triton section reduced
  to `MEP_TritonOps.muon_orthogonalize` + `TritonEqPropOps.step`;
  CoreTrainer/mixed-precision sections replaced with the
  `finish_with_backend` request path; settle-telemetry and
  custom-kernel sections corrected (`register` arity, imports).
- `docs/readme/acceleration.md` rows aligned (hebbian/snn/ff/tp/
  pc/mep) + README regenerated (build lock green).
  `mep_kernels.py` class docstring corrected in passing.
- Locks: readme-build + MEP parity 4 passed; ruff clean.
  Diag after: 0 stale-term hits (deletion notices excluded by
  context window), guide copies identical.
- Remaining: none named in these docs. The diag's term list is
  the grep-level evidence, not a test — a docs-claims lock would
  be new machinery, not a purge item.

## Phase 18 (2026-12-13) — dead dispatcher/compile/registry machinery deleted

Consumer audit over the acceleration layer's remaining machinery
(diag: `scripts/probes/todo137_phase18_purge_diag.py`): the
`backends.py` dispatcher cluster (`AutoDispatcher`,
`KernelProfiler`, `BackendBenchmark`, `BackendDetector`,
`dispatch_kernel`, `profile_kernel`, `get_dispatcher`,
`enable_tf32`, `check_*_available`, `get_optimal_backend`) had zero
consumers outside its own module — selection is spec-declared via
`dispatch.finish_with_backend` since P11, never probed.
`compile.py` (torch.compile wrappers, `EqPropFunction`/
`EqPropTritonFunction`, settling-loop compiler) had zero importers
tree-wide; the bound steps supersede its autograd functions.
`KernelRegistry.get/get_best/get_best_for_shape` + autotune/
benchmark caches were called only by the dead dispatcher and one
autotune test; production dispatch reads coordinate arms, and the
registry's live surface is registration (`_backends` readers:
truth lock, audit census, conftest).

- `backends.py` → flags-only (`HAS_CUPY`, `TRITON_IMPORTED`
  probes preserved verbatim; 451 → 37 lines).
- Deleted `compile.py` whole (~640 lines).
- `KernelRegistry`: deleted `_instances`/autotune/benchmark caches
  and `get`, `get_best`, `get_best_for_shape`, `_benchmark_backends`,
  `_default_benchmark`, `_call_op`, `clear_autotune_cache`,
  `get_benchmark_results`, `clear_cache`. Kept: `register`, `has`,
  `list_for`, `list_all` over `_backends`. The `available`/
  `unavailable_reason` protocol declarations stay (truth lock
  asserts them); no backend currently declares unavailable.
- Tests: `TestKernelRegistryAutoTune` deleted with its API;
  `test_registered_backends_exist` kept on `list_for`.
- Docs: readme `backends.py` row corrected + README regenerated;
  API registry sketch/example corrected to the table surface.
- Locks: kernel-equivalence + truth + backend-reach + momentum +
  readme-build + undefined-name + ratchet 67 passed.
  Ruff/pyright clean. Diag after: zero refs to every deleted name,
  flags preserved (`TRITON_IMPORTED=True` here), registry still
  10 families.
- Remaining: none named in the acceleration machinery. `spec.py`
  checked and kept (live: registry/dispatch/status/primitives/
  algorithm specs).

## Phase 19 (2026-12-13) — salvage register for the Phase 18 deletions

Operator audit: is anything in the Phase 18 deletions significant
enough not to lose? Every deleted surface was re-examined against
what is live now (full register with per-item evidence:
`docs/archive/todo137_phase18_deleted/README.md`; snapshots +
branch `archive/todo137-phase18-deleted-machinery` @ `746aac7b`
preserve the code itself, mirroring the P12 launcher archive).

- **Restore candidate (one): `enable_tf32`** — a 6-line global TF32
  setter (`torch.backends.cuda.matmul.allow_tf32`,
  `set_float32_matmul_precision`). Verified not covered elsewhere:
  no global precision setter exists in the tree (the audit census
  instead requires each reference module to set precision locally).
  Tracked here rather than restored blind: it had zero callers, and
  restoring without a call site recreates dead code. First step
  when picked up: land it in `core/utils/device.py` beside the live
  `get_optimal_backend`, with an explicit call-site decision
  (experiment entrypoint vs opt-in util) and a test.
- **Archive-only, covered elsewhere:** EqProp autograd functions
  (maths = bound backend, parity-locked; shape untested + protocol
  mismatch + in-place backward — resurrection is new work, first
  step recorded in the archive README); torch.compile wrappers
  (generic); profiler/benchmark/dispatcher/autotune selection
  (superseded by spec-declared dispatch P11 + compile census);
  detector/checks (live twins/flags retained); registry instance
  cache + `available` guard (no backend declares unavailable;
  declaration still truth-lock asserted).
- Earlier phases' posture, for completeness: P12 launchers already
  archived (branch + snapshots); P13 standalone EqProp trainer is
  semantics-superseded (Adam trainer vs bound euclidean mirror —
  not salvageable as-is); P14 twins' maths lives in bound steps;
  P15 shell was empty; P16 re-exports had zero consumers; P17 was
  a docs rewrite. All remain git-recoverable.

## Phase 20 (2026-12-13) — enable_tf32 restored opt-in; unconditional wiring rejected on bench evidence

Executes the Phase 19 register's one restore candidate.
`enable_tf32` restored in `core/utils/device.py` (beside the live
twin `get_optimal_backend`), exported via `core/utils/__init__`,
semantics verbatim from the deleted `backends.py` version (CUDA-
guarded, matmul/cuDNN TF32 flags + `set_float32_matmul_precision`).
Hermetic test in `tests/unit/core/test_device.py` (flags +
precision both directions, no-op without CUDA, state restored).

Call-site decision, measured: the unconditional wiring (call at
`evaluate_cell` entry) was tried first and rejected — families
bench on pepita/cifar10 drifted on both rungs (reference
0.3129→0.3011, kernel 0.3228→0.2840) while digits cells were
unchanged. A global precision flip silently re-baselines every
recorded experiment cell, which is exactly what a salvage restore
must not smuggle in. The call was reverted (evaluate.py diff
empty); bench re-run confirms baseline val_acc restored
(pepita 0.3129/0.3228, eqprop 0.6194/0.6222). The util is opt-in:
callers that want TF32 enable it explicitly and own the numerics
change in their own measurements.

## Phase 21 (2026-12-13) — isolated dead functions in acceleration deleted

AST consumer audit over every module-level function/class in
`computronium/acceleration/` (diag:
`scripts/probes/todo137_phase21_purge_diag.py`): eight definitions
had no production or test caller and no internal caller (for
`contrastive_delta`, its only caller was itself dead) — definition
plus `__all__` were their whole reference set. Deleted:

- `contrastive_primitives`: `contrastive_delta`,
  `contrastive_hebbian_update`, `stdp_update` (the unit's remaining
  `batched_outer_product` / `spectral_norm_power_iteration` are
  production-live; the contrast/STDP maths lives in the bound
  EqProp/SNN steps). The now-unused `torch` import went with them
  (`Tensor` is annotation-only, `TYPE_CHECKING`).
- `grid.load_2d` — the store half of the convention is live; the
  load half was never called (kernels load inline) and sits outside
  the availability census's module list, so no census count moves.
- `kernel_backend.infer_algorithm_family` — name-substring family
  inference with zero callers; family is spec-declared (AGENTS.md:
  declared, never inferred), so the helper contradicted the rule it
  sat beside.
- `registry.list_by_axis` — zero callers (CLI/docs filtering is
  served by `all_specs`); `defaultdict` import went with it. The
  readme Registry API sketch dropped it; README regenerated.
- `triton_launch.triton_kernel_regime` — a static regime table with
  zero callers; regimes live in the kernels' own docstrings.
- `status._compile_states` — private helper no caller reached
  (`_coordinate_compiles` computes the same answer per coordinate).

Kept, verified live by the same audit: the P12-wired `*_triton`
launchers (called by their bound backends in-module),
`activation_name` (called by `activation_derivative`),
`pcalm_settle_loop` (compiled, used by the PCALM dynamics), and the
availability/status/matrix CLI chains (live via `main`).
Re-audit after: zero module-level definitions with no
production/internal/test consumer remain in the package.
- Locks: equivalence+truth+reach+momentum+readme-build+
  undefined-name+ratchet+availability+grid+ladder+rung-parity+
  hebbian-spec+fa-dispatch 128 passed; defect-audit+
  all-implementations+seven parity locks+attach 209 passed/75
  skipped; readme-snippet 1 passed. Ruff/pyright clean on changed
  source. Diag after: zero refs to every deleted name in
  `computronium/` + `tests/`. Net ≈ −200 lines. All eight are
  git-recoverable at this commit's parent.

## Phase 22 (2026-12-13) — KernelRegistry readers deleted; register-only table

Method-level consumer audit over every public method in the
acceleration package (107 methods; diag:
`scripts/probes/todo137_phase22_purge_diag.py`): all live except
the three `KernelRegistry` readers Phase 18 kept
(`has`/`list_for`/`list_all`). Qualified-reference counts: `has` 0
callers, `list_all` 0, `list_for` exactly 1 (a test). The actual
consumers already read `_backends` directly (truth lock, defect
audit, conftest) and `register` is the sole production call, so the
readers were a second surface over the same table. Deleted all
three; the one test caller (`test_kernel_equivalence.py`) now
enumerates `KernelRegistry._backends.get(family, {})` like the
other three sites. `KernelRegistry` is now exactly what its
docstring claims: `register` over `_backends`.
- Docs: `docs/api/acceleration.md` registry sketch rewritten to the
  register-only surface; its stale `KernelRegistry.get(...)`
  example (dead since Phase 18) now enumerates `_backends` too.
  Both kernel guides already carried no reader references.
- Locks: kernel-equivalence+truth+reach+momentum+undefined-name+
  ratchet 66 passed; defect-audit+all-implementations 183
  passed/75 skipped. Ruff/pyright clean on changed source. Diag
  after: zero refs to the three readers; `_backends` readers 4
  (the migrated test joins the existing three).

## Phase 23 (2026-12-13) — dead protocol methods get_memory_stats/get_settle_telemetry deleted

Qualified-call audit (`.name` counts, diag:
`scripts/probes/todo137_phase23_purge_diag.py`): the two
lowest-traffic `KernelBackend` protocol methods had zero production
callers. `get_memory_stats` was called once — by the truth lock's
dynamic leg; kernel-backend `get_settle_telemetry` was called
never (the same-named ontology-model method is a different class).
Most implementations were `return None` stubs; EqProp/PC/SNN stored
`_last_settle_telemetry` only for the getter. Deleted both methods
from the protocol and all eleven implementations, the dead
telemetry stores (EqProp ×2 assignments, SNN ×1, PC/eqprop/SNN
inits), and the two truth-lock tests whose subject was the stats
dict (the declarations they guarded — `memory_complexity` /
`complexity_verified` — stay, asserted by the capabilities lock).

- Docs: protocol sketches in `docs/api/acceleration.md` and both
  `kernel_backend_guide.md` copies corrected (identical again);
  the guide's settle/telemetry section and the API's Settle
  Telemetry section now state telemetry is the composed dynamics'
  `SettleTelemetry`, not a backend surface.
- Locks: truth+equivalence+settle-protocol+momentum+reach+
  undefined+eqprop/pc/snn parity 87 passed; rung-parity+fa/ff/
  hebbian/tp/backprop/attach parity 41 passed. Ruff/pyright clean.
- Remaining named, operator decision (not a purge item):
  `HardwareTarget` declares FPGA/CROSSBAR (and NEUROMORPHIC /
  OPTICAL / QUANTUM) with zero `.MEMBER` references, while
  `acceleration/__init__` registers every backend under every
  target. Trimming the declared axis to the selected
  {CPU, CUDA, TRITON} is a declaration decision, recorded here
  rather than taken unilaterally. (Taken in Phase 24 below on
  operator direction to continue.)

## Phase 24 (2026-12-13) — HardwareTarget trimmed to constructed targets

Reference audit (diag: `scripts/probes/todo137_phase24_purge_diag.py`):
production only ever constructs or probes CPU/CUDA/TRITON —
`kernel_config_of` sets CUDA-or-CPU, backends test
`config.hardware in {CUDA, TRITON}`, and nothing parses a member by
value. FPGA/NEUROMORPHIC/OPTICAL/CROSSBAR/QUANTUM had zero
references in `computronium/` + `tests/`; their only effect was
that `acceleration/__init__` registered every backend under targets
nothing can select (8 per family). Deleted all five members; the
enum now declares exactly the three constructed targets and the
registration table carries 3 targets × 10 families. The stale API
sketch (which listed CUPY/METAL/ANALOG instead) corrected to match.

- Locks: truth+equivalence+reach+momentum+undefined+ratchet+
  rung-parity+availability 91 passed. Ruff/pyright clean. Diag
  after: members `[cpu, cuda, triton]`, 3 targets/family, 10
  families; deleted members zero refs.

## Phase 25 (2026-12-13) — zero-reader protocol fields deleted

Attribute audit over the `KernelBackend` protocol (diag:
`scripts/probes/todo137_phase25_purge_diag.py`): eight declared
fields had no production reader — qualified `.field` reads and
string/getattr references tree-wide are zero for
`supported_dtypes`, `supports_autograd`, `requires_settle`,
`memory_complexity`, `complexity_verified`, `locality_level`, and
backend-level `available`/`unavailable_reason` (read only by the
truth lock; spec-level `available` on `ImplementationSpec` is a
different class and stays). Each field existed only as ~11 backend
assignments plus the protocol line. Deleted all eight from the
protocol and every backend (incl. the bound-rung subclasses);
`LocalityLevel` — referenced only as the deleted field's values —
went with it, enum and `__all__` entry included. The protocol now
declares `name` and `supports_momentum` (the latter live via the
attach gate's `getattr`, verified). The truth lock's capabilities
test lost its subject and was deleted with it; the bound-only lock
remains. (One scripted-deletion near-miss caught in diff review:
`ImplementationSpec.available` in `spec.py` was restored untouched.)

- Docs: protocol sketches in `docs/api/acceleration.md` and both
  `kernel_backend_guide.md` copies corrected; example backends
  trimmed to the live surface; `docs/BENCHMARKS.md` §2 intro now
  records the declarations as historical (rows unchanged).
- Locks: truth+equivalence+reach+momentum+undefined+attach+
  rung-parity+ladder+ratchet 94 passed. Ruff/pyright clean. Diag
  after: all six probed fields 0 refs, `LocalityLevel` 0 refs in
  `computronium/`+`tests/`, `supports_momentum` untouched (21).

## Phase 26 (2026-12-13) — dead KernelConfig fields and dead instance stores

Field/store audit (diag: `scripts/probes/todo137_phase26_purge_diag.py`):

- `KernelConfig.gamma` / `spectral_norm` / `use_autograd`: no
  construction site (production or test) passes them,
  `kernel_config_of` never sets them, and no backend reads
  `config.<field>` (the package's one `.spectral_norm` hit is an
  import line). Deleted fields + docstring lines.
- `self._config` stores in nine backend files (bound, eqprop, fa,
  ff ×2, hebbian, mep, pc, snn, tp): assigned in `__init__` and
  `initialize`, never loaded (per-file AST Load scan; no
  `getattr(self, "_config")` anywhere). Deleted both assignments
  per class; backprop's store stays (it reads
  `self._config.extra`). `_BoundSystemBackend.initialize` became
  an explicit no-op (its only statement was the dead store).
- SNN `self._num_steps` (assigned twice, read never) and
  `LinearView.in_features`/`out_features` (slots with no reader in
  any form) deleted.
- Near-miss caught by the FA parity lock, restored before commit:
  `LinearView.source` is read via `getattr(layer, "source", None)`
  in FA's bind (feedback-tensor lookup by parameter key) — a
  qualified-read scan cannot see it. `source` stays; the other
  deletions were re-verified against getattr/string access tree-wide.

- Docs: `KernelConfig` sketch in `docs/api/acceleration.md`
  corrected to the live field set.
- Locks: truth+equivalence+reach+momentum+undefined+snn/pc/
  eqprop/fa/ff/hebbian/tp/backprop/attach parity+ratchet+
  rung-parity+ladder 114 passed (first run: 4 FA parity failures
  from the `source` near-miss, green after restore). Ruff/pyright
  clean. Diag after: probed fields/stores 0 refs; backprop
  `self._config` loads=2 (kept).

## Phase 27 (2026-12-13) — dead KernelConfig.extra writes deleted

Key-flow audit (diag: `scripts/probes/todo137_phase27_purge_diag.py`):
`kernel_config_of` threaded fourteen keys into `extra`, but literal
reads across the acceleration package (helper call sites included,
e.g. `_cfg_float(config, "learning_rate", ...)`) cover only six —
`learning_rate`, `momentum`, `beta`, `max_steps`, `train_biases`,
`grad_clip`. The geometry keys (`input_dim`, `output_dim`,
`hidden_dim`, `num_layers`, `neurons_per_tile`, `tiles_per_layer`)
have no reader: since the bound-only purge, dims come from the
bound geometry, not config extras. `world_size`/`rank` had exactly
one tree-wide hit each — the write. Deleted all eight keys plus
the now-unused `geometry`/`hidden` locals in `kernel_config_of`;
no test read the dead keys (`extra["beta"]` stays locked by the
MEP parity lock). Private-method, class-attribute, module-constant,
and dead-instance-store audits over the package also ran clean
(the only flagged store is `LinearView.source`, live via getattr —
Phase 26).

- Locks: truth+momentum+reach+mep-parity+equivalence+attach+
  undefined+rung-parity 81 passed. Ruff/pyright clean.

## Phase 28 (2026-12-13) — dead dual-threaded fields KernelConfig.beta / SelectedRung.entrypoint deleted

Dataclass-field audit (diag: `scripts/probes/todo137_phase28_purge_diag.py`):
`ImplementationSpec` and `ParityTolerance` fields all have readers;
two fields elsewhere are written-but-never-read in production:

- `KernelConfig.beta`: `kernel_config_of` set both the field and
  `extra["beta"]` (the field arrived in Phase 6's NaN fix), but
  backends now read beta from `extra` (TP's `_cfg_float`) or from
  the bound system's dynamics/credit configs at bind — zero
  `config.beta` reads in the package. Deleted the field and the
  kwarg; beta threads via `extra` only. The MEP lock's threading
  test now asserts the extra key (its docstring records the
  field's history).
- `SelectedRung.entrypoint`: a pure mirror of the spec's
  reference/kernel entrypoint fields, set by both builders and
  read by one ladder-status assert. Deleted field + builder
  assignments + the assert (technology/resolution asserts stay).

Unused-parameter scan over the package found only protocol/API
signature parameters (`update_weights(lr)`, `make_factory` extra,
a triton constexpr) — kept, they are the declared surface, not
dead stores.

- Locks: mep-parity+ladder+truth+momentum+reach+equivalence+
  undefined+tp-parity+attach 82 passed. Ruff/pyright clean.

## Phase 29 (2026-12-13) — export surface aligned; internal constants privatized

Remainder sweep (diag: `scripts/probes/todo137_phase29_purge_diag.py`):
unused-local scan found one dead store in the package (TP
`_settle_layered` loop var `step`, never loaded — renamed
`_step`); unreachable-statement, unimported-module, and
baseline/fixture-drift scans all clean (baseline 7 = fixtures 7).
Export audit: `availability.__all__` omitted `fixtures` (17
external refs) and `kernel_backend.__all__` omitted `heavy_ball` /
`clip_global_norm` (33/17 refs); added all three (sibling modules
already list their launchers/helpers — the apparent TP/HAS_TRITON
gaps were scanner artifacts of conditional definitions).
`coordinate.NULL_PLASTICITY` and `status.BENCH_DIR` had zero
external references — internal constants under public names,
renamed `_NULL_PLASTICITY` / `_BENCH_DIR`.

- Locks: tp-parity+ladder+availability+truth+momentum+reach+
  undefined 75 passed; rung-parity+attach 26 passed. Ruff/pyright
  clean.

## Phase 30 (2026-12-13) — overclaimed protocol backward deleted

Coverage audit (diag: `scripts/probes/todo137_phase30_purge_diag.py`):
direct-impl counts per protocol method — initialize/bind_system 11,
train_step 12, forward 9 backends (+autograd Function classes),
update_weights 9, backward 1 (Backprop only; the other two direct
impls are autograd Function classes, a different protocol).
Polymorphic `backend.backward(...)` production calls: 0 — the sole
caller is Backprop's own `train_step` via `self.backward`, plus the
defect audit's concrete-method lock. Deleted `backward` from the
`KernelBackend` protocol; Backprop's concrete implementation stays
(live internal path + audit lock). `forward` stays declared: the
attach gate calls it polymorphically inside its try/except, so it
is a live gate surface even though the bound trio does not
implement it (gate detaches them, logged — behavior unchanged).
`ParityTolerance` fields verified live via `assert_parity`.

- Docs: protocol sketches/bullets/example in
  `docs/api/acceleration.md` and both guide copies corrected.
- Locks: truth+backprop-parity+reach+undefined 42 passed;
  defect-audit 33 passed. Ruff/pyright clean.

## Phase 31 (2026-12-13) — overclaimed protocol update_weights deleted

Same coverage audit, next method (diag:
`scripts/probes/todo137_phase31_purge_diag.py`): `update_weights`
is implemented by 9 of 12 backend classes (TP declares at
`_apply_updates`; the bound trio trains through the pipeline) and
polymorphic production calls are zero — FA and Backprop call it via
`self` in their own `train_step`, and the momentum lock drives
seven families' concrete seams directly. Deleted the protocol
declaration; every concrete implementation stays.

Retained deliberately, named: the seven seam-only implementations
(PC/SNN/Hebbian/FF/PEPITA/MEP/EqProp) have no production caller —
their train_steps apply updates inline — but they are the momentum
lock's tested surface (manual heavy-ball arithmetic per family).
Deleting them means migrating that lock to train_step-level
arithmetic (the nine parity locks already cover the behaviour
end-to-end); recorded as the remainder decision for a later phase
rather than taken inside a protocol-honesty change.

- Docs: protocol sketches/bullets/example in
  `docs/api/acceleration.md` and both guide copies corrected.
- Locks: momentum+truth+reach+equivalence+undefined+attach 62
  passed. Ruff/pyright clean.

## Phase 32 (2026-12-13) — seam-only update_weights implementations deleted

Resolves the Phase 31 remainder. Caller audit (diag:
`scripts/probes/todo137_phase32_purge_diag.py`): the seven
retained implementations (EqProp/PC/SNN/Hebbian/FF/PEPITA/MEP)
had zero production callers — their `train_step`s apply updates
inline via `heavy_ball`; the only caller anywhere was the
momentum lock's seam test. Coverage: all seven families'
reference-parity locks pin momentum=0.9 multi-step trajectories
against the composed reference step. Deleted the seven
implementations and the seam test (+ `_CASES`/`_backend` helpers;
`_layer`/`_expected` stay for TP's `_apply_updates` case, which
is live internal logic). FA/Backprop `update_weights` stay —
production self-calls in their own `train_step`s.

- Locks: momentum (remaining cases)+seven parity locks+truth+
  reach+equivalence+undefined 62 passed. Ruff/pyright clean.
  Diag after: 2 `.update_weights(` call sites (FA/Backprop self).

## Phase 33 (2026-12-13) — salvage register for Phases 21-32 deletions

Operator audit, mirroring Phase 19: is anything deleted in
Phases 21–32 significant enough not to lose? Re-examined against
the live tree (full register:
`docs/archive/todo137_phases21_32_deleted/README.md`; snapshots of
all 24 touched files + branch
`archive/todo137-phases21-32-deleted` @ `96d69d6f` preserve the
code itself). Verdict: **no restore candidates.**

- Covered elsewhere (live twins verified by diag
  `todo137_phase33_salvage_diag.py`): seam maths → inline
  `heavy_ball` in train_steps + parity locks; settle telemetry →
  ontology `SettleTelemetry`; `tl.load` inline in kernels;
  beta → `extra`/bound configs; spectral norm →
  `core/utils/activations.spectral_normalize`; spec-level
  `available` retained; substrates untouched (different namespace).
- Vestigial by construction: declarations with zero readers
  (P25 fields), never-constructed config fields/keys (P26/P27),
  pure mirrors (P28), overclaimed protocol methods (P30/P31),
  unselected enum members (P24), name-inference helper (P21).
- Earlier phases unchanged: P12/P18 archives stand; P20's
  `enable_tf32` restore stands.

## Phase 34 (2026-12-13) — duplicated config-extra helpers consolidated

Duplication census (diag: `scripts/probes/todo137_phase34_purge_diag.py`):
the module-level `_cfg_int`/`_cfg_float`/`_cfg_str` helpers were
byte-identical copies in up to four backend files (FA/FF/MEP/TP),
and the nested `_num`/`_text` closures were duplicated inside
EqProp's and PC's `initialize`. Consolidated into
`kernel_backend.py` beside `heavy_ball`/`clip_global_norm`:
`cfg_int`/`cfg_float`/`cfg_str` (config-taking, coercive — bodies
verbatim) and `extra_float`/`extra_str` (dict-taking,
isinstance-filtered — the closures' exact semantics). Per-file
copies deleted (24 call sites repointed); `_render` in
availability/status checked and kept (different functions).

- Locks: fa/ff/pepita/mep/tp/eqprop/pc parity+momentum+truth+
  reach+equivalence+undefined 63 passed. Ruff/pyright clean.
  Diag after: each helper defined exactly once, in
  `kernel_backend.py`; nested `_num`/`_text` defs 0.

## Phase 35 (2026-12-13) — _extract_layers dedup; bound trio gains forward

Two findings (diag: `scripts/probes/todo137_phase35_purge_diag.py`):

- `_extract_layers` was the same one-line
  `return linear_views(geometry)` method copied into nine backend
  classes. Deleted all nine copies; call sites use `linear_views`
  directly (the shared helper they all already imported).
- The bound trio (FastWeight/PCALM/TileMesh) had no `forward`:
  `finish_with_backend` attaches them gate-free (harness arms
  worked), but the experiment attach gate calls
  `backend.forward(probe_x)` polymorphically — missing method
  meant detach-to-reference in the evaluate path, the same gap
  Phase 8 fixed for SNN. `_BoundSystemBackend.forward` now
  delegates to the bound system's forward, returning
  `(logits, [])`. Probed on real tile/pcalm/fast_weight factory
  systems: `_kernel_matches_reference` passes forward+step parity
  for all three (their step is the composed step itself).

- Locks: reach+truth+momentum+equivalence+rung/attach parity+
  undefined+all nine parity locks 99 passed. (4 failures in a
  tile-keyword sweep are pre-existing `test_validation_all`
  native-tile loss assertions — verified failing at base
  `c9285429` without these changes.) Ruff/pyright clean.
  Diag after: `_extract_layers` copies 0; trio `forward` present.

## Phase 36 (2026-12-13) — dead MEP seam deleted; bind/plain-stack/batched-outer dedup

Four findings (diag: `scripts/probes/todo137_phase36_purge_diag.py`):

- `MEPKernelBackend._apply_gradient` had zero callers tree-wide; the live
  `_apply_weight_grads`/`_apply_bias_grads` pair superseded it (and it
  applied `add_` where the pair subtracts). Deleted.
- `_plain_stack_ok` was byte-identical in the EqProp and SNN backends.
  Moved to `kernel_backend.plain_stack_ok(system, num_layers)`; both copies
  deleted, call sites pass `len(self._layers)`.
- `bind_system` was the same five lines in six backends and the same shape
  in TP/MEP under different layer-attribute names; EqProp additionally
  captures device/dtype. `_LinearBoundBackend` in `kernel_backend` now owns
  it (`_layers_attr` ClassVar names the attribute, `_on_bind` is the
  pre-adoption hook); nine classes inherit, eight copies deleted. Backprop
  keeps its own (no reference adoption). MEP's transition_modules rationale
  moved into the base docstring.
- `_fa_batched_outer_kernel` / `_tp_batched_outer_kernel` were
  byte-identical Triton kernels. One definition (`batched_outer_kernel`)
  now lives in `grid.py`; both modules alias it, so census/fixture paths
  are unchanged. The grid-convention census pin drops 3→2 AST-defined
  tiled kernels and accepts bare helper calls from `grid.py`'s own kernel.

Kept look-alike: `LinearView.source` reads zero via attribute syntax but is
read via `getattr(layer, "source", None)` in FA's `_bind_reference`.

- Locks: momentum+truth+reach+rung/attach parity+undefined+triton
  availability/defect audit+FA dispatch+all nine parity locks 145 passed
  (1 census-pin failure fixed as above); full `tests/acceleration/` 264
  passed/75 skipped. Ruff/pyright clean. Diag after: `_apply_gradient` 0
  refs; `_plain_stack_ok` 0 refs; `bind_system` defined only in
  protocol+base (+backprop/bound variants); one `batched_outer_kernel`
  definition.

## Phase 37 (2026-12-13) — config extraction dedup; internal constants privatized

Four findings (diag: `scripts/probes/todo137_phase37_purge_diag.py`):

- The `credit_cfg`/`dynamics_cfg` extraction pair
  (`getattr(getattr(system, "credit", None), "config", None)`) was copied
  into seven `_bind_reference` methods. Shared `credit_config` /
  `dynamics_config` helpers in `kernel_backend` now own it (FA/PEPITA's
  whole-credit extraction stays — different shape).
- The `initialize` device/dtype preamble (hardware CUDA-or-TRITON →
  `self._device`/`self._dtype`, three spellings incl. two
  `ruff: ignore[literal-membership]` sites) was copied into ten backends.
  Shared `device_dtype_of(config)` in `kernel_backend`; the ignores died
  with the copies.
- Eight per-module Triton flags wore two public naming schemes
  (`TRITON_IMPORTED_*` / `HAS_TRITON_*`) with zero external references —
  module-local launcher guards in public dress (P29 precedent). All are
  now `_HAS_TRITON`, dropped from `__all__`; two test docstrings that
  named the old flags reworded.
- `dispatch.PROMOTED_STATUSES` and `availability.BASELINE_PATH` likewise
  internal-only (zero external refs incl. `scripts/`) → `_`-prefixed,
  dropped from `__all__`.

Kept look-alikes: `TritonEqPropOps._init_triton` / `MEP_TritonOps._init_muon`
(called via `cls.`), `backends.TRITON_IMPORTED` (imported by
`triton_kernels`), and the P36 `attr_refs=1` methods (each verified to have
its one internal `self.` caller).

- Locks: momentum+truth+reach+rung/attach parity+undefined+triton
  availability/defect audit+FA dispatch+grid convention+all nine parity
  locks 153 passed. Ruff/pyright clean. Diag after: old flag names 0 refs;
  extraction/preamble lines survive only inside the shared helpers.

## Phase 38 (2026-12-13) — raw extra access migrated; flatten idiom deduped; dead spec field deleted

Three findings (diag: `scripts/probes/todo137_phase38_purge_diag.py`):

- Backprop/Hebbian/SNN still read `config.extra` raw
  (`float(extra.get(...))` with `# type: ignore[arg-type]`) instead of the
  P34 shared helpers. All 12 sites migrated to
  `cfg_str`/`extra_float` (+ new filtered `extra_bool` for backprop's
  `train_biases`); the type-ignores died with the copies. Producers write
  typed values (`coordinate.py` casts), matching the already-canonical
  PC/EqProp extractions.
- The flatten idiom (`x.view(x.size(0), -1) if x.dim() > 2`, block and
  ternary spellings) repeated at 14 sites in 9 files. Shared
  `flatten_batch` in `kernel_backend` owns it.
- `ImplementationSpec.evidence_ids` (a "# Future hooks" field) was never
  set or read anywhere — its declaration was the tree's only occurrence.
  Deleted.

Kept look-alikes: `KernelReport.detail` / `Regression.was` /
`Regression.detail` / `RungStatus.compiles` — zero external readers but
read in their own files (report rendering, status `asdict` tables).

- Locks: momentum+truth+reach+rung/attach parity+undefined+triton
  availability/defect audit+FA dispatch+grid convention+all nine parity
  locks 153 passed. Ruff/pyright clean. Diag after: raw `extra.get` in
  acceleration 0 sites (survives only inside the shared helpers);
  `evidence_ids` 0 refs.

## Phase 39 (2026-12-13) — bind/train-step fragment helpers consolidated

Four findings (diag: `scripts/probes/todo137_phase39_purge_diag.py`):

- The geometry activation scan (first relu/tanh/silu/gelu layer in
  `geometry._layers`) was copied into five `_bind_reference` methods
  (TP/EqProp/Hebbian/MEP feed the name to `get_activation`, PC stores the
  name). Shared `geometry_activation_name` in `kernel_backend`.
- The credit-type guard (`str(getattr(credit_cfg, "credit_type", ""))
  != "<family>"`) repeated in six `_bind_reference` methods. Shared
  `credit_type_is`.
- The class-target idiom (`y.argmax(-1) if y.dim() > 1 else y`) repeated
  at four train-step sites. Shared `class_target`.
- The accuracy idiom (`(logits.argmax(-1) ==
  target).float().mean().item()`) repeated at ten train-step sites.
  Shared `accuracy_of`.

Considered and kept: the `x.to(device=self._device, dtype=self._dtype)` +
`flatten_batch` pair (14 sites) — two trivial calls; a combined helper
would need device/dtype plumbing for no semantic gain.
`ImplementationSpec` fields all have readers (P38's `evidence_ids` was the
only dead one).

- Locks: momentum+truth+reach+rung/attach parity+undefined+triton
  availability/defect audit+FA dispatch+grid convention+all nine parity
  locks 153 passed. Ruff/pyright clean. Diag after: each idiom survives
  only inside its shared helper (1 site each).

## Phase 40 (2026-12-13) — twin launchers unified; dead parameter plumbing deleted

Three findings (diag: `scripts/probes/todo137_phase40_purge_diag.py`):

- `fa_batched_outer_triton` / `tp_batched_outer_triton` were byte-identical
  launchers modulo the (P36-deduped) kernel alias. Shared
  `launch_batched_outer` in `grid.py` (caller-guarded eager fallback stays
  in the wrappers); both public wrappers keep their names — parity locks
  monkeypatch them per module. Orphaned `grid_2d` imports in fa/tp died
  with the copies.
- TP's convergence plumbing was dead end-to-end: `initialize` read
  `convergence_threshold`/`convergence_start` into attrs, `_settle_cfg`
  passed them into `_settle_layered` params documented "Unused (kept for
  API compatibility)" on an internal method with one caller. Params, cfg
  keys, config reads, and attrs all deleted.
- `make_factory(extra_params=...)` was accepted and documented but never
  read (the inner factory forwards `**extra` unfiltered). Parameter,
  docstring block, and all 20 algorithm-factory call-site lines deleted;
  forwarding behavior unchanged.

Kept: the feedback-projection kernels/launchers (FA vs TP bodies differ —
loop structure and messages), `_init_acts` EqProp/PC (activation
application differs: module call vs Triton launcher).

- Locks: momentum+truth+reach+rung/attach parity+undefined+triton
  availability/defect audit+FA dispatch+grid convention+all nine parity
  locks 153 passed; targeted FA/TP/reach re-run after import cleanup 29
  passed. Ruff/pyright clean on touched files (1 pre-existing algorithms
  pyright error verified at base). Diag after: `extra_params` 0 refs;
  one `launch_batched_outer`.

## Phase 41 (2026-12-13) — feedforward loop deduped into forward_acts

One finding (diag: `scripts/probes/todo137_phase41_purge_diag.py`):

- The feedforward activation loop (layer call, activation between layers,
  collect acts) was copied into six methods: FA `forward`, FF
  `_forward_layers`, PEPITA `_forward_layers`, EqProp `_init_acts`, MEP
  `forward`, Hebbian `forward` (the last behind a vestigial
  `hasattr(self, "_activation")` guard — `__init__` always defines it).
  Shared `forward_acts(x, layers, activation)` in `kernel_backend` takes
  the stack and activation explicitly.

Kept variants: Backprop `forward` (collects pre/post separately), PC
`_init_acts` (Triton launcher per layer), SNN/TP settle loops.
Considered and kept: the shared `_momentum`/`_velocity`/`_grad_clip`
window in several `initialize` methods (four trivial assignments
interleaved with per-backend fields and `_lr`/`_learning_rate` divergence
— a base helper would not reduce net lines honestly); FF/PC
`_train_step_reference` shared windows (frontier fragments of different
maths). `ParityTolerance` fields verified alive (read in `parity.py`
gates); the package has no dead locals.

- Locks: momentum+truth+reach+rung/attach parity+undefined+triton
  availability/defect audit+FA dispatch+grid convention+all nine parity
  locks 153 passed. Ruff/pyright clean. Diag after: `hasattr` guard 0
  sites; loop survives only in genuinely different algorithms.

## Phase 42 (2026-12-13) — register_module dead parameter deleted

One finding (diag: `scripts/probes/todo137_phase42_purge_diag.py`):

- `registry.register_module(module_name, docstring, ...)` never read its
  `docstring` parameter (exports are built from submodule imports only).
  All 21 algorithm `__init__.py` callers passed `__doc__` — 20 of them a
  literal "No docstring." placeholder. Same dead-parameter class as P40's
  `extra_params`: parameter, docstring entry, and the 21 call-site lines
  deleted.

Audits run clean: extra-key flow (`kernel_config_of` writes vs backend
reads — every written key read; read-only keys `activation`/`lr`/
`step_size`/`spike_threshold` are deliberate test/override channels
defaulted in production). Considered and kept: the ~52
`float/int(getattr(cfg, ...))` config-object extractions in
`_bind_reference` methods — the config objects are already fetched
centrally (P37), per-key defaults are each backend's vocabulary, and a
`float_of` rename would add indirection without semantic centralization
(the `or`-guarded producer sites in `coordinate.py` differ anyway).

- Locks: momentum+truth+reach+rung/attach parity+undefined+triton
  availability/defect audit+FA dispatch+grid convention+all nine parity
  locks 153 passed. Ruff/pyright clean; all 21 algorithm packages import
  clean. Diag after: `docstring` param 0 refs; `__doc__` passes 0.

## Phase 43 (2026-12-13) — bound guards hoisted to base; stale docstring corrected

Two findings (diag: `scripts/probes/todo137_phase43_purge_diag.py`):

- The unbound/unaligned guard (raise with hardcoded class name) was copied
  at 18 sites: aligned form (`_reference_aligned`) in TP/EqProp/FA/FF/
  PEPITA/Hebbian/PC/MEP/SNN train steps and forwards, layers form in
  FA/FF/PEPITA/Hebbian forwards. `_require_aligned()` / `_require_bound()`
  on `_LinearBoundBackend` now own both, interpolating
  `type(self).__name__` (the form `bound_backends` already used).
  Backprop keeps its own `_require_bound` (not a base subclass) with the
  same interpolation.
- `kernel_backend`'s module docstring pointed at a binding table that no
  longer exists (``families.BINDINGS`` / ``families.register_all`` —
  neither module nor function). Registration actually lives in
  ``acceleration/__init__.py``'s explicit `_register_standard_kernels`
  table; the docstring now names it.

- Locks: momentum+truth+reach+rung/attach parity+undefined+triton
  availability/defect audit+FA dispatch+grid convention+all nine parity
  locks 153 passed. Ruff/pyright clean. Diag after: aligned-guard message
  survives only in the base (1 site); stale doc refs 0.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-12 | drafted | F7 residual scoped: gate at `evaluate.py:128`, plain-SGD `update_weights` in `backprop_kernels.py:195`, euclidean semantics in `ontology/update/__init__.py:900`. |
| 2026-12-12 | implemented + benchmarked | `2f35bab6`: `supports_momentum` declared on `KernelBackend` protocol (default False) + backprop backend; heavy-ball buffers mirror `EuclideanUpdate` (weights clipped in `train_step`, buffer accumulates, biases same buffer unclipped, zero re-init on shape/device divergence); `kernel_config_of` threads `momentum` euclidean-only; attach gate refuses non-euclidean outright and detaches momentum on incapable backends. Locks: 5-step momentum trajectory parity (`test_backprop_step_parity_lock`), gate detach/attach/refuse (`test_attach_parity_lock`); acceleration+lock suites 407 passed. Benchmark (`scripts/probes/todo137_kernel_momentum_bench.py`, digits CUDA): momentum0.9 kernel attaches explicit and auto; ep8 kernel 1.01s vs reference 1.90s, val_acc identical 0.9139; momentum0 kernel anchor unchanged. Residual: other kernel families still refuse momentum until each declares support. |
| 2026-12-12 | Phase 2: remaining families declare at seams | `b69f13ce`: shared `heavy_ball` helper; FA/PC/SNN/Hebbian/FF/PEPITA/MEP buffer their existing update seams and declare `supports_momentum`; bound backends declare by construction. Seam locks `test_kernel_momentum_lock.py` 10/10 (manual heavy-ball arithmetic per family + `apply_contrast` buffer names + refusal set); acceleration suites 417 passed. Benchmark honesty: pepita/FA/FF/PC real cells still fall back at step parity — verified pre-existing at momentum=0, so attach there waits on step parity (TODO38), not momentum. EqProp/TP/Tile/DFA/O1/contrastive variants still refuse. |
| 2026-12-13 | Phase 3: DFA/TP/O1 declare at seams | `6123d198`: DFA `update_weights`, TP `_apply_updates` (weights only), O1MemoryEPv2 `_apply_gradient` buffer via shared `heavy_ball` and declare `supports_momentum`; refusal lock now EqProp+Tile only. Reasons recorded in Phase 3 (EqProp inner kernel is Adam; Tile delegate missing tree-wide; contrastive variants have no KernelConfig path). Momentum+attach locks 21 passed, regression suites 54 passed, pyright clean on changed files. |
| 2026-12-13 | Phase 4: TP composes + attaches at momentum 0.9 | Legality: `target_inversion` added to `PREDICTIVE_SETTLING_CREDITS` (single source) — TP's declared composition was void, so the Phase 3 declaration had no cell. Bound TP kernel mirrors the reference settle + transpose credit (dynamics knobs, `feedback_scale`, geometry activation, `learning_rate`, global clip, free-settle `forward`); legacy path/fallbacks unchanged. Diag: cosine 0.896 → 1.0, max_abs 1.8e-12. Families bench: tp/digits rung=kernel 1.05s vs 1.25s reference, val_acc identical 0.0806 ep2; FA/FF/PC/PEPITA still attach. Locks: new `test_tp_reference_parity_lock`; momentum+attach+TP 22 passed, legality/search-space/backend-reach/audit/triton/system-spec 67+46+34 passed, pyright clean. Remaining refusals/unreachable named with first steps in Phase 4 (EqProp/Tile/contrastive refuse; DFA/O1 no arm; SNN/Hebbian zero reference step; MEP kernel NaN). |
| 2026-12-13 | Phase 5: Hebbian bound mirror + gate zero-step fix | Bound Hebbian kernel adopts geometry activation + `a_plus`/`a_minus`/credit clip; rate-STDP step mirrored weights-only (equal starting gains → both steps identically zero, forward exact). `_compare_deltas` now passes identical zero steps (cosine undefined at zero norm read as mismatch); zero-vs-nonzero still refuses, locked. Diag forward cosine 0.8008 → 1.0. Families bench: hebbian/digits rung=kernel 0.53s vs 0.66s reference, val_acc identical 0.1056 ep2; FA/FF/PC/TP/PEPITA still attach. Locks: new `test_hebbian_reference_parity_lock` + gate zero-step lock; momentum+hebbian+attach 23 passed, backend-reach green, pyright clean. Refusals sharpened in Phase 5 (SNN RNG-dependent parity; MEP NaN bisect first). |
| 2026-12-13 | Phase 6: MEP beta fix + bound mirror with routing | `kernel_config_of` threads credit beta onto the `KernelConfig.beta` field (was extra-only; field default 0.0 made beta-dividing backends NaN on composed attaches). Bound MEP kernel mirrors nudged-output autograd (weights clipped, biases per `train_biases` unclipped, heavy ball) and adopts the routing law (ψ step + modulate); attach gate's reference step now engages plasticity for joint systems. Diag bitwise exact (was NaN; beta-fix-only legacy cosine 0.125). Families bench: mep/digits rung=kernel 0.38s vs 0.62s reference; val_acc 0.3722 vs 0.3639 ep2 (batch-order RNG from gate probe + Gumbel draws; step parity bitwise on identical batches). Locks: new `test_mep_reference_parity_lock` (gradient step, routing step by manual seeded arithmetic, beta threading); mep+momentum+attach 25 passed, backend-reach/attach/triton 39 passed, ruff/pyright clean. |
| 2026-12-13 | Phase 7: EqProp bound mirror, declares momentum | Bound EqProp kernel mirrors the substrate-kernel settle (bottom-up + top-down relaxation, per-step output nudge) under the bound dynamics' driver (chunked-compiled boundary checks / eager per-step + energy clamp), then the contrast `(free − nudged)/β/batch` weights-only with global clip + heavy ball; `supports_momentum = True` (refusal set now Tile only), spec note corrected. Alignment refused for recurrent geometry, settle momentum, `credit_norm ≠ none`, non-digital substrates (legacy Adam path). Diag: forward cosine 0.340 → max_abs 3e-08, step cosine 0.031 → 1.0 (max_abs 7.5e-09). Families bench: eqprop/digits rung=kernel 1.39s vs 2.05s reference; val_acc 0.6222 vs 0.6194 ep2 (one-sample accumulated float divergence; probe-batch parity cosine 1.0); all other bench families still attach. Locks: new `test_eqprop_reference_parity_lock` (both drivers pinned, 2-step heavy ball); eqprop+momentum+attach+backend-reach+triton 54 passed, defect-audit+all-implementations 191 passed/75 skipped, ruff/pyright clean on changed source. Remaining: Tile legacy (delegate missing, registry-only), contrastive variants (no cell path), DFA/O1 (no arm), SNN (RNG-dependent parity). |
| 2026-12-13 | Phase 8: SNN bound mirror + gate RNG replay | Bound SNN kernel mirrors the layerwise LIF settle and timing-asymmetric STDP (eligibility traces, Bernoulli(sigmoid(x)) first-layer draws, weights-only clip + heavy ball) and gains a `forward` (legacy had none — gate detached on sight). Gate `_rng_snapshot`/`_rng_restore`: probe snapshots ambient CPU+CUDA RNG before the reference side and restores before the kernel side, so stochastic steps compare like-for-like (factory cell: unmatched draws cosine 0.979, replayed 1.0). Diag: forward max_abs 0, step identically zero both sides on digits (zero rasters at starting gains); nonzero-spike factory mirror exact under replay. Families bench: snn/digits rung=kernel 2.86s vs 4.69s reference, val_acc identical 0.1611 ep2; all other families still attach. Locks: new `test_snn_reference_parity_lock` + gate replay lock; snn+momentum+attach+backend-reach+triton 54 passed, ruff/pyright clean. Remaining refusals have no reachable cell: Tile legacy (registry-only), contrastive variants (no caller), DFA/O1 (no arm) — disposition is cleanup/documentation, not parity. |
| 2026-12-13 | Phase 9: residual disposition locked | Tile legacy seam made honest (`_tile_algo` initialized; unbound calls raise RuntimeError; bound `update_weights` applies raw lr·g by parameter name, unknown names refuse atomically — the fictional `apply_weight_updates` delegate is gone); contrastive variants measured non-attachable (no bind/train surface, no momentum declaration on any of the ten classes); arm enumeration over 13 coordinates locks that no arm selects DFA/O1/legacy-Tile (DFA coordinate → FA arm, tile_mesh → bound TileMesh). Locks in `test_kernel_momentum_lock.py`; momentum+attach 28 passed, backend-reach/truth/audit/all-implementations 235 passed/75 skipped, triton-availability 14 passed; ruff/pyright clean. TODO137 closed: every family attaches at momentum 0.9 or is locked unreachable-by-design. |
| 2026-12-13 | Phase 10: purge — wire in or delete | Deleted TileKernelBackend/TileShardedBackend, O1MemoryEPv2KernelBackend, contrastive_kernels + variant plumbing, dfa_kernels/DFAKernelBackend, O1MEMORY/*_CONTRASTIVE families, get_algorithm_kernels shim (~3,600 lines); dfa/tp/tile harness kernels rewired to bound finish_with_backend (tp/tile steps dict-exact vs reference). Suites: momentum+attach+truth+triton 48 passed, backend-reach+rung-parity 41 passed, audit+all-implementations 190 passed/75 skipped; ruff/pyright clean on changed source. Remaining named surface: dual-use unbound modes + launcher-gated availability (next purge phase). |
| 2026-12-13 | Phase 11: purge — unbound modes + launcher-gated availability | Deleted `set_model_ref` + every legacy standalone branch on all eleven dual-use backends (layers only via `bind_system`; unbound/unaligned `train_step` raises RuntimeError), ThreeFactorKernelBackend (unregistered), FF/PEPITA lockstep rung + bespoke kernel_train_step surfaces (trainer branch deleted), EqProp numpy-Adam cluster, TP bespoke DTP cluster, MEP legacy EP cluster; `finish_with_backend` detaches unaligned mirrors at attach (pc/eqprop factories compose recurrent geometries — recorded in backend-reach); deleted `resolve_available_rung` compile probe, all 21 harness `is_available()` probes, `kernel_availability`, `kernel_available`/Checker compat (availability remains reporting census). Diag before/after clean; families bench all nine rung=kernel at momentum 0.9 (pepita/cifar10 9.01s vs 40.25s, val_acc 0.3094 vs 0.3129; digits families at/above Phase 8 class). Suites: parity locks 13, momentum/truth/backprop/trainer 40, acceleration 291 passed/75 skipped, backend-reach/rung/all-impl 199 passed; ruff/pyright clean. Net ≈ −3,600 lines. Remaining: unwired triton launchers as census compile surface (TODO36). |
| 2026-12-13 | Phase 12: launchers wired in or deleted | Operator choice wire (#2): FA/TP/Hebbian-plain/PC-prediction (autograd wrapper)/FF-goodness (autograd wrapper)/PEPITA-delta@B (FA launcher)/SNN-LIF (constant-current variant)/PCALM-fused (eager branch, in-place dual persistence)/EqProp-tanh-step/Muon-NS5 (via newton_schulz5) launched by production bound steps, counting locks per family; deleted PC error+contrastive, FF contrastive, PEPITA modulation+contrastive, Hebbian 3-factor+contrastive+Oja branch, SNN STDP pair, tile 7+3 launchers (module shell kept), complex 2 kernels, layered/fisher/ep-settle/dion ops — no bound-step counterpart. Census 17→7 fixtures, tiled census 13→3, spec files deleted with kernels. Diag 32 kernels/1,698 lines → 533, zero→all production-launched. Suites: locks 71, acceleration 233/75 skipped, audit+all-impl+trainer+equiv 194/79 skipped, PCALM dynamics green (3 pre-existing config failures verified at base). Bench all nine rung=kernel (pepita/cifar10 11.85 vs 42.01s); focused pc 4.79 vs 5.57 (analytic backward). TODO137 closed: no remaining named surface. |
| 2026-12-13 | Phase 13: standalone EqProp trainer cluster deleted | Deleted `acceleration/kernels.py` whole (1,021 lines: EqPropKernel numpy/CuPy Adam trainer, EqPropKernelBPTT, compare_memory_autograd_vs_kernel, duplicated activations wrappers, CUDA-path import side effect) + TritonEqPropOps step_layered_cupy_torch/step_linear_cupy/step_linear/clear_cache/_torch_cache (only caller was EqPropKernel); `tanh_deriv` → `core/utils/activations.py` canonical home; test_memory_o1/TestCuPyEquivalence/linear-cupy tests deleted with surfaces, verify_backend repointed to backends, audit census 9→7 uncalled. Pre-existing ratchet failure fixed in untouched fa probe (SLF001 spellings, baseline 0 unchanged). Suites: kernels/eqprop-parity/momentum 22, triton/equivalence/audit 41+2 skipped, backend-reach/attach/ratchet 28, undefined-name 10; ruff/pyright clean. Bench all nine rung=kernel at momentum 0.9 (eqprop 1.40 vs 2.36s; pepita/cifar10 11.71 vs 43.27s). TODO137 closed, no named remainder. |
| 2026-12-13 | Phase 14: uncalled contrastive twins deleted | Deleted the 7 audit-census torch twins in `contrastive_primitives.py` (lif_step, phase_encode, conductance_matmul, forward_forward_goodness, pepita_error_modulation, target_propagation_target, predictive_coding_inference_step, ~190 lines) + acceleration/__init__ re-exports; maths lives in bound steps (P12 counting locks). Audit UNCALLED now empty (census lock forbids caller-free twins). Suites: twin census 1 passed, nine parity locks+backprop+momentum+ratchet+undefined-name 51 passed; ruff/pyright clean. Bench all nine rung=kernel momentum 0.9, val_acc identical to P13. No remaining surface anywhere in TODO137 scope. |
| 2026-12-13 | Phase 15: empty tile shell retired | `tile_kernels.py` empty shell deleted; `primitives.kernels` tile_mesh declaration repoints to `bound_backends` (home of TileMeshKernelBackend), availability census drops it. Discovered kernels 9 before/after, tiled census still 3. Suites: grid+availability+momentum 31 passed, rung-parity+backend-reach 32 passed; ruff/pyright clean. Every declared acceleration module now carries its kernel. |
| 2026-12-13 | Phase 16: root re-exports deleted; doc inventories aligned | AST scan: zero package-root name consumers tree-wide. `acceleration/__init__.py` → registration-only (34-name re-export layer deleted; registry 10 families/80 entries unchanged). Doc inventories fixed at source: readme table (kernels/contrastive/tile rows out, bound_backends in) + README regenerated (build lock green), api tree + Tile/Contrastive sections rewritten, both kernel_backend_guide copies updated. Suites: backend-reach/attach/momentum/undefined/ratchet 49, twin census 1 (empty), readme+root-exports 3; ruff/pyright clean. Remaining named: kernel_backend_guide protocol prose (pre-P11 surface) + api feature prose — own pass. |
| 2026-12-13 | Phase 17: kernel docs rewritten to bound-only protocol | `kernel_backend_guide.md` rewritten (both copies identical): current protocol fields, explicit registration + dispatch arms, bind→finish_with_backend→parity/momentum gates, real parity-lock set, MEP reduced to Muon NS5. `docs/api/acceleration.md` corrected: AlgorithmFamily (12 actual), KernelRegistry signatures, submodule imports, Hebbian/SNN/MEP/EqProp sections, Export section deletion note, CoreTrainer sections replaced with finish_with_backend path. Readme rows aligned + README regenerated; mep docstring fixed. Diag 23→0 stale hits (deletion-context aware); readme-lock + MEP parity 4 passed. No named remainder in these docs. |
| 2026-12-13 | Phase 18: dead dispatcher/compile/registry machinery deleted | `backends.py` → flags-only (HAS_CUPY/TRITON_IMPORTED probes verbatim; AutoDispatcher/KernelProfiler/benchmark/dispatch cluster had zero consumers); `compile.py` deleted whole (zero importers); KernelRegistry → registration table (get/get_best/get_best_for_shape + autotune/benchmark caches deleted, kept register/has/list_for/list_all); autotune test deleted with API; readme row + API registry sketch corrected, README regenerated. Suites 67 passed (equivalence/truth/reach/momentum/readme/undefined/ratchet); ruff/pyright clean. Diag zero refs to deleted names. spec.py audited live, kept. |
| 2026-12-13 | Phase 19: salvage register + P18 archive | Operator audit of P18 deletions: one restore candidate (`enable_tf32`, not covered elsewhere — tracked in plan with first step, needs a call-site decision before restoring dead-code-free), all else archive-only with covered-elsewhere evidence (EqProp autograd shape untested/protocol-mismatched, maths in bound backend; profiler/autotune superseded by declared dispatch + census). Preserved P12-style: branch `archive/todo137-phase18-deleted-machinery` @ `746aac7b` + snapshots/resurrection register in `docs/archive/todo137_phase18_deleted/`. Docs-only; no code change. |
| 2026-12-13 | Phase 20: enable_tf32 restored opt-in | Salvaged `enable_tf32` → `core/utils/device.py` (+ `core.utils` export, hermetic test). Unconditional `evaluate_cell` wiring tried and rejected on bench evidence (pepita val_acc drifted both rungs: ref 0.3129→0.3011, kernel 0.3228→0.2840; digits unchanged) — reverted, baseline numerics re-confirmed. Util is opt-in; callers own the precision change. Archive register updated. |
| 2026-12-13 | Phase 21: isolated dead functions deleted | AST audit over `computronium/acceleration/`: 8 definitions with zero prod/test/internal callers (`contrastive_delta`/`contrastive_hebbian_update`/`stdp_update`, `grid.load_2d`, `infer_algorithm_family`, `registry.list_by_axis`, `triton_kernel_regime`, `status._compile_states`) deleted with their `__all__`/import residue; readme Registry sketch corrected + README regenerated. Re-audit: zero isolated definitions remain (P12 launchers, `activation_name`, `pcalm_settle_loop`, CLI chains verified live). Suites 128 + 209 passed/75 skipped + snippet 1; ruff/pyright clean; diag zero refs. |
| 2026-12-13 | Phase 22: KernelRegistry readers deleted | Method-level audit (107 public methods): every method live except `KernelRegistry.has`/`list_for`/`list_all` (0/1/0 qualified callers; consumers already enumerate `_backends`). Deleted all three; sole test caller migrated to `_backends.get(...)`; API sketch + stale `KernelRegistry.get` example corrected. Suites 66 + 183 passed/75 skipped; ruff/pyright clean; diag zero refs. |
| 2026-12-13 | Phase 23: dead protocol methods deleted | Qualified-call audit: `KernelBackend.get_memory_stats`/`get_settle_telemetry` had 0 production callers (1 test call / 0). Deleted both from protocol + all 11 implementations, EqProp/PC/SNN `_last_settle_telemetry` dead stores, and the 2 truth-lock stats tests (declarations `memory_complexity`/`complexity_verified` stay). API + both guide copies corrected. Suites 87 + 41 passed; ruff/pyright clean; diag zero refs in acceleration. Remainder recorded: `HardwareTarget` declared-but-unselected members (operator decision). |
| 2026-12-13 | Phase 24: HardwareTarget trimmed | Audit: only CPU/CUDA/TRITON ever constructed/probed (FPGA/NEUROMORPHIC/OPTICAL/CROSSBAR/QUANTUM 0 refs, no value parsing); deleted 5 members, registry now 3 targets × 10 families; stale API sketch (CUPY/METAL/ANALOG) corrected. Suites 91 passed; ruff/pyright clean. Resolves Phase 23's recorded operator-decision remainder. |
| 2026-12-13 | Phase 25: zero-reader protocol fields deleted | Attribute audit: `supported_dtypes`/`supports_autograd`/`requires_settle`/`memory_complexity`/`complexity_verified`/`available`/`unavailable_reason`/`locality_level` had 0 prod readers (qualified + string/getattr scans; backend `available` truth-lock-only, spec `available` untouched); deleted from protocol + all backends, `LocalityLevel` enum with them, truth-lock capabilities test deleted. Protocol now `name` + `supports_momentum`. Docs/BENCHMARKS corrected. Suites 94 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 26: dead config fields/stores deleted | `KernelConfig.gamma`/`spectral_norm`/`use_autograd` (never constructed/read), dead `self._config` stores in 9 backends (backprop's live store kept), SNN `_num_steps`, `LinearView.in_features`/`out_features` deleted. Near-miss restored pre-commit: `LinearView.source` is live via FA bind `getattr` (parity lock caught it). Suites 114 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 27: dead extra writes deleted | Key-flow audit: 8 of 14 `kernel_config_of` extra keys (`input_dim`/`output_dim`/`hidden_dim`/`num_layers`/`neurons_per_tile`/`tiles_per_layer`/`world_size`/`rank`) had 0 acceleration readers; deleted keys + unused geometry locals. Private-method/class-attr/constant/store audits clean. Suites 81 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 28: dead dual-threaded fields deleted | `KernelConfig.beta` (0 accel readers; beta lives in `extra`/bound configs) and `SelectedRung.entrypoint` (pure spec mirror, 0 prod readers) deleted with builder/test residue; beta threading lock now asserts extra. `ImplementationSpec`/`ParityTolerance` fields all live; unused-param scan = protocol signatures only. Suites 82 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 29: export surface aligned | TP dead loop var renamed; `fixtures`/`heavy_ball`/`clip_global_norm` added to their modules' `__all__`; internal-only `NULL_PLASTICITY`/`BENCH_DIR` privatized. Unreachable/unimported/baseline-drift scans clean. Suites 75 + 26 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 30: protocol backward deleted | Coverage audit: `backward` implemented only by Backprop (sole prod caller = its own `train_step` self-call; 0 polymorphic calls); deleted protocol declaration, concrete impl kept. `forward` stays (gate calls it polymorphically). Docs sketches corrected. Suites 42 + defect-audit 33 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 31: protocol update_weights deleted | Coverage audit: 9/12 impls (TP/bound trio lack it), 0 polymorphic prod calls (FA/Backprop self-call; momentum lock drives concrete seams). Protocol declaration deleted; impls retained as the lock's tested seam — migration recorded as remainder. Suites 62 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 32: seam-only update_weights impls deleted | 7 impls (EqProp/PC/SNN/Hebbian/FF/PEPITA/MEP) had 0 prod callers — train_steps apply inline; momentum parity locks pin 0.9 trajectories end-to-end. Deleted impls + seam test/helpers (TP `_apply_updates` case kept). Resolves P31 remainder. Suites 62 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 33: salvage register P21-32 | Operator audit: no restore candidates in P21-32 deletions — every surface covered by live twin (inline heavy_ball, SettleTelemetry, tl.load, extra beta, spectral_normalize) or vestigial-by-construction. Archived P19-style: branch `archive/todo137-phases21-32-deleted` @ `96d69d6f` + 24 snapshots + register. Diag verifies absence/twins/snapshots; undefined-name 10 passed. |
| 2026-12-13 | Phase 34: duplicated helpers consolidated | Byte-identical `_cfg_int`/`_cfg_float`/`_cfg_str` copies (≤4 files) + nested `_num`/`_text` closures (EqProp/PC) moved to shared `kernel_backend.cfg_*`/`extra_*` beside `heavy_ball`; 24 call sites repointed, copies deleted. Suites 63 passed; ruff/pyright clean; diag single-definition. |
| 2026-12-13 | Phase 35: _extract_layers dedup + bound forward | 9 identical `_extract_layers` one-liners deleted (call sites use shared `linear_views`); `_BoundSystemBackend.forward` delegates to bound system — probe: gate passes forward+step parity on tile/pcalm/fast_weight factory systems (was detach-on-sight in evaluate path, cf P8 SNN). Suites 99 passed; 4 tile-keyword failures pre-existing at base. |
| 2026-12-13 | Phase 36: dead seam + bind/plain-stack/batched-outer dedup | Deleted dead `MEPKernelBackend._apply_gradient` (0 refs, wrong-sign `add_` vs live pair's `sub_`); `_plain_stack_ok` → shared `kernel_backend.plain_stack_ok`; `bind_system` ×8 copies → `_LinearBoundBackend` base (`_layers_attr`/`_on_bind` hooks, nine classes inherit); identical FA/TP batched-outer Triton kernels → one `grid.batched_outer_kernel`, both modules alias (census paths unchanged; grid-convention pin 3→2). Locks 145 passed + full acceleration 264 passed/75 skipped; ruff/pyright clean. |
| 2026-12-13 | Phase 37: config-extraction dedup + privatized constants | `credit_config`/`dynamics_config` helpers replace ×7 copied extraction pairs; `device_dtype_of` replaces ×10 initialize preambles (3 spellings, 2 ruff-ignores died); 7 Triton flags (`TRITON_IMPORTED_*`/`HAS_TRITON_*`) → module-local `_HAS_TRITON`, `PROMOTED_STATUSES`/`BASELINE_PATH` → `_`-prefixed, all dropped from `__all__` (0 external refs). Locks 153 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 38: extra-access migration + flatten dedup + dead field | 12 raw `extra.get` sites (backprop/hebbian/snn, 12 type-ignores) → `cfg_str`/`extra_float`/`extra_bool` shared helpers; flatten idiom ×14 sites → `flatten_batch`; dead `ImplementationSpec.evidence_ids` field deleted (sole occurrence was its declaration). Locks 153 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 39: fragment helpers consolidated | `geometry_activation_name` (×5 scan copies), `credit_type_is` (×6 guards), `class_target` (×4), `accuracy_of` (×10) → shared `kernel_backend` helpers; device+flatten pair considered and kept. Locks 153 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 40: twin launchers + dead plumbing | FA/TP batched-outer launchers → shared `grid.launch_batched_outer` (wrappers/guards/monkeypatch surfaces kept); TP convergence config plumbing deleted end-to-end (params were documented unused); `make_factory(extra_params)` dead parameter + 20 call-site lines deleted. Locks 153 passed; ruff/pyright clean (1 pre-existing algorithms error at base). |
| 2026-12-13 | Phase 41: feedforward loop dedup | Six copied activation loops (FA/FF/PEPITA/EqProp/MEP/Hebbian, incl. vestigial hasattr guard) → shared `forward_acts`; backprop pre/post variant kept. Locks 153 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 42: register_module dead param | `docstring` parameter (never read) deleted with its doc entry and all 21 `__doc__` call-site lines (20 literal "No docstring."); extra-key flow audit clean, float-of extraction considered and kept. Locks 153 passed; ruff/pyright clean. |
| 2026-12-13 | Phase 43: bound guards to base + docstring fix | 18 copied unbound/unaligned guards → `_require_aligned`/`_require_bound` on `_LinearBoundBackend` (type-name interpolation); stale `families.BINDINGS` docstring corrected to the real `__init__` registration table. Locks 153 passed; ruff/pyright clean. |
| 2026-12-13 | closed by TODO138 | Frozen at Phase 43 (1,466 lines, 42 phases, 44 progress rows) — growth pattern no longer tracks well as a plan file. Successor `TODO138.md` collects the deferred backlog (KernelRegistry resolution first), carries forward the diag-first/wire-or-delete/locks discipline, and records closed non-goals. |

## Closed (2026-12-13) — frozen; successor TODO138

TODO137 is closed at Phase 43. The file is frozen as the historical
record (1,466 lines, 42 phases): the bound-only kernel protocol,
momentum-complete attachment, and the P21–P43 purge waves are done and
lock-verified. Remaining surfaces found along the way — the write-only
`KernelRegistry` census, deferred extraction/loop dedup decisions, and
`__all__` hygiene — are collected, prioritized, and re-scoped in
`TODO138.md`; no further phases append here.
