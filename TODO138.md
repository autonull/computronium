# TODO138 — acceleration kernel layer: reconsolidation after TODO137

## Why

TODO137 closed at Phase 43 with 1,466 lines, 42 phase sections and 44 progress
rows. Its purge waves (P21–P43) left the kernel layer bound-only: one binding
base, one home per shared helper, no registration table, no standalone modes.
This file replaced that open-ended log with a finite backlog.

**Status: reopen pass done after auditing TODO137's own claims.** The five
remaining surfaces TODO137 named were all disposed by later phases (table
below), but three leftovers survived *inside those claims*, and a fresh audit
found two more. Open work is now five items — small, evidenced, each with a
first step. Package: 6,961 lines over 12 backends.

## Done when

- [ ] Items 10–14 below are executed or closed with recorded rationale.
- [ ] Gate battery stays green (momentum, truth, reach, rung/attach parity,
      undefined-name, triton availability, defect audit, grid convention, plus
      the nine family parity locks — 153 tests at TODO137 close).

## Open work

10. **`contrastive_primitives.spectral_norm_power_iteration` is dead.**
    Zero callers tree-wide; its only occurrences are its own definition and
    `__all__` entry. TODO137 P21's isolated-dead-function census missed it
    because `stability.spectral_norm` exports a *same-named* function, and that
    is the one `core/utils/activations.py:19` imports — the name collision hid
    the twin. Delete it and its `__all__` entry, or point it at the caller it
    was meant to serve. First step: confirm no dynamic caller, then delete.

11. **FA "Supports spectral norm" is a stale claim.**
    `docs/api/acceleration.md:121` lists it under FA features, but
    `fa_kernels.py` has no spectral reference and `KernelConfig.spectral_norm`
    was deleted in TODO137 P26; spectral normalization now lives on the
    activation path. TODO137 P17 claimed to correct this doc's feature prose;
    it did not cover this line. Correct the claim.

12. **`KernelConfig.extra`'s comment block is wrong twice.**
    It lists 26 algorithm-specific extras (FA `dropout_prob`/`feedback_mode`,
    Hebbian `use_oja`, FF `threshold`/`num_layers`, PEPITA
    `feedback_matrix_scale`, TP `target_lr`/`inverse_net_lr`, PC
    `infer_steps`/`eta_infer`, SNN `num_steps`/`spike_grad`/`tau_mem`/`tau_syn`,
    Tile `neurons_per_tile`/…, MEP `ns_steps`/…, Backprop
    `accumulation_steps`) while only 10 keys are ever read: `activation`,
    `beta`, `grad_clip`, `learning_rate`, `lr`, `max_steps`, `momentum`,
    `spike_threshold`, `step_size`, `train_biases`. It also claims "validated
    at backend construction" while `__post_init__` only defaults
    `settle_steps` — there is no extra validation. Replace with the real read
    set, or add the validation the comment promises first.

13. **TP's triton rung reports available with zero compile evidence.**
    `triton_rung_available("tp")` returns `True` while
    `[r for r in compile_report() if r.family == "tp"]` is `[]` — because
    `family_reports` empty short-circuits to `True`. Its two kernels
    (`_tp_batched_outer_kernel`, `_tp_transpose_feedback_kernel`) are the
    `unfixtured_kernels()` set: aliases of `grid.batched_outer_kernel`, whose
    `grid` module is not in `_KERNEL_MODULES`, so no fixture is attributed to
    TP. FA's fixture compiles the same JIT object, so the evidence exists but
    is not TP's. This is the P27 defect class the function exists to replace
    ("the flags answered *is triton importable*"), surviving in the fallback
    branch. Fix: add `grid` to `_KERNEL_MODULES` and give TP its own fixtures
    (or attribute the shared kernel to both families); make an unfixtured
    family report unavailable rather than vacuously available.

14. **Orphan `# Future hooks` comment in `spec.py:153`.**
    Deleting `ImplementationSpec.evidence_ids` (TODO137 P38) left the section
    comment labelling `tags` — a live field used by the registry, legality
    engine and reasoning — as a "future hook". Remove the comment or move
    `tags` out of that section's implied status.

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

## Reconciliation with TODO137 (completeness check)

Every remaining/deferred/operator-decision surface TODO137 recorded, and where
it ended up — this table is the answer to "does TODO138 contain all remaining
TODO137 work?":

| TODO137 statement | location | disposed by | in TODO138? |
|---|---|---|---|
| Unbound modes serve rung-parity tests; availability probes standalone launchers | P10 | P11 deleted both | yes — closed record |
| Unwired standalone `@triton.jit` launchers as the census compile surface (TODO36 §2/§4.5 owns wiring or deletion) | P11 | P12 wired them in (operator choice #2) | yes — non-goal |
| Guide prose describes pre-P11 surface; `api/acceleration.md` feature prose predates purge | P16 | P17 rewrote the guide; api doc claim **partly** fixed | yes — item 11 |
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
