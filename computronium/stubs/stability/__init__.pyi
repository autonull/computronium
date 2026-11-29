# Stub for stability package

from typing import Any, Literal

class GuardConfig: ...
class BasinConfig: ...
class SettlingConfig: ...
class LyapunovConfig: ...
class JacobianAmplificationConfig: ...

class StabilityVerdict:
    kill: bool
    reason: str | None
    statistics: dict[str, float]

class GuardDecision: ...
class GuardHandle: ...
class StepState: ...

class StabilityGuard: ...

class StatisticKind:
    WINDOWED_GROWTH: Literal["windowed_growth"]
    FKR: Literal["fkr"]
    SPECTRAL_RADIUS: Literal["spectral_radius"]

DEFAULT_TAU: float

def attach(
    model: Any,
    config: GuardConfig | None = None,
    **kwargs: Any,
) -> GuardHandle: ...

def calibrate_threshold(
    config: GuardConfig | None = None,
    **kwargs: Any,
) -> float: ...

def measure_guard_overhead(
    model: Any,
    num_steps: int = 100,
    **kwargs: Any,
) -> float: ...

def quantify_proxy_disagreement(
    coordinates: tuple[str, ...],
    **kwargs: Any,
) -> dict[str, float]: ...

def jacobian_tensor(
    model: Any,
    x: Any,
    **kwargs: Any,
) -> Any: ...

def jacobian_spectral_metrics(
    jacobian: Any,
    **kwargs: Any,
) -> dict[str, float]: ...

def dominant_singular_value_tensor(
    model: Any,
    x: Any,
    **kwargs: Any,
) -> Any: ...

def spectral_radius_from_jacobian_tensor(
    jacobian: Any,
    **kwargs: Any,
) -> float: ...

def drift_metrics(
    jacobian: Any,
    **kwargs: Any,
) -> dict[str, float]: ...

class BasinStabilityEstimator: ...
def estimate_basin_stability(
    model: Any,
    x: Any,
    **kwargs: Any,
) -> dict[str, float]: ...

def estimate_basin_stability_multistart(
    model: Any,
    x: Any,
    **kwargs: Any,
) -> dict[str, float]: ...

class LyapunovEstimator: ...
def estimate_lyapunov_exponent(
    model: Any,
    **kwargs: Any,
) -> float: ...

def estimate_lyapunov_spectrum(
    model: Any,
    **kwargs: Any,
) -> list[float]: ...

OVERHEAD_BUDGET: float

class PR5Calibration: ...
def calibrate_ginibre_harvest(**kwargs: Any) -> Any: ...
def ginibre_run(**kwargs: Any) -> Any: ...
def harvest_bad_statistics(**kwargs: Any) -> Any: ...
def harvest_good_statistics(**kwargs: Any) -> Any: ...
def probe_interval_for_overhead(**kwargs: Any) -> Any: ...
def unrolled_divergence(**kwargs: Any) -> Any: ...

def jordan_block(size: int, eigenvalue: float) -> Any: ...
def rotation(angle: float) -> Any: ...
def linear_transition(A: Any) -> Any: ...
def realized_rho(A: Any) -> float: ...
def realized_sigma_max(A: Any) -> float: ...
def verify_spectrum(A: Any) -> bool: ...

def create_guard(config: GuardConfig | None = None) -> StabilityGuard: ...
def create_basin_estimator(config: BasinConfig) -> BasinStabilityEstimator: ...
def create_lyapunov_estimator(config: LyapunovConfig) -> LyapunovEstimator: ...
def create_settling_monitor(config: SettlingConfig) -> Any: ...
def create_jacobian_amplification_estimator(config: JacobianAmplificationConfig) -> Any: ...

__all__ = [
    "DEFAULT_TAU",
    "OVERHEAD_BUDGET",
    "BasinConfig",
    "BasinStabilityEstimator",
    "GuardConfig",
    "GuardDecision",
    "GuardHandle",
    "JacobianAmplificationConfig",
    "LyapunovConfig",
    "LyapunovEstimator",
    "PR5Calibration",
    "SettlingConfig",
    "StabilityGuard",
    "StabilityVerdict",
    "StatisticKind",
    "StepState",
    "attach",
    "calibrate_ginibre_harvest",
    "calibrate_threshold",
    "create_basin_estimator",
    "create_guard",
    "create_jacobian_amplification_estimator",
    "create_lyapunov_estimator",
    "create_settling_monitor",
    "dominant_singular_value_tensor",
    "drift_metrics",
    "estimate_basin_stability",
    "estimate_basin_stability_multistart",
    "estimate_lyapunov_exponent",
    "estimate_lyapunov_spectrum",
    "ginibre_run",
    "harvest_bad_statistics",
    "harvest_good_statistics",
    "jacobian_spectral_metrics",
    "jacobian_tensor",
    "jordan_block",
    "linear_transition",
    "measure_guard_overhead",
    "probe_interval_for_overhead",
    "quantify_proxy_disagreement",
    "realized_rho",
    "realized_sigma_max",
    "rotation",
    "spectral_radius_from_jacobian_tensor",
    "unrolled_divergence",
    "verify_spectrum",
]
