# TODO114 — Batch HPO & Ladder Confirmation (Post-P5)

## Context

TODO112 (P5 transition), TODO113 (legacy property failures) and all TODO114
blocks are complete.

- G0 green: `tests/composition/test_legal_space_composes.py -m slow` → 3 passed.
- Breadth gate green: `uv run comp gate breadth` exits 0 (17 credits).
- Affected credit + lock tests: 56 passed.
- H1 (ladder confirmation) and H2 (learned-inverse box) measured 2026-12-02.
- H3 claim registered and measured 2026-12-02: verdict **coordinate**.

**SEC loop closed at rung 3: one claim registered, verdict coordinate.
H4 Hyperband is deferred — no arm cleared rung 3, so successive halving has no
population. The next rung-3 candidate is another credit or box, not this one.**

## Open Coordinate Results (W9 + TODO114)

| Credit | Status | Next Action |
|--------|--------|-------------|
| `eligibility_prop` | unconfirmed at seed 2 (0.0859 < 0.1 bar); `trace_decay` plateau (best 0.1068) | Not H3-eligible. Price `trace_decay` on another family. |
| `target_inversion` | transpose confirmed at seed 2 (0.1141 > 0.106); learned box clears at L0/20 steps (`feedback_lr=0.5`) but is **inferior** at L2/50 epochs (mean diff −0.1052, dz −0.9566) | H3 done: coordinate. Do not claim this box; try another credit or inverse box. |
| `rtrl_reference` | no-knob (exact reference) | None |
| `zeroth_order` | within-ceiling (0.034 s/step, 60 s ceiling) | None |
| `unbiased_rtrl` | within-ceiling (0.026 s/step, 60 s ceiling) | None |

## Batch Execution Strategy (per AGENTS.experimenting.md)

- **Single command launches**: `nohup … > logs/<name>.log 2>&1 &`
- **Poll at ≤2-min intervals** against a pre-registered kill time.
- **Watchdog = 2× measured pilot cost**, not wall-clock budget.
- **Kill at watchdog → record, re-price, relaunch if needed.**
- **One runner**: `scripts/probes/batch_runner.py` reads a spec JSON, runs the
  committed gates, launches one process group, kills it at the watchdog, and
  writes one result JSON. Spec fields: `name`, `command`, `pilot_walltime_s`,
  `watchdog_multiplier`, `poll_interval_sec`, `kill_on_watchdog`, `log_dir`,
  `gates`.

## Work Blocks

### H1 — Batch Ladder Confirmation (rung 2 closure) — DONE 2026-12-02

**Decision:** confirm every unconfirmed ladder at its best point with a fresh
seed.

**Result:**

- `eligibility_prop` on `delayed_cue`: best 0.1068 at `trace_decay=0.9`;
  seed 2 confirm 0.0859 < 0.1 → **unconfirmed**.
- `target_inversion` on `mnist`: best 0.1078 at `feedback_scale=0.01`;
  seed 2 confirm 0.1141 > 0.106 → **confirmed** (transpose box; a
  confirmation seed, not a claim).

**Artifacts:** `results/todo114/ladder_confirm.json`,
`experiments/todo114_ladder_confirm.duckdb` (`*.duckdb*` is gitignored; the
JSON is force-added).

### H2 — Target Inversion Declaration Fix (capability gap) — DONE 2026-12-02

**Decision:** ladder the learned-inverse box (`learned_feedback=true`,
`feedback_lr` rungs) against the transpose control.

**Code:** `CreditAssignmentConfig.target_inversion` accepts
`learned_feedback`, `adaptive_feedback`, `feedback_lr`,
`feedback_update_every`; `TargetInversionCredit` regresses a per-layer inverse
from the settled activations and walks the DTP correction
`t_l = a_l + (t_{l+1} − a_{l+1}) @ B_l`. The default box remains transpose.

**Result:**

- Learned inverse: `feedback_lr` 0.005 → 0.075; 0.05 → 0.100; 0.5 → 0.1453;
  seed 2 confirm at 0.5 → 0.2063 > 0.106 → **clears**.
- Transpose control: `feedback_scale` 0.001 → 0.078; 0.01 → 0.1078;
  0.1 → 0.089; confirm 0.1078 → **clears** (at the bar edge).
- Treatment for H3: learned box at `feedback_lr=0.5`; control at 0.05.

**Artifacts:** `results/todo114/target_inversion_box.json`,
`experiments/todo114_target_inversion_box.duckdb` (gitignored).

### H3 — Batch Rung 3: Pre-registered n_max Claims — DONE 2026-12-02 (COORDINATE)

**Pre-registration:** `configs/preregistrations/target_inversion_learned_inverse.json`
(`val_acc`, `min_d=0.8`, `alpha=0.05`, 5 seeds, box L2/50 epochs).

**Runner:** `scripts/probes/batch_rung3_claims.py`. The first pass caught two
runner defects: the coordinate builder dropped `substrate`, and the verdict
compared the registration against itself instead of the run's box. Both are
fixed; a 1-epoch smoke returned a measured verdict (10 cells, 214 s).

**Correction from the sketch:** seeds are **5**, the repo floor
(`DEFAULT_MIN_SEEDS`), not 3. A 3-seed pair raises before the interval.

**Arms:** treatment = learned box `feedback_lr=0.5`; control = learned box
`feedback_lr=0.05` (the registered default). Fixed-n: every seed runs before
the interval is read.

**Result (2026-12-02, 10,200 s = 2 h 50 min):**

| Arm | Seed 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| control `feedback_lr=0.05` | 0.8991 | 0.7532 | 0.8873 | 0.8043 | 0.8861 |
| treatment `feedback_lr=0.5` | 0.8545 | 0.5183 | 0.6807 | 0.8235 | 0.8270 |

- mean diff (treatment − control) = **−0.1052**,
  CI [−0.1912, −0.0220], p = 0.046, dz = **−0.9566**.
- Verdict: **coordinate** — the learned inverse at `feedback_lr=0.5` is
  *inferior* to the default at full training. The H2 20-step lead was a
  short-horizon transient, not a claim.
- Artifacts: `results/todo114/rung3_claims.json`;
  `logs/t114_h3_claim_1796233285.log`.

**Gate:** `uv run comp gate breadth` exits 0 (already green).

**Stop rule:** one verdict per claim (`claim` / `coordinate` / `defect`);
`inconclusive` is a coordinate result, never a retry.

### H4 — Batch Rung 4: Hyperband under Total Budget — DEFERRED

**Deferred on H3:** the one rung-3 claim returned `coordinate`, so no arm has
a cleared claim and there is no population to halve. Start H4 when a future
rung-3 claim clears.

- **Arms:** credits that cleared rung 3 (currently none).
- **Fidelity ladder:** L0 (1 epoch) → L1 (5 epochs) → L2 (20 epochs).
- **Promotion:** top 1/3 each rung; minimum 3 configs promoted.
- **Budget accounting:** `experiments/<store>.run.json` per cell walltime.
- **Pruner:** `computronium.experiment.execution.policy` already declares
  `HyperbandPruner(min_resource=1, max_resource=50, reduction_factor=3)`;
  the batch wrapper is the remaining build.

## Gates & Pre-requisites

| Phase | Gate | Must Pass |
|-------|------|-----------|
| H1 | G0 + affected ladders | DONE (3 composition tests) |
| H2 | G0 + new box test | DONE (credit + lock tests 56 passed) |
| H3 | `uv run comp gate breadth` exits 0 + pre-registration | Done — coordinate |
| H4 | H3 claim + budget allocation | Deferred (no claim) |

## Acceptance Criteria

- [x] G0 stays green: composition slow suite 3 passed.
- [x] `comp gate breadth` exits 0 (17 error-aware credits).
- [x] `eligibility_prop` ladder confirmed or triaged (unconfirmed at seed 2).
- [x] `target_inversion` non-transpose box declared and measured (H2).
- [x] All rung-3 claims registered with a verdict (one claim: `coordinate`).
- [ ] Hyperband completes under the 500 GPU-hr budget (deferred: no rung-3 claim).

## Output Tracking

| Run | Axes | Box | Rung/Stop | Walltime | Gate Failures | Verdict | Fix Applied |
|-----|------|-----|-----------|----------|---------------|---------|-------------|
| H1 | `eligibility_prop`, delayed_cue | L0, 1 seed, `trace_decay=0.9` | confirm seed 2 | <1 s | none | unconfirmed (0.0859 < 0.1) | coordinate result |
| H1 | `target_inversion`, mnist | L0, 1 seed, `feedback_scale=0.01` | confirm seed 2 | <1 s | none | confirmed (0.1141 > 0.106) | transpose box |
| H2 | `target_inversion`, mnist | L0, 20 steps, learned inverse | 3 rungs + confirm | <2 s | none | clears (0.1453 / 0.2063) | `learned_feedback` + DTP |
| H3 | `target_inversion`, mnist | L2, 50 epochs, 5 seeds | fixed-n, 2 arms | 10,200 s | none | `coordinate` (mean diff −0.1052, dz −0.9566, p 0.046) | learned inverse inferior at full training |
