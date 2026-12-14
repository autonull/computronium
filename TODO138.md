# TODO138 — acceleration kernel layer: reconsolidation after TODO137

## Why

TODO137 closed at Phase 43 (2026-12-13): 1,466 lines, 42 phase sections,
44 progress rows, and still growing ~35 lines per phase with no natural
end — the open-ended purge pattern itself stopped tracking well. This
plan reconsolidates: it freezes TODO137's record, collects every deferred
or newly-found surface in one prioritized backlog, and closes the
decisions TODO137 deliberately left open.

What TODO137 accomplished, in one paragraph: the kernel rung gained
euclidean momentum (F7 residual), every family attached at momentum 0.9
under parity gates or was locked unreachable-by-design, and the
acceleration surface was purged to a bound-only protocol — legacy
standalone modes, unwired launchers, dead dispatch/compile/registry
machinery, and dead protocol/config/export surface deleted phase by
phase (P21–P43), each deletion diag-probed, lock-verified, and
salvage-audited. The kernel layer today: 12 backends over one shared
binding base, shared helpers in `kernel_backend.py`, census fixtures
over module-level Triton kernels, parity locks per family.

## Design (carried forward from TODO137)

- **Diag-first phases.** Every change starts as a probe under
  `scripts/probes/` that prints the before-state; the after-state is the
  same script re-run. No deletion without a census.
- **Wire in or delete.** Nothing is kept for legacy sake; no backwards
  compatibility. A surface with no production caller is deleted or
  wired to its production path in the same phase.
- **One source of truth per rule.** Legality, selection, census, and
  extraction semantics each live in exactly one place; a second table
  that re-derives one is a defect (see backlog item 3).
- **Locks are the evidence.** The standing gate battery is the
  momentum/truth/reach/rung-parity/undefined-name/availability/
  defect-audit/grid-convention suites plus the nine family parity locks
  (153 tests at TODO137 close). A phase that cannot run its locks does
  not land.

## Done when

- [x] `KernelRegistry`'s role is resolved (backlog 1): deleted
      (commit `1539cc7f`); censuses repointed to defining modules/specs;
      no registration side effect remains.
- [x] Every P1 decision below is executed or closed with recorded
      rationale in this file (item 4 implemented; items 2, 3, 5, 6
      closed as-is with rationale).
- [x] P2 surface decisions recorded; privatizations applied where the
      census supports them (items 7–9 executed).
- [x] Fresh duplicate/dead audit over `computronium/acceleration/`
      returns empty (the TODO137 phase pattern, one final sweep).
      **Result**: 6,961 lines; zero cross-file duplicate bodies except
      `fa_batched_outer_triton`/`tp_batched_outer_triton` — byte-equal
      launchers that **must** stay separate module attributes because the
      FA/TP parity locks monkeypatch them per module (TODO137 P40). All
      remaining zero-external-reference names are the items 7–9
      dispositions above (CLI modules and internal helper wiring), each
      recorded with its reason.

## Backlog

### P0 — verified write-only / dead surface

1. **`KernelRegistry` is a test-only census table with a production
   registration side effect.** `acceleration/__init__.py` registers
   10 families × 3 hardware targets at import; no production code reads
   `_backends` (selection is `coordinate.select_backend_class`, a match
   over the coordinate — `dispatch.py:264`). Readers are three test
   sites (`tests/acceleration/conftest.py:37`,
   `tests/acceleration/test_defect_class_audit.py:421`,
   `tests/integration/test_kernel_equivalence.py:114`), and the class
   docstring's claim that readers enumerate `_backends` for selection is
   stale. Decide: delete the registry and point the three censuses at
   the coordinate arms / specs (preferred — one selection source), or
   keep explicitly as a test census with the docstring corrected.
   First step: re-census readers; if deleting, move each test census to
   `select_backend_class` reachability (the `test_backend_reach` lock
   already asserts arms attach).
   **Done** (`1539cc7f`): class, registration table, and package-import
   side effect deleted; truth lock enumerates classes in their
   defining modules; twin censuses dropped the (verified-empty)
   bound subtraction; equivalence test resolves classes directly;
   guides/api docs updated.

### P1 — deferred dedups (evidence recorded, decision pending)

2. **Config-object extraction family (~52 sites).**
   `float/int/getattr(cfg, key, default)` reads repeat across
   `_bind_reference` methods. Deferred at TODO137 P42: the config
   *objects* are fetched centrally (`credit_config`/`dynamics_config`),
   per-key defaults are each backend's vocabulary, and a `float_of`
   rename adds indirection without semantic centralization (the
   `or`-guarded producer sites in `coordinate.py` differ anyway).
   Decide once, with a shape census: helper family vs close-as-is.
   **Closed as-is**: objects are centralized; a rename-only helper
   family was judged indirection without semantic gain. Revisit only
   if a third extraction shape appears.
3. **`initialize` optimizer window.** `_momentum`/`_velocity`/
   `_grad_clip`/`_reference_aligned = False` repeat across backends
   (4-gram evidence, TODO137 P41), with `_lr` vs `_learning_rate`
   naming divergence (Hebbian). A base `_init_optimizer` was skipped as
   net-neutral; revisit only together with the naming unification.
   **Closed as-is**: net-neutral at best (P41 evidence); the
   `_lr`/`_learning_rate` divergence is internal to one file each.
4. **Dynamics-type guards (2 sites).** `dynamics_type` string guards in
   TP (`predictive_settling`) and EqProp (`energy_minimization`), plus
   EqProp's `credit_norm` guard — sibling-shaped to P39's
   `credit_type_is`.
   **Done**: `dynamics_type_is` in `kernel_backend` (6 sites:
   TP/EqProp/Hebbian/PC/MEP/SNN — census found 6, not 2), symmetric
   to `credit_type_is`. EqProp's one-off `credit_norm` guard stays
   inline (unique shape).
5. **Device+flatten pair (14 sites).** `x.to(device=self._device,
   dtype=self._dtype)` followed by `flatten_batch(x)`. Deferred at
   TODO137 P39: two trivial calls; a combined helper needs device/dtype
   plumbing. Revisit only if a `_prep` on the base becomes natural.
   **Closed as-is** (P39 rationale stands).
6. **Feedback-projection kernels (FA/TP/PC).** The `tl.dot` projection
   kernels share tile-load fragments (4-gram evidence) but bodies are
   not equal (TODO137 P40 verified FA vs TP). Re-verify equality before
   any dedup; expect keep.
   **Closed as-is** (P40 AST inequality).

### P2 — surface hygiene decisions

7. **`__all__` exports with zero external references.** From the
   TODO137 P37 census: `availability.KernelFixture` /
   `discover_kernels` / `record_baseline`, `dispatch.SelectedRung`,
   `status.RungStatus` / `technology_of`, `pcalm_kernels.pcalm_settle_loop`
   (compiled and used only inside its own module), `activations.activation_name`
   (called internally only). Several are CLI-module public surfaces
   (`status.py`/`matrix.py`/`availability.py` mains) — decide per name:
   privatize (P37 flag precedent), drop from `__all__`, or keep as
   stated CLI API. Verify `pcalm_settle_loop` dynamics callers first
   (P21 recorded a compiled use; census says internal only — reconcile).
   **Done**: all seven verified zero external references tree-wide;
   dropped from `__all__` (functions/classes stay for internal and
   CLI use). `pcalm_settle_loop` additionally privatized to
   `_pcalm_settle_loop` (ontology imports only the compiled bundle,
   which keeps its existing cross-module name). Dynamics-caller
   question reconciled: `_dynamics.py:2545` imports
   `_compiled_pcalm_settle`, never the raw loop.
8. **`matrix.py` filter predicates.** Five one-line `_match_*`
   functions feeding `_FILTER_FUNCS`; collapse to a table if touched
   for item 7 anyway. Micro.
   **Done**: predicates are now inline lambdas in `_FILTER_FUNCS`.
9. **`bound_backends` guard message.** The bound trio's raise lacks the
   `call bind_system(system) first` tail the base guards carry
   (TODO137 P43 kept the separate base). Align wording when next touched.
   **Done**: both raises carry the tail now; messages match the
   base-guard form exactly.

### Non-goals (closed decisions — do not re-litigate)

- `ParityTolerance` fields are alive (read in `parity.py` gates).
- `LinearView.source` is alive (`getattr` read in FA `_bind_reference`).
- `TritonEqPropOps._init_triton` / `MEP_TritonOps._init_muon` are alive
  (`cls.` callers in `triton_kernels.py`).
- `KernelReport.detail` / `Regression.was` / `Regression.detail` /
  `RungStatus.compiles` are alive (own-file rendering + `asdict`).
- Read-only extra keys (`activation`, `lr`, `step_size`,
  `spike_threshold`) are deliberate override channels: written by tests
  and direct `KernelConfig` constructions, defaulted in production,
  overridden by `_bind_reference` adoption on aligned cells.
- Backprop keeps its own `_require_bound` (not a `_LinearBoundBackend`
  subclass); `ImplementationSpec` enums `ImplementationKind`/
  `ImplementationStatus` stay public as dataclass field types.
- The bound-only protocol itself (no standalone/unbound backend modes)
  stays: unbound `train_step` raises, layers only via `bind_system`.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-13 | drafted | TODO137 frozen at Phase 43 (1,466 lines, 42 phases); backlog collected from TODO137 phase records P36–P43 plus a closing census (KernelRegistry write-only in production verified: readers are 3 test sites, selection is `coordinate.select_backend_class`). |
| 2026-12-13 | P0: KernelRegistry deleted | `1539cc7f`: class + package-import registration table deleted (write-only in production; selection is `coordinate.select_backend_class`). Truth lock enumerates `*KernelBackend` classes in defining modules; twin censuses drop the verified-empty bound subtraction; equivalence test resolves classes directly; both guides + api/acceleration.md updated. Targeted suites 67 passed. |
| 2026-12-13 | P1/P2: dynamics guard + surface hygiene | `dynamics_type_is` (6 guard sites); `__all__` trims for 7 verified-internal names; `_pcalm_settle_loop` privatized; `matrix.py` filter table collapsed; bound-trio guard wording aligned. Items 2/3/5/6 closed as-is with rationale. Ruff/pyright clean. |
| 2026-12-13 | final sweep | Duplicate/dead audit over `computronium/acceleration/` (6,961 lines) clean: only `fa_/tp_batched_outer_triton` remain byte-equal, intentionally (per-module monkeypatch targets, P40). Full gate battery + `tests/acceleration/` 329 passed / 75 skipped. Ruff/pyright clean. |
| 2026-12-13 | closed | All checkboxes satisfied: P0 resolved by deletion (`1539cc7f`), P1/P2 executed or closed as-is with rationale, non-goals recorded. TODO138 complete — no successor file needed; the kernel layer is a bound-only protocol with no registration table, one helper home per rule, and a census/lock battery that proves it. |
| 2026-12-13 | closure re-verified | Re-ran the closure gates at `280b50be`: `tests/acceleration` 264 passed / 75 skipped, `ruff format --check` + `ruff check` clean, `pyright computronium/acceleration` 0 errors. No remaining backlog item is actionable — items 2/3/5/6 stay closed-as-is pending their recorded revisit triggers (a third extraction shape, optimizer-name unification, a `_prep` on the base, FA/TP body equality). |
| 2026-12-13 | TODO137 residual audit: empty | Checked every named remainder TODO137 left open. P17 guide rewrite: both copies rewritten to the bound-only protocol and byte-identical (`diff -q` clean), deletions stated as deletions. P17 `api/acceleration.md` feature prose: corrected (Dion/Fisher/3-factor stated as deleted). P32 seven seam-only `update_weights`: deleted — only `fa_kernels.py:191` + `backprop_kernels.py:194` remain, each called from its own `train_step`; momentum migrated to train-step arithmetic, all 12 backends declare `supports_momentum`, read once at `experiment/kernel/evaluate.py:100`. P2 Tile dormant seam + contrastive variants: zero references tree-wide. P2 EqProp-Adam revisit trigger already fired (declares `supports_momentum`, pinned by `test_eqprop_reference_parity_lock.py:164`). Momentum + attach locks 14 passed. Nothing carries forward. |
