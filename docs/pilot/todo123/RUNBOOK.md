# The run contract — TODO123

"When I ask for X hours, I get X hours of loop time." This is how.

## Preflight (must be READY)
```
uv run python scripts/probes/todo123_campaign.py --preflight
```
Hard checks: the store opens, the state dir is writable, the audit is GREEN,
CUDA answers, the disk has 2 GB. Warnings: tasks without a standard
baseline (`breast_cancer`, `wine`). A hard failure exits before a cycle.

## Launch
```
uv run python scripts/probes/todo123_campaign.py --hours 8 --chunk-min 40 \
    --workers 3 --threads 3 --log results/todo123/run8h.log
```
Run it in the background, never in a foreground call: a tool call is capped
at 600 s.

## What it guarantees
- The budget is the **completed chunks' wall clock**: 8 h = 12 × 40 min.
- A server restart spends the interrupted chunk's time (it ran) and the next
  chunk resumes the next cycle from the loop's checkpoint.
- A chunk that dies in **under a minute** is a defect: it spends nothing and
  counts a failure; three in a row stop the campaign.
- A `--dry-run` prints the next chunk's exact command without spending.

## State
| file | holds |
|---|---|
| `results/todo123/run8h2/supervisor.json` | the budget, the spent seconds, the chunks, the failures, the last cycle |
| `results/todo123/run8h2/state/checkpoint.json` | the loop's next cycle and the run ids |
| `results/todo123/run8h/state/report.md` | the loop's own cycle table and gate calibration |
| `results/todo123/run8h2.log` | the loop's log |
| `results/todo123/supervisor8h2.log` | the supervisor's chunk ledger |

The first campaign's state (`run8h`) is archived, not deleted: its cycle 1
was poisoned by the 3-worker resume, and the fresh campaign starts clean.

## Relaunch after a restart
Run the same launch command. The supervisor reads its state file, the loop
reads its checkpoint, and the next chunk continues. Do not delete the state.

## A poisoned cycle is skipped, not retried forever
A chunk that dies in under a minute is a defect. The supervisor marks the
checkpoint's in-progress cycle `skipped`, starts the next cycle, and prints
`salvaged: cycle N skipped`. The skip is a finding in the report. Three
consecutive short failures still stop the campaign.

## Report
```
uv run python scripts/probes/todo123_report.py
```
The report reads the store and the ledger, not the log: the cycles and the
cells are the measurement; the accumulated budget is the supervisor's.

## Hazards
- **600 s per call**: the supervisor must be a background job.
- **Server restarts**: relaunch; the state resumes. The log's `chunk N` lines
  and the state's `spent_s` are the accounting.
- **`delayed_cue`**: excluded from the task schedule; it stopped cycle 3.
- **GPU contention**: the loop uses the GPU; the preflight's CUDA check is
  the guard.
- **A missing baseline is a finding, not a stop**: the preflight warns, the
  loop records `baseline=no`.
