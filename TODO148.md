# TODO148 — complete the digital exercise

## Why

`TODO147.md` closed with 1,041 failure clusters = 720 expected, 300
resolved, 21 live legal. Reading and retrying those 21 clusters resolved
11 and exposed the odd-width positional-encoding defect. The exercise then
widened from the failure map to the whole system on the `digital`
substrate:

- **Tasks.** Every registered task must have a legal reference and compose
  at its own shape. All 35 pass; the time-major `delayed_cue` task needed
  a two-axis repair because its base reference was refused by every
  one-axis move.
- **Primitives.** Every active digital primitive must step its digital
  micro-case. All 64 do (63 non-substrate primitives plus `digital`
  itself); 2 plasticity rows are declared gaps and 9 substrate rows are
  outside the digital focus.
- **Experiment system.** The every-option catalogue, coverage gate,
  failure map and measurement batch must agree with legality. The exercise
  found: `delayed_cue` had no legal coverage entry, and `diffusion`
  combined with a time-major credit was legal in the registry while the
  cell path refused it after the composer set `sequence=True`.

The exercise fixed both defects and measured the new coverage:

- `reference_system` now repairs a refused task with a two-axis companion
  move, preferring the digital substrate. `delayed_cue` becomes a legal
  reference (`recurrent` + `eligibility_prop`) and contributes 33 legal
  every-option entries (all measured after the diffusion rule below).
- `diffusion_dynamics_sequence_credit` is a declared void rule: diffusion
  settles one batch and refuses a time-major credit's sequence geometry.
  The two `diffusion` delayed-cue error rows become expected illegal
  clusters.
- All 35 task references compose and run one L0 step; all 64 active
  digital primitives step their digital micro-case. The coverage gate
  passes at 1,627 legal measured pairs.

**Status: closed 2026-12-16.** Successor to `TODO147.md`.

## Done when

- [x] Every task has a legal reference and composes at its own shape;
      `delayed_cue` repairs to `recurrent` + `eligibility_prop` on the
      digital substrate. Locks:
      `test_every_task_has_a_legal_reference_system` and
      `test_the_time_major_task_repairs_geometry_and_credit`.
- [x] All 35 task reference cells run one L0 step at `batch_limit=2`
      without a failure (`logs/todo148_task_runtime_exercise.log`).
- [x] All 64 active digital primitives step their digital micro-case;
      2 declared gaps and 9 other substrate primitives are outside the
      digital exercise. Probe:
      `scripts/probes/todo148_digital_exercise.py`.
- [x] Diffusion refuses a time-major credit through the declared void
      rule `diffusion_dynamics_sequence_credit`, not only through the
      cell path's runtime check. Lock:
      `test_diffusion_refuses_a_time_major_credit.py`.
- [x] The `delayed_cue` every-option batch measures 66 ok rows, 68
      refused rows and the 2 diffusion illegal rows. Coverage gate PASS:
      1,627 legal measured, 0 tasks without legal coverage; 8 active
      digital primitives remain outside the one-axis catalogue.
- [x] Final failure map: 1,077 clusters = 756 expected, 311 resolved,
      10 live (illegal 3, instrument 2, numerical 2, timeout 3). Probe
      `scripts/probes/todo148_live_legal_census.py`; log
      `logs/todo148_live_legal_census.log`.
- [x] `ruff format`, `ruff check`, `pyright` on changed files and the
      focused locks are green.

## Design decisions (binding for this plan)

- **A task reference repairs two axes before it gives up.** The one-axis
  star keeps the base box for every ordinary task; a time-major task that
  refuses every one-axis move takes the first legal two-axis repair, with
  the non-substrate axes moved before the substrate and the base digital
  substrate preferred.
- **A time-major credit owns the time axis.** The registry already
  requires a recurrent geometry for a `requires_sequence` credit; it now
  also refuses diffusion beside that credit, because the composer turns
  the credit's declaration into `sequence=True` and diffusion cannot
  unroll a second time axis.
- **The every-option catalogue remains one-axis.** The 8 active digital
  primitives that need a companion repair are exercised by the digital
  exercise probe and named in the remaining work; this plan does not
  inflate the coverage gate with companion-repaired cells.
- **A width fit may pick an odd width.** The valid explicit widths are
  the geometry's own valid widths (the head count for attention and
  causal transformer); positional encoding supports every valid width.
- **Retry evidence must be current-code evidence.** A pre-fix signal-9
  row is not a lazy-dynamics defect when its current-code repeat measures
  ok; the row stays in history.
- **No new primitive, task family or knob sweep.** These are existing
  legal cells at their recorded schedules.

## Audit (2026-12-16 at `37152fa2`)

| # | surface | what the code did | evidence | consequence |
|---|---|---|---|---|
| 1 | task reference | `reference_system` returned the refused base when no one-axis move was legal | `measure/systems.py:123-160`; `delayed_cue-explore-20261212T222100` has 3 ok search rows | `delayed_cue` had 0 legal coverage entries and 1 refused reference row |
| 2 | primitive × task legality | registry allowed `diffusion` beside a time-major credit; the composer set `sequence=True` | `delayed_cue-explore-20261216T194341`: 136 rows = 66 ok, 68 refused, 2 error (`diffusion dynamics settle one batch; a time-major geometry`) | the legality code and cell path disagreed |
| 3 | digital primitive exercise | 64 active digital primitives stepped their micro-case; 8 need a companion repair | `scripts/probes/todo148_digital_exercise.py`: active 64, declared_gap 2, other_substrate 9, stepped 64 | the one-axis catalogue cannot see the 8, but their laws run |
| 4 | task exercise | 35/35 references law-composed and 35/35 L0 cells ran | probe + `logs/todo148_task_runtime_exercise.log` | no task-level defect remains |

## Items

| # | item | evidence | resolution |
|---|---|---|---|
| 1 | live legal census | 21 live legal clusters after TODO147 | retry stale instrument cells first; `todo148_live_legal_census.py` |
| 2 | loop-pass retries | six coverage-pair repeat kills at old code `76270d43` | `char_ngram` 4 ok, `circles` 8 ok, `spiral` 6 ok; six clusters resolved |
| 3 | memristor lazy retry | seed 1 signal-9 kill under `ef24deb2` | seed 1 ok at 166.9 s, 1.7 GB peak RSS; cluster resolved |
| 4 | odd-width positional encoding | `_sinusoidal_pe` assigns ceil(d/2) cos columns to floor(d/2) slots | split sin/cos columns; lock `test_an_odd_width_builds_a_positional_encoding`; retry `b58d13c6c1` and `fb46186dc7` ok |
| 5 | task reference repair | time-major `delayed_cue` refuses every one-axis move | two-axis repair; lock `test_a_reference_system_is_legal.py`; `delayed_cue` joins coverage |
| 6 | diffusion sequence legality | diffusion + time-major credit ran as 2 illegal errors | void rule `diffusion_dynamics_sequence_credit`; lock `test_diffusion_refuses_a_time_major_credit.py`; batch now refuses |
| 7 | digital exercise | 35 task references compose and run; 64 digital primitives step | `scripts/probes/todo148_digital_exercise.py`; logs `todo148_digital_exercise.log`, `todo148_task_runtime_exercise.log` |
| 8 | final map and coverage | 1,077 clusters = 756 expected, 311 resolved, 10 live; gate PASS at 1,627 legal measured | live causes illegal 3, instrument 2, numerical 2, timeout 3; 8 digital primitives remain outside one-axis catalogue |

## Non-goals (closed — do not re-litigate)

- No legality reconciliation for the three `pc_alm` parameter boxes:
  they remain `TODO128` R3's.
- No retry of the 600 s timeouts (`d54bbfff3e`, `mnist` and
  `split_mnist` ternary causal-transformer).
- No numerical fix for `lazy` + `temporal_trace` / `forward_tangent`
  (`23facc1770`, `9d0b193a98`).
- No expansion of the every-option catalogue to companion-repaired cells
  in this plan: the 8 digital primitives sit outside the gate and are
  named as remaining work.
- No deletion of old failure rows; no new primitive, task family or knob.
- No new "superseded" failure state in this plan.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-16 | read + retry instrument cells | Six loop-pass coverage-pair clusters retried under the current code: `char_ngram-explore-20261216T184308` 4 ok, `circles-explore-20261216T184328` 8 ok, `spiral-explore-20261216T184328` 6 ok. Memristor lazy seed 1 ok at 166.9 s (1.7 GB peak RSS) in `memristor_simulation-retry-seed1-20261216T185000`. Map: 21 -> 14 live, resolved 300 -> 307. |
| 2026-12-16 | odd-width PE fix | `computronium/ontology/geometry.py`: `_sinusoidal_pe` slices the cosine exponent table to `d_model // 2`. Lock `test_an_odd_width_builds_a_positional_encoding` passes. Retry `digits-explore-20261216T185504`: reference, `b58d13c6c1` (29 wide, 11 layers, 113,042 params) and `fb46186dc7` (55 wide, 1 layer, 37,950 params) all ok. Map: 14 -> 10 live, resolved 307 -> 311. |
| 2026-12-16 | task reference repair | `8e7ba7e0`: `reference_system` searches a digital-first two-axis repair; `delayed_cue` repairs to `recurrent` + `eligibility_prop`. Lock `test_a_reference_system_is_legal.py` 2 passed; all 35 references legal; all 35 compose; all 35 L0 reference cells ok (`logs/todo148_task_runtime_exercise.log`). |
| 2026-12-16 | delayed_cue every-option + diffusion rule | `37152fa2`: `diffusion_dynamics_sequence_credit` void rule; lock `test_diffusion_refuses_a_time_major_credit.py` 2 passed. Batch `delayed_cue-explore-20261216T194341`: 136 rows = 66 ok, 68 refused, 2 error (diffusion, now expected illegal). Post-rule coverage: gate PASS, 1,627 legal measured, 0 tasks without legal coverage. |
| 2026-12-16 | digital exercise | Probe `scripts/probes/todo148_digital_exercise.py` reads: tasks composed 35; primitives active 64, declared_gap 2, other_substrate 9, stepped 64; coverage gate True, legal 1,627, missing tasks 0, missing digital primitives 8. Missing digits systems exercised under current code in `digits-explore-20261216T194419` (7 ok; old `pc_alm` credit box refused by `pc_alm_credit_dynamics`); three time-major credits measured in the delayed batch. |
| 2026-12-16 | final census | Probe reads 1,077 clusters = 756 expected, 311 resolved, 10 live; live causes illegal 3, instrument 2, numerical 2, timeout 3; log `logs/todo148_live_legal_census.log`. Focused locks 39 passed; `ruff format`, `ruff check`, `pyright` clean on changed files. |

## Remaining work

None for TODO148: the task references, active digital primitives and
coverage path are exercised, and the two defects the exercise found are
fixed with locks. The next round reads first:

- 10 live legal failure clusters: 3 `illegal` `digits` `pc_alm` boxes
  (`TODO128` R3's), 2 `numerical` `digits` `lazy` cells, 3 `timeout`
  clusters (`d54bbfff3e` plus `mnist` / `split_mnist` ternary
  causal-transformer), and 2 old `instrument` kills superseded by the
  numerical/timeout repeats.
- 8 active digital primitives outside the one-axis catalogue:
  `credit=pc_alm`, `credit=surrogate`, `credit=thermodynamic_contrast`,
  `dynamics=diffusion`, `dynamics=error_predictive_coding`,
  `dynamics=pc_alm`, `dynamics=predictive_settling`,
  `dynamics=spike_integration`. Their laws step in the digital exercise
  and they have task-level ok rows, but the coverage gate cannot see
  them; a later round either adds companion-repaired entries or an
  exercise gate.
