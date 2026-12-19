# Next campaign brief — what TODO160 answered and what it did not

Written 2026-12-19 from the TODO160 report
([`report.md`](report.md)). Spend: no rows yet; this page names the open
questions and the conditions for a later block.

## What the evidence says

- **FA recovery generalises in direction.** Under the same declared
  8-trial equal budget, `credit.random_projections` moved `+0.4211
  [0.2105, 0.5526]` on `breast_cancer` and `+0.1007 [0.0040, 0.2300]` on
  `cora`, after `+0.6676` on `digits`. The tuned `breast_cancer` cell read
  0.9211 on all three seeds.
- **The cheap region holds at L1.** `breast_cancer` keeps 0.9474
  [0.9386, 0.9561] at 0.08 s; `digits` reads 0.6324 [0.5806, 0.7028] at
  0.22 s; `cora` improves at a longer schedule, 0.1007 [0.0580, 0.1220] at
  0.04 s median.
- **FF stays parked.** No new FF rows were spent; the TODO159 pilot's
  null tuning effect is unchanged.

## What is still open

1. **FA against a reference at equal effort.** The pilot measures
   *published vs tuned* FA, not FA vs the task reference. A paired
   contrast on the same seeds and declared budget would say whether the
   tuned FA configuration recovers a usable method or only its own
   published gap. This needs a framework decision (comparison arm and
   frozen seed lists) before rows.
2. **Seed stability of the cheap points.** Three seeds bound this block,
   not a population. A fresh-seed confirmation list would tighten
   `digits` and `cora`; no rows until the design names the list.
3. **FF needs a design change.** A depth or architecture proposal comes
   before any FF row.

## Cap and stop rule

- No rows are assigned by this brief. Any of the three items above opens
  a new plan with its own cap and stop rule.
- Reuse the TODO160 rows and the pass-3 L0 screens; do not re-buy them.
- Measurements, not verdicts: intervals stay intervals and no claim label
  is attached.
