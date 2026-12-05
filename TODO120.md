# TODO120 — From a legible instrument to a capability-bearing system

**Closed 2026-12-05.** The instrument was repriced (the seed fix, the profile,
the ordering) and the scoreboard moved one row: C1's pilot is a named
coordinate, not a claim. The open rows — claims, defects, the atlas, the
substrates, the policies — carry into `TODO121.md`, which adds the base lane
they were waiting on. This file stays as the record of the prices.

## Goal

TODO119 closed its queue (T1–T7) by turning six unknowns into rulers: the
breadth campaign's price, the refusals' rules, two settle ceilings, rung 0's
load, the 1-epoch spread, and the lint gate. Five of the seven spent **no
claim** and the corpus did not move: the instrument is now the strongest part
of the system and the territory is the weakest.

This file prices the territory. PURPOSE.md names 25 outcomes; six tracks carry
them, ordered by leverage, each with the cheapest falsifier the repo's own
commands can run. `AGENTS.experimenting.md` is the single source for the SEC
loop, the rungs and the evidence rules — this file does not restate them.

## The two measurements that reprice everything (2026-12-05, CPU)

1. **A cell's weights were not its seed's.** The compose path's first call in
   a process draws RNG, so the first cell measured 0.523 where every later
   cell at the same seed measured 0.3152, and a 1-batch warm-up moved the
   first to 0.3152. **Fixed** (`kernel/evaluate.py`: `_warm_composition`
   before `_set_seeds`); three cells at one seed now agree bitwise.
2. **A cell's second is the data path, not a kernel.** Profiled at the
   vision base box (L0, 1 epoch, 375 batches, CPU):
   `torchvision` `__getitem__` + `ToTensor` **7.3 s** of 8.5 s, the train
   step 2.8 s, the validation pass 2.8 s. `num_workers=2` cut the cell
   **11.09 s → 5.42 s (2.0×)** with the same number.

Together they reprice a claim: at L0/1 epoch/375 batches/CPU/`workers=2`, a
cell is **~3–6 s**, so a five-seed, two-arm claim is **~30–60 s**, not the
~5 GPU-hours TODO119 budgeted for a breadth campaign. The ruler at that box
is the point: after fix 1, a cell is its seed's, so the claim's seeds are
comparable, and the batch-limited box is where the spread was 0.0000.

## The scoreboard (the only measure of progress)

Measured at every round close; a session that moves no column is instrument
work and needs a named, blocked capability row.

| column | 2026-12-05 | source |
|---|---|---|
| claims staked (rung 3, CI) | 0 | `configs/preregistrations`, `comp parity` |
| capability rows added (a primitive/substrate/family that trains, or a defect closed) | 1 | `C1 pilot`, `test_layering_lock` |
| DEFECT screens open | 117 in 15 classes, 0 unfiled | `comp defect cluster` |
| UNAVAILABLE screens without a named rule | 9 named, 1353 family-refused | `comp coverage report` |

**Anti-drift rule.** An instrument row is allowed only when it unblocks a
named capability row, and at most one per session. Every session lands at
least one capability row (a measured cell, a claim, or a defect closed).

Measured 2026-12-05 (`comp gate breadth`, 43 s): green, all 17 error-aware
credits on at least two task families.

## Tracks

| # | Track (PURPOSE) | Cheapest falsifier | Capability row | Price (measured) | Stop |
|---|---|---|---|---|---|
| C1 | **Claim series** (#2, #10, #23) | one direction pilot, 1 seed/arm at the claim box; then a pre-registered 5-seed paired claim vs a matched reference | a claim with CI, or a named coordinate | pilot ~10 s; claim ~30–60 s CPU | verdict or `n_max` |
| C7 | **HPO worthiness** (#5, #10, #15) | the fidelity's ordering: rank arms at a cheap rung and at a dear one; a top-band flip is the promotion margin | a bracket whose promotion is safe | ~10 cells, ~4 min CPU | the cheap rung orders every band it cuts |
| C2 | **Atlas** (#9, #19, #23) | axis-pair counts from the corpus: measured / refused / defect per pair, no cell | a recorded map row | `coverage report` ~60 s | every axis pair has a count |
| C3 | **Defect closure** (#6, #20) | close one of T1's 15 classes: the fix plus its lock | a defect closed with its lock green | one class per session | 117 → 0 open, 0 unregistered |
| C4 | **Substrate → algorithm** (#3, #4) | one rung-1 cell per substrate model (memristive, neuromorphic, photonic, sparse, ternary) | a substrate that composes *and* trains | ~6 s/cell after fix 1 | a cell trains, or its rule is named |
| C5 | **Discovery policies** (#14) | one `Policy.propose` smoke per policy (`StratifiedRandom`, `UniformRandom`, `ModelBased`, evolutionary) against one `RunSpec` | a policy that proposes a legal box | static + 1 cell each | 4 policies propose a legal box |
| C6 | **Productivity** (#15) | the profile's split per box; `num_workers` and a tensor-backed loader | a 2× cell cost at an identical number | static + 2 cells | the cell's second is the train step, not the loader |

Order: **C6 → C7 → C1 → C3 → C4 → C2 → C5.** C6 first because it reprices
every other track; C7 next because HPO is the tuning ladder a claim reads,
and a claim at an untuned box is not evidence; C1 next because a claim is the
only row that converts a coordinate into a result; C3 because a closed class
widens what C4 may use.

## C6 — the performance track (first)

The cell path also paid imports it did not need: `torch_geometric`'s package
import reaches `torch.jit.script` (unsupported on Python 3.14 — a `FutureWarning`
on every cell process) and its LLM datasets, and `gymnasium`'s 54 modules were
imported by every cell for the RL family. The family dependency is now a table
(`_dependencies.FAMILY_DEPENDENCIES`, package → extra) with one accessor
(`require`), the call sites load it where their family runs, and
`test_layering_lock.py` locks the experiment kernel against every row.

The profile names the order: the loader (7.3 s), the train step (2.8 s), the
validation pass (2.8 s). Optimize the top of that list, not a kernel:

1. `num_workers=2` — measured 2.0× at an identical number. A box change, no
   code: declare it in the base box once the first-cell fix holds.
2. A tensor-backed MNIST dataset (load once to `Tensor`s, then index slices)
   removes the per-sample `ToTensor`; a 37 MB resident set replaces 32k PIL
   conversions. Price: one probe, one cell compare.
3. `_post_training_metrics` (3.5 s) runs a second validation pass
   (`trainer.validate`); reuse the training epoch's validation instead.
4. Only then a compiled settle kernel (`_settle_compiled`): it moves 2.8 s of
   8.5 s, so it is the *fourth* item, not the first.

## C7 — HPO worthiness (measured 2026-12-05)

Four conditions decide whether HPO is worth spending. Three are met and the
fourth is met only **below the top band**:

| condition | measured |
|---|---|
| every laddered knob declares a sweep domain | `hpo_gaps` **0**, `single_family` **0** (75 primitives, 18 s) |
| a cell's number is its seed's | fixed (`_warm_composition`); spread **0.0000** at the small box |
| a cheap rung's cost is a fraction of a dear one | L0/1 ep **5.7-17 s**; L1/5 ep **28-86 s** (5x) |
| a cheap rung *orders* what it cuts | Kendall tau **0.83** (p=0.03, 6 arms) — but the **top two flip** |

| arm | L0/1 ep (375 batches) | L1/5 ep (375 batches) |
|---|---|---|
| `gradient` | 0.3152 | **0.9305** |
| `pepita` | **0.6267** | 0.9208 |
| `local_contrastive` | 0.2797 | 0.2968 |
| `local_goodness` | 0.1032 | 0.1135 |
| `forward_tangent` | 0.1032 | 0.1135 |
| `zeroth_order` | 0.1032 | 0.1135 |

Successive halving at L0/1 epoch would promote `pepita` and drop `gradient`,
the L1 winner: the cheap rung's **bottom** is safe (four arms 0.10-0.28 are
unambiguously below) and its **top** is not (0.31 flip). So the bracket is:

1. **Screen** at L0/1 ep/375 batches/`workers=2` (~3-6 s/cell); cut only
   below the **band**: every arm within 0.35 of the L0 best is promoted.
2. **Promote** the band at L1/5 ep (~28-86 s/cell).
3. **Claim** only the winner, at the claim box (L2, n=5 seeds).
4. **Budget** in cell-seconds, never hours; dedup by `measurement_key`; take
   the prior from the corpus's 245 `gradient` keys; refuse illegal boxes at
   proposal (0 readiness gaps, void rules, token lane, batch layout).

A 30-config halving campaign at these prices is ~5-10 CPU minutes, not the
~5 GPU-hours a campaign used to cost, which is what makes HPO worth running
at all. The measured numbers live in this table: a promotion margin is a
property of the box, and the box is part of the result.

## C1 — the claim series (third)

A claim is pre-registered (`configs/preregistrations/<slug>.json`), runs
`n_max=5` paired seeds at one box, and reports a CI — `AGENTS.experimenting`
holds the rules; this track holds the price:

- **Box:** vision/MNIST, feedforward 1×128, digital, `gradient` + `euclidean`,
  L0, 1 epoch, 375 batches, CPU, `workers=0` (C6 item 1 declares 2), seed per
  arm.
- **Pilot first (measured 2026-12-05 at the fixed ruler):** `local_contrastive`
  0.2797 vs `gradient` 0.3152 at L0/1 ep (−0.0355), and 0.2968 vs 0.9305 at
  L1/5 ep (−0.6337) — a named coordinate, not a claim. C7's top-band flip is
  the cause: no measured credit beats `gradient` at L1, so the credit axis is
  closed at this box. The next candidate is a knob of the `gradient` reference
  (`update`, `geometry.hidden_dim`, `update.step_size`), pilot-gated the same way.
- **Reference arm:** the matched box's `gradient` (the map's 245 keys), never
  the space default.
- **Price:** 2 arms × 5 seeds × ~8 s ≈ 80 s per claim at this box
  (`workers=0`); the L0/L1 pilot cost 16 s + 80 s.

## C3 — defect closure (fourth)

The 117 `DEFECT` screens are filed in 15 classes (T1); a class closes when
its fix lands and its lock is green. The queue is the class table in TODO119,
and a class is the session's price: one named mechanism, one failing test, one
fix. A closed class is the capability row. The 30 status-less screens and the
5 `UNIMPLEMENTED` go first: an unnamed status is not a defect, it is a record
gap.

## C4 — substrate → algorithm (fifth)

The refused substrate primitives (`analog`, `complex`, `memristive`,
`neuromorphic`, `optical`, `quantum`) are the outcome PURPOSE #3 asks for:
a substrate whose native physics trains. Each is one rung-1 cell at its legal
box; a refusal names its void rule, and a cell that trains is the row. Price
~6 s/cell at the C6 box, 6 primitives.

## C2 — the atlas (sixth)

The census is an atlas only when every axis pair has a count: measured,
refused-by-rule, defective. The reader already yields the cells; the map needs
the pair. Price: one CPU pass (~60 s), no cell, recorded under
`results/atlas/`.

Measured 2026-12-05 (`comp coverage report --corpus`, 42 s): 3,790
measurements over 99 axis pairs, with 28 pair gaps, 12 pair holes and 6
untouched tasks — the pair is the count the atlas still owes.

## C5 — discovery policies (seventh)

`Policy.propose` exists with four policies; the outcome is that a *different*
system can propose candidates against the same instrument (PURPOSE #14). A
policy demonstrates it by proposing one *legal* box from a `RunSpec`, no cell
needed beyond the composition. Price: static + one smoke cell per policy.

## Do not

- Do not open an instrument row without a named capability row it unblocks.
- Do not read the map as the territory: 1362 `UNAVAILABLE` screens are not a
  capability.
- Do not run a breadth campaign the gate already answers (TODO119 T3: green,
  0 cells).
- Do not compare arms at unmatched boxes, or a first cell against a later
  cell: that is the defect C6/C1 just fixed.
- Do not optimize a kernel before the loader (7.3 s of 8.5 s).
- Do not report a claim without its box, its ruler and its cost.
- Do not tune a knob to make a cell pass before the triage verdict.

## First actions (rung 0, seconds)

```bash
uv run comp gate breadth --format json          # 59 s, exit 0 expected
uv run python scripts/probes/cell_profile.py --workers 2
uv run comp coverage report --format json       # C2's counts
uv run python scripts/probes/same_box_spread.py  # the fixed ruler, one cell
```

**Read.** `AGENTS.experimenting.md` (the SEC loop, rungs, evidence rules),
`PURPOSE.md` (the 25 outcomes), `TODO119.md` (the instrument's last cut),
`computronium/experiment/execution/claim_box.py` (composition),
`computronium/experiment/scheduling/` (preregistration), `scripts/probes/
cell_profile.py` (the profile), `scripts/probes/same_box_spread.py` (the ruler).
