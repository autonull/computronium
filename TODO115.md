# TODO115 — Experiment Protocol Hardening & Next Claim (Post-TODO114)

## Context

TODO114 produced one clear scientific result and six operational lessons.

**Result:** the learned-inverse target-prop box at `feedback_lr=0.5` was
**inferior** to the default 0.05 at L2/50 epochs on MNIST
(0.741 vs 0.846 mean; mean diff −0.1052, dz −0.9566, p 0.046).
The H2 20-step lead (0.145 vs 0.108) **reversed** at full training.
H3 returned `coordinate`; H4 Hyperband is deferred because no rung-3 claim
cleared.

**Lessons**

1. **Short-horizon leads invert.** A 20-step viability screen selected the
   wrong knob. A full claim needs a cheaper *directional* check first.
2. **Single seeds mislead.** Control seed spread was 0.753–0.899. A one-seed
   ladder is not a ladder.
3. **Pilot prices are accurate.** The 1-epoch smoke was 214 s; the 50-epoch
   batch was 10,200 s. Price the watchdog from the pilot.
4. **Long runs are silent.** No per-cell progress or heartbeat: three hours
   passed with one end-of-run line.
5. **Gating saves budget.** H4 refused to start without a rung-3 claim, so the
   500 GPU-hour Hyperband budget was not spent on an empty population.
6. **Dry-runs miss runtime defects.** The dropped `substrate` axis and the
   self-comparing box check survived dry-runs; only a real smoke exposed them.

## Goal

Make the next claim cheap to falsify and expensive to get wrong, and turn the
six lessons into executable rules and tested infrastructure. A coordinate is a
result, never a retry.

## Work Blocks

### P0 — Codify the rules in `AGENTS.experimenting.md` — DONE 2026-12-02

Added **“Claim hardening (binding amendment 2026-12-02, TODO115)”** and two
general rules to the experiment loop:

- **Exploration and confirmation are two loops**: adaptive exploration may be
  unequal; a claim is fixed-effort, pre-registered, and runs on data the
  exploration did not use.
- **A claim needs two records**: the defect probe cleared its named test and
  the arm has a tuning record at its best declared box.

Also added: direction before the claim, five seeds and spread, a smoke is a
real cell, and one heartbeat per cell. The existing loop already carries
fixed-n/no-peeking, watchdog pricing, a registration committed before the
first seed, and one rung per plan; this plan does not copy them as a second
table.

Remaining enforcement:

- **P1** tests the reusable batch runner.
- **P2** implements the per-cell record and heartbeat.
- **P3** implements the fidelity pilot.
- **P4** selects the next claim by census.

### P1 — Move reusable batch infrastructure out of probes — DONE 2026-12-02

The runner now lives at `computronium/experiment/execution/batch.py`;
`scripts/probes/batch_runner.py` is a thin caller. `BatchSpec.load` refuses a
spec with no `pilot_walltime_s`; `run_batch` takes an injectable `root` for the
tests; `BatchResult` names the log, exit code, gate and progress line count.

Tests (`tests/unit/experiment/test_batch_runner.py`, 6 passed in ~4 s):

- spec load, missing pilot price refuses;
- watchdog = multiplier × pilot;
- process-group kill leaves no orphan;
- red gate refuses the launch;
- result JSON names log, exit code and gate;
- a completed launch returns `done`;
- a stale heartbeat kills the launch.

Gate: `uv run python -m pytest tests/unit/experiment/test_batch_runner.py -q`
passes under 10 s.

### P2 — Per-cell records and heartbeat — DONE 2026-12-02

- `sec_loop._measure` takes an optional `sink`; the record built by
  `record_from_evaluation` is written once, by its producer.
- `batch_rung3_claims.py` opens one `RecordStore`, creates each run once, and
  appends every cell record. It also appends one JSONL progress line per cell
  immediately (`--progress`, default
  `results/todo115/rung3_claim_progress.jsonl`).
- `batch.py` reads the spec's `progress_file` and kills a launch whose
  heartbeat is older than `heartbeat_multiplier` × the pilot price (default
  3×). A missing progress file is fresh; the watchdog still bounds a cell that
  never writes.
- The claim verdict carries `cells`, `seed_spread`, `min`, `max`,
  `box_mismatch`, and per-arm `control`/`treatment` summaries.

Smoke evidence (1 epoch, 10 batches, `/tmp/opencode/smoke.duckdb`):
10 progress lines = 10 stored records; verdict
`cells=10, seed_spread=0.0875, min=0.04375, max=0.14375, box_mismatch=None`.

Gate: 1-epoch smoke writes 10 progress lines and 10 stored cells. PASS.

### P3 — Fidelity pilot runner — DONE 2026-12-02

`scripts/probes/batch_claim_pilot.py` runs one seed per arm at L0 (1 epoch)
and L1 (5 epochs) over the same declared box. It writes
`results/todo115/pilot_*.json` with `direction_l0`, `direction_l1`,
`paired_difference`, measured `price_s`, projected `claim_price_s`, and the
box. Exit codes: 0 positive, 2 coordinate, 1 defect.

Exercised on the census top (a capacity knob, so this is infrastructure
evidence, not a claim):

```text
pilot geometry.hidden_dim=256 vs default: L0 +0.1722, L1 +0.0472
price L1 1.19 s/cell; projected 5-seed two-arm claim 5.97 s
verdict positive
```

The claim runner now takes `--pilot`. A non-positive pilot returns
`verdict=coordinate` before any seed, with zero progress lines and zero stored
records (verified).

Gate: the pilot names its own box and writes a direction; the claim reads the
pilot file before launch. PASS.

### P4 — Claim census — DONE 2026-12-02

`scripts/probes/claim_census.py` reads every corpus store read-only, keeps
legal measured L2 cells, groups them into ladders by structural box, requires
one declared varied knob and `n>=5`, drops plateaus and undeclared knobs, and
ranks each rung by `val_acc - bar`.

Result (`results/todo115/claim_census.json`):

```text
121 legal cells from 1309 L2 records
next: gradient digits geometry.hidden_dim=256 headroom=+0.8833
mechanism=False
```

The finding is negative and actionable: the corpus has no L2 ladder whose
knob is a `credit`/`update`/`dynamics` mechanism. Every surviving ladder is a
capacity knob (`geometry.hidden_dim`). The next claim therefore needs a **new
L2 cell**, not another run of an existing box. `uv run comp gate breadth`
passes (17 error-aware credits).

Gate: census JSON names at least ten legal cells and one next candidate; run
`uv run comp gate breadth` after any new store. PASS.

### P5 — The next claim — DONE 2026-12-02 (coordinate; H4 deferred)

P4 removed the easy route: no existing L2 mechanism ladder can be claimed.
All three candidates were tested or refused:

1. **`surrogate` `credit_norm=rms` vs `none` — legal coordinate, negative.**
   Pre-registered at `configs/preregistrations/surrogate_credit_norm_rms.json`
   after a positive L0/L1 pilot (`+0.0097`). The 5-seed L2/20-epoch claim
   (`experiments/todo115_rung3.duckdb`, 10 cells, 10 progress lines) returned
   `coordinate`:

   ```text
   mean_diff −0.01034, CI [−0.01384, −0.00656], p 0.0076, dz −2.20
   control mean 0.94918, treatment mean 0.93884
   box_mismatch None, seed_spread 0.0112, min 0.933, max 0.9535
   ```

   `rms` is worse at the registered box; do not claim it. Re-running is not a
   retry.

2. **`eligibility_prop` `trace_decay` on another family — refused by rule.**
   `eligibility_prop` is a sequence credit, and the declared batch-layout rule
   (`BATCH_LAYOUT_RULE`) accepts only a time-major task. `copy_task` is flat;
   `delayed_cue` is the already-measured family. The pair is a capability gap,
   not a run, and no cell was spent.

3. **A new target-inversion mechanism — pilot flat, then a defect.**
   `adaptive_feedback=True` vs `False` at L0/L1 measured `L0=0.0, L1=0.0`
   (`results/todo115/pilot_target_inversion_credit_adaptive_feedback_True.json`).
   P6 found the flat number was an infrastructure defect, not a mechanism
   coordinate: the flag was not a declared hyperparameter, the law did not
   read it, and the pilot box selected it without the learned inverse, so both
   arms composed the transpose walk. The corrected pilot is in P6. A DTP
   reconstruction correction or fixed random inverse is new code, not a rerun
   of the learned-inverse box; P6 implements the fixed random inverse.

**Outcome.** No rung-3 claim clears in P5. H4 stays deferred through P5:
there are no arms to halve. The next scientific step is a genuinely new
mechanism implementation, then a fresh P3 pilot; it is not another run of any
box above. P6 implements that mechanism and clears its claim, so H4 becomes
eligible after P6.

### P6 — Fixed random inverse and the phantom-knob defect — DONE 2026-12-02
**Defect (P5 candidate 3).** `credit.adaptive_feedback` was not a declared
hyperparameter, was not in the learned box's `reads` set, and the P5 pilot
selected it with `learned_feedback=false`. Composition therefore dropped the
flag: both arms were the transpose walk, and `L0=0.0, L1=0.0` was an
infrastructure defect, not a mechanism coordinate. The same inspection found
that `adaptive_feedback` only selects the inversion rule inside the learned
box, so the old box could not read it even if the flag had arrived.
**Fixes.**
- `CreditAssignmentConfig.hyperparameters` declares `adaptive_feedback` and
  `fixed_random_inverse`.
- `TargetInversionCredit.reads` declares `adaptive_feedback` at the learned
  box, `fixed_random_inverse` at its own box, and keeps both off the
  transpose box.
- `claim_box.refuse_phantom_knob` refuses a pilot whose treatment the
  treated law does not read; `batch_claim_pilot.py` exits 1 on that defect.
  Tests: `tests/unit/experiment/test_claim_pilot_guard.py` (4 passed).
**New mechanism.** `credit.fixed_random_inverse` replaces the transpose walk
with a per-layer map B_l drawn once, orthogonally, from a generator seeded
by the weight name, and never trained. The difference-target correction is
kept: `t_l = a_l + (t_{l+1} − a_{l+1}) @ B_l`. Tests: 2 new cases in
`tests/unit/core/test_credit.py`, both frozen and off the transpose walk.
**Pilots (1 seed/arm, L0 1 epoch, L1 5 epochs, GPU).**
```text
fixed random inverse vs transpose
  L0: control 0.0991, treatment 0.7206, direction +0.6215
  L1: control 0.2543, treatment 0.8725, direction +0.6182
  price L1 83.2 s/cell; projected 5-seed claim 831.7 s
  verdict positive
learned inverse + adaptive_feedback vs learned inverse
  L0: control 0.8734, treatment 0.8080, direction −0.0654
  L1: control 0.8659, treatment 0.8945, direction +0.0286
  price L1 95.3 s/cell; projected 5-seed claim 953.2 s
  verdict positive at L1, negative at L0: do not claim on a sign flip
```
**Claim.** Pre-registered at
`configs/preregistrations/target_inversion_fixed_random_inverse.json`
(committed before the first seed): 5 seeds per arm, L2/20, `min_d=0.8`,
control = transpose box at `feedback_scale=0.01`. Runner:
```bash
uv run python scripts/probes/batch_rung3_claims.py \
    --prereg configs/preregistrations/target_inversion_fixed_random_inverse.json \
    --pilot results/todo115/pilot_target_inversion_credit_fixed_random_inverse_True.json \
    --knob credit.fixed_random_inverse --treatment true \
    --credit target_inversion --device cuda --parallel 2 \
    --out results/todo115/fixed_inverse_claim.json \
    --store experiments/todo115_fixed_inverse.duckdb \
    --progress results/todo115/fixed_inverse_claim_progress.jsonl
```
**Verdict: CLAIM** (`results/todo115/fixed_inverse_claim.json`):
```text
mean_diff +0.6316, CI [+0.6143, +0.6552], p 0.0063, dz +23.85
control mean 0.26986 (min 0.2261, max 0.2991, spread 0.0730)
treatment mean 0.90146 (min 0.8987, max 0.9054, spread 0.0067)
box_mismatch None, cells 10, progress lines 10, walltime 3355 s
```
The transpose walk is at chance on vision at this box (`0.27` mean); the
frozen random inverse escapes it (`0.90` mean) with a per-seed lift of at
least `+0.60`. The triage's named close condition — a random B — is the
mechanism that works. The learned inverse is not: it is worse at full
training (H3, `dz −2.20`), while the fixed draw is BP-grade.
The pilot's projected price was a lower bound: it used the L1 cell price
(5 epochs) for an L2 claim (20 epochs), so the measured claim cost 4× the
projection. Price the next claim from the cell it will run, not the pilot's
last level.
Census after the new store: 121 legal cells from 1329 L2 records; the next
candidate is still the capacity box (`gradient digits
geometry.hidden_dim=256`, headroom +0.8833, `mechanism=False`). The census
does not group the fixed box as a mechanism ladder, because the arm switch is
a mechanism flag rather than a numeric knob. `uv run comp gate breadth`
passes (17 error-aware credits).

### P7 — Polar reconstruction inverse — 2026-12-03 (claim cleared)

**Mechanism.** `credit.reconstruction_correction` walks the target with the
forward map's own reconstruction instead of `Wᵀ` or a random draw: for
`W_l = U Σ Vᵀ`, `B_l = U Vᵀ` is the exact inverse `U Σ⁻¹ Vᵀ` whitened to unit
gain. It carries the weight's directions and none of its spectrum, so the
difference-target walk amplifies like P6's frozen draw instead of blowing up
the way a raw pseudoinverse would. The map is drawn once from the weight the
walk first sees and never trained; `credit.reconstruction_rank` keeps the
top-r triplets (0 = the full spectrum). Tests:
`tests/unit/core/test_credit.py::TestTargetInversionReconstructionInverse`
(3: frozen and contractive, off transpose and off random, rank truncates) and
`tests/unit/experiment/test_claim_pilot_guard.py` (rank is a phantom without
the switch).

**Why it is not a rerun.** P6 settled one frozen random B; P7's B comes from
the weight's spectrum, so the boxes differ in where B points and agree in how
much it amplifies. The single-knob runner cannot compare them — the treatment
cell would carry both switches — so the contrast is a matched-seed coordinate
taken from the two claims, not a third run (see the verdict).

**Pilots (1 seed per arm, GPU).**
```text
reconstruction vs transpose
  L0: control 0.0991, treatment 0.8158, direction +0.7167
  L1: control 0.2543, treatment 0.8789, direction +0.6246
  price L1 79.8 s/cell; projected 5-seed claim 797.8 s; walltime 198.6 s
  verdict positive
rank ladder (control = full spectrum, direction at L0 / L1)
  rank 2:  −0.4214 / −0.2396 (L1 treatment 0.6393)
  rank 32: −0.0257 / −0.0054 (L1 treatment 0.8735)
  full spectrum is the best declared point; truncation is monotone worse
```
The reconstruction lands where P6's draw did (L1 0.8789 vs 0.8725, one seed
each): at this box the two differ by less than a seed's spread. A low-rank map
loses far more than a random full-rank one, so accuracy tracks how much of the
map is retained, not where it points.

**Claim.** Pre-registered at
`configs/preregistrations/target_inversion_reconstruction_correction.json`
(committed before the first seed): 5 seeds per arm, L2/20, `min_d=0.8`,
control = the transpose box at `feedback_scale=0.01`. Runner:
```bash
uv run python scripts/probes/batch_rung3_claims.py \
    --prereg configs/preregistrations/target_inversion_reconstruction_correction.json \
    --pilot results/todo115/pilot_target_inversion_reconstruction_true.json \
    --knob credit.reconstruction_correction --treatment true \
    --credit target_inversion --device cuda --parallel 2 \
    --out results/todo115/reconstruction_claim.json \
    --store experiments/todo115_reconstruction.duckdb \
    --progress results/todo115/reconstruction_claim_progress.jsonl
```
**Verdict: CLAIM** (`results/todo115/reconstruction_claim.json`):
```text
mean_diff +0.6283, CI [+0.6090, +0.6505], p 0.0076, dz +24.66
control mean 0.26986 (min 0.2261, max 0.2991, spread 0.0730)
treatment mean 0.89808 (min 0.8943, max 0.9008, spread 0.0065)
box_mismatch None, cells 10, progress lines 10, walltime 3120.6 s
```
The polar reconstruction escapes the transpose walk where P6's random draw
does (0.89808 vs 0.90146, one seed each in the pilot, both claims at the same
control box). **Cross-claim coordinate**: the two treatment arms share the
same box and seeds, so their matched-seed difference is a number the two
claims already hold — reconstruction minus random is `+0.0012, 0.0, −0.0006,
−0.0083, −0.0090` (mean **−0.0033**, sd 0.0049), computed after both
claims, so it is exploratory and not a claim: the two frozen inverses are
indistinguishable at this box. The outlier is the box that fits its inverse
to the data (H3: 0.741 at `feedback_lr=0.5`, 0.846 at the default), and it
was measured at 50 epochs, so it is not comparable at this box and epochs.
Census after the new store: 121 legal cells from 1342 L2 records; the next
candidate is still the capacity box (`gradient digits
geometry.hidden_dim=256`, headroom +0.8833, `mechanism=False`).
`uv run comp gate breadth` passes (17 error-aware credits).

### P8 — Batch mechanism map: `pc_alm` is a defect, not a ladder — 2026-12-03

**Decision.** The census has no L2 mechanism ladder (P4/P6/P7). A ladder needs
one *declared, varied* mechanism knob with `n≥5`. This block spends a batch of
cheap probes to find which mechanism can carry one, and stops at the first
defect instead of claiming.

**Coverage (`scripts/probes/credit_coverage.py`, read-only, 1342+ records).**

```text
credit            L0 cells | L1 cells best | L2 cells best
local_goodness         132 |      30 0.8417 |     20 1.0000
local_contrastive       74 |       8 0.7295 |     10 0.9722
surrogate               28 |      28 0.5234 |     20 1.0000
random_projections     332 |      34 0.9219 |     15 1.0000
pc_alm                 539 |      96 0.7500 |     55 1.0000
thermodynamic_contrast 485 |     334 1.0000 |     58 1.0000
```

Every mechanism has cells; none has a ladder. `pc_alm` was the candidate: a
numeric knob (`beta`), the widest L2 spread (`mean 0.4545`, `best 1.0000`) and
its own dynamics axis.

**Rung 0 — is the law wired? (`scripts/probes/pc_alm_wiring.py`).**

```text
pc_alm credit × dynamics   pseudo-grad norms (nudged, target passed)
instantaneous              []            zero update: neither arm moves
energy_minimization        []            zero update: neither arm moves
pc_alm                     [0.452, 2.633] wired
```
`PCALMCredit` reads dual variables that only `pc_alm` dynamics writes, and only
in the nudged phase. The declared space refuses that pairing
(`seed_registries.py`: `pc_alm` credit ⊂ `pc_alm` dynamics), but a
hand-declared box composes it and returns two identical arms — the P5 phantom
class again, caught before a cell.

**Rung 1 — the pilots (`configs/candidate_boxes/todo115_pc_alm_beta.json`).**

```text
credit.beta 5.0 vs 0.5   L0 0.4341 vs 0.4341  direction 0.0
                         L1 both arms defect: NaN/Inf (pc_alm compiled) at step 29
                         walltime 490.7 s
credit.beta 0.05 vs 0.5  L0 0.4341 vs 0.4341  direction 0.0
                         L1 both arms defect: NaN/Inf (pc_alm compiled) at step 29
                         walltime 434.4 s
```
Two findings, both defects:

1. **`credit.beta` is a phantom knob.** The contributions are byte-identical at
   0.05, 0.5 and 5.0 — the dual scale the law reads comes from
   `dynamics.beta`, so a beta ladder must move the pair and the single-knob
   runner cannot express it. Composition only *warns* on the mismatch
   (`PC-ALM beta mismatch: dynamics.beta=0.5 != credit.beta=5.0`), so the
   phantom survives every dry run.
2. **The box diverges at L1.** Both arms die at step 29 with `NaN/Inf` in the
   activations, and both arms are the same cell, so the divergence is the box,
   not the knob. The settle alone is finite: `scripts/probes/pc_alm_divergence.py`
   runs 60 dual steps on CPU and both paths stay finite
   (compiled `[45.9, 26.4, 10.8, 3.4]`, eager `[45.9, 26.4, 11.0, 5.6]`), so the
   blow-up is in training, not in one relaxation.

**Defect row (the next rung, not a claim).**

| Field | Value |
|---|---|
| Named mechanism | the dual update's scale: `pc_alm` reads `beta` twice (credit and dynamics) and the training step applies the dual scale without a bound |
| Failing test | an L1 `pc_alm` cell must finish: NaN/Inf at step 29 fails it today |
| Fix | one source of truth for the dual scale — the credit takes it from the dynamics (or the box derives it), so a ladder knob reaches the law once |
| Closes | a mechanism ladder at `pc_alm` (the first one the corpus would hold) |
| Cost | a fix is CPU-seconds; the re-pilot is priced by the L0 cell (≈ 51 s/cell) |

**Do not claim.** `credit.beta` is refused as a ladder knob until the pair is
one declaration; the L1 box is refused until the step-29 divergence is fixed.
Both are recorded as defects, not as coordinates.

### P9 — One dual scale for `pc_alm` — 2026-12-03 (fix landed; defect bracketed, no claim)

**Defect (P8).** `pc_alm`'s dual scale was declared twice — `credit.beta`
normalized the weight update and `dynamics.beta` scaled the dual step — and
composition only *warned* on a mismatch. A beta ladder therefore measured
the control twice (L0 byte-identical 0.4341 at 0.05, 0.5 and 5.0).

**Fix (one source of truth).**
- `compose_configs` derives the credit's scale from the dynamics when the box
  names only `dynamics.beta`, so the single knob reaches the law.
- `SystemConfig.validate` refuses a box that names both unequally; the warning
  that let the phantom through is gone.
- Tests: `test_claim_pilot_guard.py::test_pc_alm_dual_scale_is_derived_from
  _the_dynamics` (the derived value reaches the credit) and
  `test_pc_alm_validation.py::test_pcalm_beta_mismatch_is_refused` (the second
  declaration is refused). `tests/unit/experiment` + the pc_alm integration
  suite: 286 passed.

**Re-pilot at the single knob** (`dynamics.beta` 0.5 vs 0.05, L0/L1, one seed
per arm, `results/todo115/pilot_pc_alm_dynamics_beta_0.05.json`):
```text
L0: control 0.4341, treatment 0.6138, direction +0.1797   (the knob reaches the law)
L1: control defect (NaN/Inf, step 29), treatment 0.2245 (finished, 261.6 s)
claim price 1307.8 s; walltime 690.4 s
```
The fix moves a real cell: the same box that was byte-identical now separates
(`+0.1797` at L0). The L1 defect is a **dual-scale instability**, not the
mechanism: at `dynamics.beta=0.5` the dual step diverges at step 29, and at
0.05 the run completes. The bracket the two cells hold is `[0.05, 0.5]`; the
treatment's L1 `0.2245` is above chance (0.1) but below its own L0 `0.6138`,
so a slower dual step survives the epoch and loses accuracy — an observation,
not a verdict.

**Defect row (P9b).**

| Field | Value |
|---|---|
| Named mechanism | the dual step is unbounded: `dynamics.beta` scales the dual update, and nothing refuses a value the relaxation cannot carry |
| Failing test | an L1 `pc_alm` cell must finish at the box's declared beta: 0.5 fails at step 29 |
| Bracket | `[0.05, 0.2]`: 0.2 and 0.5 diverge at step 29, 0.05 completes |
| Fix | declare a measured ceiling on `dynamics.beta` at this box in `SystemConfig.validate`, so the diverging box is refused, not measured as NaN (**fixed in TODO118**: `PC_ALM_BETA_CEILING=0.2`; factory default 0.05) |
| Cost | the L1 treatment cell cost 261.6 s; one bisect pilot ≈ 700 s |

**Bisect cell (P9c).** Box control `dynamics.beta=0.05`, treatment 0.2:
```text
L0: control 0.6138, treatment 0.6157, direction +0.0019
L1: control 0.2245 (252.3 s), treatment defect (NaN/Inf, step 29)
walltime 504.2 s
```
The bracket is now `[0.05, 0.2]`, and the knob is a **stability** axis, not
an accuracy axis: below the bound the two cells are indistinguishable at L0
(`+0.0019`), and at L1 the larger value does not complete. So `pc_alm` has
no mechanism ladder to claim at this box — a beta ladder measures the
divergence, not the mechanism. Triage: **coordinate result** (accuracy does
not move with the knob, `+0.0019` at L0) plus **defect** (the dual step is
unbounded between 0.05 and 0.2).

**Do not claim.** `dynamics.beta` reaches the law, but it is a stability
knob: below the bound the accuracy does not move (`+0.0019` at L0) and
above it the cell does not finish. `pc_alm` therefore has no mechanism
ladder at this box; the fix (a declared ceiling, so the diverging box is
refused) stands on its own as a capability, and the claim goes to another
mechanism.

## Remaining Work Collected

- H4 Hyperband: **settled** (TODO116) — the bracket's best is
  `feedback_scale=1` (L2 0.9051), tied with `3.16228` and `10`; a
  configuration plateau, not a mechanism claim.
- H3 claim: done, `coordinate`; the learned-inverse box is not re-claimable
  without a mechanism change.
- `eligibility_prop`: refused by the batch-layout rule on a flat task; it needs
  a time-major task, and `delayed_cue` is the measured one.
- P5: `surrogate` `credit_norm=rms` is worse (`dz −2.20`); no claim clears.
  `adaptive_feedback`'s P5 pilot was a phantom-knob defect, corrected in P6.
- `surrogate`/`natural_gradient` L0 headroom is not a claim: the L2 knob
  test refuted `rms` at the registered box.
- P6: `fixed_random_inverse` **cleared** at L2/20 (`dz +23.85`, control
  0.2699 vs treatment 0.9015, per-seed lift ≥ +0.60). Do not rerun this box.
- P6 vs `gradient` at matched boxes (TODO118): L1 control 0.9779 vs treatment
  0.8725, direction −0.1054 — a **coordinate**; the fixed inverse does not beat
  `gradient`. Do not claim it; the P6 claim is against the transpose walk.
- P6: `adaptive_feedback` is legal on the learned-inverse box and piloted
  `L0 −0.0654, L1 +0.0286`; the sign flip is not a claim. If it is claimed,
  it needs a new pre-registration and the learned box as its control.
- P7: `reconstruction_correction` (polar factor of the forward map) is
  implemented and frozen; its pilot is `L1 +0.6246` and its best declared
  point is the full spectrum (rank 2 loses 0.2396, rank 32 loses 0.0054).
  Its claim **cleared** (`dz +24.66`, control 0.2699 vs treatment 0.8981).
  Do not rerun this box.
- P7: the reconstruction and P6's random draw are indistinguishable at the
  shared box and seeds (matched-seed mean −0.0033, sd 0.0049) — an
  exploratory cross-claim coordinate, not a claim. A pre-registered version
  needs one knob that names the inverse kind; the single-knob runner would
  put both switches in the treatment cell.
- P8: `pc_alm` is the corpus's first mechanism candidate and it is a
  **defect pair**, not a ladder: `credit.beta` does not reach the law
  (L0 0.4341 at 0.05/0.5/5.0, byte-identical), and the L1 box diverges
  (`NaN/Inf` at step 29, both arms). Do not claim either; do not rerun the
  box until the fix lands.
- P8 capability gap: `pc_alm`'s dual scale is declared twice
  (`credit.beta`, `dynamics.beta`) and composition only warns on a
  mismatch, so the pair is the coordinate. Closing it needs one source of
  truth for the dual scale, then `dynamics.beta` is the ladder knob.
- P9: the dual scale is one declaration and the knob reaches the law
  (L0 +0.1797). It is a **stability** knob: the bracket is `[0.05, 0.2]`,
  and below the bound the accuracy is flat (`+0.0019` at L0). `pc_alm` has
  no mechanism ladder at this box; do not claim it.
- P9 fix: **landed in TODO118** — the measured ceiling on `dynamics.beta`
  (`>= 0.2` refused, factory default 0.05) is declared in
  `SystemConfig.validate`, so a diverging box is refused instead of measured
  as NaN.
- Next scientific work: the next mechanism claim at `local_goodness
  readout_error` — a declared boolean whose law carries the target (L1 best
  0.8417). Its ladder is a coordinate (TODO117); a claim needs a positive
  pilot at a new declared axis and its own pre-registration.
- The primitive census (TODO118 P0) now asks all 75 primitives: 11 have no
  legal family base box (a named rule each) and 3 dynamics steps have no
  measured ceiling. Those are the next **capability** work; a claim follows
  only a positive pilot.
- Batch runner, per-cell records, heartbeat, pilot, census and the phantom
  guard: landed; no remaining infrastructure work.
- Seed spread and box mismatch are in the claim verdict; the H3 payload is
  historical and is not rewritten.

## Acceptance Criteria

- [x] `AGENTS.experimenting.md` carries the two general rules + five claim safeguards.
- [x] `test_batch_runner.py` passes in under 10 s.
- [x] A 1-epoch smoke writes one progress line and one stored record per cell.
- [x] The pilot reports a direction and a price; a non-positive pilot stops
      before the claim.
- [x] The census ranks legal L2/n≥5 cells and names the next candidate.
- [x] The next claim is pre-registered before its first seed and reports seed
      spread and box mismatch (verdict: legal coordinate).
- [x] `adaptive_feedback` is a declared hyperparameter, is read at the learned
      box, and a pilot refuses a treatment the law does not read.
- [x] `fixed_random_inverse` is implemented, frozen after its deterministic
      draw, and proves a different cell from the transpose walk.
- [x] The fixed-random pilot reports a positive L1 direction and a claim price.
- [x] The fixed-random claim verdict is recorded (`verdict=claim`, dz +23.85).
- [x] Census and breadth pass after the fixed store (121 cells, 17 credits).
- [x] H4 starts only after a claim clears — the P6 fixed-inverse claim cleared.
- [x] `reconstruction_correction` is implemented as a new mechanism, frozen
      after its draw, with unit gain and off both the transpose and random maps.
- [x] Its pilot reports a positive L1 direction (+0.6246) and a claim price.
- [x] The rank ladder names the full spectrum as the best declared point
      (rank 2 −0.2396, rank 32 −0.0054).
- [x] The reconstruction claim is pre-registered before its first seed.
- [x] The reconstruction claim verdict is recorded (`claim`, dz +24.66).
- [x] Census and breadth pass after the reconstruction store (121 cells,
      1342 records, 17 credits).
- [x] A credit whose dynamics does not write the state its law reads is
      caught before a cell (`pc_alm` × instantaneous/energy → zero update).
- [x] The batch map names `pc_alm`'s two defects: an inert `credit.beta`
      (byte-identical arms) and a step-29 divergence at L1.
- [x] The divergence is located outside one settle (60 CPU steps finite).
- [x] `pc_alm`'s dual scale is one declaration: composition derives it
      from `dynamics.beta`, and an unequal pair is refused.
- [x] The single knob reaches the law (L0 0.4341 → 0.6138, +0.1797).
- [x] The L1 divergence is bracketed to `[0.05, 0.5]` and the treatment
      cell completes (0.2245).
- [x] The bisect narrows the bracket to `[0.05, 0.2]` and shows the knob is
      a stability axis (L0 +0.0019).

## Gates

| Phase | Gate | Status |
|-------|------|--------|
| P0 | review diff of `AGENTS.experimenting.md` | PASS |
| P1 | `uv run python -m pytest tests/unit/experiment/test_batch_runner.py -q` | PASS (6 tests, ~4 s) |
| P2 | 1-epoch smoke: progress lines == stored cells | PASS (10 = 10) |
| P3 | pilot report with direction and price | PASS (positive and negative pilots) |
| P4 | census JSON + `uv run comp gate breadth` | PASS (121 cells; breadth PASS) |
| P5 | pre-registration committed before the first seed | PASS (coordinate, box matched) |
| P6a | guard + declaration tests: `test_claim_pilot_guard.py` + `test_credit.py` | PASS (6 tests) |
| P6b | fixed inverse unit tests: frozen, deterministic, off transpose | PASS (2 tests) |
| P6c | fixed-inverse pilot: direction and price | PASS (L1 +0.6182; 83.2 s/cell) |
| P6d | fixed-inverse pre-registration committed before the first seed | PASS |
| P6e | fixed-inverse 5-seed L2/20 claim | PASS (`claim`; dz +23.85; box matched) |
| P6f | census + `uv run comp gate breadth` after the fixed store | PASS (121 cells; 1329 records; breadth 17) |
| P7a | reconstruction mechanism + guard tests | PASS (3 + 6 tests) |
| P7b | reconstruction pilot: direction and price | PASS (L1 +0.6246; 79.8 s/cell) |
| P7c | rank ladder at L1 against the full spectrum | PASS (rank 2 −0.2396; rank 32 −0.0054; full rank best) |
| P7d | reconstruction pre-registration committed before the first seed | PASS |
| P7e | reconstruction 5-seed L2/20 claim | PASS (`claim`; dz +24.66; box matched) |
| P7f | census + `uv run comp gate breadth` after the reconstruction store | PASS (121 cells; 1342 records; breadth 17) |
| P8a | coverage probe reads every store read-only | PASS (per-credit table) |
| P8b | rung 0: `pc_alm` wired only at `pc_alm` dynamics | PASS (grads [] vs [0.452, 2.633]) |
| P8c | `pc_alm` beta pilot, two values | PASS (defect recorded: L0 identical 0.4341; L1 NaN at step 29) |
| P8d | the divergence is not one settle | PASS (60 CPU steps finite on both paths) |
| P9a | derive and refusal locks for the dual scale | PASS (286 tests) |
| P9b | re-pilot at the single knob | PASS (L0 +0.1797; L1 control NaN, treatment 0.2245) |
| P9c | bisect at `dynamics.beta` 0.05 vs 0.2 | PASS (bracket `[0.05, 0.2]`; L0 +0.0019) |

## Budget

- P3 pilot: measured 0.4–1.2 s/cell at L1 on GPU for the tested boxes.
- P4 census: ~1 min.
- P5 claim: measured ~25 min for 10 cells on one GPU (5 seeds × 2 arms at L2/20).
- P6 pilot: 18.0 s/L0 cell and 83.2 s/L1 cell (fixed inverse); 95.3 s/L1
  cell (adaptive learned inverse).
- P6 claim: projected 832 s from the L1 cell price; measured 3355 s for
  10 cells at L2/20. The projection used a 5-epoch cell for a 20-epoch
  claim, so it was a lower bound by 4×.
- The next mechanism after P6 is unpriced; pilot it before claiming.
- P7 pilot: 15.9 s/L0 cell and 79.8 s/L1 cell (polar reconstruction, full
  spectrum). The rank ladder cost 197.7 s and 192.9 s at two points.
- P7 claim: projected 797.8 s from the L1 cell price; measured 3120.6 s for
  10 cells at L2/20 — 3.9× the projection, the same ratio P6 measured.
- P8 pilots: 490.7 s and 434.4 s for two `pc_alm` beta points (L0+L1, one
  seed per arm). The L0 cell is ≈ 51 s; the L1 arms died at step 29 for 0 s.
- P8 probes: the coverage read ≈ 1 min over every store; the wiring and
  divergence probes are CPU-seconds.
- P9 re-pilot: 690.4 s for two cells at L1 plus two at L0; the L1 treatment
  cell is 261.6 s, so one bisect pilot ≈ 700 s at the same box.
- P9 bisect: 504.2 s (L1 control 252.3 s, L1 treatment died at step 29).

## First Steps

```bash
# P1 tests (landed)
uv run python -m pytest tests/unit/experiment/test_batch_runner.py -q

# P4 census (landed)
uv run python scripts/probes/claim_census.py

# P6 guard and mechanism tests (landed)
uv run python -m pytest tests/unit/experiment/test_claim_pilot_guard.py -q
uv run python -m pytest tests/unit/core/test_credit.py -q -k TargetInversion

# P6 claim (pre-registered; read the verdict from the JSON)
uv run python scripts/probes/batch_rung3_claims.py \
    --prereg configs/preregistrations/target_inversion_fixed_random_inverse.json \
    --pilot results/todo115/pilot_target_inversion_credit_fixed_random_inverse_True.json \
    --knob credit.fixed_random_inverse --treatment true \
    --credit target_inversion --device cuda --parallel 2 \
    --out results/todo115/fixed_inverse_claim.json \
    --store experiments/todo115_fixed_inverse.duckdb \
    --progress results/todo115/fixed_inverse_claim_progress.jsonl
# P7 mechanism and guard tests (landed)
uv run python -m pytest tests/unit/core/test_credit.py -q -k ReconstructionInverse

# P7 pilot (landed; re-measure, do not re-claim, if the artifact is gone)
uv run python scripts/probes/batch_claim_pilot.py \
    --box configs/candidate_boxes/todo115_target_inversion_reconstruction.json \
    --knob credit.reconstruction_correction --treatment true --device cuda

# P7 claim (pre-registered; read the verdict from the JSON)
uv run python scripts/probes/batch_rung3_claims.py \
    --prereg configs/preregistrations/target_inversion_reconstruction_correction.json \
    --pilot results/todo115/pilot_target_inversion_reconstruction_true.json \
    --knob credit.reconstruction_correction --treatment true \
    --credit target_inversion --device cuda --parallel 2 \
    --out results/todo115/reconstruction_claim.json \
    --store experiments/todo115_reconstruction.duckdb \
    --progress results/todo115/reconstruction_claim_progress.jsonl

# P8 rung 0: does the law read state the dynamics writes? (CPU, seconds)
uv run python scripts/probes/pc_alm_wiring.py
uv run python scripts/probes/pc_alm_divergence.py
uv run python scripts/probes/credit_coverage.py

# P9 bisect at the single knob (landed; the box is a bracketed defect)
uv run python scripts/probes/batch_claim_pilot.py \
    --box configs/candidate_boxes/todo115_pc_alm_beta.json \
    --knob dynamics.beta --control 0.5 --treatment 0.05 --device cuda

# P5–P9 boxes are settled; do not rerun them.
# Next: one bisect cell at dynamics.beta=0.2, then a ceiling in
# SystemConfig.validate, then a stable ladder and the pc_alm claim.
```

## Fresh-session handoff (2026-12-03, TODO115 P1–P9 complete)

**State.** TODO115's plan is complete through P9. Settled: the frozen-inverse
family (P6 random draw 0.9015, P7 polar reconstruction 0.8981, both **claims**
against a transpose control at 0.2699; `dz +23.85` / `+24.66`), H4 (TODO116, a
`feedback_scale` plateau) and the `surrogate credit_norm=rms` coordinate. P8
and P9 opened the corpus's first mechanism candidate, `pc_alm`, and left it as
a **bracketed defect**, not a claim:

1. The dual scale was declared twice; P9 makes it one (`dynamics.beta` is
   derived into the credit, an unequal pair is refused).
2. The single knob now reaches the law: L0 moves 0.4341 → 0.6138
   (`+0.1797`) where the pre-fix box was byte-identical.
3. The L1 box diverges at `dynamics.beta` 0.2 and 0.5 (`NaN/Inf`, step 29)
   and completes at 0.05 (0.2245). One settle is finite, so the blow-up is
   the unbounded dual step in training, bracketed to `[0.05, 0.2]`.
4. The knob is a **stability** axis, not an accuracy axis: below the bound
   the L0 cells are indistinguishable (0.6138 vs 0.6157, `+0.0019`). `pc_alm`
   has no mechanism ladder at this box, so the claim moves to another
   mechanism and the ceiling becomes a declared capability.

**First action.**

```bash
uv sync --dev --all-extras
uv run python -c "import optuna, scipy, torchvision, pytest"
uv run python scripts/probes/pc_alm_wiring.py        # rung 0, CPU, seconds
cat results/todo115/pilot_pc_alm_dynamics_beta_0.05.json   # local, gitignored
uv run python scripts/probes/claim_census.py
```

**Read.** `TODO115.md` (P6–P9), `AGENTS.experimenting.md` (claim hardening +
defect triage), `computronium/experiment/kernel/compose.py`
(`compose_configs` derives the dual scale), `computronium/ontology/system.py`
(`_validate_beta_matching_pc_alm` refuses a second declaration),
`computronium/ontology/dynamics/_dynamics.py` (`_finalize_pcalm_settle` writes
the duals), `computronium/ontology/credit/__init__.py` (`PCALMCredit`),
`scripts/probes/{pc_alm_wiring,pc_alm_divergence,credit_coverage}.py`, and
`configs/candidate_boxes/todo115_pc_alm_beta.json`.

**Do not rerun.** The `surrogate credit_norm=rms` box, P6's
`fixed_random_inverse` box, P7's `reconstruction_correction` box and the
`pc_alm` box at `dynamics.beta=0.5` are settled. H4 is settled (TODO116).
`adaptive_feedback` without `learned_feedback=true` is a phantom; a
`pc_alm` credit without `pc_alm` dynamics returns no update.

**Next.** Declare the measured ceiling on `dynamics.beta` in
`SystemConfig.validate`, so a diverging box is refused (a capability, not a
sweep). Then the next mechanism claim is `local_goodness readout_error`,
whose law carries the target. A claim still needs a ladder knob the law
reads and a control cell that finishes.

**Artifacts.** `results/` and `*.duckdb*` are gitignored; the plan carries
the numbers. A fresh session that needs an artifact must read it locally or
re-measure it.
