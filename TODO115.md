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

### P1 — Move reusable batch infrastructure out of probes

`scripts/probes/batch_runner.py` is reusable infrastructure with smoke tests
only. Move it to `computronium/experiment/execution/batch.py` and keep the
probe as a thin caller.

Tests (`tests/unit/experiment/test_batch_runner.py`):

- spec load, missing pilot price refuses;
- watchdog = multiplier × pilot;
- process-group kill leaves no orphan;
- red gate refuses the launch;
- result JSON names log, exit code and gate;
- a completed launch returns `done`.

Gate: `uv run python -m pytest tests/unit/experiment/test_batch_runner.py -q`
under 10 s.

### P2 — Per-cell records and heartbeat

- `batch_rung3_claims.py` must append each cell record to a store and write
  one JSONL progress line immediately. H3 currently returns only an end
  summary, so its 10 cells are absent from the corpus and the 3-hour run was
  opaque.
- `batch.py` must read the progress file and kill when its mtime is older than
  3× the measured cell price.
- The result payload carries `cells`, `seed_spread`, `min`, `max` and
  `box_mismatch`.

Gate: 1-epoch smoke writes 10 progress lines and 10 stored cells.

### P3 — Fidelity pilot runner

New `scripts/probes/batch_claim_pilot.py`:

- run one seed per arm at L0 (1 epoch) and L1 (5 epochs), as a fidelity
  ladder over the same box;
- write direction, paired difference and price to
  `results/todo115/pilot_*.json`;
- exit `coordinate` and skip the claim when the L1 direction is ≤0.

Cost: L0 ~43 s/cell, L1 ~215 s/cell; two arms ≈ 5 min.

Gate: the pilot names its own box and writes a direction; the claim reads the
pilot file before launch.

### P4 — Claim census

New `scripts/probes/claim_census.py`:

- read the corpus, keep legal measured cells at L2 and `n>=5`;
- compute headroom `val_acc - bar`, grouped by credit, family and knob;
- drop plateau rows (all rungs on one number) and cells without a declared
  knob;
- rank the remaining cells and write `results/todo115/claim_census.json`.

The W9 rungs were L0/20 steps; the census must re-measure or re-read at L2
before ranking. Existing bounds to re-check against the census:
`surrogate` 0.5109, `natural_gradient` 0.5547, `target_inversion` 0.1078.
Do not assume those numbers survive at L2.

Gate: census JSON names at least ten legal cells and one next candidate; run
`uv run comp gate breadth` after any new store.

### P5 — The next claim

Choose the census's top cell whose mechanism is readable and whose family
already has two breadth families. Run P3 first; run P2 only if P3 direction is
positive. H4 starts only after a claim clears.

Candidates, in order, subject to the census:

1. A credit with a large L0 headroom (`surrogate`, `natural_gradient`) whose
   knob is declared and whose L2 cell has not been measured.
2. `eligibility_prop` `trace_decay` on a family other than `delayed_cue`,
   because its 0.1068 was a plateau against a 0.1 bar.
3. A new target-inversion mechanism (DTP reconstruction correction or fixed
   random inverse), not the learned-inverse box already measured.

## Remaining Work Collected

- H4 Hyperband: deferred; no rung-3 claim, so no arms to halve.
- H3 claim: done, `coordinate`; the learned-inverse box is not re-claimable
  without a mechanism change.
- `eligibility_prop`: unconfirmed at seed 2 and plateaued on `trace_decay`;
  needs another family.
- Batch runner: smoke-tested only, still under `scripts/probes/`.
- Per-cell records and heartbeat: missing; H3 cells are not in the corpus.
- Fidelity pilot runner: missing.
- Claim census: missing.
- Seed spread and box mismatch are not in every verdict payload.

## Acceptance Criteria

- [x] `AGENTS.experimenting.md` carries the two general rules + four claim safeguards.
- [ ] `test_batch_runner.py` passes in under 10 s.
- [ ] A 1-epoch smoke writes one progress line and one stored record per cell.
- [ ] The pilot reports a direction and a price; a non-positive pilot stops
      before the claim.
- [ ] The census ranks legal L2/n≥5 cells and names the next candidate.
- [ ] The next claim is pre-registered before its first seed and reports seed
      spread and box mismatch.
- [ ] H4 starts only after a claim clears.

## Gates

| Phase | Gate |
|-------|------|
| P0 | review diff of `AGENTS.experimenting.md` |
| P1 | `uv run python -m pytest tests/unit/experiment/test_batch_runner.py -q` |
| P2 | 1-epoch smoke: progress lines == stored cells |
| P3 | pilot report with direction and price |
| P4 | census JSON + `uv run comp gate breadth` |
| P5 | pre-registration committed before the first seed |

## Budget

- P3 pilot: ~5 min on CPU.
- P4 census: ~1 min.
- P5 claim: priced from P3, never from a guess.

## First Steps

```bash
# P1 tests after the move
uv run python -m pytest tests/unit/experiment/test_batch_runner.py -q

# P3 pilot on the next candidate, before any claim
uv run python scripts/probes/batch_claim_pilot.py --credit <census-top> --device cpu

# P4 census after the pilot
uv run python scripts/probes/claim_census.py
uv run comp gate breadth
```

## Fresh-session handoff (2026-12-02)

**State.** TODO114 is closed: H3 returned `coordinate` (learned inverse
inferior at L2/50 epochs; 10,200 s), H4 is deferred. TODO115 P0 is done: the
SEC loop now carries the two-loop fairness wall and the two claim records.
There are no active jobs.

**First action.**

```bash
uv sync --dev --all-extras
uv run python -c "import optuna, scipy, torchvision, pytest"
# P1: move the batch runner, then its tests
uv run python -m pytest tests/unit/experiment/test_batch_runner.py -q
```

**Read.** `TODO115.md`, `AGENTS.experimenting.md` (the “Exploration and
confirmation” and “A claim needs two records” paragraphs), then
`scripts/probes/batch_runner.py`, `scripts/probes/batch_rung3_claims.py`, and
`results/todo114/rung3_claims.json` (local, gitignored).

**Do not rerun H3.** The learned-inverse box is settled as a coordinate; a new
attempt needs a new mechanism, not another run of the same box. Do not start H4
until a rung-3 claim clears.

**Order.** P1 (tested runner) → P2 (per-cell record + heartbeat) → P3 (pilot)
→ P4 (census) → P5 (one claim). P3 must report a positive direction before P5
launches.

**Artifacts.** `results/` and `*.duckdb*` are gitignored; the plan carries the
numbers. A fresh session that needs an artifact must read it locally or
re-measure it.
