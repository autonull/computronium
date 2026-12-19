# TODO159 — discovery report

Measured 2026-12-19 at campaign version `3329ac96…` and pilot version
`81ff2a9a…`. Spend: 196 / 196 result rows (pass 3: 140, pass 4: 56);
passes 0, 1, 2 and 5 spent none. Every number is quoted from the run that
produced it; commands are listed under *Sources*. No row is a claim, and
no algorithm is ranked.

## Capability table

`comp capabilities --results-dir results/exp`

- primitives: 75 (2 unavailable: `plasticity.rule_state`,
  `plasticity.substrate_coupled`)
- totals: 70 legal / 60 measured / 43 viable / 10 kernel-verified
- evidence rows: 196

| axis | values | legal | measured | viable | kernel |
|---|---:|---:|---:|---:|---:|
| substrate | 10 | 9 | 8 | 8 | 0 |
| geometry | 12 | 12 | 10 | 7 | 1 |
| dynamics | 8 | 7 | 7 | 3 | 1 |
| plasticity | 6 | 6 | 6 | 5 | 0 |
| credit | 21 | 18 | 12 | 9 | 7 |
| update | 18 | 18 | 17 | 11 | 1 |

A value counts as legal / measured / viable when it has at least one such
task in the inventory. The per-value table is the command above; this page
does not keep a second copy.

## Sampler metric

`python scripts/probes/todo159_sampler_rate.py` — 100 draws per task, same
budget before and after conditioning.

| task | draws | blind legal | conditional legal | top blind refusal |
|---|---:|---:|---:|---|
| xor | 100 | 6 | 100 | void constraint: nonlayered_geometry_dynamics |
| digits | 100 | 7 | 100 | void constraint: nonlayered_geometry_dynamics |
| char_ngram | 100 | 6 | 100 | void constraint: nonlayered_geometry_dynamics |
| cora | 100 | 2 | 100 | geometry × task shape disagreement |
| breast_cancer | 100 | 6 | 100 | void constraint: nonlayered_geometry_dynamics |

## Library parity

`tests/primitives/test_standalone_parity.py`: 75 / 75 available primitives
import, construct and run one batch through the public API. The two
unavailable plasticity values are named in the test, not skipped. The
generated table is `docs/reference/primitives.md`
(`scripts/generate_reference.py`), locked by
`tests/unit/measure/test_the_reference_table_matches_the_registry.py`.

## Campaign regions (pass 3)

`python scripts/probes/todo159_campaign.py` — 32 L0 trials per task, top two
cells staged to L1.

| task | rows | ok | cells | best | price s | draws | refused |
|---|---:|---:|---:|---:|---:|---:|---:|
| digits | 35 | 35 | 22 | 0.9083 | 4.39 | 32 | 0 |
| char_ngram | 35 | 33 | 20 | 9.7857 | 1.03 | 33 | 1 |
| breast_cancer | 35 | 35 | 22 | 0.9825 | 0.54 | 33 | 1 |
| cora | 35 | 35 | 22 | 0.3120 | 0.14 | 36 | 4 |

`best` is the best stored score at that task after the L1 stage;
`char_ngram` reads perplexity (lower is better).

Pareto front over quality and median price:

| task | score | price s | params | epochs |
|---|---:|---:|---:|---:|
| digits | 0.9083 | 4.39 | 48993 | 3 |
| digits | 0.7083 | 1.39 | 17206 | 3 |
| digits | 0.7028 | 0.32 | 8970 | 3 |
| digits | 0.6861 | 0.19 | 8970 | 3 |
| char_ngram | 9.7857 | 1.03 | 6171 | 3 |
| breast_cancer | 0.9825 | 0.54 | 49757 | 3 |
| breast_cancer | 0.9561 | 0.08 | 6274 | 3 |
| cora | 0.3120 | 0.14 | 49638 | 3 |
| cora | 0.3040 | 0.08 | 49638 | 3 |
| cora | 0.0580 | 0.02 | 49287 | 1 |

Measured regions (the axis values that appear in at least one measured
cell of that task):

<details><summary>digits</summary>

substrate 8 (analog, digital, memristive, neuromorphic, optical, quantum, sparse, ternary); geometry 8 (causal_transformer, feedforward, nca, ntm, recurrent, routing, tile, tile_mesh); dynamics 4 (diffusion, energy_minimization, instantaneous, spike_integration); plasticity 5 (closed_form_ridge, conflict_adaptive, null, routing, temporal_psi); credit 8 (forward_tangent, gradient, homeostatic, local_supervision, random_projections, score_function, temporal_trace, zeroth_order); update 15 (adafactor, adam, cascade_synapse, elastic_consolidation, euclidean, lion, local_adam, mean_norm, muon, natural_gradient, ortho_adam, quantized_adam, riemannian_orthogonal, schedule_free, synaptic_intelligence)

</details>

<details><summary>char_ngram</summary>

substrate 7 (analog, digital, memristive, neuromorphic, optical, quantum, sparse); geometry 6 (feedforward, nca, ntm, routing, spatial_lattice, tile); dynamics 3 (energy_minimization, instantaneous, spike_integration); plasticity 5 (closed_form_ridge, conflict_adaptive, null, routing, temporal_psi); credit 8 (forward_tangent, gradient, homeostatic, local_supervision, random_projections, score_function, temporal_trace, zeroth_order); update 15 (adafactor, adam, cascade_synapse, elastic_consolidation, euclidean, lion, local_adam, mean_norm, muon, natural_gradient, ortho_adam, quantized_adam, riemannian_orthogonal, schedule_free, synaptic_intelligence)

</details>

<details><summary>breast_cancer</summary>

substrate 8 (analog, digital, memristive, neuromorphic, optical, quantum, sparse, ternary); geometry 7 (feedforward, nca, ntm, routing, spatial_lattice, tile, tile_mesh); dynamics 3 (energy_minimization, instantaneous, spike_integration); plasticity 5 (closed_form_ridge, conflict_adaptive, null, routing, temporal_psi); credit 8 (forward_tangent, gradient, homeostatic, local_supervision, random_projections, score_function, temporal_trace, zeroth_order); update 15 (adafactor, adam, cascade_synapse, elastic_consolidation, euclidean, lion, local_adam, mean_norm, muon, natural_gradient, ortho_adam, quantized_adam, riemannian_orthogonal, schedule_free, synaptic_intelligence)

</details>

<details><summary>cora</summary>

substrate 7 (analog, digital, memristive, optical, quantum, sparse, ternary); geometry 1 (graph); dynamics 6 (energy_minimization, error_predictive_coding, instantaneous, lazy, predictive_settling, spike_integration); plasticity 6 (closed_form_ridge, conflict_adaptive, fast_weights, null, routing, temporal_psi); credit 9 (forward_tangent, gradient, homeostatic, score_function, settle_aware_estimator, target_inversion, temporal_trace, thermodynamic_contrast, zeroth_order); update 12 (adam, cascade_synapse, elastic_consolidation, euclidean, lion, muon, natural_gradient, ortho_adam, riemannian_orthogonal, role_split, spectral_constrained, synaptic_intelligence)

</details>

## Recovery deltas (pass 4)

`python scripts/probes/todo159_recovery.py --report` — FA
(`random_projections`, published `feedback_scale=0.01`) and FF
(`local_goodness`, `local_objective="ff"`), 8 equal-effort L0 trials per
arm, then the published and best tuned configuration at L1 on shared seeds
0, 1, 2. Delta > 0 means the tuned configuration scored better in the
ruler's direction; the interval is a 95% bootstrap over 3 paired seeds.

| task | algorithm | budget | published | tuned | delta | 95% CI |
|---|---|---:|---:|---:|---:|---|
| digits | fa | 8 (8 ok) | 0.0917 | 0.7593 | +0.6676 | [0.6389, 0.7028] |
| digits | ff | 8 (8 ok) | 0.0935 | 0.1019 | +0.0083 | [-0.0139, 0.0500] |
| char_ngram | fa | 8 (6 ok) | 20.8114 | 18.6747 | +2.1367 | [1.9743, 2.2520] |
| char_ngram | ff | 8 (7 ok) | 26.7750 | 26.4288 | +0.3461 | [0.2558, 0.4588] |

Three char_ngram tuning draws ended non-finite (`val_ppl`) and stay as
error rows. The declared budget is 8 trials for every arm (enforced before
the run by `freeze_confirm`); the table shows how many were `ok`.

## Gates

Qualification population (`results/archive/2026-12-19-pass3`, version
`2d503d70…`, 84 rows):

| gate | result | time |
|---|---|---:|
| plan (57 cells) | PASS 57 / 57 | 6.8 s |
| digital (`2d503d70…`) | PASS 66 / 66 | 6.8 s |

Archive census (`results/archive`, every dated directory, 298 batches):

| gate | result | time |
|---|---|---:|
| coverage | PASS 1,626 legal / 824 illegal, 0 unfinished | 21.8 s |

The live discovery store (`results/exp`, 16 batches / 196 rows at the
campaign and pilot versions) is not the qualification population: the
plan gate reports the wine cells unmeasured and the digital gate at the
campaign version misses update primitives the campaign did not draw. The
qualification evidence was archived at pass 3, and the gates above read
it from the archive. Live report render: 9.8 s.

## Sources

```
uv run comp capabilities --results-dir results/exp
uv run python scripts/probes/todo159_sampler_rate.py
uv run python scripts/probes/todo159_campaign.py
uv run python scripts/probes/todo159_recovery.py --report
uv run comp report --gate plan --results-dir results/archive/2026-12-19-pass3
uv run comp report --gate digital --version 2d503d706ca3 --results-dir results/archive/2026-12-19-pass3
uv run comp report --gate coverage --results-dir results/archive
uv run comp report --results-dir results/exp
```
