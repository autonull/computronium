"""AlgorithmIdentityCard: per-primitive provenance schema (TODO18 1.2).

One card per Credit / Update / Plasticity primitive, attached as a class
attribute. The card pins the primitive to its reference equations, states
deviations from the literature, and names the exact pseudo-gradient — so
comparisons across the ontology axes are made against stated math, not
marketing labels.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

__all__ = [
    "AlgorithmIdentityCard",
    "BiasReference",
    "EstimatorKind",
]

# How a credit rule relates to the global gradient (TODO93 B6). A rule that
# optimizes a local objective does not estimate that gradient, so labelling it
# a "biased estimator" is a category error; ``objective_local`` is the honest
# class and its ``bias_reference`` is ``none``.
type EstimatorKind = Literal[
    "exact",
    "surrogate",
    "gradient_approx",
    "objective_local",
    "local_supervised",
    "score_function",
    "forward_mode",
    "zeroth_order",
    "settle_aware",
    "implicit_mean",
    "temporal_local",
    "hybrid",
    "unspecified",
]

# The reference an estimator's bias is measured against. ``exact_tractable``
# means a tractable exact gradient exists for the fixture (backprop-shaped
# nets); ``smoothed_objective`` means the reference is a temperature-smoothed
# relaxation; ``unbiased_pathwise`` / ``unbiased_expected`` / ``finite_difference``
# are the three estimator families' own reference points; ``none`` means the
# rule has no gradient to be biased about.
type BiasReference = Literal[
    "none",
    "exact_tractable",
    "smoothed_objective",
    "unbiased_pathwise",
    "unbiased_expected",
    "finite_difference",
    "unspecified",
]


@dataclass(frozen=True, slots=True)
class AlgorithmIdentityCard:
    """Provenance record for one learning-mechanism primitive.

    Attributes:
        name: Primitive name as registered in the ontology.
        reference_equations: Link to paper/arXiv/equations the math follows.
        deviations_from_literature: Stated departures from the reference.
        objective_function: Objective optimized, if the primitive has one.
        pseudo_gradient_def: Exact definition of the pseudo-gradient signal.
        symmetry_requirements: Symmetry/reciprocity the primitive requires.
        approximation_parameters: Sampling/approximation knobs and their bias.
        validated_limits: Regimes where behavior is actually validated.
        estimator_kind: Where the rule sits in the gradient-estimator taxonomy.
        bias_reference: What its bias is measured against, or ``none``.
    """

    name: str
    reference_equations: str
    deviations_from_literature: tuple[str, ...] = field(default_factory=tuple)
    objective_function: str | None = None
    pseudo_gradient_def: str = ""
    symmetry_requirements: tuple[str, ...] = field(default_factory=tuple)
    approximation_parameters: tuple[str, ...] = field(default_factory=tuple)
    validated_limits: tuple[str, ...] = field(default_factory=tuple)
    estimator_kind: EstimatorKind = "unspecified"
    bias_reference: BiasReference = "unspecified"

    def to_markdown_row(self) -> str:
        """One ``|``-delimited table row for docs/README tables."""
        return (
            f"| {self.name} | {self.reference_equations} | "
            f"{'; '.join(self.deviations_from_literature) or '—'} | "
            f"{self.objective_function or '—'} | {self.pseudo_gradient_def} | "
            f"{'; '.join(self.symmetry_requirements) or '—'} |"
        )


IDENTITY_CARD_HEADER = (
    "| Name | Reference | Deviations | Objective | Pseudo-gradient | Symmetry |\n"
    "|---|---|---|---|---|---|\n"
)


def render_identity_card_table(
    cards: list[AlgorithmIdentityCard],
) -> str:
    """Render cards as a Markdown table for docs/README generation."""
    return IDENTITY_CARD_HEADER + "\n".join(c.to_markdown_row() for c in cards) + "\n"
