# TODO129 — Data-ready: collect once, analyze later

**The single source of truth for today's work.** It finishes the data
contract and the first collection path. The detailed analyses and reports
are `TODO130`, after the data exists. It does not replace `TODO128.md`;
the defects stay its repair queue.

## The two numbers this plan exists to move

```text
today     rows carry the axes, knobs, task, seed, fidelity, status, cause,
          metrics, curve, walltime, params, ruler, bar; a store has no meta
          (commit, capability, registry), no workers and no registration
target   every row and store carries the facts a later analysis needs:
          the contract, a meta row, a dry-run cell and a schema lock
```

## The correction

I was designing analyses and reports. That work is later. Today's work is
letting the data be collected so that any later query can use it.

```text
today   data-ready: the contract, the meta, the dry-run cell, the lock
later   TODO130: the effect tensor, profiles, defects, reports, the loop
```

## The contract

The later analyses need these fields. Every one is a stored fact, not a
second table.

| group | fields | later use |
|---|---|---|
| identity | six axes, `Box.params`, `task`, `seed`, `n_seeds`, `fidelity`, `epochs` | group by primitive/task; untried combinations |
| derived | `registration` from the registration file by task + box keys, not a row column | the claim context; a cell can be re-read without a second key |
| schedule | `batch_limit`, `batch_size`, `timeout_s`, `device`, `threads`, `workers`, `gpu_fraction` | cost, reproducibility, lane comparison |
| outcome | `status`, `cause`, `error`, `exit_code`, `nonfinite`, `heartbeat_age_s` | health, defects, instrument vs verdict |
| metrics | every measured key and the `curve` | effect, rank, curves, high-dimensional profiles |
| ruler | `ruler`, `direction`, `bar` | the task's own effect, floor and sign |
| cost | `walltime_s`, `param_count` | Pareto, price, lane variance |
| meta | `schema_version`, `commit`, `capability_sha`, `task_registry_sha`, `created` | reproducibility, comparisons across code versions |
| defects | `key`, `task`, `box`, `cause`, `mechanism`, `probe`, `test`, `status`, `resolved`, `evidence` | defect discovery, fix and retest |

## What is missing today

| gap | where | why it matters later |
|---|---|---|
| `workers` | not in `CellSpec`/spec | walltime and cost are lane-dependent |
| `workers` in the key | must **not** be added to `CellSpec.key` | the same measurement re-run at another worker count is one cell, not a new row |
| `registration` | derive it; do not add a row column | the same cell can serve two claims; a row column would overwrite or split |
| store meta | no `meta` table | no commit, capability or task-registry hash |
| collection dry run | no star/search run into a new store | one cell does not prove the collection path |
| next command | `round --plan` refuses without a priced pilot and a baseline | the fresh session would hit the same refusal |
| contract lock | no test that the fields exist | a missing field is found after the data is spent |

The defects table, the cause, the ruler, the bar, the metrics and the curve
already exist. They stay as they are.

## The work today

### D1 — the contract (30 min)

`configs/lab/analysis_contract.json` lists every field above and the later
use it serves. One home; no second schema. A check script,
`scripts/simplify/analysis_contract.py`, derives the row and meta fields
from the dataclasses and the SQLite table and refuses a contract that names
a field neither holds.

### D2 — the store meta (30 min)

Add a `meta` table (`key TEXT PRIMARY KEY`, `value TEXT NOT NULL`) and
`Store.read_meta`/`write_meta`. One row per store:
`schema_version`, `commit`, `capability_sha`, `task_registry_sha`,
`created`. The run, sweep, search and round write it once before the first
cell. It is the store's fact, not every cell's.

### D3 — the missing fields (30 min)

- `workers` in `CellSpec`, its `to_dict`/`from_dict` and the row, but **not**
  in `CellSpec.key`: the same measurement re-run at another worker count is
  one cell, not a new row. `_per_box_specs` and the CLI pass it.
- `registration` is **derived**, not stored: the registration file is named
  by task and the two box keys, so a later query loads it. A row column
  would overwrite or split a cell that serves two claims. The contract
  lists it under `derived`, not `identity`.

Backwards compatibility is not kept: the old spec's missing keys read the
declared defaults; a new row carries them.

### D4 — the collection dry run (30 min)

One **star** run from the known-working reference, not one cell, into
`results/lab/todo129/data.sqlite3`:

```bash
uv run comp star --task digits --limit 1 --seeds 5 --epochs 10 \
  --workers 1 --threads 1 --store results/lab/todo129/data.sqlite3
```

The star is the same path the claim store used: the reference and its one
move per axis, five paired seeds. It proves the collection path, the pool,
the row fields and the store meta together. The row round-trips: every
contract field is present, the meta reads, the defect queue sees no new
defect. The standard star report is a byproduct; no detailed analysis runs.

**If this command refuses, stop.** The plan is not done; the refusal names
the missing price, baseline or artifact and becomes the next fix. It is the
same command the fresh session will run.

### D5 — the lock and the page (20 min)

- `tests/unit/lab/test_the_analysis_contract_is_a_row.py`: every contract
  field is in the row or the meta; a planted missing field fails by name.
- `tests/unit/lab/test_a_ready_row_round_trips.py`: the star's rows, the
  meta's fields and the defect queue; no detailed analysis.
- `tests/unit/lab/test_the_star_is_the_collection_path.py`: the exact D4
  command writes five seeds and no refused box.

Commit: `feat:` the contract, the meta, the field and the locks;
`docs:` the page that names the contract and the next collection command.

## The next session

The first command collects, not analyzes, and it is the command D4 proved:

```bash
uv run comp star --task digits --limit 1 --seeds 5 --epochs 10 \
  --workers 1 --threads 1 --store results/lab/todo129/data.sqlite3
uv run comp star --task copy_task --limit 1 --seeds 5 --epochs 10 \
  --workers 1 --threads 1 --store results/lab/todo129/data.sqlite3
```

Loop the same command over the tasks the later analysis names. Do **not**
start with `comp round --plan`: it refuses without a priced pilot and a
baseline. The round is for a later turn, after the star has priced the
boxes and the baseline exists. The `comp search` alternative tunes one task
with Optuna; the `comp star` is the narrow multi-box path that fills the
rows today.

The later plan `TODO130` reads that data: the effect tensor, the primitive
profiles, the high-dimensional analysis, the defect discovery and the
reports.

## Requirements coverage

| requirement | enabled by |
|---|---|
| high-dimensional analysis | axes, params, task, seed, fidelity, metrics, curve |
| untried ontology combinations | all axes and params, the capability hash, the legal freeze |
| compare primitives on tasks | the task, the box and the seed in every row |
| no favorites | the task is a field; no `replicate` or primary |
| known-working primitives | the axis values stay in the box; the quarantine is a status/cause |
| defect discovery and fixing | `status`, `cause`, `error`, `exit_code` and the defects table |
| self-fixing and self-optimizing | the same rows drive the fix queue and the Optuna study |
| reports at any point | the query reads the row and the meta; no report today |
| one-day completion | D1–D5: contract, meta, fields, dry run, lock |

## Consistency, resolved

- **Today vs the full loop**: today is data readiness; the analysis, the
  exploration and the mixed round are later. No conflict remains.
- **Known-working primitive vs untried combination**: the data records
  every axis value and knob; a primitive can be known-working at the axis
  level while its combination is still untried. The later plan can use
  untried combinations of working primitives without a new data schema.
- **Known-working boxes vs quarantine**: the row's status, cause, bar and
  ruler let the later query separate a known-working box from a defective
  one. No hand list is stored.

## Tomorrow's conversation, pre-answered

| what would bring us back | resolved by |
|---|---|
| `comp round --plan` refuses | D4 proves `comp star`; the round waits for a pilot and a baseline |
| the star is one task | the next session loops the same command over tasks; no favorite |
| one cell is not the path | D4 runs five seeds and the whole star |
| `workers` in the key fragments rows | D3 puts it in the row, not the key |
| `registration` as a row column splits a cell | D3 derives it from the file by task + box keys |
| a missing field is found after the data | D5's contract lock fails before the first spend |
| there is no meta | D2 writes one row per store |
| a detailed report is not ready | `TODO130` reads the rows; today only the data |
| Optuna is not used today | the data carries the knobs; `TODO130`'s study uses them |
| a defect is not fixed today | the defects table and cause are ready; the fix is a later action |
| known-working vs untried is unresolved | the data records every axis; the later plan uses primitive-level working values |

## Bans (enforced by scan, not intention)

- No detailed analysis or report today; no new statistics.
- No untried combination run today; the dry run uses the known pair.
- No `replicate`, primary task or favorite task in the contract.
- No cell without the contract fields; a missing field is a defect.
- No meta per cell; the store's meta is one row.
- No second ledger, table or report path.
- No hand-written field list; the contract is derived from the classes and
  the table.
- No fix that makes two copies agree in a test.

## Definition of done

```text
uv run python scripts/simplify/analysis_contract.py --check   # contract current
uv run comp preflight
uv run comp star --task digits --limit 1 --seeds 5 --epochs 10 \
  --workers 1 --threads 1 --store results/lab/todo129/data.sqlite3  # the path
uv run pytest tests/unit/lab/test_the_analysis_contract_is_a_row.py \
  tests/unit/lab/test_a_ready_row_round_trips.py \
  tests/unit/lab/test_the_star_is_the_collection_path.py
```

and one page with the contract, the meta row, the star's rows and the next
collection command. No detailed analysis today.

## The success metric

```text
contract fields present : fields missing
cells ready to analyze  : cells that need a schema change
ready collection paths  : commands that refuse at the first cell   (target 0)
```

The plan is done when the next session can collect any cell and a later
query can read it, and no field has to be added after the data is spent.
