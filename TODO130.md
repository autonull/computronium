# TODO130 — The one loop: HPO, judge, repair, query

**The single source of truth.** It supersedes `TODO129.md` (a data-only
detour) and `TODO128.md` (the defect supply, not a separate lane). One
loop, one engine, one store. The first scientific result is a vertical
slice, not the last phase of a horizontal build.

## The result we want

A page from a real campaign:

```text
this box x task x knob configuration changed the metric by X points
  (CI, p, MDE, floor, rung, cost);
this primitive's profile across tasks;
this defect was found, fixed and retested;
this untried combination is the next candidate.
```

The page is a query over the store, not a fixed report.

## Progress (2026-12-10, seventh pass)

| slice | status | evidence |
|---|---|---|
| V0 the first page | **done** | `docs/pilot/todo130/V0.md`; `results/lab/todo130/v0.sqlite3` (12 cells, 31.5 s); ruler, rung, tuned box and cost |
| V1 all declared knobs | **done** | `docs/pilot/todo130/V1.md`; the search tuned 5 declared knobs at `breast_cancer` and the star at the tuned reference named a contrast; at five seeds the same contrast reads `coordinate` (n=10, −0.1386 [−0.2719, −0.0246], MDE 0.1532) |
| V2 the schedule and the reference per task | **done** | `docs/pilot/todo130/V2.md`; the campaign's first three scheduled tasks are the store's own (`cartpole`, `char_ngram`, `cifar10`); `reference.json` holds one tuned box per task |
| V3 the supervisor and the HPO schedule | **done** | `docs/pilot/todo130/V3.md`; `results/lab/todo130/campaign.md` (4 chunks, 0.733 h of 8 h, 225 cells); the chunk's wait is `min(chunk_s + grace_s, 600)` (`test_a_chunk_never_waits_past_the_ten_minute_ceiling`, `test_a_resume_names_the_state_schedule_not_the_launch`) |
| V4 the repair | **done** | `docs/pilot/todo130/V4.md`; the ledger names the fix lane's first job (9 cells, 3 closed by retests; V9 audits 2 of the 3 at the bar); an illegal box is quarantined on the rule's refusal (`test_an_illegal_box_is_quarantined.py`, `test_a_round_declares_its_batch.py`) |
| V5 the query | **done** | `docs/pilot/todo130/V5.md`; `comp report --format md\|json\|csv --table tensor\|profiles`; each task's cells are read on their own ruler (`test_a_mixed_store_reads_every_task_on_its_own_ruler`, `test_the_query_spends_no_cell.py`) |
| V6 the first claim | **done** | `docs/pilot/todo130/V6.md`; `results/lab/todo130/digits.sqlite3` (113 cells); `geometry=attention` +0.0939 [+0.0356, +0.1483], p=0.0463, MDE 0.0569, 5 paired seeds; 43 defects queued; a zero-variance arm is demoted (`test_identical_paired_differences_are_not_a_verdict`) |
| V7 the mixed-ruler pool | **done** | `docs/pilot/todo130/V7.md`; `results/lab/todo130/v1.sqlite3` (225 cells, 5 tasks, 3 rulers): the old one-ruler read pooled 0 of 10 patterns, each task's own ruler pools 3 of 17 (`adam` across 4 tasks, I²=0.00), in material effects (`test_the_pool_reads_each_task_on_its_own_ruler`) |
| V8 the campaign's first cycle | **done** | `docs/pilot/todo130/V8.md`; `results/lab/todo130/digits-campaign.sqlite3` (25 cells): 1 cycle closed in 109 s, 1 repeated, 2 quarantine defects, 0 timeouts, `stopped: no work left`; a no-op cycle stops the campaign (`test_a_cycle_that_spends_no_cell_stops_the_cycle_walk`), the page is written per chunk (`test_the_page_names_the_closed_and_skipped_cycles`), and the judge is in the cycle (`test_the_judge_is_part_of_the_cycle.py`) |
| V9 the retest must move the cell | **done** | `docs/pilot/todo130/V9.md`; the v1 store's 3 below-bar closes: 1 clears its bar, 2 sit exactly at it; the audit reopens the 2 (v1 reads 20 open, 2 resolved); `resolve_box` reads every retest seed against its own bar (`test_a_rerun_at_the_bar_is_not_a_fix`, `test_a_rerun_that_clears_its_bar_closes`, `test_a_false_close_is_reopened`) |
| V10 the cycle's jobs | **done** | `docs/pilot/todo130/V10.md`; `results/lab/todo130/jobs.sqlite3` (18 cells, 2 chunks: `cartpole` closed its first cycle, 0 timeouts, 0 skipped) and `results/lab/todo130/jobs-20.sqlite3` (18 cells, 3 chunks: a 20 s chunk stops at `job judge` and the next resumes the same cycle); `test_a_cycle_resumes_at_its_next_job`, `test_a_finished_job_is_not_run_again` |
| V11 the rule's lock | **done** | `docs/pilot/todo130/V11.md`; `results/lab/todo130/digits.sqlite3` reads 41 open and 2 resolved (from 43/0): both quarantines closed on the rule's fresh refusal, 0 new cell keys; the duplicate credit check is deleted and `diffusion_dynamics_credit` is adopted (`test_a_duplicate_refusal_names_its_rule.py`) |
| V12 the judge is its jobs | **done** | `docs/pilot/todo130/V12.md`; a judge retest is one arm per job (`test_a_judge_retest_is_its_own_job`); the v1 run closed cycle 4 |
| V14 the library | **done** | `docs/pilot/todo130/V14.md`; `scripts/probes/todo130_library_audit.py` reads 7 stores: 870 boxes and 5 tasks resolve, 0 gaps; the freeze declares 75 primitives over six axes |
| V16 the campaign's page | **done** | `docs/pilot/todo130/V16.md`; 8 h, 156 stars, 993 cells, 0 job errors, 0 timeouts; 131 open defects (cartpole 66, char_ngram 29, cifar10 23, breast_cancer 13); the builder now names timeouts (`_campaign_page`) |
| V15 the next mechanism | **done** | `docs/pilot/todo130/V15.md`; `scripts/probes/todo130_candidates.py`: 8 open arms, 424 legal one-axis moves (53 per arm) on substrate 7, geometry 11, plasticity 4, dynamics 2; update and credit are closed |
| V13 the law fix | **done** | `docs/pilot/todo130/V13.md`; `digits`: 41 arms, 82 cells (2 seeds), 33 closed, 8 open; the 2-seed verdict matches the 5-seed one on 14 of 14 arms measured at both; `breast_cancer`: 20 arms, 100 cells (5 seeds), 7 closed; the 2 reopened stay open at 2 of 5 |

**Current run (2026-12-10):** the v1 campaign is one continuous
process (4 workers, `--hours 8`, `results/lab/todo130/run.log`): the store
is the checkpoint, a task that raises is logged in `errors.log` while the
next task starts, and a measured cell is skipped by its key. The `digits`
screen closed 33 of the 41 arms at two seeds (82 cells, ~45 min) and the
2-seed verdict matches the 5-seed one on 14 of 14 arms measured at both.

**What remains, in order (the price in cells, not ambition):**

0. **The report (TODO131.md, W0)**: the pages are tables; one example
   report renders the effect tensor, the profiles, the 2-vs-5 agreement
   and the campaign with plots, and names the remarkable results.
1. **The `digits` queue's 8 open arms**: the library names 424 legal
   one-axis moves for them (53 per arm, all on substrate, geometry,
   plasticity and dynamics). The next run screens one named candidate at
   two seeds (`space.SCREEN_SEEDS`) and prices it; a claim (5) only
   after the screen closes the arm.
2. **The library's next rows**: each new mechanism is a primitive row
   plus a price plus a lock, and the audit (V14) proves every stored box
   resolves before a cell is spent.
3. **The v1 campaign's page**: done — 993 cells, 0 errors, 0 timeouts,
   131 open defects (V16). The next mechanisms are V15's 424 candidates,
   screened at two seeds before a claim.
4. **The `char_ngram` 18 error causes**: three distinct raises are real
   code defects (`size of tensor a (96) must match b (32)` x2, `a Tensor
   with 4 elements cannot be converted to Scalar` x2, `Unexpected error
   within the Pool` x1); TODO131 W2 reproduces each with one cell and
   fixes or quarantines its box.
4. **The two reopened arms**: their geometry move clears 2 of 5 seeds,
   so they close only on a new mechanism that moves every seed — the
   same work as the 8, screened before it is claimed.

## What the execution taught (2026-12-10)

| lesson | one home |
|---|---|
| a screen spends 2 seeds, a claim 5 | `space.SCREEN_SEEDS`, `stats.MIN_SEEDS`; `report` refuses n<5 |
| a closure names its n; the evidence is the moved row | `defects._close`, `_campaign_page` |
| a timeout is named, never a closed cycle | `_campaign_page` (V9) |
| a training retest closes no rule's refusal | `defects._training` (V11) |
| the library is the index: a task row, a primitive row per axis | the freeze; V14's 0 gaps over 870 boxes |
| an illegal box is quarantined, never trained | `triage.rule_for_box`, `quarantine` |
| the queue's price is the box's, not the arm's | V15: 53 legal moves per arm, 424 in all |
| a partial retest is the defect it was | `CellResult.clears` (V13) |

Two of the eight were defects the execution found, not predictions: a
retune closed a below-bar arm on an unmoved cell (`law_fix`, V9), and
`resolve_box` closed a rule's refusal on a green row (`_training`).
The other six held. The V6 claim (+0.0939) and V7's pool (3 of 17,
I²=0.00) are the only two results with a CI and a p-value; the rest of
the ledger is coordinates, refusals and work.

**The next plan is `TODO131.md` — the report: a page with its plots.**
The pages here are tables; the remarkable results are scattered over 16
files. TODO131 renders one example report (effect tensor, profiles, the
screen's 14 of 14 agreement, the campaign's 993 cells, the library's 0
gaps) and names what is remarkable and what is not.

The judgement rows the plan added and the tree now implements: a refusal
that names a void rule is `illegal` (quarantine; no training retest), and
a quarantine closes only on the rule's fresh refusal.

## The ideal architecture

One-way dependencies; each fact has one home:

```text
Store          cells, defects, meta: the one ledger
  ^
Space          axes, knobs, tasks, reference: derived from the schema/registry
  ^
Schedule       coverage_schedule: the one port; untouched, thin, dense
  ^
Search         Optuna: TPE + successive halving; one engine
  ^
Campaign       the supervisor; jobs: tune, measure, fix, retest; nine locks
  ^
Judge          health/defects: claim, coordinate, negative, instrument, illegal
  ^
Query          report/patterns/health: a read-only query, no cell spent
  ^
CLI            one verb per command; the loop's surface
```

No new module unless a fact has no home. `space`, `search`, `health`,
`defects`, `report`, `patterns` and `round` already exist. The only port is
`coverage_schedule`; the campaign is the current `round`/`campaign`, not a
probe.

## The ideal choices (what changes from the old plan)

| old | ideal | why |
|---|---|---|
| W1/W2 before any result | **V0 today**: the current search + report | a result must not wait for the library |
| port the archived campaign | the current `round`/`campaign`; port only the schedule | a probe supervisor is not the library |
| `comp search` as the run | the campaign supervisor owns the run; `search` is the engine | the launch contract |
| "successive halving or Hyperband" | **successive halving** under a total budget | one scheduler, not a choice |
| W4 repair as a phase | the repair is a **campaign job** | one loop, not two |
| W5 query as a phase | the query is the **V0 report**, extended | a report is a saved query |
| data-only schema | the **store is the contract** | no second schema |
| update-only search | all `knobs.declared()` | full HPO |
| hand task list | `coverage_schedule` | no favorites |
| one reference for one task | one reference **per task** | a contrast needs its arm |
| update-only result | all knobs, all tasks, the supervisor | HPO fully leveraged |
| fixed report | a read-only query | analyses at any point |

## The loop

```text
propose   Optuna: every declared knob x legal axes x scheduled tasks
run       the supervisor; the pool; the store writes every trial
judge     claim / coordinate / negative / instrument / illegal / defect
repair    a campaign job: mechanism + probe + test; fix; retest; pass
query     a read-only read: effect tensor, profiles, defects; MD/JSON/CSV/page
repeat    the sampler's next trial and the defect queue
```

## The HPO engine

- **All knobs**: `knobs.declared()` — every declared numeric knob, its
  range, scale and primitive. No hidden update-only space.
- **All axes**: the six axes are categorical; the legality freeze refuses
  an illegal value; the quarantine removes a defective one.
- **Tasks**: `coverage_schedule` — untouched first, thin next, dense last;
  a `limit` bounds the campaign; no hand tuple.
- **Reference per task**: the digital/feedforward/instantaneous/null/
  gradient/euclidean box at the task. A treatment differs in one axis; a
  pair that differs in more than one is dropped.
- **Fixed seeds**: `seed_plan`; `0..n-1`; shared across boxes.
- **Rungs**: 0 wired, 1 trains, 2 viable, 3 the pre-registered claim, 4
  the HPO. A new composition gets 0–2 before HPO.
- **HPO schedule**: successive halving under a **total budget**, not a
  per-run clock. The watchdog is `2 ×` the measured pilot.
- **Engine and supervisor**: the existing `search` is the engine; the
  current `round`/`campaign` is the supervisor; the nine launch locks
  own the run. No second search, no probe supervisor.

## The judge and the repair

Every trial has one outcome and one action:

| outcome | action | evidence |
|---|---|---|
| `claim` | atlas + elite | CI, p, MDE, margin, floor, rung |
| `coordinate` | more seeds or a lower rung | a wide CI |
| `negative` | atlas; no fix | MDE ≤ margin and a null CI |
| `instrument` | defect; repair; retry | the cause |
| `illegal` | quarantine; fix only if a duplicate | the rule's name |
| `timeout` / `crash` | defect; repair the watchdog/worker | the row's cause |
| `fixed` | close the defect; keep the probe and lock | a passing retest |

A low cell is a **defect or a hyperparameter**, never a verdict, until the
box is clean and the power gate passes. The task's own `ruler`,
`direction` and `bar` are the only scale. The repair is a campaign job:
mechanism, probe, test, retest; the retest is a trial; the fix closes only
on a pass. A quarantined primitive is outside the HPO space; a fixed
primitive returns.

## The seed budget (a screen is cheap, a claim is not)

A screen is a development read; a claim is a registered verdict. They
spend different seeds, and every closure names its n:

| read | seeds | what it can say |
|---|---:|---|
| screen (`comp law`, `comp health`, `comp ladder`) | 2 (`space.SCREEN_SEEDS`) | this arm moved, or did not; a queue shrinks |
| claim (`comp claim`, rung 3) | `registration.MIN_SEEDS` (5) | a contrast with a CI, an MDE and a p-value |
| confirmation | the next 5 (`seed_plan(..., confirmation=True)`) | a new sample, not a rerun |

A screen's close is a screening result: the defect's evidence is the
moved row's key, and the query reads its n from the store, so the ledger
never records two seeds as five. A claim a screen suggested is re-run at
five paired seeds before its pre-registration is written. A screen at the claim's price is the
expensive mistake: the `digits` queue at five seeds is 205 cells
(2.4 h) against 82 cells (35 min) at two, for the same closed/open
split.

## The library: tasks and primitives

The library is the capability freeze (`configs/lab/capability.json`),
generated, never edited (`scripts/simplify/capability.py`):

```text
tasks       one row per task: ruler, direction, bar, resolution, floor, price
primitives  one row per axis value: substrate, geometry, dynamics,
            plasticity, credit, update
```

A cell's box is a query over the index. A box whose axis value has no
row is `illegal` at compose (a quarantine, never a training retest),
and a task with no bar is not a task: it is a row to add. A new task or
primitive is a row plus a price plus a lock; there is no favorite task
and no unindexed primitive.

The library's audit is a probe over the stores, not a test over
`results/`: every stored task resolves its ruler, direction, bar,
resolution and floor, and every measured box resolves all six axes in
the freeze. A gap is a defect with that probe.

## The query and the report

A read-only query over any store, at any point, spending no cell:

- **effect tensor**: rows primitive, columns task, cells claim/effect.
- **profiles**: PCA/SVD, clustering, mixed-effects, variance decomposition.
- **defects**: counts by cause, axis, task; the first job.
- **coverage**, **Pareto**, **curves**, **knob effect**, **cross-task pattern**.
- **renderers**: Markdown, JSON, CSV, one page.

The existing `report`, `patterns` and `health` are the first query
functions. The query is the report; there is no fixed report per question.

## The vertical slices (ASAP)

Each slice ends with a page. The first is today; no phase waits for the
whole library.

### V0 — today, with the current search and report (1 hour)

```bash
uv run comp search --task digits --trials 8 --epochs 10 \
  --workers 1 --threads 1 --store results/lab/todo130/v0.sqlite3
uv run comp report --task digits --store results/lab/todo130/v0.sqlite3
```

The current search tunes `update.step_size` only; the current report is
the query. The page: the tuned box, the effect, the coordinate verdict,
the ruler, the cost. This is the first scientific result; no code changes.

### V1 — all declared knobs (1 day)

`_run_search` and `SearchPlan` use `knobs.declared()`; `--knob` narrows.
The same page, now over every declared knob. Lock:
`test_hpo_space_covers_every_declared_knob`.

### V2 — tasks and the reference per task (1 day)

Port `coverage_schedule` to `lab/schedule.py`; the campaign uses it; a
reference per task; a one-axis treatment. The page: the effect across the
first scheduled tasks. Locks:
`test_coverage_schedule_orders_untouched_first`,
`test_a_reference_is_reserved_per_task`.

### V3 — the supervisor and the HPO schedule (1 day)

The current `round`/`campaign` owns the run; the nine launch locks; the
successive-halving schedule under a total budget; the persistent study.
The page: the HPO result, the rung, the budget, the cost. Locks:
`test_the_campaign_has_nine_locks`,
`test_hpo_uses_successive_halving_under_a_budget`.

### V4 — the repair (1 day)

The defect query names the first job; the campaign runs the fix and the
retest; the page reports the defect and the repair. Lock:
`test_a_defect_closes_only_on_a_passing_retest`.

### V5 — the high-dimensional query (1 day)

The effect tensor, the profiles, the mixed-effects, the clustering; the
renderers. The page is a query; no fixed report. Lock:
`test_the_query_spends_no_cell`.

## Locks

- `tests/unit/lab/test_hpo_space_covers_every_declared_knob.py`
- `tests/unit/lab/test_a_reference_is_reserved_per_task.py`
- `tests/unit/lab/test_hpo_uses_successive_halving_under_a_budget.py`
- `tests/unit/lab/test_seeds_are_fixed_per_box.py`
- `tests/unit/lab/test_a_low_cell_is_not_a_verdict.py`
- `tests/unit/lab/test_a_defect_closes_only_on_a_passing_retest.py`
- `tests/unit/lab/test_a_law_fix_closes_on_a_moved_retest.py`
- `tests/unit/lab/test_the_query_spends_no_cell.py`
- `tests/unit/lab/test_a_report_names_the_ruler_and_rung.py`
- `tests/unit/lab/test_coverage_schedule_orders_untouched_first.py`
- `tests/unit/lab/test_an_illegal_box_is_quarantined.py`
- `tests/unit/lab/test_the_report_renders_every_query_format.py`
- `tests/unit/lab/test_the_pool_reads_each_task_on_its_own_ruler.py`
- `tests/unit/lab/test_the_judge_is_part_of_the_cycle.py`
- `tests/unit/lab/test_a_duplicate_refusal_names_its_rule.py`

## Bans (enforced by scan, not intention)

- No horizontal phase before V0's page; a result comes first.
- No probe supervisor; the campaign is a library component.
- No update-only HPO space after V1; every declared knob is in the space.
- No per-run wall-clock budget; successive halving under a total budget.
- No HPO without a measured pilot and a `2 ×` watchdog.
- No HPO without a reference per task and one-axis contrasts.
- No hardcoded task names in execution paths; use the coverage schedule.
- No low cell read as a verdict; it is a defect or a hyperparameter.
- No claim before the power gate and the box clean.
- No `replicate`, primary task or favorite task.
- No fixed report per question; a report is a saved query.
- No fix without a named mechanism, a failing test and a passing retest.
- No second search, sampler, statistics or health kind.
- No "fix" that makes two copies agree in a test.
- No chunk and no timed kill: the run is one process for its `--hours`;
  a slow cell is not a crash.
- No custom campaign lock: SQLite's WAL and busy timeout are the lock.
- No re-run of a measured experiment: the store's key skips it.
- No fatal task: a task that raises is logged, and the next task starts.
- No generated lock path for a void rule: the rule owns one lock, and the
  judge reads the rule from the registry, never from a message pattern.

## Definition of done

```text
V0  the first page from the current search + report        DONE (docs/pilot/todo130/V0.md)
V1  all declared knobs; the same page at 5 seeds           DONE (docs/pilot/todo130/V1.md)
V2  the coverage schedule; a reference per task            DONE (docs/pilot/todo130/V2.md)
V3  the supervisor; a chunk that never waits past 600 s     DONE (docs/pilot/todo130/V3.md)
V4  the first defect, fix and retest                       DONE (docs/pilot/todo130/V4.md)
V5  the query: effect tensor, profiles, defects            DONE (docs/pilot/todo130/V5.md)
V6  the first claim: digits, geometry=attention, +9.4 pts  DONE (docs/pilot/todo130/V6.md)
V7  the pool: each task's ruler, 3 pooled of 17       DONE (docs/pilot/todo130/V7.md)
V8  the campaign's first cycle: digits, 1 closed in 109 s  DONE (docs/pilot/todo130/V8.md)
V9  the retest must move the cell: 2 false closes refused  DONE (docs/pilot/todo130/V9.md)
V10 the cycle's jobs: a chunk ends at a job, resumes it   DONE (docs/pilot/todo130/V10.md)
V11 the rule's lock: a duplicate refusal names its rule   DONE (docs/pilot/todo130/V11.md)
V12 the judge is its jobs: a retest per arm               DONE (docs/pilot/todo130/V12.md)
V13 the law fix: a screen's moved law closes an arm       DONE (docs/pilot/todo130/V13.md)
V14 the library: every task and box resolves in the freeze  DONE (docs/pilot/todo130/V14.md)
```

and one page per slice. The full loop is the repeat; the first result is
not the last phase. The first result is `digits`: one claim, 17
coordinates, 43 defects queued. The cheap campaign closed its first
cycle in one chunk (page V8), the expensive task's cycle is its jobs
(page V10) and the judge is its jobs (page V12); what is left is the
run: one continuous campaign for its hours, and the defect queue's law
fix per arm.

## Success metric

```text
vertical slices with a page          : slices without one    (V0 first)
declared knobs in the HPO space      : outside it            (target 0)
defects closed by a moved retest     : fixes without one     (target 0)
illegal boxes quarantined by a rule  : re-measured as defects (target 0)
experiments saved to the store       : experiments lost      (target 0)
screen cells per arm (2 seeds)       : claim cells per arm (5) (target 2 of 5)
screen verdicts disagreeing with 5   : arms read at both     (target 0, 0 of 14)
stored boxes resolving in the freeze : boxes that do not     (target 0)
tasks with a ruler, bar and floor    : tasks without one      (target 0)
```

The plan succeeds when V0 produces the first page today, V1–V3 make the
HPO cover every declared knob and every scheduled task under the
supervisor, V4 closes a defect by its retest (a refusal's retest is the
rule's own refusal), V6 lands the first claim, V5–V7 answer an
arbitrary query without spending a cell, V8 closes a campaign cycle
inscribing its cells and its defects, V9 refuses a retest that did
not move the cell, V10 closes an expensive cycle by resuming its jobs
across its hours, V11 closes a quarantine on the rule's fresh refusal,
V12 makes the judge its jobs, and V13 closes an arm on a moved law at
a screen's two seeds — and V14 proves every task and box in the stores
resolves in the library, so the next task is a row, not a rumor.

## What is not in this plan

- No data-only schema; no fixed matrix; no fixed report.
- No update-only search; no probe supervisor; no hand task list.
- No favorite task; no `replicate`; no primary.
- No low-cell verdict; no fix without a retest.
- No second engine, sampler, statistics or health kind.
- No claim at a screen's seeds; no screen at a claim's price.
- No unindexed task or primitive; no hand task list.
