"""Experiment execution package — lazy loading.

This module uses lazy loading to avoid eager imports of heavy submodules.
Submodules and symbols are imported on first access via __getattr__.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

    from computronium.experiment.execution import (
        allocator,
        backends,
        batch,
        batch_sizer,
        claim_box,
        decision,
        optuna_adapter,
        pipeline,
        policy,
        pricing,
        replay,
        settle_operator,
        stage,
        stages_impl,
        stream,
        sysctx,
    )
    from computronium.experiment.execution.allocator import (
        Abandonment,
        AllocationPolicy,
        AllocationState,
        EvidenceDrivenAllocator,
        Promotion,
        PromotionCandidate,
    )
    from computronium.experiment.execution.backends import (
        EvaluationResult,
        EvaluationTask,
        ExecutionBackend,
        Failure,
        LocalBackend,
        MultiprocessBackend,
        Success,
    )
    from computronium.experiment.execution.contrast_design import (
        ContrastAssignment,
        ContrastDesign,
        ContrastDesignKind,
        Factor,
        create_contrast_design,
        create_fractional_factorial_design,
        create_full_factorial_design,
        create_ofat_design,
        create_plackett_burman_design,
    )
    from computronium.experiment.execution.decision import (
        Decision,
        Replication,
        RoundController,
        complete_run,
        continue_round,
        create_decision,
        pause_run,
        stop_run,
    )
    from computronium.experiment.execution.optuna_adapter import (
        OptunaDistributionAdapter,
    )
    from computronium.experiment.execution.pipeline import (
        PipelineConfig,
        PipelineRunner,
        PipelineState,
    )
    from computronium.experiment.execution.policy import (
        POLICY_CATALOG,
        DiverseRandomPolicy,
        EvolutionPolicy,
        ModelBasedPolicy,
        Policy,
        ProposalContext,
        RecordSource,
        RoundRobinGridPolicy,
        StrategyProgressionPolicy,
        StratifiedRandomPolicy,
        SynthesisPolicy,
        TrainerDrivenPolicy,
        UniformRandomPolicy,
        create_policy,
        policy_context,
        resolve_objectives,
    )
    from computronium.experiment.execution.pricing import PricePlan, price_plan
    from computronium.experiment.execution.replay import compute_run_replay_hash
    from computronium.experiment.execution.settle_operator import (
        hidden_stack_operator,
        layer_weight_shapes,
        settle_step_operator,
        settle_step_operator_at_state,
    )
    from computronium.experiment.execution.stage import (
        S1_FRAME,
        S2_SPACE,
        S3_SCHEDULE,
        S4_GATE,
        S5_COMPOSE,
        S6_TRAIN,
        S7_MEASURE,
        S8_RECORD,
        S9_ATTRIBUTE,
        S10_DECIDE,
        S11_REPORT,
        STAGE_REGISTRY,
        STAGE_SPECS,
        Fragment,
        Proposal,
        Stage,
        StageContext,
        StageGate,
        StageId,
        StageSpec,
        StageTransition,
        get_next_stage,
        get_previous_stage,
        get_stage_spec,
    )
    from computronium.experiment.execution.stages_impl import (
        STAGE_IMPLEMENTATIONS,
        AttributeStage,
        ComposeStage,
        DecideStage,
        FrameStage,
        GateStage,
        MeasureStage,
        RecordStage,
        ReportStage,
        ScheduleStage,
        SpaceStage,
        TrainStage,
        _allocate_origins,
        _design_factors,
        _is_assignment,
        _match_design,
        _origins_for_design,
        get_stage_implementation,
    )
    from computronium.experiment.execution.sysctx import (
        EnvironmentSnapshot,
        SystemContext,
        capture_environment_snapshot,
    )
    from computronium.experiment.kernel.compose import (
        GRID_CREDITS,
        GRID_DYNAMICS,
        GRID_UPDATES,
        ComposedCell,
        ProposalComposeError,
        _fit_geometry,
        build_geometry_config,
        compose_cell_system,
        compose_configs,
        geometry_param_count,
    )
    from computronium.experiment.kernel.evaluate import (
        CellEvaluation,
        TaskShape,
        cell_record,
        compute_energy_metrics,
        compute_stability_metrics,
        evaluate_cell,
        history_metrics,
        task_shape,
    )
    from computronium.experiment.kernel.resources import (
        Budget,
        CostModel,
        SimpleCostModel,
    )
    from computronium.experiment.kernel.search_space import (
        SearchSpace,
        ShapeResolver,
        declared_cell_count,
        generate_candidates,
        iter_candidates,
        narrow_domain,
        search_space_from_spec,
    )

# Define all public symbols for static analysis and tab completion
__all__ = [
    "GRID_CREDITS",
    "GRID_DYNAMICS",
    "GRID_UPDATES",
    "POLICY_CATALOG",
    "S1_FRAME",
    "S2_SPACE",
    "S3_SCHEDULE",
    "S4_GATE",
    "S5_COMPOSE",
    "S6_TRAIN",
    "S7_MEASURE",
    "S8_RECORD",
    "S9_ATTRIBUTE",
    "S10_DECIDE",
    "S11_REPORT",
    "STAGE_IMPLEMENTATIONS",
    "STAGE_REGISTRY",
    "STAGE_SPECS",
    "Abandonment",
    "AllocationPolicy",
    "AllocationState",
    "AttributeStage",
    "Budget",
    "CellEvaluation",
    "ComposeStage",
    "ComposedCell",
    "ContrastAssignment",
    "ContrastDesign",
    "ContrastDesignKind",
    "CostModel",
    "DecideStage",
    "Decision",
    "DiverseRandomPolicy",
    "EnvironmentSnapshot",
    "EvaluationResult",
    "EvaluationTask",
    "EvidenceDrivenAllocator",
    "EvolutionPolicy",
    "ExecutionBackend",
    "Factor",
    "Failure",
    "Fragment",
    "FrameStage",
    "GateStage",
    "LocalBackend",
    "MeasureStage",
    "ModelBasedPolicy",
    "MultiprocessBackend",
    "OptunaDistributionAdapter",
    "PipelineConfig",
    "PipelineRunner",
    "PipelineState",
    "Policy",
    "PricePlan",
    "Promotion",
    "PromotionCandidate",
    "Proposal",
    "ProposalComposeError",
    "ProposalContext",
    "RecordSource",
    "RecordStage",
    "Replication",
    "ReportStage",
    "RoundController",
    "RoundRobinGridPolicy",
    "ScheduleStage",
    "SearchSpace",
    "ShapeResolver",
    "SimpleCostModel",
    "SpaceStage",
    "Stage",
    "StageContext",
    "StageGate",
    "StageId",
    "StageSpec",
    "StageTransition",
    "StrategyProgressionPolicy",
    "StratifiedRandomPolicy",
    "Success",
    "SynthesisPolicy",
    "SystemContext",
    "TaskShape",
    "TrainStage",
    "TrainerDrivenPolicy",
    "UniformRandomPolicy",
    "_allocate_origins",
    "_design_factors",
    "_fit_geometry",
    "_is_assignment",
    "_match_design",
    "_origins_for_design",
    "allocator",
    "backends",
    "batch",
    "batch_sizer",
    "build_geometry_config",
    "capture_environment_snapshot",
    "cell_record",
    "claim_box",
    "complete_run",
    "compose_cell_system",
    "compose_configs",
    "compute_energy_metrics",
    "compute_run_replay_hash",
    "compute_stability_metrics",
    "continue_round",
    "create_contrast_design",
    "create_decision",
    "create_fractional_factorial_design",
    "create_full_factorial_design",
    "create_ofat_design",
    "create_plackett_burman_design",
    "create_policy",
    "decision",
    "declared_cell_count",
    "evaluate_cell",
    "generate_candidates",
    "geometry_param_count",
    "get_next_stage",
    "get_previous_stage",
    "get_stage_implementation",
    "get_stage_spec",
    "hidden_stack_operator",
    "history_metrics",
    "iter_candidates",
    "layer_weight_shapes",
    "narrow_domain",
    "optuna_adapter",
    "pause_run",
    "pipeline",
    "policy",
    "policy_context",
    "price_plan",
    "pricing",
    "replay",
    "resolve_objectives",
    "search_space_from_spec",
    "settle_operator",
    "settle_step_operator",
    "settle_step_operator_at_state",
    "stage",
    "stages_impl",
    "stop_run",
    "stream",
    "sysctx",
    "task_shape",
]

# Lazy submodule cache
_lazy_submodules: dict[str, ModuleType] = {}

# Symbol to submodule mapping
_symbol_to_module: dict[str, str] = {
    # allocator
    "Abandonment": "allocator",
    "AllocationPolicy": "allocator",
    "AllocationState": "allocator",
    "EvidenceDrivenAllocator": "allocator",
    "Promotion": "allocator",
    "PromotionCandidate": "allocator",
    # backends
    "EvaluationResult": "backends",
    "EvaluationTask": "backends",
    "ExecutionBackend": "backends",
    "Failure": "backends",
    "LocalBackend": "backends",
    "MultiprocessBackend": "backends",
    "Success": "backends",
    # budget (canonical definitions live in the kernel)
    "Budget": "kernel.resources",
    "CostModel": "kernel.resources",
    "SimpleCostModel": "kernel.resources",
    # compose (moved to kernel)
    "GRID_CREDITS": "kernel.compose",
    "GRID_DYNAMICS": "kernel.compose",
    "GRID_UPDATES": "kernel.compose",
    "ComposedCell": "kernel.compose",
    "ProposalComposeError": "kernel.compose",
    "_fit_geometry": "kernel.compose",
    "build_geometry_config": "kernel.compose",
    "compose_cell_system": "kernel.compose",
    "compose_configs": "kernel.compose",
    "geometry_param_count": "kernel.compose",
    # contrast_design
    "ContrastAssignment": "contrast_design",
    "ContrastDesign": "contrast_design",
    "ContrastDesignKind": "contrast_design",
    "Factor": "contrast_design",
    "create_contrast_design": "contrast_design",
    "create_fractional_factorial_design": "contrast_design",
    "create_full_factorial_design": "contrast_design",
    "create_ofat_design": "contrast_design",
    "create_plackett_burman_design": "contrast_design",
    # decision
    "Decision": "decision",
    "Replication": "decision",
    "RoundController": "decision",
    "complete_run": "decision",
    "continue_round": "decision",
    "create_decision": "decision",
    "pause_run": "decision",
    "stop_run": "decision",
    # evaluate (moved to kernel)
    "CellEvaluation": "kernel.evaluate",
    "TaskShape": "kernel.evaluate",
    "cell_record": "kernel.evaluate",
    "compute_energy_metrics": "kernel.evaluate",
    "compute_stability_metrics": "kernel.evaluate",
    "evaluate_cell": "kernel.evaluate",
    "history_metrics": "kernel.evaluate",
    "task_shape": "kernel.evaluate",
    # optuna_adapter
    "OptunaDistributionAdapter": "optuna_adapter",
    # pipeline
    "PipelineConfig": "pipeline",
    "PipelineRunner": "pipeline",
    "PipelineState": "pipeline",
    # policy
    "POLICY_CATALOG": "policy",
    "DiverseRandomPolicy": "policy",
    "EvolutionPolicy": "policy",
    "ModelBasedPolicy": "policy",
    "Policy": "policy",
    "ProposalContext": "policy",
    "RecordSource": "policy",
    "RoundRobinGridPolicy": "policy",
    "StrategyProgressionPolicy": "policy",
    "StratifiedRandomPolicy": "policy",
    "SynthesisPolicy": "policy",
    "TrainerDrivenPolicy": "policy",
    "UniformRandomPolicy": "policy",
    "create_policy": "policy",
    "policy_context": "policy",
    "resolve_objectives": "policy",
    # pricing
    "PricePlan": "pricing",
    "price_plan": "pricing",
    # replay
    "compute_run_replay_hash": "replay",
    # search_space (moved to kernel)
    "SearchSpace": "kernel.search_space",
    "ShapeResolver": "kernel.search_space",
    "declared_cell_count": "kernel.search_space",
    "generate_candidates": "kernel.search_space",
    "iter_candidates": "kernel.search_space",
    "narrow_domain": "kernel.search_space",
    "search_space_from_spec": "kernel.search_space",
    # settle_operator
    "hidden_stack_operator": "settle_operator",
    "layer_weight_shapes": "settle_operator",
    "settle_step_operator": "settle_operator",
    "settle_step_operator_at_state": "settle_operator",
    # stage
    "S1_FRAME": "stage",
    "S2_SPACE": "stage",
    "S3_SCHEDULE": "stage",
    "S4_GATE": "stage",
    "S5_COMPOSE": "stage",
    "S6_TRAIN": "stage",
    "S7_MEASURE": "stage",
    "S8_RECORD": "stage",
    "S9_ATTRIBUTE": "stage",
    "S10_DECIDE": "stage",
    "S11_REPORT": "stage",
    "STAGE_REGISTRY": "stage",
    "STAGE_SPECS": "stage",
    "Fragment": "stage",
    "Proposal": "stage",
    "Stage": "stage",
    "StageContext": "stage",
    "StageGate": "stage",
    "StageId": "stage",
    "StageSpec": "stage",
    "StageTransition": "stage",
    "get_next_stage": "stage",
    "get_previous_stage": "stage",
    "get_stage_spec": "stage",
    # stages_impl
    "STAGE_IMPLEMENTATIONS": "stages_impl",
    "AttributeStage": "stages_impl",
    "ComposeStage": "stages_impl",
    "DecideStage": "stages_impl",
    "FrameStage": "stages_impl",
    "GateStage": "stages_impl",
    "MeasureStage": "stages_impl",
    "RecordStage": "stages_impl",
    "ReportStage": "stages_impl",
    "ScheduleStage": "stages_impl",
    "SpaceStage": "stages_impl",
    "TrainStage": "stages_impl",
    "get_stage_implementation": "stages_impl",
    "_allocate_origins": "stages_impl",
    "_design_factors": "stages_impl",
    "_is_assignment": "stages_impl",
    "_match_design": "stages_impl",
    "_origins_for_design": "stages_impl",
    # sysctx
    "EnvironmentSnapshot": "sysctx",
    "SystemContext": "sysctx",
    "capture_environment_snapshot": "sysctx",
}


def _get_submodule(full_name: str) -> ModuleType:
    """Get or import a submodule by full name."""
    if full_name not in _lazy_submodules:
        _lazy_submodules[full_name] = __import__(full_name, fromlist=["*"])
    return _lazy_submodules[full_name]


def __getattr__(name: str) -> Any:
    """Lazy load submodules and symbols on first access."""
    # Submodules
    if name in {
        "allocator",
        "backends",
        "batch",
        "batch_sizer",
        "claim_box",
        "contrast_design",
        "decision",
        "optuna_adapter",
        "pipeline",
        "policy",
        "pricing",
        "replay",
        "settle_operator",
        "stage",
        "stages_impl",
        "stream",
        "sysctx",
    }:
        return _get_submodule(f"computronium.experiment.execution.{name}")

    # Symbols from specific submodules
    if name in _symbol_to_module:
        submodule_name = _symbol_to_module[name]
        if submodule_name.startswith("kernel."):
            # Kernel modules moved to computronium.experiment.kernel
            full_name = f"computronium.experiment.{submodule_name}"
        else:
            full_name = f"computronium.experiment.execution.{submodule_name}"
        submodule = _get_submodule(full_name)
        return getattr(submodule, name)

    raise AttributeError(
        f"module 'computronium.experiment.execution' has no attribute '{name}'"
    )


def __dir__() -> list[str]:
    """Include lazy symbols in dir() for tab completion."""
    return __all__
