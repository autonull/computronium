# TODO113 — Fix 9 Legacy Property Test Failures

## Context
TODO112 completed the P5 transition. These 9 property test failures are pre-existing legacy issues documented in TODO112 acceptance criteria as "queued legacy work, not TODO112 defects." This plan addresses them in one hygiene pass (Register C scope per AGENTS.md).

## The 9 Failures

| # | Test | Failure Type | Triage |
|---|------|--------------|--------|
| 1 | `test_credit_readout_paths_lock.py::test_pooled_readout_credits_update_every_weight[target_inversion]` | AssertionError | Credit readout path |
| 2 | `test_credit_readout_paths_lock.py::test_pooled_readout_credits_update_every_weight[temporal_trace]` | AssertionError | Credit readout path |
| 3 | `test_credit_readout_paths_lock.py::test_homeostatic_updates_transformer_fused_qkv` | AssertionError | Credit readout path |
| 4 | `test_graph_pipeline_lock.py::test_graph_classification_routes_graph_kwargs` | AssertionError | Graph pipeline |
| 5 | `test_graph_pipeline_lock.py::test_pooled_readout_credit_trains_and_differs_from_gradient[mean]` | AssertionError | Graph pipeline |
| 6 | `test_graph_pipeline_lock.py::test_pooled_readout_credit_trains_and_differs_from_gradient[sum]` | AssertionError | Graph pipeline |
| 7 | `test_rng_seed_lock.py::test_no_new_unseeded_value_assertions` | AssertionError | Unseeded RNG in tests |
| 8 | `test_search_space_user_axes_lock.py::test_user_specified_plasticity_axis_preserves_all_primitives` | AssertionError | Search space |
| 9 | `test_settle_stability_lock.py::test_pc_alm_nan_guard` | AssertionError | PC-ALM settle |
| 10 | `test_temporal_psi.py::test_factory_validates` | AssertionError | Temporal PSI |

Wait, that's 10. Let me recount from the summary: 9 failed total.

## Plan (SEC Loop)

### Phase 1: RNG Seed Hygiene (Defect - raises)
**Test 7**: `test_rng_seed_lock.py::test_no_new_unseeded_value_assertions`
- **Root cause**: Tests in `test_ewc_mixin.py` and `test_transition_graph.py` don't seed RNG
- **Fix**: Add `torch.manual_seed(0)` at start of offending test methods
- **Box**: rung 0, one-liner fix per test

### Phase 2: Credit Readout Paths (3 tests)
**Tests 1-3**: `test_credit_readout_paths_lock.py` failures
- **Target inversion & temporal_trace**: pooled readout credits not updating every weight
- **Homeostatic transformer**: fused QKV update path
- **Investigation needed**: Check if these are declaration gaps or code bugs

### Phase 3: Graph Pipeline (3 tests)
**Tests 4-6**: `test_graph_pipeline_lock.py` failures
- Graph classification kwargs routing
- Pooled readout credit trains/differs from gradient (mean, sum)
- **Investigation needed**: Graph readout pooling vs credit assignment

### Phase 4: Search Space & Temporal (2 tests)
**Test 8**: `test_search_space_user_axes_lock.py` — user-specified plasticity axis preserves primitives
**Test 9/10**: `test_temporal_psi.py::test_factory_validates` + `test_settle_stability_lock.py::test_pc_alm_nan_guard`

## Order (Defects First → Declaration Fixes → Coordinate Results)

1. **RNG seed** (defect - raises immediately, easiest fix)
2. **Credit readout paths** (may be declaration or code)
3. **Graph pipeline** (may be declaration or code)  
4. **Search space / Temporal PSI / PC-ALM settle**

## Cost Estimate
- RNG seed: ~5 min (mechanical fix)
- Credit readout: ~30 min (investigation + fix)
- Graph pipeline: ~30 min (investigation + fix)
- Search/Temporal/PC-ALM: ~30 min (investigation + fix)
- **Total**: ~90 min + verification gates

## Gates Per Fix Batch
- Ruff format + check on changed files
- Pyright on changed files  
- Per-commit reproducers (5 tests, ~30s)
- Affected property tests re-run
- Full G0 gate at end (composition + attach parity + reproducers)
