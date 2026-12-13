# TODO137 Phase 18 — deleted machinery archive

Salvage audit at operator request (2026-12-13): is anything in the
Phase 18 deletions significant enough that losing it would matter?
Answer recorded in `TODO137.md` Phase 19 (salvage register). Summary:
one trivial item is a restore candidate (`enable_tf32`, tracked
there); everything else is either covered by a live surface or was
vestigial/unverifiable. This archive exists so the covered-vs-lost
judgment stays auditable, mirroring the Phase 12 launcher archive.

1. **Git branch** `archive/todo137-phase18-deleted-machinery` at
   `746aac7b` (Phase 17 tip, the last commit before Phase 18
   deletions). Full tree context. Restore any file with
   `git show archive/todo137-phase18-deleted-machinery:<path>`.
2. **Snapshots in this directory** (`*.py.txt`, pre-Phase-18
   contents): `backends.py` (parent version; the live file is now
   flags-only, 37 lines), `compile.py` (deleted whole),
   `kernel_backend.py` (parent version; registry block lines
   154–446 carried the deleted selection machinery). The `.txt`
   extension keeps repo AST censuses from scanning them.
3. **Tests deleted with the API**: `TestKernelRegistryAutoTune` in
   `tests/integration/test_kernel_equivalence.py` (parent version in
   the branch — it tested only `get_best_for_shape` caching).

| Snapshot | Deleted symbols | Disposition |
|---|---|---|
| `backends.py.txt` | `AutoDispatcher`, `dispatch_kernel`, `get_dispatcher`, `_DEFAULT_DISPATCHER` | Superseded by spec-declared `finish_with_backend` (P11); operated on unbound instances — the architecture it needs is gone |
| `backends.py.txt` | `KernelProfiler`, `BackendBenchmark`, `BackendType` | Superseded (compile census in `availability.py`, validation tracks, probe benches); `select_best_backend` only ever benchmarked the first candidate — vestigial |
| `backends.py.txt` | `BackendDetector`, `get_optimal_backend` (backends.py's) | Live twin retained: `core/utils/device.py::get_optimal_backend` |
| `backends.py.txt` | `enable_tf32` | **Restore candidate** — the one item not covered elsewhere (no global TF32 setter in tree). Tracked in TODO137 Phase 19; restoring without a call site would recreate dead code, so it waits for a call-site decision |
| `backends.py.txt` | `check_cupy_available`, `check_triton_available` | Diagnostic strings; the flags (`HAS_CUPY`, `TRITON_IMPORTED`) are retained |
| `compile.py.txt` | `EqPropFunction`, `EqPropTritonFunction` | Unique shape only: autograd.Function over a duck-typed `model.settle(...)` protocol. Untested (zero importers), protocol doesn't match today's settle surfaces, Triton backward updated params in-place inside `backward()`. Maths = bound EqProp backend's parity-locked settle+contrast. Resurrection = protocol adaptation + parity lock, i.e. new work |
| `compile.py.txt` | `compile_model`, `compile_model_with_preset`, `CompileMode`, `compile_context`, `mark_dynamic`, `_CompileCache`, `_FnWrapper` | Generic `torch.compile` wrappers; presets served the deleted EqPropFunction path |
| `compile.py.txt` | `compile_settling_loop` | `torch.compile(settling_fn)` wrapper; bound settles compile via their dynamics drivers |
| `kernel_backend.py.txt` | `KernelRegistry.get` (+`_instances` cache, `available` guard) | Instance cache for the dead dispatcher; no backend declares `available=False` (verified at parent). Declaration + reason still asserted by the truth lock |
| `kernel_backend.py.txt` | `get_best`, `get_best_for_shape`, `_benchmark_backends`, `_default_benchmark`, `_call_op`, autotune/benchmark caches, `clear_autotune_cache`, `get_benchmark_results`, `clear_cache` | Benchmark-driven selection, superseded by declared dispatch; `_default_benchmark` guessed dummy dims — vestigial |

Saved 2026-12-13 at operator request, so the salvage judgment above
stays checkable against the deleted code itself.
