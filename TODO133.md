# TODO133 — sample the space, judge every cell, repair what does not train

> Continues TODO131 (the loop decides, screens, records) and closes its
> queue. TODO132 (the remote node) is done and parked: nothing here
> touches serving, updating or transport.

The system improves when it runs experiments and fixes what they find.
That is the whole loop:

```text
sample  →  judge  →  repair  →  record
comp campaign        triage       comp law / comp fix       sec.log
```

Today the loop works but it is not yet *ready* to run unattended: its
queue inflates (one mechanism reads as 28 defects), it carries arms it
cannot settle (a box above the bar on one seed and below on another), and
arms it cannot close (the moved box's seed was measured before the defect).

## What this page is not

- not the remote lane (TODO132: `server`, `update`, `node.json`);
- not the report lane's design (TODO131 W0): the page re-renders, it is
  not redesigned;
- no new dependency, no scheduler, no second ledger, no second store;
- no hand-written defect: every row is a measured cell.

## The two numbers

```text
today    1357 cells, 206 defects (76 open) in the three report stores
         48 cells closed 28 arms and reopened 15; 49 arms at cartpole refused
target   76 open rows read as ~4 mechanisms, each priced once
         a repair closes on <= 5 cells, and no arm is unclosable
```

A run that does not move the second line is not this page's work.

## What the last samples taught

| finding | measured | what it costs now |
|---|---|---|
| one mechanism reads as many arms | 28 `breast_cancer` arms map to one moved box (`b0f8765275645bb9`); 5 cells closed all 28 | `decide` prices 2 arms a round, so 1 mechanism takes 14 rounds |
| a straddling arm is not a defect | `cartpole` at one box: 23.6 at seed 0, 9.1 at seeds 1-4, bar 20.0 | 49 arms are a coin flip; the lane can never close them |
| an unclosable arm | `char_ngram`/`cifar10` clear on 4 of 5 seeds; seed 0's row predates the defect | 15 arms were closed then reopened; the store cannot re-measure the key |
| the move was not the declaration | moving the arm's own knobs read the bar on 25 cells; the declared point read 0.94-0.96 | fixed (`cli._law_arms`, `cli._retests`); this page keeps the lock |

The first three are the queue's shape, not the science. The fourth is
already enforced; the page's rounds 1-3 make the first three go away
without spending a cell on a cell that will not close.

## The rounds

| round | batch | done when | lock |
|---|---|---|---|
| **0** | this page: the loop, the queue's shape, the reliability bar | the plan names what is not the work | — |
| **1** | **one mechanism, one question**: group the ledger by moved box (`cli._law_arms`), read it in `comp defects` and in `sec.decide` | `comp defects` prints N mechanisms, not 76 arms; `decide` prices a mechanism once | `test_a_mechanism_is_one_question.py` |
| **2** | **unstable is not below-bar**: a box whose seeds straddle its bar reads `unstable` with its spread, by the rule `triage` already holds (`variance > 2 * margin`) | `cartpole`'s 49 arms read `unstable`, not open below-bar defects; no cell spent | `test_a_straddling_arm_is_not_a_defect.py` |
| **3** | **the confirmation retest**: when the moved box's primary seeds predate the defect, the law retests at `seed_plan(_, n, confirmation=True)` | `char_ngram` (11) and `cifar10` (8) close on 5 fresh seeds, ~10 cells | `test_a_confirmation_retest_closes_the_moved_box.py` |
| **4** | **the run that ships it**: one bounded campaign, then one `comp sec` batch, then the page | the page reads the new counts, and every round's row is in `sec.log` | the loop and page locks |

Each round is one commit. Round 4 is the only round that spends cells
without a code change; rounds 1-3 spend none.

## The run, as it will be run

```bash
# one hour of free sampling: the scheduler prices the thinnest tasks first
uv run comp campaign --store results/lab/todo130/v1.sqlite3 --hours 1

# the loop repairs what the samples found, at the cheapest rung;
# the atlas names the tasks, --level names the mechanism a rung 2 moves
uv run comp sec --store results/lab/todo130/v1.sqlite3 --rounds 5 \
  --level update:ortho_adam

# the page reads the stores after the runs
uv run python scripts/reports/todo131_report.py \
  --store results/lab/todo130/v1.sqlite3 \
  --store results/lab/todo130/digits.sqlite3 \
  --store results/lab/todo131/replicate.sqlite3
```

The campaign's own page names cells, open defects, timeouts and errors per
chunk; `sec.log` names one row per decision. Neither is hand-edited.

## Rules enforced in code

| rule | where | test |
|---|---|---|
| one mechanism is one question | `cli._law_arms` groups by moved box | `test_a_mechanism_is_one_question.py` |
| a moved box is built from the declaration | `cli._law_arms` via `space.arm` | `test_the_law_moves_from_the_declared_point.py` |
| the evidence postdates the defect | `cli._retests` | the same lock |
| a straddling arm is `unstable`, not below-bar | `triage.triage(variance=...)` | `test_a_straddling_arm_is_not_a_defect.py` |
| a covered seed falls back to the confirmation plan | `space.seed_plan(confirmation=True)` | `test_a_confirmation_retest_closes_the_moved_box.py` |
| a close needs every seed to clear | `defects._passes` | `test_a_law_fix_closes_on_a_moved_retest.py` |
| a screen names its arms; two arms are one moved box | `cli._select_defects` | `test_a_mechanism_names_its_axes.py` |
| a decision is asked once | `sec.answered` (the log is the memory) | `test_the_loop_decides_and_records.py` |
| every command declares only the flags it reads | `cli._COMMAND_SPECIFIC`, the freeze | `test_each_command_declares_only_the_flags_it_reads.py` |

Planted defects, each watched to fail: a mechanism split back into arms
(the grouping test); a straddling arm re-opened as below-bar; a close on a
predating row (the audit reopens); the declaration bypassed at the law's
call site.

## Readiness (why this makes the loop runnable unattended)

| failure it prevents | today | after |
|---|---|---|
| the queue divides by arms, not questions | 76 rows, 1 question per 28 rows | 76 rows → ~4 mechanisms |
| a coin-flip arm absorbs rounds forever | 49 `cartpole` arms, never closable | 49 arms read `unstable`, out of the queue |
| a move that cannot be evidenced | 15 closes reopened, arms stuck open | the confirmation retest closes them |
| a run's spend is unbounded | `--hours`, a chunk's deadline | the same bounds, and each round's cells are in the page |

The store is still the checkpoint: a killed run resumes by cell key, and a
timeout appends no key (`comp status`, `comp queue` read it).

## One source, and what is deleted

| fact | one home | what it replaces |
|---|---|---|
| a mechanism's box | `cli._law_arms` (from `space.arm`) | an arm's own stale knobs |
| a mechanism's arms | the moved box key | one defect per ladder point |
| a straddling verdict | `triage.variance` | a re-read of the same five seeds |
| a retest's seeds | `space.seed_plan` (primary, confirmation) | a hand-picked seed |
| the queue | `defects.open_defects` | a second list in the page |

Not built: a second runner, a second triage, a per-run log, a scheduler,
a `--seed` that pretends to move the replicate index (`seed_plan` is the
replicate index; the master is not a base). If a command declares `seed`
and no path reads it, round 1 drops it from that command.

## Definition of done

- [ ] `comp defects` reads 76 open rows as mechanisms, and `sec.decide`
      prices each once.
- [ ] `cartpole`'s 49 arms read `unstable` with their spread; none is a
      below-bar defect.
- [ ] `char_ngram` and `cifar10` close on a confirmation retest (5 fresh
      seeds, ~10 cells).
- [ ] A one-hour campaign samples at least three tasks with 0 timeouts
      and 0 job errors.
- [ ] `comp sec` records its rounds in `sec.log`, one per decision, and
      every close names a row that postdates its defect.
- [ ] The page re-renders and names the new cells, defects and claims.
- [ ] Locks:

```bash
uv run python -c "import optuna, scipy, torchvision, pytest"
uv run python scripts/simplify/capability.py --check
uv run python -m pytest tests/unit/lab/test_a_mechanism_is_one_question.py
uv run python -m pytest tests/unit/lab/test_a_straddling_arm_is_not_a_defect.py
uv run python -m pytest tests/unit/lab/test_a_confirmation_retest_closes_the_moved_box.py
uv run python -m pytest tests/unit/lab/test_the_law_moves_from_the_declared_point.py
uv run python -m pytest tests/unit/lab/test_the_loop_decides_and_records.py
uv run python -m pytest tests/unit/lab/test_each_command_declares_only_the_flags_it_reads.py
```

## Success metric

```text
today    arms per mechanism: 28 | unclosable arms: 15 | straddling arms: 49 as defects
         cells per closed mechanism: 5 (after 25 wasted) | loop rounds per mechanism: 14
target   arms per mechanism: 28, priced once | unclosable arms: 0 | straddling arms: named, not defects
         cells per closed mechanism: <= 5 | loop rounds per mechanism: 1
```

The interesting results are the claims, and they are read the same way:
a pre-registered pair at five seeds with its CI, p and MDE, replicated on
a second task (`comp report`; `registration.post_hoc`). This page makes
the queue small enough that the loop can afford to look for them.

## Progress

| round | status | evidence |
|---|---|---|
| 0 | **drafted 2026-12-10** | this page |
| 1 | planned | — |
| 2 | planned | — |
| 3 | planned | — |
| 4 | planned | — |
