"""Primitive Registry — 77 PrimitiveSpec rows.

Single source of truth for all primitives. Replaces ~380 per-primitive files.
Generated from the existing spec.py files (TODO97 migration).
"""

from typing import Literal

from computronium.primitives.protocol import (
    _AXIS_REFERENCE_ENTRYPOINTS,
    PrimitiveSpec,
)

# Map from primitive id to ontology class
_ONTOLOGY_CLASSES = {
    # Credit (21)
    "primitive.credit_assignment.random_projections": "computronium.ontology.credit.RandomProjectionsCredit",
    "primitive.credit_assignment.target_inversion": "computronium.ontology.credit.TargetInversionCredit",
    "primitive.credit_assignment.pc_alm": "computronium.ontology.credit.PCALMCredit",
    "primitive.credit_assignment.thermodynamic_contrast": "computronium.ontology.credit.ThermodynamicContrastCredit",
    "primitive.credit_assignment.local_goodness": "computronium.ontology.credit.LocalGoodnessCredit",
    "primitive.credit_assignment.temporal_trace": "computronium.ontology.credit.TemporalTraceCredit",
    "primitive.credit_assignment.homeostatic": "computronium.ontology.credit.HomeostaticCredit",
    "primitive.credit_assignment.pepita": "computronium.ontology.credit.PepitaCredit",
    "primitive.credit_assignment.gradient": "computronium.ontology.credit.GradientCredit",
    "primitive.credit_assignment.local_contrastive": "computronium.ontology.credit.LocalContrastiveCredit",
    "primitive.credit_assignment.hybrid": "computronium.ontology.credit.HybridCredit",
    "primitive.credit_assignment.forward_tangent": "computronium.ontology.credit.ForwardTangentCredit",
    "primitive.credit_assignment.score_function": "computronium.ontology.credit.ScoreFunctionCredit",
    "primitive.credit_assignment.zeroth_order": "computronium.ontology.credit.ZerothOrderCredit",
    "primitive.credit_assignment.diffusion_estimator": "computronium.ontology.credit.DiffusionEstimatorCredit",
    "primitive.credit_assignment.settle_aware_estimator": "computronium.ontology.credit.SettleAwareEstimatorCredit",
    "primitive.credit_assignment.surrogate": "computronium.ontology.credit.SurrogateCredit",
    "primitive.credit_assignment.local_supervision": "computronium.ontology.credit.LocalSupervisionCredit",
    "primitive.credit_assignment.eligibility_prop": "computronium.ontology.credit.EligibilityPropCredit",
    "primitive.credit_assignment.unbiased_rtrl": "computronium.ontology.credit.UnbiasedOnlineRTRLCredit",
    "primitive.credit_assignment.rtrl_reference": "computronium.ontology.credit.RTRLReference",
    # Dynamics (8)
    "primitive.state_dynamics.instantaneous": "computronium.ontology.dynamics.InstantaneousDynamics",
    "primitive.state_dynamics.predictive_settling": "computronium.ontology.dynamics.PredictiveSettlingDynamics",
    "primitive.state_dynamics.energy_minimization": "computronium.ontology.dynamics.EnergyMinimizationDynamics",
    "primitive.state_dynamics.error_predictive_coding": "computronium.ontology.dynamics.ErrorPredictiveCodingDynamics",
    "primitive.state_dynamics.pc_alm": "computronium.ontology.dynamics.PCALMDynamics",
    "primitive.state_dynamics.diffusion": "computronium.ontology.dynamics.DiffusionDynamics",
    "primitive.state_dynamics.lazy": "computronium.ontology.dynamics.LazyStateDynamics",
    "primitive.state_dynamics.spike_integration": "computronium.ontology.dynamics.SpikeIntegrationDynamics",
    # Geometry (12)
    "primitive.geometry.feedforward": "computronium.ontology.geometry.FeedforwardGeometry",
    "primitive.geometry.conv": "computronium.ontology.geometry.ConvGeometry",
    "primitive.geometry.graph": "computronium.ontology.geometry.GraphGeometry",
    "primitive.geometry.recurrent": "computronium.ontology.geometry.RecurrentGeometry",
    "primitive.geometry.nca": "computronium.ontology.geometry.NcaGeometry",
    "primitive.geometry.tile": "computronium.ontology.geometry.TileGeometry",
    "primitive.geometry.tile_mesh": "computronium.ontology.geometry.TileGeometry",
    "primitive.geometry.ntm": "computronium.ontology.geometry.NtmGeometry",
    "primitive.geometry.attention": "computronium.ontology.geometry.AttentionGeometry",
    "primitive.geometry.spatial_lattice": "computronium.ontology.geometry.SpatialLattice3DGeometry",
    "primitive.geometry.routing": "computronium.ontology.geometry.RoutingGeometry",
    "primitive.geometry.causal_transformer": "computronium.ontology.geometry.TransformerGeometry",
    # Update (20)
    "primitive.parameter_update.adafactor": "computronium.ontology.update.FactoredSecondMomentUpdate",
    "primitive.parameter_update.adam": "computronium.ontology.update.AdamUpdate",
    "primitive.parameter_update.bayesian_online": "computronium.ontology.update.BayesianOnlineUpdate",
    "primitive.parameter_update.cascade_synapse": "computronium.ontology.update.CascadeSynapseUpdate",
    "primitive.parameter_update.elastic_consolidation": "computronium.ontology.update.ElasticConsolidationUpdate",
    "primitive.parameter_update.euclidean": "computronium.ontology.update.EuclideanUpdate",
    "primitive.parameter_update.lion": "computronium.ontology.update.LionUpdate",
    "primitive.parameter_update.local_adam": "computronium.ontology.update.LocalAdamUpdate",
    "primitive.parameter_update.mean_norm": "computronium.ontology.update.MeanNormUpdate",
    "primitive.parameter_update.muon": "computronium.ontology.update.RiemannianOrthogonalUpdate",
    "primitive.parameter_update.natural_gradient": "computronium.ontology.update.NaturalGradientUpdate",
    "primitive.parameter_update.ortho_adam": "computronium.ontology.update.OrthoAdamUpdate",
    "primitive.parameter_update.quantized_adam": "computronium.ontology.update.QuantizedStateUpdate",
    "primitive.parameter_update.riemannian_orthogonal": "computronium.ontology.update.RiemannianOrthogonalUpdate",
    "primitive.parameter_update.role_split": "computronium.ontology.update.RoleSplitUpdate",
    "primitive.parameter_update.schedule_free": "computronium.ontology.update.ScheduleFreeUpdate",
    "primitive.parameter_update.spectral_constrained": "computronium.ontology.update.SpectralConstrainedUpdate",
    "primitive.parameter_update.synaptic_intelligence": "computronium.ontology.update.SynapticIntelligenceUpdate",
    "primitive.parameter_update.lwf": "computronium.ontology.update.LwFUpdate",
    "primitive.parameter_update.replay": "computronium.ontology.update.ReplayUpdate",
    # Plasticity (8)
    "primitive.plasticity.null": "computronium.state.NullPlasticity",
    "primitive.plasticity.fast_weights": "computronium.core.plasticity.fast_weights.FastWeightPlasticity",
    "primitive.plasticity.routing": "computronium.core.plasticity.routing.RoutingPlasticity",
    "primitive.plasticity.closed_form_ridge": "computronium.core.plasticity.closed_form.ClosedFormRidgePlasticity",
    "primitive.plasticity.temporal_psi": "computronium.core.plasticity.temporal_psi.TemporalPsiPlasticity",
    "primitive.plasticity.conflict_adaptive": "computronium.core.plasticity.adaptive_psi.ConflictAdaptivePsiPlasticity",
    "primitive.plasticity.rule_state": "computronium.core.plasticity.rule_state.RuleStatePlasticity",
    "primitive.plasticity.substrate_coupled": "computronium.core.plasticity.substrate_coupled.SubstrateCoupledPlasticity",
    # Substrate (10)
    "primitive.substrate.digital": "computronium.ontology.substrate.DigitalSubstrate",
    "primitive.substrate.ternary": "computronium.ontology.substrate.TernarySubstrate",
    "primitive.substrate.analog": "computronium.ontology.substrate.AnalogSubstrate",
    "primitive.substrate.memristive": "computronium.ontology.substrate.MemristiveSubstrate",
    "primitive.substrate.photonic": "computronium.ontology.substrate.OpticalSubstrate",
    "primitive.substrate.quantum": "computronium.ontology.substrate.QuantumSubstrate",
    "primitive.substrate.sparse": "computronium.ontology.substrate.SparseSubstrate",
    "primitive.substrate.neuromorphic": "computronium.ontology.substrate.NeuromorphicSubstrate",
    "primitive.substrate.noisy": "computronium.ontology.substrate.NoisySubstrate",
    "primitive.substrate.complex": "computronium.ontology.substrate.ComplexSubstrate",
    "primitive.substrate.optical": "computronium.ontology.substrate.OpticalSubstrate",
}

# Map from primitive id to config factory
_CONFIG_FACTORIES = {
    # Credit (21)
    "primitive.credit_assignment.random_projections": "computronium.ontology.credit.CreditAssignmentConfig.random_projections",
    "primitive.credit_assignment.target_inversion": "computronium.ontology.credit.CreditAssignmentConfig.target_inversion",
    "primitive.credit_assignment.pc_alm": "computronium.ontology.credit.CreditAssignmentConfig.pc_alm",
    "primitive.credit_assignment.thermodynamic_contrast": "computronium.ontology.credit.CreditAssignmentConfig.thermodynamic_contrast",
    "primitive.credit_assignment.local_goodness": "computronium.ontology.credit.CreditAssignmentConfig.local_goodness",
    "primitive.credit_assignment.temporal_trace": "computronium.ontology.credit.CreditAssignmentConfig.temporal_trace",
    "primitive.credit_assignment.homeostatic": "computronium.ontology.credit.CreditAssignmentConfig.homeostatic",
    "primitive.credit_assignment.pepita": "computronium.ontology.credit.CreditAssignmentConfig.pepita",
    "primitive.credit_assignment.gradient": "computronium.ontology.credit.CreditAssignmentConfig.gradient",
    "primitive.credit_assignment.local_contrastive": "computronium.ontology.credit.CreditAssignmentConfig.local_contrastive",
    "primitive.credit_assignment.hybrid": "computronium.ontology.credit.CreditAssignmentConfig.hybrid",
    "primitive.credit_assignment.forward_tangent": "computronium.ontology.credit.CreditAssignmentConfig.forward_tangent",
    "primitive.credit_assignment.score_function": "computronium.ontology.credit.CreditAssignmentConfig.score_function",
    "primitive.credit_assignment.zeroth_order": "computronium.ontology.credit.CreditAssignmentConfig.zeroth_order",
    "primitive.credit_assignment.diffusion_estimator": "computronium.ontology.credit.CreditAssignmentConfig.diffusion_estimator",
    "primitive.credit_assignment.settle_aware_estimator": "computronium.ontology.credit.CreditAssignmentConfig.settle_aware_estimator",
    "primitive.credit_assignment.surrogate": "computronium.ontology.credit.CreditAssignmentConfig.surrogate",
    "primitive.credit_assignment.local_supervision": "computronium.ontology.credit.CreditAssignmentConfig.local_supervision",
    "primitive.credit_assignment.eligibility_prop": "computronium.ontology.credit.CreditAssignmentConfig.eligibility_prop",
    "primitive.credit_assignment.unbiased_rtrl": "computronium.ontology.credit.CreditAssignmentConfig.unbiased_rtrl",
    "primitive.credit_assignment.rtrl_reference": "computronium.ontology.credit.CreditAssignmentConfig.rtrl_reference",
    # Dynamics (8)
    "primitive.state_dynamics.instantaneous": "computronium.ontology.dynamics.StateDynamicsConfig.instantaneous",
    "primitive.state_dynamics.predictive_settling": "computronium.ontology.dynamics.StateDynamicsConfig.predictive_settling",
    "primitive.state_dynamics.energy_minimization": "computronium.ontology.dynamics.StateDynamicsConfig.energy_minimization",
    "primitive.state_dynamics.error_predictive_coding": "computronium.ontology.dynamics.StateDynamicsConfig.error_predictive_coding",
    "primitive.state_dynamics.pc_alm": "computronium.ontology.dynamics.StateDynamicsConfig.pc_alm",
    "primitive.state_dynamics.diffusion": "computronium.ontology.dynamics.StateDynamicsConfig.diffusion",
    "primitive.state_dynamics.lazy": "computronium.ontology.dynamics.StateDynamicsConfig.lazy",
    "primitive.state_dynamics.spike_integration": "computronium.ontology.dynamics.StateDynamicsConfig.spike_integration",
    # Geometry (12)
    "primitive.geometry.feedforward": "computronium.ontology.geometry.GeometryConfig.feedforward",
    "primitive.geometry.conv": "computronium.ontology.geometry.GeometryConfig.conv",
    "primitive.geometry.graph": "computronium.ontology.geometry.GeometryConfig.graph",
    "primitive.geometry.recurrent": "computronium.ontology.geometry.GeometryConfig.recurrent",
    "primitive.geometry.nca": "computronium.ontology.geometry.GeometryConfig.nca",
    "primitive.geometry.tile": "computronium.ontology.geometry.GeometryConfig.tile",
    "primitive.geometry.tile_mesh": "computronium.ontology.geometry.GeometryConfig.tile_mesh",
    "primitive.geometry.ntm": "computronium.ontology.geometry.GeometryConfig.ntm",
    "primitive.geometry.attention": "computronium.ontology.geometry.GeometryConfig.attention",
    "primitive.geometry.spatial_lattice": "computronium.ontology.geometry.GeometryConfig.spatial_lattice",
    "primitive.geometry.routing": "computronium.ontology.geometry.GeometryConfig.routing",
    "primitive.geometry.causal_transformer": "computronium.ontology.geometry.GeometryConfig.causal_transformer",
    # Update (20)
    "primitive.parameter_update.adafactor": "computronium.ontology.update.ParameterUpdateConfig.adafactor",
    "primitive.parameter_update.adam": "computronium.ontology.update.ParameterUpdateConfig.adam",
    "primitive.parameter_update.bayesian_online": "computronium.ontology.update.ParameterUpdateConfig.bayesian_online",
    "primitive.parameter_update.cascade_synapse": "computronium.ontology.update.ParameterUpdateConfig.cascade_synapse",
    "primitive.parameter_update.elastic_consolidation": "computronium.ontology.update.ParameterUpdateConfig.elastic_consolidation",
    "primitive.parameter_update.euclidean": "computronium.ontology.update.ParameterUpdateConfig.euclidean",
    "primitive.parameter_update.lion": "computronium.ontology.update.ParameterUpdateConfig.lion",
    "primitive.parameter_update.local_adam": "computronium.ontology.update.ParameterUpdateConfig.local_adam",
    "primitive.parameter_update.mean_norm": "computronium.ontology.update.ParameterUpdateConfig.mean_norm",
    "primitive.parameter_update.muon": "computronium.ontology.update.ParameterUpdateConfig.muon",
    "primitive.parameter_update.natural_gradient": "computronium.ontology.update.ParameterUpdateConfig.natural_gradient",
    "primitive.parameter_update.ortho_adam": "computronium.ontology.update.ParameterUpdateConfig.ortho_adam",
    "primitive.parameter_update.quantized_adam": "computronium.ontology.update.ParameterUpdateConfig.quantized_adam",
    "primitive.parameter_update.riemannian_orthogonal": "computronium.ontology.update.ParameterUpdateConfig.riemannian_orthogonal",
    "primitive.parameter_update.role_split": "computronium.ontology.update.ParameterUpdateConfig.role_split",
    "primitive.parameter_update.schedule_free": "computronium.ontology.update.ParameterUpdateConfig.schedule_free",
    "primitive.parameter_update.spectral_constrained": "computronium.ontology.update.ParameterUpdateConfig.spectral_constrained",
    "primitive.parameter_update.synaptic_intelligence": "computronium.ontology.update.ParameterUpdateConfig.synaptic_intelligence",
    "primitive.parameter_update.lwf": "computronium.ontology.update.ParameterUpdateConfig.lwf",
    "primitive.parameter_update.replay": "computronium.ontology.update.ParameterUpdateConfig.replay",
    # Plasticity (8)
    "primitive.plasticity.null": "computronium.state.PlasticityConfig.null",
    "primitive.plasticity.fast_weights": "computronium.state.PlasticityConfig.fast_weights",
    "primitive.plasticity.routing": "computronium.state.PlasticityConfig.routing",
    "primitive.plasticity.closed_form_ridge": "computronium.state.PlasticityConfig.closed_form_ridge",
    "primitive.plasticity.temporal_psi": "computronium.state.PlasticityConfig.temporal_psi",
    "primitive.plasticity.conflict_adaptive": "computronium.state.PlasticityConfig.conflict_adaptive",
    "primitive.plasticity.rule_state": "computronium.state.PlasticityConfig.rule_state",
    "primitive.plasticity.substrate_coupled": "computronium.state.PlasticityConfig.substrate_coupled",
    # Substrate (10)
    "primitive.substrate.digital": "computronium.ontology.substrate.SubstrateConfig.digital",
    "primitive.substrate.ternary": "computronium.ontology.substrate.SubstrateConfig.ternary",
    "primitive.substrate.analog": "computronium.ontology.substrate.SubstrateConfig.analog",
    "primitive.substrate.memristive": "computronium.ontology.substrate.SubstrateConfig.memristive",
    "primitive.substrate.photonic": "computronium.ontology.substrate.SubstrateConfig.optical",
    "primitive.substrate.quantum": "computronium.ontology.substrate.SubstrateConfig.quantum",
    "primitive.substrate.sparse": "computronium.ontology.substrate.SubstrateConfig.sparse",
    "primitive.substrate.neuromorphic": "computronium.ontology.substrate.SubstrateConfig.neuromorphic",
    "primitive.substrate.noisy": "computronium.ontology.substrate.SubstrateConfig.noisy",
    "primitive.substrate.complex": "computronium.ontology.substrate.SubstrateConfig.complex",
    "primitive.substrate.optical": "computronium.ontology.substrate.SubstrateConfig.optical",
}


_TASK_FAMILIES = {
    # Credit (21)
    "primitive.credit_assignment.random_projections": ("vision", "sequence", "tabular"),
    "primitive.credit_assignment.target_inversion": (
        "continual_energy_min",
        "continual",
        "vision",
    ),
    "primitive.credit_assignment.pc_alm": ("graph_energy_min", "graph", "vision"),
    "primitive.credit_assignment.thermodynamic_contrast": (
        "sequence_energy_min",
        "vision",
        "sequence",
    ),
    "primitive.credit_assignment.local_goodness": ("vision", "sequence", "tabular"),
    "primitive.credit_assignment.temporal_trace": ("sequence", "vision"),
    "primitive.credit_assignment.homeostatic": (
        "vision",
        "sequence",
        "tabular",
        "continual",
    ),
    "primitive.credit_assignment.pepita": ("vision",),
    "primitive.credit_assignment.gradient": (
        "vision",
        "sequence",
        "tabular",
        "continual",
        "graph",
        "rl",
        "scientific",
        "lm",
        "neuromorphic",
    ),
    "primitive.credit_assignment.local_contrastive": ("vision",),
    "primitive.credit_assignment.hybrid": ("vision", "sequence"),
    "primitive.credit_assignment.forward_tangent": ("vision", "sequence"),
    "primitive.credit_assignment.score_function": ("vision", "sequence", "tabular"),
    "primitive.credit_assignment.zeroth_order": ("vision", "sequence", "tabular"),
    "primitive.credit_assignment.settle_aware_estimator": ("vision", "sequence"),
    "primitive.credit_assignment.diffusion_estimator": ("vision",),
    "primitive.credit_assignment.surrogate": ("vision", "sequence", "tabular"),
    "primitive.credit_assignment.local_supervision": ("vision", "sequence"),
    "primitive.credit_assignment.eligibility_prop": ("sequence", "rl"),
    "primitive.credit_assignment.unbiased_rtrl": ("sequence", "rl"),
    "primitive.credit_assignment.rtrl_reference": ("sequence", "rl"),
    # Dynamics (8)
    "primitive.state_dynamics.instantaneous": (
        "continual",
        "vision",
        "sequence",
        "tabular",
        "graph",
        "rl",
        "scientific",
        "lm",
    ),
    "primitive.state_dynamics.predictive_settling": ("vision", "sequence", "tabular"),
    "primitive.state_dynamics.energy_minimization": (
        "vision",
        "sequence",
        "tabular",
        "neuromorphic",
    ),
    "primitive.state_dynamics.error_predictive_coding": ("vision",),
    "primitive.state_dynamics.pc_alm": ("vision",),
    "primitive.state_dynamics.diffusion": ("vision", "sequence"),
    "primitive.state_dynamics.lazy": ("vision", "sequence", "tabular"),
    "primitive.state_dynamics.spike_integration": ("sequence", "rl", "neuromorphic"),
    # Geometry (12)
    "primitive.geometry.feedforward": (
        "continual",
        "vision",
        "sequence",
        "tabular",
        "graph",
        "rl",
        "scientific",
        "lm",
        "neuromorphic",
    ),
    "primitive.geometry.conv": ("vision",),
    "primitive.geometry.graph": ("graph",),
    "primitive.geometry.recurrent": ("sequence", "rl"),
    "primitive.geometry.nca": ("vision", "continual"),
    "primitive.geometry.tile": ("vision", "sequence", "tabular"),
    "primitive.geometry.tile_mesh": ("vision", "sequence", "tabular"),
    "primitive.geometry.ntm": ("sequence", "rl"),
    "primitive.geometry.attention": ("sequence", "vision", "rl"),
    "primitive.geometry.spatial_lattice": ("vision", "rl"),
    "primitive.geometry.routing": ("vision", "sequence", "tabular"),
    "primitive.geometry.causal_transformer": ("sequence", "rl", "lm"),
    # Update (20)
    "primitive.parameter_update.adafactor": (
        "vision",
        "sequence",
        "tabular",
        "continual",
    ),
    "primitive.parameter_update.adam": (
        "continual",
        "vision",
        "sequence",
        "tabular",
        "graph",
        "rl",
    ),
    "primitive.parameter_update.bayesian_online": ("sequence", "rl"),
    "primitive.parameter_update.cascade_synapse": ("sequence", "rl", "continual"),
    "primitive.parameter_update.elastic_consolidation": ("continual",),
    "primitive.parameter_update.euclidean": (
        "continual",
        "vision",
        "sequence",
        "tabular",
        "graph",
        "rl",
        "scientific",
        "lm",
        "neuromorphic",
    ),
    "primitive.parameter_update.lion": ("vision", "sequence", "tabular", "continual"),
    "primitive.parameter_update.local_adam": (
        "vision",
        "sequence",
        "tabular",
        "continual",
    ),
    "primitive.parameter_update.mean_norm": (
        "vision",
        "sequence",
        "tabular",
        "continual",
    ),
    "primitive.parameter_update.muon": ("vision", "sequence", "tabular", "continual"),
    "primitive.parameter_update.natural_gradient": (
        "vision",
        "sequence",
        "tabular",
        "continual",
    ),
    "primitive.parameter_update.ortho_adam": (
        "vision",
        "sequence",
        "tabular",
        "continual",
    ),
    "primitive.parameter_update.quantized_adam": ("neuromorphic", "vision", "sequence"),
    "primitive.parameter_update.riemannian_orthogonal": (
        "vision",
        "sequence",
        "tabular",
        "continual",
    ),
    "primitive.parameter_update.role_split": ("continual", "vision", "sequence"),
    "primitive.parameter_update.schedule_free": (
        "vision",
        "sequence",
        "tabular",
        "continual",
    ),
    "primitive.parameter_update.spectral_constrained": (
        "vision",
        "sequence",
        "tabular",
        "continual",
    ),
    "primitive.parameter_update.synaptic_intelligence": ("continual",),
    "primitive.parameter_update.lwf": ("continual",),
    "primitive.parameter_update.replay": ("continual",),
    # Plasticity (8)
    "primitive.plasticity.null": (
        "continual",
        "vision",
        "sequence",
        "tabular",
        "graph",
        "rl",
        "scientific",
        "lm",
        "neuromorphic",
    ),
    "primitive.plasticity.fast_weights": ("sequence", "rl", "continual"),
    "primitive.plasticity.routing": ("vision", "sequence", "tabular"),
    "primitive.plasticity.closed_form_ridge": ("vision", "sequence", "tabular"),
    "primitive.plasticity.temporal_psi": ("vision", "sequence", "rl", "tabular"),
    "primitive.plasticity.conflict_adaptive": ("continual",),
    "primitive.plasticity.rule_state": ("continual", "sequence", "rl"),
    "primitive.plasticity.substrate_coupled": ("neuromorphic", "analog"),
    # Substrate (10)
    "primitive.substrate.digital": (
        "continual",
        "vision",
        "sequence",
        "tabular",
        "graph",
        "rl",
        "scientific",
        "lm",
    ),
    "primitive.substrate.ternary": ("vision", "sequence", "tabular", "neuromorphic"),
    "primitive.substrate.analog": ("neuromorphic", "analog"),
    "primitive.substrate.memristive": ("neuromorphic", "analog"),
    "primitive.substrate.photonic": ("photonic", "analog"),
    "primitive.substrate.quantum": ("quantum",),
    "primitive.substrate.sparse": ("vision", "sequence", "tabular"),
    "primitive.substrate.neuromorphic": ("neuromorphic", "sequence", "rl"),
    "primitive.substrate.noisy": (
        "vision",
        "sequence",
        "tabular",
        "continual",
        "graph",
        "rl",
    ),
    "primitive.substrate.complex": ("quantum", "analog"),
    "primitive.substrate.optical": ("photonic", "analog"),
}

# Map from primitive id to invariants
_INVARIANTS = {
    # Credit (21)
    "primitive.credit_assignment.random_projections": (
        "feedback matrices are fixed (not learned)",
        "feedback matrices are not transposes of forward weights",
        "deterministic under fixed seed",
    ),
    "primitive.credit_assignment.target_inversion": (
        "deterministic under fixed seed",
        "state remains finite",
        "target propagation preserves layer structure",
    ),
    "primitive.credit_assignment.pc_alm": (
        "free and nudged phases settle to fixed points",
        "pseudo-gradient matches energy gradient",
        "deterministic under fixed seed",
    ),
    "primitive.credit_assignment.thermodynamic_contrast": (
        "deterministic under fixed seed",
        "state remains finite",
        "contrastive loss decreases",
    ),
    "primitive.credit_assignment.local_goodness": (
        "layerwise loss decreases monotonically",
        "deterministic under fixed seed",
        "no backward weight transport",
    ),
    "primitive.credit_assignment.temporal_trace": (
        "trace accumulates eligibility over time",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.homeostatic": (
        "error_blind=True — no label channel read",
        "activity regularization maintains homeostasis",
        "deterministic under fixed seed",
    ),
    "primitive.credit_assignment.pepita": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.gradient": (
        "exact backprop gradient",
        "deterministic under fixed seed",
    ),
    "primitive.credit_assignment.local_contrastive": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.hybrid": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.forward_tangent": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.score_function": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.zeroth_order": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.settle_aware_estimator": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.diffusion_estimator": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.surrogate": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.local_supervision": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.eligibility_prop": (
        "trace accumulates eligibility over time",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.unbiased_rtrl": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.credit_assignment.rtrl_reference": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    # Dynamics (8)
    "primitive.state_dynamics.instantaneous": (
        "deterministic under fixed seed",
        "state remains finite",
        "no settling iterations required",
    ),
    "primitive.state_dynamics.predictive_settling": (
        "energy non-increase per step",
        "settle convergence within max_steps",
        "deterministic under fixed seed",
    ),
    "primitive.state_dynamics.energy_minimization": (
        "energy non-increase per step",
        "settle convergence within max_steps",
        "deterministic under fixed seed",
    ),
    "primitive.state_dynamics.error_predictive_coding": (
        "settling residual decreases or remains bounded",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.state_dynamics.pc_alm": (
        "free and nudged phases settle to fixed points",
        "pseudo-gradient matches energy gradient",
        "deterministic under fixed seed",
    ),
    "primitive.state_dynamics.diffusion": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.state_dynamics.lazy": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.state_dynamics.spike_integration": (
        "deterministic under fixed seed",
        "state remains finite",
    ),
    # Geometry (13)
    "primitive.geometry.feedforward": (
        "output shape matches (batch, output_dim)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    "primitive.geometry.conv": (
        "output shape matches (batch, channels, H, W)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    "primitive.geometry.graph": (
        "output shape matches (num_nodes, output_dim)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    "primitive.geometry.recurrent": (
        "output shape matches (batch, seq_len, hidden_dim)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    "primitive.geometry.nca": (
        "output shape matches (batch, channels, H, W)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    "primitive.geometry.tile": (
        "output shape matches (batch, output_dim)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    "primitive.geometry.tile_mesh": (
        "output shape matches (batch, output_dim)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    "primitive.geometry.ntm": (
        "output shape matches (batch, seq_len, output_dim)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    "primitive.geometry.attention": (
        "output shape matches (batch, seq_len, d_model)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    "primitive.geometry.spatial_lattice": (
        "output shape matches (batch, channels, H, W)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    "primitive.geometry.routing": (
        "output shape matches (batch, output_dim)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    "primitive.geometry.causal_transformer": (
        "output shape matches (batch, seq_len, d_model)",
        "deterministic under fixed seed",
        "activations remain finite",
    ),
    # Update (20)
    "primitive.parameter_update.adafactor": (
        "factored second moment estimation",
        "deterministic under fixed seed",
        "memory efficient",
    ),
    "primitive.parameter_update.adam": (
        "adaptive moment estimation",
        "deterministic under fixed seed",
        "bias correction applied",
    ),
    "primitive.parameter_update.bayesian_online": (
        "bayesian posterior update",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.cascade_synapse": (
        "cascade of plastic synapses",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.elastic_consolidation": (
        "EWC regularization",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.euclidean": (
        "weight update is -lr * gradient",
        "deterministic under fixed seed",
    ),
    "primitive.parameter_update.lion": (
        "sign-based momentum update",
        "deterministic under fixed seed",
        "memory efficient",
    ),
    "primitive.parameter_update.local_adam": (
        "per-parameter adaptive learning rates",
        "deterministic under fixed seed",
        "no cross-parameter coupling",
    ),
    "primitive.parameter_update.mean_norm": (
        "mean-normalized gradient update",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.muon": (
        "orthogonal update preserves spectral norm",
        "deterministic under fixed seed",
        "matrix parameters only",
    ),
    "primitive.parameter_update.natural_gradient": (
        "fisher information preconditioning",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.ortho_adam": (
        "orthogonalized adam update",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.quantized_adam": (
        "quantized state updates",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.riemannian_orthogonal": (
        "riemannian orthogonal update",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.role_split": (
        "role-separated parameter updates",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.schedule_free": (
        "schedule-free adaptive learning",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.spectral_constrained": (
        "spectral norm constrained update",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.synaptic_intelligence": (
        "synaptic importance weighting",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.lwf": (
        "previous-model distillation loss",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.parameter_update.replay": (
        "replay buffer sampling",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    # Plasticity (8)
    "primitive.plasticity.null": (
        "returns zero parameter updates",
        "deterministic under fixed seed",
    ),
    "primitive.plasticity.fast_weights": (
        "hebbian outer product updates",
        "deterministic under fixed seed",
        "short-term memory",
    ),
    "primitive.plasticity.routing": (
        "routing weight updates",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.plasticity.closed_form_ridge": (
        "closed-form ridge regression",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.plasticity.temporal_psi": (
        "temporal psi updates",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.plasticity.conflict_adaptive": (
        "conflict-adaptive psi updates",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.plasticity.rule_state": (
        "rule-state dependent updates",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.plasticity.substrate_coupled": (
        "substrate-coupled plasticity",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    # Substrate (10)
    "primitive.substrate.digital": (
        "passes through without modification",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.substrate.ternary": (
        "ternary quantization {-1, 0, 1}",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.substrate.analog": (
        "analog noise and drift",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.substrate.memristive": (
        "memristive conductance dynamics",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.substrate.photonic": (
        "photonic interference and loss",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.substrate.quantum": (
        "quantum amplitude evolution",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.substrate.sparse": (
        "sparse connectivity pattern",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.substrate.neuromorphic": (
        "event-driven spike dynamics",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.substrate.noisy": (
        "additive gaussian noise",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.substrate.complex": (
        "complex-valued dynamics",
        "deterministic under fixed seed",
        "state remains finite",
    ),
    "primitive.substrate.optical": (
        "optical interference and loss",
        "deterministic under fixed seed",
        "state remains finite",
    ),
}

# Map from primitive id to summary
_SUMMARIES = {
    # Credit (21)
    "primitive.credit_assignment.random_projections": "Fixed random feedback matrix credit assignment (Feedback Alignment).",
    "primitive.credit_assignment.target_inversion": "Target Propagation with transpose feedback for local target propagation.",
    "primitive.credit_assignment.pc_alm": "Predictive Coding with local targets and Almeida-Pineda mean-field.",
    "primitive.credit_assignment.thermodynamic_contrast": "Contrastive free energy minimization via symmetric perturbation.",
    "primitive.credit_assignment.local_goodness": "Layerwise greedy learning with local goodness targets.",
    "primitive.credit_assignment.temporal_trace": "STDP-style eligibility trace credit assignment.",
    "primitive.credit_assignment.homeostatic": "Error-blind homeostatic regulation of neural activity.",
    "primitive.credit_assignment.pepita": "PEPITA credit assignment with learned feedback.",
    "primitive.credit_assignment.gradient": "Exact backpropagation gradient credit assignment.",
    "primitive.credit_assignment.local_contrastive": "Local contrastive credit assignment.",
    "primitive.credit_assignment.hybrid": "Hybrid lockstep trunk with exact head credit assignment.",
    "primitive.credit_assignment.forward_tangent": "Forward-mode tangent credit assignment.",
    "primitive.credit_assignment.score_function": "Score function (REINFORCE-style) credit assignment.",
    "primitive.credit_assignment.zeroth_order": "Zeroth-order (finite-difference) credit assignment.",
    "primitive.credit_assignment.settle_aware_estimator": "Settle-aware forward-mode estimator at the settled output.",
    "primitive.credit_assignment.diffusion_estimator": "Implicit stationary-mean estimator for a diffusion settle.",
    "primitive.credit_assignment.surrogate": "Surrogate gradient credit assignment.",
    "primitive.credit_assignment.local_supervision": "Local supervision with auxiliary targets.",
    "primitive.credit_assignment.eligibility_prop": "Eligibility propagation credit assignment.",
    "primitive.credit_assignment.unbiased_rtrl": "Unbiased online RTRL credit assignment.",
    "primitive.credit_assignment.rtrl_reference": "RTRL reference implementation.",
    # Dynamics (8)
    "primitive.state_dynamics.instantaneous": "Single-pass feedforward dynamics for Backprop and Forward-Forward algorithms.",
    "primitive.state_dynamics.predictive_settling": "Predictive coding settling with separate error and value units.",
    "primitive.state_dynamics.energy_minimization": "Energy-based settling via gradient descent on free energy.",
    "primitive.state_dynamics.error_predictive_coding": "Error-parameterized predictive coding: reverse-mode AD carries loss gradient to every error.",
    "primitive.state_dynamics.pc_alm": "PC-ALM dynamics with Almeida-Pineda mean-field.",
    "primitive.state_dynamics.diffusion": "Diffusion-based state dynamics.",
    "primitive.state_dynamics.lazy": "Lazy state dynamics with minimal computation.",
    "primitive.state_dynamics.spike_integration": "Spike integration dynamics for neuromorphic substrates.",
    # Geometry (13)
    "primitive.geometry.feedforward": "Standard feedforward DAG topology (MLP/CNN) with configurable depth and width.",
    "primitive.geometry.conv": "Convolutional geometry with spatial weight sharing.",
    "primitive.geometry.graph": "Graph geometry with message passing over edge_index.",
    "primitive.geometry.recurrent": "Recurrent geometry with sequential state.",
    "primitive.geometry.nca": "Neural Cellular Automata geometry.",
    "primitive.geometry.tile": "Tile-based geometry with local connectivity.",
    "primitive.geometry.tile_mesh": "Tile mesh geometry with block structure.",
    "primitive.geometry.ntm": "Neural Turing Machine geometry with external memory.",
    "primitive.geometry.attention": "Attention-based geometry.",
    "primitive.geometry.spatial_lattice": "3D spatial lattice geometry.",
    "primitive.geometry.routing": "Routing geometry with dynamic connectivity.",
    "primitive.geometry.causal_transformer": "Causal transformer geometry.",
    # Update (20)
    "primitive.parameter_update.adafactor": "Adafactor optimizer with factored second moments.",
    "primitive.parameter_update.adam": "Adaptive moment estimation optimizer.",
    "primitive.parameter_update.bayesian_online": "Bayesian online parameter update.",
    "primitive.parameter_update.cascade_synapse": "Cascade synapse plasticity update.",
    "primitive.parameter_update.elastic_consolidation": "Elastic weight consolidation update.",
    "primitive.parameter_update.euclidean": "Euclidean (SGD) parameter update.",
    "primitive.parameter_update.lion": "Lion optimizer with sign-based momentum.",
    "primitive.parameter_update.local_adam": "Local Adam with per-parameter adaptation.",
    "primitive.parameter_update.mean_norm": "Mean-norm normalized gradient update.",
    "primitive.parameter_update.muon": "Muon (Riemannian Orthogonal Update) for matrix parameters.",
    "primitive.parameter_update.natural_gradient": "Natural gradient update with Fisher information.",
    "primitive.parameter_update.ortho_adam": "OrthoAdam orthogonalized update.",
    "primitive.parameter_update.quantized_adam": "Quantized Adam state update.",
    "primitive.parameter_update.riemannian_orthogonal": "Riemannian orthogonal update.",
    "primitive.parameter_update.role_split": "Role-split parameter update.",
    "primitive.parameter_update.schedule_free": "Schedule-free adaptive learning rate.",
    "primitive.parameter_update.spectral_constrained": "Spectral norm constrained update.",
    "primitive.parameter_update.synaptic_intelligence": "Synaptic intelligence update.",
    "primitive.parameter_update.lwf": "Learning without Forgetting distillation update.",
    "primitive.parameter_update.replay": "Experience replay update.",
    # Plasticity (8)
    "primitive.plasticity.null": "Null plasticity — no parameter updates (ablation baseline).",
    "primitive.plasticity.fast_weights": "Fast weights plasticity with outer-product Hebbian updates.",
    "primitive.plasticity.routing": "Routing plasticity with dynamic connectivity.",
    "primitive.plasticity.closed_form_ridge": "Closed-form ridge regression plasticity.",
    "primitive.plasticity.temporal_psi": "Temporal ψ plasticity with eligibility traces.",
    "primitive.plasticity.conflict_adaptive": "Conflict-adaptive ψ plasticity.",
    "primitive.plasticity.rule_state": "Rule-state dependent plasticity.",
    "primitive.plasticity.substrate_coupled": "Substrate-coupled plasticity for neuromorphic/analog.",
    # Substrate (10)
    "primitive.substrate.digital": "Standard digital substrate (float32, no constraints).",
    "primitive.substrate.ternary": "Ternary substrate with {-1, 0, 1} weights.",
    "primitive.substrate.analog": "Analog substrate with continuous-valued dynamics.",
    "primitive.substrate.memristive": "Memristive substrate with conductance dynamics.",
    "primitive.substrate.photonic": "Photonic substrate with optical interference.",
    "primitive.substrate.quantum": "Quantum substrate with amplitude evolution.",
    "primitive.substrate.sparse": "Sparse substrate with structured connectivity.",
    "primitive.substrate.neuromorphic": "Neuromorphic substrate with event-driven spikes.",
    "primitive.substrate.noisy": "Noisy substrate with additive Gaussian noise.",
    "primitive.substrate.complex": "Complex-valued substrate.",
    "primitive.substrate.optical": "Optical substrate with photonic interference.",
}

# Map from primitive id to capability_card
_CAPABILITY_CARDS = {
    # Credit (21)
    "primitive.credit_assignment.random_projections": "Feedback alignment with fixed random matrices; works without weight transport; biologically plausible",
    "primitive.credit_assignment.target_inversion": "Target propagation via inverse mapping; layerwise targets; no backprop",
    "primitive.credit_assignment.pc_alm": "Predictive coding with Almeida-Pineda; separates inference from learning",
    "primitive.credit_assignment.thermodynamic_contrast": "Contrastive learning via symmetric perturbation; equilibrium propagation family",
    "primitive.credit_assignment.local_goodness": "Layerwise greedy learning; each layer optimizes local goodness",
    "primitive.credit_assignment.temporal_trace": "Eligibility traces for temporal credit assignment; STDP-inspired",
    "primitive.credit_assignment.homeostatic": "Error-blind homeostasis; maintains activity without label access",
    "primitive.credit_assignment.pepita": "PEPITA learned feedback; transport-free reconstruction",
    "primitive.credit_assignment.gradient": "Exact backprop; upper bound for all local credits",
    "primitive.credit_assignment.local_contrastive": "Local contrastive targets; no backward weight transport",
    "primitive.credit_assignment.hybrid": "Hybrid trunk + exact head; partial weight transport",
    "primitive.credit_assignment.forward_tangent": "Forward-mode autograd; no backward pass",
    "primitive.credit_assignment.score_function": "Score function estimator; works on discrete outputs",
    "primitive.credit_assignment.zeroth_order": "Finite-difference gradients; no autograd needed",
    "primitive.credit_assignment.settle_aware_estimator": "Settled-output gradient; O(1) memory in the settle horizon",
    "primitive.credit_assignment.diffusion_estimator": "Implicit stationary mean; temperature-independent",
    "primitive.credit_assignment.surrogate": "Surrogate gradients for non-differentiable ops",
    "primitive.credit_assignment.local_supervision": "Auxiliary layer targets; local learning signals",
    "primitive.credit_assignment.eligibility_prop": "Eligibility traces; temporal credit assignment",
    "primitive.credit_assignment.unbiased_rtrl": "Unbiased RTRL; exact online gradient",
    "primitive.credit_assignment.rtrl_reference": "RTRL reference; full Jacobian computation",
    # Dynamics (8)
    "primitive.state_dynamics.instantaneous": "Single-pass feedforward; compatible with gradient and local credits; baseline for settling dynamics",
    "primitive.state_dynamics.predictive_settling": "Predictive coding dynamics; separate error and value units; free/nudged phases",
    "primitive.state_dynamics.energy_minimization": "Energy-based settling; gradient descent on free energy; convergent",
    "primitive.state_dynamics.error_predictive_coding": "Error predictive coding; reverse-mode AD to every error unit",
    "primitive.state_dynamics.pc_alm": "PC-ALM dynamics; Almeida-Pineda mean-field; local targets",
    "primitive.state_dynamics.diffusion": "Diffusion dynamics; continuous-time state evolution",
    "primitive.state_dynamics.lazy": "Lazy dynamics; minimal computation per step",
    "primitive.state_dynamics.spike_integration": "Spike integration; neuromorphic temporal dynamics",
    # Geometry (13)
    "primitive.geometry.feedforward": "Standard feedforward DAG; compatible with all credits/dynamics/updates; depth/width configurable",
    "primitive.geometry.conv": "Convolutional spatial weight sharing; translation equivariant; standard CNN topology",
    "primitive.geometry.graph": "Graph message passing; node/edge features; compatible with graph tasks",
    "primitive.geometry.recurrent": "Recurrent sequential processing; hidden state carry",
    "primitive.geometry.nca": "Neural cellular automata; local update rules; spatial patterns",
    "primitive.geometry.tile": "Tile-based local connectivity; scalable to large widths",
    "primitive.geometry.tile_mesh": "Tile mesh block structure; hierarchical locality",
    "primitive.geometry.ntm": "Neural Turing Machine; external memory; algorithmic tasks",
    "primitive.geometry.attention": "Attention-based routing; dynamic connectivity",
    "primitive.geometry.spatial_lattice": "3D spatial lattice; volumetric processing",
    "primitive.geometry.routing": "Dynamic routing; mixture of experts style",
    "primitive.geometry.causal_transformer": "Causal transformer; autoregressive generation",
    # Update (20)
    "primitive.parameter_update.adafactor": "Memory-efficient factored second moments; transformer training",
    "primitive.parameter_update.adam": "Adaptive per-parameter learning rates; de facto default for deep learning",
    "primitive.parameter_update.bayesian_online": "Bayesian posterior updates; uncertainty quantification",
    "primitive.parameter_update.cascade_synapse": "Multi-timescale plasticity; synaptic cascades",
    "primitive.parameter_update.elastic_consolidation": "EWC regularization; catastrophic forgetting mitigation",
    "primitive.parameter_update.euclidean": "SGD with momentum; standard baseline optimizer",
    "primitive.parameter_update.lion": "Sign-based momentum; memory efficient; transformer-friendly",
    "primitive.parameter_update.local_adam": "Per-parameter Adam; no cross-layer coupling",
    "primitive.parameter_update.mean_norm": "Mean-normalized gradients; scale invariance",
    "primitive.parameter_update.muon": "Riemannian orthogonal update; preserves spectral properties of matrices",
    "primitive.parameter_update.natural_gradient": "Fisher-preconditioned; invariance to reparameterization",
    "primitive.parameter_update.ortho_adam": "Orthogonalized Adam; stable matrix updates",
    "primitive.parameter_update.quantized_adam": "Quantized optimizer states; memory efficient",
    "primitive.parameter_update.riemannian_orthogonal": "Riemannian optimization on Stiefel manifold",
    "primitive.parameter_update.role_split": "Role-separated updates; forward/backward weight separation",
    "primitive.parameter_update.schedule_free": "Schedule-free learning rates; no LR schedule needed",
    "primitive.parameter_update.spectral_constrained": "Spectral norm constraint; stability guarantee",
    "primitive.parameter_update.synaptic_intelligence": "Synaptic importance; online importance weighting",
    "primitive.parameter_update.lwf": "Previous-model distillation; protects old classes",
    "primitive.parameter_update.replay": "Saved samples; interleaved across sub-tasks",
    # Plasticity (8)
    "primitive.plasticity.null": "Ablation baseline; zero updates; measures credit contribution in isolation",
    "primitive.plasticity.fast_weights": "Hebbian outer-product updates; short-term memory; compatible with sequence tasks",
    "primitive.plasticity.routing": "Routing weight plasticity; dynamic connectivity",
    "primitive.plasticity.closed_form_ridge": "Closed-form ridge regression; exact solution per step",
    "primitive.plasticity.temporal_psi": "Temporal ψ updates; eligibility traces for plasticity",
    "primitive.plasticity.conflict_adaptive": "Conflict-adaptive ψ; handles interference",
    "primitive.plasticity.rule_state": "Rule-state dependent; meta-plasticity",
    "primitive.plasticity.substrate_coupled": "Substrate-coupled; neuromorphic/analog native plasticity",
    # Substrate (10)
    "primitive.substrate.digital": "Standard float32 digital compute; no quantization; reference baseline",
    "primitive.substrate.ternary": "Ternary weights {-1,0,1}; 2-bit quantization; efficient inference",
    "primitive.substrate.analog": "Analog continuous dynamics; noise and drift modeled",
    "primitive.substrate.memristive": "Memristive conductance; non-volatile; device physics",
    "primitive.substrate.photonic": "Photonic interference; optical compute; speed/energy",
    "primitive.substrate.quantum": "Quantum amplitudes; superposition; exponential state space",
    "primitive.substrate.sparse": "Sparse connectivity; structured pruning; efficient compute",
    "primitive.substrate.neuromorphic": "Event-driven spikes; asynchronous; low power",
    "primitive.substrate.noisy": "Gaussian noise injection; robustness training; regularization",
    "primitive.substrate.complex": "Complex-valued; phase/amplitude; wave-like dynamics",
    "primitive.substrate.optical": "Optical interference; photonic; speed of light compute",
}


#: The ten primitive kernel rungs, each a wrapper over an acceleration module.
#:
#: A primitive with no rung is reference-only: the acceleration layer has no
#: maths for it, which is a complete answer and not a defect (TODO97 §7).
#: The rung table is derived from the kernels module itself — its public
#: functions are the rungs — never transcribed here.


def _kernel_entrypoint(primitive_id: str) -> str | None:
    """The kernel rung ``primitive_id`` has, derived from ``primitives.kernels``."""
    from computronium.primitives import kernels

    name = primitive_id.split(".")[-1]
    if not hasattr(kernels, name):
        return None
    return f"computronium.primitives.kernels.{name}"


#: Reasons why a primitive has kernel_status="absent". Documented per TODO98 P5.
_KERNEL_STATUS_REASONS: dict[str, str] = {
    # Credit (9 absent)
    "primitive.credit_assignment.eligibility_prop": "No acceleration maths in layer; requires online trace accumulation",
    "primitive.credit_assignment.forward_tangent": "No acceleration maths in layer; JVP-based estimator not implemented",
    "primitive.credit_assignment.homeostatic": "Error-blind credit; no label channel; reference is O(1) parameter update",
    "primitive.credit_assignment.hybrid": "Composite of gradient + local; no dedicated fused kernel",
    "primitive.credit_assignment.local_contrastive": "No acceleration maths in layer; requires free/nudged pair",
    "primitive.credit_assignment.local_supervision": "No acceleration maths in layer; aux head scales vary by architecture",
    "primitive.credit_assignment.pc_alm": "ALM algorithm kernel not separated from pc_kernels; merged in pcalm algorithm",
    "primitive.credit_assignment.rtrl_reference": "RTRL is O(N^3); reference implementation is the algorithm",
    "primitive.credit_assignment.score_function": "No acceleration maths in layer; ES estimator samples vary at runtime",
    "primitive.credit_assignment.surrogate": "Requires routing geometry; no kernel for non-routing compositions",
    "primitive.credit_assignment.unbiased_rtrl": "No acceleration maths in layer; UORO estimator not implemented",
    "primitive.credit_assignment.zeroth_order": "No acceleration maths in layer; FD step size varies; reference is O(1)",
    "primitive.credit_assignment.settle_aware_estimator": "No acceleration maths in layer; JVP-based settle-aware estimator not implemented",
    "primitive.credit_assignment.diffusion_estimator": "No acceleration maths in layer; implicit stationary-mean solve is O(n^3)",
    # Dynamics (7 absent)
    "primitive.state_dynamics.diffusion": "No acceleration maths in layer; continuous-time settle not implemented",
    "primitive.state_dynamics.error_predictive_coding": "No acceleration maths in layer; predictive coding settle not implemented",
    "primitive.state_dynamics.instantaneous": "No kernel needed; identity transition is O(1) tensor copy",
    "primitive.state_dynamics.lazy": "No acceleration maths in layer; deferred settle is control flow, not math",
    "primitive.state_dynamics.pc_alm": "ALM dynamics merged in pcalm algorithm kernel",
    "primitive.state_dynamics.predictive_settling": "No acceleration maths in layer; predictive settling not implemented",
    "primitive.state_dynamics.spike_integration": "SNN integration in snn_kernels but not exposed as primitive kernel",
    # Geometry (13 absent)
    "primitive.geometry.attention": "Attention geometry; fused kernel requires flash-attn dependency",
    "primitive.geometry.causal_transformer": "Causal transformer geometry; fused kernel requires flash-attn dependency",
    "primitive.geometry.conv": "Conv geometry; convolution is backend-native (cuDNN/oneDNN), not custom kernel",
    "primitive.geometry.feedforward": "Feedforward geometry; linear stack is backend-native, not custom kernel",
    "primitive.geometry.graph": "Graph geometry; message passing requires PyG backend, not custom kernel",
    "primitive.geometry.nca": "NCA geometry; cellular automaton step is control flow, not math kernel",
    "primitive.geometry.ntm": "NTM geometry; memory addressing is control flow, not math kernel",
    "primitive.geometry.recurrent": "Recurrent geometry; RNN step is backend-native (cuDNN), not custom kernel",
    "primitive.geometry.routing": "Routing geometry; capsule routing is iterative control flow, not math kernel",
    "primitive.geometry.spatial_lattice": "Spatial lattice geometry; neighbor reduction is backend-native, not custom kernel",
    "primitive.geometry.tile": "Tile geometry; merged into tile_mesh kernel",
    # Plasticity (7 absent)
    "primitive.plasticity.closed_form_ridge": "Closed-form ridge regression; solver is backend-native (LAPACK), not custom kernel",
    "primitive.plasticity.conflict_adaptive": "No acceleration maths in layer; conflict detection is control flow",
    "primitive.plasticity.fast_weights": "Fast weights plasticity; merged in fast_weight algorithm kernel",
    "primitive.plasticity.null": "Null plasticity; no-op kernel not meaningful",
    "primitive.plasticity.routing": "Routing plasticity; merged in routing algorithm kernel",
    "primitive.plasticity.rule_state": "Rule-state plasticity; no acceleration maths in layer",
    "primitive.plasticity.substrate_coupled": "Substrate-coupled plasticity; requires σ channel (P3 row 1, in progress)",
    "primitive.plasticity.temporal_psi": "Temporal ψ plasticity; no acceleration maths in layer",
    # Substrate (10 absent)
    "primitive.substrate.analog": "Analog substrate; no hardware target, reference simulates noise model",
    "primitive.substrate.complex": "Complex substrate; complex-valued compute not in acceleration layer",
    "primitive.substrate.digital": "Digital substrate; identity kernel is O(1) tensor copy",
    "primitive.substrate.memristive": "Memristive substrate; no hardware target, reference simulates device physics",
    "primitive.substrate.neuromorphic": "Neuromorphic substrate; event-driven sim not in acceleration layer",
    "primitive.substrate.noisy": "Noisy substrate; noise injection is O(1) tensor op, not custom kernel",
    "primitive.substrate.optical": "Optical substrate; no hardware target, reference simulates physics",
    "primitive.substrate.quantum": "Quantum substrate; no hardware target, reference simulates circuit",
    "primitive.substrate.sparse": "Sparse substrate; sparse ops are backend-native (cuSPARSE), not custom kernel",
    "primitive.substrate.ternary": "Ternary substrate; quantization is O(1) tensor op, not custom kernel",
    # Update (19 absent)
    "primitive.parameter_update.adafactor": "Adafactor optimizer; reference uses PyTorch native, no custom kernel",
    "primitive.parameter_update.adam": "Adam optimizer; reference uses PyTorch native, no custom kernel",
    "primitive.parameter_update.bayesian_online": "Bayesian online; posterior update is control flow, not math kernel",
    "primitive.parameter_update.cascade_synapse": "Cascade synapse; multi-timescale state is control flow",
    "primitive.parameter_update.elastic_consolidation": "EWC; Fisher accumulation is control flow, not math kernel",
    "primitive.parameter_update.euclidean": "Euclidean update; SGD is O(1) tensor op, not custom kernel",
    "primitive.parameter_update.lion": "Lion optimizer; reference uses PyTorch native, no custom kernel",
    "primitive.parameter_update.local_adam": "Local Adam; per-layer stats are control flow, not math kernel",
    "primitive.parameter_update.mean_norm": "Mean-norm update; normalization is O(1) tensor op, not custom kernel",
    "primitive.parameter_update.natural_gradient": "Natural gradient; Fisher inversion is backend-native (LAPACK), not custom kernel",
    "primitive.parameter_update.ortho_adam": "Ortho Adam; orthogonalization is backend-native (LAPACK), not custom kernel",
    "primitive.parameter_update.quantized_adam": "Quantized Adam; quantization is O(1) tensor op, not custom kernel",
    "primitive.parameter_update.riemannian_orthogonal": "Riemannian orthogonal; retraction is backend-native, not custom kernel",
    "primitive.parameter_update.role_split": "Role-split update; parameter partitioning is control flow",
    "primitive.parameter_update.schedule_free": "Schedule-free optimizer; reference uses PyTorch native, no custom kernel",
    "primitive.parameter_update.spectral_constrained": "Spectral constrained; SVD is backend-native (LAPACK), not custom kernel",
    "primitive.parameter_update.synaptic_intelligence": "SI; importance accumulation is control flow, not math kernel",
    "primitive.parameter_update.lwf": "LwF; distillation is a KL term, not a custom kernel",
    "primitive.parameter_update.replay": "Replay; buffer storage is control flow, not math kernel",
}


# Build the registry
def _make_spec(primitive_id: str) -> PrimitiveSpec:
    """Create a PrimitiveSpec from the collected data."""
    axis_map: dict[
        str,
        Literal["credit", "dynamics", "geometry", "plasticity", "substrate", "update"],
    ] = {
        "credit_assignment": "credit",
        "state_dynamics": "dynamics",
        "geometry": "geometry",
        "plasticity": "plasticity",
        "substrate": "substrate",
        "parameter_update": "update",
    }
    spec_axis = primitive_id.split(".")[1]
    runtime_axis: Literal[
        "credit", "dynamics", "geometry", "plasticity", "substrate", "update"
    ] = axis_map.get(spec_axis, spec_axis)  # type: ignore[assignment]

    name = primitive_id.split(".")[-1].replace("_", " ").title()
    # Special cases for names
    name = name.replace("Pcalm", "PC-ALM").replace("Nca", "NCA").replace("Ntm", "NTM")

    kernel_entrypoint = _kernel_entrypoint(primitive_id)
    kernel_status = "implemented" if kernel_entrypoint else "absent"
    return PrimitiveSpec(
        id=primitive_id,
        axis=runtime_axis,
        name=name,
        equations="",  # TODO: extract from original specs
        invariants=_INVARIANTS.get(
            primitive_id, ("deterministic under fixed seed", "state remains finite")
        ),
        task_families=_TASK_FAMILIES.get(
            primitive_id, ("vision", "sequence", "tabular")
        ),
        ontology_class=_ONTOLOGY_CLASSES.get(primitive_id, "object"),
        config_factory=_CONFIG_FACTORIES.get(primitive_id, ""),
        reference_entrypoint=_REFERENCE_ENTRYPOINTS.get(primitive_id, ""),
        kernel_status=kernel_status,
        kernel_entrypoint=kernel_entrypoint,
        kernel_technology="torch" if kernel_entrypoint else None,
        kernel_status_reason=_KERNEL_STATUS_REASONS.get(primitive_id, ""),
        supported_backends=(
            ("reference", "kernel") if kernel_entrypoint else ("reference",)
        ),
        available=True,
        capability_card=_CAPABILITY_CARDS.get(primitive_id, ""),
        summary=_SUMMARIES.get(primitive_id, ""),
        invariants_notes="",
        tags=(),
    )


# Collect all primitive IDs from the existing spec files (exactly 77)
_PRIMITIVE_IDS = [
    # Credit (21)
    "primitive.credit_assignment.diffusion_estimator",
    "primitive.credit_assignment.eligibility_prop",
    "primitive.credit_assignment.forward_tangent",
    "primitive.credit_assignment.gradient",
    "primitive.credit_assignment.homeostatic",
    "primitive.credit_assignment.hybrid",
    "primitive.credit_assignment.local_contrastive",
    "primitive.credit_assignment.local_goodness",
    "primitive.credit_assignment.local_supervision",
    "primitive.credit_assignment.pc_alm",
    "primitive.credit_assignment.pepita",
    "primitive.credit_assignment.random_projections",
    "primitive.credit_assignment.rtrl_reference",
    "primitive.credit_assignment.score_function",
    "primitive.credit_assignment.settle_aware_estimator",
    "primitive.credit_assignment.surrogate",
    "primitive.credit_assignment.target_inversion",
    "primitive.credit_assignment.temporal_trace",
    "primitive.credit_assignment.thermodynamic_contrast",
    "primitive.credit_assignment.unbiased_rtrl",
    "primitive.credit_assignment.zeroth_order",
    # Dynamics (8)
    "primitive.state_dynamics.diffusion",
    "primitive.state_dynamics.energy_minimization",
    "primitive.state_dynamics.error_predictive_coding",
    "primitive.state_dynamics.instantaneous",
    "primitive.state_dynamics.lazy",
    "primitive.state_dynamics.pc_alm",
    "primitive.state_dynamics.predictive_settling",
    "primitive.state_dynamics.spike_integration",
    # Geometry (12)
    "primitive.geometry.attention",
    "primitive.geometry.causal_transformer",
    "primitive.geometry.conv",
    "primitive.geometry.feedforward",
    "primitive.geometry.graph",
    "primitive.geometry.nca",
    "primitive.geometry.ntm",
    "primitive.geometry.recurrent",
    "primitive.geometry.routing",
    "primitive.geometry.spatial_lattice",
    "primitive.geometry.tile",
    "primitive.geometry.tile_mesh",
    # Update (20)
    "primitive.parameter_update.adafactor",
    "primitive.parameter_update.adam",
    "primitive.parameter_update.bayesian_online",
    "primitive.parameter_update.cascade_synapse",
    "primitive.parameter_update.elastic_consolidation",
    "primitive.parameter_update.euclidean",
    "primitive.parameter_update.lion",
    "primitive.parameter_update.local_adam",
    "primitive.parameter_update.mean_norm",
    "primitive.parameter_update.muon",
    "primitive.parameter_update.natural_gradient",
    "primitive.parameter_update.ortho_adam",
    "primitive.parameter_update.quantized_adam",
    "primitive.parameter_update.riemannian_orthogonal",
    "primitive.parameter_update.role_split",
    "primitive.parameter_update.schedule_free",
    "primitive.parameter_update.spectral_constrained",
    "primitive.parameter_update.synaptic_intelligence",
    "primitive.parameter_update.lwf",
    "primitive.parameter_update.replay",
    # Plasticity (8)
    "primitive.plasticity.closed_form_ridge",
    "primitive.plasticity.conflict_adaptive",
    "primitive.plasticity.fast_weights",
    "primitive.plasticity.null",
    "primitive.plasticity.routing",
    "primitive.plasticity.rule_state",
    "primitive.plasticity.substrate_coupled",
    "primitive.plasticity.temporal_psi",
    # Substrate (10)
    "primitive.substrate.analog",
    "primitive.substrate.complex",
    "primitive.substrate.digital",
    "primitive.substrate.memristive",
    "primitive.substrate.neuromorphic",
    "primitive.substrate.noisy",
    "primitive.substrate.optical",
    "primitive.substrate.quantum",
    "primitive.substrate.sparse",
    "primitive.substrate.ternary",
]

# Build reference entrypoints from axis map
_REFERENCE_ENTRYPOINTS = {}
for pid in _PRIMITIVE_IDS:
    axis = pid.split(".")[1]
    axis_map = {
        "credit_assignment": "credit",
        "state_dynamics": "dynamics",
        "geometry": "geometry",
        "plasticity": "plasticity",
        "substrate": "substrate",
        "parameter_update": "update",
    }
    runtime_axis = axis_map.get(axis, axis)
    _REFERENCE_ENTRYPOINTS[pid] = _AXIS_REFERENCE_ENTRYPOINTS[runtime_axis]

# Build the registry
REGISTRY: dict[str, PrimitiveSpec] = {pid: _make_spec(pid) for pid in _PRIMITIVE_IDS}


def get_primitive_spec(primitive_id: str) -> PrimitiveSpec | None:
    """Get a PrimitiveSpec by ID."""
    return REGISTRY.get(primitive_id)


def list_primitives(axis: str | None = None) -> list[PrimitiveSpec]:
    """List all primitives, optionally filtered by axis."""
    if axis is None:
        return list(REGISTRY.values())
    return [spec for spec in REGISTRY.values() if spec.axis == axis]


def count_primitives() -> dict[str, int]:
    """Count primitives by axis."""
    counts = {}
    for spec in REGISTRY.values():
        counts[spec.axis] = counts.get(spec.axis, 0) + 1
    return counts


# The registry is the single source: a missing or extra row is a wiring defect.
if len(REGISTRY) != 79:
    msg = f"Expected 79 primitives, got {len(REGISTRY)}"
    raise RuntimeError(msg)

# Export
__all__ = [
    "REGISTRY",
    "count_primitives",
    "get_primitive_spec",
    "list_primitives",
]
