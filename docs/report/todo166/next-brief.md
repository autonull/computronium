# Next Brief — Post-TODO166

## What We Learned

1. **Update × Credit interaction is the headline**: schedule_free's advantage on PubMed (0.776 vs 0.282) *requires* gradient credit. Forward_tangent collapses both. This is a genuine interaction, not a main effect.

2. **Lazy dynamics are slow but correct**: Gauss-Seidel converges to same fixed point as Jacobi (energy_minimization) in fewer sweeps, but Python overhead makes it ~50× slower per epoch. Kernel backend fixes this.

3. **Continual learning is real but costly**: elastic_consolidation reduces forgetting (0.399 vs 0.419) but sacrifices peak accuracy (task-1: 0.980 vs 0.995). No free lunch.

4. **Energy trajectories are measurable**: Per-epoch Hopfield energy + val_acc curves captured for 3 updates × 2 tasks. schedule_free descends faster early.

5. **Coverage is still sparse**: 287 not_measured, 493 thin out of 1623 legal pairs. The space is large; we mapped the promising regions.

---

## Open Questions (Requiring More Seeds)

| Question | Current Evidence | Needed |
|----------|------------------|--------|
| Does schedule_free beat euclidean on PubMed at n=20? | 5 seeds: 0.776 vs 0.282, p<0.001 | Confirm with fresh seeds |
| Is forward_tangent *always* harmful? | MNIST/PubMed: yes; other tasks untested | Test on spiral, xor, proteins |
| Does lazy dynamics generalize beyond feedforward? | Only tested on feedforward MNIST | Test on recurrent, graph |
| C1: Does elastic_consolidation help on longer sequences? | Split MNIST (5 tasks) only | Split CIFAR, permuted MNIST |

---

## Recommended Next Campaigns

### TODO167: Interaction Deepening (2-3 weeks)
**Focus**: Replicate H7 factorial at n=20 seeds; add spiral, proteins, char_ngram tasks.
- 8 arms × 5 tasks × 20 seeds = 800 rows
- Pre-register in hypotheses.json with margin=0.01, n_max=30

### TODO168: Dynamics at Scale (2 weeks)
**Focus**: lazy vs energy_minimization on larger models (hidden=256, layers=4) + GPU kernel benchmarking.
- Measure sweep count, walltime, memory
- Target: prove Gauss-Seidel sweep advantage survives kernel overhead

### TODO169: Continual Benchmark Suite (3 weeks)
**Focus**: Standardize split_mnist, split_cifar, permuted_mnist, rotated_mnist.
- Compare: elastic_consolidation, EWC, LwF, SI, ER
- Report: forgetting, backward transfer, forward transfer, compute overhead

### TODO170: Coverage Completion (Background, ongoing)
**Focus**: Drive not_measured → 0 for digital+feedforward+instantaneous subspace.
- Target: 5000 results via comp loop
- Gate: coverage PASS

---

## Technical Debt to Address

1. **Lazy dynamics Python bottleneck** — Move Gauss-Seidel loop to Triton kernel (priority for TODO168)
2. **Hypotheses.json versioning** — Add code_sha to each entry for reproducibility
3. **Energy trajectory storage** — Currently in curve field; add dedicated energy_curve table
4. **Continual task registry** — split_mnist is ad-hoc; register proper continual tasks
5. **Defect tracker** — 4 triaged defects need failing tests + moved cells

---

## Resource Estimates

| Campaign | GPU-hours | Walltime (1×A100) | Priority |
|----------|-----------|-------------------|----------|
| TODO167 | ~200 | 2 weeks | High |
| TODO168 | ~100 | 1 week | High |
| TODO169 | ~300 | 3 weeks | Medium |
| TODO170 | ~500 | Background | Low |

---

## Immediate Actions (This Week)

- [ ] Pin `docs/figures/manifest.json` via gallery lock for H7 factorial + energy trajectories
- [ ] Write failing tests for 4 triaged defects; move cells to defect_tracker
- [ ] Run hygiene: `ruff format`, `ruff check`, strict `pyright`, `pytest --cov`
- [ ] Archive results/exp to S3/backup
- [ ] Update TODO166.md with final progress (this brief serves as closure)