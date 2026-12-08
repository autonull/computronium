## What is Computronium

Computronium ships three layers, each usable independently. This is the single
capability inventory; the primitive lists live once under
[the 6-axis ontology](#the-6-axis-ontology), and what is designed rather than
built lives in [Status and scope](#status-and-scope).

| Layer | What it is | What you get |
|---|---|---|
| **ML library** (`computronium` core) | Composable 6-axis learning systems behind one training API | Any coordinate of Substrate × Geometry × StateDynamics × Plasticity × CreditAssignment × ParameterUpdate (5-D systems are `P = NullPlasticity`); Backprop, EqProp, FA, DFA, Forward-Forward, PEPITA, Target Prop, Predictive Coding, Hebbian/STDP, SNN, TileNet and 6-D joint rules under one `SystemTrainer`; digital, memristive, neuromorphic, optical and quantum substrates; spectral-radius, Lyapunov, settling-time, basin-stability and free-energy analysis; frozen-θ ψ lifecycles and a credit-swap demo |
| **Experiment lab** (`computronium.lab`) | Box → `CellSpec` → worker pool → SQLite → paired report | A reference and one-axis moves at matched seeds, or a TPE search with one promotion pass; <!-- gen:policy_count --> searched knobs and <!-- gen:objective_count --> objectives (<!-- gen:measured_objective_count --> measured); one append-only row per cell, a watchdog and a crash row per cell; a report that names every ruler, box and n |
| **Scientific program** (hypotheses + governance) | Motivating hypotheses on locality, plasticity, stability and physical constraints; standalone CEEC governance ledger | Labeled empirical investigation — every claim carries a verification level; a fairness contract, pre-registered thresholds, generated identity cards, a corrections log, and three findings that survived audit ([findings this project owns](docs/FINDINGS.md)). The motivating hypothesis is an *agenda*, not a result |

**Claim-strength discipline.** Every claim in this README is labeled by its verification level: (1) analytical, (2) machine-checked, (3) certified numerical, (4) sampled numerical, (5) empirical. Levels are defined in `computronium.verification` and enforced against banned overclaim phrases.
