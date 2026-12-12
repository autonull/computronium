"""Lazy surface: only the names that resolve.

The re-exports whose modules were archived with the SEC loop (TODO124)
are gone; a name here is one an importer can actually reach.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

    from computronium.experiment.evidence import (
        artifacts,
        claims,
        mirror,
        procedures,
        protocol,
        status,
    )
    from computronium.experiment.evidence.artifacts import (
        Artifact,
        ArtifactInput,
        ArtifactRole,
        ArtifactStorage,
        ArtifactStore,
        ExternalStore,
        FilesystemExternalStore,
    )
    from computronium.experiment.evidence.claims import (
        DEFAULT_MIN_SEEDS,
        Alert,
        AxisImpact,
        CellMetrics,
        Claim,
        alert_on_constraint_violation,
        alert_on_divergence,
        alert_on_resource_exhaustion,
        alert_on_stagnation,
        beats_baseline,
        cell_metrics_by_axis_value,
        check_all_alerts,
        check_leakage,
        claim_eligible,
        claim_eligible_by_achieved_seeds,
        compare_matched_cost,
        derive_claims,
        evaluation_data_allowed,
        filter_by_data_origin,
        filter_by_maturity,
        filter_claim_eligible,
        filter_matured,
        filter_promoted,
        generalizes,
        group_by_cell_key,
        group_by_replication_key,
        is_calibration_data,
        is_exploration_data,
        is_policy_selected_data,
        is_test_data,
        matured,
        pairing_key,
        promoted,
        replication_key,
        robust,
        same_hardware_class,
        strongest_axis,
        training_data_allowed,
        valid_comparison,
    )
    from computronium.experiment.evidence.procedures import (
        ASSESSMENT_PROCEDURES,
        get_assessment_procedure,
        list_assessment_procedures,
        register_assessment_procedure,
    )
    from computronium.experiment.evidence.protocol import (
        SYNTHETIC_FIXTURE,
        ComparisonError,
        ComparisonGuard,
        CostBudget,
        CostBudgetKind,
        EffectSizeResult,
        SyntheticGroundTruth,
        cohens_d_paired,
        compute_effect_size,
        create_synthetic_fixture,
        wilcoxon_paired,
    )
    from computronium.experiment.evidence.status import (
        AssessmentProcedure,
        AssessmentProcedureKind,
        Assessments,
        DerivedClaims,
        Observations,
        StatusBundle,
        StatusLegacy,
        _canonical_json,
        build_assessments_from_legacy,
        build_legacy_from_assessments,
    )
    from computronium.experiment.evidence.store import (
        DuplicateMeasurementError,
        ProvenanceModel,
        RecordInputModel,
        RecordOutputModel,
        RecordStore,
        RunInfo,
        ScheduleModel,
        StatusModel,
        StoreConfig,
        StoreError,
        TableName,
        TableSlice,
        UnsupportedSchemaVersionError,
        format_replication_key,
    )

__all__ = [
    "ASSESSMENT_PROCEDURES",
    "DEFAULT_MIN_SEEDS",
    "SYNTHETIC_FIXTURE",
    "Alert",
    "Artifact",
    "ArtifactInput",
    "ArtifactRole",
    "ArtifactStorage",
    "ArtifactStore",
    "AssessmentProcedure",
    "AssessmentProcedureKind",
    "Assessments",
    "AxisImpact",
    "CellMetrics",
    "Claim",
    "ComparisonError",
    "ComparisonGuard",
    "CostBudget",
    "CostBudgetKind",
    "DerivedClaims",
    "DuplicateMeasurementError",
    "EffectSizeResult",
    "ExternalStore",
    "FilesystemExternalStore",
    "Observations",
    "ProvenanceModel",
    "RecordInputModel",
    "RecordOutputModel",
    "RecordStore",
    "RunInfo",
    "ScheduleModel",
    "StatusBundle",
    "StatusLegacy",
    "StatusModel",
    "StoreConfig",
    "StoreError",
    "SyntheticGroundTruth",
    "TableName",
    "TableSlice",
    "UnsupportedSchemaVersionError",
    "_canonical_json",
    "alert_on_constraint_violation",
    "alert_on_divergence",
    "alert_on_resource_exhaustion",
    "alert_on_stagnation",
    "artifacts",
    "beats_baseline",
    "build_assessments_from_legacy",
    "build_legacy_from_assessments",
    "cell_metrics_by_axis_value",
    "check_all_alerts",
    "check_leakage",
    "claim_eligible",
    "claim_eligible_by_achieved_seeds",
    "claims",
    "cohens_d_paired",
    "compare_matched_cost",
    "compute_effect_size",
    "create_synthetic_fixture",
    "derive_claims",
    "evaluation_data_allowed",
    "filter_by_data_origin",
    "filter_by_maturity",
    "filter_claim_eligible",
    "filter_matured",
    "filter_promoted",
    "format_replication_key",
    "generalizes",
    "get_assessment_procedure",
    "group_by_cell_key",
    "group_by_replication_key",
    "is_calibration_data",
    "is_exploration_data",
    "is_policy_selected_data",
    "is_test_data",
    "list_assessment_procedures",
    "matured",
    "mirror",
    "pairing_key",
    "procedures",
    "promoted",
    "protocol",
    "register_assessment_procedure",
    "replication_key",
    "robust",
    "same_hardware_class",
    "status",
    "strongest_axis",
    "training_data_allowed",
    "valid_comparison",
    "wilcoxon_paired",
]

_symbol_to_module: dict[str, str] = {
    "ASSESSMENT_PROCEDURES": "procedures",
    "Alert": "claims",
    "Artifact": "artifacts",
    "ArtifactInput": "artifacts",
    "ArtifactRole": "artifacts",
    "ArtifactStorage": "artifacts",
    "ArtifactStore": "artifacts",
    "AssessmentProcedure": "status",
    "AssessmentProcedureKind": "status",
    "Assessments": "status",
    "AxisImpact": "claims",
    "CellMetrics": "claims",
    "Claim": "claims",
    "ComparisonError": "protocol",
    "ComparisonGuard": "protocol",
    "CostBudget": "protocol",
    "CostBudgetKind": "protocol",
    "DEFAULT_MIN_SEEDS": "claims",
    "DerivedClaims": "status",
    "DuplicateMeasurementError": "store",
    "EffectSizeResult": "protocol",
    "ExternalStore": "artifacts",
    "FilesystemExternalStore": "artifacts",
    "Observations": "status",
    "ProvenanceModel": "store",
    "RecordInputModel": "store",
    "RecordOutputModel": "store",
    "RecordStore": "store",
    "RunInfo": "store",
    "SYNTHETIC_FIXTURE": "protocol",
    "ScheduleModel": "store",
    "StatusBundle": "status",
    "StatusLegacy": "status",
    "StatusModel": "store",
    "StoreConfig": "store",
    "StoreError": "store",
    "SyntheticGroundTruth": "protocol",
    "TableName": "store",
    "TableSlice": "store",
    "UnsupportedSchemaVersionError": "store",
    "_canonical_json": "status",
    "alert_on_constraint_violation": "claims",
    "alert_on_divergence": "claims",
    "alert_on_resource_exhaustion": "claims",
    "alert_on_stagnation": "claims",
    "beats_baseline": "claims",
    "build_assessments_from_legacy": "status",
    "build_legacy_from_assessments": "status",
    "cell_metrics_by_axis_value": "claims",
    "check_all_alerts": "claims",
    "check_leakage": "claims",
    "claim_eligible": "claims",
    "claim_eligible_by_achieved_seeds": "claims",
    "cohens_d_paired": "protocol",
    "compare_matched_cost": "claims",
    "compute_effect_size": "protocol",
    "create_synthetic_fixture": "protocol",
    "derive_claims": "claims",
    "evaluation_data_allowed": "claims",
    "filter_by_data_origin": "claims",
    "filter_by_maturity": "claims",
    "filter_claim_eligible": "claims",
    "filter_matured": "claims",
    "filter_promoted": "claims",
    "format_replication_key": "store",
    "generalizes": "claims",
    "get_assessment_procedure": "procedures",
    "group_by_cell_key": "claims",
    "group_by_replication_key": "claims",
    "is_calibration_data": "claims",
    "is_exploration_data": "claims",
    "is_policy_selected_data": "claims",
    "is_test_data": "claims",
    "list_assessment_procedures": "procedures",
    "matured": "claims",
    "pairing_key": "claims",
    "promoted": "claims",
    "register_assessment_procedure": "procedures",
    "replication_key": "claims",
    "robust": "claims",
    "same_hardware_class": "claims",
    "strongest_axis": "claims",
    "training_data_allowed": "claims",
    "valid_comparison": "claims",
    "wilcoxon_paired": "protocol",
}

_SUBMODULES = frozenset({
    "status",
    "procedures",
    "claims",
    "artifacts",
    "mirror",
    "protocol",
})

_lazy_submodules: dict[str, ModuleType] = {}


def _get_submodule(full_name: str) -> ModuleType:
    """Get or import a submodule by full name."""
    if full_name not in _lazy_submodules:
        _lazy_submodules[full_name] = __import__(full_name, fromlist=["*"])
    return _lazy_submodules[full_name]


def __getattr__(name: str) -> Any:
    """Lazy load submodules and symbols on first access."""
    if name in _SUBMODULES:
        return _get_submodule(f"computronium.experiment.evidence.{name}")
    if name in _symbol_to_module:
        module = _symbol_to_module[name]
        full_name = (
            f"computronium.experiment.{module}"
            if module.startswith("kernel.")
            else module
            if module.startswith("computronium.")
            else f"computronium.experiment.evidence.{module}"
        )
        return getattr(_get_submodule(full_name), name)
    raise AttributeError(
        f"module 'computronium.experiment.evidence' has no attribute '{name}'"
    )


def __dir__() -> list[str]:
    """Include lazy symbols in dir() for tab completion."""
    return __all__
