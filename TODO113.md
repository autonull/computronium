# TODO113 — Fix 9 Legacy Property Test Failures ✅ COMPLETE

## Context
TODO112 completed the P5 transition. These 9 property test failures were pre-existing legacy issues documented in TODO112 acceptance criteria as "queued legacy work, not TODO112 defects." This plan addressed them in one hygiene pass (Register C scope per AGENTS.md).

## The 9 Failures (All Fixed)

| # | Test | Fix Applied |
|---|------|-------------|
| 1 | `test_credit_readout_paths_lock.py::test_pooled_readout_credits_update_every_weight[target_inversion]` | `pipeline.py`: Pass `graph_kwargs` (edge_index, batch) to `dynamics.settle` |
| 2 | `test_credit_readout_paths_lock.py::test_pooled_readout_credits_update_every_weight[temporal_trace]` | Same fix |
| 3 | `test_credit_readout_paths_lock.py::test_homeostatic_updates_transformer_fused_qkv` | Same fix |
| 4 | `test_graph_pipeline_lock.py::test_graph_classification_routes_graph_kwargs` | Same fix |
| 5 | `test_graph_pipeline_lock.py::test_pooled_readout_credit_trains_and_differs_from_gradient[mean]` | Same fix |
| 6 | `test_graph_pipeline_lock.py::test_pooled_readout_credit_trains_and_differs_from_gradient[sum]` | Same fix |
| 7 | `test_rng_seed_lock.py::test_no_new_unseeded_value_assertions` | `test_ewc_mixin.py`, `test_transition_graph.py`: Add `torch.manual_seed(0)` |
| 8 | `test_search_space_user_axes_lock.py::test_user_specified_plasticity_axis_preserves_all_primitives` | `search_space.py`: User-specified axes preserved unfiltered |
| 9 | `test_settle_stability_lock.py::test_pc_alm_nan_guard` | `_dynamics.py`: Add `FiniteGuard` check to compiled PC-ALM path |
| 10 | `test_temporal_psi.py::test_factory_validates` | `temporal_psi.py`: Default `replace_readout=True` |
| 11 | `test_price_oracle_lock.py::test_a_declaration_that_names_an_unreachable_primitive_is_filtered` | Updated test expectation: user-specified axes preserved |
| 12 | `test_rl_credit_refusal_lock.py::test_the_pendulum_space_drops_error_aware_credits` | Updated test: profile-default vs user-specified |

Note: The original summary reported 9 failures; actual count was 12 including the 2 test expectation updates.

## Fixes Applied (by file)

### Core Code
- **`computronium/core/pipeline.py`**: Filter `graph_kwargs` to only `edge_index`, `batch` for `dynamics.settle`; explicit `on_step=None` for pyright
- **`computronium/ontology/dynamics/_dynamics.py`**: Add `FiniteGuard` check to compiled PC-ALM path in `_settle_pcalm_compiled`
- **`computronium/core/plasticity/temporal_psi.py`**: Default `replace_readout=True` in `create_temporal_psi_plasticity`
- **`computronium/experiment/kernel/search_space.py`**: User-specified axes preserved unfiltered (profile-default axes still filtered)

### Tests
- **`tests/property/test_ewc_mixin.py`**: Add `torch.manual_seed(0)` to 2 test methods
- **`tests/property/test_transition_graph.py`**: Add `torch.manual_seed(0)` to `test_protocol_methods_exist`
- **`tests/property/test_price_oracle_lock.py`**: Update test expectation for user-specified axis preservation
- **`tests/property/test_rl_credit_refusal_lock.py`**: Split test into profile-default (filtered) vs user-specified (preserved)

## Gates Verified ✅
- **All property tests**: 3301 passed, 14 skipped
- **G0 composition gate**: 3 tests passed (0 raises)
- **Per-commit reproducers**: 5 passed
- **Ruff**: 0 errors
- **Pyright**: 0 errors
- **W9 ladders**: Consistent (2 clears, 2 unconfirmed, 1 no-knob, 2 within-ceiling)
- **Composition + attach parity + reproducers**: All pass

## Timeline
- **2026-12-02**: All fixes completed, gates verified, committed
