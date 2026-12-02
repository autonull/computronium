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

### P5 — The next claim — PENDING

P4 removed the easy route: no existing L2 mechanism ladder can be claimed.
Choose one of the plan's candidates and run P3 on it before pre-registering:

1. A credit with a large L0 headroom (`surrogate`, `natural_gradient`) whose
   knob is declared and whose L2 cell has not been measured. The census shows
   `surrogate` already has L2 cells; check whether the specific family/knob is
   unmeasured before using it.
2. `eligibility_prop` `trace_decay` on a family other than `delayed_cue`,
   because its 0.1068 was a plateau against a 0.1 bar. Breadth gate shows
   `eligibility_prop` on `continual, sequence`; `delayed_cue` is the measured
   family, so the next pilot must name the other family.
3. A new target-inversion mechanism (DTP reconstruction correction or fixed
   random inverse), not the learned-inverse box already measured.

P3 must report a positive L1 direction before P5 launches. H4 stays deferred:
no rung-3 claim has cleared.

## Remaining Work Collected

- H4 Hyperband: deferred; no rung-3 claim, so no arms to halve.
- H3 claim: done, `coordinate`; the learned-inverse box is not re-claimable
  without a mechanism change.
- `eligibility_prop`: unconfirmed at seed 2 and plateaued on `trace_decay`;
  needs another family (`continual` or `sequence`, not `delayed_cue`).
- P5 next claim: blocked by P4's negative finding. The corpus has no L2
  mechanism ladder; a new L2 cell is required. Run P3 on one of the three
  candidates first, then pre-register the claim.
- Batch runner: moved and tested; no remaining work.
- Per-cell records and heartbeat: landed and smoke-tested; no remaining work.
- Fidelity pilot runner: landed and exercised; no remaining work.
- Claim census: landed; reports 121 legal cells and a capacity-only top cell.
- Seed spread and box mismatch: now in the claim verdict; H3's old payload is
  historical and is not rewritten.

## Acceptance Criteria

- [x] `AGENTS.experimenting.md` carries the two general rules + four claim safeguards.
- [x] `test_batch_runner.py` passes in under 10 s.
- [x] A 1-epoch smoke writes one progress line and one stored record per cell.
- [x] The pilot reports a direction and a price; a non-positive pilot stops
      before the claim.
- [x] The census ranks legal L2/n≥5 cells and names the next candidate.
- [ ] The next claim is pre-registered before its first seed and reports seed
      spread and box mismatch.
- [ ] H4 starts only after a claim clears.

## Gates

| Phase | Gate | Status |
|-------|------|--------|
| P0 | review diff of `AGENTS.experimenting.md` | PASS |
| P1 | `uv run python -m pytest tests/unit/experiment/test_batch_runner.py -q` | PASS (6 tests, ~4 s) |
| P2 | 1-epoch smoke: progress lines == stored cells | PASS (10 = 10) |
| P3 | pilot report with direction and price | PASS (L1 +0.0472; non-positive stops) |
| P4 | census JSON + `uv run comp gate breadth` | PASS (121 cells; breadth PASS) |
| P5 | pre-registration committed before the first seed | PENDING |

## Budget

- P3 pilot: measured 1.19 s/cell at L1 on `digits`; the plan's 5 min estimate
  was conservative for this box. Price the real claim from its own pilot.
- P4 census: ~1 min.
- P5 claim: priced from P3, never from a guess.

## First Steps

```bash
# P1 tests (landed)
uv run python -m pytest tests/unit/experiment/test_batch_runner.py -q

# P4 census (landed) — read the candidate and its blocker
uv run python scripts/probes/claim_census.py

# P3 pilot on the chosen P5 candidate, before any claim
uv run python scripts/probes/batch_claim_pilot.py \
    --box <candidate_box.json> --knob <knob> --treatment <value> --device cpu

# P5 only after a positive pilot: pre-register, then launch with --pilot
uv run python scripts/probes/batch_rung3_claims.py \
    --prereg <configs/preregistrations/claim.json> \
    --pilot results/todo115/<pilot>.json --device cpu
```

## Fresh-session handoff (2026-12-02, after P1–P4)

**State.** TODO114 is closed: H3 returned `coordinate` (learned inverse
inferior at L2/50 epochs; 10,200 s), H4 is deferred. TODO115 P0–P4 are done.
P5 is pending because the census found no L2 mechanism ladder; the top legal
cell is a capacity knob on `gradient` and is explicitly marked
`candidate_status: capacity-only`. There are no active jobs.

**First action.**

```bash
uv sync --dev --all-extras
uv run python -c "import optuna, scipy, torchvision, pytest"
uv run python scripts/probes/claim_census.py
```

**Read.** `TODO115.md`, `AGENTS.experimenting.md` (the “Claim hardening”
paragraphs), then `computronium/experiment/execution/batch.py`,
`scripts/probes/batch_rung3_claims.py`,
`scripts/probes/batch_claim_pilot.py`, `scripts/probes/claim_census.py`, and
`results/todo115/claim_census.json` (local, gitignored).

**Do not rerun H3 or the census's capacity-only top cell.** The learned-inverse
box is settled as a coordinate; the top census cell already has an L2
measurement. P5 needs a new mechanism or an unmeasured family/knob. Do not
start H4 until a rung-3 claim clears.

**Order.** P5 only: choose candidate 1, 2 or 3, run
`batch_claim_pilot.py`, and launch `batch_rung3_claims.py --pilot` only if L1
direction is positive. The claim runner now stores every cell and writes one
progress line per cell; the batch runner kills on a stale heartbeat.

**Artifacts.** `results/` and `*.duckdb*` are gitignored; the plan carries the
numbers. A fresh session that needs an artifact must read it locally or
re-measure it.
