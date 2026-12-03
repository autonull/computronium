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
- Next scientific work: the frozen-inverse family is settled at this box
  (transpose 0.27, either frozen inverse ≈ 0.90). A new claim needs a
  mechanism the corpus has not measured — the batch runner prices a mechanism
  pilot before the claim. The cheapest open question left is a
  *single-inverse-kind knob* so a pre-registered reconstruction-vs-random
  comparison can run; that is new code, not a rerun.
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

# P5, P6 and P7 boxes are settled; do not rerun them.
# Next: one knob that names the inverse kind (transpose/random/reconstruction),
# so the reconstruction-vs-random contrast can be pre-registered. New code, not a rerun.
```

## Fresh-session handoff (2026-12-03, TODO115 P7 complete)

**State.** TODO115 P1–P7 are complete. P5 `surrogate credit_norm=rms` is a
legal coordinate (`dz −2.20`, p .0076). P6's `fixed_random_inverse`
**cleared** at L2/20 (control 0.2699 vs treatment 0.9015, dz +23.85). P7's
`reconstruction_correction` (the forward map's polar factor, frozen at unit
gain) **cleared** at the same control box: control 0.2699 vs treatment
0.8981, mean diff +0.6283, CI [+0.6090, +0.6505], p .0076, dz +24.66, box
matched, 3120.6 s. Its rank ladder puts the full spectrum on top (rank 2
loses 0.2396, rank 32 loses 0.0054 at L1). H4 is settled by TODO116
(a `feedback_scale` plateau, L2 0.9051). The frozen-inverse family is
settled at this box: the transpose walk sits at chance (0.27) and either
frozen inverse reaches ≈ 0.90, indistinguishable from the other
(matched-seed mean −0.0033, sd 0.0049, exploratory).

**First action.**

```bash
uv sync --dev --all-extras
uv run python -c "import optuna, scipy, torchvision, pytest"
cat results/todo115/reconstruction_claim.json       # local, gitignored
uv run python scripts/probes/claim_census.py
```

**Read.** `TODO115.md` (P6, P7), `AGENTS.experimenting.md` (the “Claim
hardening” paragraphs), `computronium/ontology/credit/__init__.py` (the
`reconstruction_correction` walk, `_reconstruction_inverse` and `reads`),
`computronium/experiment/execution/claim_box.py` (`refuse_phantom_knob`),
`scripts/probes/batch_rung3_claims.py`, `scripts/probes/batch_claim_pilot.py`,
`scripts/probes/claim_census.py`,
`configs/candidate_boxes/todo115_target_inversion_reconstruction*.json`, and
`results/todo115/reconstruction_claim.json` (local, gitignored).

**Do not rerun.** The `surrogate credit_norm=rms` box, the P6
`fixed_random_inverse` box and the P7 `reconstruction_correction` box are
settled. H4 is settled (TODO116). `adaptive_feedback` without
`learned_feedback=true` is a phantom and the pilot refuses it; if it is
claimed, pre-register it with the learned box as control. Candidate 2 cannot
start on a flat task because `eligibility_prop` is a sequence credit.

**Next.** The frozen-inverse family is settled; the next claim needs a
mechanism the corpus has not measured. The cheapest open question is one
knob that names the inverse kind (`transpose`/`random`/`reconstruction`), so
the reconstruction-vs-random contrast can be pre-registered; the single-knob
runner would otherwise put both switches in the treatment cell. That is new
code and a new plan, not a rerun of any box here.

**Artifacts.** `results/` and `*.duckdb*` are gitignored; the plan carries
the numbers. A fresh session that needs an artifact must read it locally or
re-measure it.
