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
| identity | six axes, `Box.params`, `task`, `seed`, `n_seeds`, `fidelity`, `epochs`, `registration` | group by primitive/task; untried combinations |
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
| `registration` | not in `CellSpec`/spec/row | a cell cannot name its pre-registered claim |
| store meta | no `meta` table | no commit, capability or task-registry hash |
| dry-run row | no new-store row with every field | the contract is unproven |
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

### D3 — the two missing fields (30 min)

- `workers` in `CellSpec`, its `to_dict`/`from_dict` and its `key`;
  `_per_box_specs` and the CLI pass it.
- `registration` in `CellSpec` (optional) and in the cell row; the claim
  command passes the registration path; a cell without one stores `""`.

Backwards compatibility is not kept: the old spec's missing keys read the
declared defaults; a new row carries them.

### D4 — the dry run (30 min)

One cell from the known-working pair into
`results/lab/todo129/ready.sqlite3`:

```text
reference  digital / feedforward / instantaneous / null / gradient / euclidean
treatment  analog / attention / instantaneous / null / gradient / euclidean
task       digits
seed       1
fidelity   L0
epochs     10
```

The row round-trips: every contract field is present, the meta reads, the
defect queue sees no new defect. No report and no analysis run.

### D5 — the lock and the page (20 min)

- `tests/unit/lab/test_the_analysis_contract_is_a_row.py`: every contract
  field is in the row or the meta; a planted missing field fails by name.
- `tests/unit/lab/test_a_ready_row_round_trips.py`: the dry-run row's
  fields, the meta's fields and the defect queue; no report is written.

Commit: `feat:` the contract, the meta, the fields and the locks;
`docs:` the page that names the contract and the next collection command.

## The next session

The first command collects, not analyzes:

```bash
uv run comp round --plan --lane measure \
  --tasks digits,copy_task --store results/lab/todo129/data.sqlite3
uv run comp round --run  --store results/lab/todo129/data.sqlite3
uv run comp round --close --store results/lab/todo129/data.sqlite3
```

or the existing `comp search` / `comp sweep` on the known-working boxes.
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
uv run python -c "..."                                        # one dry-run cell
uv run pytest tests/unit/lab/test_the_analysis_contract_is_a_row.py \
  tests/unit/lab/test_a_ready_row_round_trips.py
```

and one page with the contract, the meta row, the dry-run row and the next
collection command. No report and no analysis today.

## The success metric

```text
contract fields present : fields missing
cells ready to analyze  : cells that need a schema change
```

The plan is done when the next session can collect any cell and a later
query can read it, and no field has to be added after the data is spent.
