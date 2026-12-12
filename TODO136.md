# TODO136 — evidence verdicts: challenged refusals, full pricing, search outcomes

Status: **active plan, drafted 2026-12-12.** Successor to `TODO135.md`.
TODO135 is the record (architecture, rounds, campaign log). This file is
the queue. A fresh session reads this file first and TODO135 only for
evidence behind a cited row number.

## Why a new file

TODO135 reached 933 lines mixing decisions, history, progress evidence and
remaining work. The system it built is done; what remains is converting
evidence into verdicts. One short active plan accelerates that: no
relitigating settled decisions, no archaeology through campaign logs.

## Baseline (measured 2026-12-12, TODO135 rows 10-16)

- Evidence store `results/exp/`: 20 batches, 918 results (784 ok).
- Coverage gate **PASS** on xor/digits/split_mnist/mnist: 252 legal pairs,
  209 measured, 60 refused, 3 blocked, 0 thin.
- Best: xor 1.0, split_mnist 1.0, mnist 0.9687, digits 0.9444.
- Settled code state: fixed-count claims (planned looks declined,
  sequential sizing deleted); one training path; void constraints applied
  by `task_refusal`; node status cached; vision dataloader cache
  (`f7ff64db`); watchdog floor 30 s (`6d3a4887`).
- 11 commits ahead of `origin/main`, unpushed at drafting. Push needs an
  operator go-ahead. Nothing is running; no supervisor lock held.
- ovh stood down by the operator. Its node path is proven (fan-out,
  update, artifact + WAL recovery) at 0.33x local speed.

## Decisions already made (do not relitigate)

| decision | consequence |
|---|---|
| Claims are fixed-count; no planned looks, no sequential sizing | Confirm batches freeze full seed lists; `CONFIRM_PER_LIST = 5` house floor |
| CPU is the campaign device | GPU measured slower at current cell sizes (twice). Revisit only with a fresh benchmark |
| Probes run on xor/digits | mnist only to confirm a verdict, never to explore |
| Remote compute gets disjoint work or none | Identical fan-out duplicated 180/181 keys; idle duplication is waste |
| No code changes during a loop run | Fingerprint would invalidate the in-flight batch lineage |
| Refusals are hypotheses | Every refusal rule gets a bypass probe verdict before it is trusted or changed |

## Workstreams

### W1 — push and hygiene (operator-gated, minutes)

Next step: operator go-ahead, then `git push origin main`; re-run dev-env
smoke and the measure unit suite on arrival at the remote.

Done when: `origin/main` equals local HEAD and the tree is clean.

### W2 — C5: geometry x shape refusal audit (fast, digits/xor)

Fourteen refused rows sit in the store failure map. Enumerate the exact
geometry x task pairs, then probe each geometry directly through
`evaluate_cell` on digits/xor (pattern:
`scripts/probes/todo135_refusal_challenges.py`). For each pair, record:
rule source in `search_space.py`, probe outcome (trains / dies by same
rule / dies differently), verdict (confirmed / wrong / conditional).

Done when: every pair has a locked verdict test; any wrong rule is fixed
at its declaration with the probe as the failing case first.

### W3 — C6: settle dynamics with their required partners

Startup paired settle dynamics with the reference credit/geometry, so
their 0-ok rows are pairing artifacts until proven otherwise. Enumerate
each dynamics' legal partner sets from the compose rule messages /
AxisSpecs (diffusion needs recurrent geometry; error_predictive_coding
and predictive_settling need equilibrium/forward_only/local_goodness/
thermodynamic credits; pc_alm dynamics needs pc_alm/thermodynamic
credits; spike_integration needs spiking/target_inversion/target_prop/
temporal_trace credits). Probe the legal matrix on digits; survivors go
to loop search.

Done when: each settle dynamics has at least one legal pairing measured
on digits (ok row or a named runtime defect with a lock), instead of an
uninformative startup death.

### W4 — pricing expansion to all registered tasks

Only four tasks are priced. List every registered task from the task
registry, group by cost class and loader type (cheap tabular/toy,
vision, sequence/RL/graph specials), and run
`comp loop --up-to explore` per group with a named result budget.
Reference vision cells now cost ~5 s amortized; settle cells still
40-300 s, so order groups cheap-first and let prices decide later
budgets. Store prices from before `f7ff64db` are stale-high for vision
entries — re-derive from new-version rows only.

Done when: every registered task is either priced (entries carry
`price_s`), classified refused/blocked per legal pair, or named blocked
with the blocking cause. The coverage gate then has a meaningful
all-task reading.

### W5 — C7: search verdicts for flat families

homeostatic, pc_alm (credit), temporal_trace, target_inversion, and any
C6 survivors that train but score low are tuning questions, not defects.
Loop search passes wrote only 8 rows/task — too thin for verdicts. Run
`comp search` per task with a named trial budget: digits first (cheap),
then split_mnist, mnist only for finalists. A family gets a verdict only
after search at its own knobs: "tuned best X" or "still flat after
search", never a startup-settings judgement.

Done when: each flat family carries a tuned verdict row in the store
plus a one-line conclusion in the progress log below.

### W6 — confirm proposals (operator-gated, last)

Only after W2-W5: prepare candidate comparisons (treatment vs reference)
with pre-freeze sizing from earlier paired effects allowed as *sizing
only*, lists frozen fixed-count via `fresh_seed_lists`. Present the
packet (hypothesis, margin, expected cost at measured prices) and stop
for the operator decision. No confirm batch runs on inference.

Done when: the operator accepts or declines each proposal on the record.

## Execution order

| milestone | contents | gate |
|---|---|---|
| M0 | W1 push | operator go-ahead |
| M1 | W2 + W3 probes on digits/xor | verdicts locked |
| M2 | W4 pricing expansion | all tasks priced or named-blocked |
| M3 | W5 search verdicts (digits -> split_mnist -> mnist finalists) | tuned conclusions recorded |
| M4 | W6 confirm packet | operator decision per comparison |

## Traps (measured, do not repeat)

- Mid-run code changes: new fingerprint, in-flight batch refuses writes.
- Search pool is serial by design (ask/tell) and churns a worker on each
  timeout discard; watchdog floors at 30 s. Long settle trials are the
  pace, not a hang — check the target batch's WAL before intervening.
- `walltime_s` in mixed chunks is collection latency; small-task prices
  from startup chunks are inflated. Prefer per-task batches for pricing.
- Identical fan-out to a slow node duplicates keys and adds a foreign
  fingerprint lineage that cannot thicken local coverage.
- Thin/search rows are exploratory evidence, never claims. Only confirm
  batches speak, and only through `evaluate_claims`.

## Definition of done

- [ ] All commits pushed; tree clean.
- [ ] Every refusal class in the store has a locked verdict (C1/C4 done
      in TODO135 row 16; C5 here).
- [ ] Every settle dynamics measured under a legal pairing (C6).
- [ ] Every registered task priced or named-blocked (W4).
- [ ] Every flat family has a tuned search verdict (C7).
- [ ] Confirm proposals presented; operator decisions recorded either way.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-12 | drafted | This file; baseline from TODO135 rows 10-16. No code or store change. |
