# TODO137 Phase 12 — deleted launcher archive

Saved 2026-12-13 at operator request, in case the deleted kernels are
resurrected later to make the remaining families fully triton-wired.

## Where the code lives (two copies)

1. **Git branch** `archive/todo137-phase12-deleted-launchers` at
   `11a990ea` (Phase 11 tip, the last commit before Phase 12 deletions).
   Full tree context: kernels, wrappers, fixtures, spec tests, all as
   they were. Restore any file with
   `git show archive/todo137-phase12-deleted-launchers:<path>`.
2. **Snapshots in this directory** (`*.py.txt`, pre-Phase-12 contents):
   the seven source files that contained deleted kernels, plus the
   five spec-test files that tested them (`tests/`). The `.txt`
   extension keeps repo AST censuses from scanning them.

Deletion commits on the Phase 12 path: `be650d7b` (hebbian),
`4fca67b1` (pc), `8661b108` (ff/pepita + spec files),
`cab49836` (snn), `85454416` (tile/complex/triton_ops).

## What was deleted and why (all: no bound-step counterpart)

Bound steps since Phases 4–8 are *autograd mirrors* of the composed
references, or manual mirrors of different rules than these kernels
encode. Wiring a kernel whose maths differs changes the trained
algorithm and fails step parity — resurrection means reconciling the
kernel's rule with the composed reference's rule first, then wiring.

| File (snapshot) | Deleted symbols | Why no counterpart |
|---|---|---|
| `pc_kernels.py.txt` | `_pc_error_update_kernel`, `_pc_contrastive_update_kernel` | Classic PC inference equation / local contrastive rule; bound settle is layered synchronous relaxation + goodness autograd |
| `ff_kernels.py.txt` | `_ff_contrastive_update_kernel`, `_pepita_error_modulation_kernel`, `_pepita_contrastive_update_kernel` | Local FF/PEPITA rules; bound steps differentiate scalar objectives (goodness / modulated second pass). PEPITA modulation kernel computes a weight-shaped delta, bound step needs per-sample `delta @ B` |
| `hebbian_kernels.py.txt` | Oja branch of `_hebbian_update_kernel`, `_three_factor_hebbian_kernel`, `_contrastive_hebbian_kernel` | Bound credit rejects homeostatic scaling, has no modulator, single-phase |
| `snn_kernels.py.txt` | `_stdp_update_kernel`, `_contrastive_stdp_kernel`, `_stdp_phase_delta` | Adjacent-pair STDP correlations; bound credit uses exponential timing traces × endpoint rasters |
| `tile_kernels.py.txt` | all 7 kernels + `tile_activity_update`/`tile_prediction`/`tile_contrastive_update` wrappers | Bound tile step is autograd backprop over block matmuls. Two launchers were also buggy (prediction stride indexing; contrastive arg order/sign) — fix before any reuse |
| `triton_kernels.py.txt` | `_layered_step_kernel` (+`step_layered_cupy`), `_ep_settle_kernel` (+`ep_settle`), `_fisher_kernel` (+`fisher_whiten`), `dion_update` | No LayerNorm-FFN block in bound settles; Fisher `sqrt(F+λ)` ≠ reference `sqrt(F)+ε` |
| `complex_substrate.py.txt` | `_complex_tanh_kernel`, `_complex_matmul_kernel` | Methods never launched them; matmul kernel is one program per element (slower than 4 cuBLAS products) with a batch-guard bug (`pid_b >= BLOCK_K`) |

## To resurrect one

1. Take the kernel + wrapper from the branch/snapshot.
2. Reconcile its maths with the current composed reference rule
   (the Phase 12 mapping notes in `TODO137.md` Phase 12 record the
   exact divergences per family).
3. Re-add: wrapper with torch fallback + contiguous hardening,
   availability fixture (+baseline entry), GPU_TESTED row if
   unfixtured, spec/rung-parity test, counting lock in the family
   parity-lock file, grid-census count if tiled via `grid.tile_2d`.
4. Re-run the families bench (`scripts/probes/todo137_kernel_families_bench.py`).
