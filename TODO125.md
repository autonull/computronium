# TODO125 — The first real run, and the defect it found

**Opened 2026-12-07, after the lab's first 5-seed run.** `TODO124.md` holds
what was built and why; this file holds the handoff: the measured result, the
one defect it exposed, and the exact next commands.

## Where the lab stands

`computronium/lab` implements the methodology in `AGENTS.experimenting.md`
as five commands over one store:

| command | rung | what it does |
|---|---|---|
| `comp preflight --task T` | 0 | one 2-epoch cell: legal, composes, moves its loss |
| `comp probe --task T` | 0→1 | rung 0, then one training cell, then triage |
| `comp ladder --task T --knob K:lo:hi` | 2 | 3 points + 1 confirmation seed, best point named |
| `comp star --task T --seeds 5` | 3 | **tunes the control**, then the reference + one-axis moves |
| `comp claim --registration R` | 3 | the pre-registered fixed-n paired claim |
| `comp search` | 4 | TPE over the knobs, then one promotion pass |
| `comp pilot` | — | measures the cost model a watchdog is priced from |
| `comp triage` / `comp defects` | — | classify cells, record/resolve defects |
| `comp campaign --tasks a,b,c` | — | the thinnest task first, from the store's coverage |

Methodology rules now enforced in code, each with a test:

| rule (`AGENTS.experimenting.md`) | where | test |
|---|---|---|
| cheapest falsifier first (rungs 0–2 before 3) | `rungs.py`, `cli.py` | `test_rungs.py` |
| a low cell is a defect with a named mechanism | `triage.py` | `test_triage.py` |
| a defect needs a probe and a failing test | `defects.py` | `test_defects.py` |
| a registration is committed before the first seed | `registration.py` | `test_registration.py` |
| a post-hoc margin cannot claim | `registration.post_hoc` | `test_registration.py` |
| a claim needs five paired seeds + CI + p < alpha | `stats.py` | `test_stats.py` |
| a negative needs `mde <= margin` | `stats.py` | `test_stats.py` |
| the ruler belongs to the task | `cell._ruler`, `report.py` | `test_ruler.py` |
| every cell records its box, ruler and heartbeat | `cell.py`, `store.py` | `test_store.py` |
| a watchdog is 2× a measured pilot | `pilot.py` | `test_pilot.py` |
| the raw data is always analyzable | `report.py` | `test_report.py` |
| **an unclean control claims nothing** | `report.reference_clean` | `test_report.py` |
| breadth: the thinnest task leads | `breadth.py` | `test_end_to_end.py` |

## The first real run (2026-12-07)

`comp star --task xor --seeds 5 --workers 3 --limit 1`, 3 workers, L0/1 epoch,
`results/lab/run2.sqlite3` (git-ignored; regenerate with the command):

| box | mean `val_acc` | std | seeds | params |
|---|---:|---:|---:|---:|
| geometry=attention (step 0.1) | **1.0000** | 0.0000 | 5 | 41,594 |
| plasticity=closed_form_ridge (step 0.1) | **1.0000** | 0.0000 | 5 | 49,997 |
| update=adafactor (step 0.1) | 0.5925 | 0.1286 | 5 | 49,997 |
| substrate=analog (step 0.1) | 0.4995 | 0.0103 | 5 | 49,997 |
| **reference** (gradient/feedforward/euclidean, step 0.1) | 0.4975 | 0.0122 | 5 | 49,997 |

37 cells, 27 ok, 10 error (two illegal pairings, 5 seeds each), 0 timeouts,
median walltime **0.53 s**.

**The star's own guard refused the claims.** `attention` and
`closed_form_ridge` show +0.5025 with CI [+0.4925, +0.5125], p=0.0076 and
MDE 0.0101 — a textbook claim on the arithmetic. But the **control sits at
0.4975 against a 0.500 bar**, so `reference_clean` downgraded all four
contrasts to `coordinate` and the gap names the cause. That is the
methodology's own rule: an under-tuned control is not evidence.

## The defect this run found

**The reference box does not train `xor` at L0/1 epoch.** The ladder measured
it directly:

| `update.step_size` | `val_acc` |
|---|---:|
| 0.001 | 0.4875 |
| 0.0224 | 0.4875 |
| 0.5 | 0.5125 |

A 2-class task at chance across a 500× learning-rate range is a **rung-1
defect**, not a coordinate: per the triage table, check the label channel, the
pseudo-gradient norm, and the act/param counts. `attention`,
`closed_form_ridge` and `adafactor` all reach 1.0 on the same task, same
budget, same seeds — so the task, the loader and the store are fine; the
mechanism that fails is the plain feedforward gradient path.

Candidate mechanisms, cheapest first:

1. `xor` declares `output_dim=2` and a `val_acc` bar of 0.5; check the label
   channel reaches the credit (`label_channel.py`, `error_blind=False`).
2. The default `param_budget=50_000` composes ~50k params for a 2-input task;
   check the geometry's hidden width and whether the first Linear collapses.
3. One epoch at `batch_limit=0` is the task's full length; check
   `steps_per_task` gives the optimizer more than one step.

The probe that decides it, in order:

```bash
uv run comp probe --task xor --store results/lab/defect.sqlite3
uv run comp ladder --task xor --knob update.step_size:0.001:0.5 --epochs 3
uv run comp probe --task xor --epochs 5
```

If the cell trains at 3 epochs, the defect is the **fidelity ladder** (L0/1
epoch is below the task's learning floor) and the fix is the box, not the law.
If it does not, it is the label channel or the geometry.

## Remaining work, in order

1. **The `xor` reference defect** (above). Record it with
   `comp triage --task xor` once fixed; `resolve_box` closes it on the green
   re-run. This is the flywheel's first turn: the run named it, the fix widens
   the system.
2. **A second task.** The first run covered one task. `comp campaign --tasks
   digits,copy_task,xor` walks the thinnest first; stop when one contrast
   exists on two tasks.
3. **The claim path end to end.** Write one registration
   (`configs/lab/<task>_<ref>_<trt>.json`, see `registration.Registration`),
   then `comp claim --registration <path>`; a clean control plus 5 seeds is
   the whole cost.
4. **`delayed_cue` under the lab** (old R10). Workers are spawned and a death
   is a `crash` row, so the old 3-worker crash should be reproducible and
   readable now.
5. **Dead lazy references** left in kept modules (all unreachable from the
   lab): `validation/preregistration.py:235` (`sec_pilot`),
   `schema/run_spec.py:251` + `schema/unified_config.py` (archived policy and
   loop), `kernel/search_space.py:1239,1314` (`sec_loop._params_for`),
   `execution/stage.py:29` (`policy.Policy`).
6. **The ledger decision**: `evidence/` is kept because the claim ledger reads
   it, but the lab writes no CEEC rows. Decide: a lab ledger writer, or
   archive `evidence/` too.

## Verified state at handoff

```
uv run pytest tests/unit/lab          # 54 passed, ~82 s
uv run comp preflight --task xor      # PREFLIGHT: READY
uv run comp star --task xor --seeds 5 # 37 cells, 0.53 s median, claims refused
uv run ruff check computronium/lab    # clean
uv run pyright computronium/lab       # 0 errors
```

## Do not

- Do not read a contrast as evidence while the control is at its bar; the
  guard is in `report.reference_clean` and the gap names it.
- Do not lower the bar or the seed floor to make the run claim.
- Do not treat the `xor` reference at chance as a verdict on gradient.
- Do not restore `archive/experiment_v1` to fix one defect; copy the single
  function into the lab.
