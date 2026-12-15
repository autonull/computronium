"""Closed-form ridge plasticity: ψ computed, not trained.

B1's closed-form pattern generalized to the P-axis (TODO13b W3): a
readout-residual ψ solved in closed form from NUDGED-phase settled
activity — no gradients anywhere, θ bitwise frozen. The law accumulates
ridge sufficient statistics G = Σ HᵀH, C = Σ Hᵀ(onehot(y) − logits)
over episodes and solves M = (G + λI)⁻¹C exactly; modulation adds the
residual correction H@M to the output logits. This is "LoRA without
gradients": instant, forget-free adaptation that backprop structurally
cannot express (backprop must edit θ, which forgets).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

import torch
from torch import Tensor

from computronium.core.identity_card import AlgorithmIdentityCard
from computronium.core.joint.transition import PlasticityPrimitive
from computronium.core.losses import class_one_hot
from computronium.core.plasticity._config import knob

if TYPE_CHECKING:
    from computronium.ontology.geometry import ActivationLayout
    from computronium.state import CompositeState, SystemContext


@dataclass(frozen=True, slots=True)
class ClosedFormRidgeConfig:
    """Ridge regularization relative to G's mean diagonal (scale-free)."""

    ridge_lambda: float = 1e-3


class ClosedFormRidgePlasticity(PlasticityPrimitive):
    """ψ = closed-form ridge readout residual on NUDGED settled activity.

    Declares ``psi_phase = "nudged"`` — the pipeline hands the law the
    target-conditioned settle (the D22 root-cause repair: no ψ law can
    consume a supervision term it is never shown). ``z.activity`` carries
    ``h`` (pre-readout settled stream) and ``target``.
    """

    psi_phase = "nudged"

    IDENTITY_CARD = AlgorithmIdentityCard(
        name="ClosedFormRidgePlasticity",
        reference_equations=(
            "G = Σ H_augᵀH_aug; C = Σ H_augᵀ(onehot(y) − softmax(o)); "
            "M = (G + λ·mean(diag G)·I)⁻¹C; o' = o + H@M + b"
        ),
        deviations_from_literature=(
            "ψ solved in closed form from NUDGED settled activity — no gradients anywhere",
            "bias-augmented ridge (constant column absorbs logit offsets)",
            "no trace decay — statistics accumulate without forgetting",
        ),
        objective_function="ridge fit of one-hot targets minus current readout logits",
        pseudo_gradient_def="none — ψ is a deterministic function of (ψ_{t−1}, activity, target)",
        symmetry_requirements=(
            "G symmetric PSD by construction; solve is exact (torch.linalg.solve)",
        ),
        approximation_parameters=("ridge_lambda=1e-3",),
        validated_limits=(
            "probe-local control/mechanism arm; behavior outside quick-budget CPU probes unvalidated",
        ),
    )

    # Narrowing an invariant attribute is a typing-model limit: the law
    # carries its own config and never widens it back to the protocol's.
    # TODO(W110-2): revisit if `PlasticityPrimitive.config` becomes a
    # read-only property, which would make this override sound.
    config: ClosedFormRidgeConfig  # pyright: ignore[reportIncompatibleVariableOverride]

    def __init__(self, config: ClosedFormRidgeConfig | None = None):
        self.config = (  # pyright: ignore[reportIncompatibleVariableOverride]
            config or ClosedFormRidgeConfig()
        )

    def initial_psi(
        self, context: SystemContext | None, batch_size: int = 1
    ) -> dict[str, Tensor]:
        return {}

    def step(
        self,
        psi: dict[str, Tensor],
        z: CompositeState,
        context: SystemContext,
    ) -> dict[str, Tensor]:
        h = z.activity.get("h")
        target = z.activity.get("target")
        post = z.activity.get("y")
        if not (isinstance(h, Tensor) and isinstance(target, Tensor)):
            return psi
        if not isinstance(post, Tensor):
            return psi
        from computronium.ontology._utils import _align_target_rows

        h = h.detach().float()
        target = _align_target_rows(post, target)
        if (
            target.dim() != 1
            or target.shape[0] != h.shape[0]
            or post.shape[0] != h.shape[0]
        ):
            return psi
        valid = target >= 0
        if not bool(valid.any()):
            return psi
        h = h[valid]
        target = target[valid]
        post = post[valid]
        # Bias-augmented ridge: a constant column absorbs systematic logit
        # offsets (a pure weight-space correction has no intercept).
        ones = torch.ones(h.shape[0], 1, device=h.device, dtype=h.dtype)
        h_aug = torch.cat((h, ones), dim=-1)
        onehot = class_one_hot(target, post)
        residual = onehot - torch.softmax(post.detach().float(), dim=-1)
        g = h_aug.T @ h_aug
        c = h_aug.T @ residual.to(h.device)
        gram = psi.get("gram")
        cross = psi.get("cross")
        gram = g if gram is None else gram + g
        cross = c if cross is None else cross + c
        d = gram.shape[0]
        lam = self.config.ridge_lambda * gram.diagonal().mean().clamp_min(1e-12)
        # The installed torch's `linalg` module ships no stubs, so the
        # solver's return type is unknown to pyright, not to runtime.
        m_aug: Tensor = torch.linalg.solve(  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
            gram + lam * torch.eye(d, device=gram.device), cross
        )
        return {
            "gram": gram,
            "cross": cross,
            "readout_m": m_aug[:-1],
            "readout_b": m_aug[-1],
        }

    def modulate(
        self,
        activations: list[Tensor] | Tensor,
        psi: dict[str, Tensor],
        layout: ActivationLayout | None = None,
    ) -> list[Tensor] | Tensor:
        m = psi.get("readout_m")
        if m is None or not isinstance(activations, list) or len(activations) < 2:
            return activations
        out = list(activations)
        pre = out[-2]
        # Pooled readout: the correction is defined on the pooled node
        # stack the forward fed the head; reduce before projecting so
        # rows match the graph-rowed logits (TODO136 F11).
        pool = layout.pool if layout is not None else None
        if (
            pool is not None
            and pre.shape[0] == pool.index.numel()
            and out[-1].shape[0] == pool.counts.numel()
        ):
            pre = pool.pool(pre)
        corr = pre @ m.to(out[-1].dtype)
        bias = psi.get("readout_b")
        if isinstance(bias, Tensor):
            corr += bias.to(out[-1].dtype)
        out[-1] += corr
        return out


def create_closed_form_ridge_plasticity(
    **kwargs: float,
) -> ClosedFormRidgePlasticity:
    return ClosedFormRidgePlasticity(ClosedFormRidgeConfig(**kwargs))


def closed_form_ridge_from_config(
    config: object,
) -> ClosedFormRidgePlasticity:
    """Instantiate from a ``PlasticityConfig(plasticity_type="closed_form_ridge")``.

    The axis config carries the knob in ``consolidation_config``; this is the
    one adapter from the box's declaration to the law's own config.
    """
    consolidation = cast(
        "dict[str, object]", getattr(config, "consolidation_config", None) or {}
    )
    return ClosedFormRidgePlasticity(
        ClosedFormRidgeConfig(ridge_lambda=knob(consolidation, "ridge_lambda", 1e-3))
    )
