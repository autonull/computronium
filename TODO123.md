# TODO123 — The discovery campaign: one astonishing claim in eight hours
**Opened 2026-12-06.** A campaign plan, not a science claim. The plan
is the draft; the first session's turn is the report, and the experiment
runs in the background until it is stopped by hand.
## The report first (this session's first turn)
The report is the deliverable, so it comes first: generate it, review it,
and iterate on the reporting procedure. The experiment runs in the
background; stop it by hand when the report has what it needs.
0. Read `docs/pilot/todo123/HANDOFF.md` — the fresh session's state, the
   methodology correction, the defects and the first turns.
1. `uv run python scripts/probes/todo123_report.py` — it reads the live
   store, or the last `results/todo123/report.json` when a running chunk
   holds the store's write lock; the footer names the snapshot.
2. Review `results/todo123/report.html` (published copy:
   `docs/pilot/todo123/report.html`) and `RESULTS.md`: the three hero
   numbers (the claim, the coordinate at its confirmation, the frontier), the
   five claims, the figures, the ledger (B-000014), the defects, and
   "what next".
3. Iterate on the procedure: the sections, the figures, the numbers, the
   language. Each iteration changes `todo123_report.py` only; every number
   is read from an artifact, never typed into the report.
4. The experiment: the `run8h2` supervisor is running (40-minute chunks,
   3 workers); stop it by hand (`kill <supervisor>`) when ready. The
   checkpoint keeps the cycles; the store keeps the records.
5. After the stop: re-run the generator on the released store, copy the
   report to `docs/pilot/todo123/`, and record the iteration.

## Progress (2026-12-07, the north-star turn)
**The north star** (`AGENTS.experimenting.md` §Stance): a failure is a defect
or a hyperparameter, never a verdict, until the box is clean and the design
could have seen the margin. A clean-box, adequately-powered null is a result
(`negative`), and the report names it.

| # | the change | the lock |
|---|---|---|
| 1 | `PairedComparison.mde` + `minimum_detectable_effect` — the power gate, read from the verdict's own interval (`validation/preregistration.py`) | `test_the_mde_is_the_interval_it_reads` |
| 2 | `floor_for(task_id)` — effects quoted above the task's own floor, one source (`primary_pass_bar`) | `test_the_floor_is_the_chance_rate` |
| 3 | `claim_fidelity(..., epochs=)` — the defect probe's box (L0/3, L1/1) and `--epochs` (`sec_claims.py`) | `test_the_epochs_override_holds_the_path_and_moves_the_epochs` |
| 4 | `coverage_schedule` — the atlas ranks the tasks; breadth is the policy, not a tuple (`registry/schedule.py`) | `test_an_untouched_task_leads_the_schedule` |
| 5 | `todo123_surface.py` — the zero-compute surface (`results/todo123/surface.json`) | exploratory; it decides nothing |

Measured this turn: the loop's 880 cells are **226 distinct boxes over 29
master seeds**, so no two boxes share a seed and no cell-level paired contrast
exists. The surface is unpaired (Welch); most axis values have n<3, so it names
rows to pre-register, not rows to report.
Power from the claims' own intervals at 5 seeds: MDE **0.033**
(`random_projections`, margin 0.010), **0.087** (`local_contrastive`),
**0.111** (`thermodynamic_contrast`): the design resolves 3–11 pp against a
1 pp margin, so a null today is unattributed, not negative.

## The launch path (2026-12-07, the systemic fix)
The campaign's seven defects were all startup and lifecycle, not science. They
lived in a probe with no end-to-end test, so every session rediscovered them.

| # | the defect | the fix | the lock |
|---|---|---|---|
| L1 | an orphan chunk held the store lock after its supervisor died | `run_campaign` owns its child: deadline, signal and exit all kill it | `test_a_hung_chunk_is_killed_and_does_not_survive` |
| L2 | a second supervisor started over a live one | `CampaignLock`: one owner by pid; a stale pid is taken over | `test_a_second_owner_is_refused` |
| L3 | a new campaign preflighted its own store away | an absent store checks its parent, only an existing one is read back | `--preflight` |
| L4 | the chunk log defaulted to an archived run's path | the log lives beside the state | `test_a_campaign_keeps_its_tasks_and_its_log` |
| L5 | the schedule re-resolved per chunk, so a resume could drift | the schedule is part of the state | same |
| L6 | a chunk built its command from an empty state → "no tasks" in 6 s | the builder takes the campaign's schedule | same |
| L7 | a chunk killed at its deadline re-hung the same cycle forever | a timeout counts, and its in-progress cycle is salvaged | `test_a_deadline_kill_skips_the_poisoned_cycle` |

The supervisor is now `experiment/registry/campaign.py` (state, lock, child,
budget); the probe is only the campaign's decisions (loop command, schedule,
preflight). Nine locks run a whole campaign in a fraction of a second with a
fake chunk.

## What the hour's raw data says (2026-12-07, 144 cells)

| outcome | cells | share |
|---|---|---|
| **timeout before the first epoch** | **79** | **55%** |
| unknown | 27 | 19% |
| divergence (below the bar) | 23 | 16% |
| runtime error | 13 | 9% |
| numerical | 2 | 1% |

Only 36 cells ever completed an epoch. Of those, 27 cleared a bar. The hour
measured the clock, not the algorithms: `tile` 8/8 and `conv` 4/4 timed out,
`local_adam` 24/28, `pepita` 22/28, while `graph` 0/18 and `routing` 0/4 never
did. The step-size hypothesis is dead: finished cells have median step
1.1×10⁻³.

Real findings that survive: `thermodynamic_contrast + ortho_adam/recurrent`
**0.972** on split-MNIST, 13,122 params, 99.1 s, no gradient credit — n=1,
unreplicated. Divergence is specific, not random: `forward_tangent + lion`
(2 cells, 1.6×10¹⁰) and `score_function + schedule_free` (2 cells, 2×10³).

## The defects of the 2026-12-07 turn

Fixed: the objectives registry was unseeded, so `objective_metric` reported
**every** objective unknown (`available: []`) — the root cause of the H4
traceback (D11); an unmeasured hypothesis is recorded as `unmeasured`, not a
traceback; the report reads the task's own primary metric and names its ruler
(`pendulum_state` 0.000 was a `val_loss` task with 0.431 against a 1.331 bar);
`gpu_memory_fraction` is clamped to one worker's share (3 × 0.4 → OOM); the
campaign supervisor is a tested library (nine locks, `campaign.py`).
Open: the reserved reference arm (0 contrasts from 27 PASS cells); a fixed seed
set per box (226 boxes over 29 master seeds); the promotion bridge
(`claim_candidates` reads ladder maps only); the CEEC export's package ledger;
the calibration report's interval outcomes; `one_hot` LongTensor (9 cells); the
checkpoint registry's closed connection; `delayed_cue` and the 3-worker crash.


Open defects: the promotion bridge (`claim_candidates` must read promoted loop
rows); a fixed seed set per box (paired cells); the CEEC export's package
ledger; the calibration report's interval outcomes; the `delayed_cue` and
3-worker crashes.
Running now: the breadth loop on the atlas's 10 thinnest tasks
(`results/todo123/breadth/`, PID 2868735, 4 h, 12 cycles, 3 workers).

## Goal
Use the engine, the search, and the ledger at their limit for one
overnight campaign: **digital only**, 8 h, 2–4 threads, and a report a
non-specialist can read. The target is one research-motivating result —
a claim that a digital, non-backprop component *replaces* a standard
component (gradient, Adam, attention) on a cheap task and transfers to
a second one — or a negative that falsifies a popular assumption. A
campaign that finds only coordinates still reports the frontier: the
report's value is what survived, not what was hoped.
## What the system can already do (the evidence)
| fact | amount | source |
|---|---|---|
| the map | **3,790 measurements / 99 pairs**, 28 named gaps, 12 holes, 6 untouched tasks | `comp coverage report --corpus`, 42 s |
| the breadth gate | **PASS**: 17 credits, 960 assessed | `comp gate breadth`, 56 s |
| the claims | **5 recorded** (1 claim, 2 marginals, 2 unpriced); 10 cells, **67.5–134.6 s** each | `results/sec_claims/claims.json` |
| the audit | **GREEN**: 5 claims replay their verdicts; arms swapped replay `coordinate` | `comp audit`, 8 s |
| the fast suite | **2,198 passed, 80 skipped, 63.6 s** | `scripts/run_fast_gates.sh` |
| the loop | 8 h default; explore/exploit 0.5 h each; 30/15 sweep steps; 2 seeds; `smart-survey` L0→L1→L2 | `comp loop --help` |
| CEEC | **13 beliefs, 5 goals, 9 decisions, 28 evidence, 10 calibration**; audit clean | `ceec audit` |
| the tasks | 34; language `char_ngram` (medium), `tiny_shakespeare` (expensive); memory `copy_task`, `delayed_cue` (cheap) | `comp coverage tasks` |
| the digital axes | 20 credit, 12 geometry, 8 dynamics, 8 plasticity, 19 update | `computronium/primitives/registry.py` |
## The thesis: what counts as astonishing
An astonishing result is a **replacement**, not a difference. It clears
five gates in this order; a row that fails any gate is a coordinate or a
negative, and both belong in the report.
| # | gate | the threshold | the falsifier |
|---|---|---|---|
| A1 | **the effect** | the paired CI clears the pre-registered margin by more than one standard error | `claim_verdict`; a marginal is marked |
| A2 | **the replay** | `comp audit` replays the claim at its registration's box | the audit's T1 |
| A3 | **the transfer** | the same direction on a second task or family | a second pre-registered claim |
| A4 | **the replacement** | the alternative matches the reference within the margin (not just beats a straw man) | the paired arm |
| A5 | **the mechanism** | the primitive's own law/test explains the effect | the primitive's contract |
The reference is the base box's component: gradient for credit, Adam
for update, instantaneous for dynamics, null for plasticity, feedforward
for geometry. The astonishing claim is A1+A2+A3+A4+A5 on a box whose
reference is the LLM-relevant standard.
## The five hypothesis families (the digital, LLM-relevant frontier)
| # | component | the digital alternative | the reference | the cheap task | the LLM link |
|---|---|---|---|---|---|
| H1 | credit | `target_inversion`, `local_contrastive`, `forward_tangent`, `pepita`, `rtrl_reference`, `unbiased_rtrl` | gradient | `char_ngram`, `copy_task`, `digits` | backprop-free training |
| H2 | update | `muon`, `lion`, `schedule_free`, `ortho_adam`, `natural_gradient`, `quantized_adam` | adam | `char_ngram`, `digits` | optimizer-free training |
| H3 | plasticity | `fast_weights`, `temporal_psi`, `closed_form_ridge` | null | `copy_task` | in-context adaptation |
| H4 | dynamics | `predictive_settling`, `error_predictive_pc`, `pc_alm`, `energy_minimization` | instantaneous | `delayed_cue`, `copy_task` | attention-free state |
| H5 | geometry | `attention`, `routing`, `recurrent` | feedforward | `char_ngram` | the transformer shape |
The search chooses the rows; the plan does not pre-commit a winner. A
family that yields no tuned row is a coordinate and is reported.
## The campaign (W0–W5)
| # | wave | the command | the cells | the price | the stop |
|---|---|---|---|---|---|
| W0 | **setup** | `comp plan status`; `comp audit`; `comp coverage report --corpus`; `ceec audit`; the loop and CEEC probes with `--dry-run` | 0 | 10 min | every check green; the dry run prints the tasks and the budget |
| W1 | **search** | `uv run python scripts/probes/todo123_loop.py --hours 4 --workers 3 --profile smart-survey --tasks xor,iris,digits,copy_task,delayed_cue,char_ngram --use-icu-guided --store results/todo123/loop.duckdb --state-dir results/todo123/state` | ~4,000 | 4 h | 4 h or 4,000 cells |
| W2 | **frontier** | the probe extracts each row's box to `results/todo123/boxes/<row>.json`; `comp verify` on the top 8; `comp ladder --box <row>.json --device cpu` on the top 5 | ~200 | 1.5 h | 5 ladders, each L0→L1 |
| W3 | **claims** | copy the old artifact to `results/sec_claims/claims_before_todo123.json`; `uv run python -m computronium.experiment.sec_claims --register --fidelity L1 --only …` ×5 (P2), then `--run --out results/sec_claims/claims.json`; `comp audit` | 50 | 1.5 h | 5 claims; the audit GREEN |
| W4 | **ledger** | `uv run python scripts/probes/todo123_ceec.py --claims results/todo123/claims.json --store experiments/sec_claims.duckdb`; `ceec propose --limit 16`; `ceec decide --rationale …`; `ceec audit`; `ceec calibration-report` | 0 | 0.5 h | `ceec audit` clean; one round closed |
| W5 | **report** | `comp report --store experiments/sec_claims.duckdb --format html --output results/todo123/report.html`; `comp pareto --store experiments/sec_claims.duckdb --output results/todo123/pareto.csv`; `comp stats`; write `results/todo123/RESULTS.md` | 0 | 0.5 h | the report and the one-page summary |
The 8 h is W1–W5; W0 is the session's first turn, not the overnight.
The loop runs unattended; the session writes the claims and the report
from the loop's store and the SEC map.
## The search: the loop at its limit
- **Profile**: `smart-survey` (L0 screen → L1 confirm → L2 deepen, early
  stopping), not `production-map`: the campaign needs the multi-fidelity
  promotion, not a broad sweep at one fidelity.
- **Tasks**: the default `DEFAULT_TASK_SCHEDULE` has no language task
  (`registry/loop.py:90`). The probe passes `task_schedule=(…, "char_ngram")`;
  the CLI does not gain a `--tasks` option. The probe prints the tasks
  and the cell budget before it spends a cell.
- **The sweep**: 8 cycles × (30 explore + 15 exploit) × 8 tasks × 2 seeds
  is the loop's own budget; the probe stops on the 4 h deadline or the
  cell ceiling, whichever first.
- **The guidance**: `--use-icu-guided` ingests the measurements into the
  I(C,U) model; `--profile smart-survey` enables the model-based policy.
  The search's own report is `results/todo123/state/report.md`.
- **The frontier**: the top rows are the ones the loop's promotion kept
  (Pareto, not `best_acc`); the atlas's 12 holes are the map's frontier;
  the campaign closes at most 3, and the report names the 9 it leaves.
## The claims: five pre-registrations, one audit
The claim path is the map's tuned rows: the loop's search narrows them;
`comp ladder` prices them; the claim path pre-registers the one box and
the margin **before the first seed**. Its budget is `CLAIM_LIMIT = 5`
(`sec_claims.py:75`): the campaign fills the gate exactly and does not
raise it. A sixth result is a coordinate, not a claim.
- **The box**: L1, 3 epochs, 2 seeds, the digital axes; the registration
  carries the box (`claim_box`), so the replay cannot re-box the claim.
- **The price**: the measured L0 claim is 67.5–134.6 s; an L1 claim is
  ~3–7 min (3 epochs, 2 seeds). Five claims at 3 workers fit in 1.5 h.
- **The sink**: `--run` writes the cells' records to
  `experiments/sec_claims.duckdb`; every cell names its `record_id`.
- **The audit**: `comp audit` replays the 5 claims; a claim that replays
  a coordinate is not reported as a claim.
`--fidelity` is a prerequisite (P2): `base_schedule` hardcodes L0
(`sec_pilot.py:520`), so a claim without it is an L0 claim. The L2
`claim` profile (10 seeds, 20 epochs, 24 h) is **out of scope**.
## The ledger: CEEC at its limit
The CEEC ledger is the belief layer; the campaign's five claims are its
evidence. The promotion path is the claim's store: the SEC claim sink
writes the cells; `export_claims_to_ceec` turns the claim-eligible
records into evidence and pre-registered experiments.
- **The export**: `scripts/probes/todo123_ceec.py` calls
  `export_claims_to_ceec` (the function the acceptance test uses) on
  `experiments/sec_claims.duckdb`. The production caller is still absent
  (TODO122 L2); the probe is the campaign's path, and a refusal is a box
  statement — an ineligible registration, not a mechanism verdict.
- **The round**: `ceec propose --limit 16` proposes from the exported
  evidence; `ceec decide --rationale …` records the decision;
  `ceec close-round` closes it; `ceec audit` proves the ledger clean;
  `ceec calibration-report` shows the calibration.
- **The revocation**: if a claim fails A2–A4, the belief is revoked and
  its evidence stays; the report names the revocation. The ledger's
  first campaign revocation is the demonstration that a gate is not a
  one-way promotion.
- **The limit**: 5 claims → ≤5 beliefs + the round's decisions; the
  ledger's counts move from 13/5/9 to ≤18/5+/9+, and the report shows
  the before/after.
## The report: one page, one claim
`results/todo123/RESULTS.md` is the easy-to-understand artifact; the
HTML is the evidence. Sections, in this order:
1. **The one result** (3 sentences): what was tried, the effect and its
   CI, the box and the n, and whether it replayed. No adjective without
   a number.
2. **The five claims** table: component, alternative, reference, task,
   effect, CI, verdict, replay. The marginals and coordinates are in the
   table, not below it.
3. **What did not survive**: the coordinates, the negatives, and the
   named reason (the box, the seeds, the axes).
4. **The frontier**: the loop's cells and cycles, the tasks and axes
   covered, the Pareto rows, the holes closed and left.
5. **The ledger**: the 5 pre-registrations, the audit's replay, the CEEC
   round (proposals, decisions, gates, calibration), the revocation.
6. **What next**: the first follow-up experiment (the L2 claim, the
   `tiny_shakespeare` run, or the next family) and its price.
**The rule**: every number carries its ruler, its box and its n; no
"best" without its reference; a negative is a result, not a failure.
`comp report --format html` supplies the detailed figures; `comp pareto`
and `comp stats` supply the frontier's tables; `RESULTS.md` is written by
the session, not generated.
## The budget: eight hours, three threads, cells not walltime
- **Threads**: 3 workers × 3 CPU threads; `--max-workers 3`,
  `--cpu-threads 3`, `--queue-max-concurrent 3`, `--queue-max-cpus 9`,
  `--gpu-memory-fraction 0.4` — the digital substrate does not forbid
  CUDA, and the host keeps its share of the GPU.
- **Cells, not walltime**: the host will be busy, so a cell can be 2–5×
  its quiet price. The plan budgets **4,000–8,000 cells** for W1 and
  **50 cells** for W3; the 8 h deadline is the only wall clock, and the
  measured cell count is the report's cost. No per-cell walltime gate;
  the watchdog ceiling stays for a hung cell.
- **The claim price is measured, not forecast**: 67.5–134.6 s at L0; the
  pilot's L1 claims are **149.3–301.1 s**. A report that quotes the
  pilot's 6 s is a defect (TODO122 E5).
- **The stop**: 8 h, or the cell ceiling, or a red audit. A red audit
  stops the claims, not the report: the negative is the result.
## The prerequisites (P1–P3, the session's first turn)
| # | the prerequisite | why it is needed | the lock |
|---|---|---|---|
| P1 | the loop probe `scripts/probes/todo123_loop.py` (`--tasks`, `--dry-run`, `--stores`) | `DEFAULT_TASK_SCHEDULE` has no language task | the dry run prints the tasks and the cell budget |
| P2 | `sec_claims --fidelity {L0,L1}` sets the schedule before `register_claim` and `run_claim` | `base_schedule` hardcodes L0 | an L1 registration replays at L1 in `comp audit` |
| P3 | the CEEC probe `scripts/probes/todo123_ceec.py` calling `export_claims_to_ceec` | the promotion has no production caller | the export returns an id, or names the refusal |
Each is a small file or a one-line option, not a command. The probes
follow the repo's probe convention: measured numbers in the docstring,
a dry run, and the command in the plan.
## The pilot (2026-12-06): the feedback
The pilot ran the plan at ~40 minutes, not eight hours: the loop 3 cycles
(80 records, 16 L1, 0 L2), five L1 claims, the audit, the ledger, the
report. The eight-hour run and the L2 claim are the next session's turn.
| # | the result | the measurement | what it says about the plan |
|---|---|---|---|
| P1 | **the claim that survived** | `random_projections` at L1: **+0.6656 [+0.6316, +0.6961]** p=0.0075, 149.3 s, 10 cells | a tuned digital credit knob clears the 1 pp margin by 66 points; it is a claim, not a component replacement |
| P2 | **the low cell at its confirmation: a coordinate, and a defect probe** | `local_contrastive`: L0 **+0.1990 [+0.1157, +0.2958]** claim → L1 **+0.0578 [+0.0036, +0.1124]** coordinate, pre-registered at L1 | the L1 confirmation is a coordinate result, not a refused claim; the drop is a low cell, so the next test is the same primitive at L0 with three epochs, then the L1 path at one epoch — a defect probe, not an algorithm verdict |
| P3 | **the search frontier** | `target_inversion + role_split` on digits at L1: **0.850** vs `gradient + euclidean` **0.739**, 49,642 vs 49,865 params, 0.77 s | a backprop-free cell leads the gradient on the same task by 11.1 points; it is a coordinate, and the L2 claim is the next row |
| P4 | **the ledger** | audit **GREEN**, 5 recorded claims replay; CEEC 13/5/9/110/28/10; 8/10 interval calibrations supported | the ledger replays, and the belief gate refuses the L1 claims: it needs L2 |
| P5 | **the defects** | no `char_ngram` baseline; the checkpoint registry reads `record.task`; cycle 3 stops the loop; the CEEC export writes the package ledger; the calibration report reads a point Brier; the L1 claim box declared `n_seeds=2` instead of 1; the claim's cells stay PENDING after a claim | seven findings; fixed in this pilot: the L1 box, the achieved-seed export, the gate stamp (X13), the checkpoint registry (X14), the char_ngram baseline (X15); open: the cycle 3 crash, the CEEC package path (partly), the calibration report |
| P6 | **the belief-grade claim** | `random_projections` at L2: **+0.6629 [+0.6247, +0.6939]** p=0.0076, 441.3 s, 10 cells | the claim survives its L2 confirmation; the knob's effect is not a screen artifact |
| P7 | **the export refused, then promoted** | the first export: no claim-eligible record; the cells' gate verdict PENDING (X13). After the gate stamp: **B-000014**, 10 evidence rows, the ledger at 14 beliefs / 38 evidence / 26 artifacts | the claim's gate stamp and the achieved-seed export promote the belief; the claim is now in the ledger |
The plan's prices change with the measurement: an L1 claim is **149–301 s**
(the pilot's three: 149.3, 234.3, 301.1 s; the two no-power rows: 0 s), not
the estimated 200–400 s; the pilot's five claims were **~11 min** at three
threads. The eight-hour budget stands; the pilot spent ~40 min of it.
The pilot's own lessons: a screen is not a claim; the confirmation is the
first row; the search frontier needs its own L2 claim before it is a finding.
**The next session's first turn**: the defect probe for the L1 drop (the
same primitive at L0 with three epochs; the L1 path at one epoch), then the
frontier's L2 claim, then the loop resumed from cycle 3, and the remaining
fixes. A claim is called `refused` only at a stale box or an ineligible
registration, never for a low cell; a low cell is a defect probe first.
## The run contract: what "X hours" means
A run is a **persisted budget**, not one invocation. The supervisor
(`scripts/probes/todo123_campaign.py`) runs the loop in chunks, sums the
completed chunks against the requested hours, and resumes the loop's
checkpoint after a restart. The preflight refuses an unsolid run.
| # | the guarantee | the mechanism | the lock |
|---|---|---|---|
| R1 | **8 h means 8 h of completed chunks** | `CampaignState.record` sums each completed chunk; the budget is the completed chunks, not the session | `test_the_budget_is_the_completed_chunks` |
| R2 | **a restart resumes, not restarts** | the supervisor's state file and the loop's `checkpoint.json`; the next chunk continues the next cycle | `test_the_state_round_trips` |
| R3 | **a short failed chunk is a defect, not budget** | no spend, a failure; three in a row stop the campaign | `test_a_short_failed_chunk_is_a_defect_not_budget` |
| R4 | **a chunk is the loop probe at its deadline** | `_chunk_command`: `--hours chunk/3600 --cycles 0 --state-dir ...` | `test_the_chunk_command_is_the_loop_probe` |
| R5 | **an unsolid run is refused before a cycle** | the preflight: the store, the state, the audit GREEN, CUDA, the disk; the missing baselines are warnings | `--preflight` (measured READY; `breast_cancer`, `wine` warned) |
| R6 | **a poisoned cycle is skipped, not retried forever** | a short failure marks the checkpoint's in-progress cycle `skipped` and starts the next; the skip is a finding | `test_a_short_failure_skips_the_poisoned_cycle` |
The measured preflight: **READY**, the store `results/todo123/loop.duckdb`,
the state `results/todo123/run8h/state`, the 8 h budget in 40-min chunks.
The first supervisor run measured cycle 0 at 321.5 s, then cycle 1's
3-worker resume died in 30 s three times; the guard stopped it, and the
poisoned cycle is archived in `run8h`. The fresh campaign (`run8h2`) starts
clean at 3 workers; a poisoned cycle is skipped, and the skip is a finding.
**The operating rules** (`docs/pilot/todo123/RUNBOOK.md`): launch in the
background (a call is capped at 600 s); relaunch the same command after a
restart; never delete the state; `delayed_cue` is excluded because it
stopped cycle 3; a missing baseline is a finding, not a stop.
## The risks (each with its falsifier)
| risk | the evidence | the fix | the falsifier |
|---|---|---|---|
| the host is busy | the cell walltime varies | the cell budget, not the walltime | the measured cell count in the report |
| the L0 box is noisy | the marginals in the 5 claims | the L1 claim; the pre-registered margin | the audit's replay |
| the claim limit is 5 | `CLAIM_LIMIT` | fill it; a sixth is a coordinate | the 5 claims |
| the loop's schedule has no language task | `DEFAULT_TASK_SCHEDULE` | P1 | the probe prints the tasks |
| the CEEC export refuses | the record's gate/maturity | the refusal is a finding; the L2 follow-up | the export's id or refusal |
| `tiny_shakespeare`/L2 is too costly | the `claim` profile is 24 h | out of scope | the report's fidelity column |
## The handoff: the first session's first turn
| # | the handoff | the detail |
|---|---|---|
| H1 | **Repo state** | `main` at the TODO123 plan commit; TODO122 rev. 7; the audit GREEN; 5 recorded claims |
| H2 | **Read first** | `TODO123.md`, `TODO122.md`, `AGENTS.experimenting.md`, `AGENTS.md`; the loop's `report.md`; `results/sec_claims/claims.json`; `ceec audit` |
| H3 | **Run first** | `comp plan status`; `comp audit`; `comp coverage report --corpus`; `ceec audit`; the probes' `--dry-run` |
| H4 | **The first turn** | P1–P3; the dry run is green; the 8 h W1–W5 starts after it |
| H5 | **Acceptance** | 8 h; the loop's report; 5 claims; `comp audit` GREEN; `ceec audit` clean; `RESULTS.md` + `report.html` |
| H6 | **Do not start with** | the 8 h run before the dry run; the `claim` profile (24 h); `tiny_shakespeare`; a re-baseline; a sixth claim |
## Do not
- Do not run the overnight before the dry run: an unchecked 8 h run is
  a budget leak, not a campaign.
- Do not use the `claim` profile (L2, 10 seeds, 24 h) or
  `tiny_shakespeare` in the 8 h; the L1 claim is this campaign's ceiling.
- Do not raise `CLAIM_LIMIT` to fit more results: 5 is the gate, and a
  sixth result is a coordinate.
- Do not report a claim that replays a coordinate, or hide a marginal:
  the negative is the report's value.
- Do not add a command: the loop, the claim path, the audit and the two
  probes are the surface.
- Do not re-baseline a price, a gate or the atlas to make the report
  green; the report quotes the measured number.
## Read
`docs/pilot/todo123/HANDOFF.md` (the fresh session's state and first
turns), `TODO122.md` (the loop, the claims, the audit, the ledger review),
`AGENTS.experimenting.md` (the SEC loop, the SEC loop's economy),
`AGENTS.md` (the coding and probe rules), `computronium/experiment/registry/loop.py`
(the loop's phases), `computronium/experiment/surface/_cli/_profiles.py`
(the profiles), `computronium/experiment/sec_claims.py` (the claim path),
`packages/ceec-core` (the ledger), `comp coverage report --corpus` (the
map), `ceec audit` (the ledger's state).
