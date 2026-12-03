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
### P2 — Pre-registration — DONE 2026-12-03
`configs/preregistrations/h4_fixed_inverse_feedback_scale.json`: nine
`feedback_scale` arms across the declared log domain `[1e-3, 10]`, rungs
L0/L1/L2 at 1/5/20 epochs, top 1/3 with a floor of 3, and a total budget
of 3600 s. Prices are the P6 measured cell costs with margin:
L0 30 s, L1 120 s, L2 450 s (worst case 1980 s).
Committed before the first cell.
### P3 — Real bracket — DONE 2026-12-03
`scripts/probes/batch_hyperband.py` reads the pre-registration, evaluates
each arm through `_measure` at the rung's fidelity/epochs, writes every cell
record once and one JSONL progress line per cell, and writes
`results/todo116/hyperband.json` with the best configuration and cost.
A dry run checks the schedule only; the real bracket is the cell.
Result: completed, 15 cells and 15 progress lines, spent 1704.7 s of
3600 s (walltime 1736.8 s; 1895.3 s remaining). No cell was refused and
no cell stopped the bracket.
### P4 — Verdict and handoff — DONE 2026-12-03
The bracket does not re-open the P6 mechanism claim: HPO is a
configuration result at the cleared box.
## Result
| Rung | Cells | Promoted | Best val_acc |
|------|-------|----------|--------------|
| L0/1 | 9 | 1, 10, 3.16228 | 0.8971 |
| L1/5 | 3 | 1, 10, 3.16228 | 0.9098 |
| L2/20 | 3 | 1, 10, 3.16228 | 0.9051 |

Best configuration: `credit.feedback_scale=1` at L2/20, val_acc 0.9051.
It is **not** measured better than `3.16228` or `10`: the three tie
exactly at every rung, and the declared arm order breaks the tie, so `1`
is the first tied arm. The plateau is consistent with the declared
per-parameter clip (`grad_clip=1.0`): every scale at or above 1 saturates
it and produces the same update. Below 1 the L0 ladder rises
monotonically: 0.001 0.1606, 0.00316 0.3762, 0.01 0.7206, 0.0316
0.8620, 0.1 0.8887, 0.3162 0.8959.
The P6 claim box's `feedback_scale=0.01` sits below the plateau but its
mechanism claim stands at its own box. The bracket's verdict is a
configuration plateau, never a mechanism claim.
## Gates
| Phase | Gate | Status |
|-------|------|--------|
| P1 | scheduler tests | PASS (10 tests, 4 s) |
| P2 | pre-registration committed before the first cell | PASS (committed 2026-12-03) |
| P3 | real bracket: best arm, cost, budget met | PASS (15 cells; 1704.7/3600 s) |
| P4 | plan updated with the configuration result | PASS (plateau recorded) |
## Budget
- Scheduler tests: seconds, CPU only.
- Bracket: 9 L0 + 3 L1 + 3 L2 = 15 cells; declared worst case 1980 s
  and 3600 s total. Measured 1704.7 s (L0 15.8–24.8 s, L1 97.1–193.0 s,
  L2 354.9–413.7 s).
## First Steps
```bash
uv run python -m pytest tests/unit/experiment/test_hyperband.py -q
cat results/todo116/hyperband.json   # local, gitignored
# The bracket is done. Do not rerun it: the plateau is the clip.
```
## Fresh-session handoff (2026-12-03, TODO116 closed)
**State.** H4 is complete: the bracket ran 15 cells and spent 1704.7 s of
3600 s. Its best is `feedback_scale=1` at L2/20 (0.9051), tied exactly with
`3.16228` and `10` at every rung; the tie is the declared per-parameter
clip (`grad_clip=1.0`). This is a configuration plateau, not a mechanism
claim. There are no active jobs.
**First action.**
```bash
uv sync --dev --all-extras
uv run python -c "import optuna, scipy, torchvision, pytest"
cat results/todo116/hyperband.json   # local, gitignored
```
**Read.** `TODO116.md`, `TODO115.md` (P6 and its handoff),
`computronium/experiment/execution/hyperband.py`,
`computronium/experiment/execution/streams.py`,
`scripts/probes/batch_hyperband.py`, and
`configs/preregistrations/h4_fixed_inverse_feedback_scale.json`.
**Do not rerun.** The bracket's plateau is the clip; a rerun would spend
another 1704.7 s to re-measure it. The P6 `fixed_random_inverse` box and the
`surrogate credit_norm=rms` box remain settled. The next scientific work is
a new mechanism, not another configuration of this box.
**Artifacts.** `results/` and `*.duckdb*` are gitignored; this plan carries
the numbers. A fresh session that needs an artifact must read it locally.
