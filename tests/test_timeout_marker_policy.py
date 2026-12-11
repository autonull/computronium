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
#: is a module-level ``pytestmark``. Derived 2026-09-27 by ``_declarations``
#: below, from the 46 markers in the tree — of which this table previously
#: recorded one, which is how 45 unmarked-budget tests went unremarked. The 24
#: rows at 300s came from the end-of-run report in ``tests/conftest.py``, the
#: mechanism that found them; the rest were already declared and simply never
#: recorded here.
KNOWN_LONG: tuple[tuple[str, int], ...] = (
    ("tests/unit/visualization/test_the_report_renders_every_claim.py", 300),
    ("tests/unit/visualization/test_a_figure_names_its_store_task_and_seeds.py", 300),
    (
        "tests/unit/visualization/test_the_report_is_byte_identical_to_the_stores.py",
        300,
    ),
    (
        "tests/unit/lab/test_pilot.py::test_a_warm_pool_pays_the_startup_once",
        300,
    ),
    (
        "tests/unit/lab/test_an_instrument_failure_is_not_a_defect.py::test_an_instrument_row_is_not_work",
        300,
    ),
    (
        "tests/unit/lab/test_a_node_serves_status_and_jobs.py::test_daemon_shutdown_takes_its_job_with_it",
        300,
    ),
    (
        "tests/unit/lab/test_a_claim_starts_fresh.py::test_a_fresh_pair_measures_a_claim",
        300,
    ),
    (
        "tests/unit/lab/test_a_claim_moves_the_reference.py::test_a_claim_writes_the_treatment_as_the_reference",
        300,
    ),
    (
        "tests/primitives/test_primitive_capability.py::test_primitive_on_declared_families",
        300,
    ),
    (
        "tests/unit/experiment/test_task_shape_lock.py::test_the_declared_shape_is_the_loaded_shape",
        300,
    ),
    ("tests/primitives/test_surface_lock.py", 300),
    ("tests/unit/lab/test_the_capability_freeze_is_current.py", 300),
    (
        "tests/property/test_layering_lock.py::test_the_cell_path_pulls_no_family_dependency",
        300,
    ),
    (
        "tests/property/test_settle_dynamic_compile_lock.py::test_one_graph_serves_two_shapes",
        300,
    ),
    (
        "tests/property/test_combination_smoke_lock.py::test_budget_eight_cover_trains_with_zero_failures",
        300,
    ),
    (
        "tests/property/test_combination_smoke_lock.py::test_planner_covers_every_reachable_coordinate",
        300,
    ),
    (
        "tests/property/test_combination_smoke_lock.py::test_unreachable_coordinate_names_its_rule",
        300,
    ),
    ("tests/composition/test_reproducers_lock.py", 300),
    ("tests/composition/test_legal_space_composes.py", 1800),
    (
        "tests/property/test_sampler_lock.py::test_the_sampler_moves_toward_the_optimum",
        600,
    ),
    (
        "tests/property/test_hyperparameter_effect_lock.py::test_every_swept_knob_reaches_at_least_one_cell",
        600,
    ),
    (
        "tests/property/test_hyperparameter_effect_lock.py::test_swept_knob_changes_cell_config",
        600,
    ),
    ("tests/acceptance/test_resume_lock.py", 120),
    ("tests/acceptance/test_repro_real_lock.py", 120),
    ("tests/acceptance/test_tile_compression_lock.py", 120),
    (
        "tests/acceleration/test_defect_class_audit.py::test_the_twin_census_is_a_fixed_list",
        300,
    ),
    (
        "tests/acceleration/test_defect_class_audit.py::test_the_reference_twin_census_is_a_fixed_list",
        300,
    ),
    (
        "tests/acceptance/test_unified_kernel.py::test_legality_same_for_all_policies",
        120,
    ),
    (
        "tests/acceptance/test_unified_kernel.py::test_u1_synthesis_policy_end_to_end",
        120,
    ),
    (
        "tests/acceptance/test_unified_kernel.py::test_u2_model_based_policy_end_to_end",
        120,
    ),
    (
        "tests/acceptance/test_unified_kernel.py::test_u3_multi_round_with_allocator",
        900,
    ),
    ("tests/acceptance/test_unified_kernel.py::test_u3_pause_resume_via_run_id", 900),
    ("tests/acceptance/test_unified_kernel.py::test_u4_policy_interchangeability", 300),
    (
        "tests/acceptance/test_unified_kernel.py::test_u5_cross_policy_evidence_reuse",
        300,
    ),
    ("tests/acceptance/test_unified_kernel.py::test_u5_same_measurement_identity", 120),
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
    ("tests/integration/test_quickstart.py::test_backprop_vs_eqprop_mnist", 600),
    (
        "tests/integration/test_smoke_all_tasks.py::test_task_trains_one_declared_cell",
        120,
    ),
    ("tests/integration/test_wheel_acceptance.py::test_wheel_installs_and_runs", 300),
    ("tests/integration/test_benchmarks_gpu.py::TestAdaptationEfficiencyGPU", 300),
    ("tests/integration/test_benchmarks_gpu.py::TestComputeEfficiencyGPU", 300),
    ("tests/integration/test_benchmarks_gpu.py::TestStructuralRobustnessGPU", 300),
    ("tests/integration/test_benchmarks_gpu.py::TestAlgorithmMigrationGPU", 300),
    ("tests/integration/test_benchmarks_gpu.py::TestZ3FixedWeightsGPU", 120),
    ("tests/integration/test_benchmarks_gpu.py::TestCreditAssignmentScalingGPU", 300),
    ("tests/integration/test_benchmarks_gpu.py::TestSubstratePrecisionScalingGPU", 300),
    (
        "tests/integration/test_benchmarks_gpu.py::TestStabilityPlasticityFrontierGPU",
        300,
    ),
    ("tests/property/test_axis_certifications.py::TestCAxisLocalGoodnessCredit", 600),
    ("tests/property/test_axis_certifications.py::TestCAxisTargetInversionCredit", 600),
    ("tests/property/test_ontology_parity.py", 300),
    ("tests/property/test_readme_build_lock.py::TestReadmeBuildLock", 300),
    ("tests/unit/experiment/test_control_plane.py", 300),
    (
        "tests/property/test_search_space_diverse_sampling_lock.py::test_prefix_is_diverse",
        300,
    ),
    (
        "tests/property/test_search_space_diverse_sampling_lock.py::test_walk_is_deterministic_per_seed",
        300,
    ),
    (
        "tests/property/test_sequence_task_lock.py::test_a_flat_task_refuses_a_sequence_credit_by_the_same_rule",
        60,
    ),
    (
        "tests/property/test_sequence_task_lock.py::test_delayed_cue_is_a_schedulable_task",
        60,
    ),
    (
        "tests/property/test_sequence_task_lock.py::test_the_declared_space_admits_only_a_cell_that_reads_the_time_axis",
        60,
    ),
    (
        "tests/property/test_sequence_task_lock.py::test_the_settle_jacobian_refuses_a_time_major_state",
        60,
    ),
    (
        "tests/property/test_stability_energy_metrics_lock.py::test_one_jacobian_per_stability_measurement",
        300,
    ),
    (
        "tests/property/test_state_algebra_lock.py::test_type_checking_imports_are_not_called_at_runtime",
        300,
    ),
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
    ("tests/acceptance/conftest.py", 1800),
    ("tests/acceptance/test_campaign_evidence_lock.py", 900),
    ("tests/acceptance/test_campaign_lock.py", 900),
    (
        "tests/acceptance/test_demo_acceptance_full_regime.py::test_u1_full_regime_produces_real_measurements",
        1800,
    ),
    ("tests/acceptance/test_promotion_lock.py", 600),
    ("tests/probes/test_t51_probes.py::test_t51_energy_model_probe", 120),
    ("tests/probes/test_t51_probes.py::test_t51_learning_signal_probe", 300),
    ("tests/probes/test_t51_probes.py::test_t51_metric_coverage_probe", 120),
    ("tests/probes/test_t51_probes.py::test_t51_nonnormality_verification_probe", 120),
    ("tests/probes/test_t51_probes.py::test_t51_stability_operator_probe", 120),
    (
        "tests/property/test_cell_evaluation_lock.py::test_cell_trains_and_reports_measured_accuracy",
        300,
    ),
    (
        "tests/property/test_cell_evaluation_lock.py::test_digits_shape_reaches_the_geometry",
        300,
    ),
    (
        "tests/property/test_cell_evaluation_lock.py::test_swapping_credit_changes_the_measurement",
        300,
    ),
    ("tests/property/test_cli_surface_lock.py", 300),
    (
        "tests/property/test_codegen_drift_lock.py::test_generate_all_writes_expected_files",
        600,
    ),
    ("tests/property/test_codegen_drift_lock.py::test_listings_deterministic", 600),
    ("tests/property/test_design_and_rate_lock.py", 120),
    ("tests/property/test_multi_axis_campaign_lock.py", 300),
    ("tests/property/test_price_oracle_lock.py", 300),
    ("tests/property/test_round_loop_mechanism_lock.py", 300),
    ("tests/property/test_run_ledger_lock.py", 300),
    (
        "tests/property/test_stream_advances_lock.py::test_stream_advances_lock",
        300,
    ),
    (
        "tests/acceptance/test_demo_script.py::test_the_seven_beats_run_and_do_not_contradict",
        300,
    ),
    (
        "tests/acceptance/test_demo_script.py::test_two_clean_runs_visit_the_same_cells",
        300,
    ),
    ("tests/acceptance/test_todo63_scientific_validation.py", 900),
    ("tests/acceptance/test_v1_exit.py::test_01_config_drives_loop_cross_domain", 600),
    ("tests/acceptance/test_v1_exit.py::test_02_reachability_locks_pass", 600),
    ("tests/acceptance/test_v1_exit.py::test_03_s10_promotions_non_empty", 600),
    (
        "tests/acceptance/test_v1_exit.py::test_04_ceec_export_and_ceec_link_recorded",
        600,
    ),
    ("tests/acceptance/test_v1_exit.py::test_05_report_artifacts_complete", 600),
    ("tests/acceptance/test_v1_exit.py::test_06_readme_build_lock_green", 60),
    (
        "tests/property/test_cellstream_latency_lock.py::test_cellstream_first_cell_latency",
        30,
    ),
    (
        "tests/property/test_family_defect_locks.py::test_ntm_detaches_its_recurrent_state",
        300,
    ),
    (
        "tests/property/test_family_defect_locks.py::test_a_language_task_declares_its_token_lane",
        300,
    ),
    ("tests/primitives/test_surface_fit.py", 300),
    ("tests/property/test_axis_liveness_lock.py", 180),
    (
        "tests/property/test_cell_evaluation_lock.py::test_record_carries_measurement_and_a_derived_verdict",
        300,
    ),
    ("tests/property/test_corpus_coverage_lock.py", 120),
    (
        "tests/property/test_credit_readout_paths_lock.py::test_pooled_readout_credits_update_every_weight",
        120,
    ),
    (
        "tests/property/test_credit_readout_paths_lock.py::test_homeostatic_updates_transformer_fused_qkv",
        120,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_graph_trainer_routes_through_train_step",
        120,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_graph_trainer_moves_params_through_pipeline",
        120,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_graph_credits_produce_different_updates",
        180,
    ),
    (
        "tests/property/test_graph_pipeline_lock.py::test_graph_classification_routes_graph_kwargs",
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
        "tests/property/test_graph_pipeline_lock.py::test_graph_kwargs_are_geometry_conditional",
        120,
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
    (
        "tests/property/test_sequence_task_lock.py::test_the_smoke_cell_reports_a_bar_verdict",
        120,
    ),
    ("tests/property/test_substrate_reaches_compute_lock.py", 120),
    ("tests/property/test_surface_inventory_lock.py", 120),
    (
        "tests/property/test_surface_cli_repro_lock.py::test_a_replay_that_matches_passes",
        300,
    ),
    (
        "tests/property/test_hyperparameter_effect_lock.py::test_geometry_width_reaches_every_cell_it_can_size",
        600,
    ),
    (
        "tests/property/test_hyperparameter_effect_lock.py::test_pipeline_stages_timed",
        60,
    ),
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
