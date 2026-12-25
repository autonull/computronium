"""A test that can outrun the global timeout must say how long it may take.

TODO36 §4.12, and the defect it describes: ``pytest-timeout`` kills a test at
120 s and reports ``Failed: Timeout (>120.0s)``, which reads exactly like a flake
— the failure mode the plan was written about. The first version of this policy
was five hand-marked tests from one ``--durations`` run, with nothing stopping
the next 100-second test from appearing unmarked.

The declaration is a marker next to the test, so the budget is a decision on the
test rather than a surprise in a log: ``@pytest.mark.timeout(N)`` on a test, on
a class, or in a module-level ``pytestmark``. :data:`KNOWN_LONG` is the census
of those declarations, and the two locks make the census and the tree agree in
both directions — a marker nobody recorded and a row nothing declares are the
same drift, seen from opposite sides.

The third half cannot be static: a test that *became* slow has no marker to
census. ``tests/conftest.py`` times every undeclared test and reports the ones
over ``WALLTIME_DISCOVERY_S`` at the end of the run, so the notice arrives with
the run rather than a season later.

The remedy for a row here is always a marker. Never a deletion, and never a
``skip`` to make the number go away.
"""

import ast
import pathlib
import re

import pytest

TESTS = pathlib.Path("tests")

#: ``(path::name, seconds)`` for every walltime budget declared in the tree.
#: ``name`` is the test function or class carrying the marker; a bare ``path``
#: is a module-level ``pytestmark``. Re-derived 2026-12-11 by ``_census``
#: below, from the 91 markers in the tree: the 2026-09-27 table had drifted
#: to 139 rows, 64 of them naming modules that no longer exist and 16 markers
#: unrecorded. The census is written by hand so a new budget is a decision;
#: ``_census`` is the reader the two locks compare it against.
KNOWN_LONG: tuple[tuple[str, int], ...] = (
    (
        "tests/acceleration/test_defect_class_audit.py::test_the_reference_twin_census_is_a_fixed_list",
        300,
    ),
    (
        "tests/acceleration/test_defect_class_audit.py::test_the_twin_census_is_a_fixed_list",
        300,
    ),
    ("tests/integration/test_benchmarks_gpu.py::TestAdaptationEfficiencyGPU", 300),
    ("tests/integration/test_benchmarks_gpu.py::TestAlgorithmMigrationGPU", 300),
    ("tests/integration/test_benchmarks_gpu.py::TestComputeEfficiencyGPU", 300),
    ("tests/integration/test_benchmarks_gpu.py::TestCreditAssignmentScalingGPU", 300),
    (
        "tests/integration/test_benchmarks_gpu.py::TestStabilityPlasticityFrontierGPU",
        300,
    ),
    ("tests/integration/test_benchmarks_gpu.py::TestStructuralRobustnessGPU", 300),
    ("tests/integration/test_benchmarks_gpu.py::TestSubstratePrecisionScalingGPU", 300),
    ("tests/integration/test_benchmarks_gpu.py::TestZ3FixedWeightsGPU", 120),
    (
        "tests/integration/test_continual_evaluate_cell.py::test_a_continual_cell_measures_its_accuracy_matrix",
        300,
    ),
    ("tests/integration/test_demo_compose_6axis.py::test_demo_compose_6axis", 300),
    (
        "tests/integration/test_demo_credit_channel_map.py::test_demo_credit_channel_map",
        600,
    ),
    ("tests/integration/test_demo_depth_harvest.py::test_demo_depth_harvest", 900),
    ("tests/integration/test_demo_epc_fast_settle.py::test_demo_epc_fast_settle", 300),
    (
        "tests/integration/test_demo_failure_manifesto.py::test_demo_failure_manifesto",
        300,
    ),
    ("tests/integration/test_demo_geometry_swap.py::test_demo_geometry_swap", 300),
    (
        "tests/integration/test_demo_jpc_faithful_depth.py::test_demo_jpc_faithful_depth",
        600,
    ),
    ("tests/integration/test_demo_ntm_local.py::test_demo_ntm_local", 900),
    ("tests/integration/test_demo_pc_alm.py::test_demo_pc_alm", 600),
    (
        "tests/integration/test_demo_spatial_lattice_geometry_swap.py::test_demo_spatial_lattice_geometry_swap",
        300,
    ),
    ("tests/integration/test_demo_spike_settle.py::test_demo_spike_settle", 300),
    ("tests/integration/test_demo_substrate_swap.py::test_demo_substrate_swap", 300),
    ("tests/integration/test_demo_swap_credit.py::test_demo_swap_credit", 300),
    ("tests/integration/test_demo_uaxis_coverage.py::test_demo_uaxis_coverage", 600),
    (
        "tests/integration/test_demo_uaxis_depth_frontier.py::test_demo_uaxis_depth_frontier",
        900,
    ),
    ("tests/integration/test_demo_uaxis_muon_swap.py::test_demo_uaxis_muon_swap", 300),
    ("tests/integration/test_demo_update_ladder.py::test_demo_update_ladder", 1200),
    ("tests/integration/test_gallery_lock.py::test_figure_lock", 300),
    (
        "tests/integration/test_pc_alm_validation.py::test_pcalm_depth_100_no_explosion",
        300,
    ),
    ("tests/integration/test_pc_alm_validation.py::test_pcalm_depth_scaling", 300),
    (
        "tests/integration/test_domains.py::test_default_vision_transforms_serve_the_cached_tensors",
        300,
    ),
    (
        "tests/integration/test_lazy_compiled_settle.py::test_compiled_lazy_matches_eager_on_cuda",
        300,
    ),
    ("tests/integration/test_quickstart.py::test_backprop_vs_eqprop_mnist", 600),
    (
        "tests/integration/test_routing_evaluate_cell.py::test_a_routing_cell_trains_through_evaluate_cell",
        300,
    ),
    (
        "tests/integration/test_step_probe.py::test_a_readonly_step_probe_changes_no_metric",
        300,
    ),
    (
        "tests/integration/test_step_probe.py::test_step_probe_disabled_by_default_or_zero_interval",
        300,
    ),
    (
        "tests/integration/test_step_probe.py::test_step_probe_fires_at_declared_steps_with_system_and_batch",
        300,
    ),
    ("tests/integration/test_wheel_acceptance.py::test_wheel_installs_and_runs", 300),
    ("tests/probes/test_t51_probes.py::test_t51_energy_model_probe", 120),
    ("tests/probes/test_t51_probes.py::test_t51_learning_signal_probe", 300),
    ("tests/probes/test_t51_probes.py::test_t51_metric_coverage_probe", 120),
    ("tests/probes/test_t51_probes.py::test_t51_nonnormality_verification_probe", 120),
    ("tests/probes/test_t51_probes.py::test_t51_stability_operator_probe", 120),
    ("tests/property/test_axis_certifications.py::TestCAxisLocalGoodnessCredit", 600),
    ("tests/property/test_axis_certifications.py::TestCAxisTargetInversionCredit", 600),
    (
        "tests/property/test_cell_evaluation_lock.py::test_cell_trains_and_reports_measured_accuracy",
        300,
    ),
    (
        "tests/property/test_cell_evaluation_lock.py::test_digits_shape_reaches_the_geometry",
        300,
    ),
    (
        "tests/property/test_cell_evaluation_lock.py::test_record_carries_measurement_and_a_derived_verdict",
        300,
    ),
    (
        "tests/property/test_cell_evaluation_lock.py::test_swapping_credit_changes_the_measurement",
        300,
    ),
    (
        "tests/property/test_credit_readout_paths_lock.py::test_homeostatic_updates_transformer_fused_qkv",
        120,
    ),
    (
        "tests/property/test_credit_readout_paths_lock.py::test_pooled_readout_credits_update_every_weight",
        120,
    ),
    (
        "tests/property/test_deferred_imports_lock.py::test_every_deferred_import_resolves",
        300,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_batched_graph_closed_form_ridge_trains",
        120,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_batched_graph_estimator_credits_and_settles_train",
        120,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_graph_classification_routes_graph_kwargs",
        120,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_graph_credits_produce_different_updates",
        180,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_graph_kwargs_are_geometry_conditional",
        120,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_graph_trainer_moves_params_through_pipeline",
        120,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_graph_trainer_routes_through_train_step",
        120,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_pooled_readout_credit_trains_and_differs_from_gradient",
        180,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_sum_pooling_readout_matches_add_pool",
        60,
    ),
    (
        "tests/property/test_layering_lock.py::test_the_cell_path_pulls_no_family_dependency",
        300,
    ),
    (
        "tests/property/test_lm_target_alignment_lock.py::test_settle_accepts_sequence_targets",
        120,
    ),
    (
        "tests/property/test_lm_target_alignment_lock.py::test_train_step_accepts_sequence_targets",
        120,
    ),
    (
        "tests/property/test_lm_target_alignment_lock.py::test_trainer_validate_accepts_sequence_targets",
        120,
    ),
    ("tests/property/test_ontology_parity.py", 300),
    (
        "tests/property/test_settle_dynamic_compile_lock.py::test_one_graph_serves_two_shapes",
        300,
    ),
    (
        "tests/property/test_state_algebra_lock.py::test_type_checking_imports_are_not_called_at_runtime",
        300,
    ),
    ("tests/property/test_stream_advances_lock.py::test_stream_advances_lock", 300),
    ("tests/property/test_substrate_reaches_compute_lock.py", 120),
    (
        "tests/property/test_undefined_name_lock.py::test_every_cross_module_import_names_a_defined_symbol",
        300,
    ),
    ("tests/unit/core/test_nca_geometry.py::test_distill_then_grow", 300),
    ("tests/unit/core/test_ntm_geometry.py::test_bptt_learns_copy_mechanics", 900),
    (
        "tests/unit/core/test_transformer_geometry.py::test_bp_learns_structured_tokens",
        300,
    ),
    (
        "tests/unit/experiment/test_task_shape_lock.py::test_the_declared_shape_is_the_loaded_shape",
        300,
    ),
    (
        "tests/unit/measure/test_a_cheap_task_is_measured_and_reported.py::test_xor_reference_is_measured_and_counted",
        300,
    ),
    (
        "tests/unit/measure/test_a_crash_is_a_result_row.py::test_a_timed_out_experiment_still_leaves_its_row",
        180,
    ),
    (
        "tests/unit/measure/test_a_fix_is_a_new_experiment_batch.py::test_a_fix_writes_a_new_batch_and_exits_zero",
        300,
    ),
    (
        "tests/unit/measure/test_a_fix_records_its_test_outcome.py::test_a_failing_fix_records_passed_false_and_still_measures",
        300,
    ),
    (
        "tests/unit/measure/test_a_fix_records_its_test_outcome.py::test_a_passing_fix_records_passed_true",
        300,
    ),
    (
        "tests/unit/measure/test_a_refusal_spends_no_measurement.py::test_refused_entries_cost_no_budget",
        300,
    ),
    (
        "tests/unit/measure/test_a_result_is_one_row.py::test_measuring_twice_gives_one_successful_row",
        300,
    ),
    (
        "tests/unit/measure/test_a_resumed_search_continues_its_study.py::test_a_resumed_search_continues_its_study",
        300,
    ),
    (
        "tests/unit/measure/test_a_resumed_search_continues_its_study.py::test_a_resumed_bracket_promotes_its_winner",
        300,
    ),
    (
        "tests/unit/measure/test_a_resumed_search_continues_its_study.py::test_a_duplicate_draw_is_replaced_and_then_exhausts",
        300,
    ),
    (
        "tests/unit/measure/test_a_second_supervisor_is_refused.py::test_a_fake_child_runs_and_a_sleeping_child_is_killed",
        120,
    ),
    (
        "tests/unit/measure/test_a_setting_the_system_refuses_is_never_offered.py::test_a_refused_draw_costs_no_result",
        180,
    ),
    (
        "tests/unit/measure/test_a_node_job_produces_an_experiment_batch.py::test_a_node_job_produces_an_experiment_batch",
        300,
    ),
    (
        "tests/unit/measure/test_a_node_job_produces_an_experiment_batch.py::test_a_run_fans_out_over_two_nodes",
        300,
    ),
    (
        "tests/unit/measure/test_a_node_job_produces_an_experiment_batch.py::test_a_second_job_is_refused_and_cancel_stops_it",
        300,
    ),
    (
        "tests/unit/measure/test_a_node_job_produces_an_experiment_batch.py::test_the_node_call_runs_a_job_end_to_end",
        300,
    ),
    (
        "tests/unit/measure/test_drilldown_reaches_a_result_row.py::test_drilldown_from_state_reaches_one_result_row",
        300,
    ),
    (
        "tests/unit/measure/test_regression_rows_name_a_best_by_loss.py::test_regression_cell_metrics_omit_val_acc",
        300,
    ),
    (
        "tests/unit/measure/test_companion_repair_systems.py::test_every_missing_digital_primitive_has_a_legal_companion_repair",
        120,
    ),
    (
        "tests/unit/measure/test_the_coverage_check_counts_legal_pairs.py::test_the_gate_counts_legal_pairs_only",
        300,
    ),
    (
        "tests/unit/measure/test_the_dashboard_serves_the_report.py::test_the_dashboard_serves_the_report_live",
        300,
    ),
    (
        "tests/unit/measure/test_the_loop_writes_reports_not_tables.py::test_each_pass_archives_a_report_in_three_formats",
        300,
    ),
    (
        "tests/unit/measure/test_the_scan_needs_no_rebuild.py::test_a_new_batch_changes_the_next_report_with_no_rebuild",
        300,
    ),
    (
        "tests/unit/measure/test_the_study_lives_in_the_experiment_batch_file.py::test_the_study_lives_in_the_experiment_batch_file",
        300,
    ),
    (
        "tests/unit/measure/test_a_stored_cell_is_not_rerun.py::test_the_measure_command_does_not_run_a_stored_cell_twice",
        300,
    ),
    (
        "tests/unit/measure/test_the_legality_index_conditions_the_sampler.py::test_a_sampled_coordinate_is_legal_or_names_its_refusal",
        300,
    ),
    (
        "tests/unit/measure/test_the_legality_index_conditions_the_sampler.py::test_a_refused_search_draw_records_its_reason_without_a_row",
        300,
    ),
    (
        "tests/unit/measure/test_the_legality_index_conditions_the_sampler.py::test_the_index_matches_refusal_for_on_a_fixed_grid",
        300,
    ),
    (
        "tests/primitives/test_standalone_parity.py::test_an_available_primitive_trains_standalone",
        300,
    ),
    ("tests/integration/test_todo168_preflight.py", 300),
    ("tests/integration/test_todo168_sec01.py", 300),
)

_MARKER = re.compile(r"^pytest\.mark\.timeout$")


def _seconds(expr: ast.AST) -> list[int]:
    """Every ``pytest.mark.timeout(N)`` in ``expr``, as its declared seconds.

    Searched rather than pattern-matched on the source, so a marker inside a
    list — the ``pytestmark = [pytest.mark.slow, pytest.mark.timeout(300)]``
    shape — is found by the same walk as a bare decorator.
    """
    return [
        int(ast.literal_eval(node.args[0]))
        for node in ast.walk(expr)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and _MARKER.match(ast.unparse(node.func))
    ]


def _declarations(path: pathlib.Path) -> list[tuple[str, int]]:
    """Every budget declared in ``path``, as ``(scope, seconds)``.

    ``scope`` is the function or class carrying the marker, or ``""`` for a
    module-level ``pytestmark`` — the three places a budget can be declared
    next to a test, and the three the census has to read.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[tuple[str, int]] = []
    for node in tree.body:
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            found += [("", seconds) for seconds in _seconds(node.value)]
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            for decorator in node.decorator_list:
                found += [(node.name, seconds) for seconds in _seconds(decorator)]
    return found


def _census() -> dict[str, int]:
    """The whole tree's declarations, keyed the way :data:`KNOWN_LONG` keys them."""
    declared: dict[str, int] = {}
    for path in sorted(TESTS.rglob("*.py")):
        if path.name == pathlib.Path(__file__).name and path.parent == TESTS:
            continue
        for scope, seconds in _declarations(path):
            key = f"{path.as_posix()}::{scope}" if scope else path.as_posix()
            declared[key] = seconds
    return declared


@pytest.fixture(scope="session")
def census() -> dict[str, int]:
    """The tree's declarations, parsed once.

    Session-scoped for the reason TODO37 §4.5 gave for the twin census: 25
    parametrized rows re-walking every test file is a minute of parse to answer
    a question about a file tree that cannot change mid-run.
    """
    return _census()


@pytest.mark.parametrize(("node_id", "seconds"), KNOWN_LONG)
def test_known_long_test_declares_its_budget(
    node_id: str, seconds: int, census: dict[str, int]
) -> None:
    """A recorded row is a real declaration, with the seconds it claims."""
    assert census.get(node_id) == seconds, (
        f"{node_id} is in KNOWN_LONG at {seconds}s but the tree declares "
        f"{census.get(node_id)}; a budget nobody declares is not a budget"
    )


def test_every_declared_budget_is_recorded(census: dict[str, int]) -> None:
    """The other direction: a marker in the tree that :data:`KNOWN_LONG` omits.

    This is the half the first version of this policy lacked. It recorded five
    markers by hand and nothing stopped the next twenty from appearing, so the
    table drifted to one row against twenty-two declarations while reading, in
    the diff, like a policy that was working.
    """
    unrecorded = {
        node_id: seconds
        for node_id, seconds in census.items()
        if (node_id, seconds) not in KNOWN_LONG
    }
    assert not unrecorded, (
        "a declared walltime budget missing from KNOWN_LONG: add the row "
        f"(declared seconds come from the marker) — {unrecorded}"
    )


def test_the_census_is_not_empty(census: dict[str, int]) -> None:
    """A census that resolved no file would pass both locks for the wrong reason."""
    assert len(census) >= 20, sorted(census)


def test_the_default_timeout_is_still_the_policy() -> None:
    """The marker is an exception to a stated budget, so the budget must exist."""
    pyproject = (TESTS.parent / "pyproject.toml").read_text(encoding="utf-8")
    assert "timeout = 120" in pyproject, (
        "the global timeout moved; re-derive KNOWN_LONG"
    )
