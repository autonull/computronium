## FAQ / Troubleshooting + Glossary

**FAQ**

- *`ModuleNotFoundError` after a sync* — run `uv sync --dev --group test-full` (bare `uv sync` strips the dev and test-full groups) and the dev-env smoke command.
- *A batch file refuses a new code version* — an ExperimentBatch is written only under the code version in its header; after a code change, measuring starts a new batch (`comp measure` refuses rather than mixing versions). One writer owns a batch file (the worker pool); readers scan freely.
- *`UnsupportedSchemaVersionError`* — a record was written by a newer kernel than the reader. Upgrade the reader; unknown-field tolerance is fail-closed by design.
- *GPU* — optional. `uv run comp measure --task xor` runs on CPU.

**Glossary**

- **Coordinate** — a point in the 6-axis space; the unit of comparison.
- **RunSpec** — the serialized specification of a run: question, space, stages, budget.
- **SearchSpace** — the legality-checked subspace a policy proposes within.
- **Policy** — the proposal strategy; the only varying part between kernel experiments.
- **Stage** — one step S1–S11 of the pipeline.
- **Record** — one measured row in the evidence store (identity, provenance, status, payload).
- **Claim** — a governed statement derived from records, with a verification level.

