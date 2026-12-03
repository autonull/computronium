# TODO117 — Make the system refuse bad boxes (post-TODO115)

## Context

TODO115 was a long plan. Its plan-level lessons are already law (claim
hardening, direction before claim, one heartbeat per cell). This plan is about
the *system*: five defects that the same session hit are still open, and each
one cost evidence or hid a result. All five are static — no GPU cell is
needed to close them.

**Measured defects (2026-12-03).**

| # | Symptom (measured) | Root cause |
|---|---|---|
| D27 | A hand-declared box composed `pc_alm` × `instantaneous` and returned no pseudo-gradient: two identical arms, the P5 phantom class (TODO115 P8) | `compose_configs` never consults the declared space's availability rules for a box; the space refuses that pairing and composition does not |
| D28 | `credit.beta` at 0.05/0.5/5.0 gave byte-identical L0 cells (0.4341) — a phantom knob survived the pilot guard and dry runs (TODO115 P8/P9) | one law, two declarations; composition *warned* on the mismatch instead of refusing it |
| D29 | `for_axis` filters box params to the accepted list, so a retired or mistyped knob is silently dropped and the box measures the control | the filter is the only reader of a box's params; nothing names what it dropped |
| D30 | `comp gate breadth` printed `unreadable stores: 1` for a store that was *locked* by a running claim, and still passed | a concurrent writer is read as a corrupt store; the gate cannot be trusted while a cell runs |
| D31 | `docs/IDENTITY_CARDS.md` was stale at HEAD; the drift lock reported 31 drifted lines for one stale row | the lock walks a stripped subsequence, so the first mismatch cascades; drift is invisible per commit |

**Cost already paid.** D27 wasted two cells (P5). D28 wasted four (P8/P9).
D30 means a gate cannot be run during a claim — so the longest, most
expensive cell is the least supervised. D31 means a card can be wrong for
many commits without a red test.

## Goal

Every box the repository is about to spend a cell on is *composed and
refused* before the launch, not only after it. A gate runs beside a claim. A
card cannot drift. All checks are static: seconds, no GPU, no store write.

## Work Blocks

### P1 — A box check that composes (`comp cell`)

Add one subcommand: `uv run comp cell --box <box.json|--json ...>`. It must:
compose the box through `compose_configs`, print the six axes, the derived
params, the law's `reads`, and the dropped params a box declared that no
accepted list carries; exit 0 legal, 1 refused, 2 undeclared (a knob dropped).
`--dry-run` is not a second path: the check *is* the dry run.

Gate: `python -m pytest tests/unit/experiment/test_cell_check.py` covers a
legal box, a phantom pairing (D27), a dropped param (D29), and a derived
param (the `pc_alm` dual scale).

### P2 — Composition consults the declared space

`compose_configs` refuses a coordinate the space does not allow: the pair
predicates in `seed_registries.py` become one check, evaluated against the
composed coordinate (`comp cell` is the same call). A hand-declared box that
the sampled space would never produce is a refusal, not a cell.

Gate: the D27 box (`pc_alm` × `instantaneous`) is refused with the space's
own message; `tests/composition/test_legal_space_composes.py` keeps passing.

### P3 — A second declaration is refused, never warned

Every "N matching" soft validator becomes a refusal or is deleted: a box names
one value, the law derives the rest (D28 is the pattern). `SystemConfig`
keeps a single list of derived knobs, and the compose layer is the only place
they are derived.

Gate: `pyright` + one test per derived pair; `ruff` catches a validator that
warns where it should refuse (`grep -n "warnings.warn" system.py` has no
duplicate-declaration case left).

### P4 — The gate reads a busy store as busy

`comp gate breadth` (and every store reader) distinguishes `busy` (a writer
holds the lock) from `unreadable` (a corrupt or missing store): exit 2 for
busy, and never count a busy store as assessed. The claim runner writes
`experiments/<name>.duckdb` and the gate runs beside it, so this is the
common case, not the corner.

Gate: a test opens a store, holds the write lock, and asserts the gate
returns `busy` and exit 2 — not `unreadable` and 0.

### P5 — The card lock compares row by row

`test_identity_cards_drift_lock.py` keys the generated cards by name and
compares each row, so one stale row reports one path and a name. Add the
lock to the per-commit list in `AGENTS.testing.md` (it is seconds), and to
`AGENTS.md`'s "Rules are enforced by tooling".

Gate: a deliberately stale row reports exactly one drifted name; the real
document passes.

### P6 — A cell failure names its mechanism

The runtime error that killed both L1 arms read `NaN/Inf detected in
activations (pc_alm compiled) at step 29`. It must carry the layer index, the
largest \|act\|, the step's scale (`lr`, `beta`), and the settle's path
(eager/compiled). The declared bound (P9's ceiling) is a compose-time refusal,
so this message only serves the *undeclared* case.

Gate: a unit test forces a NaN and asserts the message names the layer and
the scale.

### P7 — A claim is priced from the cell it will run

P6 and P7 both projected the claim from the *pilot's last level* (5 epochs)
and measured 3.9–4.0× that (`831.7 → 3355 s`, `797.8 → 3120.6 s`). The
projection is `cell_price(claim fidelity) × arms × seeds`, and the pilot's
price at the claim's fidelity is a measured anchor, not an extrapolation.

Gate: `batch_claim_pilot.py` prints the projected price and a test pins the
arithmetic to a fixed cell price (`claim_price_s == cell_price × arms ×
seeds` at the claim's fidelity).

### P8 — Add the cost model to the plan template

Every plan that spends a cell carries a `Budget` line with the *measured*
price of the cell it will run, and the projection's error is recorded when a
claim lands. The two 4× misses above are the evidence for the rule.

Gate: `python -m pytest tests/unit/test_plan_templates.py` — or, because a
plan is prose, a checklist row in `AGENTS.experimenting.md`.

## Remaining Work Collected

- D27–D31 are open; P1–P7 close them.
- P1 and P2 are the same call: build `comp cell` on the composition path,
  then make composition refuse the space's illegal pair. Do not write a second
  legality table — P2 is the check P1 runs.
- The `pc_alm` claim is blocked by design: its knob is a stability axis
  (TODO115 P9). The next *science* claim is `local_goodness readout_error`,
  after P1–P3 exist, so its box is composed before a cell is spent.
- The `target_inversion` fixed inverse vs `gradient` matched-box comparison
  is still the highest-value claim in the corpus and is *not* in this plan:
  it needs cells, not system work.

## Acceptance Criteria

- [ ] `comp cell --box b.json` composes a box, prints derived and dropped
      params, and exits 0/1/2.
- [ ] The D27 box is refused by composition with the space's own rule.
- [ ] No soft validator warns on a second declaration; each is derived or
      refused.
- [ ] A locked store is `busy`, exit 2, and is not counted as assessed.
- [ ] The card lock reports one drifted name per stale row.
- [ ] A NaN cell names the layer, the largest \|act\| and the step's scale.
- [ ] The claim projection uses the claim's fidelity price.
- [ ] Every new check is seconds and GPU-free.

## Gates

| Phase | Gate | Status |
|-------|------|--------|
| P1 | `test_cell_check.py` (legal, phantom, dropped, derived) | pending |
| P2 | D27 box refused; `test_legal_space_composes.py` green | pending |
| P3 | derived-pair tests + no duplicate-declaration warning left | pending |
| P4 | busy-vs-unreadable store test (exit 2) | pending |
| P5 | one stale row → one reported name | pending |
| P6 | NaN message names layer and scale | pending |
| P7 | projection arithmetic pinned to a fixed price | pending |
| P8 | the plan template carries a measured budget line | pending |

## Budget

- P1–P8 are static: a test suite run is seconds to a minute. No GPU cell,
  no store write, no claim.
- The measured cell prices this plan uses as anchors: pilot L1 79.8 s,
  claim L2/20 cell 312.1 s (TODO115 P7).

## First Steps

```bash
uv sync --dev --all-extras
uv run python -c "import optuna, scipy, torchvision, pytest"

# the five defects, reproduced statically
uv run python scripts/probes/pc_alm_wiring.py         # D27: no update at wrong dynamics
uv run python -m pytest tests/property/test_identity_cards_drift_lock.py -q   # D31
uv run comp gate breadth                               # D30: read the busy line

# after P1
uv run comp cell --box configs/candidate_boxes/todo115_pc_alm_beta.json
```

## Fresh-session handoff (2026-12-03, planned)

**State.** TODO115 (P1–P9) is complete. Its science is narrow: the
frozen-inverse family is settled (transpose 0.27; random 0.9015 and polar
0.8981, both claims), H4 is a `feedback_scale` plateau, `surrogate
credit_norm=rms` is a coordinate, and `pc_alm` is a bracketed defect (its
`beta` is a stability axis; the divergence is the unbounded dual step).
This plan closes the five *system* defects that session hit.

**First action.** Read D27–D31 above, then P1. The five defects reproduce in
seconds with the three commands above; do not spend a cell to see them.

**Read.** `TODO115.md` (P8, P9), this file, `AGENTS.experimenting.md`
(defect triage + claim hardening), `computronium/experiment/kernel/compose.py`
(`compose_configs`), `computronium/experiment/schema/harvest.py`
(`for_axis` drops unknown params), `computronium/experiment/schema/
seed_registries.py` (the space's pair rules),
`computronium/experiment/execution/claim_box.py` (`refuse_phantom_knob`),
`computronium/ontology/system.py` (`_validate_beta_matching_pc_alm`),
`tests/property/test_identity_cards_drift_lock.py`.

**Do not.** Do not overwrite TODO116 (H4, complete). Do not rerun the
TODO115 settled boxes. Do not write a second legality table: P1 and P2 are
one path.

**Next.** After P1–P3, compose the `local_goodness readout_error` box before
a cell, then pilot it; the matched-box `target_inversion` vs `gradient`
comparison is the claim after that.
