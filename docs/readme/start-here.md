## Start here

Seven commands, no second document. Every measured thing lands in one
ExperimentBatch file per run — a header plus one result row per attempt —
and every report is computed by scanning those files.

```bash
uv sync --dev --group test-full
uv run comp measure --task xor --seeds 2 --epochs 1   # the task's reference system
uv run comp report --results-dir results/exp         # state, failures, claims, gate
uv run comp doctor                                   # spend nothing: env + code version
uv run comp --help                                   # the seven commands
```

**Live dashboard** (the same report, served over the files):

```bash
uv run comp report --serve            # overview → state → failures/tests → one result row
uv run comp loop --results 20         # keep measuring in another terminal
```

Every dashboard request rescans the ExperimentBatch files, so a new batch
changes the next page with no rebuild. The dashboard shows what has been
measured, what the declared space refuses (with the rule that refuses it),
which failures cluster, which fix tests pass under the current code version,
and what the coverage gate still owes.

What comes out:

- one result row per attempt — crashes, timeouts and refusals included —
  carrying the metric, its direction, the pass mark, the epochs actually run,
  the per-epoch curve and the time taken;
- claims computed from the files: a claim needs two fresh confirmation seed
  lists, the reference above its pass mark, matched tuning, agreeing lists
  and enough power for the margin — anything less is reported as exactly
  that, with the checks it failed named;
- a coverage gate with an exit code (`comp report --gate coverage`): every
  legal system × task pair measured, refused, or priced and deferred.

The Python library is separate and usable on its own — see
[Machine learning library](#machine-learning-library) below, or run the
60-second snippet it contains.

### Documentation site

`docs/index.html` is one self-contained site with three sets: the **About**
slides, the full **Documentation** reference, and the **Cheatsheet** as a
zoomable architecture map whose panels open their documentation. Serve it from
`docs/` so its relative links resolve:

```bash
uv run python docs/serve.py
```

Then open <http://127.0.0.1:8000/>. The plain-Markdown twin is
[`docs/index.md`](docs/index.md).
