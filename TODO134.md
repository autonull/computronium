# TODO134 — a claim starts at two fresh boxes

> Continues TODO133 (the loop) and TODO132 (the node). The loop and its
> six rules are unchanged; this page applies the guard to one fresh pair.

The measured state (digits, 2026-12-11):

```text
the reference's tuned point  0.9278 at 3 epochs (numeric-only search)
the walk's best box          0.9806 at 10 epochs
TPE on the walk's box        0.9639 at 3 epochs (--tune, 128 cells)
full 6-axis TPE              0.8889 (25 legal completes)
```

`registration.post_hoc` refuses a claim when *either* box has a cell
before the registration. Both boxes of the digits pair are measured, so
0.9639 vs 0.9278 is an exploratory effect, never a claim. The walk and
the tune produce candidates and references; they cannot carry a claim.

**One idea: a claim is a fresh pair.** Pick two boxes the store has
never measured (same task, same budget, one axis apart), write the
registration, then measure them at five seeds. The first measurement is
the claim; a second one is a coordinate. Exploration guides which pair
is worth running; the fresh pair carries the claim.

## The strategy, in six lines

| # | rule | lives in |
|---|---|---|
| 1 | the queue's unit is the identity that moves, never a row | `defects.Defect.key`; `cli._select_defects` |
| 2 | the cheapest rung that can settle it answers: rule → one cell → batch → claim | `sec.decide` |
| 3 | a verdict is a seed set: cleared, refused, `unstable`; a straddle is named | `triage.seed_set` |
| 4 | a close postdates its defect and clears every seed | `cli._retests`, `defects._passes` |
| 5 | spend is declared before it runs: hours, rounds, cells | `campaign --hours`, `sec --rounds` |
| 6 | the page is a query; the store and `sec.log` are the record | `render_lab_report`, `sec.record` |

Rules 1-4 are TODO133's; 5-6 are the guardrails. This page adds no rule:
rule 4 is why the pair must be fresh.

## What this page is not

- not the tuned box as a claim (both boxes measured: exploratory);
- not the error lane (refused boxes are a free read, not a page);
- not the remote lane (TODO132 closed the update and the restart);
- no new command, no new dependency, no second ledger.

## The one thing that runs

```text
uv run comp claim --registration configs/lab/spiral_*.json \
  --store results/lab/todo130/digits.sqlite3 --task spiral --epochs 3
```

The pair: `spiral`, feedforward vs conv, `update.step_size=0.02`, five
paired seeds, 3 epochs. `spiral` has 0 cells; both boxes are unmeasured
there; the registration is written before them.

## The two numbers

```text
before   spiral: 0 cells; the pair unmeasured; margin 0.01
target   the paired effect with CI, p and MDE; a claim, a coordinate or a named refusal
```

A run that does not move the second line is not this page's work.

## The rounds

| round | batch | done when | lock |
|---|---|---|---|
| **0** | this page: the fresh pair and the guard | the plan names the pair, its budget and what is not the work | — |
| **1** | **the pair**: the registration, then the cells | the cells postdate the registration; `post_hoc` reads false | `test_a_claim_starts_fresh.py` |
| **2** | **the verdict**: the paired effect, its CI, p, MDE | a claim clears; a coordinate or a refusal is named, not retried | the same lock |
| **3** | **the reference**: a claim writes the treatment as the task's reference | `reference.json` gains the spiral box; a coordinate writes nothing | `test_a_claim_moves_the_reference.py` |
| **4** | **the run**: the claim on spiral, an ovh sweep on xor, the page | the page names the pair, its cells and verdict; the xor shard merges by key | the loop and page locks |

One commit per round. Rounds 1-2 spend 10 cells (5 seeds, 2 boxes);
round 4 spends the ovh sweep's budget, merged by key.

## Rules enforced in code

| rule | where | test |
|---|---|---|
| a claim is a first measurement | `registration.post_hoc` | `test_the_loop_decides_and_records.py` |
| the free read is the trainer's rule | `rungs.compatibility_rule` via `search_space.task_refusal` | `test_rungs.py` |
| the pair is one axis apart at one budget | `Registration.verify` | `test_rungs.py` |
| a reference is the task's own | `cli._reference`, `cli._save_reference` | `test_a_reference_is_reserved_per_task.py` |
| each command declares only the flags it reads | `cli._COMMAND_SPECIFIC`, the freeze | `test_each_command_declares_only_the_flags_it_reads.py` |

Planted defects, watched to fail: a registration written after the
cells (the post-hoc guard), a coordinate written as the reference (the
save guard), a pair that moves two axes (the verify lock).

## Definition of done

- [x] The spiral pair is registered before its cells; `post_hoc` false.
- [x] The pair measures at 5 seeds and 3 epochs; CI, p, MDE recorded.
- [x] The verdict is a claim, a coordinate, or a refusal, and the page
      names it (`synthetic_forecast`: negative; `spiral`: a refusal).
- [x] A claim writes the treatment into `reference.json`; a coordinate
      does not (`registration.moved_reference`).
- [x] An ovh sweep on `xor` merges by key; the page counts it.
- [x] The page re-renders with the pair and the shard.
- [x] The capability freeze is current, and the flags lock is green.
- [x] Locks:

```bash
uv run python -c "import optuna, scipy, torchvision, pytest"
uv run python scripts/simplify/capability.py --check
uv run python -m pytest tests/unit/lab/test_rungs.py
uv run python -m pytest tests/unit/lab/test_hpo_uses_successive_halving_under_a_budget.py
uv run python -m pytest tests/unit/lab/test_each_command_declares_only_the_flags_it_reads.py
uv run python -m pytest tests/unit/lab/test_a_claim_starts_fresh.py
uv run python -m pytest tests/unit/lab/test_a_claim_moves_the_reference.py
```

## Success metric

```text
before   spiral: 0 cells | the pair unmeasured
after    one named refusal (spiral, fixed by one rule) and one negative
         pair (synthetic_forecast: -0.0016, p=0.13, MDE 0.0015, 5 seeds)
         no reference moved; the next pair starts from the same reference
```

## Progress

| round | status | evidence |
|---|---|---|
| 0 | **draft 2026-12-11** | this page |
| 1 | **done 2026-12-11** | two fresh pairs, both registered before their cells: `spiral` (refused) and `synthetic_forecast` (feedforward vs recurrent, 5 seeds, 3 epochs) |
| 2 | **done 2026-12-11** | `spiral`: a named refusal (`conv` cannot run on a flat task), fixed by `ad3126f5`; `synthetic_forecast`: -0.0016 [-0.0029, +0.0001], p=0.130, MDE 0.0015, verdict `negative`, gate single-task |
| 3 | **done 2026-12-11** | the save guard: `registration.moved_reference` writes a claim's treatment back and nothing else; `reference.json` is unchanged (the pair is negative); `test_a_claim_moves_the_reference.py` |
| 4 | **done 2026-12-11** | the ovh `xor` sweep (447 cells added, 861 duplicates, 0 conflicts) merged by key; the page counts 3845 cells |

Four findings. First: the free read (`compatibility_rule`) returned `None`
for `conv` on `spiral`, so the pair spent five cells to learn a refusal
the free read should have named; `ad3126f5` makes the free read the
trainer's own rule (`search_space.task_refusal`), and `test_rungs.py`
locks `conv`/`spiral` refused and `conv`/`digits` admitted. Second: the
first pre-registered pair is a negative result - recurrence does not beat
feedforward on `synthetic_forecast` (-0.0016, p=0.13, MDE 0.0015), which
is a result, and it does not move the reference. Third: `claim` measured
a claim but never closed it - `_run_claim` wrote no reference, so the next
run compared against the arm the claim beat; `registration.moved_reference`
writes only a claim's treatment, `test_a_claim_starts_fresh.py` locks the
registration-before-cells order, and `test_a_claim_moves_the_reference.py`
locks the save guard from both sides. Fourth: the guard crashed on a first
claim - `cli._ledger` read the missing default directory as a store
(`sqlite3.OperationalError`), so a claim could not start at two fresh
boxes; the default now reads nothing there, a named ledger that names
nothing is refused (`test_a_claim_starts_fresh.py`).

## Remaining

Nothing on this page. The page re-renders byte-identically from its three
stores (checked 2026-12-11).

The next page continues the loop from the same reference:
`synthetic_forecast` is measured and negative, `spiral` is a named
refusal, and the next pair is a fresh pair the store has not seen.

Deferred to the hygiene pass (Register C): 65 rows in
`tests/test_timeout_marker_policy.py::KNOWN_LONG` name modules that no
longer exist, so that lock stays red until the census is rebuilt.

## The loop pass (2026-12-11)

`comp sec` ran after this page closed. The atlas answered
`synthetic_forecast` in one cell (rung 1, coordinate) and then stopped
twice on a ledger defect: `digits`'s `cab4ed846f0ac0bd` (credit ×
batch-layout) and `aa1873da16cb8a18` (thermodynamic contrast). Both are
illegal rows: rung 0, no cell.

The fix lane then quarantined every open illegal row (100, by its fresh
refusal) and resolved six whose rule moved (the composer stopped
refusing them, so the fresh green row is the close). Two rounds followed:

```text
digits    e5c0130870a74d8b closes 6 arms at 5 seeds (rung 2, coordinate)
circles   00a2705aec47927e clears 4 of 5 seeds, 0 arms (rung 2, refused)
```

The page counts 3863 cells and 49 open defects after the pass.

### The second pass

`citeseer` opened the next pass with a defect of its own: it has no
tuned reference, so its control was the empty box (feedforward), and the
composer refuses that box on a graph task. `cli._legal_control` answers
with the design's first legal one-axis move — the composer's own read,
never a second table — so the graph box is the task's control.

The loop then ran three rounds:

```text
digits   geometry=attention x substrate=analog, rung 3: refused (10 cells)
iris     447f4b8eb128ef3c trains (1 cell, coordinate)
wine     447f4b8eb128ef3c trains (1 cell, coordinate)
```

The page counts 3877 cells and 49 open defects.
