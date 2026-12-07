## CLI reference

`comp <command>` — every subcommand either works end-to-end or does not exist in the dispatcher:

<!-- gen:cli_table -->

The lab writes one append-only SQLite row per cell; a rerun measures only
what is missing. A cell runs in its own spawned process with a watchdog, so
a timeout or a crash is a row, never a lost campaign.

Lab operations:

```bash
uv run comp preflight --task xor          # one smoke cell; names what is missing
uv run comp star --task xor --seeds 3     # reference + one-axis moves
uv run comp search --task xor --trials 24 # TPE over the knobs, then promotion
uv run comp report --task xor             # census, contrasts, Pareto, failures
uv run comp status                        # the store's census
```

A star run's verdict is `claim`, `coordinate` or `negative`: a claim needs
five paired seeds and a CI that clears the task's margin. The old campaign
machinery is archived under `archive/experiment_v1/`.
