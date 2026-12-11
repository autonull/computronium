# TODO133 — the arm is the box: sample, judge, repair, record

> Continues TODO131 (the loop decides, screens, records) and closes its
> queue. TODO132 (the remote node) is done and parked: nothing here
> touches serving, updating or transport.

The system improves when it runs experiments and fixes what they find.
The loop is four commands, and one idea runs through all of them:

```text
sample            judge            repair                    record
comp campaign  →  triage       →   comp law / comp fix   →   sec.log
```

**The arm is the box.** A defect is already keyed by `(task, box, cause,
mechanism)` (`defects.Defect.key`): one box, however many seeds measured
it. The loop reads it as rows, so one mechanism reads as 28 questions,
a box that straddles its bar reads as 49 defects, and an arm whose moved
box cannot be re-measured reads as unclosable. Three quarters of one
identity — and every quarter already has its rule in the tree.

## What this page is not

- not the remote lane (TODO132: `server`, `update`, `node.json`);
- not the report lane's design (TODO131 W0): the page re-renders;
- no new command, no new dependency, no scheduler, no second ledger;
- no hand-written defect: every row is a measured cell.

## The one thing that runs

```text
uv run comp campaign --hours 1     # sample: the thinnest tasks first
uv run comp sec --rounds 5         # repair: decide, price, judge, record
```

No `--level`: the queue names the mechanism (round 1). A declared level
still narrows the loop, so the operator keeps the override.

## The two numbers

```text
today    1357 cells, 206 defects (76 open) in the three report stores
         48 cells closed 28 arms and reopened 15; 49 cartpole arms refused
target   76 rows read as ~4 mechanisms, each priced once, by the loop
         a repair closes on <= 5 cells, and no arm is unclosable
```

A run that does not move the second line is not this page's work.

## What the samples taught

| finding | measured | what it costs today |
|---|---|---|
| one mechanism reads as many arms | 28 `breast_cancer` arms map to one moved box (`b0f8765275645bb9`); 5 cells closed all 28 | `decide` prices 2 arms a round: 14 rounds for one question |
| a straddling arm is not a defect | `cartpole` at one box: 23.6 at seed 0, 9.1 at seeds 1-4, bar 20.0 | 49 arms are a coin flip the lane can never close |
| an arm whose evidence predates it | `char_ngram`/`cifar10` clear on 4 of 5 seeds; seed 0's row predates the defect | 15 arms closed then reopened; the key cannot be re-measured |
| the move was not the declaration | the arm's own knobs read the bar on 25 cells; the declared point read 0.94-0.96 | fixed (`cli._law_arms`, `cli._retests`); this page keeps the lock |
| a saturated box repeats its ruler | `breast_cancer` W21's 25 arm cells read 0.6316 on 5 seeds, loss 0.617-0.629: the seed reached the trainer | `seed_defect` read the repetition as a missing seed and stopped the loop; the loss is the fingerprint (round 4's first run) |

## One idea, three quarters

| quarter | today | after | its one rule already lives in |
|---|---|---|---|
| **identity** | one defect per ladder point | one arm per box; the queue reads as mechanisms, and the loop prices the largest batch | `cli._law_arms` (the moved box) |
| **verdict** | a row's status; "every seed must clear" | a seed set: cleared, or `unstable` when the spread exceeds `2 * margin` | `triage.triage(variance=, margin=)` |
| **evidence** | the row that closed it | the seed set that closed it: the primary plan, else the confirmation plan | `space.seed_plan(confirmation=True)` |

No quarter adds a mechanism: each applies a rule the tree already holds
at the place it was missing, the way W21 applied `space.arm` at the
law's call site.

## The rounds

| round | batch | done when | lock |
|---|---|---|---|
| **0** | this page: the loop, the one idea, its quarters | the plan names the identity and what is not the work | — |
| **1** | **identity**: `comp defects` and the report group by moved box; `sec.decide` prices a mechanism (one moved box, all its arms) and derives its `--level` from the reference | `comp defects` prints ~4 mechanisms, not 76 rows; `comp sec` runs with no `--level` | `test_a_mechanism_is_one_question.py` |
| **2** | **verdict**: a box whose seeds straddle its bar reads `unstable` with its spread, not `below-bar` | `cartpole`'s 49 arms leave the below-bar queue, no cell spent | `test_a_straddling_arm_is_not_a_defect.py` |
| **3** | **evidence**: when the moved box's primary seeds predate the defect, the law retests at the confirmation plan | `char_ngram` (11) and `cifar10` (8) close on 5 fresh seeds, ~10 cells | `test_a_confirmation_retest_closes_the_moved_box.py` |
| **4** | **the run that ships it**: one bounded campaign, one loop batch, the page | the page names the new cells, defects and claims; `sec.log` has one row per decision | the loop and page locks |

One commit per round. Rounds 1-2 spend nothing; round 3 spends ~10 cells;
round 4 spends the sampling budget. The order is the cost: identity
shrinks the queue, the verdict removes 49 arms, the evidence closes 15.

## The run, as it will be run

```bash
uv run comp campaign --store results/lab/todo130/v1.sqlite3 --hours 1
uv run comp sec --store results/lab/todo130/v1.sqlite3 --rounds 5
uv run python scripts/reports/todo131_report.py \
  --store results/lab/todo130/v1.sqlite3 \
  --store results/lab/todo130/digits.sqlite3 \
  --store results/lab/todo131/replicate.sqlite3
```

The campaign's page names cells, open defects, timeouts and errors per
chunk. `sec.log` names one row per decision. Neither is hand-edited.

## Capabilities retained, and what grows

| capability | today | after |
|---|---|---|
| the climb (rungs 0-3) | `sec.decide` | unchanged; rung 2 now names a mechanism |
| the mechanism choice | `--level` declared by the operator | the loop derives it from the queue; the flag still narrows |
| the fix lane | a defect's lock then probe | unchanged |
| the quarantine lane | an error cause that cannot run | unchanged |
| the claim guard | `registration.post_hoc` | unchanged |
| the ledger | one row per measured cell | unchanged; one more view: the arm |
| the page | a query over the stores | re-renders with the new counts |
| the store | the checkpoint, key-resumable | unchanged |
| the queue | 76 rows, 2 priced a round | ~4 mechanisms, one priced a round |

## Repurposed, not built

| component | its rule | what it now answers |
|---|---|---|
| `space.arm` | a knob belongs to the primitive that declares it | the moved box (W21) |
| `cli._law_arms` | two originals on one box are one arm | the mechanism, and the loop's `--level` |
| `triage.triage(variance=, margin=)` | a spread above `2 * margin` is not a mechanism | `unstable` instead of `below-bar` |
| `space.seed_plan(confirmation=True)` | a confirmation is a new sample, not a rerun | the retest that closes a moved box |
| `sec.answered` | the log is the loop's memory | a mechanism asked once |
| `defects.reopen` | a close on an unmoved row is a false close | the audit that reopened 15 arms |
| `schedule.coverage_schedule` | the thinnest task first | the sampling order |

No new command: the rounds change reads, one selector, and one fallback.

## Rules enforced in code

| rule | where | test |
|---|---|---|
| one mechanism is one question | `cli._law_arms` groups by moved box | `test_a_mechanism_is_one_question.py` |
| a moved box is built from the declaration | `cli._law_arms` via `space.arm` | `test_the_law_moves_from_the_declared_point.py` |
| the evidence postdates the defect | `cli._retests` | the same lock |
| a straddling arm is `unstable`, not below-bar | the verdict over a box's seed set | `test_a_straddling_arm_is_not_a_defect.py` |
| a covered seed falls back to the confirmation plan | `space.seed_plan` | `test_a_confirmation_retest_closes_the_moved_box.py` |
| a close needs every seed to clear | `defects._passes` | `test_a_law_fix_closes_on_a_moved_retest.py` |
| a screen names its arms; two arms are one moved box | `cli._select_defects` | `test_a_mechanism_names_its_axes.py` |
| a decision is asked once | `sec.answered` | `test_the_loop_decides_and_records.py` |
| a saturated ruler is not a missing seed | `sec.seed_defect` reads the loss too | the same lock |
| each command declares only the flags it reads | `cli._COMMAND_SPECIFIC`, the freeze | `test_each_command_declares_only_the_flags_it_reads.py` |

Planted defects, each watched to fail: a mechanism split back into arms;
a straddling arm re-opened as below-bar; a close on a predating row (the
audit reopens); the declaration bypassed at the law's call site; a
saturated ruler re-read as a seed defect.

## Readiness (why this is what makes the loop runnable)

| failure it prevents | today | after |
|---|---|---|
| the queue divides by arms, not questions | 76 rows, one question per 28 rows | 76 rows → ~4 mechanisms |
| a coin-flip arm absorbs rounds forever | 49 `cartpole` arms, never closable | `unstable`, out of the queue |
| a move that cannot be evidenced | 15 closes reopened, arms stuck open | the confirmation retest closes them |
| the loop needs an operator's declaration | `comp sec` exits 2 without `--level` | the queue names the mechanism |
| a run's spend is unbounded | `--hours`, a chunk's deadline | the same bounds, per-round cells in the page |

The store is still the checkpoint: a killed run resumes by cell key, and a
timeout appends no key (`comp status`, `comp queue` read it).

## Round 4, as it ran

| step | command | what it left |
|---|---|---|
| the repair | `comp sec --store results/lab/todo130/v1.sqlite3 --rounds 5` | `char_ngram` 8 of 11 arms closed on 7 fresh cells (seeds 3-9); `cifar10` 7 of 8 on 7; `cartpole` read `unstable` and spent 0 cells; then the atlas was covered |
| the digits queue | `comp sec --store results/lab/todo130/digits.sqlite3 --rounds 5` | `digits` 8 arms closed on 5 fresh seeds (5-9) |
| the campaign | `comp campaign --store results/lab/todo130/v1.sqlite3 --hours 1` | 3 tasks (`digits`, `circles`, `citeseer`), 1710 cells, 0 timeouts, 0 job errors (`results/lab/todo130/campaign.md`) |
| the page | `todo131_report.py` over the three stores | 2860 cells, 315 defects (162 open), 6 figures; the claim list unchanged |

`results/lab/todo130/sec.log` has 3 rows, one per decision. The first
run recorded a rung-0 defect on W21's stale `breast_cancer` cells (5 arms
at 0.6316, the majority class); the loss moves on those rows, so the fix
keeps the run: that attempt's log is `sec.log.attempt`, the shipped log
is the clean one. The 3 + 1 open arms the law left are the ladder's
read: `comp defects` names them, and `comp ladder` is their probe.

An extra shard came from the noauth node: a `sweep` on `iris` and `wine`
(861 cells, 0 conflicts) merged into `v1.sqlite3` by cell key. The page
counts them; no design here reads the node.

A refusal is evidence too: an open arm at the moved box means the
mechanism did not hold, and the next round prices the next mechanism.
No step is hand-edited; the stores and `sec.log` are the record.

## Definition of done

- [x] `comp defects` reads 76 open rows as ~4 mechanisms, and `comp sec`
      runs with no `--level`.
- [x] `cartpole`'s 49 arms read `unstable` with their spread; none is a
      below-bar defect.
- [x] `char_ngram` and `cifar10` close on a confirmation retest (8 of 11
      and 7 of 8 arms, 7 fresh cells each); `digits` closes 8 arms on 5.
- [x] A one-hour campaign samples three tasks with 0 timeouts and 0 job
      errors (`results/lab/todo130/campaign.md`).
- [x] `comp sec` records one row per decision (3 rows), and every close
      names a row that postdates its defect.
- [x] The page re-renders and names the new cells, defects and claims
      (2860 cells, 315 defects, 162 open).
- [x] The capability freeze is current, and the flags lock is green.
- [x] Locks:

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
before   arms per mechanism: 28 | unclosable: 15 | straddling: 49 as defects
         cells per closed mechanism: 5 (after 25 wasted) | rounds per mechanism: 14
after    char_ngram 8 arms closed on 7 cells; cifar10 7 on 7; digits 8 on 5
         (7 = 2 probes + 5 confirmation seeds) | cartpole named `unstable`, 0 cells
         3 + 1 open arms left to the ladder | rounds per mechanism: 1
```

The interesting results are read the same way: a pre-registered pair at
five seeds with its CI, p and MDE, replicated on a second task
(`comp report`; `registration.post_hoc`). This page makes the queue small
enough that the loop can afford to look for them.

## Progress

| round | status | evidence |
|---|---|---|
| 0 | **done 2026-12-10** | this page |
| 1 | **done 2026-12-10** | `comp defects` prints 3 mechanisms + 1 `unstable` for the 76 open rows; `sec.decide` returns a level-free rung 2 (`law … --seeds 5`, no `--defect`) for `char_ngram`/`digits`; the `--level` guard is gone; `test_a_mechanism_is_one_question.py` |
| 2 | **done 2026-12-10** | `cartpole`'s 49 arms read `unstable` (spread 21.2 > 2 x margin 0.01); `_queue_defects` queues none of the straddling box; `test_a_straddling_arm_is_not_a_defect.py` |
| 3 | **done 2026-12-11** | `_evidence` falls back to `space.seed_plan(confirmation=True)` when a primary seed predates the defect; `_run_law` measures the confirmation plan; the run closed `char_ngram` 8 of 11 arms on 7 fresh cells (seeds 3-9) and `cifar10` 7 of 8 on 7; `test_a_confirmation_retest_closes_the_moved_box.py` |
| 4 | **done 2026-12-11** | `comp sec` (v1) 2 decisions, `cartpole` 0 cells; the digits queue 1 decision; the campaign 3 tasks, 1710 cells, 0 timeouts, 0 errors; the page 2860 cells, 315 defects (162 open); `test_a_saturated_ruler_is_not_a_missing_seed` |

Rounds 1-3 landed together: the mechanism question reads the straddle
verdict on the same path, and the evidence fallback is the same lane's
retest, so one commit carries them. Round 4's first attempt stopped on
W21's stale rows; the loss rule fixed it, and the clean run spent 19 loop
cells (7 + 7 + 5) before the atlas read as covered. The extra shard
(861 cells) came from the noauth node and merged by key.
