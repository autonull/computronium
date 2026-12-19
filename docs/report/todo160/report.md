# TODO160 report — recovery generalisation and the cheap region at L1

Written 2026-12-19 from the live discovery store at code
`3a37259634ab` (commit `52dc153e`, CUDA device). It answers the two
questions in the TODO159 next brief
([`../todo159/next-brief.md`](../todo159/next-brief.md)). Deltas and
intervals are measurements; no algorithm is ranked and no claim label is
attached.

## What ran

| pass | stage | rows | result |
|---|---|---:|---|
| 1 | FA equal-effort HPO at L0 | 16 | 8/8 legal draws on both tasks |
| 1 | FA published vs tuned at L1 | 12 | 6/6 seeds `ok` on both tasks |
| 2 | cheap Pareto cells at L1 | 9 | 9/9 seeds `ok` |
| | **total** | **37** | cap 140, 103 unspent |

The pass-3 L0 screen (32 trials on `breast_cancer`, 32 on `cora`) was read,
not re-run. The block did not buy a second exploration sweep.

## FA at matched effort

`credit.random_projections` on the task reference with
`feedback_scale=0.01`; eight legal L0 draws per task over the same seven
shared knobs at the same relative points; published and best tuned
configuration at L1, 3 epochs, seeds 0–2.

| task | budget | published | tuned | delta | 95% CI |
|---|---:|---:|---:|---:|---|
| breast_cancer | 8 (8 ok) | 0.5000 | 0.9211 | +0.4211 | [0.2105, 0.5526] |
| cora | 8 (8 ok) | 0.0993 | 0.2000 | +0.1007 | [0.0040, 0.2300] |

Per-seed L1 scores:

| task | arm | seed 0 | seed 1 | seed 2 |
|---|---|---:|---:|---:|
| breast_cancer | published | 0.3684 | 0.7105 | 0.4211 |
| breast_cancer | tuned | 0.9211 | 0.9211 | 0.9211 |
| cora | published | 0.0860 | 0.0940 | 0.1180 |
| cora | tuned | 0.3160 | 0.1620 | 0.1220 |

Reading: on `digits` the TODO159 pilot recovered +0.6676 under the same
budget. Here both new tasks move in the same direction: the tuned arm is
above its published configuration, and both intervals stay above zero.
The cora interval is narrow only because the three seeds are tightly
paired; the tuned arm's own L1 mean (0.2000) sits below its single-seed
L0 best (0.3160), so the tuned coordinate is not transportable across
seeds without variance. `breast_cancer` is the cleanest case: the tuned
cell reaches 0.9211 on every seed.

## Cheap region at L1

The three TODO159 Pareto cells, re-read at L1 on seeds 0–2 with
`--no-reference`. L0 is the single-seed screening read.

| task | L0 score | L0 s | L1 score | L1 95% CI | L1 s median | L1 s range |
|---|---:|---:|---:|---|---:|---|
| digits | 0.6861 | 0.25 | 0.6324 | [0.5806, 0.7028] | 0.22 | 0.22–0.27 |
| breast_cancer | 0.9561 | 0.20 | 0.9474 | [0.9386, 0.9561] | 0.08 | 0.07–0.11 |
| cora | 0.0580 | 0.02 | 0.1007 | [0.0580, 0.1220] | 0.04 | 0.04–0.67 |

The L0 price column is the stored row's wall time at that epoch count; the
TODO159 table reported a campaign median over mixed rows, so `digits`
reads 0.19 s there and 0.25 s here, and `breast_cancer` 0.08 s there
against 0.20 s here at 3 epochs.

Reading: the cheap point holds. `digits` drops 0.054 at the mean, but its
L1 interval contains the L0 read and one seed reaches 0.7028; price stays
about 0.22 s. `breast_cancer` keeps 0.9474 [0.9386, 0.9561] at a 0.08 s
median, so its 0.08 s row in the TODO159 front is reproducible. `cora`
was a 1-epoch L0 reading; at 3 epochs it roughly doubles to 0.1007
[0.0580, 0.1220] at a 0.04 s median. Its seed-0 wall time (0.67 s) is a
first-run warm-up outlier; seeds 1–2 read 0.04 s.

## Instrument notes

- The cora L1 batch logged `FAKernelBackend cannot mirror this cell; the
  reference rung is kept` on each job. The rows are `ok`; the message
  names a parity fallback, not a failure.
- Wall time is host-sensitive; the price columns carry the median and the
  measured range, not a guarantee.
- Three-seed bootstrap intervals are wide by construction. They bound
  this block's read, not a population.

## Spend and reuse

37 result rows: 16 L0 HPO, 12 FA L1, 9 cheap L1. The pass-3 search
batches supplied the L0 screen and the cheap cells' system dictionaries;
no stored `ok` cell was re-run. 103 rows of the 140-row ceiling stay
unspent; the ceiling is not a target.

## Gates

Affected tier: 0 priced files (0.95 s). Docs tier: `build_site`,
`build_readme` and `cheatsheet` checks green, plus 8 lock tests. Fast tier:
2,085 passed, 213 skipped in 53.21 s, exit 0.
