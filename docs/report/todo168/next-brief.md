# TODO168 Next Brief

**Handoff code version:** `a25e0b2e72066640` (CUDA, torch 2.15.0+cu132)
**Store:** `results/exp/`; **Plan:** `TODO168.md`; **Report:** `docs/report/todo168/report.md`

## What is settled

1. **F1 graph law** at frozen version `b3234901b4d9480a`: matched-step-size
   `schedule_free + gradient` beats `euclidean + gradient` by +0.4008 PubMed /
   +0.5345 Cora / +0.4080 CiteSeer, with 2.79× seed-variance collapse on
   PubMed (bootstrap CI [0.6963, 1.6704]); credit gate (`forward_tangent`)
   reduces the gain to +0.0842; task-family reversal −1.4252 ppl on
   `char_ngram`. Seed budget 2 seeds/arm.
2. **SEC-02 fixed**: SI adaptive damping + non-negative Ω clamp; failing→passing
   `comp fix` and 5/5 permuted_mnist SI rows ok at the new version.
3. **SEC-07 declared capability flags**: `LwFLoss.CAPABILITY_FLAGS`,
   `ReplayBuffer.CAPABILITY_FLAGS`, `CONTINUAL_CAPABILITIES` export and
   wiring/export lock.
4. **SEC census + `defect_queue.json`** complete over 6,015 unique design
   points; all 30 nulls pass `mde <= 0.01`.

## Highest-value next work

1. **Finish the whole-store coverage tail** (143 `not_measured` + 74 `thin`
   legal cells, mostly slow vision/sequence and continual
   pairs) under a single `Supervisor` at `a25e0b2e72066640`. GPU contention
   from external jobs made `workers=4` run at ~3–9 rows/min; use a quiet
   window and `--workers 4`.
2. **Frozen-n continual compare decided** at `a25e0b2e72066640`
   (`results/plan/todo168/continual_compare.md`): EWC reproduces on
   `split_mnist` (+0.2604 forgetting, +0.1312 mean_final_acc); SI is a powered
   negative on both continual tasks (−0.0198 / −0.3458 mean_final_acc).
   Next step: tune `si_lambda` downward or park SI at its default box.
3. **Close the parked capability gaps**:
   - SEC-03: replace the constant-label `graph_classification` dataset so
     graph classification becomes learnable (37 legal cells).
   - SEC-06: implement `plasticity.rule_state` and
     `plasticity.substrate_coupled` with parity locks.
   - SEC-07 follow-up: expose `CONTINUAL_CAPABILITIES` through the 6-axis
     update registry (`lwf`, `replay`), not only the core continual runner.
4. **Toolchain hygiene**: install `ruff>=0.17.5` on PATH so global `ruff`
   parses the preview name-based selectors in `pyproject.toml`; do not remove
   the `line-too-long` ignore (1,191 legacy E501 findings would surface).

## Guardrails

- Never read a low cell as a verdict before rungs 0–2 and `mde <= margin`.
- Never launch a second supervisor while `results/exp/supervisor.lock` holds a
  live pid; check `ps -p <pid>` after any controlled stop.
- Never reuse Pass 1 confirm headers across the version boundary.
