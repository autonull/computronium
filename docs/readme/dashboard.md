## The dashboard

There is one dashboard: the report, served live.

```bash
uv run comp report --serve                       # drilldown over the ExperimentBatch files
uv run comp report --format html --out report.html   # the same data as a snapshot file
```

`--serve` presents the report data as pages — overview (gate verdict and
reasons, classification counts, latest highlights, best per task), state
(per option × task, with cause, error, refusal and price), failures (ranked
clusters by cause × option × task), tests (each fix test's latest outcome,
code version and batch — a test last run under another code version reads
`unknown`, never passing), progress (archived pass reports), and one result
row's full record (system, conditions, metrics, curve, error, provenance).
Every request rescans the ExperimentBatch files, so the page always reflects
the latest loop pass, fix or search with no regeneration step; the server
never writes batches.

```bash
uv run comp loop --results 20   # in another terminal: keep measuring
```

The older interactive dashboard over the DuckDB demo store (`experiment/`
dashboard commands) is left untouched until this page has covered its job
for a full pass cycle.
