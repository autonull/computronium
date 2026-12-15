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

**Status: active, drafted 2026-12-15 at `fc0515da`.** Successor to
`TODO143.md`.

## Done when

- [ ] A stored refusal settles a key only while `refusal_for` still refuses
      it: `execute_jobs` re-runs the 30 fast-weight pairs, still skips an
      `ok` key and a current illegal refusal, and does not duplicate a
      refusal row. Lock: `test_a_legal_refusal_is_retried.py` (a stale
      refusal is retried; an `ok` key and an illegal refusal stay settled);
      `test_a_refusal_spends_no_measurement.py` still passes.
- [ ] The loop queues a legal `refused` entry at `startup` and never queues
      an illegal entry; the 30 stale entries enter the pending list. Lock:
      `test_an_illegal_entry_is_never_pending.py` plus a legal-refused case.
- [ ] `comp report --gate coverage` fails while a legal pair is classified
      `refused` and passes once the 30 are retried; an illegal `refused`
      entry does not fail it, and the ratchet compares the same unfinished
      set. Lock: `test_the_coverage_check_counts_legal_pairs.py` extended
      with the legal/illegal refused cases.
- [ ] The 30 legal `plasticity=fast_weights` pairs each carry a row from the
      current code; the legal `refused` count is 0; the loop spends 60
      results if every cell trains (startup seed 0 / 2 epochs, then short
      seed 1 / 1 epoch) and the gate is PASS again. A cell that does not
      train is triaged as a live defect or capability gap per
      `AGENTS.experimenting.md`, not left as a stale refusal.
- [ ] `AGENTS.experimenting.md` names the retired-refusal rule: a stored
      refusal is retired with its rule and a legal pair is queued again.
      `TODO143.md`'s census split is corrected to 1,594 legal / 786 illegal
      / 8 illegal measured.
- [ ] Code round green: `static` plus the fast suite; the release pass at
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

## Design decisions (binding for this plan)

- **A refusal is settled only while it refuses.** `refusal_for` is the one
  evaluator. A stored `refused` row is a box statement from the code that
  wrote it; it settles the key only while the current `refusal_for` returns
  the same refusal. If `refusal_for` returns `None`, the job is re-run.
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

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | census | the loop cannot see 30 legal `refused` entries | `scripts/probes/todo144_stale_refusal_census.py`: 30 entries, 31 rows, 405.5 s, all cause `dynamics_plasticity_compatibility`; gate PASS; TODO143 split corrected |
| 2 | stale refusal settles | `settled_keys` includes `refused`; `execute_jobs` skips before `refusal_for` | retry a refused key when `refusal_for` now returns `None`; keep an `ok` key and a current refusal settled; lock `tests/unit/measure/test_a_legal_refusal_is_retried.py` |
| 3 | loop pending | `_stage_for` queues only legal `not_measured`/`thin` | a legal `refused` entry is `startup`; an illegal entry stays `None`; lock `test_an_illegal_entry_is_never_pending.py` plus the new case |
| 4 | coverage gate | `_UNFINISHED` is `not_measured`, `thin` | add `refused`; legal refused fails, illegal refused passes; the ratchet reads the same set; lock `test_the_coverage_check_counts_legal_pairs.py` |
| 5 | docs | methodology does not name the retired-refusal rule; TODO143 split stale | add the rule to `AGENTS.experimenting.md`; correct TODO143's Remaining work to 1,594 legal / 786 illegal / 8 illegal measured |
| 6 | experiment round | the 30 fast-weight pairs are unmeasured | run `comp loop --up-to explore` at two seeds (60 rows floor), triage failures per `AGENTS.experimenting.md`, gate PASS |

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

## Remaining work

- **The 30 stale refusals.** They are the `plasticity=fast_weights` pair on
  30 tasks; 31 stored refusal rows; stored price sum 405.5 s (task price,
  not the fast-weight cell). The loop queues them at `startup`: 30 rows at
  seed 0 / 2 epochs, then 30 short rows at seed 1 / 1 epoch for the entries
  that pass; 60 results are the floor if every cell trains. The cheapest
  first are iris 0.2 s, wine 0.3 s, graph_classification 0.3 s, diabetes
  0.6 s, cora 0.7 s, citeseer 1.0 s; the most expensive are
  tiny_shakespeare 141.3 s, fashion_mnist 35.5 s, kmnist 30.9 s,
  memristor_simulation 29.6 s, optical_mnist_sim 28.5 s. Any
  `error`/`timeout`/`blocked` cell is a defect probe or capability gap per
  `AGENTS.experimenting.md`, not a verdict.
- **The deferred legality work.** The 56-row drift (52
  `complex_substrate_real_compute` rows + 4 validate-only) and the 8 stored
  illegal-but-measured rows (4 complex + 4 pc_alm) remain TODO128 R3's.
  `TODO143.md`'s coverage split is corrected here to 1,594 legal / 786
  illegal / 8 illegal measured; the gate still passes only after the 30
  stale refusals are measured.
