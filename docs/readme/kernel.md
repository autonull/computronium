## The Experiment Lab

`computronium.lab` runs cells and reports a paired effect:

```text
Box ──► CellSpec ──► Pool (spawned workers) ──► SQLite row ──► paired report
```

- **`space.py`** — `Box` (six axes and numeric params), the star design, and
  the replicate seed plan. A matched pair shares a seed; a box never owns one.
- **`cell.py`** — `CellSpec` / `CellResult`; the only trainer call, behind a
  lazy import so a report never pays torch's import.
- **`pool.py`** — Pebble process pool with `spawn` workers: one watchdog per
  cell and one crash row per cell, then the pool replaces the worker.
- **`store.py`** — one SQLite table, append-only. A rerun inserts what is
  missing and skips what exists; no migrations, no mirror, no server.
- **`stats.py`** — a paired contrast over the repository's bootstrap,
  permutation, Cohen's dz and MDE primitives.
- **`search.py`** — Optuna TPE in worker-sized batches, then one promotion
  pass at the next fidelity.
- **`report.py`** — census, failures, top boxes, star contrasts, Pareto.
- **`cli.py`** — `star`, `search`, `report`, `status`, `preflight`.

**Searched knobs.** `search` draws each numeric knob from its range:

<!-- gen:policy_table -->

**The command surface.** `python -m computronium.lab <command>`:

<!-- gen:cli_table -->

**What the lab keeps from the kernel.** `schema/` (the six axes, their
registries, `Coordinate` and `Schedule`), `kernel/` (compose, train, measure),
`registry/task_registry.py` (tasks, bars, objectives), `legality/`, and the
`evidence/` records the claim ledger reads. Everything that scheduled work is
archived under `archive/experiment_v1/`.

**The rules the report states.** A claim needs five paired seeds, a CI that
clears the task's margin, and a p-value below alpha. Anything less is a
`coordinate`. A `negative` needs the power gate: the design could have seen
the margin and did not. Every number carries its ruler, its box and its n.
