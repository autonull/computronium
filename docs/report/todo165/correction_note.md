# Correction Note: TODO165 Record Reclassification

**Date:** 2026-12-22
**Code Version:** 02c2608b04913def
**Plan:** TODO166 Pass 0 preflight

## Issue

TODO165 previously labeled the following rung-3 results as "negative" / "resolved as false positives":

| Task | Primitive | Previous Label | SEC Correct Classification |
|------|-----------|----------------|----------------------------|
| cartpole | lazy (dynamics) | negative | **inconclusive coordinate result** |
| citeseer | noisy (substrate) | negative | **inconclusive coordinate result** |
| dvs_gestures | energy_minimization (dynamics) | false positive | **unattributed coordinate result** |

## SEC Rationale

Per `AGENTS.experimenting.md` SEC methodology:

> **Power gate.** A null is a negative only when `MDE <= margin`; otherwise it is an **unattributed / inconclusive coordinate result** — report the effect, CI, MDE, margin and the n required for 80% power, and keep the mechanism open.

> **n_max pre-registration.** If the formula gives > 50, run at the cap 50 and report the n required; an interval that does not clear the margin is a coordinate result, not a negative.

### cartpole lazy
- Rung 3 ran at `n_max = 59` (capped from required n ≈ 539)
- Effect: d = 0.104, MDE > margin
- **Classification:** Inconclusive coordinate result — mechanism stays open
- Next step: defect probe, better knob, or higher-n design

### citeseer noisy
- Rung 3 ran at `n_max = 79` (capped from required n ≈ 451)
- Effect: d = 0.113, MDE > margin
- **Classification:** Inconclusive coordinate result — mechanism stays open
- Next step: defect probe, better knob, or higher-n design

### dvs_gestures energy_minimization
- Earlier TODO161 measurement (0.15) was at different code version
- Current ladder: d = 0.000 at n_max ≈ 6
- **Classification:** Unattributed coordinate result (version drift or fluke) — mechanism stays open
- Next step: consistent rung-2 ladder at current version; document discrepancy

## Correction Actions

1. **TODO165.md** checklist updated (lines 126, 149) to reflect correct classification
2. **This note** recorded in `docs/report/todo165/correction_note.md`
3. **TODO166** carries these mechanisms forward as open — no verdicts closed
4. **No measurement** for these in TODO166 panel (they are below-bar tasks, deferred)

## Binding Rule for TODO166

> A failure is a defect or a hyperparameter, never a verdict, until the system is clean and the power is adequate. A low cell is a defect probe first.

---

*This correction is binding for all subsequent work in TODO166 and future plans.*