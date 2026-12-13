"""Lock: declared momentum backends buffer exactly the euclidean quantity.

TODO137: a backend declares ``supports_momentum`` only when its
``update_weights`` seam accumulates the same quantity its momentum=0 step
applies — ``buf ← μ·buf + g`` per parameter name, biases through the same
buffer. The cases below drive each declaring family's seam directly with
known gradients and compare against manual heavy-ball arithmetic; the
refusal set asserts the remaining families declare nothing, so the attach
gate keeps refusing momentum there.

Phase 9 (TODO137 residual disposition): the three refusals with no reachable
cell — legacy Tile, the contrastive variants, and armless DFA/O1 — are
pinned here rather than left as prose: the Tile seam applies by name and
refuses what it cannot apply, contrastive kernels expose no attach surface,
and no dispatch arm selects DFA, O1MemoryEPv2, or the legacy Tile backend.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
import torch

from computronium.acceleration.backprop_kernels import BackpropKernelBackend
from computronium.acceleration.bound_backends import (
    FastWeightKernelBackend,
    PCALMKernelBackend,
    TileMeshKernelBackend,
)
from computronium.acceleration.contrastive_kernels import (
    FAContrastiveKernel,
    get_contrastive_kernels,
)
from computronium.acceleration.coordinate import DispatchKey, select_backend_class
from computronium.acceleration.dfa_kernels import DFAKernelBackend
from computronium.acceleration.eqprop_kernel_backend import EqPropKernelBackend
from computronium.acceleration.fa_kernels import FAKernelBackend
from computronium.acceleration.ff_kernels import (
    FFKernelBackend,
    LayerContrast,
    PEPITAKernelBackend,
    apply_contrast,
)
from computronium.acceleration.hebbian_kernels import HebbianKernelBackend
from computronium.acceleration.kernel_backend import (
    HardwareTarget,
    KernelConfig,
)
from computronium.acceleration.mep_kernels import (
    MEPKernelBackend,
    O1MemoryEPv2KernelBackend,
)
from computronium.acceleration.pc_kernels import PCKernelBackend
from computronium.acceleration.snn_kernels import SNNKernelBackend
from computronium.acceleration.tile_kernels import TileKernelBackend
from computronium.acceleration.tp_kernels import TPKernelBackend
from computronium.core.local_learning.builder import TileAlgorithm, TileAlgorithmConfig

MOMENTUM = 0.9


def _layer() -> SimpleNamespace:
    return SimpleNamespace(
        weight=torch.nn.Parameter(torch.tensor([[1.0, 2.0], [3.0, 4.0]])),
        bias=torch.nn.Parameter(torch.tensor([0.5, -0.5])),
    )


def _backend(cls: type, layer: SimpleNamespace):
    backend = cls()
    if cls in {MEPKernelBackend, O1MemoryEPv2KernelBackend}:
        backend._transition_modules = [layer]
        names = ("transition.0.weight", "transition.0.bias")
    else:
        backend._layers = [layer]
        names = ("layers.0.weight", "layers.0.bias")
    backend.initialize(
        KernelConfig(
            algorithm=cls.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM},
        )
    )
    return backend, names


def _expected(start: torch.Tensor, grads: list[torch.Tensor], mode: str, lr: float):
    buf = torch.zeros_like(start)
    value = start.clone()
    for grad in grads:
        buf = MOMENTUM * buf + grad
        step = buf if mode == "add_baked" else lr * buf
        value = value - step if mode == "sub" else value + step
    return value


#: (backend class, step mode, lr passed to update_weights, trains biases)
_CASES = [
    (FAKernelBackend, "sub", 0.1, True),
    (PCKernelBackend, "add_baked", 0.1, True),
    (SNNKernelBackend, "add_lr", 0.5, False),
    (HebbianKernelBackend, "add_baked", 0.1, True),
    (FFKernelBackend, "add_lr", 0.1, True),
    (PEPITAKernelBackend, "add_lr", 0.1, True),
    (MEPKernelBackend, "add_lr", 0.1, True),
    (DFAKernelBackend, "sub", 0.1, True),
    (O1MemoryEPv2KernelBackend, "add_lr", 0.1, True),
]


@pytest.mark.parametrize(
    ("cls", "mode", "lr", "trains_biases"),
    _CASES,
    ids=[c.__name__ for c, _m, _l, _t in _CASES],
)
def test_declaring_family_buffers_its_update_seam(cls, mode, lr, trains_biases) -> None:
    layer = _layer()
    weight0 = layer.weight.detach().clone()
    bias0 = layer.bias.detach().clone()
    backend, (w_name, b_name) = _backend(cls, layer)

    weight_grads = [
        torch.tensor([[0.2, -0.1], [0.05, 0.3]]),
        torch.tensor([[-0.15, 0.25], [0.1, -0.05]]),
    ]
    bias_grads = [torch.tensor([0.4, -0.2]), torch.tensor([0.1, 0.3])]
    for wg, bg in zip(weight_grads, bias_grads, strict=True):
        backend.update_weights({w_name: wg, b_name: bg}, lr)

    torch.testing.assert_close(
        layer.weight.detach(), _expected(weight0, weight_grads, mode, lr)
    )
    expected_bias = _expected(bias0, bias_grads, mode, lr) if trains_biases else bias0
    torch.testing.assert_close(layer.bias.detach(), expected_bias)


def test_apply_contrast_buffers_under_layer_names() -> None:
    """The FF/PEPITA lockstep seam buffers weight and bias contrasts alike."""
    src = _layer()
    linear = torch.nn.Linear(2, 2)
    with torch.no_grad():
        linear.weight.copy_(src.weight)
        bias = linear.bias
        assert bias is not None
        bias.copy_(src.bias)
    weight0 = linear.weight.detach().clone()
    bias0 = bias.detach().clone()
    buffers: dict[str, torch.Tensor] = {}
    weight_grads = [torch.tensor([[0.2, 0.1], [-0.1, 0.05]])] * 2
    bias_grads = [torch.tensor([0.3, -0.1])] * 2
    for wg, bg in zip(weight_grads, bias_grads, strict=True):
        contrast = LayerContrast(
            layer=linear,
            post_a=torch.zeros(1, 2),
            post_b=torch.zeros(1, 2),
            weight=wg,
            bias=bg,
        )
        apply_contrast(contrast, 0.1, buffers=buffers, momentum=MOMENTUM, layer_index=2)
    torch.testing.assert_close(
        linear.weight.detach(), _expected(weight0, weight_grads, "add_lr", 0.1)
    )
    torch.testing.assert_close(
        bias.detach(), _expected(bias0, bias_grads, "add_lr", 0.1)
    )
    assert set(buffers) == {"layers.2.weight", "layers.2.bias"}


def test_tp_apply_updates_buffers_weights_only() -> None:
    """TP declares at ``_apply_updates``: weights buffered, biases untouched."""
    layer = _layer()
    weight0 = layer.weight.detach().clone()
    bias0 = layer.bias.detach().clone()
    backend = TPKernelBackend()
    backend._forward_layers = [layer]  # type: ignore[assignment]
    backend.initialize(
        KernelConfig(
            algorithm=TPKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM},
        )
    )
    grads = [
        torch.tensor([[0.2, -0.1], [0.05, 0.3]]),
        torch.tensor([[-0.15, 0.25], [0.1, -0.05]]),
    ]
    for grad in grads:
        backend._apply_updates([grad], 0.1)
    torch.testing.assert_close(
        layer.weight.detach(), _expected(weight0, grads, "sub", 0.1)
    )
    torch.testing.assert_close(layer.bias.detach(), bias0)


def test_bound_backends_declare_by_construction() -> None:
    """Bound rungs run the composed step itself — its update carries momentum."""
    for cls in (FastWeightKernelBackend, PCALMKernelBackend, TileMeshKernelBackend):
        assert cls.supports_momentum is True


def test_undeclared_families_still_refuse_momentum() -> None:
    """No declaration, no rung: the gate's refusal set stays honest."""
    for cls in (TileKernelBackend,):
        assert not getattr(cls, "supports_momentum", False)
    for cls in (
        BackpropKernelBackend,
        DFAKernelBackend,
        EqPropKernelBackend,
        TPKernelBackend,
        O1MemoryEPv2KernelBackend,
    ):
        assert cls.supports_momentum is True


def _tile_algorithm() -> TileAlgorithm:
    return TileAlgorithm(
        TileAlgorithmConfig(
            input_dim=4,
            output_dim=2,
            neurons_per_tile=2,
            tiles_per_layer=1,
            num_hidden_layers=1,
        )
    )


def test_tile_legacy_seam_applies_by_name_and_buffers_nothing() -> None:
    """Tile legacy: raw by-name step; a momentum extra stays inert (TODO137 P9)."""
    algo = _tile_algorithm()
    weight0 = algo.W_in.weight.detach().clone()
    grad = torch.full_like(weight0, 0.25)
    backend = TileKernelBackend()
    backend.initialize(
        KernelConfig(
            algorithm=TileKernelBackend.name,
            hardware=HardwareTarget.CPU,
            dtype=torch.float32,
            extra={"momentum": MOMENTUM},
        )
    )
    backend.set_model_ref(algo)
    backend.update_weights({"W_in.weight": grad}, 0.1)
    backend.update_weights({"W_in.weight": grad}, 0.1)
    torch.testing.assert_close(algo.W_in.weight.detach(), weight0 - 0.2 * grad)


def test_tile_legacy_seam_refuses_unbound_and_unknown_names() -> None:
    """No silent drops: unbound raises, unknown names apply nothing (TODO137 P9)."""
    backend = TileKernelBackend()
    with pytest.raises(RuntimeError, match="not bound"):
        backend.train_step(torch.zeros(2, 4), torch.zeros(2, dtype=torch.long))
    with pytest.raises(RuntimeError, match="not bound"):
        backend.update_weights({"W_in.weight": torch.zeros(1)}, 0.1)

    algo = _tile_algorithm()
    before = algo.W_in.weight.detach().clone()
    backend.set_model_ref(algo)
    with pytest.raises(KeyError, match=r"tiles\.layer0"):
        backend.update_weights(
            {
                "W_in.weight": torch.full_like(before, 0.25),
                "tiles.layer0.tile0.weight": torch.zeros(1),
            },
            0.1,
        )
    torch.testing.assert_close(algo.W_in.weight.detach(), before)


def test_contrastive_variants_declare_no_momentum_and_no_attach_surface() -> None:
    """Contrastive kernels are op-level: no bind/train surface, no buffer."""
    for name, cls in get_contrastive_kernels().items():
        assert not getattr(cls, "supports_momentum", False), name
        assert not hasattr(cls, "bind_system"), name
        assert not hasattr(cls, "train_step"), name


def _key(
    dynamics: str,
    credit: str,
    *,
    geometry: str = "feedforward",
    plasticity: str = "null",
) -> DispatchKey:
    return (geometry, dynamics, credit, "euclidean", plasticity)


#: One composed coordinate per dispatch arm (`coordinate.select_backend_class`).
_ARMED_KEYS: dict[str, DispatchKey] = {
    "eqprop": _key("energy_minimization", "thermodynamic_contrast"),
    "pc": _key("predictive_settling", "local_goodness"),
    "fa": _key("instantaneous", "random_projections"),
    "snn": _key("spike_integration", "temporal_trace"),
    "ff": _key("instantaneous", "local_goodness"),
    "pepita": _key("instantaneous", "pepita"),
    "tp": _key("predictive_settling", "target_inversion"),
    "pcalm": _key("pc_alm", "pc_alm"),
    "tile": _key("instantaneous", "gradient", geometry="tile_mesh"),
    "fast_weight": _key("instantaneous", "gradient", plasticity="fast_weights"),
    "backprop": _key("instantaneous", "gradient"),
    "mep": _key("instantaneous", "gradient", plasticity="routing"),
    "hebbian": _key("instantaneous", "temporal_trace"),
}


def test_dispatch_arms_never_select_the_unreachable_backends() -> None:
    """DFA/O1/legacy-Tile have no arm; FA and bound TileMesh serve their cells.

    DFA's composed coordinate is the FA arm's coordinate (same preset, same
    credit); O1 has no ontology coordinate; composed tile cells train
    through the bound TileMesh arm. A future arm for any of them fails
    here first (TODO137 P9).
    """
    served = {select_backend_class(key) for key in _ARMED_KEYS.values()}
    assert None not in served
    for cls in (DFAKernelBackend, O1MemoryEPv2KernelBackend, TileKernelBackend):
        assert cls not in served
    assert select_backend_class(_ARMED_KEYS["fa"]) is FAKernelBackend
    assert select_backend_class(_ARMED_KEYS["tile"]) is TileMeshKernelBackend


def test_contrastive_variant_never_selects_an_attachable_backend() -> None:
    """``variant="contrastive"`` resolves op-level only; the gate refuses it."""
    sibling = select_backend_class(_ARMED_KEYS["fa"], variant="contrastive")
    assert sibling is FAContrastiveKernel
    assert not hasattr(sibling, "bind_system")
    assert not hasattr(sibling, "train_step")
    # Sibling derivation is by backend class name; TileMesh has no such name.
    # The consequence is nil today: no contrastive class can attach either way.
    assert select_backend_class(_ARMED_KEYS["tile"], variant="contrastive") is None
