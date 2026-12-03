"""TODO116 — H4: Hyperband over the cleared fixed-inverse credit (post-TODO115)
## Context
TODO115 P6 cleared its pre-registered claim: the fixed random inverse beat
the transpose walk at L2/20 (`mean_diff +0.6316`, `dz +23.85`, box matched).
H4's gate therefore opens, but its "arms = credits that cleared rung 3"
population is one credit — below its own floor of three promoted configs.
This plan reads an arm as a configuration of that credit: its declared
primary knob `credit.feedback_scale` (the `target_inversion` row's knob in
`PRIMARY_KNOBS`). A bracket verdict is a configuration and a cost, never a
mechanism claim: HPO answers "which value", the P6 claim answered "does the
mechanism work".
## Goal
A pre-registered Hyperband bracket under a total budget: successive halving
over one fidelity ladder, the promotion rule and the budget fixed before the
first cell, and per-rung budget accounting. The scheduler is tested without
a GPU; only the pilot spends one.
## Work Blocks
### P1 — Bracket scheduler — DONE 2026-12-03
`computronium/experiment/execution/hyperband.py`:
- `HyperbandBracket` carries arms, rungs, declared prices, total budget,
  reduction factor and promotion floor; `from_dict` reads the committed
  pre-registration and validates it.
- `run_bracket` promotes the top `max(floor, ceil(n/rf))` measured cells
  each rung, refuses a cell whose declared price would overrun the budget,
  and returns per-rung cells, promotions, cost, remaining budget and the
  best measured cell at the highest completed fidelity.
- A defect cell is not promoted; a rung with no measured cell stops the
  bracket as a defect. The budget stop is its own status, not a defect.
Tests (`tests/unit/experiment/test_hyperband.py`): promotion counts,
budget stop before an overrun, defect stop, floor promotion, frozen
pre-registration, unpriced rung, non-increasing rungs, unique names.
Gate: 9 passed in 4 s.
The claim runner's record/progress writers moved to
`computronium/experiment/execution/streams.py`; the bracket and claim
runner share one writer each (no second sink).
### P2 — Pre-registration
`configs/preregistrations/h4_fixed_inverse_feedback_scale.json`: nine
`feedback_scale` arms across the declared log domain `[1e-3, 10]`, rungs
L0/L1/L2 at 1/5/20 epochs, top 1/3 with a floor of 3, and a total budget
of 3600 s. Prices are the P6 measured cell costs with margin:
L0 30 s, L1 120 s, L2 450 s (worst case 1980 s).
Committed before the first cell.
### P3 — Real bracket
`scripts/probes/batch_hyperband.py` reads the pre-registration, evaluates
each arm through `_measure` at the rung's fidelity/epochs, writes every cell
record once and one JSONL progress line per cell, and writes
`results/todo116/hyperband.json` with the best configuration and cost.
A dry run checks the schedule only; the real bracket is the cell.
Gate: the bracket JSON names the best arm, per-rung cost and remaining
budget; no cell exceeds the budget.
### P4 — Verdict and handoff
Record the best `feedback_scale`, the cost and the next step in this plan
and in `TODO115.md`'s P6 handoff. The bracket does not re-open the P6
mechanism claim: HPO is a configuration result at the cleared box.
## Gates
| Phase | Gate | Status |
|-------|------|--------|
| P1 | scheduler tests | PASS (9 tests, 4 s) |
| P2 | pre-registration committed before the first cell | PASS (committed 2026-12-03) |
| P3 | real bracket: best arm, cost, budget met | pending |
| P4 | plan updated with the configuration result | pending |
## Budget
- Scheduler tests: seconds, CPU only.
- Bracket: 9 L0 + 3 L1 + 3 L2 cells = 15 cells; declared 1980 s
  worst case and 3600 s total. P6 measured 18/83/335 s per cell.
## First Steps
```bash
uv run python -m pytest tests/unit/experiment/test_hyperband.py -q
uv run python scripts/probes/batch_hyperband.py \
    --prereg configs/preregistrations/h4_fixed_inverse_feedback_scale.json \
    --device cuda
```
