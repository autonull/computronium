# The lab report: a page with its figures

- stores: `results/lab/todo130/v1.sqlite3`, `results/lab/todo130/digits.sqlite3`
- cells: 1267
- defects: 183 (102 open)
- figures: 6
- the page is a query over the stores; no cell was spent

## The remarkable results the report names

1. **The first claim** — `geometry=attention` at `digits`, +0.0939 [+0.0356, +0.1483], p=0.0463, MDE 0.0569, 5 paired seeds — the first reference move in the ledger with a CI, a p-value and a pre-registration.
2. **The screen is a valid dev unit** — the 2-seed verdict agrees with the claim's 5-seed verdict on **14 of 14** arms read at both — the reason a screen can spend 40 % of a claim's cells.
3. **A chance-level ladder point learns under a moved law** — `digits`: 33 of 41 arms closed (8 open, by axis: unmoved 1, update 7) and `schedule_free` at `step_size=0.1` read 0.0917 under feedforward and 0.6806 under attention.
4. **The law fix at a claim-strength read** — `breast_cancer`: 9 of 20 arms closed at five seeds (11 open).
5. **The library is closed under its index** — 75 primitives over 6 axes resolve in the freeze, 0 unresolved boxes.
6. **What is not a result** — 94 open defects, 0 timeouts, 0 job errors — the queue is work, not a page. No error cause is open: the queue is the below-bar arms, not a claim.

## The figures

### Figure 1 — The effect tensor

- store(s): `results/lab/todo130/v1.sqlite3`, `results/lab/todo130/digits.sqlite3`
- task(s): `breast_cancer`, `cartpole`, `char_ngram`, `cifar10`, `digits`
- seeds: 0, 1, 2, 3, 4
- n: 173
- shows: primitives × tasks; every cell is a claim, a coordinate or a negative

![The effect tensor](figures/effect_tensor.png)

### Figure 2 — The profiles

- store(s): `results/lab/todo130/v1.sqlite3`, `results/lab/todo130/digits.sqlite3`
- task(s): `breast_cancer`, `cartpole`, `char_ngram`, `cifar10`, `digits`
- seeds: 0, 1, 2, 3, 4
- n: 1092
- shows: each task's ruler distribution against its declared bar

![The profiles](figures/profiles.png)

### Figure 3 — The screen

- store(s): `results/lab/todo130/digits.sqlite3`
- task(s): `digits`
- seeds: 0, 1, 2, 3, 4
- n: 14
- shows: screen, n=2; claim, n=5: 14 of 14 arms read at both have the same verdict

![The screen](figures/screen.png)

### Figure 4 — The law fix

- store(s): `results/lab/todo130/digits.sqlite3`
- task(s): `digits`
- seeds: 0, 1, 2, 3, 4
- n: 41
- shows: closed chance-level arms against the open arms, grouped by axis; 2 quarantined beside them

![The law fix](figures/law_fix.png)

### Figure 5 — The campaign

- store(s): `results/lab/todo130/v1.sqlite3`
- task(s): `acrobot`, `breast_cancer`, `cartpole`, `char_ngram`, `cifar10`
- seeds: 0, 1, 2, 3, 4
- n: 1013
- shows: 1013 cells and their open defects over 8.0 h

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
- no claim at a screen's seeds; no screen at a claim's price.

Freeze: `configs/lab/capability.json` names 75 primitives over 35 tasks and 6 axes.

Campaign store: `results/lab/todo130/v1.sqlite3`; figure 5 reads 1013 cells and 140 defects.
