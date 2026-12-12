## Measure: the experiment loop

`computronium.measure` runs declared systems and reports over the files
they land in:

```text
Coordinate + Schedule ──► ExperimentBatch file ──► scanned report ──► claim checks / coverage gate
```

- **`systems.py`** — the declared lists: the task's reference system, one-axis
  moves, every option, three-point walks and loop-generated confirmation
  lists. Legality comes from the harvested registries, never a second table.
- **`batch.py`** — one file per ExperimentBatch (header + result rows), the
  code-version guard, and the scan every report reads.
- **`runner.py`** — spawned workers with time limits over the one training
  path (`evaluate_cell`); a timeout or crash still leaves its result row.
- **`search.py`** — full-space search: every choice on all six axes and every
  numeric setting the sampled system accepts; the Optuna study lives in the
  ExperimentBatch file and refused draws cost no result.
- **`loop.py`** — the continuous loop under a supervisor (one at a time):
  starts-up, short measurements, search and confirm stages, each pass writing
  its batches and reports.
- **`claims.py`** — whether a comparison may be called a claim, computed by
  scanning the files (fresh seed lists, reference above its pass mark,
  tuning matched, lists agreeing, pooled-task agreement).
- **`cli.py`** — `measure`, `search`, `loop`, `report`, `fix`, `doctor`,
  `node`: the `comp` entry point.

**Declared knobs.** A walk or a search draws each numeric setting from the
range its axis declares:

<!-- gen:policy_table -->

**The command surface.** `python -m computronium.measure <command>`:

<!-- gen:cli_table -->

**What measure keeps from the kernel.** `schema/` (the six axes, their
registries, `Coordinate` and `Schedule`), `kernel/` (compose, train, measure),
`registry/task_registry.py` (tasks, bars, objectives), and `legality/`.
Everything that scheduled work in the old lab is archived under
`archive/experiment_v1/`; old lab data stays frozen on disk, unread.

**The rules the report states.** A claim needs two fresh confirmation seed
lists, the reference above its pass mark (`[at chance]` otherwise), the same
code version, tuning amounts matched, the lists agreeing, and enough power
for the margin. Anything less is `descriptive` or `incomplete`, naming the
checks it failed. Every number carries its metric, its pass mark and its
epochs run.
