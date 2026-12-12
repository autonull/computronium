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
| Digital substrate first (2026-12-12) | `digital` cells carry the verdicts (W2–W5, W7); other substrates stay priced/working as secondary coverage, but substrate-variant tuning waits until digital verdicts close |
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

**Verdict 2026-12-12 (done, `56ae215b`).** The 14 rows are xor×{conv,
nca, spatial_lattice, graph} (2 each) and graph×{digits, mnist,
split_mnist} (2 each), all `geometry × task shape disagreement`.
Probe (`scripts/probes/todo136_refusal_settle_probes.py`, bypass =
`task_refusal` patched out in-process): conv on xor/char_ngram dies in
training (tensor size mismatch) and graph on xor/digits dies demanding
`edge_index` — confirmed. NCA and spatial_lattice train bypassed on
xor/char_ngram (nca reshapes flat input onto its grid; a spatial
lattice projects any input width onto its sites) — rule wrong for
both. Fixed at the declaration: rank>=3 now applies to conv only
(`search_space._is_geometry_task_compatible`); locks in
`test_task_shape_refusal_lock`. Legal counts shift accordingly (flat
tasks gain legal nca/spatial_lattice entries) — re-derive the gate
after W4 re-measures under the new fingerprint. (Done for xor
2026-12-12: reference+nca+spatial_lattice measured ok under the new
fingerprint; its two stale refused-classified legal rows now read
measured.)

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

**Verdict 2026-12-12 (done, `56ae215b`).** Legal matrix on digits
(`task_refusal` over geometry×credit, digital/null/euclidean):
diffusion→recurrent×{forward_tangent, homeostatic, score_function,
target_inversion, temporal_trace, zeroth_order};
error_predictive_coding/predictive_settling→feedforward×{local_goodness,
thermodynamic_contrast} + recurrent×thermodynamic_contrast;
pc_alm→{feedforward, recurrent}×{pc_alm, thermodynamic_contrast};
spike_integration→feedforward×{target_inversion, temporal_trace}.
All five train on digits under one legal pairing each at a 4-batch
budget (probe script above; `val_acc` chance-level, matching the
energy_minimization control — trainability, not quality). No runtime
defect found. Locks pin one legal pairing per dynamics plus refusal
of the startup (feedforward+gradient) pairing. Survivors go to W5
search; quality verdicts belong there, not to this probe.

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

**Census 2026-12-12.** 35 registered tasks, 68 coverage entries each
(2,380 entries; 1,562 legal under the C5 fix). Only xor/digits/
split_mnist/mnist carry rows (209 measured / 60 refused / 3 blocked on
the old fingerprint); the other 31 are entirely `not_measured`, so the
all-task gate reads 1,360 legal entries not_measured. Reference
systems are legal on 34/35 tasks. Named blocked: **delayed_cue** —
0 legal one-axis entries (time_major task; the feedforward reference
is refused by the geometry×shape rule, and every one-axis variant
keeps either the wrong geometry or a flat credit), so it needs a
paired recurrent+sequence-credit reference before pricing. Groups,
cheap-first: G1 cheap tabular/toy (iris, wine, breast_cancer,
diabetes, circles, spiral, char_ngram) — running 2026-12-12 under
`56ae215b`, budget 600 results; G2 cheap synthetic/scientific
(lorenz_state, pendulum_state, synthetic_forecast,
quantum_circuit_learning, memristor_simulation); G3 vision
(fashion_mnist, kmnist, usps, cifar10, optical_mnist_sim,
sequential_mnist, spiking_mnist — data present locally); G4 specials
(graph corpora present locally; copy_task; tiny_shakespeare token
lane; dvs_gestures; RL cartpole/acrobot/pendulum deferred as costly —
a 4-batch cartpole probe took 5–120 s/cell).

**G1+G2 priced 2026-12-12 (under `56ae215b`, CPU, 4 workers).**
G1 (budget 600, spent 600): startup pass 476 written (340 ok / 136
refused), short pass 260 ok. Legal entries priced on all 7 tasks —
mean cell price: iris 0.04 s, wine 0.26, spiral 0.45, breast_cancer
0.57, diabetes 0.68, circles 0.68, char_ngram 2.4 (max 32.5). Thin
where budget ran out before the short stage (breast_cancer/circles/
spiral/char_ngram mostly thin; iris/wine/diabetes mostly measured).
G2 (budget 400, spent 400): startup 340 written (182 ok / 102 refused
/ 56 error-class), short 162 ok. lorenz_state mean 1.09 s,
pendulum_state 1.26, synthetic_forecast 1.32 — priced, measured+thin.
memristor_simulation priced but costly (mean 32.6 s, max 368 s; 7
legal entries blocked by instrument kills). **quantum_circuit_learning
named blocked:** all 49 legal cells error `numerical` (non-finite
loss, reference included) at startup settings. Priced-or-named-blocked
now: 16/35 tasks (incl. the original four, excl. delayed_cue).

**G3a priced 2026-12-12.** Loop on usps/fashion_mnist/kmnist
(budget 300, spent 300: startup 148 ok / 51 refused, short 147 ok).
usps cheap (mean 2.0 s/cell, 47/51 legal measured); fashion_mnist
mean 33.1 s (median 17.0, max 304) and kmnist mean 29.4 s (median
15.6, max 322) — priced, mostly thin. Accounted (priced or
named-blocked incl. delayed_cue): 20/35. Remaining 15: cifar10,
optical_mnist_sim, sequential_mnist, spiking_mnist, the five graph
tasks, copy_task, tiny_shakespeare, dvs_gestures, and RL×3.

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

**Baseline 2026-12-12 (store bests, startup/short settings):**
homeostatic digits 0.108 / mnist 0.123; pc_alm (credit) digits 0.142 /
mnist 0.135; temporal_trace digits 0.142 / mnist 0.135;
target_inversion digits 0.150 / mnist 0.118 (split_mnist binary task
reads far higher for all four). C6 survivors join this list after
their legal-pairing probe rows exist in a store batch (W4/G1 puts none
on digits; the digits search below is their first store evidence).

**Digits search 1 verdicts 2026-12-12.** `comp search --task digits
--trials 64 --choices credit,dynamics --numeric-settings all` (CPU,
serial; 63 ok rows, best overall 0.5333 gradient). At their own numeric
knobs: homeostatic best 0.111 over 4 trials (baseline 0.108) — still
flat; temporal_trace best 0.131 over 13 trials (baseline 0.142) —
still flat; target_inversion best 0.097 over 6 trials (baseline 0.150)
— still flat. pc_alm (credit) was never sampled (0 trials) — no tuned
verdict from this run. Settle dynamics sampled: spike_integration best
0.097 (4 trials), error_predictive_coding 0.128 (3, thermodynamic
credit), pc_alm dynamics 0.061 (1); diffusion and predictive_settling
unsampled (diffusion cannot occur at the fixed feedforward geometry).
A second search with geometry varied follows for the unsampled rows.

**Digits search 2 + combined verdicts 2026-12-12.** Second run
`--trials 48 --choices credit,dynamics,geometry` seed 1 (48 rows: 42
ok / 6 error; best 0.9278 attention+gradient). Combined over both runs
(112 trials): homeostatic best 0.150 over 8 ok trials — still flat;
temporal_trace best 0.131 over 23 ok trials — still flat;
target_inversion best 0.097 over 6 ok trials (search 1 only) — still
flat. Diffusion best 0.117 over 4 ok trials (recurrent) — still flat.
predictive_settling 1 ok trial at 0.078 — flat (thin sample).
error_predictive_coding best 0.128 (3 trials, search 1) — flat.
spike_integration best 0.097 (4 trials, search 1) — flat. **pc_alm
(credit) unresolved:** sampled once in 112 trials; the trial died
`illegal` — "PC-ALM dual scale is declared twice: dynamics.beta !=
credit.beta. Name only dynamics.beta" — search samples the two betas
independently, so a tuned pc_alm-credit row needs a targeted trial
naming only `dynamics.beta`. No split_mnist/mnist search run: no flat
family became a finalist on digits.

### W6 — confirm proposals (operator-gated, last)

Only after W2-W5 and the W7 fix-and-improve pass: prepare candidate
comparisons (treatment vs reference)
with pre-freeze sizing from earlier paired effects allowed as *sizing
only*, lists frozen fixed-count via `fresh_seed_lists`. Present the
packet (hypothesis, margin, expected cost at measured prices) and stop
for the operator decision. No confirm batch runs on inference.

Done when: the operator accepts or declines each proposal on the record.

### W7 — fix-and-improve opportunities

Every 2026-12-12 finding above is a work item, not a dead end. The
house pattern is fix-and-improve: reproduce smallest, fix at the
source, lock it, re-measure. Order within W7 follows the digital-first
decision: F1, F4, F5 run on the digital substrate (as all searches so
far have); F2/F3/F6 are task-path items whose reference cells are
already digital, so they stay in the digital pass too. Non-digital
substrate variants are priced by the group loops but get no tuning
budget until the digital verdicts close.

| # | opportunity | evidence | first step | done when |
|---|---|---|---|---|
| F1 | pc_alm credit tunability | 1 sample in 112 search trials, died on the dual-beta declaration (search samples `dynamics.beta`/`credit.beta` independently) | Targeted digits trials naming only `dynamics.beta` (probe first); then tie `credit.beta` to `dynamics.beta` in the search parameterization (`search.py` trial params) so `comp search` can sample pc_alm credit | A tuned pc_alm-credit row on digits, or a named defect with lock |
| F2 | quantum_circuit_learning non-finite loss | All 49 legal cells `numerical`, reference included (reference substrate is digital — the failure is in the task path, not a substrate variant) | Reproduce the reference cell at a tiny budget; localize the first non-finite value (loader targets/scale vs step size vs quantum substrate simulation) | Cause fixed at source with a lock; task re-priced under W4 |
| F3 | delayed_cue paired reference | 0 legal one-axis entries (time_major needs recurrent + sequence credit together) | Measure paired systems (recurrent geometry × sequence credits) directly on delayed_cue, or extend entry generation with a paired reference variant | delayed_cue priced or blocked by a named runtime cause |
| F4 | flat families at longer training | homeostatic/temporal_trace/target_inversion still flat after 112 one-epoch trials | `comp search` on digits with longer training (epochs 3–5 / L2), named budget (e.g. 64 trials), choices credit,dynamics,geometry | Tuned verdict at longer training per family — improved or still flat (the stronger verdict) |
| F5 | settle survivors at longer training | diffusion/EPC/predictive_settling/spike_integration flat in the same short searches | Same longer-training search as F4 (legal geometries included), settle steps at their own knobs | Quality verdict per dynamics, or a named defect with lock |
| F6 | memristor_simulation cost | Mean 32.6 s/cell, max 368 s (vision-shaped loader; cf. the mnist dataloader cache fix `f7ff64db`) | Profile one reference cell the C8 way; fix the low-effort tier (repeated loading/schema work) if present | Before/after cell walltimes recorded; price re-derived |
| F7 | kernel utilization as library surface (Triton/CUDA + compiled settle) | Goal (operator, 2026-12-12): Computronium as an ML library used for its reference implementations of primitives — the kernels are the parity-verified accelerated form of those references, selectable by library users, not only an internal campaign speedup. Parity-tested kernels exist and stay wired in: `evaluate_cell` attaches a promoted kernel rung only when forward+step parity holds (`test_kernel_equivalence`, `test_compiled_settle` locks); campaigns run CPU because GPU measured slower at current cell sizes (twice) | Audit which algorithm specs currently hold promoted status; fresh benchmark on this machine at campaign cell sizes *and* at larger sizes (bigger batches/param budgets, vision) where GPU should win; enable the kernel rung (device auto/cuda) for matching coordinates in measure campaigns under the existing parity locks. Make the rung dynamically selectable (native / native.compiled / kernel / triton): dispatch already names rungs (`auto`/`reference`/`kernel`/`triton`, `acceleration/dispatch.py`) and compiled settle is already a per-dynamics config flag, but `evaluate_cell` hard-codes `"auto"` (`evaluate.py:129`) and no rung is recorded per result. Plumb rung selection through the evaluate/measure path and record the rung on every row (no `system_hash` collisions between rungs of one coordinate), so rung comparison is a fixed coordinate×seed × rung matrix (digits/digital first: outcome parity + walltime), not anecdotal timing. This is the fresh benchmark the "CPU is the campaign device" decision requires for revisiting | At least one campaign-relevant algorithm runs its kernel rung under parity lock with a measured speedup at a stated cell size — or the benchmark confirms CPU still wins and the decision stands with fresh numbers; and the rung is selectable through the public library surface (backend choice on a composed system, parity locks as the contract), with promoted-kernel coverage prioritized by the primitives library users compose on the digital substrate first; rung selection dynamic per cell and recorded per row, so native vs compiled vs kernel/triton comparisons are like-for-like measurements |

## Execution order

| milestone | contents | gate | status |
|---|---|---|---|
| M0 | W1 push | operator go-ahead | done 2026-12-12 (`origin/main` == `77f43bb0` verified; later commits await push) |
| M1 | W2 + W3 probes on digits/xor | verdicts locked | done 2026-12-12 (`56ae215b`) |
| M2 | W4 pricing expansion | all tasks priced or named-blocked | in progress: census + G1/G2/G3a done (20/35 accounted); 15 tasks remain (G3b vision + G4 specials) |
| M3 | W5 search verdicts (digits -> split_mnist -> mnist finalists) | tuned conclusions recorded | digits done (see W5); pc_alm credit needs one targeted `dynamics.beta`-only trial; no finalists for split_mnist/mnist |
| M4 | W7 fix-and-improve (F1–F7) | each item fixed+locked, tuned, or named-deeper-cause | planned 2026-12-12 |
| M5 | W6 confirm packet | operator decision per comparison | pending, operator-gated |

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
- [x] Every refusal class in the store has a locked verdict (C1/C4 done
      in TODO135 row 16; C5 here, 2026-12-12).
- [x] Every settle dynamics measured under a legal pairing (C6,
      2026-12-12, probe-verified on digits).
- [ ] Every registered task priced or named-blocked (W4).
- [ ] Every flat family has a tuned search verdict (C7).
- [ ] Fix-and-improve opportunities F1–F7 attempted; each ends in a fix
      with a lock, a tuned verdict, or a named deeper cause (W7).
- [ ] Confirm proposals presented; operator decisions recorded either way.

## Progress

| date | marker | evidence |
|---|---|---|
| 2026-12-12 | drafted | This file; baseline from TODO135 rows 10-16. No code or store change. |
| 2026-12-12 | W1 push verified | `origin/main` == `77f43bb0` (12 ahead at drafting, synced during this session); tree clean at check. `56ae215b` and later await the next operator push. |
| 2026-12-12 | M1 verdicts locked (W2/W3) | C5: 14 rows enumerated; conv/graph refusals confirmed by bypass probe, nca/spatial_lattice rule wrong and fixed (rank>=3 = conv only). C6: legal matrices enumerated; all five settle dynamics train on digits under legal pairings. Probe `scripts/probes/todo136_refusal_settle_probes.py`; commit `56ae215b`. Also fixed stale `test_compose_dry_run_catches_failure` (pre-existing failure on HEAD: compose now refuses by rule name). |
| 2026-12-12 | W4 census + G1 launched | 35 tasks / 2,380 entries / 1,562 legal; delayed_cue named blocked (0 legal one-axis entries). Groups G1–G4 recorded under W4. G1 loop `--up-to explore` (iris,wine,breast_cancer,diabetes,circles,spiral,char_ngram; budget 600 results; CPU, 4 workers) running under `56ae215b`. |
| 2026-12-12 | W4 G1+G2 priced | G1: all 7 tasks priced (mean 0.04–2.4 s/cell), 600/600 spent (340 startup ok + 260 short ok). G2: lorenz_state/pendulum_state/synthetic_forecast priced (~1.1–1.3 s mean); memristor_simulation priced-but-costly (mean 32.6 s); quantum_circuit_learning named blocked (all 49 legal cells `numerical` non-finite loss). 16/35 tasks priced-or-named-blocked. Xor nca/spatial_lattice re-measured ok under new fingerprint. |
| 2026-12-12 | W5 digits search launched | `comp search --task digits --trials 64 --choices credit,dynamics --numeric-settings all` (CPU, serial), under `56ae215b`. |
| 2026-12-12 | W5 digits verdicts (2 searches, 112 trials) | homeostatic 0.150/8, temporal_trace 0.131/23, target_inversion 0.097/6 — all still flat at own knobs. Settle dynamics flat where sampled (diffusion 0.117/4, predictive_settling 0.078/1, error_predictive_coding 0.128/3, spike_integration 0.097/4). pc_alm credit unresolved: 1 sample died on dual-beta declaration (named cause; targeted trial is the next step). No finalists, so no split_mnist/mnist search. |
| 2026-12-12 | W4 G3a launched | Loop `--up-to explore` on usps,fashion_mnist,kmnist (budget 300, CPU, 4 workers) under `56ae215b`. |
| 2026-12-12 | W7 fix-and-improve planned | Operator direction: every named-block/flat finding is a fix-and-improve opportunity (F1 pc_alm dual-beta, F2 quantum non-finite loss, F3 delayed_cue paired reference, F4/F5 longer-training searches, F6 memristor cost). Added as milestone M4, before the confirm packet. |
| 2026-12-12 | Digital-first priority recorded | Operator direction: `digital` substrate carries the verdicts; other substrates remain working/priced secondary coverage, no tuning budget until digital closes. Decision row added; W7 order annotated (F1–F6 are all digital-reference items). |
| 2026-12-12 | F7 kernel utilization planned | Operator direction: eventually use the accelerated kernels. Verified still wired in — `evaluate_cell` parity-gated dispatch (promoted statuses only, momentum=0), `torch.compile` settle kernels, parity/equivalence locks present. F7 added to W7: audit promoted specs, fresh CPU-vs-GPU benchmark at campaign and larger cell sizes, enable kernel rung under parity locks (or re-confirm CPU with fresh numbers). Goal stated by operator: Computronium as an ML library used for its reference implementations of primitives — kernels are their parity-verified accelerated form, user-selectable; F7 done-when extended accordingly (public backend selection, digital primitives first). Operator direction: rungs dynamically selectable (native / native.compiled / kernel / triton) with the rung recorded per row, enabling systematic like-for-like performance comparison; dispatch already names rungs, `evaluate_cell` hard-codes `auto` — plumbing is the F7 step. |
| 2026-12-12 | W4 G3a priced | usps mean 2.0 s/cell (47/51 measured); fashion_mnist 33.1 s, kmnist 29.4 s (priced, mostly thin). 20/35 tasks priced-or-named-blocked; 15 remain. Store: 30 batches / 2,621 results. |
