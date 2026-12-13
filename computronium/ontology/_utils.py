"""Shared utilities for ontology layers.

Consolidates common functions used across credit, dynamics, update, and geometry
modules to eliminate duplication.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

import torch
from torch import Tensor

from computronium.core.losses import class_one_hot

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from computronium.ontology.geometry import Geometry, TileBlockGeometry


# ============================================================
# Activation/State Utilities
# ============================================================


def _acts_list(activations: list[Tensor] | Tensor | None) -> list[Tensor]:
    """Normalize activations to a list of layer tensors."""
    if activations is None:
        return []
    if isinstance(activations, list):
        return activations
    return [activations]


def _align_target_rows(out: Tensor, target: Tensor) -> Tensor:
    """Fold sequence-shaped *class-index* targets to match the logits' rows.

    ``TransformerGeometry`` folds the sequence dim into the batch, so LM
    logits are ``[B*T, V]`` while next-token targets stay ``[B, T]``. A
    target whose element count equals the logits' row count is that folded
    token target; class targets ``[B]`` and soft labels keep their shape.

    Only integer targets are class indices. A regression target ``[B, 1]``
    has the same element count as the logits' rows ``[B, 1]`` — folding it
    would turn continuous values into a scatter index (``scatter(): Expected
    dtype int32/int64 for index``) and a one-hot nudge into nonsense.
    """
    if (
        target.dim() > 1
        and not target.is_floating_point()
        and target.numel() == out.shape[0]
    ):
        return target.reshape(-1)
    return target


def _block_transition_acts(
    acts: list[Tensor], geometry: Geometry
) -> TileBlockGeometry | None:
    """The geometry when it declares a block transition table and the settled
    acts align with it (tile meshes, R11.1.4); else None.

    Returning the narrowed geometry rather than a bool is what lets the block
    paths call ``assemble_blocks`` / ``scatter_block_grads`` under the type
    checker instead of behind a repeated ``getattr``.
    """
    from computronium.ontology.geometry import is_tile_block_geometry

    if is_tile_block_geometry(geometry) and len(acts) == geometry.block_act_count:
        return geometry
    return None


# ============================================================
# Weight/Parameter Utilities
# ============================================================


def output_target(y: Tensor, like: Tensor) -> Tensor:
    """The output activity a supervised law trains toward.

    A *class index* target becomes one-hot. A float target of the output's own
    element count is the value itself (a regression target or soft labels), so
    it is returned as the output's shape — the convention the settle nudge
    uses for the same target, applied to the credit laws so a continuous lane
    reads the same target everywhere.
    """
    if y.numel() == like.numel():
        return y.to(like.dtype).reshape(like.shape)
    return class_one_hot(y, like)


def _propagate_targets(
    acts: list[Tensor],
    y: Tensor,
    weight_names: list[str],
    geometry: Geometry,
) -> list[Tensor | None]:
    """Transpose-feedback target propagation: t_L = the output target,
    t_l = t_{l+1} @ W_{l+1}.

    The output target is ``output_target(y, acts[-1])``: one-hot for a class
    index, the value itself for a continuous target. The propagation rule is
    the same map either way — it is a linear transpose walk, not a class
    operation — so the regression lane is the same mechanism, and the
    layer-local delta ``post − t`` is the gradient of its half-squared error
    in both lanes (TODO91 §8, measured 2026-11-14).
    """
    targets: list[Tensor | None] = [None] * len(acts)
    targets[-1] = output_target(y, acts[-1])
    for l in range(min(len(weight_names), len(acts) - 1) - 1, -1, -1):  # ruff: ignore[ambiguous-variable-name]
        nxt = targets[l + 1]
        if nxt is None:
            break
        w = geometry.params[weight_names[l]]
        if nxt.shape[-1] != w.shape[0]:
            # Ragged weight (e.g. tile meshes): the transition contract
            # does not hold — stop propagating rather than crash.
            break
        targets[l] = nxt @ w
    return targets


@dataclass(frozen=True, slots=True)
class PoolContext:
    """Node→graph map of a pooled readout.

    A graph readout reduces its node stack before the head, so the logits are
    graph-sized while the hidden acts are node-sized. Credits that walk the
    stack need the same reduction the forward applied; ``mean`` also selects
    the transpose, because the derivative of a sum pool is a broadcast while
    the derivative of a mean pool divides by the node count.
    """

    index: Tensor
    counts: Tensor
    mean: bool = True

    def pool(self, act: Tensor) -> Tensor:
        """Reduce one node-sized act onto its graphs."""
        acc = act.new_zeros(self.counts.numel(), act.shape[1])
        acc.index_add_(0, self.index, act)
        return acc / self.counts.unsqueeze(1) if self.mean else acc

    def pool_acts(self, acts: list[Tensor]) -> list[Tensor]:
        """Pool every node-sized act; other shapes (the logits) pass through."""
        n_nodes = self.index.numel()
        return [self.pool(a) if a.shape[0] == n_nodes else a for a in acts]

    def share(self, error: Tensor) -> Tensor:
        """Hand a graph-rowed error back to its nodes (the pool transpose)."""
        rows = error[self.index]
        return rows / self.counts[self.index].unsqueeze(1) if self.mean else rows

    def broadcast(self, graph_rows: Tensor) -> Tensor:
        """Copy each graph row to its nodes (target propagation, not a gradient)."""
        return graph_rows[self.index]


def pool_context_of(geometry: Geometry) -> PoolContext | None:
    """The geometry's pooled-readout map, or ``None`` when it does not pool.

    A graph readout reduces its node stack before the head, so the logits are
    graph-sized while the hidden acts are node-sized. The geometry that pools
    advertises the map through ``pool_context()``; every other geometry
    returns ``None`` here (TODO136 F11: settle kernel and credits share this
    one lookup).
    """
    context = getattr(geometry, "pool_context", None)
    if not callable(context):
        return None
    result = context()
    return result if isinstance(result, PoolContext) else None


def _weight_acts(
    weight_names: list[str], acts: list[Tensor], geometry: Geometry
) -> list[tuple[Tensor, Tensor] | None]:
    """(pre, post) activation pair each learnable weight consumes.

    Positional over act transitions: weight i maps acts[i] -> acts[i+1].
    Surplus weights (recurrent self-connections) consume the last hidden
    layer as both pre and post — the correlate the settle kernel itself
    feeds them. Weights whose shape does not match their act-pair widths
    (tile/ragged meshes) map to None — credits emit zeros for them.
    """
    n_trans = len(acts) - 1
    pairs: list[tuple[Tensor, Tensor] | None] = []
    for i, name in enumerate(weight_names):
        w = geometry.params[name]
        if i < n_trans:
            pre, post = acts[i], acts[i + 1]
        elif n_trans >= 1:
            pre = post = acts[n_trans - 1]
        else:
            pairs.append(None)
            continue
        if w.shape[0] == post.shape[-1] and w.shape[1] == pre.shape[-1]:
            pairs.append((pre, post))
        else:
            pairs.append(None)
    return pairs


# ============================================================
# Parameter/Update Utilities
# ============================================================


class UnmatchedWeightNamesError(RuntimeError):
    """No param key satisfied the 'weight'-substring pairing contract."""

    def __init__(self, params: dict[str, Tensor]) -> None:
        super().__init__(
            "apply_pseudo_gradients: no learnable weight names matched "
            "(keys must contain 'weight', ndim 2); a hand-rolled param "
            f"dict like {sorted(params)[:3]} would silently skip every "
            "weight update"
        )


def _learnable_weight_names(params: Mapping[str, Tensor]) -> list[str]:
    """Parameter names that receive pseudo-gradients (2-D weight matrices).

    Credits emit exactly one pseudo-gradient per learnable weight, in this
    order. Biases and other auxiliary parameters never receive gradients
    from the local learning rules.
    """
    return [n for n, p in params.items() if "weight" in n and p.ndim == 2]


def apply_pseudo_gradients(
    params: dict[str, Tensor],
    pseudo_grads: list[Tensor],
    transform: Callable[[str, Tensor, Tensor], Tensor],
    bias_grads: dict[str, Tensor] | None = None,
) -> dict[str, Tensor]:
    """Pair pseudo-gradients with their parameters by learnable-weight order.

    The single choke point for update rules: non-weight parameters pass
    through untouched (fixes the index-pairing crash on bias interleaving),
    surplus gradients are ignored, and gradients are detached — pseudo-
    gradients are consumed as plain values everywhere in this pipeline.

    Args:
        params: Current parameters (name -> tensor).
        pseudo_grads: One pseudo-gradient per learnable weight.
        transform: ``(name, param, grad) -> updated_param`` for matched pairs.
        bias_grads: Optional name-keyed gradients for 1-D bias parameters,
            for credits whose readout trains a bias (LocalContrastive).
            Applied through the same ``transform`` so the update rule's
            lr/momentum/clip semantics cover them; absent means frozen.
    """
    updated = dict(params)
    weight_names = _learnable_weight_names(params)
    if not weight_names and pseudo_grads and any(p.ndim == 2 for p in params.values()):
        raise UnmatchedWeightNamesError(params)
    for name, grad in zip(weight_names, pseudo_grads):
        param = params[name]
        updated[name] = transform(name, param, grad.detach().to(param.device))
    for name, grad in (bias_grads or {}).items():
        param = params[name]
        updated[name] = transform(name, param, grad.detach().to(param.device))
    return updated


# ============================================================
# Deterministic Random Utilities
# ============================================================


def _deterministic_generator(
    name: str, device: torch.device | str = "cpu"
) -> torch.Generator:
    """Create a deterministic generator seeded from a string name."""
    gen = torch.Generator(device=device)
    gen.manual_seed(zlib.crc32(name.encode()))
    return gen


def _fixed_random_matrix(
    name: str,
    rows: int,
    cols: int,
    device: torch.device | str,
    dtype: torch.dtype,
    *,
    orthogonal: bool = False,
    scale: float = 1.0,
) -> Tensor:
    """Create a fixed random matrix deterministically seeded from name."""
    gen = _deterministic_generator(name, device)
    mat = torch.empty(rows, cols, device=device, dtype=torch.float32)
    if orthogonal:
        torch.nn.init.orthogonal_(mat, generator=gen)
    else:
        mat.normal_(generator=gen)
    return mat.to(dtype) * scale


# ============================================================
# Gradient/Update Utilities
# ============================================================


def _clip_grads(grads: list[Tensor], clip: float | None) -> list[Tensor]:
    """Per-parameter gradient clipping."""
    if clip is None or clip <= 0 or not grads:
        return grads
    clipped = []
    for g in grads:
        gn = g.norm()
        if gn > clip:
            clipped.append(g * (clip / (gn + 1e-8)))
        else:
            clipped.append(g)
    return clipped


def _rms_normalize(tensor: Tensor, eps: float = 1e-8) -> Tensor:
    """Normalize tensor to unit RMS."""
    rms = tensor.square().mean().sqrt().add_(eps)
    return tensor / rms


def _spectral_normalize(
    tensor: Tensor, target_norm: float = 1.0, eps: float = 1e-8
) -> Tensor:
    """Normalize tensor to target spectral norm."""
    if tensor.ndim < 2:
        return tensor
    sigma = torch.linalg.matrix_norm(tensor.float(), ord=2)
    if sigma > 0:
        return (tensor.float() * (target_norm / (sigma + eps))).to(tensor.dtype)
    return tensor


# ============================================================
# Normalization Utilities
# ============================================================


def apply_norm(
    grads: list[Tensor],
    mode: str,
    refs: list[Tensor] | None = None,
) -> list[Tensor]:
    """Per-layer normalization of gradient-like tensors.

    Args:
        grads: List of gradient tensors to normalize
        mode: Normalization mode -- "none", "relative", "rms", "beta_adaptive", "spectral"
        refs: Optional reference tensors for relative/beta_adaptive modes

    Returns:
        Normalized gradients (same list structure, zeros stay zeros)
    """
    if mode == "none":
        return grads
    out: list[Tensor] = []
    for i, g in enumerate(grads):
        if not torch.isfinite(g).all():
            # Diverged gradient: pass through untouched (RiemannianOrthogonalUpdate precedent)
            out.append(g)
            continue
        if mode == "spectral":
            if g.ndim < 2:
                out.append(g)
                continue
            radius = torch.linalg.matrix_norm(g, ord=2)
            out.append(g / (radius + 1e-8) if radius > 0 else g)
        elif mode == "rms":
            rms = g.square().mean().sqrt()
            out.append(g / (rms + 1e-8) if rms > 0 else g)
        else:  # "relative" | "beta_adaptive"
            ref = refs[i] if refs is not None and i < len(refs) else None
            if ref is None:
                out.append(g)
                continue
            mag = ref.norm() if mode == "relative" else ref.square().mean().sqrt()
            out.append(g / (mag + 1e-8) if mag > 0 else g)
    return out


# ============================================================
# EMA Utilities
# ============================================================


class _EMANormalizer:
    """Exponential Moving Average normalizer for pseudo-gradients."""

    def __init__(self, beta: float = 0.99) -> None:
        self.beta = beta
        self._ema: dict[str, Tensor] = {}

    def normalize(self, name: str, grad: Tensor) -> Tensor:
        """Update EMA and return normalized gradient."""
        g2 = grad.detach().float() ** 2
        if name not in self._ema:
            self._ema[name] = g2
        else:
            self._ema[name].mul_(self.beta).add_(g2, alpha=1 - self.beta)
        ema_sqrt = self._ema[name].sqrt().add_(1e-8)
        return (grad.float() / ema_sqrt).to(grad.dtype)


# ============================================================
# Configuration Base Class
# ============================================================


class ConfigFactory:
    """Base class for configuration factories with hyperparameter support.

    Provides a standard pattern for:
    - Factory classmethods (e.g., Config.digital(), Config.feedforward())
    - Hyperparameter declaration for sweep/optuna integration
    """

    @classmethod
    def hyperparameters(cls, _primitive_name: str = "") -> dict[str, object]:
        """Hyperparameter ranges owned by this config axis.

        Args:
            primitive_name: The specific primitive name for availability predicates.

        Returns:
            Dictionary mapping parameter name to domain specification.
            Domain spec: {"domain": (min, max, "scale"), "availability": expr, ...}
        """
        raise NotImplementedError


__all__ = [
    "ConfigFactory",
    "PoolContext",
    "_EMANormalizer",
    "_acts_list",
    "_align_target_rows",
    "_block_transition_acts",
    "_clip_grads",
    "_deterministic_generator",
    "_fixed_random_matrix",
    "_learnable_weight_names",
    "_propagate_targets",
    "_rms_normalize",
    "_spectral_normalize",
    "_weight_acts",
    "pool_context_of",
]
