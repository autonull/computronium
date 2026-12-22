# TODO166 — Scientific program: schedule_free + graph geometry on 29 validated tasks

## Why

29 of 35 tasks train above bar with reference cell at L0/1epoch. One primitive (`schedule_free`) and one geometry (`graph`) are SEC-validated on cora. **Use what works to produce scientific results**, not more tuning loops.

## Scope

| Validated component | Evidence |
|---------------------|----------|
| Reference cell (digital/feedforward/instantaneous/null/gradient/euclidean) | 29/35 tasks above bar |
| `update=schedule_free` | cora: rung 3 d=0.816, rung 4 d=0.484 vs reference |
| `geometry=graph` | 96 cells at bar on graph_classification; only geometry that works |

## Research questions

1. **Does schedule_free scale on graphs?** cora → citeseer → pubmed → proteins
2. **Does schedule_free generalize beyond graphs?** mnist, cifar10, char_ngram, tabular
3. **Credit assignment map:** Which credit (gradient/fa/hebbian/eqprop) works on which task?
4. **Substrate map:** When does noisy/quantum substrate help vs digital?
5. **Energy landscape:** What does schedule_free's energy trajectory look like vs adam/SGD?
6. **Transfer/continual learning:** split_mnist, sequential_mnist — catastrophic forgetting?
7. **Sparsity emergence:** Does energy-minimization find sparse solutions?

## Experimental design

### Ladder 1: Schedule_free scaling on graphs (L1, 10 epochs, 5 seeds)

| Task | Nodes | Edges | Classes | Pass bar | Split |
|------|-------|-------|---------|----------|-------|
| cora | 2,708 | 5,429 | 7 | 0.316 | fixed |
| citeseer | 3,327 | 4,732 | 6 | 0.2107 | fixed |
| pubmed | 19,717 | 44,338 | 3 | 0.3994 | fixed |
| proteins | ~1,113 | ~39K | 2 | 0.5964 | fixed |

**System config template:**
```json
{
  "substrate": "digital",
  "dynamics": "instantaneous",
  "geometry": "graph",
  "update": "schedule_free",
  "plasticity": "null",
  "credit": "gradient",
  "readout": "euclidean",
  "params": {"update.step_size": 0.00316, "geometry.hidden_dim": 64, "geometry.num_layers": 2}
}
```

**Variants:**
- `schedule_free` step_size: 1e-4, 3.16e-3, 1e-2 (from rung 2 best 3.16e-3)
- `euclidean/gradient` reference (matched credit/geometry): update="euclidean"
- `adam` baseline (where supported): update="adam"

**Measure:** val_acc, train time/epoch, peak memory, energy trajectory (log every epoch)

### Ladder 2: Schedule_free on non-graph tasks (L1, 10 epochs, 5 seeds)

| Task | Pass bar | Reference score | Geometry | Config space |
|------|----------|-----------------|----------|--------------|
| mnist | 0.1000 | 0.95 | feedforward | schedule_free ss ∈ {1e-4, 3e-3, 1e-2} vs adam |
| cifar10 | 0.1000 | 0.40 | feedforward | schedule_free ss ∈ {1e-4, 3e-3, 1e-2} vs adam |
| char_ngram | 27.0 (ppl) | 20.68 ppl | recurrent | schedule_free ss ∈ {1e-4, 3e-3, 1e-2} vs adam |
| breast_cancer | 0.6316 | 0.84 | feedforward | schedule_free ss ∈ {1e-4, 3e-3, 1e-2} vs adam |
| spiral | 0.5000 | 0.83 | feedforward | schedule_free ss ∈ {1e-4, 3e-3, 1e-2} vs adam |
| digits | 0.1000 | 0.41 | feedforward | schedule_free ss ∈ {1e-4, 3e-3, 1e-2} vs adam |

**System config template (vision/tabular):**
```json
{
  "substrate": "digital",
  "dynamics": "instantaneous",
  "geometry": "feedforward",
  "update": "schedule_free",
  "plasticity": "null",
  "credit": "gradient",
  "readout": "euclidean",
  "params": {"update.step_size": 0.00316, "geometry.hidden_dim": 64, "geometry.num_layers": 2, "geometry.input_dim": 784, "geometry.output_dim": 10}
}
```

**System config template (sequence - char_ngram):**
```json
{
  "substrate": "digital",
  "dynamics": "instantaneous",
  "geometry": "recurrent",
  "update": "schedule_free",
  "plasticity": "null",
  "credit": "gradient",
  "readout": "euclidean",
  "params": {"update.step_size": 0.00316, "geometry.hidden_dim": 64, "geometry.num_layers": 2}
}
```

### Ladder 3: Credit assignment sweep (L0, 1 epoch, 3 seeds × 12 tasks × 6 credits)

**Tasks:** mnist (bar 0.10), cifar10 (0.10), cora (0.316), pubmed (0.399), char_ngram (27.0 ppl), breast_cancer (0.632), diabetes (1.0 loss), copy_task (0.125), delayed_cue (0.10), spiral (0.50), digits (0.10), proteins (0.596)

**Geometry per task:** graph for {cora, pubmed, citeseer, proteins, graph_classification}, feedforward for {mnist, cifar10, digits, fashion_mnist, kmnist, usps, spiral, circles, split_mnist, sequential_mnist, spiking_mnist, breast_cancer, diabetes, wine, iris, xor}, recurrent for {char_ngram, tiny_shakespeare, copy_task, delayed_cue, sequential_mnist}, tile for {dvs_gestures}

**Credits (credit_type values):**
- gradient (reference): credit_type="gradient"
- forward_tangent (FA): credit_type="forward_tangent", estimator_samples=8
- local_goodness (hebbian): credit_type="local_goodness", local_objective="ff"
- pepita (eqprop): credit_type="pepita", gamma=0.05
- random_projections (FA variant): credit_type="random_projections", feedback_scale=0.01
- thermodynamic_contrast: credit_type="thermodynamic_contrast", beta=0.5

**Fixed:** substrate=digital, dynamics=instantaneous, update=euclidean, plasticity=null, readout=euclidean

**Measure:** val_acc, above-bar?, energy at convergence

### Ladder 4: Substrate sweep (L0, 1 epoch, 3 seeds × 12 tasks)

**Tasks:** mnist, cifar10, cora, pubmed, char_ngram, breast_cancer, diabetes, copy_task, delayed_cue, spiral, digits, proteins

**Geometry per task:** (same as Ladder 3)

**Substrates:** digital (ref), noisy {noise_level: 0.1, 0.5, 1.0}, quantum (where available)

**Fixed:** dynamics=instantaneous, update=euclidean, plasticity=null, credit=gradient, readout=euclidean

**Measure:** val_acc, variance across seeds

### Ladder 5: Energy landscape (L1, 20 epochs, 1 seed × 4 tasks)

**Tasks:** mnist (feedforward), cifar10 (feedforward), cora (graph), pubmed (graph)

**Systems:**
1. schedule_free (ss=3e-3, dynamics=instantaneous, geometry=task-appropriate)
2. euclidean/gradient reference (dynamics=instantaneous, geometry=task-appropriate)
3. adam baseline (update="adam", dynamics=instantaneous, geometry=task-appropriate)

**Measure per epoch:** train_loss, val_acc, energy (free energy if available), ||grad||, weight norm, effective rank

### Ladder 6: Continual/transfer (L1, 10 epochs per task, 5 seeds)

**Tasks:** split_mnist (5 tasks), sequential_mnist (1 task, sequential batches)

**Systems:** schedule_free (ss=3e-3) vs adam

**Measure:** avg acc after each task, forgetting (acc_task1_after_task5 - acc_task1_after_task1)

### Ladder 7: Sparsity/pruning (L1, 20 epochs, 3 seeds × 2 tasks)

**Tasks:** mnist, cifar10

**Systems:** schedule_free (ss=3e-3, wd=1e-4) vs adam (wd=1e-4)

**Measure:** % weights < 1e-3, % weights < 1e-6, val_acc at iso-sparsity after magnitude pruning

## Defect protocol (mandatory)

**Before any ladder runs:**
1. `comp doctor` exit 0
2. For each (task, system) in ladder: `comp resolve --system <config.json> --task <task>` → confirm `refusal_for` = None
3. Run 1 seed L0 as smoke test; confirm `cause=ok` and score > 0

**During ladder runs:**
- Any `cause != ok` → STOP ladder, file defect, fix, re-run from start
- Step parity / no update / label channel → rung-0 defect (blocking)
- Instrument error (composition fails despite legal) → instrument defect (blocking)
- Environment hang (pendulum) → skip task, document

**After ladder completes:**
- All cells `cause=ok` or documented refusal
- No silent failures (check `epochs > 0` for all)
- Wall time per cell recorded

**System config format (required for all ladders):**
```json
{
  "substrate": "digital|noisy|quantum",
  "dynamics": "instantaneous|energy_minimization|lazy|...",
  "geometry": "feedforward|graph|recurrent|tile|...",
  "update": "euclidean|schedule_free|adam|...",
  "plasticity": "null|...",
  "credit": "gradient|forward_tangent|local_goodness|pepita|random_projections|thermodynamic_contrast",
  "readout": "euclidean|...",
  "params": {"update.step_size": 0.00316, "geometry.hidden_dim": 64, "geometry.num_layers": 2, "geometry.input_dim": 784, "geometry.output_dim": 10}
}
```

## Success criteria (paper-ready, not rung-based)

| Deliverable | Target |
|-------------|--------|
| **Paper 1**: "schedule_free scales on graphs" | proteins val_acc within 5% of adam; cora/pubmed/citeseer reproduced |
| **Paper 2**: "Credit assignment landscape" | Heatmap: 12 tasks × 6 credits; identify regimes |
| **Paper 3**: "Energy-minimization finds sparse solutions" | schedule_free > 2× sparsity vs adam at iso-accuracy |
| **Artifact release** | All raw results + analysis notebooks in `results/science/` |
| **Defects fixed** | Zero blocking defects at plan close |

## Passes

| Pass | Stage | Budget | Stop rule |
|------|-------|--------|-----------|
| 0 | Preflight (doctor + resolve + smoke) | 50 cells | All green |
| 1 | Ladder 1: schedule_free graph scaling | 4 tasks × 3 ss × 5 seeds = 60 cells | All 4 tasks measured |
| 2 | Ladder 2: schedule_free non-graph | 6 tasks × 3 ss × 5 seeds = 90 cells | All 6 tasks measured |
| 3 | Ladder 3: Credit sweep | 12 tasks × 6 credits × 3 seeds = 216 cells | All 12×6 measured |
| 4 | Ladder 4: Substrate sweep | 12 tasks × 4 substrates × 3 seeds = 144 cells | All 12×4 measured |
| 5 | Ladder 5: Energy landscape | 4 tasks × 3 systems × 1 seed = 12 cells | 4 tasks × 3 systems |
| 6 | Ladder 6: Continual/transfer | 2 paradigms × 2 systems × 5 seeds = 20 cells | Both paradigms |
| 7 | Ladder 7: Sparsity | 2 tasks × 2 systems × 3 seeds = 12 cells | Both tasks |
| 8 | Analysis + paper drafts | 0 | 3 paper outlines + data released |
| 9 | Consolidate + next brief | 0 | Reports updated |

**Total budget: ~604 cells** (spread over 2 weeks, background workers)

## Efficiency rules

- **Run ladders in parallel** where tasks don't share GPU memory pressure
- **L0 first, then L1** — smoke test at L0 catches defects cheap
- **Defects block the ladder** — fix upstream, don't work around
- **No rung 2/3/4** — this is not SEC tuning; it's measurement for science
- **Pre-register analysis plan** for each paper (what compares to what, what plot)
- **Version pin**: all ladders run at single code commit; record in results

## Failure taxonomy

| Class | Signal | Action |
|-------|--------|--------|
| Doctor fail | `comp doctor` nonzero | Stop; fix infra |
| Illegal arm | `refusal_for` names cell | Skip; document in ladder notes |
| Rung-0 defect | step parity / no update / label channel | Fix code; re-run ladder from start |
| Instrument defect | composition fails despite legal | Fix instrument; re-run ladder from start |
| Environment hang | measurement blocks > 5 min | Kill; skip task; document |
| OOM | CUDA OOM | Reduce batch size; document config change |

## Plan-close checklist

- [ ] `comp doctor` exit 0 at start and end
- [ ] All 7 ladders complete with `cause=ok` or documented refusal
- [ ] 3 paper outlines with data-backed claims
- [ ] Raw results in `results/science/todo166/` with manifest
- [ ] Analysis notebooks for each ladder
- [ ] `docs/report/todo166/report.md` and `next-brief.md` exist
- [ ] Hygiene: `ruff format`, `ruff check`, strict `pyright` on new modules
- [ ] Zero blocking defects outstanding

---

## Quick start commands

```bash
# Pass 0: Preflight
uv run comp doctor --results-dir results/science/todo166
# For each ladder system config: resolve + smoke test
uv run comp resolve --system <config.json> --task <task>
uv run comp measure --system <config.json> --task <task> --fidelity L0 --epochs 1 --seeds 1 --results-dir results/science/todo166

# Pass 1-7: Ladders (example for Ladder 1)
# Create system config files first (see System config format above)
uv run comp measure --systems ladder1_sf_cora.json --task cora --fidelity L1 --epochs 10 --seeds 5 --results-dir results/science/todo166
uv run comp measure --systems ladder1_ref_cora.json --task cora --fidelity L1 --epochs 10 --seeds 5 --results-dir results/science/todo166
# ... repeat for citeseer, pubmed, proteins

# Ladder 2 (example mnist)
uv run comp measure --systems ladder2_sf_mnist.json --task mnist --fidelity L1 --epochs 10 --seeds 5 --results-dir results/science/todo166

# Ladder 3-4: Credit/Substrate sweeps (use --three-points or --one-axis for axes)
# Credit sweep: creates configs with different credit_type values
uv run comp measure --task mnist --three-points credit --fidelity L0 --epochs 1 --seeds 3 --results-dir results/science/todo166

# Ladder 5: Energy landscape
uv run comp measure --systems ladder5_sf_mnist.json --task mnist --fidelity L1 --epochs 20 --seeds 1 --results-dir results/science/todo166

# Analysis
uv run python scripts/analyze_todo166.py --results-dir results/science/todo166

# Reports
uv run comp report --gate coverage --results-dir results/science/todo166
```