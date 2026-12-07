# TODO124 — The experiment lab: a small system that measures

**Rewritten 2026-12-07 after the pivot.** The previous plan (R1–R11) patched a
234,000-line bookkeeping layer to schedule three workers. The measurements said
the layer, not the workload, was failing: 36 of 144 cells ran, 0 contrasts
existed, and a chunk that died in 48 seconds left no exit code. This plan is
the replacement.

## What was built (DONE)

| # | the work | the evidence |
|---|---|---|
| L1 | **the lab package** — `Box`, `CellSpec`, `Pool`, `Store`, `paired_contrast`, `star`, `search`, `render`, CLI | `computronium/lab/` (1,807 lines including docstrings); `tests/unit/lab/` (19 tests, green) |
| L2 | **the pool** — Pebble `ProcessPool`, `spawn` context, one watchdog per cell, one row per timeout/crash | `test_a_cell_over_its_watchdog_is_a_timeout_row`, `test_an_unknown_task_is_an_error_row` |
| L3 | **the store** — one append-only SQLite table; a rerun measures only what is missing | `test_a_measured_row_is_skipped_on_the_next_run`, `test_a_star_rerun_measures_nothing_twice` |
| L4 | **the design** — the reference first, one axis per move, matched replicate seeds | `test_star_starts_at_the_reference_and_moves_one_axis`, `test_matched_boxes_share_a_seed_and_confirmation_is_disjoint` |
| L5 | **the verdict** — claim / coordinate / negative from five paired seeds, the margin and the MDE | `test_a_clear_paired_effect_is_a_claim`, `test_a_noisy_null_is_a_negative` |
| L6 | **the search** — Optuna TPE in worker-sized batches, then one promotion pass | `test_a_short_search_carries_its_best_box` |
| L7 | **the archive** — the retired system moved, the README regenerated, `comp` repointed | `archive/experiment_v1/` (510 renames); `uv run comp status` works |

**Measured on 2026-12-07** (`python -m computronium.lab star --task xor --seeds 2 --workers 3 --limit 1`):
14 cells in **22.7 s** at 3 workers, 10 ok and 4 illegal pairings recorded as
error rows. The report read n=2, so every contrast was a `coordinate`: the
verdict logic refuses to call a claim at two seeds, which is the point.

## What the old rows became

| old | state now |
|---|---|
| R1 fixed seed set | **done, by construction**: `seed_plan` is keyed by replicate index |
| R2 reference arm + one-axis moves | **done, by construction**: `star()` emits the reference first, then one move per axis |
| R3 promotion bridge | **deleted**: the loop's promoted cell and the ladder's `tuned` row measured different things; there is no ladder to bridge to |
| R4 cell watchdog | **done, by construction**: `CellSpec.timeout_s` is the Pebble timeout; the kill is a `timeout` row |
| R5 a failed cell names its box | **done**: every row carries its `CellSpec` (box, task, seed, fidelity) |
| R6 CEEC export ledger | **archived** with the export; the lab writes no ledger |
| R7 interval calibration | **kept** in `validation/preregistration.py`; the lab's contrast carries `n`, CI, p and MDE |
| R8 `one_hot` on a float target | **open** — a real kernel defect, see below |
| R9 closed checkpoint connection | **archived** with the checkpoint registry |
| R10 3-worker `delayed_cue` crash | **superseded**: workers are spawned, each cell is isolated, and a death is a `crash` row with its exit code. Re-test `delayed_cue` under the lab before closing it |
| R11 hero row ruler | **done**: the report reads the task's primary metric, never a guessed one |

## The methodology is now enforced (2026-12-07, second turn)

`AGENTS.experimenting.md` is implemented as rungs, not as prose. Every rule has
a command and a test:

| rule | command | lock |
|---|---|---|
| rung 0: is it wired | `comp preflight`, `comp probe` | `test_rungs.py` |
| rung 1: does it train | `comp probe` | `test_triage.py` |
| rung 2: the 3-point ladder | `comp ladder --knob K:lo:hi` | `test_triage.py::test_below_the_best_point_is_a_defect` |
| rung 3: the pre-registered claim | `comp claim --registration R` | `test_registration.py` |
| rung 4: competitiveness | `comp search` | `test_end_to_end.py` |
| a low cell is a defect, not a verdict | `comp triage` | `test_triage.py` |
| a defect names a mechanism, a probe, a test | `comp defects` | `test_defects.py` |
| a registration is committed before the seed | `comp claim` | `test_registration.py` |
| a watchdog is 2x a measured pilot | `comp pilot` | `test_pilot.py` |
| the raw data is always analyzable | `comp report` | `test_report.py` |
| **an unclean control claims nothing** | `comp report` | `test_report.py::test_an_unclean_control_claims_nothing` |
| breadth: the thinnest task leads | `comp campaign` | `test_end_to_end.py` |

**The first real run (2026-12-07)** found the flywheel's first defect: on
`xor`, the plain feedforward gradient reference sits at chance (0.4975 against
a 0.500 bar) across a 500x step-size ladder, while `attention`,
`closed_form_ridge` and `adafactor` reach 1.0 on the same seeds and budget.
The star's own guard refused the three apparent claims and named the cause.
`TODO125.md` carries the handoff, the defect probe order and the remaining
work.

## Remaining work

1. **A real star run at five seeds** on a cheap digital task (`xor`, `digits`,
   `copy_task`), with a level set that stays legal. Stop when a one-axis
   contrast exists on one task; then repeat on a second task.
   - command: `uv run comp star --task xor --seeds 5 --workers 3`
   - the default level set is every available primitive per axis (68 boxes at
     one seed); narrow it with `--limit N` or a `levels:` block in a config.
2. **R8 — the `one_hot` target lane.** Nine 2026-12-07 cells died with
   `one_hot is only applicable to index tensor of type LongTensor` on
   `pendulum_state` and `synthetic_forecast` (continuous targets) through
   `closed_form_ridge`. `CLASS_TARGET_ONLY` in
   `computronium/experiment/schema/seed_registries.py:350` lacks
   `(PLASTICITY, "closed_form_ridge")`; add it and the declared space refuses
   the pairing by name instead of raising inside the law.
3. **Dead lazy references** left in kept modules, all unreachable from the lab
   but wrong: `validation/preregistration.py:235` (`sec_pilot`),
   `schema/run_spec.py:251` and `schema/unified_config.py` (archived policy and
   loop), `kernel/search_space.py:1239,1314` (`sec_loop._params_for`),
   `execution/stage.py:29` (`policy.Policy`). Either archive the host module or
   inline what it needs.
4. **The ledger decision**: `evidence/` is kept because the claim ledger reads
   it, but the lab writes no CEEC rows. Decide whether the lab gains a ledger
   writer or the evidence package is archived too.

## The lab's contract (do not break)

- A cell is a **process**, never a thread: spawn, watchdog, exit code.
- A row is **the measurement**: box, task, seed, fidelity, status, metrics.
- A claim needs **five paired seeds**, a CI that clears the margin and
  `p < alpha`; anything less is a coordinate; a negative needs `mde <= margin`.
- A rerun **measures only what is missing**; the store is append-only.
- **One source of truth**: `Box` for identity, `task_registry` for the ruler,
  `preregistration` for the statistics.

## Acceptance

- `uv run pytest tests/unit/lab` green (19 tests, ~45 s).
- `uv run comp preflight --task xor` prints `PREFLIGHT: OK`.
- A star run at five seeds yields at least one `claim` or `negative` on one
  task, with its ruler, box and n in `results/lab/report.md`.
- `uv run python -c "import computronium"` passes the public-surface check.

## Do not

- Do not restore the archived system to fix one defect; copy the single
  function into the lab instead.
- Do not raise the seed floor to make a claim fit.
- Do not report a contrast without the reference at the same seed.
- Do not quote `val_acc` for a regression task; read `metric_for(task)`.
- Do not call a low cell a verdict: it is a defect or a knob.
