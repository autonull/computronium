# TODO137 Phases 21–32 — deleted surfaces archive

Salvage audit at operator request (2026-12-13): is anything deleted
in TODO137 Phases 21–32 significant enough that losing it would
matter? Answer recorded in `TODO137.md` Phase 33 (salvage register):
**no restore candidates** — every deletion was verified at deletion
time (per-phase diag probes in `scripts/probes/todo137_phase*_purge_diag.py`)
to have zero production callers, and each surface is either covered
by a live twin or was vestigial. This archive mirrors the Phase 19
register so the covered-vs-lost judgment stays auditable.

1. **Git branch** `archive/todo137-phases21-32-deleted` at
   `96d69d6f` (Phase 20 tip, the last commit before Phase 21).
   Full tree context. Restore any file with
   `git show archive/todo137-phases21-32-deleted:<path>`.
2. **Snapshots in `snapshots/`** (`*.py.txt`, pre-Phase-21 contents
   of every `computronium/`+`tests/` file touched by Phases 21–32).
   The `.txt` extension keeps repo AST censuses from scanning them.

| Phase | Deleted symbols | Disposition |
|---|---|---|
| P21 | `contrastive_delta`, `contrastive_hebbian_update`, `stdp_update` | Maths live in bound EqProp/SNN steps (parity-locked); the primitives' other two functions retained |
| P21 | `grid.load_2d` | Kernels load inline (`tl.load` in fa/pcalm/etc.); `store_2d` half retained |
| P21 | `infer_algorithm_family` | Family is declared (backend `name`, spec id), never inferred — the helper contradicted the rule |
| P21 | `registry.list_by_axis` | Grouping trivial over `all_specs()`; zero callers |
| P21 | `triton_kernel_regime` | Static table; regimes live in kernel docstrings |
| P21 | `status._compile_states` | Duplicate of `_coordinate_compiles` |
| P22 | `KernelRegistry.has`/`list_for`/`list_all` | Readers enumerate `_backends` directly (4 sites) |
| P23 | `KernelBackend.get_memory_stats` (protocol + 11 impls) | Zero prod readers; memory honesty now carried by BENCHMARKS measurements + `complexity_verified`'s successor state in docs. Truth-lock legs deleted with it |
| P23 | `KernelBackend.get_settle_telemetry` (protocol + 11 impls), EqProp/PC/SNN `_last_settle_telemetry` stores | Ontology `SettleTelemetry` (`core/local_learning/settling.py`) is the live telemetry surface |
| P24 | `HardwareTarget` FPGA/NEUROMORPHIC/OPTICAL/CROSSBAR/QUANTUM | Never constructed/probed; substrates are a different namespace (untouched — `core/substrates/`, analog domains) |
| P25 | Protocol fields `supported_dtypes`/`supports_autograd`/`requires_settle`/`memory_complexity`/`complexity_verified`/`available`/`unavailable_reason`/`locality_level` + `LocalityLevel` enum | Declarations only, zero readers; spec-level `available` retained |
| P26 | `KernelConfig.gamma`/`spectral_norm`/`use_autograd` | Never constructed/read; leak/spectral knobs live on dynamics configs / `core/utils/activations.spectral_normalize` |
| P26 | Dead `self._config` stores (9 backends), SNN `_num_steps`, `LinearView.in_features`/`out_features` | Stores never loaded; widths read off `weight.shape`. (`LinearView.source` restored pre-commit — live via FA `getattr`) |
| P27 | 8 dead `KernelConfig.extra` writes (`input_dim` … `world_size`/`rank`) | Dims come from the bound geometry; live keys retained |
| P28 | `KernelConfig.beta` field, `SelectedRung.entrypoint` | Beta threads via `extra` (TP) / bound configs; entrypoint mirrored the spec fields |
| P29 | (renames/additions only) | `_NULL_PLASTICITY`/`_BENCH_DIR` privatized; `__all__` gaps filled; TP `_step` loop var |
| P30 | Protocol `backward` | 1 impl (Backprop, self-called); concrete impl retained |
| P31 | Protocol `update_weights` | 9 impls, 0 polymorphic prod calls; concrete impls retained at the time |
| P32 | 7 seam-only `update_weights` impls (EqProp/PC/SNN/Hebbian/FF/PEPITA/MEP) + momentum seam test | Train_steps apply inline via `heavy_ball`; all 7 parity locks pin momentum=0.9 trajectories end-to-end |

Saved 2026-12-13 at operator request, so the salvage judgment above
stays checkable against the deleted code itself. Earlier phases
(P12 launchers, P18 machinery incl. the P20-restored `enable_tf32`)
keep their own archives/registers.
