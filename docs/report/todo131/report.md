# The lab report: a page with its figures

- stores: `results/lab/todo130/v1.sqlite3`, `results/lab/todo130/digits.sqlite3`, `results/lab/todo131/replicate.sqlite3`
- cells: 3845
- defects: 315 (162 open)
- figures: 6
- registrations: 5 committed, 4 claim(s), 1 without cells, 1 unregistered
- the page is a query over the stores; no cell was spent

## The remarkable results the report names

1. **The first claim** — `geometry=attention x substrate=analog` at `copy_task`, +0.0265 [+0.0107, +0.0415], p=0.0076, MDE 0.0155, 5 paired seeds, verdict claim (replicated); registered at `configs/lab/digits_33efaac81b0d6423_04cebdb5e5a5c60e.json`.
2. **A pre-registered claim** — `update=ortho_adam` at `breast_cancer`, +0.4842 [+0.3772, +0.5912], p=0.0043, MDE 0.1080, 5 paired seeds, verdict claim (single-task); registered at `configs/lab/breast_cancer_5aa28504203bf290_567ae13db51c8d81.json`.
3. **A pre-registered claim** — `geometry=conv` at `digits`, +0.8072 [+0.7744, +0.8350], p=0.0076, MDE 0.0306, 5 paired seeds, verdict claim (single-task); registered at `configs/lab/digits_81833ed493c8d5ee_311321e97b7ce6fc.json`.
4. **A claim no registration names** — `geometry=attention` at `digits`, +0.0939 [+0.0356, +0.1483], p=0.0463, MDE 0.0569, 5 paired seeds, verdict claim — the interval is measured, the registration is missing, so the page names a gap, not a claim.
5. **A pre-registration that is not a claim** — `geometry=attention x substrate=analog` at `digits`, +0.0317 [+0.0022, +0.0656], p=0.1206, MDE 0.0320, 5 paired seeds, verdict coordinate (single-task); registered at `configs/lab/digits_33efaac81b0d6423_04cebdb5e5a5c60e.json`.
6. **A pre-registration without cells** — `geometry=conv` at `spiral` (single-task); registered at `configs/lab/spiral_81833ed493c8d5ee_311321e97b7ce6fc.json` — no cell measures both arms, so it is a plan, not a claim.
7. **A pre-registration that is not a claim** — `geometry=recurrent` at `synthetic_forecast`, -0.0016 [-0.0029, +0.0001], p=0.1297, MDE 0.0015, 5 paired seeds, verdict negative (single-task); registered at `configs/lab/synthetic_forecast_81833ed493c8d5ee_a11509df854c9fef.json`.
8. **The screen is a valid dev unit** — the 2-seed verdict agrees with the claim's 5-seed verdict on **20 of 20** arms read at both — the reason a screen can spend 40 % of a claim's cells.
9. **A chance-level ladder point learns under a moved law** — `digits`: 41 of 61 arms closed (20 open, by axis: credit 11, dynamics 5, geometry 1, plasticity 2, substrate 1) and `schedule_free` at `step_size=0.1` read 0.0917 under feedforward and 0.6806 under attention.
10. **The law fix at a claim-strength read** — `breast_cancer`: 43 of 43 arms closed at five seeds (0 open).
11. **The library is closed under its index** — 75 primitives over 6 axes resolve in the freeze, 0 unresolved boxes.
12. **What is not a result** — 162 open defects, 0 timeouts, 0 job errors — the queue is work, not a page. The 99 open error cause(s) are the next defects: a composer's missing shape or a rule's refusal, not a claim.

## The figures

### Figure 1 — The effect tensor

- store(s): `results/lab/todo130/v1.sqlite3`, `results/lab/todo130/digits.sqlite3`, `results/lab/todo131/replicate.sqlite3`
- task(s): `breast_cancer`, `cartpole`, `char_ngram`, `cifar10`, `circles`, `digits`
- seeds: 0, 1, 2, 3, 4, 5, 6, 7, 8, 9
- n: 258
- shows: primitives × tasks; every cell is a claim, a coordinate or a negative

![The effect tensor](figures/effect_tensor.png)

### Figure 2 — The profiles

- store(s): `results/lab/todo130/v1.sqlite3`, `results/lab/todo130/digits.sqlite3`, `results/lab/todo131/replicate.sqlite3`
- task(s): `breast_cancer`, `cartpole`, `char_ngram`, `cifar10`, `circles`, `digits`
- seeds: 0, 1, 2, 3, 4, 5, 6, 7, 8, 9
- n: 1817
- shows: each task's ruler distribution against its declared bar

![The profiles](figures/profiles.png)

### Figure 3 — The screen

- store(s): `results/lab/todo130/v1.sqlite3`
- task(s): `breast_cancer`
- seeds: 0, 1, 2, 3, 4
- n: 20
- shows: screen, n=2; claim, n=5: 20 of 20 arms read at both have the same verdict

![The screen](figures/screen.png)

### Figure 4 — The law fix

- store(s): `results/lab/todo130/v1.sqlite3`, `results/lab/todo130/digits.sqlite3`
- task(s): `digits`
- seeds: 0, 1, 2, 3, 4, 5, 6, 7, 8, 9
- n: 61
- shows: closed chance-level arms against the open arms, grouped by axis; 2 quarantined beside them

![The law fix](figures/law_fix.png)

### Figure 5 — The campaign

- store(s): `results/lab/todo130/v1.sqlite3`
- task(s): `acrobot`, `breast_cancer`, `cartpole`, `char_ngram`, `cifar10`, `circles`, `citeseer`, `digits`, `iris`, `synthetic_forecast`, `wine`, `xor`
- seeds: 0, 1, 2, 3, 4, 5, 6, 7, 8, 9
- n: 3028
- shows: 3028 cells and their open defects over 1.0 h

![The campaign](figures/campaign.png)

### Figure 6 — The library

- store(s): `configs/lab/capability.json`
- task(s): `acrobot`, `breast_cancer`, `cartpole`, `char_ngram`, `cifar10`, `circles`, `citeseer`, `copy_task`, `cora`, `delayed_cue`, `diabetes`, `digits`, `dvs_gestures`, `fashion_mnist`, `graph_classification`, `iris`, `kmnist`, `lorenz_state`, `memristor_simulation`, `mnist`, `optical_mnist_sim`, `pendulum`, `pendulum_state`, `proteins`, `pubmed`, `quantum_circuit_learning`, `sequential_mnist`, `spiking_mnist`, `spiral`, `split_mnist`, `synthetic_forecast`, `tiny_shakespeare`, `usps`, `wine`, `xor`
- seeds: —
- n: 75
- shows: 75 primitives × 6 axes; 0 unresolved boxes

![The library](figures/library.png)

## What the page is not

- no fixed report per question: the page is a query over the stores;
- no figure without its store, task, seeds and n;
- a claim's evidence is its registration, not a reference move;
- no claim at a screen's seeds; no screen at a claim's price.

Freeze: `configs/lab/capability.json` names 75 primitives over 35 tasks and 6 axes.

Campaign store: `results/lab/todo130/v1.sqlite3`; figure 5 reads 3028 cells and 272 defects.
