"""Fast Weight Plasticity: Episode-local associative memory."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, cast

import torch
from torch import Tensor

from computronium.core.identity_card import AlgorithmIdentityCard
from computronium.core.joint.transition import PlasticityConfig
from computronium.core.plasticity._config import knob

if TYPE_CHECKING:
    from computronium.ontology.geometry import ActivationLayout
    from computronium.state import CompositeState, SystemContext

#: Measured 2026-12-18: the Hebbian write on a deep lazy cell grew a row
#: from 0.35 to 2.5e11 in five calls; clipping each sample's row norm
#: bounds the modulation without touching an ordinary step (tests keep
#: rows below this).
FAST_WEIGHT_NORM_CEILING: Final[float] = 100.0


def _bound_rows(fast_weights: Tensor) -> Tensor:
    """Keep each sample's fast weights finite and under the row ceiling."""
    finite = torch.nan_to_num(
        fast_weights,
        nan=0.0,
        posinf=FAST_WEIGHT_NORM_CEILING,
        neginf=-FAST_WEIGHT_NORM_CEILING,
    )
    norms = cast(
        "Tensor",
        finite.norm(  # pyright: ignore[reportUnknownMemberType]
            dim=-1, keepdim=True
        ),
    )
    scale = (FAST_WEIGHT_NORM_CEILING / (norms + 1e-8)).clamp(max=1.0)
    return finite * scale


def _fit_features(fw: Tensor, feat_dim: int) -> Tensor:
    """Truncate or pad the fast weights to a layer's feature width."""
    if fw.shape[1] == feat_dim:
        return fw
    if fw.shape[1] > feat_dim:
        return fw[:, :feat_dim]
    pad = torch.zeros(
        fw.shape[0], feat_dim - fw.shape[1], device=fw.device, dtype=fw.dtype
    )
    return torch.cat([fw, pad], dim=-1)


def _broadcast_to(weights: Tensor, target: Tensor) -> Tensor:
    """Place per-sample weights on the leading axis matching the sample count.

    A time-major layer carries ``[time, batch, feat]`` (or ``[batch, time,
    feat]``); the per-sample weights sit on whichever leading axis matches the
    sample count and broadcast across the rest.
    """
    if target.dim() <= weights.dim():
        return weights
    extras = [
        weights.shape[0] if target.shape[k] == weights.shape[0] else 1
        for k in range(target.dim() - 1)
    ]
    return weights.reshape(*extras, weights.shape[-1])


def _layout_span(
    weights: Tensor,
    target: Tensor,
    layout: ActivationLayout,
    index: int,
) -> int:
    """Rows each sample covers at a sequence or cell layout layer."""
    rows, batch = target.shape[0], weights.shape[0]
    if rows == batch or batch <= 0 or rows % batch or index >= len(layout.layers):
        return 1
    span = rows // batch
    match layout.layers[index].batch_mode:
        case "sequence":
            return span
        case "cell":
            if layout.spatial_dims is None:
                return 1
            h, w = layout.spatial_dims
            return span if span == h * w else 1
        case _:
            return 1


def _broadcast_layout(
    weights: Tensor,
    target: Tensor,
    layout: ActivationLayout | None,
    index: int,
) -> Tensor:
    """Broadcast per-sample weights to a layout's row axis.

    A pooled graph readout copies each graph row to its nodes; a sequence
    layer tiles each sample over its tokens; a cell layer repeats over its
    spatial axis.
    """
    if layout is None or target.dim() != 2 or weights.dim() != 2:
        return weights
    pool = layout.pool
    if pool is not None:
        if (
            target.shape[0] == pool.index.numel()
            and weights.shape[0] == pool.counts.numel()
        ):
            return pool.broadcast(weights)
        if (
            target.shape[0] == pool.counts.numel()
            and weights.shape[0] == pool.index.numel()
        ):
            return pool.pool(weights)
    span = _layout_span(weights, target, layout, index)
    return weights.repeat_interleave(span, dim=0) if span > 1 else weights


def _layout_for(context: object, batch_size: int) -> ActivationLayout | None:
    """The geometry's activation layout, when the context exposes one."""
    geometry = getattr(context, "geometry", None)
    build = getattr(geometry, "activation_layout", None)
    if not callable(build):
        return None
    return cast("ActivationLayout | None", build(batch_size=batch_size))


def _sample_groups(act: Tensor, batch_size: int) -> Tensor | None:
    """Per-sample row groups ``[B, R, F]`` when rows are batch-major."""
    if act.dim() != 2 or batch_size <= 0 or act.shape[0] % batch_size:
        return None
    rows = act.shape[0] // batch_size
    if rows <= 0:
        return None
    return act.reshape(batch_size, rows, act.shape[1])


def _sample_pairing(
    pre: Tensor,
    post: Tensor,
    batch_size: int,
    layout: ActivationLayout | None,
) -> tuple[Tensor, Tensor, bool]:
    """Align expanded activity rows to per-sample groups.

    Returns ``(pre, post, paired)`` where ``paired`` is true when both
    stacks are grouped per sample; otherwise the caller keeps the
    per-sample row indexing.
    """
    if pre.shape[0] == batch_size and post.shape[0] == batch_size:
        return pre, post, False
    pool = layout.pool if layout is not None else None
    if pool is not None and pool.counts.numel() == batch_size:
        if pre.dim() == 2 and pre.shape[0] == pool.index.numel():
            pre = pool.pool(pre)
        if post.dim() == 2 and post.shape[0] == pool.index.numel():
            post = pool.pool(post)
    pre_groups = _sample_groups(pre, batch_size)
    post_groups = _sample_groups(post, batch_size)
    if pre_groups is None or post_groups is None:
        return pre, post, False
    if pre_groups.shape[1] != post_groups.shape[1]:
        pre_groups = pre_groups.mean(dim=1, keepdim=True)
        post_groups = post_groups.mean(dim=1, keepdim=True)
    return pre_groups, post_groups, True


@dataclass(frozen=True, slots=True)
class FastWeightPlasticityConfig:
    """Configuration for fast weight plasticity dynamics.

    Attributes:
        fast_weight_dim: Dimension of fast weight matrix (flattened).
        decay: Decay factor for fast weights between steps.
        learning_rate: Learning rate for Hebbian update.
        outer_product_scale: Scaling for outer product.
    """

    fast_weight_dim: int = 512
    decay: float = 0.9
    learning_rate: float = 0.1
    outer_product_scale: float = 1.0


class FastWeightPlasticity:
    """Fast weight plasticity: episode-local associative memory.

    Maintains fast weights that accumulate Hebbian associations
    within an episode. Decays between episodes, consolidated
    at episode boundaries.

    ψ = fast_weights updated as:
        A_{t+1} = decay * A_t + lr * Proj(outer(pre_t, post_t))

    pre/post are the SETTLED activities supplied by the pipeline (input x
    and the first phase's settled output — the F3-audit fix: the previous
    contract received the raw target, making the modulation a
    target-correlated bias instead of associative memory).

    Uses a fixed random projection to map the full outer product
    (input_dim * output_dim) to fast_weight_dim, avoiding the
    truncation bias that discards informative dimensions.

    The fast weights can modulate activity dynamics or be
    consolidated into persistent weights at episode boundaries.
    """

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="FastWeightPlasticity",
        reference_equations="Fast weights as associative memory; Ba et al. (2016), arXiv 1610.06258; Hebbian outer-product write",
        deviations_from_literature=(
            "pre/post are the SETTLED activities supplied by the pipeline "
            "(F3-audit fix: not the raw target — that made modulation a "
            "target-correlated bias)",
            "fixed random projection maps the full outer product to "
            "fast_weight_dim (avoids truncation bias)",
            "episode decay + boundary consolidation is framework-specific",
        ),
        objective_function=None,
        pseudo_gradient_def="A_{t+1} = decay·A_t + lr·Proj(outer(pre_t, post_t)) with settled pre/post",
        symmetry_requirements=("none",),
        approximation_parameters=(
            "fast_weight_dim",
            "decay",
            "learning_rate",
            "outer_product_scale",
        ),
        validated_limits=(
            "L3.5 algorithm-migration probe scale; J3 lock: ψ mutates only "
            "via PlasticityPrimitive.step",
        ),
    )

    config: PlasticityConfig

    def __init__(
        self,
        fast_weight_dim: int = 512,
        decay: float = 0.9,
        learning_rate: float = 0.1,
        outer_product_scale: float = 1.0,
    ) -> None:
        """Initialize fast weight plasticity.

        Args:
            fast_weight_dim: Dimension of fast weight vector.
            decay: Decay factor per step.
            learning_rate: Hebbian update learning rate.
            outer_product_scale: Scale for outer product.
        """
        self._config = FastWeightPlasticityConfig(
            fast_weight_dim=fast_weight_dim,
            decay=decay,
            learning_rate=learning_rate,
            outer_product_scale=outer_product_scale,
        )
        self.config = PlasticityConfig.fast_weights(fast_weight_dim=fast_weight_dim)
        # Random projection matrices (lazy-initialized per outer product size)
        self._proj_matrices: dict[int, Tensor] = {}

    @property
    def fast_weight_dim(self) -> int:
        return self._config.fast_weight_dim

    def _get_proj_matrix(self, outer_dim: int, device: torch.device) -> Tensor:
        """Get or create the random-subspace projection for a given outer
        product dimension.

        Rows are orthonormal (zero-padded when ``outer_dim`` is smaller than
        the fast-weight dimension), so the projection is non-expansive:
        ``||P v|| <= ||v||``. This preserves the Hebbian decay bound
        deterministically, unlike a scaled Gaussian projection which only
        preserves norms in expectation.
        """
        if outer_dim not in self._proj_matrices:
            # Deterministic random subspace for given outer_dim
            generator = torch.Generator(device=device)
            generator.manual_seed(outer_dim * 12345 + 42)
            raw = torch.randn(
                outer_dim, self.fast_weight_dim, generator=generator, device=device
            )
            # The installed torch's `linalg` module ships no stubs.
            q, _ = cast(
                "tuple[Tensor, Tensor]",
                torch.linalg.qr(raw),  # pyright: ignore[reportUnknownMemberType]
            )
            proj = torch.zeros(self.fast_weight_dim, outer_dim, device=device)
            rank = min(outer_dim, self.fast_weight_dim)
            proj[:rank, :] = q[:, :rank].T
            self._proj_matrices[outer_dim] = proj
        return self._proj_matrices[outer_dim]

    def to(self, device: torch.device) -> FastWeightPlasticity:
        """Move projection matrices to device."""
        for k, v in self._proj_matrices.items():
            self._proj_matrices[k] = v.to(device)
        return self

    def initial_psi(
        self, context: SystemContext | None, batch_size: int = 1
    ) -> dict[str, Tensor]:
        """Create initial plastic state.

        Args:
            context: System context supplying the target device (unused otherwise).
            batch_size: Batch size for the plastic state tensors.

        Returns:
            Dict with fast_weights initialized to zero.
        """
        device = context.device if context is not None else None
        return {
            "fast_weights": torch.zeros(batch_size, self.fast_weight_dim, device=device)
        }

    def step(
        self,
        psi: dict[str, Tensor],
        z: CompositeState,
        context: SystemContext,
    ) -> dict[str, Tensor]:
        """Compute next plastic state via Hebbian update with random projection.

        ``z.activity["y"]`` is the pipeline's settled output (first phase),
        not the raw target — the outer product is settled pre/post activity.

        Args:
            psi: Current plastic state with fast_weights.
            z: Full joint state (activity, plastic, substrate).
            context: Immutable system context.

        Returns:
            Updated plastic state with evolved fast weights.
        """
        fast_weights = psi["fast_weights"]
        layout = _layout_for(context, fast_weights.shape[0])
        pool = layout.pool if layout is not None else None
        if pool is not None and fast_weights.shape[0] != pool.counts.numel():
            if fast_weights.shape[0] == pool.index.numel():
                fast_weights = pool.pool(fast_weights)
            elif fast_weights.shape[0] == 1:
                fast_weights = fast_weights.expand(pool.counts.numel(), -1).clone()
        batch_size = fast_weights.shape[0]
        device = fast_weights.device

        # Decay existing fast weights
        new_fast_weights = self._config.decay * fast_weights

        # Hebbian update if pre and post activity available
        if "x" in z.activity and "y" in z.activity:
            # The joint transition stores pre/post activations as tensors;
            # ActivityValue's other arms are for output/metric channels.
            pre = cast("Tensor", z.activity["x"])  # [batch, input_dim]
            post = cast("Tensor", z.activity["y"])  # [batch, output_dim] or [batch]

            # Handle different post shapes
            if post.dim() == 1:
                post = post.unsqueeze(-1)  # [batch, 1]
            elif post.dim() > 2:
                post = post.flatten(1)  # [batch, ...]

            # An activity stack can be row-expanded per sample (sequence
            # tokens, graph nodes, cells). Pool a graph's nodes back to
            # its graphs, then accumulate the Hebbian outer product over
            # each sample's rows instead of reading only the first B rows.
            pre, post, paired = _sample_pairing(pre, post, batch_size, layout)
            for b in range(batch_size):
                if paired:
                    pre_b = pre[b]
                    post_b = post[b]
                    outer = (pre_b.T @ post_b).flatten()
                else:
                    pre_b = pre[b].flatten()
                    post_b = post[b].flatten()
                    outer = torch.outer(pre_b, post_b).flatten()

                # Project to fast_weight_dim using fixed random projection
                # (avoids truncation bias that discards informative dimensions)
                proj = self._get_proj_matrix(outer.shape[0], device)
                projected = proj @ outer  # [fast_weight_dim]

                new_fast_weights[b] = (  # ruff: ignore[non-augmented-assignment]
                    new_fast_weights[b]
                    + self._config.learning_rate
                    * self._config.outer_product_scale
                    * projected
                )

        return {"fast_weights": _bound_rows(new_fast_weights)}

    def modulate(
        self,
        activations: list[Tensor] | Tensor,
        psi: dict[str, Tensor],
        layout: ActivationLayout | None = None,
    ) -> list[Tensor] | Tensor:
        """Apply fast weights as additive per-sample modulation.

        Adds the fast weight vector (truncated/padded) to each layer's activations.
        If a layout is provided, uses it to match feature dimensions per layer.
        """
        fast_weights = psi.get("fast_weights")
        if fast_weights is None:
            return activations

        acts = activations if isinstance(activations, list) else [activations]
        modulated: list[Tensor] = []
        # A single settled tensor is the readout, not layer 0: its own feature
        # width is the only shape that can align with its fast weights.
        uses_layout = layout is not None and len(layout.layers) == len(acts)

        for i, a in enumerate(acts):
            # fast_weights: [batch, fw_dim] -> add to feature dim
            fw = fast_weights
            if uses_layout and layout is not None:
                shape = layout.layers[i].feature_shape
                expected_feat_dim = shape[-1] if shape else a.shape[-1]
            else:
                expected_feat_dim = a.shape[-1]

            fw = _fit_features(fw, expected_feat_dim)
            fw = _broadcast_to(fw, a)
            fw = _broadcast_layout(fw, a, layout, i) if uses_layout else fw

            modulated.append(a + fw)

        return modulated if isinstance(activations, list) else modulated[0]


def create_fast_weight_plasticity(config: PlasticityConfig) -> FastWeightPlasticity:
    """Factory to create FastWeightPlasticity from PlasticityConfig.

    Args:
        config: PlasticityConfig with plasticity_type="fast_weights".

    Returns:
        Configured FastWeightPlasticity instance.

    Raises:
        ValueError: If config is not fast_weights type.
    """
    if config.plasticity_type != "fast_weights":
        raise ValueError(f"Expected fast_weights config, got {config.plasticity_type}")

    fast_weight_dim = (
        config.plastic_state_dims.get("fast_weights", 512)
        if config.plastic_state_dims
        else 512
    )
    consolidation = config.consolidation_config or {}

    return FastWeightPlasticity(
        fast_weight_dim=fast_weight_dim,
        decay=knob(consolidation, "decay", 0.9),
        learning_rate=knob(consolidation, "learning_rate", 0.1),
        outer_product_scale=knob(consolidation, "outer_product_scale", 1.0),
    )
