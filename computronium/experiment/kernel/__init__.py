"""Kernel: Shared core for experiment execution.

This package contains the core infrastructure shared by all experiment
runners: composition, evaluation, search space, resource tracking, and
database persistence.

Imports are lazy (TODO128 R8): a lab cell worker needs composition and
evaluation only, and must not pay for the evidence store (duckdb) or the
campaign cost model merely for importing ``kernel.evaluate``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from computronium.experiment.evidence.store import (
        DuplicateMeasurementError,
        RecordStore,
        RunInfo,
        StoreConfig,
        StoreError,
    )
    from computronium.experiment.kernel.compose import (
        ProposalComposeError,
        compose_cell_system,
        compose_configs,
    )
    from computronium.experiment.kernel.evaluate import (
        CellEvaluation,
        EvaluationError,
        TaskShape,
        cell_record,
        evaluate_cell,
        task_shape,
    )
    from computronium.experiment.kernel.resources import (
        CARBON_INTENSITY,
        GPU_POWER_WATTS,
        GPU_PRICING_USD_PER_HOUR,
        Budget,
        CampaignCostTracker,
        CostModel,
        CostTracker,
        ResourceUsage,
        SimpleCostModel,
        estimate_campaign_cost,
    )
    from computronium.experiment.kernel.search_space import (
        SearchSpace,
        VoidCache,
        generate_candidates,
        iter_candidates,
        search_space_from_spec,
    )

__all__ = [
    "CARBON_INTENSITY",
    "GPU_POWER_WATTS",
    "GPU_PRICING_USD_PER_HOUR",
    "Budget",
    "CampaignCostTracker",
    "CellEvaluation",
    "CostModel",
    "CostTracker",
    "DuplicateMeasurementError",
    "EvaluationError",
    "ProposalComposeError",
    "RecordStore",
    "ResourceUsage",
    "RunInfo",
    "SearchSpace",
    "SimpleCostModel",
    "StoreConfig",
    "StoreError",
    "TaskShape",
    "VoidCache",
    "cell_record",
    "compose_cell_system",
    "compose_configs",
    "estimate_campaign_cost",
    "evaluate_cell",
    "generate_candidates",
    "iter_candidates",
    "search_space_from_spec",
    "task_shape",
]

_SYMBOL_TO_MODULE: dict[str, str] = {
    "DuplicateMeasurementError": "computronium.experiment.evidence.store",
    "RecordStore": "computronium.experiment.evidence.store",
    "RunInfo": "computronium.experiment.evidence.store",
    "StoreConfig": "computronium.experiment.evidence.store",
    "StoreError": "computronium.experiment.evidence.store",
    "ProposalComposeError": "computronium.experiment.kernel.compose",
    "compose_cell_system": "computronium.experiment.kernel.compose",
    "compose_configs": "computronium.experiment.kernel.compose",
    "CellEvaluation": "computronium.experiment.kernel.evaluate",
    "EvaluationError": "computronium.experiment.kernel.evaluate",
    "TaskShape": "computronium.experiment.kernel.evaluate",
    "cell_record": "computronium.experiment.kernel.evaluate",
    "evaluate_cell": "computronium.experiment.kernel.evaluate",
    "task_shape": "computronium.experiment.kernel.evaluate",
    "CARBON_INTENSITY": "computronium.experiment.kernel.resources",
    "GPU_POWER_WATTS": "computronium.experiment.kernel.resources",
    "GPU_PRICING_USD_PER_HOUR": "computronium.experiment.kernel.resources",
    "Budget": "computronium.experiment.kernel.resources",
    "CampaignCostTracker": "computronium.experiment.kernel.resources",
    "CostModel": "computronium.experiment.kernel.resources",
    "CostTracker": "computronium.experiment.kernel.resources",
    "ResourceUsage": "computronium.experiment.kernel.resources",
    "SimpleCostModel": "computronium.experiment.kernel.resources",
    "estimate_campaign_cost": "computronium.experiment.kernel.resources",
    "SearchSpace": "computronium.experiment.kernel.search_space",
    "VoidCache": "computronium.experiment.kernel.search_space",
    "generate_candidates": "computronium.experiment.kernel.search_space",
    "iter_candidates": "computronium.experiment.kernel.search_space",
    "search_space_from_spec": "computronium.experiment.kernel.search_space",
}


def __getattr__(name: str) -> Any:
    module_name = _SYMBOL_TO_MODULE.get(name)
    if module_name is None:
        raise AttributeError(
            f"module 'computronium.experiment.kernel' has no attribute '{name}'"
        )
    module = __import__(module_name, fromlist=[name])
    value = getattr(module, name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return __all__
