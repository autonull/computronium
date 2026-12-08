# TODO125 — The first real run, the defects it found, and the ontology sweep

**Continued in [`TODO126.md`](TODO126.md).** That file answers the question
this one raises: seven defects, all found by a human reading a report. The
flywheel needs `comp sweep` → `comp queue` → `comp health --check` →
`comp record`, and `comp propose` for the discovery half. The measurements
below stay as the record; the structure is in `TODO126`.

**Opened 2026-12-07, after the lab's first 5-seed run.** `TODO124.md` holds
what was built and why; this file holds the handoff: the measured results, the
defects they exposed, and the exact next commands.

## Where the lab stands

`computronium/lab` implements the methodology in `AGENTS.experimenting.md`
as commands over one store:

| command | rung | what it does |
|---|---|---|
| `comp preflight --task T` | 0 | one 2-epoch cell: legal, composes, moves its loss |
| `comp probe --task T` | 0→1 | rung 0, then one training cell, then triage |
| `comp ladder --task T --knob K:lo:hi` | 2 | 3 points + 1 confirmation seed, best point named |
| `comp star --task T --seeds 5` | 3 | tunes the control **and each arm**, then the contrasts |
| `comp campaign --config C` | 3 | the star over `tasks`, thinnest first |
| `comp claim --registration R` | 3 | the pre-registered fixed-n paired claim |
| `comp search` | 4 | TPE over the knobs, then one promotion pass |
| `comp health --axis A` | 2 | **one laddered cell per primitive per task** |
| `comp patterns` | — | **pools each move across tasks, tests heterogeneity** |
| `comp pilot` / `triage` / `defects` / `report` / `status` | — | cost, classification, defects, rendering, census |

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
| a watchdog is 2× a measured pilot at the run's size | `pilot.py`, `cli._price` | `test_pilot.py` |
| the raw data is always analyzable | `report.py` | `test_report.py` |
| **an unclean control claims nothing** | `report.reference_clean` | `test_report.py` |
| **a cell must learn its task at a workable box** | `cell.run_cell` | `test_learning_lock.py` |
| **a task declares its learning floor** | `task_registry`, `cli._star_epochs` | `test_config.py` |
| **an arm carries its own declared step** | `space.arm` | `test_health.py` |
| **health reads a primitive's best point** | `health.health` | `test_health.py` |
| **a declaration is the run (no silent drops)** | `config.LabConfig` | `test_config.py` |
| **a slice restricts one axis, keeps the rest** | `cli._levels` | `test_patterns.py` |
| **a pattern is pooled, with its heterogeneity** | `patterns.pool` | `test_patterns.py` |
| breadth: the thinnest task leads | `breadth.py` | `test_end_to_end.py` |

## What the runs found (2026-12-07)

The first run blamed `xor`'s reference. The measurement blamed the system.
Every defect below was found by a run and closed with a lock that fails on the
**outcome**, not on a declaration — the plumbing tests were green through all
of them.

| # | the defect | the measurement | the fix | the lock |
|---|---|---|---|---|
| D1 | **the kernel rung trained a different network**: `BackpropKernelBackend.update_weights` is plain SGD while the composed update carries momentum 0.9 — identical at step 1, divergent at step 2, and the parity gate probes one step | digits/L1/lr 0.05/20 ep: **kernel 0.0778**, detached **0.9639** | `evaluate` refuses the rung when `update.momentum != 0` | `test_a_gradient_cell_learns_its_task` |
| D2 | **a boolean knob could not cross the box**: `Box.params` stores floats, so `credit.train_biases=1.0` died in the worker | one cell, `status=error` | `compose._typed_kwargs` casts to the factory annotation | `test_a_boolean_knob_reaches_the_config` |
| D3 | **the star tuned its control at 1 epoch** and persisted the noise winner in `reference.json` | digits' control picked `1e-4` and read **0.13**; at 0.05/10 ep it reads **0.8772 ± 0.0349** | `TaskSpecEnriched.learning_floor`; the star tunes and runs at `max(epochs, floor)`; a tune that clears no bar is not persisted | the star report's clean control |
| D4 | **the watchdog extrapolated per-epoch from a 1-epoch pilot** | `copy_task`'s attention cell costs 19 s/epoch against 2.4 s/epoch feedforward; 5 cells killed at 112 s | the pilot is measured at the run's own epoch count | `test_pilot.py` |
| D5 | **a declaration was silently dropped**: `LabConfig` had no `tasks` field, so a campaign file's `"tasks"` was ignored and the default list ran | one campaign ran `xor` instead of the declared three | `extra="forbid"`, `tasks`, and a validator that refuses a `task` outside `tasks` | `test_config.py` (6 tests) |
| D6 | **the star copied one step size onto every update rule**: it is a gradient-relative lr for euclidean and a per-element displacement for adam/adafactor/lion | digits/L1/10 ep: adam **0.908 at 1e-3**, **0.083 at the control's 0.1**; adafactor **0.919 vs 0.083** | `space.arm` seeds each arm with its own declared step; `_best_arm` ladders two decades around it | `test_an_update_arm_carries_its_own_declared_step` |
| D7 | **a declared default is a claim, not a measurement**: 5 of 18 update rules sit at chance at their own default | bayesian_online 0.08 → **0.80 at 1.0**; spectral_constrained 0.09 → **0.88**; elastic 0.09 → **0.88** | health and the star ladder each primitive's own range (rung 2 per arm) | `test_health_reads_the_best_point_not_the_first_cell` |

## Results

**The update axis, after D6/D7** (`comp health --axis update`, digits, L1/10
epochs, 5-point ladder per rule, 1 seed): **15 of 17 healthy**, from 8 before.

| healthy (0.78–0.99) | not yet | why |
|---|---|---|
| ortho_adam 0.986, adafactor 0.953, adam 0.942, quantized_adam 0.933, role_split 0.931, muon 0.925, riemannian_orthogonal 0.925, mean_norm 0.922, lion 0.908, local_adam 0.847, bayesian_online 0.842, synaptic_intelligence 0.831, schedule_free 0.786, spectral_constrained 0.783, elastic_consolidation 0.783 | `cascade_synapse` 0.228 | its step ladder peaks at 0.228; needs its own knobs (`cascade_levels`, `cascade_up/down`) |
| | `natural_gradient` | times out at 240 s: a cost/implementation defect |

**Cross-task patterns** (`comp patterns`, digits + copy_task + breast_cancer,
5 seeds, `substrate:digital` slice):

| move | digits | copy_task | breast_cancer | pooled | I² | verdict |
|---|---:|---:|---:|---:|---:|---|
| geometry=attention | +0.0444 | +0.0275 | +0.0158 | +0.0274 | 0.00 | **consistent** |
| plasticity=closed_form_ridge | +0.0250 | −0.0294 | +0.0123 | −0.0239 | 0.82 | **task-dependent** |
| update=adafactor | −0.7694 | −0.0524 | −0.5211 | −0.2149 | 1.00 | artifact (D6: the arm ran the control's lr) |

The attention row is the first finding that is not a coordinate: the same
direction, above its own noise, on three tasks in three domains. The ridge row
is its complement — the effect reverses between tasks, so a single-task
coordinate would have been wrong in one direction or the other. The adafactor
row is a defect the pooling exposed, not a result: re-run it after D6.

A task is **not pooled** when its control sits at the ceiling: `xor`'s control
reaches 1.0000 at its floor, so all six moves measure 0.0000 there. The report
says so in "Tasks not pooled" instead of biasing every move downward.

## Remaining work, in order

1. **`cascade_synapse` and `natural_gradient`** — the two update rules the
   sweep left broken. `cascade_synapse`: ladder `cascade_up`/`cascade_down`
   and `cascade_levels`, not only the step. `natural_gradient`: profile one
   cell; a 240 s timeout on digits is a cost defect or an unbounded loop.
2. **The rest of the ontology** — `comp health` covers one axis at a time; run
   `plasticity`, `credit`, `geometry`, `dynamics`, `substrate` on digits, then
   repeat on `copy_task`. The 73 primitives are the scope; two axes are done.
3. **Re-run the patterns after D6** — the adafactor row is an artifact; the
   attention and ridge rows must survive per-arm tuning before either is
   quoted. `comp campaign --config configs/lab/campaign_digital.json` then
   `comp patterns`.
4. **The claim path end to end.** Write one registration
   (`configs/lab/<task>_<ref>_<trt>.json`, see `registration.Registration`),
   then `comp claim --registration <path>`; a clean control plus 5 seeds is
   the whole cost. The attention row is the candidate: consistent on three
   tasks, so the claim is the interaction, not one task's coordinate.
5. **`delayed_cue` under the lab** (old R10). Workers are spawned and a death
   is a `crash` row, so the old 3-worker crash should be reproducible now.
6. **Crashes under load**: a 3-worker campaign recorded 4 `crash` rows with
   exit −9 on `breast_cancer`. SIGKILL at 3 workers × 2 threads on a 31 GB box
   is memory, not the law: `Pool` should charge the cell's measured peak and
   refuse a worker count that cannot fit, instead of dying.
7. **Dead lazy references** left in kept modules (all unreachable from the
   lab): `validation/preregistration.py:235` (`sec_pilot`),
   `schema/run_spec.py:251` + `schema/unified_config.py` (archived policy and
   loop), `kernel/search_space.py:1239,1314` (`sec_loop._params_for`),
   `execution/stage.py:29` (`policy.Policy`).
8. **The ledger decision**: `evidence/` is kept because the claim ledger reads
   it, but the lab writes no CEEC rows. Decide: a lab ledger writer, or
   archive `evidence/` too.

## Verified state at handoff

```
uv run pytest tests/unit/lab          # 72 passed, ~206 s
uv run comp preflight --task xor      # PREFLIGHT: READY
uv run comp health --axis update      # 15/17 healthy (digits)
uv run comp patterns                  # attention consistent, ridge task-dependent
uv run ruff check computronium/lab    # clean
uv run pyright computronium/lab       # 0 errors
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
- Do not copy one knob across primitives: a step size belongs to the rule that
  declares it. Seven of eighteen update rules read at chance under the
  control's value and 0.78–0.99 under their own.
- Do not call a primitive broken from one cell: its declared default is a
  claim. Ladder its own range (rung 2) before naming a defect.
