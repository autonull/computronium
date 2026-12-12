## CLI reference

`comp <command>` — every subcommand either works end-to-end or does not exist in the dispatcher:

<!-- gen:cli_table -->

Measure writes one ExperimentBatch file per run: a header (declared systems,
seeds, kind, code version) plus one result row per attempt. A rerun under a
different code version refuses the file; documentation changes do not. A
result runs in its own spawned worker with a time limit, so a timeout or a
crash is a row, never a lost batch.

Measure operations:

```bash
uv run comp measure --task xor --seeds 3 --epochs 5        # the reference system
uv run comp measure --task xor --one-axis --seeds 2        # reference + one-axis moves
uv run comp search --task xor --trials 24                  # full-space search, study in the batch file
uv run comp report --gate coverage                         # exit 0 only when every legal pair is classified
uv run comp doctor                                         # spend nothing; names what is missing
```

A confirm batch (`measure --kind confirm`) supports a claim only through
the checks in the report: two fresh seed lists, the reference above its pass
mark, matched tuning, agreeing lists, enough power. Verdicts are `claim`,
`negative`, `descriptive` or `incomplete`. The old campaign machinery is
archived under `archive/experiment_v1/`.
