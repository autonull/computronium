# TODO130 — The HPO-driven self-repair loop: scientific results ASAP

**The single source of truth.** It supersedes `TODO129.md` (a data-only
detour) and `TODO128.md` (now the defect supply, not a separate lane).
One loop, one engine, one store.

## The result we want

A page from a real campaign that says:

```text
this box x task x knob configuration changed the metric by X points
  (CI, p, MDE, floor, rung, cost);
this primitive's profile across tasks;
this defect was found, fixed and retested;
this untried combination is the next candidate.
```

The page is a query over the store, not a fixed report.

## The loop

```text
propose   Optuna HPO: every declared knob x legal axes x tasks from the schedule
run       the campaign supervisor; the pool; the store writes every trial
judge     claim / coordinate / negative / instrument / illegal / defect
repair    a defect has a mechanism, a probe, a test; fix; retest; close on a pass
report    a read-only query: effect tensor, profiles, defects; MD/JSON/CSV/page
repeat    the next campaign is the sampler's next trial; no hand batch
```

## Requirements coverage

| requirement | the loop's mechanism |
|---|---|
| fully HPO-driven | Optuna over all declared knobs, legal axes and scheduled tasks |
| all hyperparameters | `knobs.declared()`; no update-only path |
| compare primitives on tasks | the effect tensor: box × task; one-axis contrast |
| untried combinations | the legal, untried candidate set; the sampler orders it |
| high-dimensional analysis | profiles, PCA/SVD, clustering, mixed-effects |
| scientific results ASAP | the first campaign on the known pair × the first scheduled tasks |
| self-repair | the defect query drives a fix; the retest is a trial |
| defect discovery | status/cause/error/exit and the defects table |
| known-working / quarantine | the primitive/box status; the HPO filter |
| no favorites | the task is a categorical dimension; no primary/replicate |
| reports at any point | a read-only query over any store |
| methodology | rungs, pilot/cost, power, reference, fixed seeds, supervisor |

## The HPO engine

- **All knobs**: `knobs.declared()` — every declared numeric knob, its
  range, scale and the primitive that reads it. No hidden `update`-only
  space.
- **All axes**: the six axes are a categorical dimension; the legality
  freeze refuses an illegal value; the quarantine removes a defective one.
- **Tasks**: `coverage_schedule` (ported from the archive): untouched
  first, thin next, dense last. No hand task list; a `limit` bounds the
  campaign.
- **Reference per task**: the digital/feedforward/instantaneous/null/
  gradient/euclidean box at the task. A treatment differs in one axis; a
  pair that differs in more than one is dropped.
- **Fixed seeds**: `seed_plan`; `0..n-1`; shared across boxes.
- **Rungs**: rung 0 wired (positive control), rung 1 trains, rung 2 viable
  (3-point ladder + one confirmation seed), rung 3 the pre-registered
  claim, rung 4 HPO. A new composition gets 0–2 before any HPO.
- **HPO schedule**: successive halving or Hyperband under a **total
  budget**, not a per-run clock. The watchdog is `2 ×` the measured pilot.
- **Engine**: the existing `search`; no second search. `SearchPlan` gains
  `knobs`, `tasks`, `storage`, `budget`, `rungs`, `reference`.
- **Supervisor**: the campaign supervisor, ported from the archive as a
  library component, not a probe; the nine locks L1–L9 own the run.

## The judge

Every trial has one outcome and one action:

| outcome | action | evidence |
|---|---|---|
| `claim` | add to the atlas and the elite | CI, p, MDE, margin, floor, rung |
| `coordinate` | more seeds, or a lower rung | a wide CI |
| `negative` | add to the atlas; no fix | MDE ≤ margin and a null CI |
| `instrument` | open a defect; repair; retry | the cause names the instrument |
| `illegal` | quarantine; fix only if a duplicate | the rule's name |
| `timeout` / `crash` | open a defect; repair the watchdog/worker | the row's cause |
| `fixed` | close the defect; keep the probe and lock | a passing retest |

A low cell is a **defect or a hyperparameter**, never a verdict, until the
box is clean and the power gate passes. `val_acc` is never a default; the
row carries the task's `ruler`, `direction` and `bar`.

## The repair loop

The defect query is the same read-only surface:

```text
where      status != ok or cause in {instrument, illegal, timeout, crash}
group_by   cause, axis, primitive, task, box
aggregate  count, first seen, affected seeds
select     the first fix job
```

A fix carries a mechanism, a probe, a test and a done-when. The retest is
a trial; the fix closes only when the retest passes and the lock holds. A
fix that makes two copies agree is not a fix; it deletes one copy. A
quarantined primitive stays out of the HPO space; a fixed primitive
returns.

## The analysis and the report

A read-only query over any store, at any time, spending no cell:

- **effect tensor**: rows primitive, columns task, cells claim/effect.
- **profiles**: PCA/SVD and clustering of a primitive's effect across tasks.
- **mixed-effects**: the pooled effect, the task random effect, the
  interaction.
- **defects**: counts by cause, axis, task; the first job.
- **coverage**: measured, untried, refused.
- **cost/Pareto**, **curves**, **knob effect**, **cross-task pattern**.
- **renderers**: Markdown, JSON, CSV, one page.

The existing `report`, `patterns` and `health` are the first renderers; the
query layer composes them. There is no fixed report per question.

## The work, in order

### W1 — restore the experiment library (1 day)

Port `schedule.py` and `campaign.py` from `archive/experiment_v1` into
`computronium/experiment/registry/` as the one implementation. No probe
supervisor. The nine locks L1–L9 must run before the first campaign.

- `test_coverage_schedule_orders_untouched_first`
- `test_the_campaign_has_nine_locks`
- `test_a_second_owner_is_refused`
- `test_a_deadline_kill_skips_the_poisoned_cycle`

### W2 — the all-knob HPO (1 day)

- `SearchPlan` gains `knobs` (all declared), `tasks` (schedule), `storage`
  (persistent), `budget` (total), `rungs`, `reference`.
- `search` uses the full knob mapping, reports intermediate values to the
  pruner, and writes one cell per trial.
- `comp search` defaults to all declared knobs; `--knob` narrows; `--tasks`
  is the schedule; `--budget` is total.
- Locks:
  - `test_hpo_space_covers_every_declared_knob`
  - `test_hpo_reserves_a_reference_per_task`
  - `test_hpo_uses_successive_halving_under_a_budget`
  - `test_seeds_are_fixed_per_box`

### W3 — the first campaign (1 hour)

```bash
uv run comp search --tasks <coverage schedule first 2> --trials 32 \
  --epochs 10 --budget <total> --store results/lab/todo130/data.sqlite3
```

The known pair × the first scheduled tasks; all knobs; 32 L0 trials;
promote the best quarter to L1. The supervisor owns the run; the store
writes every trial. The first scientific page: effect, CI, p, MDE, floor,
rung, cost; the per-task profile; the defect census.

**If the campaign refuses**, stop: the refusal names the missing knob,
schedule, price or reference and is the next W1/W2 job.

### W4 — the first repair (1 day)

The defect query names the first job; the fix has a probe and a test; the
retest is a trial; the fix closes on a pass. The page reports the defect
and the repair.

### W5 — the analysis query (1 day)

The read-only query surface: effect tensor, profiles, defects, renderers.
The first page from W3 is re-rendered by the query; no fixed report.

## The ASAP path

The first scientific result is W3, not W5. The shortest sequence:

```text
W1 the library       (required: no HPO without a supervisor)
W2 the all-knob HPO  (required: no HPO with an update-only space)
W3 the first campaign (1 h: the result)
```

W4 and W5 run beside the next campaigns. A week of rounds contains a
result, a repair and an analysis, not another schema.

## Locks

- `tests/unit/lab/test_hpo_space_covers_every_declared_knob.py`
- `tests/unit/lab/test_hpo_reserves_a_reference_per_task.py`
- `tests/unit/lab/test_hpo_uses_successive_halving_under_a_budget.py`
- `tests/unit/lab/test_seeds_are_fixed_per_box.py`
- `tests/unit/lab/test_a_low_cell_is_not_a_verdict.py`
- `tests/unit/lab/test_a_defect_closes_only_on_a_passing_retest.py`
- `tests/unit/lab/test_the_analysis_spends_no_cell.py`
- `tests/unit/lab/test_a_report_names_the_ruler_and_rung.py`
- `tests/unit/experiment/test_coverage_schedule_orders_untouched_first.py`
- `tests/unit/experiment/test_the_campaign_has_nine_locks.py`

## Bans (enforced by scan, not intention)

- No update-only HPO space; every declared knob is in the space.
- No per-run wall-clock budget; HPO is total-budget successive halving.
- No HPO without a measured pilot and a watchdog of `2 ×` the pilot.
- No HPO without the campaign supervisor and its nine locks.
- No HPO without a reference per task and one-axis contrasts.
- No hardcoded task names in execution paths; use the coverage schedule.
- No low cell read as a verdict; it is a defect or a hyperparameter.
- No claim before the power gate and the box clean.
- No `replicate`, primary task or favorite task.
- No fixed report per question; a report is a saved query.
- No fix without a named mechanism, a failing test and a passing retest.
- No second search, sampler, statistics or health kind.
- No "fix" that makes two copies agree in a test.

## Definition of done

```text
uv run pytest tests/unit/experiment/test_the_campaign_has_nine_locks.py \
  tests/unit/lab/test_hpo_space_covers_every_declared_knob.py \
  tests/unit/lab/test_hpo_uses_successive_halving_under_a_budget.py \
  tests/unit/lab/test_a_defect_closes_only_on_a_passing_retest.py
uv run comp search --tasks <schedule first 2> --trials 32 --epochs 10 \
  --budget <total> --store results/lab/todo130/data.sqlite3
```

and one page with the first effect, the first defect and the first repair.
The first campaign and the first page are the deliverable; the full atlas
is the repeat.

## Success metric

```text
declared knobs in the HPO space : outside it            (target 0)
trials with a verdict or defect : unclassified trials   (target 0)
first campaign page             : campaigns without one (target 0)
```

The plan succeeds when the HPO space covers every declared knob, the first
campaign produces a page with an effect and a defect, and the repair closes
on a passing retest — all from the same loop.

## What is not in this plan

- No data-only schema; no fixed matrix; no fixed report.
- No update-only search; no probe supervisor; no hand task list.
- No favorite task; no `replicate`; no primary.
- No low-cell verdict; no fix without a retest.
