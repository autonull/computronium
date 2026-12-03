# TODO118 — The fixed-inverse claim against `gradient` at matched boxes

## Context

TODO115 P6 cleared the fixed random inverse against the **transpose** walk
(`+0.6316` mean difference, `dz +23.85`, control 0.2699, treatment 0.9015). The
census after that store still reports no L2 mechanism ladder: the next candidate
is `gradient` at `geometry.hidden_dim=256`, `mechanism_readable=false`.

TODO117 then ran the missing rung 0–2 path on a box. The next *claim* is the one
the census cannot see: the fixed inverse against **`gradient`** at matched boxes
(the declared base box changed, not the knob). It was never registered — the P6
registration names the transpose walk as its control, not `gradient`.

## Goal

One pre-registered, fixed-n claim: `target_inversion` with
`credit.fixed_random_inverse=true` at `feedback_scale=0.01` versus `gradient` at
the matched base box, L2/20, five seeds per arm.

A pilot precedes it: one seed per arm at L0 (1 epoch) and L1 (5 epochs), same
boxes. A non-positive L1 direction records a coordinate and does not launch the
claim. The registration is committed **before** the first claim seed; `n_max=5`,
no peeking, `min_d=0.8`, `alpha=0.05`.

**Outcome (2026-12-03).** The pilot is **negative**: the fixed inverse is worse
than `gradient` at matched boxes, so the claim is **not launched** and no
registration is written (a margin committed after the pilot is post-hoc).

```text
L0: control 0.9597, treatment 0.7206, direction −0.2391
L1: control 0.9779, treatment 0.8725, direction −0.1054   (209.4 s/cell pair)
verdict coordinate; projected claim 4189 s; defects 0
```

The P6 claim (fixed inverse vs the **transpose walk**) stands: `+0.6316` at
L2/20. Against `gradient`, the fixed inverse is a coordinate. Both arms
measured; the runner printed "keeping the reference rung (kernel step failed)"
for the gradient reference rung, which did not enter either number.

## Work Blocks

### P0 — Facts, no GPU (minutes)

- `compose_box` for both boxes: treatment (`target_inversion`, fixed inverse) and
  control (`gradient`) are composed, not refused.
- The treatment's law reads `fixed_random_inverse`; the control's reads nothing.
  `refuse_phantom_knob` must accept the treatment (the law reads the knob).
- Price from the box it will run: `claim_price_seconds` at L2/20 × 2 arms × 5
  seeds.

Gate: `tests/unit/experiment/test_matched_boxes.py` — both boxes compose, the
treatment reads its switch, the boxes differ only in `credit` + switch, and the
price is the measured L1 cell projected to L2.

**Landed.** `refuse_phantom_box` in `claim_box.py` (both boxes compose, the
pair differs, each differing `credit.*` knob is in the treated law's `reads`).
Both candidate boxes compose; `credit.learned_feedback=false` is *not* read by
the fixed inverse and was removed from the treatment box (it would repeat the
control).

### P1 — The pilot: direction at L0/L1 (≈4 min GPU)

`scripts/probes/batch_matched_pilot.py` runs both boxes at L0/L1, one seed per
arm, and writes direction, paired difference, price, and a verdict:
`positive` (L1 > 0) launches the claim; `coordinate` (≤0) refuses it; `defect`
(a cell failed) refuses it. Exit 0/2/1.

Gate: `tests/unit/experiment/test_matched_pilot.py` — a negative direction is a
coordinate, a failed cell a defect, and the pilot refuses a control box the
treatment's law does not match.

### P2 — Pre-register before the first seed

**Not launched.** The L1 direction is negative (P1), so the pair records a
coordinate; a registration written now would be post-hoc and cannot carry a
claim. The tool is in place for the next mechanism claim.

`EffectSizeRegistration` for the pair, committed *before* the claim:
metrics `val_acc`, `min_d=0.8`, `alpha=0.05`, `min_seeds=5`, box = treatment
box (the registration refuses a re-boxed claim by name).

Gate: the registration file parses, its box matches the treatment box, and a box
mismatch returns a named refusal.

### P3 — The claim: ten cells, fixed-n

**Not launched.** No cell was spent: a negative pilot does not become a claim.

Run five paired seeds per arm at L2/20 against the registration. The verdict is
`claim` only if the paired CI clears `min_d` in the registered direction; else
`coordinate`. No early stop.

Gate: the claim JSON carries per-seed cells, mean, CI, min/max, spread,
`box_mismatch=None`, five progress lines and five stored records.

### P4 — Record, then handoff

Write the verdict where the mechanism lives (the claim's docstring or identity
card, not only in the log), update this file, and commit. A claim that does not
clear is a coordinate, not a failed claim; a claim within 1σ of its threshold is
`marginal` and is re-measured, not met.

**Landed.** `refuse_phantom_box` and the matched pilot mode are committed; the
coordinate is recorded here and in `TODO115.md`.

### P5 — The leftover capability: the dual step's ceiling (landed)

`pc_alm`'s `dynamics.beta` is unbounded: P9 measured 0.5 and 0.2 non-finite at
settle step 29 and 0.05 completing, so the default 0.5 was a defect that could
only be discovered as NaN. The declared space now refuses `beta >= 0.2` by name
(`PC_ALM_BETA_CEILING`), and the factory's default is the measured completing
value 0.05 instead of the diverging 0.5. The bracket `(0.05, 0.2)` stays
untested and is not a claim.

Gate: `tests/property/test_ladder_record_lock.py::test_a_pc_alm_dual_step_above
_its_ceiling_is_refused` — the ceiling and 0.5 are refused with "stability
ceiling", 0.05 is legal; the generated pc_alm invariants stay finite.

## Remaining Work Collected

- The matched pair is a **coordinate**; do not rerun it as a claim. The P6 claim
  is against the transpose walk, not `gradient`.
- The `pc_alm` ceiling is a **capability**, not a claim: `beta` 0.2/0.5 are
  refused by name and the default is 0.05.
- The next mechanism claim must change a *different* declared axis (a new
  mechanism), and it needs its own plan and a positive pilot before any cell.
- Rung-3 cells are spent only on a positive pilot with a committed
  registration; nothing in this plan owes a cell.
- Hygiene (card lock, NaN naming) stays the round-close pass.

## Acceptance Criteria

- [x] Both boxes compose and the pair differs by the declared switch.
- [x] The pilot reports direction and price at L0/L1.
- [x] A non-positive L1 direction stops before pre-registration.
- [x] Verdict, price and the negative direction are recorded and committed.
- [x] A `pc_alm` dual step at or above its measured ceiling is refused by name
      and the factory default is the completing value.

## Budget

- P0: seconds, CPU.
- P1: 2 levels × 2 arms × one seed ≈ 4 cells; **measured** 37.1 s (L0) +
  209.4 s (L1) = 4.1 min on one GPU.
- P3: not run (negative pilot); a claim would be 10 cells at L2/20 ≈ 52 min.

## Do not

- Do not rerun the P6 or P7 boxes (already claimed).
- Do not claim from the pilot: the pilot is another box.
- Do not stop the fixed-n claim early or report its CI as sequential.
- Do not re-box between the pilot and the claim.

## Gates

| Phase | Gate | Status |
|-------|------|--------|
| P0 | rung 0 for both matched boxes | PASS (6 tests) |
| P1 | pilot direction and price | PASS (coordinate: L1 −0.1054, 4.1 min) |
| P2 | registration committed before the first seed | NOT LAUNCHED (negative pilot) |
| P3 | 10-cell claim at the registered box | NOT LAUNCHED (no cell spent) |
| P4 | verdict recorded, handoff updated | PASS |
| P5 | `pc_alm` dual step ceiling refused; default 0.05 | PASS (1 lock + generated invariants) |

## First Steps

```bash
uv sync --dev --all-extras
uv run python -c "import optuna, scipy, torchvision, pytest"

# P0, seconds
uv run python -m pytest tests/unit/experiment/test_matched_boxes.py -q
uv run python -m pytest tests/unit/experiment/test_matched_pilot.py -q

# P1, ≈4 min GPU
uv run python scripts/probes/batch_matched_pilot.py \
    --treatment-box configs/candidate_boxes/todo118_target_inversion_fixed_inverse.json \
    --control-box configs/candidate_boxes/todo118_gradient_matched.json \
    --device cuda --out results/todo118/pilot_fixed_inverse_vs_gradient.json
```
