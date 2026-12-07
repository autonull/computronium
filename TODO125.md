# TODO125 — The first real run, and the defect it found

**Opened 2026-12-07, after the lab's first 5-seed run.** `TODO124.md` holds
what was built and why; this file holds the handoff: the measured result, the
one defect it exposed, and the exact next commands.

## Where the lab stands

`computronium/lab` implements the methodology in `AGENTS.experimenting.md`
as commands over one store:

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
| **a cell must learn its task at a workable box** | `cell.run_cell` | `test_learning_lock.py` |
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

## What the first run actually found (2026-12-07, the outcome turn)

The run blamed the reference. The measurement blamed the trainer. Two defects
made **every** feedforward cell sit at chance, and the 56 plumbing tests were
green through both — they assert declarations, not outcomes.

| # | the defect | the measurement | the fix | the lock |
|---|---|---|---|---|
| D1 | **the kernel rung trained a different network**: `BackpropKernelBackend.update_weights` is plain SGD, while the composed update carries momentum 0.9 — identical at step 1, divergent at step 2, and the parity gate only probes one step | digits, L1, lr 0.05, 20 epochs: **kernel 0.0778**, detached **0.9639** | `evaluate._attach_algorithm_kernel_backend` refuses the rung when `update.momentum != 0` | `test_learning_lock.py::test_a_gradient_cell_learns_its_task` (bar 0.80) |
| D2 | **a boolean knob could not cross the box**: `Box.params` stores floats, so `credit.train_biases=1.0` died in the worker with `'float' object cannot be interpreted as an integer` | one cell, `status=error` | `compose._typed_kwargs` casts every knob to its factory annotation | `test_a_boolean_knob_reaches_the_config` |
| D3 | **the star tuned its control at 1 epoch** (one optimizer step on xor, 45 on digits) and persisted the noise winner in `reference.json`; every later run read it back and could not retune | digits' control picked `step_size=1e-4` and read **0.13**; at 0.05 / 10 epochs it reads **0.8772 ± 0.0349** | `TaskSpecEnriched.learning_floor` (xor=10, digits=10); the star tunes and runs at `max(epochs, floor)`; a tune that clears no bar is not persisted | the star report's clean control |

The frozen-bias default is **not** the cause. Measured with the kernel
detached, digits at 20 epochs: **0.9222 frozen** vs **0.9639 trained** (4 pp,
and both 0.95+ at 40). The weights-only contract stays declared and reachable
through `credit.train_biases`.

## The first real result (2026-12-07)

`uv run comp star --config configs/lab/digits_star.json` — the control tunes
itself (`update.step_size=0.1`), then every box runs at digits' floor
(10 epochs), 5 seeds, 3 workers:

| box | mean `val_acc` | std | seeds |
|---|---:|---:|---:|
| plasticity=closed_form_ridge | **0.9067** | 0.0177 | 5 |
| **reference** | 0.8772 | 0.0349 | 5 |
| substrate=analog | 0.7394 | 0.0896 | 5 |
| update=adafactor | 0.1078 | 0.0176 | 5 |

| move | n | effect | 95% CI | p | MDE | verdict |
|---|---:|---:|---|---:|---:|---|
| plasticity=closed_form_ridge | 5 | +0.0294 | [−0.0100, +0.0689] | 0.3342 | 0.0398 | coordinate |
| substrate=analog | 5 | −0.1378 | [−0.2233, −0.0506] | 0.0444 | 0.0872 | coordinate |
| update=adafactor | 5 | −0.7694 | [−0.7894, −0.7506] | 0.0076 | 0.0196 | coordinate |

37 cells, 22 ok, 10 error (two illegal pairings), **5 timeout**, median
walltime 4.8 s. The control is clean (0.8772 against a 0.100 bar), so the
contrasts are readable — and none reaches a claim, because `adafactor`'s and
`analog`'s intervals are one-sided against the reference at n=5, and
`closed_form_ridge`'s interval spans zero.

## Remaining work, in order

1. **The watchdog is priced at the screening budget, not the star's** — the
   green run found it: the 5 `geometry=attention` cells timed out at 12.95 s
   while running 10 epochs. `_timeout` prices the pilot at 1 epoch, so the
   watchdog is not 2× the cell it guards. Price the pilot at
   `max(epochs, floor)`; then re-run and the `timeout` row closes
   (`test_pilot.py` extends to the fidelity).
2. **The `xor` green re-run**: `comp star --task xor --seeds 5` now tunes at
   its floor (10 epochs) and upgrades the control. `comp triage --task xor`
   then `resolve_box` closes the old defect box on the green re-run. A
   saturated `claim` there is still a coordinate: attention, ridge and
   adafactor share 1.0.
3. **A second task.** `comp campaign --tasks digits,copy_task` walks the
   thinnest first; stop when one contrast exists on two tasks.
4. **The claim path end to end.** Write one registration
   (`configs/lab/<task>_<ref>_<trt>.json`, see `registration.Registration`),
   then `comp claim --registration <path>`; a clean control plus 5 seeds is
   the whole cost.
5. **`delayed_cue` under the lab** (old R10). Workers are spawned and a death
   is a `crash` row, so the old 3-worker crash should be reproducible and
   readable now.
6. **Dead lazy references** left in kept modules (all unreachable from the
   lab): `validation/preregistration.py:235` (`sec_pilot`),
   `schema/run_spec.py:251` + `schema/unified_config.py` (archived policy and
   loop), `kernel/search_space.py:1239,1314` (`sec_loop._params_for`),
   `execution/stage.py:29` (`policy.Policy`).
7. **The ledger decision**: `evidence/` is kept because the claim ledger reads
   it, but the lab writes no CEEC rows. Decide: a lab ledger writer, or
   archive `evidence/` too.

## Verified state at handoff

```
uv run pytest tests/unit/lab          # 56 passed, ~168 s
uv run comp preflight --task xor      # PREFLIGHT: READY
uv run comp star --config configs/lab/digits_star.json
                                      # 37 cells, reference 0.8772 ± 0.0349
uv run ruff check <changed files>     # clean
uv run pyright <changed files>        # 0 errors
```

## Do not

- Do not read a contrast as evidence while the control is at its bar; the
  guard is in `report.reference_clean` and the gap names it.
- Do not lower the bar or the seed floor to make the run claim.
- Do not treat the `xor` reference at chance as a verdict on gradient: the
  chance was the kernel rung, not the law.
- Do not tune or run a contrast at a fidelity below the task's
  `learning_floor`: at 1 epoch a step-limited task's control is noise, and a
  noise winner persisted in `reference.json` poisons every later run.
- Do not trust a one-step parity gate for a training rung: momentum and a
  kernel can agree on step 1 and diverge on step 2.
