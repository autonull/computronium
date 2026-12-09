# TODO129 — Data- and HPO-ready: collect once, optimize later

**The single source of truth for the next phase.** It does not replace
`TODO128.md`; the defects stay its repair queue. Today is data readiness
**and HPO enablement**: every hyperparameter is in the space, the space
uses the coverage schedule and a reference per task, and the campaign
supervisor owns the run. Detailed analyses and reports are `TODO130`.

## The two numbers this plan exists to move

```text
today    search tunes only `update.step_size`; no HPO schedule; no
         supervisor; no reference per task; no study storage; no rungs
target   all declared knobs, all legal axes, every eligible task from
         `coverage_schedule`, a reference per task, a successive-halving
         HPO under a total budget, the campaign supervisor's nine locks
```

## Blocker: AGENTS's modules are archived, not current

The plan cannot claim the AGENTS alignment until this is resolved:

```text
coverage_schedule    only in archive/experiment_v1/computronium/experiment/registry/schedule.py
                     `from computronium.experiment.registry.schedule import ...`
                     raises ModuleNotFoundError today
campaign supervisor  only in scripts/probes/todo123_campaign.py, a probe
                     the AGENTS says the supervisor is a library component,
                     not a probe; the nine locks do not run in the current path
comp campaign --hpo  no such flag; the campaign parser has no HPO path
all-knob search      `_run_search` passes `axes=("update",)` only;
                     `knobs.declared()` has every declared knob
SearchPlan           no storage, budget, pruner, rungs or tasks
```

So the current plan is **not** executable today as written. Two resolutions:

- **A — port the archive**: move `schedule.py` and `campaign.py` into
  `computronium/experiment/registry/` as the one implementation (no probe),
  then add the HPO schedule and the all-knob search. This is the AGENTS's
  own path; it is more than one day.
- **B — re-align AGENTS**: replace the archived schedule/supervisor with
  the current lab's `round`/`node`/`search`, and write the HPO schedule in
  `lab`; this is a different path and needs the same locks.

The user must choose A or B. The plan's HPO section below is the target;
the blocker above is the first work.

## Alignment with `AGENTS.experimenting.md`

| section | requirement | the plan |
|---|---|---|
| stance | a low cell is a defect or a hyperparameter, never a verdict | the data keeps status/cause/bar; the HPO report is a coordinate until the box is clean and the power gate passes |
| breadth | the claim path spans tasks/axes; the schedule is `coverage_schedule` | D1 derives the task set from it; no hand tuple |
| launch contract | nine locks; the supervisor owns the child | D2/D4 use the campaign supervisor; the star is a smoke |
| observability | every cell records ruler, box, heartbeat, cause | D1's contract; D3's fields |
| raw data | every store is analyzable | D1's contract; `TODO130` reads it |
| ruler | the task's own primary metric and direction | the row's `ruler`/`direction`/`bar`; no `val_acc` default |
| contrast | a reference arm at the same task/fidelity/box | D1 reserves one reference per task; one axis differs |
| fixed seeds | seeds `0..n-1`, shared across boxes | `seed_plan`; D4's smoke |
| hypothesis | pre-registered before the seed | the registration stays a later gate; the data records the box |
| running a cell | ≤5 min foreground; long cells background; measured cost | D4's smoke is ≤5 min; the HPO campaign is background under the supervisor |
| SEC | rungs 0–2 mandatory; HPO is rung 4; HPO is successive halving under a total budget | D4 proves rungs 0–1; D5 locks the rung; the HPO schedule is D2 |
| tuning ladder | 3-point ladder, label channel, non-zero update, above chance | the HPO space carries all knobs; the ladder is the rung plan |
| defect triage | a defect has a named mechanism and a failing test | the defects table; D5's lock |
| never | no wall-clock as primary stop; no HPO without a cost model; no hardcoded tasks | D1's schedule, D2's budget, D4's pilot price |

## HPO, fully enabled

### The space

- Every **declared knob**: `knobs.declared()` — not only
  `update.step_size`. The knob manifest names each knob, its axis, its
  range, its scale and the primitive that reads it.
- Every **legal axis value**: the structure is a categorical dimension;
  a value the legality freeze refuses is not in the space.
- Every **eligible task**: `experiment/registry/schedule.py`'s
  `coverage_schedule`; an untouched or thin task leads; no hand list.
- One **reference per task**: the digital/feedforward/instantaneous/null/
  gradient/euclidean box at the task; a treatment differs in one axis; a
  pair that differs in more than one axis is dropped, not compared.
- **Seeds `0..n-1`**, shared across boxes: `seed_plan`; no master-derived
  seed.
- **A study record**: the study id, the trial number, the rung, the budget
  and the storage; the sampler state is the study's, the cell rows are the
  store's.

### The schedule

- **Rungs 0–2 first**: wired (positive control), trains (1 epoch/1 seed),
  viable (3-point ladder + 1 confirmation seed). A new rule or a new
  composition gets these before HPO.
- **HPO is rung 4**: successive halving or Hyperband under a **total
  budget**, not a per-run clock. A trial that is promoted is re-measured
  at the next rung; a trial that is pruned is a coordinate, not a claim.
- **Watchdog is 2× the measured pilot**, never a global budget. A rung
  that overruns is a cost-model defect or a bad cell: kill, record,
  re-price.
- **Error control**: fixed-n with no peeking, or a sequential/always-valid
  sequence. A claim is pre-registered before the first seed.
- **Two loops**: exploration is adaptive; confirmation is fixed-effort,
  paired seeds at matched boxes. An exploration row never enters a
  confirmation interval.

### The engine

The existing `search` is the engine; no second search.

- `SearchPlan` gains: `knobs` (the full mapping), `tasks` (the coverage
  schedule), `storage` (the persistent study), `budget` (the total),
  `pruner`/`rungs`, `reference` per task, `study`/`trial` in the cell.
- `search` asks the same `study.ask`/`tell`, reports intermediate values
  to the pruner, and writes one cell row per trial.
- The CLI `comp search` passes **all** declared knobs by default; a
  `--knob` narrows; no hidden update-only path.
- The **campaign supervisor** owns the HPO run: the nine locks L1–L9
  (owner, child, preflight, log, schedule, chunk, timeout, unbuffered,
  budget). The `comp star` is a smoke cell, not the HPO.

### The data contract

The later analysis needs these fields. Every one is a stored fact, not a
second table.

| group | fields | later use |
|---|---|---|
| identity | six axes, `Box.params`, `task`, `seed`, `n_seeds`, `fidelity`, `epochs` | group by primitive/task; untried combinations |
| HPO | `study`, `trial`, `rung`, `budget`, knob name/range/scale/value | the tuning record; a condition on the number |
| derived | `registration` from the registration file by task + box keys, not a row column | the claim context; a cell can serve two claims |
| schedule | `batch_limit`, `batch_size`, `timeout_s`, `device`, `threads`, `workers`, `gpu_fraction` | cost, reproducibility, lane comparison |
| outcome | `status`, `cause`, `error`, `exit_code`, `nonfinite`, `heartbeat_age_s` | health, defects, instrument vs verdict |
| metrics | every measured key and the `curve` | effect, rank, curves, high-dimensional profiles |
| ruler | `ruler`, `direction`, `bar` | the task's own effect, floor and sign |
| cost | `walltime_s`, `param_count` | Pareto, price, lane variance |
| meta | `schema_version`, `commit`, `capability_sha`, `task_registry_sha`, `created` | reproducibility, comparisons across code versions |
| defects | `key`, `task`, `box`, `cause`, `mechanism`, `probe`, `test`, `status`, `resolved`, `evidence` | defect discovery, fix and retest |

## What is missing today

| gap | where | why it matters |
|---|---|---|
| only `update.step_size` | `_run_search` passes `axes=("update",)` | HPO is not across all hyperparameters |
| no HPO schedule | `SearchPlan` has trials/promotion, not successive halving | a per-run clock is the rule this methodology forbids |
| no supervisor | `comp star`/`search` run in the foreground | the nine launch locks are bypassed |
| no reference per task | `search` has one task/reference | a contrast with no reference is a catalogue |
| no study storage | `create_study` is in-memory | a resume starts over |
| no rung record | `fidelity`/epochs only | a claim cannot name its rung |
| `workers` | not in `CellSpec`/spec | walltime and cost are lane-dependent |
| `workers` in the key | must **not** be added | the same measurement is one cell |
| `registration` as a row column | derive it | a row column splits a cell that serves two claims |
| store meta | no `meta` table | no commit, capability or task-registry hash |
| collection dry run | one cell is not the HPO path | the path is unproven |
| contract lock | no test that the fields exist | a missing field is found after the data |

## The work today

### D1 — the contract and the HPO space (30 min)

`configs/lab/analysis_contract.json` lists every field above; the HPO space
is derived from `knobs.declared()`, the legality freeze and
`coverage_schedule`. One home; no second schema. A check script,
`scripts/simplify/analysis_contract.py`, derives the row/meta fields and
the HPO space and refuses a contract that names a field neither holds, a
knob that is not declared, or a task that is not in the schedule.

### D2 — the store meta, the study and the schedule (40 min)

- `meta` table (`key TEXT PRIMARY KEY`, `value TEXT NOT NULL`); one row per
  store: `schema_version`, `commit`, `capability_sha`,
  `task_registry_sha`, `created`.
- A persistent Optuna study (`storage`, `load_if_exists=True`) and the HPO
  schedule: successive halving/Hyperband under a total budget; the study
  id, the trial, the rung and the budget in every cell.
- The campaign supervisor owns the run; its nine locks are the launch
  contract. A foreground star is a smoke, not the HPO.

### D3 — the fields (30 min)

- `workers` in `CellSpec`, its `to_dict`/`from_dict` and the row, but
  **not** in `CellSpec.key`.
- `study`, `trial`, `rung`, `budget` and the knob name/value in the spec
  and the row; the knob's range/scale lives in the HPO manifest, not in
  every row.
- `registration` is **derived**, not stored.
- No backwards compatibility: the old spec's missing keys read defaults.

### D4 — the smoke and the rung proof (30 min)

One **HPO smoke** from the coverage schedule's first task, with **all**
declared knobs, one trial, rung 0:

```bash
uv run comp search --task <coverage-schedule first> --trials 1 \
  --epochs 1 --workers 1 --threads 1 \
  --store results/lab/todo129/data.sqlite3
```

It proves the builder, evaluation, box comparison and store write at one
epoch, the positive control, the reference per task and the all-knob space.
The standard report is a byproduct; no detailed analysis.

**If this command refuses**, stop: the plan is not done; the refusal names
the missing knob, price, baseline or reference and becomes the next fix.

### D5 — the locks and the page (20 min)

- `test_the_analysis_contract_is_a_row.py`: every contract field is in
  the row or the meta; a planted missing field fails.
- `test_the_hpo_space_covers_every_declared_knob.py`: every
  `knobs.declared()` name is in the space; a planted update-only space
  fails.
- `test_the_hpo_schedule_is_successive_halving.py`: the budget, rungs and
  pruner; a per-run clock is refused.
- `test_the_hpo_run_uses_the_supervisor.py`: the nine locks; a star is not
  the campaign.
- `test_a_reference_is_reserved_per_task.py`: one reference; one-axis
  contrasts.
- `test_the_star_is_the_smoke.py`: the exact D4 command writes one cell,
  one trial, all knobs.
- `test_an_analysis_spends_no_cell.py`.

Commit: `feat:` the contract, the HPO space, the meta, the fields and the
locks; `docs:` the page.

## The next session

The first command is the HPO campaign, not a star, not a report:

```bash
uv run comp campaign --tasks <coverage schedule> --hpo <all-knobs> \
  --budget <total> --store results/lab/todo129/data.sqlite3 \
  --preflight
```

the existing campaign supervisor runs the chunks; the star is the smoke
that prices the first cell. The later plan `TODO130` reads the data: the
effect tensor, the primitive profiles, the high-dimensional analysis, the
defect discovery and the reports.

## Consistency, resolved

- **Today vs the full loop**: today is the contract, the space, the meta,
  the smoke and the locks; the HPO campaign and the reports are later.
- **Known-working primitive vs untried combination**: the data records
  every axis value and knob; a working primitive's untried combination is
  a candidate in the HPO space.
- **Known-working boxes vs quarantine**: the row's status, cause, bar and
  ruler separate them; no hand list.
- **HPO vs the claim path**: HPO is rung 4, a coordinate; a claim is
  rung 3 at fixed effort; the two loops are separate.

## Bans (enforced by scan, not intention)

- No update-only search space; every declared knob is in the HPO space.
- No per-run wall-clock budget; the HPO budget is total, the watchdog is
  2× the pilot.
- No HPO without a measured cost model.
- No HPO without the campaign supervisor and its nine locks.
- No HPO without a reference per task and one-axis contrasts.
- No hardcoded task names in execution paths; use `coverage_schedule`.
- No detailed analysis or report today; no new statistics.
- No `replicate`, primary task or favorite task.
- No cell without the contract fields.
- No meta per cell; the store's meta is one row.
- No `workers` in the key; the same measurement is one cell.
- No `registration` row column; derive it.
- No fix that makes two copies agree in a test.

## Definition of done

```text
uv run python scripts/simplify/analysis_contract.py --check   # contract + HPO space
uv run comp preflight
uv run comp search --task <coverage first> --trials 1 --epochs 1 \
  --workers 1 --threads 1 --store results/lab/todo129/data.sqlite3  # the smoke
uv run pytest tests/unit/lab/test_the_analysis_contract_is_a_row.py \
  tests/unit/lab/test_the_hpo_space_covers_every_declared_knob.py \
  tests/unit/lab/test_the_hpo_schedule_is_successive_halving.py \
  tests/unit/lab/test_the_hpo_run_uses_the_supervisor.py \
  tests/unit/lab/test_a_reference_is_reserved_per_task.py \
  tests/unit/lab/test_the_star_is_the_smoke.py
```

and one page with the contract, the HPO space, the meta row, the smoke
row and the next campaign command. No detailed analysis today. The HPO
campaign is the fresh session's first command, under the supervisor.

## The success metric

```text
declared knobs in the HPO space : declared knobs outside it   (target 0)
ready collection paths           : commands that refuse at the first cell  (target 0)
cells ready to analyze           : cells that need a schema change
```

The plan is done when every declared knob is in the space, the HPO
schedule is successive halving under a total budget, the campaign
supervisor owns the run, the smoke writes a cell, and a later query can
read it.
