# TODO144 — a retired refusal is not a measurement

## Why

On 2026-12-15 the fast-weight dynamics rule was removed (`fc0515da`): the
stored rows with `plasticity=fast_weights` under instantaneous dynamics
trained at baseline and ran ~10x the starting system's wall time, so the
fast-weight update does not depend on dynamics. The rule is gone; 30 stored
pairs it used to refuse are now legal. The loop cannot revisit them:

- **The loop never queues them.** `coverage_entries` classifies each pair
  `refused` from its stored row (`measure/report.py:117-147`); `_stage_for`
  queues only legal `not_measured` (startup) and `thin` (short) entries
  (`measure/loop.py:232-240`). A legal `refused` entry has no stage.
- **The gate calls them finished.** `coverage_gate` filters `legal` and fails
  only on `_UNFINISHED = {"not_measured", "thin"}` (`measure/report.py:42`,
  `:278-293`). A stored refusal from a retired rule counts as a finished
  legal pair, so the gate PASSes over 30 unmeasured legal pairs.
- **A resume cannot retry them.** `ExperimentBatch.settled_keys` includes
  `refused` rows (`measure/batch.py:541-543`), and `execute_jobs` skips a
  settled key before it calls `refusal_for` (`measure/runner.py:690-695`).
  The stored refusal settles the key even though `refusal_for` now returns
  `None` (`measure/systems.py:113-120`).

`AGENTS.experimenting.md` makes the refusal a box statement, not a verdict:
*"A low number is none of these until triage says so. 'Refused' is a box
statement (infeasible, or over budget); it never closes a mechanism"* and
*"A low cell is a defect probe first"*. A retired rule changes the box; its
old refusal rows are stale evidence, not measurements. The 30 pairs have
never been measured; the loop should now test them. TODO128 R3 owns the
separate 56-row legality drift and the 8 stored illegal measured rows.

**Status: closed 2026-12-15.** Drafted 2026-12-15 at `fc0515da`; code
round, experiment round and release pass green; follow-up closed
2026-12-15 with all four remaining fast-weight cells measured. Successor
to `TODO143.md`.

## Done when

- [x] A stored refusal settles a key only while `refusal_for` still refuses
      it: `execute_jobs` re-runs the 30 fast-weight pairs, still skips an
      `ok` key and a current illegal refusal, and does not duplicate a
      refusal row. Lock: `test_a_legal_refusal_is_retried.py` (a stale
      refusal is retried; an `ok` key and an illegal refusal stay settled);
      `test_a_refusal_spends_no_measurement.py` still passes.
- [x] A legal pair whose stale refusal is followed by a newer error or
      timeout is classified from that later attempt, not as `refused`; a
      later `illegal`-caused error row is also a later attempt when the
      live code allows the pair, so the loop stops requeueing a failed
      pair. Lock:
      `test_a_stale_refusal_does_not_outrank_a_newer_error` in
      `test_a_legal_refusal_is_retried.py`.
- [x] The loop queues a legal `refused` entry at `startup` and never queues
      an illegal entry; the 30 stale entries enter the pending list. Lock:
      `test_an_illegal_entry_is_never_pending.py` plus the legal-refused
      case.
- [x] `comp report --gate coverage` fails while a legal pair is classified
      `refused` and passes once the 30 are retried; an illegal `refused`
      entry does not fail it, and the ratchet compares the same unfinished
      set. Lock: `test_the_coverage_check_counts_legal_pairs.py` extended
      with the legal/illegal refused cases.
- [x] The 30 legal `plasticity=fast_weights` pairs each carry a row from the
      current code; the legal `refused` count is 0; the loop spends 60
      results if every cell trains (startup seed 0 / 2 epochs, then short
      seed 1 / 1 epoch) and the gate is PASS again. A cell that does not
      train is triaged as a live defect or capability gap per
      `AGENTS.experimenting.md`, not left as a stale refusal.
- [x] `AGENTS.experimenting.md` names the retired-refusal rule: a stored
      refusal is retired with its rule and a legal pair is queued again.
      `TODO143.md`'s census split is corrected to 1,594 legal / 786 illegal
      / 8 illegal measured.
- [x] Code round green: `static` plus the fast suite; the release pass at
      the round close.

## Audit (2026-12-15 at `fc0515da`)

Probe `scripts/probes/todo144_stale_refusal_census.py` reads `results/exp`
with the live instruments (`coverage_entries`, `coverage_gate`) and the
recorded refused rows (`logs/todo144_stale_refusal_census.log`):

```text
store: 73 batches; 5,657 rows
legal: 1,594 (blocked 34, measured 1,527, refused 30, unattributed 3)
illegal: 786 (measured 8, not_measured 59, refused 717, unattributed 2)
gate: PASS; []
stale refusals: 30 entries; 31 rows; price 405.5 s
  cause void constraint: dynamics_plasticity_compatibility: 30
legal measured fast-weight entries: 4 (digits, mnist, split_mnist, xor)
```

The stale entries are the every-option `plasticity=fast_weights` pair on
30 tasks; the `quantum_circuit_learning` entry carries 2 refused rows, the
other 29 carry one. The stored price runs from iris 0.2 s and wine 0.3 s to
tiny_shakespeare 141.3 s (it is the task's measured time, not the
fast-weight cell's). The 4 fast-weight pairs that already carry an `ok` row
are digits, mnist, split_mnist and xor. The last commit's `TODO143.md`
Remaining work still prints the pre-commit split (1,560 legal, 1,523
measured, 12 illegal measured); the probe reads 1,594 legal and 8 illegal
measured. That line is corrected with this draft.

| # | instrument | what the code does | evidence | consequence |
|---|---|---|---|---|
| 1 | classification | a refused row classifies a legal pair `refused` | `measure/report.py:117-147` | the 30 are indistinguishable from a current illegal refusal |
| 2 | coverage gate | `_UNFINISHED` is `not_measured`, `thin` | `measure/report.py:42`, `:278-293` | PASS over 30 unmeasured legal pairs |
| 3 | loop pending | `_stage_for` queues only legal `not_measured`/`thin` | `measure/loop.py:232-240` | the 30 never enter a pass |
| 4 | resume | `settled_keys` includes `refused`; `execute_jobs` skips before `refusal_for` | `measure/batch.py:541-543`, `measure/runner.py:690-695` | a retry into a settled batch cannot reopen the key |
| 5 | refusal evaluator | `refusal_for` returns `None` for the 30 after `fc0515da` | `measure/systems.py:113-120` | the stored refusal is stale, not a verdict |
| 6 | classification | a refused row outranks a newer error/timeout and re-reads `refused` | `measure/report.py:117-151` | the loop requeued a failed pair every pass; the gate never closed |

## Design decisions (binding for this plan)

- **A refusal is settled only while it refuses.** `refusal_for` is the one
  evaluator. A stored `refused` row is a box statement from the code that
  wrote it; it settles the key only while the current `refusal_for` returns
  the same refusal. If `refusal_for` returns `None`, the job is re-run.
- **A later attempt outranks a stale refusal.** When the live legality code
  allows the pair, the refused rows are history; a newer error or timeout
  decides the class, so a failed retry is not requeued as a stale refusal.
- **A legal pair is queued again; an illegal pair is never measured.** The
  loop's pending list still asks only legal entries. The 59 illegal
  `not_measured` and 717 illegal `refused` pairs stay out; a current refusal
  spends no result and writes one refusal row.
- **The gate counts a legal refusal as unfinished.** `coverage_gate` filters
  `legal` first, so adding `refused` to `_UNFINISHED` fails only legal
  stale refusals; an illegal refusal stays outside the legal list. The
  ratchet reads the same unfinished set.
- **Append, never delete.** A retry appends a new attempt; the old refusal
  stays in the batch as history. The result row's key is its identity; the
  first `ok` row makes the entry measured.
- **No new primitive or knob.** The 30 cells all use the existing
  `fast_weights` plasticity; this plan re-measures a retired refusal, not a
  knob sweep. The 56-row drift and the 8 illegal measured entries stay
  TODO128 R3's.
- **A layout-aware fast-weight state.** `step` pools node rows onto graphs
  with `layout.pool` and groups each sample's rows before the Hebbian
  outer product; `modulate` broadcasts each sample through
  `layout.pool.broadcast`, sequence tiling, or cell tiling.
  `TransformerGeometry.activation_layout` matches its token acts (vocab
  input, 4× FFN width, readout input); bound kernel backends forward
  `edge_index`/`batch` to the pipeline.

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | census | the loop cannot see 30 legal `refused` entries | `scripts/probes/todo144_stale_refusal_census.py`: 30 entries, 31 rows, 405.5 s, all cause `dynamics_plasticity_compatibility`; gate PASS; TODO143 split corrected |
| 2 | stale refusal settles | `settled_keys` includes `refused`; `execute_jobs` skips before `refusal_for` | retry a refused key when `refusal_for` now returns `None`; keep an `ok` key and a current refusal settled; lock `tests/unit/measure/test_a_legal_refusal_is_retried.py` |
| 3 | loop pending | `_stage_for` queues only legal `not_measured`/`thin` | a legal `refused` entry is `startup`; an illegal entry stays `None`; lock `test_an_illegal_entry_is_never_pending.py` plus the new case |
| 4 | coverage gate | `_UNFINISHED` is `not_measured`, `thin` | add `refused`; legal refused fails, illegal refused passes; the ratchet reads the same set; lock `test_the_coverage_check_counts_legal_pairs.py` |
| 5 | docs | methodology does not name the retired-refusal rule; TODO143 split stale | add the rule to `AGENTS.experimenting.md`; correct TODO143's Remaining work to 1,594 legal / 786 illegal / 8 illegal measured |
| 6 | classification | a legal stale refusal outranks a newer error/timeout | `_classify(rows, legal=...)` uses the non-refused rows for the class when the pair is legal; lock `test_a_stale_refusal_does_not_outrank_a_newer_error` |
| 7 | experiment round | the 30 fast-weight pairs are unmeasured | run `comp loop --up-to explore` at two seeds (60 rows floor), triage failures per `AGENTS.experimenting.md`, gate PASS |

## Non-goals (closed — do not re-litigate)

- No re-verdict of the 8 illegal-but-measured entries (4 complex and 4
  pc_alm) or the 56-row legality drift (52 `complex_substrate_real_compute`
  + 4 validate-only): TODO128 R3 owns that decision.
- No measurement of the 59 illegal `not_measured` or 717 illegal `refused`
  pairs: an illegal pair stays out of the loop.
- No deletion of the 31 stored refusal rows: the retry appends; history
  stays.
- No change to the two stored confirm claims, their intervals, or the claim
  path.
- No gate on the 34 blocked and 3 unattributed legal entries: they are
  coverage measurement work, not stale refusals.
- No new primitive, task family or knob sweep: the 30 are existing
  `fast_weights` cells.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-15 | drafted | Census at `fc0515da`: 1,594 legal (1,527 measured, 30 refused, 34 blocked, 3 unattributed); 786 illegal (717 refused, 59 not_measured, 8 measured, 2 unattributed); gate PASS; probe written (`logs/todo144_stale_refusal_census.log`); TODO143's split corrected. |
| 2026-12-15 | stale refusal retried + classified | `ExperimentBatch.settled_keys` replaced by `ok_keys` + `refused_keys`; `execute_jobs` retries a refused key when `refusal_for` now returns `None`, skips an `ok` key and a current refusal; `_stage_for` queues a legal `refused` entry at `startup`; `_UNFINISHED` adds `refused`; `_classify` reads the live legality flag and lets a newer error/timeout outrank a stale refusal. `AGENTS.experimenting.md` names the retired-refusal rule. Locks: `test_a_legal_refusal_is_retried.py` 4 passed; `test_an_illegal_entry_is_never_pending.py` + `test_the_coverage_check_counts_legal_pairs.py` 13 passed together with it; measure suite 103 passed (57 s); affected tier 71 passed (15.3 s). |
| 2026-12-15 | experiment round | First `comp loop --up-to explore --results 60 --workers 4` wrote the 30 startup rows: 24 ok, 6 error (3 runtime shape, 1 CUDA OOM, 2 signal 9); its next startup pass wrote 2 ok + 4 error before the run was stopped to fix `_classify` (the stale refusal still outranked the new errors). After the fix, `comp loop --up-to explore --results 60 --workers 2` ran 26 short rows (25 ok, 1 signal-9 `optical_mnist_sim`) and 1 retried short row (`optical_mnist_sim` ok): spent 27, stopped `no entries left at the explore stages`, coverage gate PASS. Post census: 77 batches / 5,720 rows; legal 1,594 (1,553 measured, 35 blocked, 6 unattributed); illegal 786 (717 refused, 59 not_measured, 8 measured, 2 unattributed); 0 stale refusals; 30 legal measured fast-weight entries. |
| 2026-12-15 | gates | Static PASS (`ruff format/check`; `pyright` 0 errors; identity locks 107 passed, 10.3 s); base fast suite 1,992 passed, 282 skipped (71.7 s); import-lock 9 passed (22.8 s); full release pass: property 2,216 passed (143.6 s), rest 128 passed / 132 skipped (20.6 s), acceleration 266 passed / 75 skipped (268.6 s), unit 842 passed / 2 xfailed (273.1 s), serial smoke ok; `local gates: PASS`. |
| 2026-12-15 | layout-aware fast weights | `FastWeightPlasticity.initial_psi` keeps the input row count; `step` pools node state/activity onto graphs through `layout.pool` and groups each sample's rows before the Hebbian outer product; `modulate` broadcasts via `layout.pool.broadcast`, sequence tiling, or cell tiling. `TransformerGeometry.activation_layout` now matches its token acts (vocab input, 4× FFN width, readout input); `_BoundSystemBackend` forwards filtered `edge_index`/`batch` through `KernelBackend.train_step`. The two strict xfails are removed and extended; `test_fast_weights_layout_gap.py` 6 passed and with `test_plasticity.py` 24 passed (11.8 s). |
| 2026-12-15 | follow-up experiment round | Targeted `comp measure --seeds 2 --epochs 1` wrote ok rows for `graph_classification`, `proteins` (workers 1) and `tiny_shakespeare` (workers 2). For `memristor_simulation` at workers 1 the spawned workers were OOM-killed (`signal 9` at 0.0 s; `memory.events` `oom_kill` 476→477); single-job in-process retries (seeds 0/1, 44.5 s + 43.4 s) wrote 2 ok rows into `memristor_simulation-explore-20261215T203127.sqlite3`. Post census: 86 batches / 5,752 rows; legal 1,594 (1,557 measured, 34 blocked, 3 unattributed); illegal 786 (717 refused, 59 not_measured, 8 measured, 2 unattributed); gate PASS; 0 stale refusals; 34 legal measured fast-weight entries. Targeted batches also wrote their auto-inserted reference rows; failed pre-fix attempt rows remain as history. |
| 2026-12-15 | follow-up gates | Static PASS (`ruff format/check` repo-wide; `pyright` 0 errors; pyright ratchet held 0/0; identity locks 107 passed, 6.4 s); affected tier 1,380 passed / 207 skipped (78.9 s); base fast suite 1,992 passed / 282 skipped (59.5 s); import-lock 9 passed (22.6 s); focused layout lock 24 passed (11.8 s); full release pass: property 2,216 passed (152.9 s), rest 128 passed / 132 skipped (23.6 s), acceleration 266 passed / 75 skipped (240.4 s), unit 848 passed (229.1 s), serial smoke ok, build/docs ok; `local gates: PASS` (`logs/todo144_followup_release_pass.log`). |
| 2026-12-15 | classification guard | `_classify` reads an `illegal`-caused error row as a refusal only for an illegal pair: a legal pair with a stale refusal followed by a later `illegal`-caused error is classified from that attempt (`unattributed`), so the loop does not requeue a failed pair. Lock extended in `test_a_legal_refusal_is_retried.py`; focused locks 14 passed; measure suite 103 passed (101 s); `ruff format/check` and `pyright` clean on changed files; census probe: 86 batches / 5,752 rows, 0 stale refusals, gate PASS. |
| 2026-12-15 | graph-kwarg forwarding audit | `_sample_pairing` pools a node-row post activity onto its graphs as well as pre; `_broadcast_layout` pools node-row weights for a graph readout. `compose_system`, the null joint wrapper, `_AdaptedSystem` and `SystemModule` forward graph kwargs to the attached backend/pipeline; `JointSystem.train_step`/`forward` protocols and the null joint `forward`/`__call__` accept graph args. Locks added in `test_fast_weights_layout_gap.py` and `test_system_module.py`; focused locks 65 passed (9.2 s); `ruff format/check` and `pyright` clean on changed files. |
| 2026-12-16 | complex substrate bitwise match | `ComplexSubstrate.forward` uses real tensors for matmul when weights are real, ensuring bitwise equality with `DigitalSubstrate`. `SubstrateConfig.complex` defaults to no weight clamping. `SubstrateSpec` round-trips `_complex_emulated` flag. Locks: `test_substrate_reaches_compute_lock`, `test_substrate_spec` pass; property 2216 passed, unit 854 passed. |
| 2026-12-16 | close-out | Regenerated `configs/lab/capability.json` after the `SubstrateConfig.complex` `weight_bounds` default moved to `None`: the only change is the `complex` factory's default; formatted `ontology/substrate/spec.py`; `capability.py --check` and `legality_drift.py --check` are current. TODO143's Remaining work now reads the post-TODO144 census (86 batches / 5,752 rows; 1,594 legal: 1,557 measured, 0 refused, 34 blocked, 3 unattributed; 786 illegal: 717 refused, 59 not_measured, 8 measured, 2 unattributed). Census probe re-run: 0 stale refusals, gate PASS, 34 legal measured fast-weight entries. Focused locks 42 passed (7.9 s); `local gates: static PASS` (format, lint, pyright ratchet, identity locks 107 passed). |

## Remaining work

None for TODO144: the four fast-weight follow-ups are closed.

- **The deferred legality work.** The 56-row drift (52
  `complex_substrate_real_compute` rows + 4 validate-only) and the 8 stored
  illegal-but-measured rows (4 complex + 4 pc_alm) remain TODO128 R3's.
  The gate passes at 1,594 legal (1,557 measured, 34 blocked, 3
  unattributed) / 786 illegal (717 refused, 59 not_measured, 8 measured, 2
  unattributed), 0 stale refusals.
