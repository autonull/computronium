"""Experiment execution: the stage registry, the settle operator, dedup.

Everything else the old package re-exported came from modules archived
with the SEC loop (TODO124); this surface lists only what resolves, and
``tests/property/test_declared_packages_import`` keeps it honest.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

    from computronium.experiment.execution import dedup, settle_operator, stage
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
        StageGate,
        StageId,
        StageSpec,
        StageTransition,
        get_next_stage,
        get_previous_stage,
        get_stage_spec,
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

__all__ = [
    "GRID_CREDITS",
    "GRID_DYNAMICS",
    "GRID_UPDATES",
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
    "STAGE_REGISTRY",
    "STAGE_SPECS",
    "Budget",
    "CellEvaluation",
    "ComposedCell",
    "CostModel",
    "Fragment",
    "Proposal",
    "ProposalComposeError",
    "SearchSpace",
    "ShapeResolver",
    "SimpleCostModel",
    "StageGate",
    "StageId",
    "StageSpec",
    "StageTransition",
    "TaskShape",
    "_fit_geometry",
    "build_geometry_config",
    "cell_record",
    "compose_cell_system",
    "compose_configs",
    "compute_energy_metrics",
    "compute_stability_metrics",
    "declared_cell_count",
    "dedup",
    "evaluate_cell",
    "generate_candidates",
    "geometry_param_count",
    "get_next_stage",
    "get_previous_stage",
    "get_stage_spec",
    "hidden_stack_operator",
    "history_metrics",
    "iter_candidates",
    "layer_weight_shapes",
    "narrow_domain",
    "search_space_from_spec",
    "settle_operator",
    "settle_step_operator",
    "settle_step_operator_at_state",
    "stage",
    "task_shape",
]

_symbol_to_module: dict[str, str] = {
    "Budget": "kernel.resources",
    "CellEvaluation": "kernel.evaluate",
    "ComposedCell": "kernel.compose",
    "CostModel": "kernel.resources",
    "Fragment": "stage",
    "GRID_CREDITS": "kernel.compose",
    "GRID_DYNAMICS": "kernel.compose",
    "GRID_UPDATES": "kernel.compose",
    "Proposal": "stage",
    "ProposalComposeError": "kernel.compose",
    "S10_DECIDE": "stage",
    "S11_REPORT": "stage",
    "S1_FRAME": "stage",
    "S2_SPACE": "stage",
    "S3_SCHEDULE": "stage",
    "S4_GATE": "stage",
    "S5_COMPOSE": "stage",
    "S6_TRAIN": "stage",
    "S7_MEASURE": "stage",
    "S8_RECORD": "stage",
    "S9_ATTRIBUTE": "stage",
    "STAGE_REGISTRY": "stage",
    "STAGE_SPECS": "stage",
    "SearchSpace": "kernel.search_space",
    "ShapeResolver": "kernel.search_space",
    "SimpleCostModel": "kernel.resources",
    "StageGate": "stage",
    "StageId": "stage",
    "StageSpec": "stage",
    "StageTransition": "stage",
    "TaskShape": "kernel.evaluate",
    "_fit_geometry": "kernel.compose",
    "build_geometry_config": "kernel.compose",
    "cell_record": "kernel.evaluate",
    "compose_cell_system": "kernel.compose",
    "compose_configs": "kernel.compose",
    "compute_energy_metrics": "kernel.evaluate",
    "compute_stability_metrics": "kernel.evaluate",
    "declared_cell_count": "kernel.search_space",
    "evaluate_cell": "kernel.evaluate",
    "generate_candidates": "kernel.search_space",
    "geometry_param_count": "kernel.compose",
    "get_next_stage": "stage",
    "get_previous_stage": "stage",
    "get_stage_spec": "stage",
    "hidden_stack_operator": "settle_operator",
    "history_metrics": "kernel.evaluate",
    "iter_candidates": "kernel.search_space",
    "layer_weight_shapes": "settle_operator",
    "narrow_domain": "kernel.search_space",
    "search_space_from_spec": "kernel.search_space",
    "settle_step_operator": "settle_operator",
    "settle_step_operator_at_state": "settle_operator",
    "task_shape": "kernel.evaluate",
}

_SUBMODULES = frozenset({"dedup", "stage", "settle_operator"})

_lazy_submodules: dict[str, ModuleType] = {}


def _get_submodule(full_name: str) -> ModuleType:
    """Get or import a submodule by full name."""
    if full_name not in _lazy_submodules:
        _lazy_submodules[full_name] = __import__(full_name, fromlist=["*"])
    return _lazy_submodules[full_name]


def __getattr__(name: str) -> Any:
    """Lazy load submodules and symbols on first access."""
    if name in _SUBMODULES:
        return _get_submodule(f"computronium.experiment.execution.{name}")
    if name in _symbol_to_module:
        module = _symbol_to_module[name]
        full_name = (
            f"computronium.experiment.{module}"
            if module.startswith("kernel.")
            else f"computronium.experiment.execution.{module}"
        )
        return getattr(_get_submodule(full_name), name)
    raise AttributeError(
        f"module 'computronium.experiment.execution' has no attribute '{name}'"
    )


def __dir__() -> list[str]:
    """Include lazy symbols in dir() for tab completion."""
    return __all__
