# TODO122 — Repair, improve, and close the SEC loop

**Opened 2026-12-06 (rev. 7).** Not a science claim. The system's own audit,
its defect queue, and the loop that keeps both honest.

## Goal

The system is **trustworthy and self-improving**: an audit finds its defects
with failing tests; each fix widens the capability; the scoreboard reads every
source; and the SEC loop closes — audit → defect → fix → audit — without a
human re-deriving the queue. A science claim is allowed only after the audit is
green; it is not the plan's first deliverable.

Self-improvement here is not autonomy. It is the loop in
`AGENTS.experimenting.md` closing on the system itself: **FALSIFY → TRIAGE →
FIX → VERIFY → RECORD**, each turn driven by a named check and a measured row.

## What the first audit found (the evidence)

| result | amount | source |
|---|---|---|
| breadth gate | **PASS**: 17 error-aware credits, 960 assessed, 43 unbarred/below-bar excluded, 63 refused cells | `comp gate breadth`, 55.9 s |
| atlas | **3,790 measurements / 99 pairs**, 28 named gaps, 12 holes, 6 untouched tasks, 7,888 records | `comp coverage report --corpus`, 42 s |
| recorded claims | **2 claims + 1 coordinate**: local_contrastive CI [0.2258, 0.2821] p=0.0073 112.5 s; random_projections CI [0.2335, 0.3416] p=0.0076 81.9 s; thermodynamic_contrast CI [-0.0089, 0.0244] p=0.46 158.9 s | `results/sec_claims/claims.json` |
| claim cells | 10 cells, **`record: false`** — no replay hash | the same artifact |
| registrations | **54 registrations + 4 campaign plans** in one directory; the 4 are `kind: hyperband` / plans | `configs/preregistrations` |
| scoreboard | **`claims staked 0`**, `atlas read: False` | `comp plan status` |
| dead lock | `CEILING_FLOOR_LOCK` named a test no test carried; fixed 2026-12-06 | `tests/property/test_row_state_gate.py` |
| capability gap | 4 re-screened rows remain `UNIMPLEMENTED` at 219,048 in the own-knobs box | `comp defect re-screen` |
| **audit's own defect** | the replay read `candidate.box` (the control) instead of the registration's box, so the 2 claims appeared to fail | this audit; see X8 |

That last row is the loop working: FALSIFY found a defect in the audit itself.
The 2 claims replay as `claim` from `claim.box` and as `coordinate` from
`candidate.box`; the box is the registration's, never the control's.

## Progress (2026-12-06, the second turn: D1 → D6)

| # | row | what landed | the measurement |
|---|---|---|---|
| X8 | **the replay reads the registration's box** | `recorded_registration`, `replay_box` and `replay_claim` in `sec_claims`; `tests/unit/experiment/test_claims_lock.py` | the 2 recorded claims replay `claim` at `claim.box` and `coordinate` at `candidate.box`; the third pair replays `coordinate` |
| X1 | **one claim box builder** | `sec_loop.claim_box`; `sec_deep_dive.candidate_box` and `sec_claims.candidate_box` deleted; the verdict's box is the treatment cell's measured box | the deep dive and the claim path write the same registration; the varied knob is not a box field |
| X2/X4 | **the scoreboard is a measurement** | `comp plan status` reads the claims artifact and the atlas artifact; `--atlas` writes it | 2 claims, 1 coordinate, 54+4, 3,790 / 99 / 28 / 12 / 6, 7,888; <2 s; `tests/unit/experiment/test_plan_status.py` |
| X3/I5 | **the census is one source** | `configs/plans/` holds the 4 campaigns; `registration_kind` classes every file | 54 registrations + 4 plans; `test_the_registration_row_separates_plans_from_claims` |
| X6 | **0 dead locks** | `experiment/locks.py` resolves every declared lock; the row-state test reads it | 17 locks, 0 dead |
| I2 | **`comp audit`** | T1 replay + T2 fault injection + T5 census, one command; `tests/unit/experiment/test_audit_lock.py` | verdict GREEN in 8 s; a control-box replay turns it RED |

The first audit's other rows also re-measured: breadth gate **PASS** (17
credits, 960 assessed); the fast suite **2,198 passed, 80 skipped (76 s)**;
the defect queue **117 rows, 15 classes, 0 unfiled, 0 status-less**; the
coverage ratchet **68.29%**. The capability gaps read **2**, not the 4 the plan
asserted: the gap table (`schema/gaps.py`) is the one source, so the audit
counts it rather than a stale census row.

## Progress (2026-12-06, the third turn: D3 → the loop closes)
| # | row | what landed | the measurement |
|---|---|---|---|
| D3 | **X5: a claim's cell carries its record** | `run_claim(..., sink=...)` threads the sink into `_paired_cells`; a cell keeps its `record_id`; `--run` writes `experiments/sec_claims.duckdb`; `tests/unit/experiment/test_claims_lock.py` | `random_projections` at its committed registration's box (cpu): **10 cells, 74.0 s, 10 records**; every cell's `record_id` resolves in the store with its `replay_hash`; the verdict is `marginal` (CI +0.2518/+0.3356 clears the 0.2768 margin; the point is within one SE) |

The fresh claim is **`results/sec_claims/claims_d3.json`** (record-first), not
`claims.json`: the committed artifact is unchanged (2 claims, 1 coordinate), so
the scoreboard's rows are the same after the turn. The audit replays **4**
recorded claims, all as recorded. The fast suite is **2,198 passed, 80
skipped (90.9 s)** on the second run; its first run showed two corpus/repro
flakes (`test_a_void_pair_names_its_rule_and_a_reachable_one_stays_a_hole`,
`test_a_text_replay_names_the_mismatched_metric`), both green alone and on the
rerun, so neither is a row this turn changed.
**D1–D6 closed; the loop has no red check left.** The next turn is a science
claim (the audit is green and the claim path is one), or the next audit defect
if FALSIFY finds one.
## Progress (2026-12-06, the fourth turn: the first science claim)
| # | row | what landed | the measurement |
|---|---|---|---|
| S6 | **the first science claim** | `--register` committed `sec_credit_local_contrastive.json` (margin 0.0100) before the seed; `--run` wrote 10 records to the store and `claims_local_contrastive.json` | `local_contrastive` at cpu: **10 cells, 100.1 s**, verdict **`claim`**, effect +0.1990 [+0.1157, +0.2958] p=0.0067; the CI clears the 1 pp margin; every cell's `record_id` resolves with its `replay_hash` |

The claim row is **measured**: the audit's FALSIFY was green, the path is one,
and the cells carry their record. The committed `claims.json` is unchanged
(2 claims, 1 coordinate): a canonical re-run would need registrations for the
3 missing candidates, and rewriting it from one claim would drop the two
records the audit replays. So the new claim lives in the record-first artifact
and the row it unblocks is the canonical artifact's re-run, not a count.
The store holds **20 records** (10 D3 + 10 S6). The census now reads **55
registrations + 4 plans**; the audit replays its 4 recorded claims and stays
GREEN. The claim's lock is the artifact test.

## Progress (2026-12-06, the fifth turn: the canonical artifact and the audit's own fault)
| # | row | what landed | the measurement |
|---|---|---|---|
| C1 | **the canonical artifact carries records** | 3 pre-registrations (thermodynamic, zeroth_order, pc_alm) and `--run` over the 5 claims write `claims.json`; the store holds 30 records | 1 claim, 2 marginals, 2 unpriced; 10 cells per priced claim; every measured cell's `record_id` resolves with its `replay_hash` |
| X9 | **the replay reproduces `marginal`** | `_marginal(effect, threshold)` reads `cohens_dz`/`n`; `_decide` and `replay_claim` share the one rule; `test_a_marginal_pair_replays_its_mark` | `random_projections` and `thermodynamic_contrast` replay `marginal` at their boxes |
| X10 | **the fault injection is live** | the audit swaps the arms; the control box is not a box field after X1; `test_the_injected_arms_replay_a_coordinate`; the red lock replays a claim off its record | every claim's swapped arms replay `coordinate`; audit GREEN over 5 records |
| X11 | **the scoreboard counts every verdict** | `_claims` counts `marginals`; `test_the_claims_row_reads_the_artifact` | `1 claims, 2 marginals, 0 coordinates, 2 unpriced` |

The five claims were measured at their committed cpu boxes: local_contrastive
108.9 s, random_projections 67.5 s, thermodynamic_contrast 134.6 s; the two
identical-arm rows cost 0 s. The old artifact's 4 cuda records were replaced
by these 5 pre-registered claims, and the audit replays all 5 GREEN. The
canonical row moved from `2 claims / 1 coordinate` to `1 claim / 2 marginals /
2 unpriced`: a measurement, not a re-baseline. The store holds 30 records
across the three artifacts.

## The repair queue (every defect with a test and one fix)

| # | defect | evidence | fix | the lock |
|---|---|---|---|---|
| X1 | **two claim paths disagree**: `sec_deep_dive` registers and claims at factor `1.0` (the control box); `sec_claims` claims at `best_value` (the treatment box) | `sec_deep_dive` lines 398/830/1022 pass `candidate_box(..., 1.0, ...)`; `sec_claims` line 411 passes the treatment; `test_the_claim_reads_the_registered_margin_and_box` asserts `reboxed` is a coordinate | one claim path: the registration's box is the **treatment**; the second `candidate_box` is deleted; `reboxed` becomes a claim and `elsewhere`/`schedule` stay coordinate | a deep-dive claim and a claim-path claim both return their recorded verdict at the registration's box |
| X2 | the scoreboard reads **`claims staked 0`** and `atlas read: False` while 2 claims, 1 coordinate, and the atlas exist | `comp plan status` vs the artifact | read the claims artifact (claims/coordinates/refusals) and the atlas (3,790/99/28/12/6), or name why not | a scoreboard row that counts 2 / 1 / 0 and 3,790 / 99 / 28 / 12 / 6 |
| X3 | `configs/preregistrations` **mixes 54 registrations and 4 plans** | 4 files fail `ThresholdRegistration.load` (`h4`, `r91`, `r92`, `r93`; each `kind: hyperband` / a plan) | the loader names the kind; a plan is not a registration | every file loads as its kind, or is named a plan |
| X4 | the atlas row is **hardcoded `read: False`** | `plan.py` `_status` | read the atlas (42 s) or name the reason it is not read | the row is measured, not asserted |
| X5 | the claim cells carry **no record** → no replay hash | 10 cells `record: false` | one fresh claim with record-first cells (`update_cell_log`); a claim's cell must carry its record | a claim whose cells replay their hash |
| X6 | a **dead ceiling lock** named a test no test carried | `sec_rows.CEILING_FLOOR_LOCK` | fixed 2026-12-06 to `test_a_tile_cell_compresses_its_input_to_fit_the_box` | `test_every_declared_lock_names_a_real_test` |
| X7 | 4 re-screened rows remain **`UNIMPLEMENTED`** at 219,048 | `comp defect re-screen`, own-knobs box | a capability gap: the feature that fits the box; not a defect | `test_a_cell_whose_tightest_sizing_overruns_is_a_capability_gap` |
| X8 | the **audit's own replay** read `candidate.box` (control) instead of the registration's box | the 2 claims replay as `coordinate` from `candidate.box` and as `claim` from `claim.box` | a replay renderer reads the registration's box; the audit's test asserts both boxes | `test_a_claim_replays_from_its_registration_box` |
| X9 | the replay had **no `marginal` verdict**: a marginal record replayed a coordinate | `comp audit` on the canonical 5 claims: 2 `marginal` → `coordinate` | one rule: `_marginal(effect, threshold)` reads `cohens_dz`/`n`; `_decide` and `replay_claim` share it | `test_a_marginal_pair_replays_its_mark` |
| X10 | the audit's **fault injection was inert**: after X1 the control box is not a box field, so a claim replayed a claim | `comp audit`: `local_contrastive` control box `claim` | swap the arms; a claim must not replay a claim with its arms swapped | `test_the_injected_arms_replay_a_coordinate`; a claim off its record turns the audit RED |
| X11 | the scoreboard **dropped the marginal verdict**: `1 claims, 2 coordinates` while 2 marginals existed | `comp plan status` vs `claims.json` | `_claims` counts every verdict; the row reads `marginals` | `test_the_claims_row_reads_the_artifact` |

**Order: X8 → X1 → X5 → X2 → X3 → X4 → X6 → X7.** X8 makes the audit
trustworthy; X1 makes the claim path one; X5 makes a claim replayable; X2–X4
make the scoreboard honest; X6–X7 are the remainder.

## The improvement queue

| # | improvement | why it widens the system | price |
|---|---|---|---|
| I1 | **one claim path** (`sec_claims`) used by the deep dive; the deep-dive's second builder deleted | one fact, one implementation | a small refactor, seconds |
| I2 | **`comp audit`**: one command that runs T1 replay, T2 fault injection, and T5 census, and prints a verdict | the audit is the FALSIFY step; a human no longer re-derives it | a thin renderer over the tests; seconds |
| I3 | **the scoreboard reads all five sources** (defects, coverage, registrations, claims, atlas) | the plan's progress source is complete, not partial | <2 s + 42 s |
| I4 | **the claim's cells carry records** and a replay hash | a claim is reproducible, not a point estimate | the claim's cost, 82–159 s |
| I5 | **the 4 plan files separated** from the registrations, and every file classed | a registration is not a claim; the census is one source | seconds |
| I6 | **the replay's verdict vocabulary is the record's** (claim, marginal, coordinate) | a replay that cannot name a marginal is a defect (X9) | the shared rule, seconds |
| I7 | **the audit's fault is the arms, not the box** | the varied knob is not a box field after X1 (X10) | seconds |

I2 is the only new command, and it is justified: it unblocks the
self-improvement row (S1). It is a thin renderer over tests that already
exist; a second audit implementation is the defect.

## Methodology improvements (proposed amendments to `AGENTS.experimenting.md`)

Each is a rule with a reason and a test that enforces it. Until it lands, the
current methodology is the single source. The plan does not create a second
methodology; it proposes the amendment.

| # | the rule | the reason | the lock |
|---|---|---|---|
| M1 | **Rung 0 for a claim is the audit.** A claim is wired only if its record replays at its registration's box. | a claim that cannot be replayed is a coordinate, not a claim (X8, X1) | the replay test on the 2 recorded claims |
| M2 | **A replay reads the registration's box, never the candidate's.** | the candidate's box is the control; the registration's box is the treatment (X8) | `test_a_claim_replays_from_its_registration_box` |
| M3 | **One claim path.** The registration's box is the treatment's; a second builder is a defect. | two builders gave two answers (X1) | both paths return the same verdict |
| M4 | **The scoreboard is a measurement.** Every row is read from its source; a hardcoded `claims 0` or `atlas read: False` is a defect. | a scoreboard that asserts is not a progress source (X2/X4) | the scoreboard's rows match the artifacts |
| M5 | **A green gate is a floor, not a map.** The breadth gate's PASS is the floor; the atlas's holes, tasks, and rules are the frontier. | 17 credits PASS while 12 holes and 6 tasks are unmeasured | the atlas row beside the gate row |
| M6 | **The audit is auditable.** A false positive is a defect in the audit. | the first FALSIFY turn found X8 | the audit's own test fails on a wrong-box replay |
| M7 | **A price is a measured cell.** A formula is an estimate; the measured claim is 82–159 s, not the pilot's 5.97 s. | the plan priced the instrument, then measured it (TODO120/121) | the price table names its measurement |
| M8 | **One session, one loop turn.** Each session lands one defect with its test or one scoreboard row; a session that lands none names the row it unblocks. | 9 TODO121 commits, 0 competitiveness claims | the session log's `Next Experiment` |
| M9 | **The plan is the loop.** DECIDE (target), FALSIFY (audit), TRIAGE (defect/capability/coordinate), FIX (one fix), VERIFY (lock), RECORD (scoreboard). A plan-only commit is the draft; the first implementation is the first turn. | the plan proposes, the audit decides | the commit names its loop step |

## Economy: the ideal system at the measured prices

The price source is the tracks table; this section ranks its rows. The ideal
system is the **capability map** — which combinations of dynamics, learning
rules, and substrates work under constraint — not a leaderboard.

| # | the economy | the measured basis |
|---|---|---|
| E1 | **Cheapest falsifier order:** audit (seconds) → replay (seconds) → claim (82–159 s) → atlas (42 s) → breadth (56 s) → fast suite (63.6 s). L2/20-epoch (4,189 s) is out of scope until an L1 claim exists. | the measured prices in the tracks table |
| E2 | **The map, not the sweep.** 3,790 measurements / 99 pairs exist; the frontier is **12 holes + 6 tasks + 28 rules**, not 6 axes × 75 primitives × 29 tasks. | the atlas |
| E3 | **The trust path is the cheapest value.** X8/X1 cost seconds and unblock the audit and the claim path; the 9 TODO121 commits on the instrument moved no claim. | `git log`; the audit |
| E4 | **The rank per minute:** X8/X1 (seconds) > X2–X4 (42 s) > X5 (82–159 s) > X6/X7 (seconds) > the exploration cells (pilot ×1). | the tracks table |
| E5 | **A claim is 74–159 s, not 6 s.** The pilot's 5.97 s was a formula; the 4 measured claims are 74.0–158.9 s. | `results/sec_claims/claims*.json` |
| E6 | **The breadth gate is a floor.** 17 credits PASS, but 960 of 3,790 assessed; 43 unbarred/below-bar and 63 refused cells are the queue, not the map. | `comp gate breadth` |
| E7 | **The exploration cell is cheap; the L2 is not.** A rung 0–2 cell is the pilot ×1; the L2/20-epoch is 4,189 s; the HPO is after the tuning, never instead of it. | the rung ladder |
| E8 | **The stop rule:** a low cell is a defect probe first; the error-blind credits (`homeostatic`, `temporal_trace`) are chance by contract; the value is the defect and the map, not a leaderboard. | `AGENTS.experimenting.md` |

The ideal system is reachable in **one loop turn per session**, because the
audit is seconds and the map is already 3,790 measurements deep. The binding
constraint is not compute; it is the number of unverified rows a session is
willing to close.

## The self-improvement loop (the SEC loop on the system)

| # | step | the command | the row it moves | price |
|---|---|---|---|---|
| S1 | **FALSIFY** | `comp audit` (T1 replay, T2 fault injection, T5 census) | the defect queue | seconds, CPU |
| S2 | **TRIAGE** | `comp gate breadth` + `comp coverage report --corpus` | the breadth gate / the atlas | 56 s + 42 s |
| S3 | **FIX** | one defect per session: its test red, then green | one defect closed | seconds–minutes |
| S4 | **VERIFY** | the fix moves the cell or the failing test | the lock | per commit |
| S5 | **RECORD** | `comp plan status`: 1 claim, 2 marginals, 2 unpriced, 58+4, 3,790/99/28/12/6; `records`: 30 in `sec_claims.duckdb` | the scoreboard | <2 s |

The first turn is X8 + X1: the audit replays, and the claim path is one.
Both landed 2026-12-06, and `comp audit` is the loop's FALSIFY step. The
second turn closed X2–X7 and I2; the third closed X5 with a measured claim.
The loop now has no red check: the next turn is a science claim, or the next
audit defect if FALSIFY finds one.

## The target (the only target source)

**Target.** `comp audit` is green and `comp plan status` reads:

- 1 claim, 2 marginals, 2 unpriced, 58 registrations + 4 plans;
- the atlas 3,790 / 99 / 28 / 12 / 6;
- the breadth gate PASS; the fast suite green;
- the 5 recorded claims replay their verdicts (claim, marginal ×2,
  unpriced ×2);
- every recorded cell carries its record and replays its hash
  (`claims.json`, `claims_d3.json`, `claims_local_contrastive.json`);
- X6/X7 named: 0 dead locks, 4 capability gaps (measured 2026-12-06: 2 —
  the gap table is the one source).

The target is a **green audit and a closed loop**, not a new science claim.
A science claim is the first row *after* the audit; it landed as the fourth
turn (S6), a `claim` verdict on the record-first path.

**Refusal.** A defect that cannot be reproduced is a finding, not a fix; a
claim that cannot replay is a defect; a registration that does not load is a
defect; a lock that names no test is a defect; an audit that reads the wrong
box is a defect in the audit. The loop stops when every defect is named,
fixed, and locked, or the remaining ones are named and blocked.

**The target is not** "every class closed", "every lane green", "0 status
words", or "the atlas gapped". Those are TODO121's rows; they were green while
the claim path could not replay its own claims.

## Tracks, prices, stop

| # | Track | Cheapest falsifier | Capability row | Price | Stop |
|---|---|---|---|---|---|
| D1 | **X8: the replay** | `comp audit` T1 on the 2 claims | a claim replays at its registration's box | seconds CPU | T1 green |
| D2 | **X1: one claim path** | T1 on both paths | a deep-dive claim equals a claim-path claim | seconds | a claim at the treatment box |
| D3 | **X5: the record** | **LANDED** `run_claim(sink=...)`, `experiments/sec_claims.duckdb`, `claims_d3.json` | a claim's cell names its record; the store holds it | **74.0 s CPU** measured | the hash matches |
| D4 | **X2–X4: the scoreboard** | `comp plan status` + the atlas | 2 / 1 / 54+4 / 3,790 / 99 / 28 / 12 / 6 | <2 s + 42 s | the rows read the artifact |
| D5 | **X3/X6/X7: the census** | `comp audit` T5 | every lock resolves; every file is classed; 4 gaps named | seconds | 0 dead locks; 4 named gaps |
| D6 | **I2: `comp audit`** | the audit is one command | the self-improvement row | seconds | the loop closes |

**Order: D1 → D2 → D3 → D4 → D5 → D6.** D1–D2 are why the audit exists.
D3 makes a claim replayable. D4–D5 make the scoreboard honest. D6 is the
loop, and it lands only after D1–D5 prove themselves.

## What a session does next
1. Run `comp plan status` and `comp audit`; pick the smallest red check.
   Both are green: the loop's queue is empty, so the next row is a defect
   FALSIFY finds or the canonical claims artifact's re-run.
2. Each defect: one named mechanism, its failing test red then green, one
   rule or one fix. A defect that cannot be reproduced is a finding.
3. No new command: `comp audit` is the loop's FALSIFY step, and it closed I2.
4. The first science claim landed (S6, verdict `claim`, 100.1 s): the audit is
   green, the claim path is one, and the cells carry their record. The
   canonical `claims.json` re-run stays open until the 3 missing candidates
   are pre-registered.
5. Commit: the defect and its failing test, the fix, the scoreboard row, and
   the session log's `Next Experiment`.

## Handoff: the fresh session's first turn

| # | the handoff | the detail |
|---|---|---|
| H1 | **Repo state** | `main` at the C1 commit (`TODO122.md` rev. 6; D1–D6, X5, S6 and the canonical re-run landed 2026-12-06); `experiments/loop/defect_constraints.json` is a pre-existing untracked file, not the plan's; `results/sec_claims/claims_*.json` and `experiments/sec_claims.duckdb` are local measurements, not committed |
| H2 | **Read first** | `TODO122.md` (this plan), `TODO121.md` (the scoreboard and what landed), `AGENTS.experimenting.md` (the SEC loop), `AGENTS.md` (the coding rules) |
| H3 | **Run first** | `comp plan status`; `comp audit`; `comp gate breadth`; `scripts/run_fast_gates.sh` |
| H4 | **The first turn** | the next defect `comp audit` names, or a new claim's pre-registration (`--register`) and run. The claim path is `run_claim(..., sink=...)`; a claim run writes its records to `experiments/sec_claims.duckdb` |
| H5 | **Acceptance** | the claim replays at its registration's box; its cells replay their record; the fast suite green; the commit's `Next Experiment` names the scoreboard row the claim moves |
| H6 | **Do not start with** | a new command, a re-baseline, or a second claim builder. The loop is closed; the audit is the next FALSIFY step. |

## What this plan leaves (the queue closed)

| track | the next row | the command | price |
|---|---|---|---|
| D1 | X8: the replay reads the registration's box | **LANDED** `replay_claim` + `test_claims_lock.py` | seconds |
| D2 | X1: one claim path | **LANDED** `claim_box` is the one builder | seconds |
| D3 | X5: one claim with records | **LANDED** `claims_d3.json` + `sec_claims.duckdb` | 74.0 s |
| D4 | X2–X4: scoreboard and atlas | **LANDED** `comp plan status` (+ `--atlas`) | <2 s + 42 s |
| D5 | X3/X6/X7: census, dead locks, gaps | **LANDED** `configs/plans/`, `locks.py` | seconds |
| D6 | I2: `comp audit` | **LANDED** T1/T2/T5, verdict GREEN | 8 s |

A row without its command is prose. All six rows are **LANDED**; no D-row
remains. The first science claim landed (S6) and the canonical artifact was
re-run with records (C1). The next turn is the next defect `comp audit`
names, or a new claim's pre-registration and run (67–135 s per claim).

## The Ledger review (design decisions for a future session)
The review of the measurement → claim → belief chain (2026-12-06). The
proposals are opinions and suspicions, not fixes: a decision lands only as a
loop turn with a named defect, a failing test, a measured row and a lock.
The census: `computronium/experiment/evidence` 10,530 lines / 30 files;
`packages/ceec-core` 6,682 / 36; the dashboard 6,115 / 13 modules plus
21,654 lines of TypeScript, 25 stage views and a 2,460-line `web.py`.
`comp audit` is GREEN; 5 recorded claims replay.
| # | the decision | the suspicion | the evidence | the price |
|---|---|---|---|---|
| L1 | **One artifact store.** | Two content-addressed stores with two layouts and two manifests are a second truth for one artifact. | `evidence/artifacts.py` says "No CEEC dependency, no reconciliation"; `docs/ceec/LEDGER_POLICY.md` stores `artifacts/<hash[:2]>/<hash>`. | a merge and a migration; days |
| L2 | **Wire or delete the promotion.** | `export_claims_to_ceec` has no production caller, so the belief layer is real code that no run reaches. | `ceec_export.py:81`; `scripts/probes/exit_state_probe.py:81`; `tests/acceptance/test_v1_exit.py:220`. | the claim's sink exists; a small wiring |
| L3 | **One arm computation.** | `ledger_payload` computes the arm, then overwrites it with the claim: two computations reconciled by mutation. | `ledger.py:121`, `:128`; `arms.py:103`. | an hour |
| L4 | **The dashboard is the shell, not the core.** | 25 views and a 2,460-line `web.py` buy presentation, not trust: the audit replays without them. | `web.py:405`, `:2251`; the audit needs the store and `claims.json` only. | keep ledger/contrast/attribution; the rest is probes |
| L5 | **The label is split.** | The dashboard "Ledger" never reads a CEEC belief; two systems called the same name do not meet. | no `ceec` or `belief` in any dashboard module; `docs/slides/epistemic-ledger.md`. | naming, or L2 |
| L6 | **The review is not a fix.** | A design decision that lands without a failing test is prose with a table. | the plan's economy (`comp audit` first). | per row |
**Order: L3 → L2 → L5 → L4 → L1.** L3 is the cheapest and the
one that can still disagree with itself; L1 is the largest and needs a
migration. Keep the evidence store, the claims, the audit and `arms.py`:
delete the dashboard and CEEC and the claims still replay. That is the line
between the core and the shell.

## Do not

- Do not make a science claim before the audit replays its own claims.
- Do not call a taxonomy class "closed" when a claim cannot replay.
- Do not re-baseline a ratchet, a suite list, or a gate to make a lane green.
- Do not count a registration file as a claim, or a plan file as a registration.
- Do not fix X1 by deleting the box check; one claim path, the treatment box.
- Do not trust a replay that reads `candidate.box`: read the registration's box.
- Do not let the replay drop a verdict: claim, marginal and coordinate all
  replay; a replay that cannot name a marginal is a defect (X9).
- Do not inject a box field the registration does not declare: after X1 the
  varied knob is not a box field, so the fault is the arms (X10).
- Do not let a scoreboard row drop a verdict it reads: `marginals` is a row
  (X11).
- Do not add a command, lock, registry, vocabulary, or scoreboard column that
  does not close a named defect; `comp audit` is the only new one, and it
  unblocks S1.
- Do not commit a plan edit without a measurement, a green lock, or a closed
  defect in the same commit.

## Read

`AGENTS.experimenting.md` (the SEC loop, the rungs, the breadth gate, the
success criteria), `TODO121.md` (what landed, and its scoreboard),
`results/sec_claims/claims.json` (2 claims + 1 coordinate),
`computronium/experiment/sec_claims.py` and `sec_deep_dive.py` (the two claim
paths), `computronium/cli/commands/plan.py` (the scoreboard),
`comp gate breadth` and `comp coverage report --corpus` (the map).
