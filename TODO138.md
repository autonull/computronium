# TODO138 — acceleration kernel layer: reconsolidation after TODO137

## Why

TODO137 closed at Phase 43 with 1,466 lines, 42 phase sections and 44 progress
rows. Its purge waves (P21–P43) left the kernel layer bound-only: one binding
base, one home per shared helper, no registration table, no standalone modes.
This file replaced that open-ended log with a finite backlog.

**Status: closed.** Ten items (10–19) are executed or closed with recorded
rationale: five in `a32b9660`, the `grid` census rule in `b2c710c1`, the dead
export and API doc blocks in `df40948a`, and the two red gates the closing
battery surfaced in `134a0833`. Each was a defect the audit's own evidence
named, not a style preference. Package: 6,961 lines over 12 backends. The
2026-12-14 round close added two items (20–21) — three red stages and two
measurements that outlived their population — and both are executed in this
session.

## Done when

- [x] Items 10–21 are executed or closed with recorded rationale.
- [x] Gate battery stays green: the full suite at close is 3,389 passed / 207
      skipped, 0 failed (3,596 selected of 3,644 collected). The narrower
      selections agree — `tests/acceleration` 265 passed / 75 skipped, gate
      battery 126 + 65.
- [x] Every stage is green on the final tree (2026-12-14): static PASS
      (1378 files formatted; pyright 0 errors / 523 files), base PASS
      (2451 passed / 285 skipped, no gone-row warning), full PASS (property
      2,208 passed / 30 deselected; rest; serial), measure PASS (coverage
      held 26097 / 37723 with floor 25947; audit; build; docs). The
      2026-12-13 battery recorded the test suites only; the static and
      measure stages it implies were red at HEAD (items 20–21).

## Open work

None. The 2026-12-14 round close found items 20–21 and executed both; a new
item here still means a new audit found evidence; do not re-list a closed row.

### Found at close, outside the kernel layer

The closing full battery (3,596 tests: 3,389 passed, 207 skipped) surfaced two
red gates that predate this file and sit outside its scope. They are recorded
here because this file's done-when claims that battery green, and a red gate is
evidence wherever it lives — items 18 and 19.

- **19 is the pattern this file exists to find.** A lock
  (`test_compose_dry_run_catches_failure`) passed while the mechanism it guards
  was off: the preceding test left a gate-bypassed build in
  `compose._compose_configs_cached`, keyed by structure rather than by gate
  state, so compose answered from the memo and never re-ran the gate. Green in
  a run that started at that test, red in any run that did not — a lock whose
  colour depends on what ran before it.

  In production the gate state is fixed, so the memo cannot cross a change
  there: `seed_all_registries` clears and re-seeds the same static tables, and
  `register_constraint` has exactly one caller — that seeder. The hazard is a
  caller that mutates the gate, which is what the lock does; hence the fix is
  the lock's own cleanup, not a cache-key change.
- **18 is a floor nobody lowered.** TODO137 deleted dead `.settle(` callers and
  left `MIN_KNOWN_CALL_SITES = 20` against a measured 15, so the census that
  cannot "go silently blind" was instead permanently red.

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
| 16 | `availability.__all__` exported `Regression` with zero references tree-wide | dropped from `__all__`; class kept (report DTO, item 7's rule). Census walks `Name`/`Attribute`/`ImportFrom` across the tree (`df40948a`). |
| 17 | `docs/api/acceleration.md` opened with three blocks the code contradicts | module map rebuilt from the 27 real modules (`export.py` gone — the doc's own Export Pipeline section already said so; `kernel_backend.py` is "protocol", not "protocol & registry"); `KernelConfig` block shows `extra`, not `beta` + `**kwargs`; `KernelBackend` shows `name: AlgorithmFamily`, `train_step`, `forward -> object` (`df40948a`). |
| 18 | `test_settle_caller_census` floor 20 against a measured 15 — red, so not a lock | floor set to 15; TODO137's purges deleted the dead callers (P18 `1b8106cf` removed 4, `11a990ea` 2) and never lowered it. Rule recorded: lowering rides the commit that deletes a caller (`134a0833`). |
| 19 | a gate-bypassed build left in `compose._compose_configs_cached`, keyed by structure not gate state | `test_declared_row_is_what_prunes_the_coordinate`'s `finally` clears the LRU; `test_compose_dry_run_catches_failure` was answering from the memo (`DID NOT RAISE`). Probe `scripts/probes/todo138_item19_gate_memo_diag.py` shows gate off → composes, gate restored → still composes, LRU cleared → refuses (`134a0833`). |
| 20 | three stages the done-when claims green were red at HEAD: `static:format` (three TODO137 probes reformatted by ruff 0.17.5), `static:pyright-ratchet` (the ontology `System` protocol lacked `detach_kernel_backend`), `base:fast-suite` (the memristor fault test reached torchvision in the base lane) | probes reformatted (`todo137_phase12_launcher_diag.py`, `todo137_phase30_purge_diag.py`, `todo137_phase33_salvage_diag.py`); `detach_kernel_backend` declared on the protocol — `algorithms/ff/factory.py:32` is green, every concrete builder already defined both; test moved to `tests/property/test_memristor_faults.py` with its `family_tests.toml` row, so the file's seven family-free tests stay in the base lane. |
| 21 | two measurements outlived their population: the coverage floor dated 2026-12-11 after 915 deleted statements, and the fast suite (2026-11-27) with 75 of 179 rows naming files TODO137 deleted — both red only when the release gate runs them end to end | coverage re-baselined (`statements 37723`, `covered 26097`, 69.18%: the deleted lines were covered at 31.7% against the population's 69.2%, so percent rose while covered fell); fast suite regenerated from this run's artifacts (194 files, 120.6 s, 95.7% of per-test lines) and filtered to the base lane (17 files reach a family package inside a function, so the module-scope table cannot skip them), leaving 177 files at 95.2 s / 2451 passed / 285 skipped. |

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
| 2026-12-13 | P5 | `df40948a`, `134a0833`: closing audit. Items 16–17 from a tree-wide `__all__` census (one dead name) and a doc-vs-code read; items 18–19 from the full battery (3,387 passed / 207 skipped / 2 failed at HEAD). Both gates were red before this session — verified in a worktree at `b92da075`. Full battery after: **3,389 passed, 207 skipped, 0 failed** (3,644 collected, 12:11). |
| 2026-12-13 | audit | Closing censuses at HEAD are empty: no `__all__` name in `computronium/acceleration` lacks an external reference, no top-level def or class lacks a caller, and every symbol `docs/api/acceleration.md` names resolves in code (the eight it names as deleted are the ones its own sections narrate as deleted). Item 19's memo hazard is test-only — production's gate state is fixed. Nothing new to record. |
| 2026-12-14 | round close | The release gate, run end to end at HEAD (`07a88a94`), was red at three stages: `static:format` (three TODO137 probes), `static:pyright-ratchet` (1 error, P40's `detach_kernel_backend`), `base:fast-suite` (the memristor fault test's call-time torchvision import). Repaired per item 20: probes reformatted; the protocol declares `detach_kernel_backend`; the test has its own file and family row. Re-runs: static 107 passed + 1378 files formatted + pyright 0 / 523 files; base 1305 passed / 173 skipped. |
| 2026-12-14 | round close | `measure:coverage-ratchet` was red at 26097 covered < floor 26237, and `measure` never reached audit/build/docs. Re-baselined per item 21 (statements 38638 → 37723, covered 26387 → 26097; the deleted lines were 31.7% covered against the population's 69.2%, so percent rose 68.29 → 69.18). `configs/fast_suite.txt` had 75 of 179 rows naming deleted files; regenerated from this run's artifacts (`probe_fast_suite.py`, 194 files / 120.6 s / 95.7% of per-test lines) and lane-filtered to 177 files / 95.2 s / 2451 passed / 285 skipped with no gone-row warning. Final measure PASS: coverage held (floor 25947), audit, build, docs. |
