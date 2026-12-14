"""Pre-registration & paired-comparison kit (RESEARCH3 prerequisite PR-4).

Provides the minimal contract every empirical claim must satisfy before it
enters a paper or a campaign gate:

- ``MIN_SEEDS`` policy constant with :func:`require_min_seeds` enforcement.
- :class:`ThresholdRegistration`: the pre-registered threshold template —
  declare metric, superiority margin, error rate, and seed budget *before*
  running; serializable to/from JSON for repo-checked registrations.
- :func:`paired_comparison`: paired-difference harness (bootstrap CI on the
  mean difference, sign-flip permutation p, Cohen's dz) evaluated against a
  registration.

Pure NumPy; reuses the bootstrap/permutation primitives in
``computronium.validation.statistics``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any, Final, Literal

import numpy as np

from computronium.experiment.evidence.claims import DEFAULT_MIN_SEEDS
from computronium.validation.statistics import (
    bootstrap_percentile_ci,
    cohens_dz,
    confidence_sequence,
    permutation_test_p,
    sign_flip_p,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from computronium.core.statistics import ConfidenceSequence
    from computronium.experiment.schema.coordinate import Schedule

__all__ = [
    "DEFAULT_ALPHA",
    "MIN_SEEDS",
    "REGISTRATION_KEYS",
    "EffectSizeRegistration",
    "EquivalenceRegistration",
    "PairedComparison",
    "SequentialComparison",
    "ThresholdRegistration",
    "minimum_detectable_effect",
    "paired_comparison",
    "registration_kind",
    "require_min_seeds",
    "sequential_comparison",
]

if TYPE_CHECKING:
    from pathlib import Path

MIN_SEEDS = DEFAULT_MIN_SEEDS
DEFAULT_ALPHA = 0.05

#: The declared keys that class a registration file, most specific first.
#: A plan is a campaign, not a registration: it declares none of them.
REGISTRATION_KEYS: Final[tuple[tuple[str, str], ...]] = (
    ("min_d", "effect_size"),
    ("threshold", "threshold"),
    ("margin", "equivalence"),
)


def registration_kind(
    data: Mapping[str, object],
) -> Literal["effect_size", "threshold", "equivalence", "plan"]:
    """The kind one file declares: its keys are the class, not its path.

    ``configs/preregistrations`` held four campaigns beside 54
    registrations, so a reader counted a plan as a fifth claim kind
    (TODO122 X3/I5).
    """
    for key, kind in REGISTRATION_KEYS:
        if key in data:
            return kind
    return "plan"


def require_min_seeds(n_seeds: int, min_seeds: int = MIN_SEEDS) -> None:
    """Raise unless the seed budget meets the pre-registration floor."""
    if n_seeds < min_seeds:
        raise ValueError(
            f"seed budget {n_seeds} below pre-registration floor {min_seeds}"
        )


@dataclass(frozen=True, slots=True)
class ThresholdRegistration:
    """A pre-registered decision threshold for one empirical claim.

    Attributes:
        claim: Statement under test (e.g. "EqProp >= 80% MNIST accuracy").
        metric: Metric name the threshold applies to.
        threshold: Minimum material effect (metric units, treatment minus
            control).
        alpha: Family-wise error rate for the confirmation test.
        min_seeds: Minimum per-arm seed count.
        created: ISO date the registration was committed to the repo.
        box: The declared run box (a subset of ``Schedule.to_dict()``), kept
            because a threshold written for one box does not decide a claim
            measured at another (TODO95 D2).
    """

    claim: str
    metric: str
    threshold: float
    alpha: float = DEFAULT_ALPHA
    min_seeds: int = MIN_SEEDS
    created: str = ""
    box: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize for JSON registration files."""
        return asdict(self)

    def box_mismatch(self, box: Schedule | Mapping[str, Any]) -> str | None:
        """The first declared box field that the run's box disagrees with.

        The run's box is the schedule alone or the coordinate's whole box (its
        axes and structural params too, TODO97 S9c); either is read by its own
        mapping, so a registration and a measurement compare field for field.
        """
        if not self.box:
            return None
        actual = box if isinstance(box, Mapping) else box.to_dict()
        for key, declared in self.box.items():
            if actual.get(key) != declared:
                return f"{key}: registered {declared!r}, run {actual.get(key)!r}"
        return None

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> ThresholdRegistration:
        """Deserialize from a registration file."""
        box = data.get("box") or data.get("schedule")
        return cls(
            claim=str(data["claim"]),
            metric=str(data["metric"]),
            threshold=float(data["threshold"]),  # type: ignore[arg-type]
            alpha=float(data.get("alpha", DEFAULT_ALPHA)),  # type: ignore[arg-type]
            min_seeds=int(data.get("min_seeds", MIN_SEEDS)),  # type: ignore[arg-type]
            created=str(data.get("created", "")),
            box=dict(box) if isinstance(box, dict) else None,  # type: ignore[arg-type]
        )

    @classmethod
    def load(cls, path: Path) -> ThresholdRegistration:
        """Load a registration from a JSON file in the repo."""
        with path.open(encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


@dataclass(frozen=True, slots=True)
class EquivalenceRegistration:
    """A pre-registered two-sided margin for a parity claim.

    ``ThresholdRegistration`` asks whether a treatment beats a control by at
    least some amount; a tie is not expressible there. This registration
    declares the margin within which the paired difference counts as
    equivalent, so a parity claim is decided by the same file that fixed the
    margin before the run.

    Attributes:
        claim: Statement under test (e.g. "PEPITA matches gradient on MNIST").
        metric: Metric name the margin applies to.
        margin: Half-width of the equivalence interval, in metric units.
        alpha: Error rate of the paired CI the decision reads.
        min_seeds: Minimum per-arm seed count.
        created: ISO date the registration was committed to the repo.
        protocol: How the decision is computed, for the repo record.
    """

    claim: str
    metric: str
    margin: float
    alpha: float = DEFAULT_ALPHA
    min_seeds: int = MIN_SEEDS
    created: str = ""
    protocol: str = ""

    def __post_init__(self) -> None:
        if self.margin <= 0:
            msg = f"equivalence margin must be positive, got {self.margin}"
            raise ValueError(msg)

    def to_dict(self) -> dict[str, str | float | int]:
        """Serialize for JSON registration files."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> EquivalenceRegistration:
        """Deserialize from a registration file."""
        return cls(
            claim=str(data["claim"]),
            metric=str(data["metric"]),
            margin=float(data["margin"]),  # type: ignore[arg-type]
            alpha=float(data.get("alpha", DEFAULT_ALPHA)),  # type: ignore[arg-type]
            min_seeds=int(data.get("min_seeds", MIN_SEEDS)),  # type: ignore[arg-type]
            created=str(data.get("created", "")),
            protocol=str(data.get("protocol", "")),
        )

    @classmethod
    def load(cls, path: Path) -> EquivalenceRegistration:
        """Load a registration from a JSON file in the repo."""
        with path.open(encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


# TODO99 #6: Effect size claims (Cohen's d) per task family
# Minimum effect sizes for practical significance (not just statistical)
# Measured 2026-11-25/26 (TODO105 §2): the ``random_projections`` knob claim at
# the mnist base measured dz 0.601/0.661/0.684 over three n=64 seed blocks and
# 0.454 on fresh seeds. The pilot minimum 0.277 was not cleared (fresh CI lower
# 0.214), so the vision row's 0.8 is a capability row with the trigger "n ~ 370
# pairs or a larger-dz box", never a bar that cell is claimed to meet.
MIN_EFFECT_SIZE_BY_FAMILY: dict[str, float] = {
    "vision": 0.8,  # Large effect detectable (MNIST)
    "tabular": 0.5,  # Medium effect, small N (Iris)
    "graph": 0.5,  # Medium effect (Cora)
    "sequence": 0.8,  # High variance
    "continual": 0.8,  # High variance
    "rl": 0.8,  # High variance
    "scientific": 0.5,  # Medium effect
    "lm": 0.5,  # Medium effect
    "neuromorphic": 0.8,
    "quantum": 0.8,
    "photonic": 0.8,
}


def _family_from_task(task_id: str) -> str:
    """The task's own declared family, else ``vision``.

    The registry's row is the one source: ``sec_pilot``'s domain lookup was
    archived with the SEC loop, and a second table would disagree with the
    row it screens (TODO127 I14).
    """
    from computronium.experiment.registry.task_registry import get_task_registry

    families = get_task_registry().get(task_id).task_families
    return families[0] if families else "vision"


@dataclass(frozen=True, slots=True)
class EffectSizeRegistration:
    """A pre-registered minimum effect size (Cohen's d) for one empirical claim.

    Unlike ThresholdRegistration which uses absolute metric units (e.g., 1% accuracy),
    this uses standardized effect size (Cohen's d) which is comparable across tasks
    and sample sizes. The threshold is per task family (TODO99 #6).

    Attributes:
        claim: Statement under test (e.g. "EqProp improves MNIST by d>=0.8").
        metric: Metric name the effect size applies to (e.g., "val_acc").
        min_d: Minimum Cohen's d for practical significance.
        alpha: Family-wise error rate for the confirmation test.
        min_seeds: Minimum per-arm seed count.
        created: ISO date the registration was committed to the repo.
        box: The declared run box, kept because a threshold written for one box
             does not decide a claim measured at another.
    """

    claim: str
    metric: str
    min_d: float
    alpha: float = DEFAULT_ALPHA
    min_seeds: int = MIN_SEEDS
    created: str = ""
    box: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize for JSON registration files."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> EffectSizeRegistration:
        """Deserialize from a registration file."""
        box = data.get("box") or data.get("schedule")
        return cls(
            claim=str(data["claim"]),
            metric=str(data["metric"]),
            min_d=float(data["min_d"]),  # type: ignore[arg-type]
            alpha=float(data.get("alpha", DEFAULT_ALPHA)),  # type: ignore[arg-type]
            min_seeds=int(data.get("min_seeds", MIN_SEEDS)),  # type: ignore[arg-type]
            created=str(data.get("created", "")),
            box=dict(box) if isinstance(box, dict) else None,  # type: ignore[arg-type]
        )

    @classmethod
    def load(cls, path: Path) -> EffectSizeRegistration:
        """Load a registration from a JSON file in the repo."""
        with path.open(encoding="utf-8") as f:
            return cls.from_dict(json.load(f))

    def box_mismatch(self, box: Schedule | Mapping[str, Any]) -> str | None:
        """The first declared box field that the run's box disagrees with.

        The run's box is the schedule alone or the coordinate's whole box (its
        axes and structural params too, TODO97 S9c); either is read by its own
        mapping, so a registration and a measurement compare field for field.
        """
        if not self.box:
            return None
        actual = box if isinstance(box, Mapping) else box.to_dict()
        for key, declared in self.box.items():
            if actual.get(key) != declared:
                return f"{key}: registered {declared!r}, run {actual.get(key)!r}"
        return None

    @classmethod
    def for_task_family(
        cls,
        claim: str,
        metric: str,
        task_id: str,
        *,
        min_d: float | None = None,
        **kwargs: object,
    ) -> EffectSizeRegistration:
        """Create a registration at the declared, or the family's, minimum d.

        A caller that already resolved the minimum (the SEC ladder's declared
        per-family table, TODO104 A25) passes it: the family table here is the
        fallback for a caller that carries none, not a second authority. Two
        tables disagreed 0.8 vs 0.916 on the same registration.
        """
        family = _family_from_task(task_id)
        resolved = (
            min_d if min_d is not None else MIN_EFFECT_SIZE_BY_FAMILY.get(family, 0.5)
        )
        return cls(claim=claim, metric=metric, min_d=resolved, **kwargs)  # type: ignore[arg-type]


@dataclass(frozen=True, slots=True)
class PairedComparison:
    """Paired-difference result between matched treatment/control seeds."""

    n: int
    mean_diff: float
    ci_lower: float
    ci_upper: float
    p_value: float
    cohens_dz: float
    #: The smallest effect this design resolves at 80% power: the margin a
    #: null must beat before the null is a result instead of an unattributed
    #: cell. Derived from this interval, so the power gate reads the same
    #: instrument the verdict does.
    mde: float = 0.0

    def resolves(self, margin: float) -> bool:
        """Whether the design could have seen a material effect at ``margin``."""
        return self.mde <= margin

    def passes(
        self,
        registration: ThresholdRegistration,
        *,
        box: Schedule | Mapping[str, Any] | None = None,
    ) -> bool:
        """Confirm against a registration: CI excludes the margin at alpha.

        A registration that declares a box decides only a run at that box: a
        missing or disagreeing box refuses the claim instead of comparing two
        different instruments (TODO95 D2, TODO97 S9c).
        """
        if registration.box and (box is None or registration.box_mismatch(box)):
            return False
        return self.ci_lower > registration.threshold and self.p_value < (
            registration.alpha
        )

    def passes_equivalence(self, registration: EquivalenceRegistration | float) -> bool:
        """Whether the two-sided CI lies inside the pre-registered margin.

        Args:
            registration: The equivalence registration, or its margin in metric
                units. The interval is ``[-margin, +margin]``, read from the
                harness's two-sided bootstrap CI at ``alpha``.
        """
        margin = (
            registration.margin
            if isinstance(registration, EquivalenceRegistration)
            else registration
        )
        if margin <= 0:
            msg = f"equivalence margin must be positive, got {margin}"
            raise ValueError(msg)
        if (
            isinstance(registration, EquivalenceRegistration)
            and self.n < registration.min_seeds
        ):
            return False
        return self.ci_lower >= -margin and self.ci_upper <= margin

    def passes_effect_size(
        self,
        registration: EffectSizeRegistration,
        *,
        box: Schedule | Mapping[str, Any] | None = None,
    ) -> bool:
        """Confirm against an effect size registration: CI on Cohen's d excludes min_d.

        Uses the paired Cohen's dz and its bootstrap CI (converted from mean_diff CI).
        A registration that declares a box decides only a run at that box. The
        registration's ``min_seeds`` is the seed floor it was pre-registered at:
        a comparison below it is not the registered test, however narrow its CI
        (W41).
        """
        if registration.box and (box is None or registration.box_mismatch(box)):
            return False
        if self.n < registration.min_seeds:
            return False
        # For paired design, Cohen's dz CI can be derived from mean_diff CI / SD_diff
        # But we have cohens_dz point estimate; need CI on it.
        # Approximation: dz CI = mean_diff CI / SD_diff
        # SD_diff = mean_diff / dz (when dz != 0)
        if self.cohens_dz == 0:
            return False
        sd_diff = self.mean_diff / self.cohens_dz
        d_ci_lower = self.ci_lower / sd_diff if sd_diff != 0 else -float("inf")
        return d_ci_lower > registration.min_d and self.p_value < registration.alpha


@dataclass(frozen=True, slots=True)
class SequentialComparison:
    """A paired difference read at the look a frozen schedule decided at.

    One object carries the verdict, the power gate and the early-stop
    predicate: :meth:`decided` names the look and its side on the boundary,
    :meth:`resolves` reads the same boundary's width, and the reported
    interval is the look it stopped at. ``stop_reason`` says whether a look
    decided (``sequential``) or the schedule ran out (``n_max``), so a
    sequential stop is never read as a fixed-n interval and a fixed-n claim
    is never re-read as sequential.
    """

    n: int
    mean_diff: float
    ci_lower: float
    ci_upper: float
    p_value: float
    #: ``sequential``: a look decided; ``n_max``: the frozen schedule ran out.
    stop_reason: Literal["sequential", "n_max"]
    boundary: ConfidenceSequence

    @property
    def mde(self) -> float:
        """The paired effect this schedule resolves: the boundary's width."""
        return self.boundary.mde()

    def decided(self, margin: float) -> tuple[int, Literal["claim", "negative"]] | None:
        """The first look whose interval clears ``margin``, and which side."""
        return self.boundary.decided(margin)

    def resolves(self, margin: float) -> bool:
        """Whether the design could have seen a material effect at ``margin``."""
        return self.mde <= margin


def sequential_comparison(
    diffs: Sequence[float],
    *,
    alpha: float = DEFAULT_ALPHA,
    looks: int | None = None,
    margin: float = 0.0,
    seed: int | None = None,
) -> SequentialComparison:
    """Read a paired difference at the look its frozen schedule decided at.

    Args:
        diffs: Paired differences, treatment minus control, in the ruler's
            direction and in the frozen spending order.
        alpha: The error rate the whole sequence holds.
        looks: The pre-registered look count; ``1`` is the fixed-n interval
            read once at the data's length.
        margin: The effect the verdict must clear; it sets the stop.
        seed: RNG seed for the permutation p-value.

    Returns:
        A :class:`SequentialComparison`; ``stop_reason`` says why it stopped.
    """
    values = np.asarray(diffs, dtype=float)
    boundary = confidence_sequence(values.tolist(), alpha=alpha, looks=looks)
    decision = boundary.decided(margin)
    n = decision[0] if decision is not None else boundary.n[-1]
    index = boundary.n.index(n)
    block = values[:n]
    # One look is the fixed-n interval read at the data's length: it ran its
    # whole schedule, so it is never rendered as an early stop.
    early = decision is not None and boundary.looks > 1
    return SequentialComparison(
        n=n,
        mean_diff=float(np.mean(block)),
        ci_lower=boundary.lower[index],
        ci_upper=boundary.upper[index],
        p_value=float(sign_flip_p(block.tolist()) or 0.0),
        stop_reason="sequential" if early else "n_max",
        boundary=boundary,
    )


def paired_comparison(
    treatment: list[float],
    control: list[float],
    *,
    n_boot: int = 10_000,
    n_permutations: int = 10_000,
    seed: int | None = None,
) -> PairedComparison:
    """Run the paired-comparison harness over matched seed results.

    Args:
        treatment: Per-seed metric values for the treatment arm.
        control: Per-seed metric values for the control arm (index-matched).
        n_boot: Bootstrap resamples for the CI on the mean difference.
        n_permutations: Sign-flip permutations for the exact p-value.
        seed: RNG seed for resampling reproducibility.

    Returns:
        A :class:`PairedComparison`; evaluate it with ``passes(registration)``.
    """
    require_min_seeds(min(len(treatment), len(control)))
    t = np.asarray(treatment, dtype=float)
    c = np.asarray(control, dtype=float)
    diffs = t - c

    ci_lo, ci_hi = bootstrap_percentile_ci(
        diffs.tolist(), stat=np.mean, n_boot=n_boot, seed=seed
    )
    p_value = permutation_test_p(
        diffs.tolist(),
        [0.0] * diffs.size,
        n_perm=n_permutations,
    )
    # Degenerate identical-arm case has zero-variance diffs (dz undefined);
    # report 0.0 so the harness degrades to "no effect" instead of crashing.
    dz = cohens_dz(diffs.tolist()) if np.std(diffs, ddof=1) > 0 else 0.0

    return PairedComparison(
        n=diffs.size,
        mean_diff=float(np.mean(diffs)),
        ci_lower=ci_lo,
        ci_upper=ci_hi,
        p_value=float(p_value),
        cohens_dz=float(dz),
        mde=minimum_detectable_effect(ci_lo, ci_hi, int(diffs.size)),
    )


def minimum_detectable_effect(
    ci_lower: float,
    ci_upper: float,
    n: int,
    *,
    alpha: float = DEFAULT_ALPHA,
    power: float = 0.8,
) -> float:
    """The paired effect this interval could resolve, from the interval alone.

    The CI half-width is ``t_{1-alpha/2, n-1} * sd / sqrt(n)``, so the standard
    error is recoverable from any reported interval: no second noise estimate,
    and a replay derives the same number as the run. A design whose MDE exceeds
    its margin cannot falsify anything at that margin, and says so.
    """
    if n < 2:
        return float("inf")
    from scipy.stats import norm, t

    half = abs(ci_upper - ci_lower) / 2.0
    if half == 0.0:
        return 0.0
    z = norm.ppf(1.0 - alpha / 2.0) + norm.ppf(power)
    return float(z * half / t.ppf(1.0 - alpha / 2.0, df=n - 1))
