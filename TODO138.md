# TODO138 — acceleration kernel layer: reconsolidation after TODO137

## Why

TODO137 closed at Phase 43 with 1,466 lines, 42 phase sections and 44 progress
rows. Its purge waves (P21–P43) left the kernel layer bound-only: one binding
base, one home per shared helper, no registration table, no standalone modes.
This file replaced that open-ended log with a finite backlog.

**Status: closed.** All six items (10–15) are executed or closed with recorded
rationale; five in `a32b9660`, the census rule for `grid` in `b2c710c1`. Each
was a defect the audit's own evidence named, not a style preference.
Package: 6,961 lines over 12 backends.

## Done when

- [x] Items 10–15 are executed or closed with recorded rationale.
- [x] Gate battery stays green (momentum, truth, reach, rung/attach parity,
      undefined-name, triton availability, defect audit, grid convention, plus
      the nine family parity locks — 126 + 65 tests at close), and
      `tests/acceleration` stays green (265 passed / 75 skipped; 13 in the
      availability file after its two new locks).

## Open work

None. A new item here means a new audit found evidence; do not re-list a
closed row.
## Closed record (executed in this file)

| # | item | resolution |
|---|---|---|
| 1 | `KernelRegistry` write-only in production | deleted with its `__all__` entry and package-import registration side effect (`1539cc7f`); truth lock enumerates `*KernelBackend` classes in defining modules; twin censuses dropped the verified-empty bound subtraction; equivalence test resolves classes directly; 3 docs updated. 67 passed. |
| 4 | `dynamics_type` guards copied in 6 `_bind_reference` methods | `dynamics_type_is` in `kernel_backend`; EqProp's unique `credit_norm` guard stays inline (`280b50be`). |
| 7 | 7 `__all__` names with zero external refs (`KernelFixture`, `discover_kernels`, `record_baseline`, `SelectedRung`, `RungStatus`, `technology_of`, `activation_name`) | dropped from `__all__`; names kept for internal/CLI use. `pcalm_settle_loop` → `_pcalm_settle_loop` (ontology imports only the compiled bundle). |
| 8 | 5 one-line `_match_*` predicates in `matrix.py` | inline lambdas in `_FILTER_FUNCS`. |
| 9 | bound-trio guard message lacked the base's tail | both raises now carry `call bind_system(system) first`; messages match the base form. |
| 2 | ~52 `float/int(getattr(cfg, key, default))` extractions | closed as-is: config objects are fetched centrally (`credit_config`/`dynamics_config`); rename-only helpers add indirection without semantic gain. |
| 3 | `initialize` optimizer window (`_momentum`/`_velocity`/`_grad_clip`/`_reference_aligned`) | closed as-is: net-neutral (P41 evidence); `_lr`/`_learning_rate` divergence is internal to one file each. |
| 5 | device+flatten pair (14 sites) | closed as-is: two trivial calls; a combined helper needs device/dtype plumbing. |
| 6 | feedback-projection kernels (FA/TP/PC) | closed as-is: bodies verified unequal (P40). |
| 10 | `contrastive_primitives.spectral_norm_power_iteration` dead (twin-name collision hid it from P21) | deleted with its `__all__` entry (`a32b9660`); module docstring trimmed to the live primitive. `stability.spectral_norm` keeps the same-named function the activation and constraint paths import. |
| 11 | FA "Supports spectral norm" stale doc claim | line removed from `docs/api/acceleration.md`; spectral normalization is the activation path's, as P26 left it. |
| 12 | `KernelConfig.extra` comment listed 26 keys (10 read) and claimed a validation that does not exist | replaced with the real channel — "read only through the `cfg_*`/`extra_*` accessors; unread keys are inert", which no table can contradict; the docstring's nonexistent `**kwargs` corrected to `extra` (`a32b9660`). |
| 13 | `triton_rung_available("tp")` answered `True` on an empty report set (P27 fallback inside the branch meant to replace it) | TP has fixture rows for both kernels; empty family answers `False`; census closed by fixtures, not an allowlist (`GPU_TESTED` dropped); baseline re-recorded from measurement, 9/9 compile (`a32b9660`, probe `scripts/probes/todo138_item13_tp_rung_diag.py`). |
| 14 | orphan `# Future hooks` comment labelled `tags` | comment removed; `tags` sits with the self-documentation fields it belongs to. |
| 15 | `grid` escapes `_KERNEL_MODULES`, so its kernels are counted under two alias names and its two inlined helpers under none | closed as decided (`b2c710c1`): adding `grid` cannot work — `tile_2d`/`store_2d` are device helpers with no launch site and no buildable fixture, so they would need an allowlist row, the vacuous count item 13 deleted. Docstring states the rule; `test_the_shared_kernel_module_is_covered_by_its_alias_rows` pins it (both aliases resolve to one fixtured object; Hebbian's fixtured kernel inlines both helpers). Probe `scripts/probes/todo138_item15_grid_census_diag.py`. |

## Non-goals (closed — do not re-litigate)

- The bound-only protocol itself (no standalone/unbound modes) stays.
- `ParityTolerance` fields; `LinearView.source`; `_init_triton`/`_init_muon`
  (`cls.` callers); report DTO fields (`KernelReport.detail`,
  `Regression.was`/`detail`, `RungStatus.compiles`); `spec.py` kept whole
  (TODO137 P18).
- Read-only extra keys (`activation`, `lr`, `step_size`, `spike_threshold`)
  are deliberate override channels — written by tests and direct
  `KernelConfig` constructions, defaulted in production, overridden by
  `_bind_reference` adoption.
- Backprop keeps its own `_require_bound` (not a `_LinearBoundBackend`
  subclass); `ImplementationKind`/`ImplementationStatus` stay public as
  dataclass field types.
- `fa_/tp_batched_outer_triton` stay byte-equal separate module attributes:
  the FA/TP parity locks monkeypatch them per module (TODO137 P40).
- A docs-claims lock would be new machinery, not a purge item (TODO137 P17).
  Doc corrections ride the same pass as the code they describe.
- `grid` in `_KERNEL_MODULES` (closed as item 15): `grid.batched_outer_kernel` is
  one JIT object behind three module-level names (`grid`, `fa_kernels`,
  `tp_kernels`), and the module's other two kernels are inlined device helpers
  with no launch site and no buildable fixture. Counting the two alias names is
  what availability needs; counting `grid` would need an allowlist row.

## Reconciliation with TODO137 (completeness check)

Every remaining/deferred/operator-decision surface TODO137 recorded, and where
it ended up — this table is the answer to "does TODO138 contain all remaining
TODO137 work?":

| TODO137 statement | location | disposed by | in TODO138? |
|---|---|---|---|
| Unbound modes serve rung-parity tests; availability probes standalone launchers | P10 | P11 deleted both | yes — closed record |
| Unwired standalone `@triton.jit` launchers as the census compile surface (TODO36 §2/§4.5 owns wiring or deletion) | P11 | P12 wired them in (operator choice #2) | yes — non-goal |
| Guide prose describes pre-P11 surface; `api/acceleration.md` feature prose predates purge | P16 | P17 rewrote the guide; api doc claim **partly** fixed | yes — closed (11) |
| `spec.py` checked and kept, no named remainder | P18 | kept deliberately | yes — non-goal |
| `HardwareTarget` declares FPGA/CROSSBAR/… with no `.MEMBER` refs (declaration decision, not taken unilaterally) | P23 | P24 trimmed to {CPU, CUDA, TRITON} | yes — closed record |
| A docs-claims lock would be new machinery, not a purge item | P17 | closed by decision | yes — non-goal |

Forward references used as ownership pointers, all resolved: TODO36 §2/§4.5
(→ P12), TODO94 §4 (SEC primitive metadata), TODO107 D5, TODO136 F7 (→ this
file's premise), TODO38 (→ P2–P3).

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-13 | drafted | TODO137 frozen at Phase 43; backlog collected from P36–P43 records plus a closing census. |
| 2026-12-13 | P0 | `1539cc7f`: `KernelRegistry` deleted with its registration side effect; 3 test censuses repointed; 3 docs updated. 67 passed. |
| 2026-12-13 | P1/P2 | `280b50be`: `dynamics_type_is` (6 sites); 7 `__all__` trims; `_pcalm_settle_loop`; `matrix.py` filter table; guard wording. Items 2/3/5/6 closed as-is. |
| 2026-12-13 | reopen | Audited every TODO137 remainder against this file. All five disposed, but three leftovers survived inside those claims → items 10–12 (`a77d6a0d`, `793d462a`). |
| 2026-12-13 | reconsolidated | Fresh audit added items 13–14 (`triton_rung_available("tp")` returns `True` on an empty report set — the P27 fallback defect; orphan `# Future hooks` comment). Open work foregrounded, executed items compressed into one record table. Full battery 329 passed / 75 skipped at HEAD. |
| 2026-12-13 | P3 | `a32b9660`: items 10–14 executed. Dead spectral twin + `__all__` entry; FA doc claim; `KernelConfig.extra` comment replaced with the real read channel (+docstring `**kwargs`); TP fixtures for both kernels, no-fixture family answers `False`, census closed by fixtures, baseline re-recorded 9/9 compile; orphan comment. `tests/acceleration` 265 passed / 75 skipped; gate battery 126 + 65. |
| 2026-12-13 | P4 | `b2c710c1`: item 15. `grid` is outside the census by rule, not by omission — its one launched kernel is fixtured twice (FA and TP alias it), its two device helpers have no launch site and no buildable fixture. Probe measured 9 discovered / 2 rows on the shared object; new lock pins the reading. Availability file 13 passed. |
