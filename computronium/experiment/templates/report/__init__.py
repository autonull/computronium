"""Report template system (Phase A).

Jinja2-based templates with Pydantic context models for publication-grade reports.
"""

from computronium.experiment.templates.report.generator import (
    JinjaReportGenerator,
    generate_report_from_store,
)
from computronium.experiment.templates.report.models import (
    AblationResult,
    AxisCoverage,
    CampaignConfig,
    FailureTaxonomy,
    GraphReportContext,
    Hypothesis,
    LanguageReportContext,
    ParetoPoint,
    ReportContext,
    ReportMetadata,
    ReproducibilityInfo,
    RLReportContext,
    StabilityMetrics,
    StatisticalResult,
    TabularReportContext,
    TemplateConfig,
    VisionReportContext,
)

__all__ = [
    "AblationResult",
    "AxisCoverage",
    "CampaignConfig",
    "FailureTaxonomy",
    "GraphReportContext",
    "Hypothesis",
    # Generator
    "JinjaReportGenerator",
    "LanguageReportContext",
    "ParetoPoint",
    "RLReportContext",
    # Models
    "ReportContext",
    "ReportMetadata",
    "ReproducibilityInfo",
    "StabilityMetrics",
    "StatisticalResult",
    "TabularReportContext",
    "TemplateConfig",
    # Domain-specific contexts
    "VisionReportContext",
    "generate_report_from_store",
]
