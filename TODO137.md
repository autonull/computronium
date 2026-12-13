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

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-12 | drafted | F7 residual scoped: gate at `evaluate.py:128`, plain-SGD `update_weights` in `backprop_kernels.py:195`, euclidean semantics in `ontology/update/__init__.py:900`. |
| 2026-12-12 | implemented + benchmarked | `2f35bab6`: `supports_momentum` declared on `KernelBackend` protocol (default False) + backprop backend; heavy-ball buffers mirror `EuclideanUpdate` (weights clipped in `train_step`, buffer accumulates, biases same buffer unclipped, zero re-init on shape/device divergence); `kernel_config_of` threads `momentum` euclidean-only; attach gate refuses non-euclidean outright and detaches momentum on incapable backends. Locks: 5-step momentum trajectory parity (`test_backprop_step_parity_lock`), gate detach/attach/refuse (`test_attach_parity_lock`); acceleration+lock suites 407 passed. Benchmark (`scripts/probes/todo137_kernel_momentum_bench.py`, digits CUDA): momentum0.9 kernel attaches explicit and auto; ep8 kernel 1.01s vs reference 1.90s, val_acc identical 0.9139; momentum0 kernel anchor unchanged. Residual: other kernel families still refuse momentum until each declares support. |
| 2026-12-12 | Phase 2: remaining families declare at seams | `b69f13ce`: shared `heavy_ball` helper; FA/PC/SNN/Hebbian/FF/PEPITA/MEP buffer their existing update seams and declare `supports_momentum`; bound backends declare by construction. Seam locks `test_kernel_momentum_lock.py` 10/10 (manual heavy-ball arithmetic per family + `apply_contrast` buffer names + refusal set); acceleration suites 417 passed. Benchmark honesty: pepita/FA/FF/PC real cells still fall back at step parity — verified pre-existing at momentum=0, so attach there waits on step parity (TODO38), not momentum. EqProp/TP/Tile/DFA/O1/contrastive variants still refuse. |
| 2026-12-13 | Phase 3: DFA/TP/O1 declare at seams | `6123d198`: DFA `update_weights`, TP `_apply_updates` (weights only), O1MemoryEPv2 `_apply_gradient` buffer via shared `heavy_ball` and declare `supports_momentum`; refusal lock now EqProp+Tile only. Reasons recorded in Phase 3 (EqProp inner kernel is Adam; Tile delegate missing tree-wide; contrastive variants have no KernelConfig path). Momentum+attach locks 21 passed, regression suites 54 passed, pyright clean on changed files. |
