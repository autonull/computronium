# archive/experiment_v1 — the retired experiment system

This tree holds the experiment bookkeeping that `computronium/lab` replaced
on 2026-12-07. It is kept for reference and for the measurements it recorded;
nothing here is imported by the package.

## What moved

| path | why it is retired |
|---|---|
| `computronium/experiment/surface/` | the old CLI, dashboard and report generators |
| `computronium/experiment/execution/` | the pipeline stages, policy catalog, backends, campaign supervisor, Hyperband, statistical promotion |
| `computronium/experiment/registry/{loop,campaign,baseline,schedule,defect_registry}.py` | the closed loop and its promotion ladder |
| `computronium/experiment/evidence/{ceec_export,corpus,reader,breadth,...}.py` | the corpus, breadth and CEEC-export readers |
| `computronium/experiment/sec_*.py`, `wave.py`, `simple_survey.py`, `probe.py`, `survey_cli.py`, `locks.py` | the SEC ladder, the wave survey and the probe harness |
| `computronium/cli/` | the old `comp` dispatcher |
| `computronium/primitives/{cases,fit,surface}.py` | primitive case/fit helpers that read the archived SEC modules |
| `computronium/validation/{composition_ladder,matched_substrate,...}.py` | harnesses that drove the archived pipeline |
| `tests/**` (231 files) | the locks and suites for the archived modules |

## Why

The old system needed 234,000 lines to schedule three workers and compare
numbers, and it could not answer "why did the process exit" when a chunk died
in 48 seconds. `computronium/lab` is about 1,300 lines: a box, a cell, a
process pool, one SQLite table, a paired contrast and a report. The science
it keeps — `schema/`, `kernel/`, `registry/task_registry.py`, `legality/`,
`evidence/`, `validation/preregistration.py` — was never the problem.

## If a measurement is needed from here

The modules still import their own dependencies by absolute path. Copy the
one module you need back under a temporary name rather than restoring the
package: the surface check in `computronium/__init__.py` rejects a README
that documents a path that does not exist, and the lab's tests assume the
archived names are gone.
