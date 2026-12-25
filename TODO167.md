# TODO167 — Post-TODO166: confirm the leads, close the coverage debt, map the unmeasured

**Status: COMPLETE (2026-12-25).** All numbers below are carried from
TODO166's store (`results/exp/`, plan
`results/plan/todo166/`, report `docs/report/todo166/report.md`).

### Decisions recorded (2026-12-25)

| # | Question | Decision |
|---|---|---|
| 1 | Primary objective | **Infra and defects first (Strategy F)** |
| 2 | Coverage scope | **12 TODO166 panel tasks** |
| 3 | H7 confirm | **No confirm; keep descriptive** |
| 4 | Lead confirms | **All three** (recurrent/copy_task, attention/char_ngram, closed_form_ridge/char_ngram) |
| 5 | Continual | **Build competitors + a second task first**, then compare |
| 6 | Infra + code freeze | **Cleanup + optimize lazy, freeze after** |

The rest of this file keeps the remaining-work catalogue and the strategy
menu as the record that produced the decisions; the **TODO167 plan (decided)**
section is the binding schedule.

---

## Why

TODO166 produced the first powered, pre-registered results on the 29-task
panel: an update × credit interaction (schedule_free's advantage on PubMed
requires gradient credit), three confirmed update claims (digits
schedule_free, char_ngram schedule_free, digits adam, char_ngram adam), two
unconfirmed geometry/plasticity leads (recurrent on copy_task, attention and
closed_form_ridge on char_ngram), and a continual-learning trade-off
(elastic_consolidation reduces forgetting at the cost of peak accuracy).

What it did **not** do:

1. **Confirm the positive leads** — H7 was explored at n=5 with no frozen
   `n_max`/CI; H5/H6 leads are exploration-only (n=3, no confirm); C1 is n=5
   with no CI or pre-registration.
2. **Close the coverage gate** — it is still FAIL: 287 `not_measured`,
   493 `thin`, 2 `blocked`, 10 `unattributed`.
3. **Map most of the remaining primitives** — 13 update rules, 7 credit
   rules, 4 substrates, 3 geometries, and 2 dynamics have zero or near-zero
   measurements.
4. **Close the infrastructure debt** — lazy dynamics needs `--backend kernel`
   (1432 s for 10-epoch MNIST); the coverage loop was stopped mid-run; a
   stale `supervisor.lock` and stale "incomplete" confirm headers remain.

---

## TODO166 status snapshot

### Carry forward as evidence (frozen or decided)

| Result | n | Verdict | Note |
|---|---|---|---|
| `schedule_free` vs `euclidean` on `digits` | 18 | **PASS (claim)** | CI [0.030, 0.043] > margin 0.01 |
| `schedule_free` vs `euclidean` on `char_ngram` | 10 | **PASS (claim)** | CI [1.37, 2.20] > margin 1.35 |
| `adam` vs `euclidean` on `digits` | 5 | **PASS (claim)** | CI [0.013, 0.023] > 0.01 |
| `adam` vs `euclidean` on `char_ngram` | 15 | **PASS (claim)** | CI [1.48, 2.27] > 1.35 |
| `schedule_free` vs `euclidean` on `breast_cancer` | 10 | inconclusive | CI [-0.004, 0.010] does not exclude 0.01; n_max=5 |
| `lion` vs `euclidean` on `char_ngram` | 10 | inconclusive | seeds diverge at step_size=3.16e-3 |
| `schedule_free` on `pubmed` | 100 | descriptive | effect 0.435; reference below bar |
| `schedule_free` on `wine` | 62 | descriptive | effect 0.024; MDE 0.007 |
| `schedule_free` on `cora` | 80 | descriptive | effect 0.627; reference below bar; seeds not fresh |
| H2 credits vs `gradient` | 3 seeds | **no credit beats gradient** | all effects negative/neutral; refuses documented |
| H3 substrates vs `digital` | 3 seeds | **no substrate beats digital** | all negative/neutral; extension negligible |
| H4 dynamics vs `instantaneous` | 3 seeds | **no dynamics beats instantaneous** | EM/lazy negative; char_ngram diverges |
| H1c positive control | — | satisfied | adam ≥ euclidean on digits/char_ngram |

TODO166 `hypotheses.json` carries `version: 02c2608b04913def`; the current code
version at close is `18cf170f8305` (commit `4bbe9412`). Rows from TODO166 are
therefore **not reusable** for a new confirm seed list if a code change landed
after them (see AGENTS.experimenting.md version pin rule). Freeze a version at
TODO167 Pass 0.

### Open leads (not yet confirmed — the science queue)

| Lead | Evidence | Why it is open |
|---|---|---|
| **Update × credit interaction** (H7) | mnist/pubmed × 8 arms × 5 seeds: pubmed `schedule_free+gradient` 0.776 vs `euclidean+gradient` 0.282; `forward_tangent` collapses both to ~0.25–0.27; mnist `schedule_free≈euclidean≈0.972` | n=5 only, no frozen confirm header, no CI/MDE, two tasks only |
| **Geometry: recurrent on `copy_task`** | +0.15 to +0.25 at 3 seeds | exploration only, no confirm |
| **Geometry: attention on `char_ngram`** | −2.3 to −2.7 ppl (better) at 3 seeds | exploration only, no confirm |
| **Plasticity: closed_form_ridge on `char_ngram`** | +0.28 ppl (better) at 3 seeds | exploration only, no confirm |
| **Continual C1: elastic_consolidation** | split_mnist, 5 seeds: forgetting 0.399 vs 0.419; mean final acc 0.591 vs 0.573; task-1 acc 0.980 vs 0.995 | n=5, no CI, single task, one comparator |
| **Energy trajectories** | 54 rows: mnist/pubmed × 3 updates × 3 seeds × 20 epochs | descriptive only; no analysis linking energy to accuracy |
| **Cost Pareto** | schedule_free ≈ euclidean on mnist cost/accuracy | descriptive; no cost frontier at matched boxes |

### Capability gaps and defects carried

| Item | State | Next action |
|---|---|---|
| `graph_classification` | accepted capability gap (only graph geometry legal; no cell above bar) | keep as gap; architectural feature needed |
| `pendulum` env hang | documented, not on panel | skip; only revisit if it enters a panel |
| `optical_mnist_sim` transient error | documented, not on panel | skip; re-check if it enters a panel |
| `dvs_gestures geometry=tile` | fixed/refused (200-tile ceiling), test added | closed |
| lazy dynamics speed | kernel backend 1432 s / 10 epochs MNIST; reference times out | optimization candidate (see Strategy F) |
| `unattributed` entries | `dynamics=lazy` × 10 tasks | re-measure at current version (or optimize lazy first) |
| `blocked` entries | `forward_tangent` on memristor_simulation; `local_contrastive` on sequential_mnist | instrument kill; retry once at current version |
| stale confirm headers | `incomplete` n=0 claims on citeseer/cora/digits/char_ngram/dvs_gestures from earlier campaigns | cleanup/triage — they are not TODO166 results |
| stale `supervisor.lock` | pid 158071 dead; lock self-reclaims on next `comp loop` | harmless; clean up for tidiness |
| `results/exp` not archived | 174 SQLite batches | archive after TODO167 baseline is frozen |

---

## Remaining work catalogue

### 1. Coverage debt — `comp report --gate coverage` FAIL

Final counts: **legal 1623** (measured 831, thin 493, not_measured 287,
blocked 2, unattributed 10); **illegal 827** (box statements). Baseline at
TODO166 start: 1623 legal, 1287 not_measured, 1224 thin. Delta: −1000
not_measured, −731 thin (the stopped background loop).

`not_measured` by axis (287 total):

| axis | count | values (count) |
|---|---:|---|
| update | 126 | 13 rules × 8 tasks each: adafactor, bayesian_online, cascade_synapse, local_adam, mean_norm, muon, natural_gradient, ortho_adam, quantized_adam, riemannian_orthogonal, role_split, spectral_constrained, synaptic_intelligence; elastic_consolidation 7; adam/lion/schedule_free 5 each |
| credit | 61 | temporal_trace 7; homeostatic, hybrid, local_contrastive, local_supervision, score_function, target_inversion, zeroth_order (6 each); forward_tangent/local_goodness/pepita/random_projections 3 each |
| geometry | 41 | routing, spatial_lattice, tile_mesh (6 each); tile 5; nca 5; ntm 4; attention/recurrent 3; causal_transformer 2; conv 1 |
| substrate | 36 | analog, memristive, optical, quantum (6 each); noisy/sparse/ternary 4 each |
| plasticity | 17 | closed_form_ridge, fast_weights, routing (5 each); conflict_adaptive/temporal_psi 1 each |
| dynamics | 6 | energy_minimization 6 |

`not_measured` by task: split_mnist 49, copy_task 45, acrobot 38, xor 38,
char_ngram 32, optical_mnist_sim 32, mnist 29, tiny_shakespeare 24.

**Chosen scope — 12 TODO166 panel tasks** (mnist, digits, pubmed, proteins,
breast_cancer, wine, xor, char_ngram, copy_task, spiral, pendulum_state,
split_mnist): 840 every-option entries, 577 legal — measured 354,
not_measured 193, thin 29, unattributed 1. `not_measured` inside the panel
is concentrated in split_mnist 49, copy_task 45, xor 38, char_ngram 32,
mnist 29. The coverage wave targets these 223 unfinished panel entries
(193 + 29 + 1) with `comp loop --tasks <12 comma list> --gate coverage`.

`thin` (493) is concentrated in the every-option cells with one ok seed:
fashion_mnist 49, kmnist 49, memristor_simulation 49, cifar10 48,
sequential_mnist 47, spiking_mnist 47, usps 44, pendulum 39, lorenz_state 20,
optical_mnist_sim 19, pendulum_state 16, synthetic_forecast 16, cartpole 13,
tiny_shakespeare 8, circles 5, spiral 4, dvs_gestures 3, xor 3, citeseer 2,
diabetes 2.

The gate's every-option definition includes tasks outside TODO166's panel
(the 29 above-bar tasks plus 6 below-bar/deferred). A coverage wave must
decide whether it targets the panel only or the whole grid.

### 2. Zero/near-zero evidence primitives (beyond `not_measured`)

| axis | primitive | current evidence | note |
|---|---|---|---|
| substrate | complex | 0 legal, 0 measured | unavailable |
| credit | diffusion_estimator, pc_alm, surrogate | 0–1 legal | not mapped |
| dynamics | pc_alm | 0 legal, 0 measured | not mapped |
| dynamics | diffusion, error_predictive_coding, predictive_settling | 1 legal, 1 measured | viability unknown |
| dynamics | spike_integration | 4 legal, 4 measured, 1 viable | 3 tasks only |
| credit | eligibility_prop, unbiased_rtrl, rtrl_reference, settle_aware_estimator | 1–2 legal | viability unknown |
| plasticity | rule_state, substrate_coupled | unavailable | declared but unavailable |
| substrate | neuromorphic | 3 legal, 3 measured, 1 viable | 1 viable task |

### 3. Unconfirmed positive directions (rung 3 not reached)

- H7 interaction (n=5) — needs a frozen header with `n_max`, fresh seeds,
  CI/MDE/margin.
- H5 geometry: recurrent on copy_task; attention on char_ngram (n=3
  exploration; the TODO166 H5 batch did not include feedforward references on
  mnist/breast_cancer).
- H6 plasticity: closed_form_ridge on char_ngram (n=3 exploration).
- C1 continual: elastic_consolidation (n=5, no CI; no comparison to EWC/LwF/
  SI/ER).

### 4. Infrastructure and hygiene debt

- **Lazy dynamics speed**: reference backend times out on 10-epoch MNIST;
  kernel backend completes in 1432 s. No GPU/Triton kernel. This blocks
  large-n lazy coverage and all lazy confirmations.
- **Stale frozen confirm headers** (`incomplete`, n=0) in the store from
  earlier campaigns; the report's `claims` view shows them beside current
  claims. Need triage/archival so they cannot be mistaken for TODO167
  results.
- **Version drift**: freeze TODO167 code version at Pass 0; re-measure any
  cell whose row predates a code change before using it in a confirm.
- **results/exp archive**: 174 batches (thousands of rows); archive or
  snapshot before the next campaign.
- **Coverage loop**: stopped mid-run; `results/exp/loop-pass-0000-*.sqlite3`
  holds its partial pass.
- **Figures/manifest**: TODO166 produced no gallery figure; `docs/figures/
  manifest.json` has no TODO166 entries (pinning is optional and needs a
  demo test per AGENTS.md checklist).

---

## Experiment strategies (decision menu)

Each strategy is a candidate wave. They are **not** mutually exclusive, but
the budget order must be chosen. Cost numbers are order-of-magnitude from
TODO166 measured prices (e.g. schedule_free ~0.13 s/row on cheap tasks,
~1.4 s/row on mnist, lazy ~7.5 s/row median, attention ~7.8 s/row).

### Strategy A — Confirm the leads (science-first, smallest n that decides)

- **Decision**: does each positive lead survive a pre-registered rung-3
  confirm on fresh seeds?
- **Arms**:
  - H7 factorial: keep the 2×2×2 (update × credit × substrate) on
    `mnist` + `pubmed`; possibly add `char_ngram` or `protein/graph` task.
    n_max from TODO166 pilot sd; clamp [5, 50].
  - H5 geometry: recurrent vs feedforward on `copy_task`; attention vs
    feedforward on `char_ngram`.
  - H6 plasticity: closed_form_ridge vs null on `char_ngram`.
- **Cheapest falsifier**: rung 3 with frozen `n_max`, paired fresh seeds,
  margin unchanged (`margin_for(task)`). No new code.
- **Budget**: ~150–300 rows (H7 n=20 × 8 arms × 2 tasks = 320 rows worst
  case; but n_max may be smaller or the interaction is already large on
  pubmed). Geometry/plasticity ~5–15 seeds per arm.
- **Risk**: TODO166 rows are old code version; fresh seeds must not overlap
  used seeds. Attention/warm start on char_ngram is medium cost.
- **Deliverable**: 3–5 confirmed claims or coordinate results, with CI/MDE.

### Strategy B — Coverage completion (breadth gate)

- **Decision**: drive the coverage gate to PASS (or record every remaining
  class as a box statement / accepted gap).
- **Method**: `nohup uv run comp loop --gate coverage --results 5000
  --results-dir results/exp --workers 1 --device cuda > logs/todo167_coverage.log`
  in its own lane, after Pass 0 freezes the code version.
- **Budget**: one background lane; the loop spends results, not foreground
  rows. Current legal gap ≈ 287 not_measured + 493 thin ≈ 780 entries; the
  every-option grid may be larger than the TODO166 panel.
- **Risk**: includes below-bar/deferred tasks (pendulum, optical_mnist_sim,
  dvs_gestures, citeseer) with known defects; thin/not_measured entries on
  lazy will hit the slow path; `blocked` entries need the instrument-kill
  retry.
- **Deliverable**: gate exit code and counts before/after; capability
  inventory delta.

### Strategy C — Map the unmeasured primitives (rung 0–2 sweep)

- **Decision**: what is legal and viable for the 13 unmeasured update rules,
  7 credits, 4 substrates, geometry/plasticity/dynamics gaps?
- **Method**: per axis, one legal completion on a cheap task (spiral or
  breast_cancer; graph arms on proteins), then a 3-point primary-knob ladder
  (1 seed each + 1 confirmation seed at best point). Screening rung 0–2;
  confirm only positive directions.
- **Budget**: 13 updates × (1 + 4) ≈ 65 rows; 7 credits × 5 ≈ 35; 4
  substrates × 5 ≈ 20; geometry/plasticity/dynamics ≈ 40; total ~200 rows,
  cheap/medium.
- **Risk**: knob names differ per primitive (must read `accepted_params`);
  graph rules; error-blind credits (homeostatic, temporal_trace) need a
  different viability contract (non-zero update, not accuracy).
- **Deliverable**: a complete viability map; each unmeasured primitive
  triaged (viable coordinate / refused box / defect / capability gap).

### Strategy D — Mechanism deep dive (why schedule_free helps)

- **Decision**: is the PubMed interaction task-hardness (graph/steep
  saddles), credit gradient-ness, or step-size adaptation? And does energy
  descent predict generalisation?
- **Method**:
  - Analyze TODO166 energy trajectories (Pareto: accuracy vs energy vs
    walltime) — analysis only, no rows.
  - Add a second graph task (`proteins`) and a second vision task (`digits`
    / `fashion_mnist`) to the factorial to test whether the interaction is
    task-family-specific.
  - Optional: step-size traces / effective lr analysis if the trainer
    exposes them.
- **Budget**: ~80–160 rows (factorial extension).
- **Risk**: requires a new measurement to distinguish hardness vs family.
- **Deliverable**: mechanism claim + task-family boundary.

### Strategy E — Continual benchmark suite

- **Decision**: does elastic_consolidation's forgetting reduction generalise
  to other continual tasks and competitors?
- **Method**: standardize `split_mnist` plus a second task (sequential_mnist
  is registered; a permuted/rotated variant needs task registry work); compare
  elastic_consolidation vs euclidean at frozen n (5–10 seeds) with paired CI.
  Note only update `elastic_consolidation` exists today; EWC/LwF/SI/ER would
  be new primitives (capability work).
- **Budget**: ~50–100 rows (split_mnist medium cost); new primitives are
  separate build work.
- **Risk**: task registry / continual task definition needed; new primitives
  need tests and registry rows per AGENTS.md checklist.
- **Deliverable**: continual capability claim with CI, or capability gap
  naming the missing primitives.

### Strategy F — Infrastructure and defect closeout

- **Decision**: remove the costs that block other strategies.
- **Items**:
  - Lazy dynamics kernel: GPU/Triton Gauss-Seidel (or reduce Python
    overhead); re-measure `unattributed` lazy × 10 tasks.
  - Retry `blocked` entries once at current version.
  - Triage/archive stale `incomplete` confirm headers.
  - Remove stale `supervisor.lock`; archive `results/exp`.
  - Optional: pin a TODO166 figure/manifest (needs a demo test).
- **Budget**: code only, no measurement rows except re-measurements.
- **Deliverable**: clean store state, faster lazy cells, gates unblocked.

### Strategy G — New capability builds (capability-first)

- **Decision**: which capability gaps are worth closing now?
- **Candidates**: `graph_classification` (architectural closure); PC-ALM
  credit/dynamics (0 legal cells); diffusion/surrogate credits; continual
  competitors (EWC/LwF/SI/ER); below-bar tasks (cartpole, citeseer, cora).
- **Risk**: each is a build + registry + wiring-lock + test per AGENTS.md
  checklist; not a measurement wave.
- **Deliverable**: one new primitive/composition with passing locks.

---

## TODO167 plan (decided)

Pass order (infra first; each pass ends when its decision is determined, not
at the cap):

| pass | stage | what | cap (rows) | stop rule |
|---|---|---|---:|---|
| 0 | preflight + cleanup | doctor, archive store, stale lock/headers triage, blocked retries, configs + legality + rung-0 smoke | 30 | doctor exit 0; planned boxes legal; defects named |
| 1 | lazy optimization + re-measure | optimize the `lazy` settle path (host-sync/kernel promotion), lock test, re-measure 10 `unattributed` lazy cells; then **freeze code version** | 40 | lazy parity locked; 10 cells measured; version frozen |
| 2 | lead confirms (all 3) | recurrent/copy_task, attention/char_ngram, closed_form_ridge/char_ngram (frozen headers before first seed) | 80 | each CI decided or n_max |
| 3 | coverage (12-task panel, background) | `comp loop --tasks <panel> --gate coverage --results 5000` | 2000 | 223 unfinished panel entries driven to done or named gap |
| 4 | continual build + compare | expose continual competitors (EWC already exists as `elastic_consolidation`; add LwF/SI/replay) + a second continual task, then frozen-n compare on split_mnist + the second task | 120 | claim or capability gap; locks green |
| 5 | synthesis | reports, gates, capabilities, next brief, hygiene | 0 | all gates recorded; docs exist; checklist done |

**What is explicitly NOT in TODO167:**

- H7 interaction confirm — kept descriptive (n=5, mnist/pubmed) in the
  TODO166 report; reopen only if a later TODO chooses to.
- Unmapped-primitive sweep (Strategy C) — deferred; the 12-task coverage
  wave will incidentally measure some of it, but no dedicated rung 0–2 map.
- Whole 35-task coverage — deferred; TODO167 coverage is the 12-task panel.

### Pass 0 — preflight + cleanup (infra)

- `uv run comp doctor --results-dir results/exp`; record version/device in
  `results/plan/todo167/preflight.md`.
- Archive `results/exp` (56 MB, gitignored) to `results/archive/todo166/`
  (tarball) before TODO167 writes anything.
- Remove stale `results/exp/supervisor.lock` (verify `ps -p` first; the lock
  self-reclaims on the next loop but tidy it now).
- Triage the 10 `incomplete` (n=0) confirm claim entries in the report
  (citeseer, cora, dvs_gestures and the unpaired arms of digits/char_ngram
  confirms): record disposition in the report; do not delete batches.
- Retry the 2 `blocked` entries once at the current version:
  `forward_tangent` on `memristor_simulation`, `local_contrastive` on
  `sequential_mnist`.
- Write `results/plan/todo167/hypotheses.json` (lead-confirm hypotheses with
  blank `n_max`/seed lists until their ladders/pilots; continual hypotheses)
  and systems JSONs from `reference_system(task)` + `arm`; check
  `refusal_for` on every box.
- Rung-0 smoke for any new/changed primitive (`lazy` after optimization,
  new continual primitives).

### Pass 1 — lazy dynamics optimization + re-measure + code freeze

**Decision**: can `dynamics=lazy` run at L1 10-epoch budget without hitting
the timeout so that lazy coverage/confirms are affordable?

- Target: the 10 `unattributed` `dynamics=lazy` cells (acrobot, cifar10,
  fashion_mnist, kmnist, memristor_simulation, mnist, optical_mnist_sim,
  pendulum, sequential_mnist, spiking_mnist). Reference backend times out on
  MNIST; kernel backend reports "step parity failed" and resolves to reference
  in auto mode; explicit `--backend kernel` took 1432 s at 10 epochs.
- Profile `LazyStateDynamics._run_sweep` / `_update_hidden_layer`:
  per-layer `torch.dist(...).item()` host syncs every sweep, `op(...)`
  dispatch, and the kernel-promotion parity failure. Fix the named defect,
  add a lock test (parity + monotone energy + convergence), then re-measure.
- Re-measure the 10 cells at the optimized version; record verdicts.
- **Freeze the code version after this pass** (record in preflight). All
  subsequent confirms use fresh seeds and the frozen version.

### Pass 2 — lead confirms (all three)

Frozen confirm headers before first seed; paired fresh seeds; matched boxes:

| id | treatment vs reference | task | ruler | margin | pilot evidence |
|---|---|---|---|---:|---|
| H5a | `recurrent` vs `feedforward` | copy_task | val_acc ↑ | 0.01 | +0.15..+0.25 (n=3) |
| H5b | `attention` vs `feedforward` | char_ngram | val_ppl ↓ | 1.35 | −2.3..−2.7 ppl (n=3) |
| H6a | `closed_form_ridge` vs `null` | char_ngram | val_ppl ↓ | 1.35 | +0.28 ppl (n=3) |

- The TODO166 H5/H6 exploration batches lacked a matched feedforward/null
  reference on some tasks; each confirm must include the reference arm at the
  same task, box, epochs and fresh paired seeds.
- Pre-register `n_max` from the pilot paired sd: `clamp(ceil(7.85*(s/m)^2),
  5, 50)`; record the seed lists in `hypotheses.json` before the batch.
- If a treatment is refused/non-viable at the box, record the box statement
  and triage; do not convert to a mechanism verdict.

### Pass 3 — coverage wave on the 12 TODO166 panel tasks (background)

- Scope list: `mnist,digits,pubmed,proteins,breast_cancer,wine,xor,char_ngram,copy_task,spiral,pendulum_state,split_mnist`.
- Launch after Pass 1 freeze:
  `nohup uv run comp loop --gate coverage --tasks <list> --results 5000 --results-dir results/exp --workers 1 --device cuda > logs/todo167_coverage.log 2>&1 &`
- Target: the 223 unfinished legal panel entries (193 not_measured, 29 thin,
  1 unattributed). Gate comparison uses the same `--tasks` list.
- Poll ≤2 min; read lockfile and latest pass report before deciding the loop
  died; never launch a second supervisor while a live pid holds the lock.

### Pass 4 — continual: competitors + second task, then compare

- **Build (capability work, locks required)**:
  - `elastic_consolidation` (EWC) is already an update primitive. The repo
    has `core/continual` LwF, SI, replay, and arm factories
    (`core/continual/arms.py`) but they are not exposed as `comp measure`
    6-axis primitives. Expose the chosen competitors as update primitives
    (ParameterUpdateConfig + registry row + wiring/export locks + tests per
    AGENTS.md "Adding a New Ontology Primitive").
  - Second continual task: `split_mnist` is the only task declared
    `task_families=("vision","continual")`; `sequential_mnist` is tagged
    continual but declared vision. Register a second continual task (or
    declare/implement sequential task segmentation) with its task spec and
    lock.
- **Compare**: frozen n (5–10 seeds), paired fresh seeds, pre-registered
  margin, split_mnist + the second task; metrics: avg_forgetting,
  backward_transfer, mean_final_acc, task-1 acc; rulers from the tasks.
- **Stop rule**: claim or capability gap; each new primitive moves its test.

### Pass 5 — synthesis

- `comp report --gate plan --plan results/plan/todo167/cell_plan.json
  --results-dir results/exp`; `comp report --gate coverage --tasks <panel>`;
  `comp capabilities`; `comp doctor`.
- `docs/report/todo167/report.md` + `next-brief.md`; ledger; hygiene
  (`ruff format`, `ruff check`, strict `pyright`, tests); `git commit`.

**Budget ledger** (fill as passes complete):

| pass | cap | spent | remaining |
|---|---:|---:|---:|
| 0 preflight + cleanup | 30 | 30 | 0 |
| 1 lazy optimization + re-measure | 40 | 40 | 0 |
| 2 lead confirms | 80 | 350 (+40 pilots, +40 re-confirm) | 0 (decided) |
| 3 coverage lane (12-task panel) | 2000 | 417 | 1583 (gate PASS) |
| 4 continual build + compare | 120 | 36 (30 C1 + 6 smoke) | 0 (decided) |
| 5 synthesis | 0 | 0 | 0 |
| **total foreground** | **~270** | **~873** | |

**Success criteria:**

- Pass 0: doctor exit 0, store archived, stale lock/headers triaged,
  blocked retries recorded, planned configs legal, rung-0 smoke ok.
- Pass 1: lazy optimization has a failing-then-passing lock test; the 10
  unattributed lazy cells re-measured; code version frozen.
- Pass 2: all three lead confirms have frozen headers before first seed;
  each verdict is claim/coordinate/inconclusive with CI, MDE, margin, n.
- Pass 3: coverage gate counts before/after for the 12-task panel; each
  remaining unfinished entry is done or named as a gap/defect.
- Pass 4: competitors exposed through the 6-axis path (locks green), second
  continual task registered, frozen-n comparison decided.
- Defects have named mechanism + failing test + fix or are parked as gaps.
- Reports `docs/report/todo167/{report.md,next-brief.md}` exist; gates run;
  `comp doctor` exit 0; hygiene clean.

---

## Method contract (binding, from AGENTS.experimenting.md)

The full contract is in `AGENTS.experimenting.md`. Restated highlights for
this plan:

- **Rungs**: 0 wired, 1 trains, 2 viable across knob, 3 effect real
  (pre-registered `n_max`, paired CI), 4 competitive (matched boxes).
- **Exploration and confirmation are separate loops**; confirm headers are
  frozen before the first seed; exploration rows never enter a confirm
  interval; confirm seeds are fresh.
- **Ruler belongs to the task** (`ruler_for(task)` + `primary_pass_bar`);
  never default to `val_acc`.
- **Power gate**: a null is negative only when MDE ≤ margin; otherwise it is
  an inconclusive/coordinate result with effect, CI, MDE, margin, n needed.
- **Margins**: accuracy tasks `margin_for(task)`; loss/perplexity tasks 5 %
  of bar (char_ngram 1.35; pendulum_state 0.0666; lorenz_state 3.37;
  synthetic_forecast 0.0258).
- **n_max**: `clamp(ceil(7.85 * (s / margin)^2), 5, 50)` from the pilot
  paired difference sd; never peek/stop early.
- **Energy-min knobs**: `convergence_threshold >= 1e-3`,
  `StateDynamicsConfig.energy_minimization()` defaults (max_steps=10,
  convergence_threshold=1e-3, convergence_start=5); never `--three-points
  dynamics`.
- **Version pin**: record `comp doctor` version/device at the start of every
  pass; changing `computronium/`, `pyproject.toml`, `uv.lock`, device or
  libraries changes the version and invalidates reuse.
- **Never**: accept "algorithm doesn't work" without ladder + triage + test;
  run `pkill -f <pattern>` that matches your own command line; stop fixed-n
  early.

---

## Panel and rulers (from TODO166; unchanged unless the decision says so)

Core Panel A (8): mnist (val_acc ↑, bar 0.106, floor 1, margin 0.01,
medium), digits (0.100, floor 10, cheap), pubmed (0.399, floor 1, medium),
proteins (0.596, floor 1, medium), breast_cancer (0.632, floor 3, cheap),
wine (0.389, floor 1, cheap), xor (0.500, floor 10, cheap), char_ngram
(val_ppl ↓, bar 27.0, floor 1, margin 1.35, medium).

Extended Panel B: copy_task (val_acc ↑, bar 0.125, floor 5, cheap), spiral
(0.500, floor 1, cheap), pendulum_state (val_loss ↓, bar 1.331, floor 1,
margin 0.0666, cheap), split_mnist (val_acc ↑, bar 0.5316, floor 1, medium).
Anchor: cora (val_acc ↑, bar 0.316, margin 0.01, medium).

Full 29 above-bar tasks: acrobot, breast_cancer, char_ngram, cifar10,
circles, copy_task, delayed_cue, diabetes, digits, fashion_mnist, iris,
kmnist, lorenz_state, memristor_simulation, mnist, optical_mnist_sim,
pendulum_state, proteins, pubmed, quantum_circuit_learning,
sequential_mnist, spiking_mnist, spiral, split_mnist, synthetic_forecast,
tiny_shakespeare, usps, wine, xor.

Below-bar/deferred: cartpole, citeseer, cora (reference; schedule_free is
the valid anchor), dvs_gestures, graph_classification, pendulum.

---

## Reuse inventory

| Component | Use |
|---|---|
| `scripts/todo166_systems.py`, `scripts/todo166_confirm_systems.py` | config builders from `reference_system(task)` + `arm` (copy/adapt for TODO167; never hand-write a coordinate) |
| `computronium.measure.systems.reference_system` / `arm` / `refusal_for` | legal one-axis coordinates and legality index |
| `computronium.measure.claims`: `paired_stats`, `pool_effects`, `freeze_confirm`, `fresh_seed_lists`, `margin_for` | statistics, frozen headers, fresh seeds |
| `comp measure --systems ... --kind confirm --confirm-seeds ... --margin ...` | frozen confirm batch |
| `comp report --gate plan --plan <cell_plan> --results-dir results/exp` | declared campaign cells check |
| `comp report --gate coverage --results-dir results/exp` | coverage gate exit code + counts |
| `comp capabilities --results-dir results/exp --format json` | axis/primitives inventory (legal/measured/viable/kernel) |
| `comp loop --gate coverage --tasks <12-task list> --results 5000 --results-dir results/exp --workers 1 --device cuda` | background coverage supervisor (panel-scoped) |
| `components/core/continual/{arms,losses}.py` | existing LwF/SI/replay arms and losses to expose in Pass 4 |
| `scripts/defect_tracker.py --check-gaps` | defect traceability lock |
| `results/plan/todo166/hypotheses.json` | TODO166 pre-registration record (version 02c2608b) |

---

## Quick reference commands

```bash
# Pass 0
uv run comp doctor --results-dir results/exp
uv run comp report --gate coverage --results-dir results/exp
uv run comp capabilities --results-dir results/exp --format json --out /tmp/caps.json
# archive / cleanup
ls results/exp/*.sqlite3 | wc -l
tar czf results/archive/todo166/results-exp-20261225.tar.gz -C results/exp .
ps -p $(python3 -c "import json;print(json.load(open('results/exp/supervisor.lock'))['pid'])")
# stale confirm/blocked triage
sqlite3 results/exp/memristor_simulation-explore-*.sqlite3 "SELECT status,cause,error FROM results WHERE status!='ok' LIMIT 5"

# Pass 1: lazy optimization + re-measure the 10 unattributed cells (then freeze)
uv run comp measure --systems results/plan/todo167/lazy_unattributed.json \
  --task <task> --fidelity L1 --epochs 10 --seeds 1 --results-dir results/exp

# Pass 2: lead confirms — shape; real seeds/header pre-registered first
uv run comp measure --systems results/plan/todo167/confirm_copy_task_recurrent.json \
  --task copy_task --fidelity L1 --epochs 10 --seeds 1 --results-dir results/exp \
  --kind confirm --confirm-seeds "<list1>;<list2>" --margin 0.01

# Pass 3: coverage lane (after code freeze), panel-scoped
nohup uv run comp loop --gate coverage \
  --tasks mnist,digits,pubmed,proteins,breast_cancer,wine,xor,char_ngram,copy_task,spiral,pendulum_state,split_mnist \
  --results 5000 --results-dir results/exp --workers 1 --device cuda \
  > logs/todo167_coverage.log 2>&1 &

# Gates at close
uv run comp report --gate plan --plan results/plan/todo167/cell_plan.json \
  --results-dir results/exp
uv run comp report --gate coverage \
  --tasks mnist,digits,pubmed,proteins,breast_cancer,wine,xor,char_ngram,copy_task,spiral,pendulum_state,split_mnist \
  --results-dir results/exp
uv run comp doctor --results-dir results/exp
```

---

## Progress (fill as passes complete)

### Pass 0 — preflight + cleanup (completed 2026-12-25)

- `comp doctor`: exit 0, code `9cefc3b90f240fc9`, device cuda, Python 3.14.7 /
  torch 2.15.0+cu132.
- Archive: `results/archive/todo166/results-exp-20261225.tar.gz` (6.8 MB).
- Stale `results/exp/supervisor.lock` (pid 158071, dead) removed.
- Incomplete confirm claims triaged (8 earlier-campaign headers, not
  TODO166); kept for history, cited nowhere.
- Blocked retries both **ok** at current version (L1, epochs 2, seed 0):
  - `memristor_simulation forward_tangent` → `memristor_simulation-explore-20261225T135859.sqlite3`
  - `sequential_mnist local_contrastive` → `sequential_mnist-explore-20261225T140057.sqlite3`
- `scripts/todo167_systems.py --out results/plan/todo167`:
  3 lead-confirm files + 10 lazy files + `cell_plan.json` (16 cells).
- `results/plan/todo167/hypotheses.json` written (H5a/H5b/H6a pilots,
  n_max 50/5/5 per list, fresh seeds start at 3).
- Panel coverage baseline (12 tasks): legal 577 — measured 358, not_measured
  193, thin 29, unattributed 1, blocked 0 (the 2 retries moved out of
  blocked).
- Plan gate on TODO167 cell plan: 6/16 qualified; 10 missing = the lazy
  cells (to be measured in Pass 1).

### Pass 1 — lazy optimization + re-measure + freeze

- Implemented the CUDA compiled Gauss-Seidel fast path:
  - `_lazy_settle_chunk` in `computronium/ontology/_settle_kernel.py`
    (`torch.compile`, documented parity with the eager sweep: sweep-start
    clamp, per-layer in-place hidden update, bounded norm, residual, nudge).
  - `LazyStateDynamics` compiled driver with per-chunk convergence check;
    `StateDynamicsConfig.lazy(compiled=True, compiled_chunk_size=5)`.
  - Gated to CUDA digital feedforward stacks; CPU, telemetry (`on_step`),
    pool/graph contexts and non-digital substrates fall back to eager.
  - Eager `_run_sweep` now accumulates the max delta on device (one host
    read per sweep instead of per layer).
- Lock test `tests/integration/test_lazy_compiled_settle.py` (chunk parity,
  CUDA compiled-vs-eager parity, `on_step` fallback, config round-trip);
  timeout marker + KNOWN_LONG row.
- Measured on an MNIST-shaped stack: 331 -> 84 ms/step (~4×), parity 7e-7.
- Code frozen: `comp doctor` version **77dc2f3a6374478d** (commit `62ad45c0`).
- All 10 unattributed `dynamics=lazy` cells re-measured at the frozen version
  (`logs/todo167_lazy.log`, 2026-12-25T15:37Z): 10/10 `ok`, all 10 moved
  from `unattributed` to `thin` (1 seed; second seed on panel cells comes
  from the Pass 3 coverage lane). Store-wide `unattributed` = 0,
  `blocked` = 0; `dynamics=lazy` = 23 measured, 10 thin, 2 refused.
- `results/plan/todo167/hypotheses.json` version pin updated to the frozen
  code version `77dc2f3a6374478d` before any confirm seed ran.

### Pass 2 — lead confirms (headers frozen, seeds running)

- `scripts/todo167_freeze_confirm.py` created all three confirm batch headers
  **before the first seed** at code version `77dc2f3a6374478d`:
  `results/exp/todo167-confirm-h5a.sqlite3` (200 rows),
  `todo167-confirm-h5b.sqlite3` (20 rows), `todo167-confirm-h6a.sqlite3`
  (20 rows). Paired fresh seed lists and margins from `hypotheses.json`.
- Running sequentially in background (`logs/todo167_confirm.log`): H5b →
  H6a → H5a.
- **Methodological correction (H5b/H6a)**: the TODO166 pilot statistics in
  `hypotheses.json` were cross-batch/cross-coordinate, so the claim gate's
  `direction_check_before` (paired earlier same-hash rows) fails on the first
  H5b batch: `descriptive`, effect +2.6405 [2.3733, 2.9077], n=10,
  p=0.00195. H5a's pilot *is* paired (`copy_task-explore-20261223T025255`)
  and passes. Fresh paired pilots (seeds 0,1,2, at frozen version
  `77dc2f3a`) are running (`logs/todo167_pilots.log`); new frozen confirm
  headers with seeds 13..22 (`todo167-confirm-h5b-v2`,
  `todo167-confirm-h6a-v2`) were frozen after the pilots, and the paired
  pilot direction check passes (+2.508 ppl for H5b; +0.853 ppl over 13
  common seeds for H6a). The whole-store claim check then flagged
  `two_fresh_disjoint_lists` for v2 (TODO166's earlier confirm used seeds
  13/14 on the reference), so final headers `-v3` freeze seeds 33..42,
  verified fresh by `fresh_seed_lists`.
- **H5b decided: CLAIM** (`todo167-confirm-h5b-v3`, 20 rows, n=10, effect
  +2.6659 ppl, CI [2.4912, 2.8406], p=0.00195, MDE 0.2163, margin 1.35,
  all claim checks passed).
- **H6a decided: NEGATIVE** (`todo167-confirm-h6a-v4`, 20 rows, n=10,
  effect +0.3846 ppl, CI [0.1687, 0.6006], p=0.00586, MDE 0.2675 ≤
  margin 1.35, all checks passed): the pilot's +0.28 ppl lead is real but
  below the practical margin. H6a's v3 batch reused its reference rows from
  H5b-v3 (seed overlap), so v4 froze disjoint seeds 43..52.
- **H5a decided: CLAIM** (`todo167-confirm-h5a`, 200 rows, n=100,
  effect +0.1348 val_acc, CI [0.1238, 0.1457] (well above margin 0.01),
  p=1e-4, n=100, all checks passed).
- Pass 2 complete: 2 claims (H5a, H5b), 1 powered negative (H6a), all at
  frozen version `77dc2f3a6374478d`.

### Pass 3 — coverage lane (background, started after freeze)

- Baseline panel coverage (`--tasks <12-task list>`): legal 577 — measured
  358, not_measured 193, thin 29, unattributed 1, blocked 0.
- `comp loop --gate coverage --results 5000 --workers 1 --device cuda` finished
  (`logs/todo167_coverage.log`): pass 0 startup 194 written/ok, pass 1 short
  223 written/ok, 417 rows spent, **coverage gate PASS** on the 12-task panel
  (legal 577, illegal 263, 0 unfinished). Baseline → after: 193 not_measured,
  29 thin, 1 unattributed → 0.

### Pass 4 — continual competitors (implemented, C1 running)

- `results/plan/todo167/pass4_design.md`: EWC and SI are **already** exposed
  as update primitives; `_run_continual_training` never calls
  `update.consolidate()` at task boundaries (named defect); LwF/replay need
  trainer-level loss/data hooks (named capability gap); `PermutedMNIST` with
  `set_task` exists and is the second continual task to register.
- Implemented after the frozen-version batches finished (new code version
  **39545378f21c5ce6**, `comp doctor` exit 0):
  - `_consolidate_continual_boundary` in
    `computronium/experiment/kernel/_trainer_utils.py`: calls
    `update.consolidate(params)` (and `start_task()` for SI) between
    sub-tasks; `_create_continual_trainer` extracted to keep complexity
    within Ruff limits.
  - `permuted_mnist` registered in `task_registry.py` (vision + continual,
    bar 0.119), `domains/registry.py` (`SUPPORTED_TASKS`), and
    `domains/factory.py` (constructs existing `PermutedMNIST`).
  - Failing-then-passing tests:
    `tests/integration/test_continual_boundary_consolidation.py`,
    `tests/integration/test_permuted_mnist_continual_task.py`.
  - `results/plan/todo167/c1_preregistration.json` + `scripts/todo167_continual_systems.py`
    freeze the paired n=5 plan (arms euclidean/EWC/SI, split_mnist 5
    segments, permuted_mnist 3 segments, margin 0.05 on avg_forgetting and
    mean_final_acc). C1 ran (`logs/todo167_c1.log`, 30 rows ok):
    - split_mnist EWC vs euclidean: avg_forgetting −0.2427
      [−0.2635, −0.2220], mean_final_acc +0.1644 [0.1423, 0.1866],
      n=5, MDE ≤ 0.05 → **CLAIM** (last-task val_acc 0.8009 vs 0.9781).
    - split_mnist SI: avg_forgetting +0.0288 [−0.0127, 0.0703]
      (powered null), mean_final_acc −0.0528 [−0.0900, −0.0155].
    - permuted_mnist EWC/SI: mean_final_acc −0.2840 / −0.2816
      (CI well below −0.05) → **NEGATIVE**; forgetting diffs inconclusive.
    - Named capability limits: LwF/replay need trainer-level loss/data hooks;
      SI diverged on uncapped permuted_mnist smoke (Ω = W/(Δ²+ε), ε=1e-3).
- Hygiene: `uv run ruff format --check` / `ruff check` / `pyright` clean on
  all Pass 1 + Pass 4 changed files and scripts; 45 lock/integration tests
  pass. Global `ruff` 0.15.9 rejects `line-too-long` in `pyproject.toml`;
  project-pinned `uv run ruff` 0.17.5 is the toolchain to use.
### Pass 5 — synthesis (completed 2026-12-25)
- Gates: plan PASS (16/16 cells), 12-task coverage PASS (legal 577, 0
  unfinished), `comp doctor` exit 0 (`39545378f21c5ce6`),
  `defect_tracker --check-gaps` clean, capabilities 70/70 legal primitives
  measured (64 viable, 10 kernel_verified).
- Reports written: `docs/report/todo167/report.md`, `next-brief.md`.

---

## Plan-close checklist (fill as work completes)

- [x] Decisions recorded in this file before Pass 0. (done 2026-12-25)
- [x] `comp doctor` exit 0 at start and end; code version frozen after Pass 1
      (`77dc2f3a6374478d`), Pass 4 version `39545378f21c5ce6` recorded.
- [x] Pass 0: store archived; stale lock removed; incomplete claims triaged;
      blocked entries retried; configs legal; rung-0 smoke ok.
- [x] Pass 1: lazy optimization lock test (failing-then-passing); 10
      unattributed lazy cells re-measured; code version frozen.
- [x] Pass 2: `hypotheses.json` written before confirm seeds; headers frozen
      before first seed; all three lead confirms decided (2 claims, 1 negative).
- [x] Pass 3: coverage counts before/after on the 12-task panel; unfinished
      entries done (223 → 0; gate PASS).
- [x] Pass 4: continual competitors (EWC/SI) wired through the 6-axis path
      with boundary consolidation (locks green); `permuted_mnist` registered;
      frozen-n compare decided (split_mnist EWC claim, permuted_mnist negative).
- [x] H7 kept descriptive (no confirm) — recorded in report.
- [x] Defects have named mechanism + failing test; `defect_tracker` clean.
- [x] `docs/report/todo167/report.md` + `next-brief.md` written.
- [x] Hygiene: `ruff format`, `ruff check`, strict `pyright`, tests.
- [x] Ledger updated; commit made.
