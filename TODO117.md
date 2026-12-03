# TODO117 — One command that begins a fair run (post-TODO115)

## Context

`AGENTS.experimenting.md` makes rungs 0–2 **mandatory** for a new rule or a new
composition: wired → trains → viable across its knob. The repository cannot run
that ladder today for a *claim box*:

- rung 0 is ad-hoc: TODO115 P8 spent three hand-written probes
  (`pc_alm_wiring`, `pc_alm_divergence`, `credit_coverage`) to answer "is the
  law wired?";
- rung 1 is the *claim's* fidelity pilot (`batch_claim_pilot.py`), not a
  ladder: it runs two arms at L0/L1 and reports a direction;
- rung 2 has no entry path: `sec_ladder.run_ladder` exists and has a lock
  (`tests/property/test_ladder_record_lock.py`), but it ladders the *declared
  primitive surface* (spec rows), never a claim box;
- rung 0 can be skipped: a box composes a pair the declared space forbids
  (TODO115 P8: `pc_alm` × `instantaneous` returned no update) and only the
  pilot's knob guard catches knobs, never pairings, never dropped params;
- the gate cannot run beside the cell: `comp gate breadth` read a **locked**
  store as `unreadable stores: 1` and still passed during TODO115 P7's claim;
- the ladder's knob is an axis-level table (`LADDER_KNOBS["credit"]` starts at
  `feedback_scale`), so a new rule can be laddered on a knob its law does not
  read — the same shape as TODO115 P8's inert `credit.beta`.

Each of these was paid for with cells: P5's phantom pair (2 cells), P8's inert
knob (4 cells), P7's claim priced 4× low (3120 s vs 797 s projected). The
ladder is the fairness mechanism; where it is missing, the run is not fair.

## Goal

One GPU-free-or-cheap entry path that takes a **box** through rungs 0–2 and
refuses it when it cannot be fair, plus the three checks that make each rung
honest. Static work first; the only cells are the ladder's own.

**Definition of done:**

```bash
uv run comp ladder --box configs/candidate_boxes/<box>.json --device cuda
# rung 0  static: compose, refusals, derived/dropped params, non-zero update
# rung 1  one L0 cell (1 epoch, 1 seed) — does it train?
# rung 2  3 knob points at L1, 1 seed each + 1 confirmation seed at the best
# emits one ladder record per rung; prices rung 3 from the claim's own fidelity
```

A phantom box is refused in seconds; the ladder completes on one GPU in
≈8 min; rung 0 runs CPU-only.

## Work Blocks

### P1 — `comp ladder`: the box entry path for rungs 0–2

`computronium/experiment/sec_ladder.py` already has `run_ladder` (3 points ×
`LADDER_FACTORS`, one confirmation seed, a `LadderRecord`, a lock). Wire it to
a *box*: derive the base coordinate with `coordinate_for_box`, pick the knob
from the law (P3), and run rungs 0→1→2 in order, stopping at the first
definitive outcome. Rung 0 is the static check (P2) — no cell.

A facade command `uv run comp ladder --box b.json [--knob k --values a,b,c]`
prints the rung, its verdict, and its cost, and writes the ladder record to
the store the caller names. One sink, not a second writer.

Gate: `python -m pytest tests/unit/experiment/test_ladder_box.py` — a box whose
law is unwired stops at rung 0 with a defect; a wired box climbs; a box with
an unread knob is refused; `test_ladder_record_lock.py` keeps passing.

**Landed.** `rung_zero` and `run_box_ladder` in `sec_ladder.py`;
`comp ladder` in `surface/_cli/_ladder.py` (`--box/--knob/--values/--out`);
rung 3 is `_claim_price` (P5). A derived knob's source (`dynamics.beta` for
`pc_alm`) is the rung-2 fallback when the law declares no knob itself. Exit:
0 tuned/unimplemented, 1 defect, 2 refusal.

### P2 — Rung 0 is composition, not a probe script

`compose_configs` must answer rung 0 for a hand-declared box:

- **pairing**: refuse a coordinate the declared space forbids (the
  `seed_registries.py` pair rules evaluated on the box), so
  `pc_alm` × `instantaneous` is a refusal with the space's own message;
- **dropped params**: `for_axis` reports the keys it filters, and composition
  refuses a `params` key that no accepted list carries (a retired or mistyped
  knob today measures the control silently);
- **derived params**: one list of derived knobs, printed by the check
  (`pc_alm`'s dual scale is the first: `credit.beta` from `dynamics.beta`).

Gate: `tests/unit/experiment/test_box_refusal.py` — the D27 box, a box with a
dropped key, and a box with a derived key; `test_legal_space_composes.py` and
the full legal-space lock stay green.

**Landed.** `compose_box` in `claim_box.py` (one `BoxComposition`): pairing
is `void_refusal` and `SystemConfig.validate` through `_compose_rejection`
(`dry_run=False`, so rung 0 pays one step); `for_axis` now reports dropped
keys (`dropped_for_axis`), `ActiveSpace.unknown` names keys no spec carries,
and `DERIVED_PARAMS`/`derived_params` in `compose.py` are the one derivation
table. Seeding is explicit: an unseeded registry answered "no rule" for D27.

### P3 — The ladder knob comes from the law

`ladder_knob` must return a knob the *primitive's* `reads` declares; an
axis-level fallback (`LADDER_KNOBS["credit"]`) is a second table and is
deleted where a `reads` exists. A primitive with no readable numeric knob is
`unimplemented` with the knob it would need — the existing verdict — not a
silent `feedback_scale` ladder.

Gate: `tests/property/test_ladder_record_lock.py` gains one case per credit
family: the returned knob is in `reads`, and `local_goodness` ladders
`readout_error` rather than `feedback_scale`.

**Landed.** The reads branch is the authority; a declared boolean is a
readable switch (`_knob_members`: off/on, never `factors × 0.0`), so
`local_goodness` ladders `credit.readout_error` 0/1. `LADDER_KNOBS` remains
only for laws that declare no `reads`.

### P4 — A gate runs beside a cell

Every store reader distinguishes **busy** (a writer holds the lock) from
**unreadable** (corrupt or missing): `comp gate ...` exits 2 on busy and never
counts a busy store as assessed. This is the common case, not the corner: the
gate exists to be run while a claim runs.

Gate: a test holds the write lock on a store and asserts the gate reports
`busy` and exit 2; a corrupt file still reports `unreadable`.

**Landed.** `_gates._breadth_corpus` and `evidence.corpus.scan_corpus`
classify `is_lock_conflict(exc)` as busy; busy is never assessed. The gate
exits 2 on any busy store (JSON carries `busy`), and `CorpusCoverage` carries
`busy` separately from `unreadable`.

### P5 — Price a rung from the rung it will run

`batch_claim_pilot` projects the claim from its *last* pilot level (5 epochs);
TODO115 P6 and P7 both measured 3.9–4.0× that (`831.7 → 3355 s`,
`797.8 → 3120.6 s`). The projection is `cell_price(claim fidelity) × arms ×
seeds`; the pilot's price at the claim's fidelity is the anchor.

Gate: a test pins the arithmetic to a fixed cell price and the L1→L2 ratio.

**Landed.** `claim_price_seconds(cell_price_s, *, pilot_epochs, claim_epochs,
arms, seeds)` in `schema/registries.py`. The pilot anchors at its **measured
L1 cell** and scales to the box's claim fidelity/epochs, instead of
`l1_price × 2 × seeds` (the L1→L2 ratio is 4.0). The ladder re-prices rung 3
from the best measured L1 cell once rung 2 runs.

### Hygiene (round close, not blocks)

- The card lock compares row by row, so one stale row reports one name; the
  subsequence walk reported 31. (TODO115 D31.)
- A NaN cell names its layer, the largest \|act\| and the step's scale.
  (TODO115 P9's message named only "step 29".)

These do not block fairness; they belong to the round-close hygiene pass.

## Remaining Work Collected

- P1–P5 are **implemented and gated** (2026-12-03). One path, no second
  legality table and no second knob table.
- Rung 3 (claim) is *not* in this plan: it is `batch_rung3_claims.py`, it is
  already pre-registered per claim, and it needs cells.
- The real ladder smoke **ran**: 5.2 min on an RTX 3080, rung 2 reached; no
  further measurement is owed inside this plan.
- The next *science* claim — `target_inversion` fixed inverse vs `gradient` at
  matched boxes, ≈52 min — is not in this plan either. This plan exists so
  that claim is composed before it is spent.
- `pc_alm` stays a bracketed defect (its `beta` is a stability axis); the
  fixture for P2 is that box. `comp ladder --box
  configs/candidate_boxes/todo115_pc_alm_beta.json` climbs rung 1 and ladders
  `dynamics.beta` (the derived source), so its rung 2 trisects the stability
  knob rather than a mechanism knob.
- Hygiene (card lock, NaN detail) stays the round-close pass: it does not
  block fairness.

## Acceptance Criteria

- [x] `comp ladder --box b.json` runs rungs 0/1/2 on one box and stops at the
      first definitive outcome (defect, coordinate, or ladder range).
- [x] The D27 box is refused by composition with the space's own rule.
- [x] A box key no accepted list carries is reported and refused.
- [x] The ladder knob is in the primitive's `reads`; a law with no readable
      numeric knob is `unimplemented`, not laddered on an axis table.
- [x] A locked store is `busy` (exit 2) and is not counted as assessed.
- [x] The rung-3 price is `cell_price(claim fidelity) × arms × seeds`.
- [x] Rung 0 is CPU-only seconds; the real GPU ladder on one box ran in
      5.2 min (rung 0 0.1 s, rung 1 19.9 s, rung 2 290.1 s), inside the
      ≈8 min projection.

## First ladders on a box (2026-12-03, RTX 3080)

| Box | Rung 0 | Rung 1 (L0) | Rung 2 (L1, best + confirm) | Verdict | Rung 3 price |
|---|---|---|---|---|---|
| `todo115_target_inversion_reconstruction` | composed | 0.0991 (29.5 s) | `feedback_scale` 0.1/1/10 → 0.2543 / 0.2543 | coordinate (`tuned`) | 16.8 s (table) |
| `todo117_local_goodness` (`readout_error`) | composed | 0.9656 (19.9 s) | off 0.9170 / on 0.9804 / confirm 0.9807 | coordinate (`tuned`) | 3815.3 s |

Both boxes stop at a coordinate: `target_inversion` is the settled P6/P7
family, and `local_goodness` is now a capability ladder — a milestone, not a
claim. `pc_alm`'s own box still stops at rung 2 (no `reads` declaration;
the derived `dynamics.beta` source ladders it).

## Gates

| Phase | Gate | Status |
|-------|------|--------|
| P1 | `test_ladder_box.py` (stops at rung 0, climbs, refuses) | PASS (6 tests) |
| P2 | `test_box_refusal.py` (pairing, dropped key, derived key) | PASS (6 tests) |
| P3 | knob ∈ `reads` for every credit family | PASS (2 tests in `test_ladder_record_lock.py`) |
| P4 | busy store → exit 2; corrupt store → unreadable | PASS (2 tests in `test_breadth_gate.py`) |
| P5 | projection arithmetic pinned at the claim fidelity | PASS (3 tests in `test_claim_price.py`) |

Suite run 2026-12-03: `tests/unit/experiment` +
`test_ladder_record_lock.py` + `test_family_boxes_compose.py` = 303 passed;
`test_corpus_coverage_lock.py` = 5 passed. `ruff format`/`ruff check` and
`pyright` on the changed files are clean.

## Budget

Anchors measured in TODO115: L0 cell 15.9 s (frozen inverse) and 51–95 s
(`pc_alm`); L1 cell 79.8 s; claim L2/20 cell 312.1 s.

- rung 0: seconds, CPU, for any box.
- rung 1: one L0 cell ≈ 16–95 s by credit.
- rung 2: 4 cells at L1 ≈ 320 s, plus the confirmation seed.
- the ladder end to end ≈ 8 min on one GPU for a frozen-inverse box.
- P1–P5 themselves: a test run, minutes; no GPU.

## First Steps

```bash
uv sync --dev --all-extras
uv run python -c "import optuna, scipy, torchvision, pytest"

# the newly landed path, reproduced in seconds
uv run python -m pytest tests/unit/experiment/test_box_refusal.py -q       # rung 0
uv run python -m pytest tests/unit/experiment/test_ladder_box.py -q          # rungs 0-2
uv run python -m pytest tests/unit/experiment/test_breadth_gate.py -q        # busy exit 2
uv run python -m pytest tests/property/test_ladder_record_lock.py -q         # knob ∈ reads
uv run python -m pytest tests/unit/experiment/test_claim_price.py -q         # price arithmetic

# one command: rung 0 refuses a phantom in seconds (exit 2)
uv run comp ladder --box /tmp/d27.json --device cpu

# the real ladder (needs a GPU for the ≈8 min projection)
uv run comp ladder --box configs/candidate_boxes/todo115_pc_alm_beta.json --device cuda
```

## Fresh-session handoff (2026-12-03, implemented)

**State.** TODO115 (P1–P9) is complete and narrow: the frozen-inverse family is
settled (transpose 0.27; random 0.9015 and polar 0.8981, both claims at
L2/20), H4 is a `feedback_scale` plateau (TODO116), `surrogate
credit_norm=rms` is a coordinate, and `pc_alm` is a bracketed defect — its
`beta` is a stability axis, bracketed to `[0.05, 0.2]`, and it has no
mechanism ladder at that box. TODO117 landed the missing rung 0–2 path so the
next claim is fair before it is spent; the first real ladders ran on an RTX 3080
(target_inversion 0.2543; local_goodness `readout_error` 0.9804), both coordinates.

**First action.** Run the seconds-scale gates above. P1–P5 are landed; do not
rebuild them.

**Read.** `TODO115.md` (P8, P9), this file, `AGENTS.experimenting.md` (rungs,
claim hardening, defect triage), `computronium/experiment/sec_ladder.py`
(`rung_zero`, `run_box_ladder`, `ladder_knob`, `_knob_members`),
`computronium/experiment/execution/claim_box.py` (`compose_box`,
`refuse_phantom_knob`), `computronium/experiment/kernel/compose.py`
(`derived_params`, `_dry_run_trainable`), `computronium/experiment/schema/
harvest.py` (`for_axis`, `dropped_for_axis`, `unknown`),
`computronium/experiment/schema/seed_registries.py` (the space's pair rules),
`computronium/experiment/surface/_cli/_ladder.py` (`comp ladder`).

**Do not.** Do not overwrite TODO116 (H4, complete). Do not rerun the TODO115
settled boxes. Do not write a second legality table or a second knob table:
P1–P3 are one path. Do not turn this into a claim: no rung 3 cell here.

**Next.** The local_goodness ladder is a coordinate (off 0.9170 / on 0.9804 /
confirm 0.9807 at L1, rung 2 `tuned`, 3815 s projected). The next *claim* is
`target_inversion` fixed inverse vs `gradient` at matched boxes (10 cells at
L2/20, ≈52 min). It is **outside this plan**: pre-register it first
(`scripts/probes/batch_rung3_claims.py`), then spend the cells. Do not run it as
another ladder — TODO117 has no rung 3 cell.

**Measurement closed.** The GPU ladder ran on one box (RTX 3080): rung 0 0.1 s +
rung 1 19.9 s + rung 2 290.1 s = 5.2 min, inside the ≈8 min projection.
