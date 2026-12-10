# TODO131 — the loop that repairs the system, then reports it

The lab is a working loop: 1289 cells, 183 defects (96 open), 6 figures, and a page
that names every claim with its registration. This plan is the forward path
through that loop: what runs today, what is not wired yet, and the order in
which the system gets repaired. The report is the loop's last step, not its
work.

## The one thing that runs

```text
uv run comp sec --store results/lab/todo130/v1.sqlite3 \
  --task breast_cancer --level update:ortho_adam --rounds 5
```

`comp sec` is the SEC loop's driver: it decides the next question from the
store, climbs the cheapest rung that can settle it, triages the result, and
writes one row per round — `results/lab/todo131/sec.log`:

```text
| decision                                          | rung | verdict    | stop    | cells |
| does `update:ortho_adam` close d4ce0a3b,f93f0c4c?  | 2    | refused    | n_max   | 0     |
| does `update:ortho_adam` close 094c9885,85ad54eb?  | 2    | refused    | n_max   | 0     |
| does `update:ortho_adam` close 4dd8c365,b22dd00b?  | 2    | coordinate | verdict | 2     |
```

Eight rounds over two runs closed **5 of 15** `breast_cancer` arms, and the
page reads the stores after them: 1289 cells, `breast_cancer` 15 of 20 arms
closed. The rules it already enforces:

- a decision is asked once; the log is the loop's memory, so a refusal
  prices the next batch, not the same one;
- a defect stops the rounds until it is fixed — a defective box is not a
  comparison;
- the mechanism is declared once (`--level`); the arms are the loop's choice;
- rung 0 costs no cell, and its rule is exact repetition across seeds, never
  a thin spread (a 1/114 ruler's neighbours are quantization) nor a mixed
  budget (a 10-epoch cell is not a 3-epoch seed).

## Where the loop stands (2026-12-10)

| part | state | evidence |
|---|---|---|
| the driver | rungs 0 and 2 wired | `computronium/lab/sec.py`; `sec.log` |
| rung 1 (one cell, one seed) | not wired into the climb | `comp probe` exists |
| rung 3 (pre-registered claim) | not wired into the climb | `comp claim` exists |
| the fix lane | named defects stop the loop; no `comp fix` | `triage.py`, `defects.py` |
| the report | rendered from the stores, byte-reproducible | `docs/report/todo131/report.md` |
| the ledger | 96 open defects (`breast_cancer` 5, `digits` 8) | `docs/report/todo131/report.md` |
| the next task | declared by hand (`--task`) | `experiment/registry/schedule.coverage_schedule` |

## The work, in the order it repairs the system

### R1 — the climb (next)

`comp sec` answers every question with rung 2, even when a cheaper rung could
decide. Wire the ladder into `decide`: rung 0 (free: wiring, compatibility,
an illegal box) → rung 1 (one cell, one seed: does it train?) → rung 2 (a
2-seed screen) → rung 3 (the claim, only from a registration written before
its first cell). Stop at the first rung whose verdict is definitive.

- **done when** the loop's log shows a rung 1 verdict on a box that rung 0
  left ambiguous, and a rung 3 verdict on a pair whose registration is
  committed, with the stop reason naming the rung that decided;
- **done when** the task is the atlas's choice (`coverage_schedule`), not
  `--task`: breadth is a gate, and an untouched task leads the next cycle;
- **never** climb after a cheaper rung decided; **never** run rung 3 without
  a registration (`registration.post_hoc` refuses one written after a cell);
- **locks**: the climb's stop rule, and a rung 3 that refuses a post-hoc
  registration (`test_the_loop_decides_and_records.py` extends).

### R2 — the fix lane (next)

The loop stops at a defect and prints `FIX first`; nothing in the code fixes
it. A fix is one named mechanism, one failing test, and one cell that moves:

- **done when** `comp fix --defect <key>` runs the defect's own `probe` under
  its `test`, and closes the defect only when the test fails before the fix
  and passes after, with the cell's before/after in the row;
- **never** close a defect on a green test (V9's retune closed a below-bar arm
  on an unmoved cell);
- **locks**: a fix that moves neither the test nor the cell is not a fix
  (`test_a_defect_closes_only_on_a_passing_retest.py` is the shape).

### R3 — the report, delivered (last)

The page is a query over the stores; the loop's job is to give it claims to
name. Deliver in this order:

1. the loop's rounds are in `results/lab/todo131/sec.log` (rung, verdict,
   stop, cells on every row);
2. the report renders from the stores after the rounds:
   `scripts/reports/todo131_report.py --store … --out docs/report/todo131`;
3. every table has a live cell in `results/lab/todo131/` or `configs/lab/`;
   every claim names its CI, p, MDE, n and its registration; every figure
   names its store, task, seeds and n;
4. the page is byte-reproducible from the same stores (a lock), and the store
   is refreshed from a second run, not by hand.

**Delivery checklist** (the loop's last step):

```text
[ ] comp sec ran, and every round has rung, verdict, stop and cells
[ ] every claim names a committed registration, and its cells postdate it
[ ] every unregistered interval is named as a gap, not as a claim
[ ] report.md re-rendered after the last round; figures on disk
[ ] the page's figures are byte-identical on a second render
```

## Lessons (enforced, not re-learned)

| lesson | one home |
|---|---|
| a screen spends 2 seeds, a claim 5 | `space.SCREEN_SEEDS`, `stats.MIN_SEEDS`; `report` refuses n<5 |
| a screen names its arms; a typo prices no queue | `cli._select_defects`; `comp law --defect` |
| a mechanism names each axis once; the evidence is the moved box | `cli._law_moves`, `cli._law_arms`; `defects.law_fix` |
| one moved box closes every original arm it explains | `defects.law_fix` takes the original boxes |
| a screen's cells are post-hoc for its claim | `registration.post_hoc`; register before the screen |
| a closure names its n; the evidence is the moved row | `defects._close`, `_campaign_page` |
| a timeout is named, never a closed cycle | `_campaign_page` |
| a training retest closes no rule's refusal | `defects._training` |
| the library is the index: a task row, a primitive row per axis | the capability freeze; V14's 0 gaps |
| an illegal box is quarantined, never trained | `triage.rule_for_box`, `quarantine` |
| the queue's price is the box's, not the arm's | V15's 53 legal moves per arm |
| a partial retest is the defect it was | `CellResult.clears` |
| the composer asks the declared space before it composes | `search_space.task_refusal`, `evaluate._compose_cell` |
| a lane refusal is named by its rule, not by its batch message | `triage.rule_named`, `rule_for_box(box, task)` |
| a dead pool is a fresh pool, not a cell's row | `pool._run`; `test_a_dead_pool_is_not_a_cell_error.py` |
| a claim is its registration's pair, not a reference move | `registration.contrast`; `comp claim` and the page share it |
| a directory's files are not all registrations | `registration.load_all` |
| a claim no registration names is a gap, not a claim | `_Claims.unregistered`; the page names it |
| a post-hoc margin names no claim, so the gap stays named | `_Claims.named` skips a post-hoc registration |
| a fresh store is not a fresh pair | `registration.post_hoc` reads every store the page names |
| a claim's report reads the registration's control | `_run_claim`'s rung-3 report |
| a claim's guard reads the ledger, not one store | `cli._ledger`; `--ledger` is the scope |
| a budget is part of the cell, not the seed | `sec._scores` keys on `epochs` |
| a repeated value is exact repetition, not a thin spread | `sec.seed_defect`; quantization is not a defect |
| a decision is asked once | `sec.answered`; the log is the memory |

## Bans

- No fixed report per question; a report is a query over the stores.
- No figure without its store, task, seeds and n.
- No claim without its registration; an interval without one is a gap.
- No claim at a screen's seeds; no screen at a claim's price.
- No verdict that closes a mechanism: a low cell is a defect probe first.
- No rung after a cheaper rung decided; no defect closed without a failing
  test.

## Definition of done

```text
L0 the driver: decide, climb, triage, record, stop             DONE (rungs 0 and 2)
L1 the climb: rungs 0-3 wired, the first definitive stops      next
L2 the fix lane: a defect closes on its failing test, once      next
L3 the report: re-rendered after the rounds, byte-reproducible  ready (W0 locks)
```

## Success metric

```text
rounds recorded without rung/verdict/stop/cells : rounds        (target 0)
decisions asked twice                           : rounds        (target 0)
claims in the report with CI, p, MDE, n         : claims        (target 0 without)
committed registrations the page names          : unnamed       (target 0)
unregistered intervals named as claims          : gaps          (target 0)
figures naming store/task/seeds/n              : figures without (target 0)
screen verdicts disagreeing with 5              : arms read at both (target 0)
char_ngram error causes open                    : fixed or quarantined (target 0 of 35)
library boxes resolving in the freeze           : unresolved    (target 0)
```

## What is already done (the evidence)

| slice | result | evidence |
|---|---|---|
| W0 the example report | page + 6 figures, byte-reproducible, 0 cells | `docs/report/todo131/report.md`; 3 locks |
| W1 the 8 `digits` arms | screened at 2 seeds: 0 closed, 8 refused | `docs/pilot/todo131/W1.md` |
| W2 the 35 error causes | 5 real raises; 35 closed: 0 open | `docs/pilot/todo131/W2.md` |
| W3 the 2 reopened arms | `substrate=analog` refused at 2 seeds | `docs/pilot/todo131/W3.md` |
| W4 a resume | not needed; the store is the checkpoint | — |
| W5 the crossing | `geometry=attention x substrate=analog`: refused | `docs/pilot/todo131/W5.md` |
| W6 the update screen | `update=ortho_adam`: 2 closed; claim post-hoc | `docs/pilot/todo131/W6.md` |
| W7 the pre-registered claim | `ortho_adam` vs euclidean, +0.4842, p=0.0043, n=5 | `docs/pilot/todo131/W7.md` |
| W8 the page's reader | registrations named, not moves; 1 gap | `docs/pilot/todo131/W8.md` |
| W9 the digits gap | a fresh store is not a fresh pair: refused | `docs/pilot/todo131/W9.md` |
| W10 the guard's scope | the guard reads the ledger; refused before a cell | `docs/pilot/todo131/W10.md` |
| W11 the declared scope | the registration decides the tasks the page reads | `lab_report._claims`; tests |
| the loop | 8 rounds, 5 of 15 arms closed, every round recorded | `results/lab/todo131/sec.log` |
