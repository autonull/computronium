# TODO131 — the loop that repairs the system, then reports it

The lab is a working loop: 1320 cells, 183 defects (81 open), 6 figures, and a page
that names every claim with its registration. This plan is the loop's own
page: what runs, what each rung costs, and the state the last rounds left.
The report is the loop's last step, not its work.

## The one thing that runs

```text
uv run comp sec --store results/lab/todo130/v1.sqlite3 \
  --tasks breast_cancer --level update:ortho_adam --rounds 5
```

`comp sec` is the SEC loop's driver: it decides the next question from the
store, climbs the cheapest rung that can settle it, triages the result, and
writes one row per round — `results/lab/todo131/sec.log`:

```text
| decision                                         | rung | verdict    | stop    | cells |
| does `update:ortho_adam` close 4dd8c365,b22dd00b? | 2    | coordinate | verdict | 2     |
| does `447f4b8eb128ef3c` train on `breast_cancer`? | 1    | coordinate | verdict | 2     |
| does update=ortho_adam hold on `breast_cancer`?   | 3    | claim      | verdict | 10    |
```

Eight rounds over two runs closed **5 of 15** `breast_cancer` arms; the climb
then added a rung 1 verdict (a box that trains) and a rung 3 verdict (the
committed pair's claim, and the digits crossing replicated on `copy_task`.
The page reads the stores after them: 1320 cells, `breast_cancer` 15 of 20
arms closed. The rules it enforces:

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
| the driver | rungs 0-3 wired | `computronium/lab/sec.py`; `sec.log` |
| rung 1 (one cell, one seed) | asked for a box no row has measured | `sec.decide`; `sec.log` |
| rung 3 (pre-registered claim) | asked only from a committed registration | `sec._claim`; `sec.log` |
| the fix lane | `comp fix --defect` runs the lock, the probe, the retest | `computronium/lab/fix.py` |
| the measured lock | a measured row's lock is the store's query, not a test file | `fix.verdict`; `defects.measured` |
| the lattice | the vision input shapes it; the budget ladders it, not a box | `DEFAULT_LATTICE_DIMS`; `comp cell`; `results/lab/todo131/lattice.sqlite3` |
| the claim on `digits` | a new pair at `step_size=0.02`, registered before its seed | `configs/lab/digits_81833ed493c8d5ee_311321e97b7ce6fc.json` |
| the report | rendered from three stores, byte-reproducible | `docs/report/todo131/report.md` |
| the replication | the digits crossing is a claim on `copy_task` | `results/lab/todo131/replicate.sqlite3` |
| the ledger | 81 open defects, 0 error causes | `docs/report/todo131/report.md`; `comp defects` |
| the next task | the atlas's choice; `--task` narrows | `cli._sec_tasks`; `schedule.coverage_schedule` |

## The work, in the order it repairs the system

### R1 — the climb (done)

`decide` climbs: rung 0 (free: the declared space's refusal, exact seed
repetition, an open illegal box) → rung 1 (one cell, one seed: does it
train?) → rung 2 (a 2-seed screen) → rung 3 (the claim, only from a
registration with no pair yet). `sec.settle` names the rung that decided.

- **done** the log shows a rung 1 verdict on an unmeasured box
  (`447f4b8eb128ef3c` trains on `breast_cancer`) and a rung 3 verdict on the
  committed pair (`update=ortho_adam`, +0.5368 [+0.4298, +0.5930], p=0.0076,
  MDE 0.0823, n=5), each stop naming `verdict`;
- **done** the task is the atlas's order (`cli._sec_tasks`): `--tasks` names
  the set, `--task` narrows to one, and with neither the store's census (else
  the registry) is the set — the log's two rungs came from that order;
- **never** climb after a cheaper rung decided; **never** run rung 3 without
  a registration (`sec._claim` reads `post_hoc` and `contrast`);
- **locks**: `test_the_loop_decides_and_records.py` — an unmeasured box asks
  rung 1, an open illegal box is a free rung, a registered pair asks the
  claim, and `settle` names a rung 1 verdict as definitive.

### R2 — the fix lane (done)

`comp fix --defect <key>` runs the defect's own lock first. A lock that
already passes names no mechanism, so the lane refuses before it spends a
cell. A failing lock is followed by the defect's probe, then the same lock
again; the defect closes only when the lock failed then passed and the
cell's value moved. The resolve row carries both values.

- **done** `computronium/lab/fix.py`; `round.run` runs its locks through the
  same `fix.lock`, so one home runs every lock;
- **done** the lane refuses today's ledger: its below-bar arms have passing
  locks, so no fix is claimed until a lock names the mechanism;
- **locks** `test_a_defect_closes_only_on_a_moving_cell.py`: a passing lock
  closes nothing, both locks passing beside an unmoved cell is V9's false
  close, and a moved cell under a passing retest closes with both values.

### R3 — the report, delivered (done)

The page is a query over the stores; the loop's job is to give it claims to
name. Delivered in this order:

1. the loop's rounds are in `results/lab/todo131/sec.log` — every row names
   its rung, verdict, stop and cells;
2. the report re-renders from the stores after the rounds
   (`scripts/reports/todo131_report.py`);
3. the rung 3 row names the claim's CI, p, MDE and n, and the page's first
   claim is the crossing replicated on `copy_task` (+0.0265 [+0.0107,
   +0.0415], p=0.0076, MDE 0.0155, n=5), with its committed registration;
4. the page re-rendered after the last round is byte-reproducible from the
   same stores.

**Delivery checklist** (the loop's last step):

```text
[x] comp sec ran, and every round has rung, verdict, stop and cells
[x] every claim names a committed registration, and its cells postdate it
[x] every unregistered interval is named as a gap, not as a claim
[x] report.md re-rendered after the last round; figures on disk
[x] the page's figures are byte-identical on a second render
```

## What remains (the next cycle)

The plan's slices are done; the queue is the next cycle, in this order:

1. **one failing lock per mechanism (done).** 81 defects are open, and
   the locks the ledger named already passed (`comp fix` refused the first
   with `1 passed in 8.66s`), so the lane closed none before it spent a
   cell. The lock was the defect, not the mechanism: a measured row's
   condition is its box's latest cell against its bar, and the store
   answers it (`fix.verdict`; `defects.measured`). The 81 rows now name no
   test: `triage` leaves `test` empty, and `comp fix` judges the store,
   then re-measures the row's own box at a fresh seed in its own store
   (`cli._remeasure`; the copied probe wrote the default store, so the
   row's cell never moved). `comp fix --defect 4dd8c365` on
   `breast_cancer`: lock before `val_acc=0.6316 vs bar 0.6316`, lock after
   `val_acc=0.3684`, row still open — a fresh seed reads the arm at
   chance, so the move is the law's (V13), not the lane's.
2. **the registration's first task is claimed (done).** The digits
   crossing replicates on `copy_task` (+0.0265 [+0.0107, +0.0415],
   p=0.0076, n=5). The crossing on `digits` was not a claim: `comp claim`
   read `nothing to run` and a post-hoc coordinate (+0.0317, p=0.1206,
   n=5), and a fresh registration on the same pair was refused by the
   ledger (`a cell for these arms predates the registration in the
   ledger (5 store(s))`) — the control at `step_size=0.1` is reused by
   every pair, so reusing it is the circle. A new pair at
   `step_size=0.02`, both arms unmeasured, registered before its first
   seed (`configs/lab/digits_81833ed493c8d5ee_311321e97b7ce6fc.json`),
   read a claim: `geometry=conv` +0.8072 [+0.7744, +0.8350], p=0.0076,
   MDE 0.0306, n=5, single-task on `digits`.
3. **cheap-first breadth (done).** `cli._sec_tasks` started a fresh store
   at the registry's alphabetical first task (`acrobot`, 115 s per cell),
   not the cheapest: `schedule.coverage_schedule` now takes the pilot's
   price and an unpriced task sorts after every priced one
   (`cli._pilot_prices`), so breadth is a gate, not a bill.
4. **the lattice cell's fixed-point (done).** The primitive now composes a
   vision input, but every `spatial_lattice` cell without an explicit
   `lattice_dims` was refused: a box's params are floats, so a tuple
   dimension cannot be declared in one (2 of 3 cifar10 cells at 1 epoch
   read `spatial_lattice topology requires lattice_dims`). The builder now
   starts from `DEFAULT_LATTICE_DIMS` and the budget constrains depth,
   then width (`_constrain_spatial_lattice_dims`), so the ladder is
   `--param_budget` and `comp cell` measures a declared box
   (`results/lab/todo131/lattice.sqlite3`, cifar10, 1 epoch, seed 0):

   | budget | val_acc | walltime s |
   |---:|---:|---:|
   | 5,000 | 0.1744 | 24.0 |
   | 50,000 | 0.3676 | 33.7 |
   | 200,000 | 0.4123 | 74.2 |

   Every rung clears the 0.1 bar, so the field learns; the old read (0.1 at
   the bar) was the refusal's row, not the lattice's.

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
| the climb asks the cheapest rung that settles it | `sec.decide`, `sec.settle` |
| a fix needs a failing lock and a cell that moved | `fix.run` |
| a measured row's lock is the store, not a test file | `fix.verdict`; `defects.measured`; `triage` names no test |
| an untouched task is priced before it is run | `schedule.coverage_schedule`; `cli._pilot_prices` |
| a dimension a box cannot declare is derived from its input | `_geometry_builders.DEFAULT_LATTICE_DIMS` |
| an illegal box closes on its rule's fresh refusal | `fix.quarantine`; `sec._free` reads the rule, not the cause |
| a vision input is the lattice's shape source | `build_geometry_config_dispatch` |
| a declaration typo is one named line, not a traceback | `cli.main` |
| a watchdog is the box's price, not one cap for every arm | `cli._price`, `_per_box_specs`; `--timeout` overrides it |
| a probe that cannot run is a refusal, not a crash | `fix.probe` |
| a round that raises is a refused row, not a crashed log | `cli._sec_settle` |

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
L0 the driver: decide, climb, triage, record, stop             DONE (rungs 0-3)
L1 the climb: rungs 0-3 wired, the first definitive stops      DONE
L2 the fix lane: a defect closes on its failing test, once      DONE
L3 the report: re-rendered after the rounds, byte-reproducible  DONE (W0 locks)
```

## Success metric

```text
rounds recorded without rung/verdict/stop/cells : rounds        (target 0)
decisions asked twice                           : rounds        (target 0)
defects closed without a failing lock           : closes        (target 0)
claims in the report with CI, p, MDE, n         : claims        (target 0 without)
committed registrations the page names          : unnamed       (target 0)
unregistered intervals named as claims          : gaps          (target 0)
figures naming store/task/seeds/n              : figures without (target 0)
screen verdicts disagreeing with 5              : arms read at both (target 0)
error causes open (a capability gap)            : fixed or quarantined (target 0)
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
| W12 the climb | rung 1 on an unmeasured box; rung 3 on the committed pair | `results/lab/todo131/sec.log` |
| W13 the fix lane | a passing lock refuses before a cell; a moved cell closes | `computronium/lab/fix.py`; `tests/unit/lab/test_a_defect_closes_only_on_a_moving_cell.py` |
| W14 the replication | the digits crossing on `copy_task`: +0.0265 [+0.0107, +0.0415], p=0.0076, n=5 | `docs/report/todo131/report.md`; `results/lab/todo131/replicate.sqlite3` |
| W15 the quarantine lane | 15 error causes closed: 13 quarantined, the graph box on its declared rule, the lattice box measured at 1 epoch | `results/lab/todo130/v1.sqlite3`; `comp fix` |
| the loop | 5 recorded rounds: 3 screens, a rung 1 climb, a rung 3 claim | `results/lab/todo131/sec.log` |
