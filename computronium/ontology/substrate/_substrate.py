"""Layer 1: Substrate — Physical State Space Constraints."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Protocol, runtime_checkable

import torch
from torch import Tensor

from computronium.ontology.substrate.energy import (
    estimate_analog_energy,
    estimate_complex_energy,
    estimate_digital_energy,
    estimate_memristive_energy,
    estimate_neuromorphic_energy,
    estimate_optical_energy,
    estimate_quantized_energy,
    estimate_quantum_energy,
    estimate_sparse_energy,
    estimate_ternary_energy,
    extract_layer_shapes,
)

if TYPE_CHECKING:
    from collections.abc import Callable

# ============================================================
# Substrate Type and Configuration
# ============================================================


class SubstrateType(StrEnum):
    """Physical substrate family declared by a SubstrateConfig.

    The explicit discriminator for substrate class selection — precision
    alone is ambiguous (analog is "float32" too).
    """

    DIGITAL = "digital"
    ANALOG = "analog"
    MEMRISTIVE = "memristive"
    NEUROMORPHIC = "neuromorphic"
    SPARSE = "sparse"
    TERNARY = "ternary"
    OPTICAL = "optical"
    QUANTUM = "quantum"
    NOISY = "noisy"


#: The declared ``sparsity`` domain. One tuple: ``hyperparameters()`` reads it
#: for the ladder and ``SystemConfig.validate`` reads it for the refusal, so
#: the range and its enforcement cannot drift apart.
SPARSITY_DOMAIN: Final[tuple[float, float]] = (0.0, 0.99)


@dataclass(frozen=True, slots=True)
class SubstrateConfig:
    """Configuration for a physical substrate.

    Attributes:
        precision: Numeric precision ("float32", "float16", "bfloat16",
            "int8", "int4", "binary")
        noise_level: Standard deviation of additive state noise
        weight_bounds: Optional (min, max) bounds applied by the substrate
            (the per-device conductance range for memristive devices)
        sparsity: Target sparsity ratio [0, 1]
        device: Target device ("cpu", "cuda", "mps", "fpga", "analog",
            "optical")
        _complex_emulated: Internal flag marking float32 complex emulation
    """

    precision: str
    noise_level: float
    weight_bounds: tuple[float, float] | None
    sparsity: float
    device: str
    substrate_type: SubstrateType = SubstrateType.DIGITAL
    _complex_emulated: bool = False

    @classmethod
    def digital(
        cls,
        *,
        precision: str = "float32",
        noise_level: float = 0.0,
        weight_bounds: tuple[float, float] | None = None,
        sparsity: float = 0.0,
        device: str = "cpu",
    ) -> SubstrateConfig:
        return cls(
            substrate_type=SubstrateType.DIGITAL,
            precision=precision,
            noise_level=noise_level,
            weight_bounds=weight_bounds,
            sparsity=sparsity,
            device=device,
        )

    @classmethod
    def analog(
        cls,
        *,
        noise_level: float = 0.1,
        device: str = "cpu",
    ) -> SubstrateConfig:
        return cls(
            substrate_type=SubstrateType.ANALOG,
            precision="float32",
            noise_level=noise_level,
            weight_bounds=(-1.0, 1.0),
            sparsity=0.0,
            device=device,
        )

    @classmethod
    def memristive(
        cls,
        *,
        noise_level: float = 0.05,
        device: str = "cpu",
    ) -> SubstrateConfig:
        return cls(
            substrate_type=SubstrateType.MEMRISTIVE,
            precision="int8",
            noise_level=noise_level,
            weight_bounds=(0.0, 1.0),
            sparsity=0.1,
            device=device,
        )

    @classmethod
    def neuromorphic(
        cls,
        *,
        noise_level: float = 0.01,
        sparsity: float = 0.0,
        device: str = "cpu",
    ) -> SubstrateConfig:
        return cls(
            substrate_type=SubstrateType.NEUROMORPHIC,
            precision="float16",
            noise_level=noise_level,
            sparsity=sparsity,
            weight_bounds=None,
            device=device,
        )

    @classmethod
    def optical(
        cls,
        *,
        noise_level: float = 0.01,
        device: str = "cpu",
    ) -> SubstrateConfig:
        return cls(
            substrate_type=SubstrateType.OPTICAL,
            precision="float32",
            noise_level=noise_level,
            weight_bounds=None,
            sparsity=0.0,
            device=device,
        )

    @classmethod
    def quantum(
        cls,
        *,
        noise_level: float = 0.02,
        device: str = "cpu",
    ) -> SubstrateConfig:
        return cls(
            substrate_type=SubstrateType.QUANTUM,
            precision="complex64",
            noise_level=noise_level,
            weight_bounds=None,
            sparsity=0.0,
            device=device,
        )

    @classmethod
    def complex(
        cls,
        *,
        noise_level: float = 0.0,
        weight_bounds: tuple[float, float] | None = None,
        sparsity: float = 0.0,
        device: str = "cpu",
    ) -> SubstrateConfig:
        """Complex-valued substrate for holomorphic networks.

        Uses float32 emulation (real/imag channels) for efficient GPU execution
        with Triton-accelerated complex ops (matmul, tanh, conjugate transpose).
        """
        return cls(
            substrate_type=SubstrateType.DIGITAL,
            precision="float32",
            noise_level=noise_level,
            weight_bounds=weight_bounds,
            sparsity=sparsity,
            device=device,
            _complex_emulated=True,
        )

    @classmethod
    def sparse(
        cls,
        *,
        sparsity: float = 0.5,
        noise_level: float = 0.0,
        precision: str = "float32",
        weight_bounds: tuple[float, float] | None = (-1.0, 1.0),
        device: str = "cpu",
    ) -> SubstrateConfig:
        """Sparse substrate with dynamic sparsity masks.

        Supports unstructured, N:M structured, block, and channel-wise sparsity
        with efficient sparse matmul where available.
        """
        return cls(
            substrate_type=SubstrateType.SPARSE,
            precision=precision,
            noise_level=noise_level,
            weight_bounds=weight_bounds,
            sparsity=sparsity,
            device=device,
        )

    @classmethod
    def ternary(
        cls,
        *,
        noise_level: float = 0.0,
        weight_bounds: tuple[float, float] | None = (-1.0, 1.0),
        device: str = "cpu",
    ) -> SubstrateConfig:
        """Ternary substrate with STE-based quantization.

        Weights quantized to {-α, 0, +α} with Straight-Through Estimator
        for gradient backpropagation through the quantization function.
        """
        return cls(
            substrate_type=SubstrateType.TERNARY,
            precision="float32",  # Latent weights stay float32
            noise_level=noise_level,
            weight_bounds=weight_bounds,
            sparsity=0.0,  # Sparsity emerges from thresholding
            device=device,
        )

    @classmethod
    def noisy(
        cls,
        *,
        noise_level: float = 0.05,
        precision: str = "float32",
        device: str = "cpu",
    ) -> SubstrateConfig:
        """The digital substrate configured with additive state noise.

        An axis row of its own because a noisy substrate is a different
        apparatus from an exact one: zero noise recovers ``digital``, so the
        knob is the row's default, not a second implementation.
        """
        return cls(
            substrate_type=SubstrateType.NOISY,
            precision=precision,
            noise_level=noise_level,
            weight_bounds=None,
            sparsity=0.0,
            device=device,
        )

    @classmethod
    def hyperparameters(cls, _primitive_name: str = "") -> dict[str, object]:
        """Hyperparameter ranges owned by the substrate axis.

        Args:
            primitive_name: The specific substrate primitive name for availability predicates.
        """
        return {
            # The axis's ladder: the substrate's own noise, from none (the
            # digital reference) to full. Linear, because a log ladder from 0
            # emits five zeros and optuna refuses ``log=True`` at lo=0.
            "noise_level": {"domain": (0.0, 1.0, "linear"), "primary": True},
            "sparsity": {"domain": (*SPARSITY_DOMAIN, "linear")},
            "precision": {"domain": ["float32", "float16", "bfloat16", "int8", "int4"]},
            # Structural: the run chooses its device, not the search.
            "device": {"domain": ["cpu", "cuda", "mps", "fpga"], "kind": "structural"},
        }


# ============================================================
# Substrate Protocol
# ============================================================


@runtime_checkable
class Substrate(Protocol):
    """Physical substrate constraints on weights and activations.

    Defines the physical medium: precision, noise profiles, locality constraints,
    and hardware-specific forward/weight update operators.

    Every computronium system runs on a substrate. The substrate injects
    physically accurate noise, enforces weight constraints (e.g. positivity,
    bounded conductance), and provides the forward operator that the Geometry
    layer routes through.
    """

    config: SubstrateConfig

    @abstractmethod
    def quantize_weights(self, w: Tensor) -> Tensor:
        """Apply substrate-specific weight quantization/clamping."""
        ...

    @abstractmethod
    def inject_state_noise(self, s: Tensor) -> Tensor:
        """Inject substrate-appropriate noise into state tensor."""
        ...

    @abstractmethod
    def get_forward_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        """Return the substrate's forward operator: (input, weights) -> output.

        This operator encodes the physics of the substrate (e.g. Kirchhoff's
        laws for crossbars, phase interference for photonic, vesicle release
        for biological).
        """
        ...

    @abstractmethod
    def get_weight_update_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        """Return the substrate's weight update operator.

        (pseudo_grad, current_w) -> ΔW. Encodes how the substrate physically
        modifies weights (e.g. pulse-based conductance change for memristors,
        phase shift for photonic).
        """
        ...

    @abstractmethod
    def initial_state(self, x: Tensor) -> Tensor:
        """Create initial state for given input on this substrate."""
        ...

    @abstractmethod
    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy consumption for a forward pass and weight update.

        Args:
            input_shape: Shape of input tensor (e.g., (batch, in_features))
            weight_shape: Shape of weight tensor (e.g., (out_features, in_features))
            batch_size: Number of samples per batch
            num_layers: Number of layers using this substrate

        Returns:
            Dictionary with energy estimates in joules:
            - "forward_energy_per_batch": Energy for one forward pass
            - "update_energy_per_batch": Energy for one weight update
            - "total_energy_per_step": Forward + update energy per step
            - "energy_per_sample": Total energy per sample
        """
        ...


# ============================================================
# Default/Reference Substrate Implementations
# ============================================================


class DigitalSubstrate:
    """Reference substrate: infinite precision, continuous time, no noise."""

    def __init__(self, config: SubstrateConfig | None = None):
        self.config = config or SubstrateConfig.digital()
        # Pre-compute precision dtype for forward operator (C5: move validation/conversion out of hot path)
        self._forward_dtype = self._dtype_from_precision(self.config.precision)

    def _dtype_from_precision(self, precision: str) -> torch.dtype:
        """Convert precision string to torch dtype."""
        return {
            "float32": torch.float32,
            "float16": torch.float16,
            "bfloat16": torch.bfloat16,
            "int8": torch.int8,
            "int4": torch.int8,
            "binary": torch.bool,
        }.get(precision, torch.get_default_dtype())

    def _to_precision(self, tensor: Tensor) -> Tensor:
        """Convert tensor to the configured precision (for weight quantization).

        Preserves complex dtypes - only converts real dtypes.
        """
        if tensor.is_complex():
            return tensor
        if tensor.dtype != self._forward_dtype:
            return tensor.to(self._forward_dtype)
        return tensor

    def quantize_weights(self, w: Tensor) -> Tensor:
        return self._to_precision(w)

    def inject_state_noise(self, s: Tensor) -> Tensor:
        return self._to_precision(s)

    def get_forward_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        """Return the substrate's forward operator with pre-bound dtype (C5)."""
        dtype = self._forward_dtype

        def forward(x: Tensor, w: Tensor) -> Tensor:
            # Preserve complex dtypes
            if x.is_complex() or w.is_complex():
                return x @ w.T
            if x.dtype != dtype:
                x = x.to(dtype)
            if w.dtype != dtype:
                w = w.to(dtype)
            return (x @ w.T).to(dtype)

        return forward

    def get_weight_update_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def update(grad: Tensor, w: Tensor) -> Tensor:
            grad = self._to_precision(grad)
            return self._to_precision(grad)

        return update

    def initial_state(self, x: Tensor) -> Tensor:
        return self._to_precision(x)

    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy for digital substrate (GPU/CPU).

        Uses typical MAC energy: ~1 pJ/MAC for FP32 on modern GPUs.
        """
        shapes = extract_layer_shapes(input_shape, weight_shape, num_layers)
        return estimate_digital_energy(shapes)._asdict()


class AnalogSubstrate:
    """Analog substrate with additive noise and weight bounds."""

    def __init__(self, config: SubstrateConfig | None = None):
        self.config = config or SubstrateConfig.analog()

    def quantize_weights(self, w: Tensor) -> Tensor:
        if self.config.weight_bounds is not None:
            w = w.clamp(*self.config.weight_bounds)
        return w

    def inject_state_noise(self, s: Tensor) -> Tensor:
        if self.config.noise_level > 0:
            noise = torch.randn_like(s) * self.config.noise_level
            return s + noise
        return s

    def get_forward_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def forward(x: Tensor, w: Tensor) -> Tensor:
            x = self.inject_state_noise(x)
            w = self.quantize_weights(w)
            return x @ w.T

        return forward

    def get_weight_update_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def update(grad: Tensor, w: Tensor) -> Tensor:
            return self.quantize_weights(grad)

        return update

    def initial_state(self, x: Tensor) -> Tensor:
        return self.inject_state_noise(x)

    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy for analog substrate.

        Analog MAC: ~0.1 pJ/MAC (10x more efficient than digital)
        Plus ADC/DAC overhead.
        """
        shapes = extract_layer_shapes(input_shape, weight_shape, num_layers)
        return estimate_analog_energy(shapes)._asdict()


class MemristiveSubstrate:
    """Memristive crossbar substrate with differential-pair conductances.

    A signed weight W is realized as a device pair: each device's
    conductance is non-negative and bounded by the configured range
    (``weight_bounds``), quantized to the configured precision (int8 ->
    256 levels, straight-through estimator on the backward pass), and the
    forward product uses the pair difference, so the effective weight
    range is symmetric while every physical device stays positive-bounded.
    """

    _CONDUCTANCE_LEVELS = {"int4": 15, "int8": 255}  # ruff: ignore[mutable-class-default]

    def __init__(self, config: SubstrateConfig | None = None):
        self.config = config or SubstrateConfig.memristive()

    def _quantize_conductance(self, g: Tensor) -> Tensor:
        if self.config.weight_bounds is None:
            return g
        g_min, g_max = self.config.weight_bounds
        levels = self._CONDUCTANCE_LEVELS.get(self.config.precision)
        if levels is None:
            return g
        scale = g_max - g_min
        g_q = g_min + torch.round((g - g_min) / scale * levels) * scale / levels
        # STE: forward quantized, backward identity
        return g_q.detach() + (g - g.detach())

    def quantize_weights(self, w: Tensor) -> Tensor:
        """Map weights to device conductances in the configured range."""
        if self.config.weight_bounds is not None:
            w = self._quantize_conductance(w.clamp(*self.config.weight_bounds))
        return w

    def conductance_pair(self, w: Tensor) -> tuple[Tensor, Tensor]:
        """Differential pair (g+, g-) realizing the signed weight W."""
        if self.config.weight_bounds is None:
            return w, torch.zeros_like(w)
        return self.quantize_weights(w), self.quantize_weights(-w)

    def inject_state_noise(self, s: Tensor) -> Tensor:
        if self.config.noise_level > 0:
            noise = torch.randn_like(s) * self.config.noise_level
            return s + noise
        return s

    def get_forward_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def forward(x: Tensor, w: Tensor) -> Tensor:
            x = self.inject_state_noise(x)
            g_plus, g_minus = self.conductance_pair(w)
            return x @ (g_plus - g_minus).T

        return forward

    def get_weight_update_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def update(grad: Tensor, w: Tensor) -> Tensor:
            # Memristive update: conductance change proportional to voltage
            return self.quantize_weights(grad)

        return update

    def initial_state(self, x: Tensor) -> Tensor:
        return self.inject_state_noise(x)

    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy for memristive crossbar.

        Memristive MAC: ~1 fJ/MAC (1000x more efficient than digital)
        Includes IR drop and conductance programming energy.
        """
        shapes = extract_layer_shapes(input_shape, weight_shape, num_layers)
        return estimate_memristive_energy(shapes)._asdict()


class NeuromorphicSubstrate:
    """Neuromorphic substrate: low precision, additive state noise, and
    functional spike dropout — the state is thinned to the active spike set
    (each element survives with probability ``1 - sparsity``), keyed off the
    ambient seeded stream so paired draws cancel in diffs (C9 passivity)."""

    def __init__(self, config: SubstrateConfig | None = None):
        self.config = config or SubstrateConfig.neuromorphic()

    def quantize_weights(self, w: Tensor) -> Tensor:
        if self.config.weight_bounds is not None:
            w = w.clamp(*self.config.weight_bounds)
        return w

    def inject_state_noise(self, s: Tensor) -> Tensor:
        if self.config.noise_level > 0:
            s = s + torch.randn_like(s) * self.config.noise_level  # ruff: ignore[non-augmented-assignment]
        if self.config.sparsity > 0:
            s = s * (torch.rand_like(s) >= self.config.sparsity)  # ruff: ignore[non-augmented-assignment]
        return s

    def get_forward_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def forward(x: Tensor, w: Tensor) -> Tensor:
            x = self.inject_state_noise(x)
            w = self.quantize_weights(w)
            return x @ w.T

        return forward

    def get_weight_update_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def update(grad: Tensor, w: Tensor) -> Tensor:
            return self.quantize_weights(grad)

        return update

    def initial_state(self, x: Tensor) -> Tensor:
        return self.inject_state_noise(x)

    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy for neuromorphic substrate.

        Neuromorphic MAC: ~0.01 pJ/MAC (event-driven, sparse)
        Spike processing energy proportional to spike rate.
        """
        shapes = extract_layer_shapes(input_shape, weight_shape, num_layers)
        sparsity = self.config.sparsity if self.config.sparsity else 0.5
        return estimate_neuromorphic_energy(shapes, sparsity=sparsity)._asdict()


class OpticalSubstrate:
    """Photonic/optical substrate with phase interference."""

    def __init__(self, config: SubstrateConfig | None = None):
        self.config = config or SubstrateConfig.optical()

    def quantize_weights(self, w: Tensor) -> Tensor:
        if self.config.weight_bounds is not None:
            w = w.clamp(*self.config.weight_bounds)
        return w

    def inject_state_noise(self, s: Tensor) -> Tensor:
        if self.config.noise_level > 0:
            noise = torch.randn_like(s) * self.config.noise_level
            return s + noise
        return s

    def get_forward_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def forward(x: Tensor, w: Tensor) -> Tensor:
            x = self.inject_state_noise(x)
            w = self.quantize_weights(w)
            # Optical: coherent interference (amplitude + phase)
            return x @ w.T

        return forward

    def get_weight_update_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def update(grad: Tensor, w: Tensor) -> Tensor:
            return self.quantize_weights(grad)

        return update

    def initial_state(self, x: Tensor) -> Tensor:
        return self.inject_state_noise(x)

    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy for optical/photonic substrate.

        Optical MAC: ~0.1 fJ/MAC (passive interference)
        Phase shifter tuning energy: ~10 fJ per phase shifter
        Laser power overhead.
        """
        shapes = extract_layer_shapes(input_shape, weight_shape, num_layers)
        return estimate_optical_energy(shapes)._asdict()


class QuantumSubstrate:
    """Quantum substrate with complex-valued state space."""

    def __init__(self, config: SubstrateConfig | None = None):
        self.config = config or SubstrateConfig.quantum()

    def quantize_weights(self, w: Tensor) -> Tensor:
        if self.config.weight_bounds is not None:
            w = w.clamp(*self.config.weight_bounds)
        return w

    def inject_state_noise(self, s: Tensor) -> Tensor:
        if self.config.noise_level > 0:
            noise = torch.randn_like(s) * self.config.noise_level
            return s + noise
        return s

    def get_forward_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def forward(x: Tensor, w: Tensor) -> Tensor:
            x = self.inject_state_noise(x)
            w = self.quantize_weights(w)
            return x @ w.T

        return forward

    def get_weight_update_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def update(grad: Tensor, w: Tensor) -> Tensor:
            return self.quantize_weights(grad)

        return update

    def initial_state(self, x: Tensor) -> Tensor:
        return self.inject_state_noise(x)

    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy for quantum substrate.

        Quantum operations: gate energy ~1 aJ per gate (superconducting)
        Qubit control/readout: ~1 pJ per qubit
        Error correction overhead: 10-100x
        """
        shapes = extract_layer_shapes(input_shape, weight_shape, num_layers)
        return estimate_quantum_energy(shapes)._asdict()


class ComplexSubstrate:
    """Complex-valued substrate (emulated via real/imag channels)."""

    def __init__(self, config: SubstrateConfig | None = None):
        self.config = config or SubstrateConfig.complex()

    def _to_complex(self, tensor: Tensor) -> Tensor:
        """Convert real/imag pair to complex tensor."""
        # Assumes last dimension is 2 (real, imag)
        if tensor.shape[-1] == 2:
            return torch.view_as_complex(tensor)
        return tensor.to(torch.complex64)

    def _from_complex(self, tensor: Tensor) -> Tensor:
        """Convert complex tensor to real/imag pair."""
        if tensor.dtype.is_complex:
            return torch.view_as_real(tensor)
        return tensor

    def quantize_weights(self, w: Tensor) -> Tensor:
        if self.config.weight_bounds is not None:
            w = w.clamp(*self.config.weight_bounds)
        return w

    def inject_state_noise(self, s: Tensor) -> Tensor:
        if self.config.noise_level > 0:
            noise = torch.randn_like(s) * self.config.noise_level
            return s + noise
        return s

    def get_forward_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def forward(x: Tensor, w: Tensor) -> Tensor:
            x = self.inject_state_noise(x)
            w = self.quantize_weights(w)
            # Complex matmul: (a+bi)(c+di) = (ac-bd) + (ad+bc)i
            # For real weights (imag=0), use the real tensors directly for
            # bitwise match with digital substrate.
            x_c = self._to_complex(x)
            w_c = self._to_complex(w)
            # If weights are purely real (imag == 0), use real matmul on
            # the original real tensors for bitwise match with digital substrate.
            if w_c.dtype.is_complex and torch.all(w_c.imag == 0):
                return x @ w.T
            out_c = x_c @ w_c.conj().T  # Conjugate transpose for Hermitian
            return out_c.real

        return forward

    def get_weight_update_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def update(grad: Tensor, w: Tensor) -> Tensor:
            return self.quantize_weights(grad)

        return update

    def initial_state(self, x: Tensor) -> Tensor:
        return self.inject_state_noise(x)

    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy for complex-valued substrate (emulated).

        Complex MAC: 4x real MACs (2 multiplies + 2 adds per complex multiply)
        Emulated on digital hardware: 4x digital energy.
        """
        shapes = extract_layer_shapes(input_shape, weight_shape, num_layers)
        return estimate_complex_energy(shapes)._asdict()


class SparseSubstrate:
    """Sparse substrate with dynamic sparsity masks.

    ``sparsity`` is a structural constraint, so it has to reach the forward
    path: a sparse substrate whose forward is a dense matmul is the digital
    substrate under another name (identical loss curves, seed for seed). The
    mask keeps the largest ``1 - sparsity`` fraction of each weight tensor by
    magnitude — the standard dynamic (magnitude) pruning rule — and is recomputed
    per forward, so pruned weights regrow when they become the largest again.
    """

    def __init__(self, config: SubstrateConfig | None = None):
        self.config = config or SubstrateConfig.sparse()

    def quantize_weights(self, w: Tensor) -> Tensor:
        if self.config.weight_bounds is not None:
            w = w.clamp(*self.config.weight_bounds)
        return w

    def prune_weights(self, w: Tensor) -> Tensor:
        """Zero all but the largest ``1 - sparsity`` fraction of ``w``.

        A fully pruned tensor still multiplies by its zero mask: the product
        stays in the autograd graph, so a reachability check reads the weight
        as reachable with zero gradient instead of detached (measured
        2026-12-15: a hidden width-1 layer at sparsity 0.5 rounded to keep 0
        and ``zeros_like`` severed the graph, failing the gradient credit).
        """
        sparsity = self.config.sparsity
        if not sparsity or sparsity <= 0:
            return w
        flat = w.detach().abs().flatten()
        keep = min(flat.numel(), max(0, round(flat.numel() * (1.0 - sparsity))))
        if keep >= flat.numel():
            return w
        mask = torch.zeros(flat.numel(), dtype=w.dtype, device=w.device)
        if keep > 0:
            mask[torch.topk(flat, keep).indices] = 1
        return w * mask.view(w.shape)

    def inject_state_noise(self, s: Tensor) -> Tensor:
        if self.config.noise_level > 0:
            noise = torch.randn_like(s) * self.config.noise_level
            return s + noise
        return s

    def get_forward_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def forward(x: Tensor, w: Tensor) -> Tensor:
            x = self.inject_state_noise(x)
            w = self.prune_weights(self.quantize_weights(w))
            return x @ w.T

        return forward

    def get_weight_update_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def update(grad: Tensor, w: Tensor) -> Tensor:
            return self.quantize_weights(grad)

        return update

    def initial_state(self, x: Tensor) -> Tensor:
        return self.inject_state_noise(x)

    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy for sparse substrate.

        Sparse MAC: only non-zero elements computed
        Sparsity reduces MACs proportionally.
        Overhead for sparse indexing.
        """
        shapes = extract_layer_shapes(input_shape, weight_shape, num_layers)
        sparsity = self.config.sparsity if self.config.sparsity else 0.9
        return estimate_sparse_energy(shapes, sparsity=sparsity)._asdict()


class TernarySubstrate:
    """Ternary substrate with STE-based quantization to {-α, 0, +α}."""

    def __init__(self, config: SubstrateConfig | None = None):
        self.config = config or SubstrateConfig.ternary()

    def quantize_weights(self, w: Tensor) -> Tensor:
        # STE ternary quantization with TWN-style scaling (Li et al., 2016)
        # During forward: quantize; during backward: pass-through gradient
        if self.config.weight_bounds is not None:
            max_val = self.config.weight_bounds[1]
            # TWN ternary quantization: threshold at 0.7 * E[|w|]
            # Scale non-zero weights by their mean magnitude
            w_abs_mean = w.abs().mean()
            threshold = 0.7 * w_abs_mean
            # Compute scaling factor for non-zero weights
            mask = w.abs() > threshold
            alpha = w[mask].abs().mean() if mask.any() else max_val
            alpha = min(alpha, max_val)
            # Quantize: sign(w) * alpha for |w| > threshold, else 0
            w_quant = torch.where(
                w.abs() > threshold,
                torch.sign(w) * alpha,
                torch.zeros_like(w),
            )
            # STE: forward quantized, backward identity
            w = w_quant.detach() + (w - w.detach())
        return w

    def inject_state_noise(self, s: Tensor) -> Tensor:
        if self.config.noise_level > 0:
            noise = torch.randn_like(s) * self.config.noise_level
            return s + noise
        return s

    def get_forward_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def forward(x: Tensor, w: Tensor) -> Tensor:
            x = self.inject_state_noise(x)
            w = self.quantize_weights(w)
            return x @ w.T

        return forward

    def get_weight_update_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        def update(grad: Tensor, w: Tensor) -> Tensor:
            return self.quantize_weights(grad)

        return update

    def initial_state(self, x: Tensor) -> Tensor:
        return self.inject_state_noise(x)

    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy for ternary substrate.

        Ternary MAC: addition/subtraction only (no multiplication)
        ~0.1 pJ per ternary MAC (10x more efficient than digital FP32)
        """
        shapes = extract_layer_shapes(input_shape, weight_shape, num_layers)
        return estimate_ternary_energy(shapes)._asdict()


def substrate_from_config(config: SubstrateConfig) -> Substrate:
    """Factory function to instantiate substrate from config."""
    # Complex substrate uses DIGITAL type with special config
    if config.precision == "float32" and getattr(config, "_complex_emulated", False):
        return ComplexSubstrate(config)
    substrate_cls = _SUBSTRATE_CLASSES.get(config.substrate_type)
    if substrate_cls is not None:
        return substrate_cls(config)  # type: ignore[call-arg]
    return DigitalSubstrate(config)


# Alias for backwards compatibility with tests
ComplexSubstrateImpl = ComplexSubstrate
SparseSubstrateImpl = SparseSubstrate
TernarySubstrateImpl = TernarySubstrate


class NoisySubstrate(DigitalSubstrate):
    """Substrate with additive noise (for testing/backwards compatibility)."""

    def __init__(self, config: SubstrateConfig | None = None):
        super().__init__(config or SubstrateConfig.digital(noise_level=0.05))
        # Pre-allocate noise buffer for efficiency (C5)
        self._noise_buffer: dict[tuple[int, ...], Tensor] = {}

    def inject_state_noise(self, s: Tensor) -> Tensor:
        # Reuse pre-allocated buffer if shape matches
        shape = s.shape
        if shape not in self._noise_buffer:
            self._noise_buffer[shape] = torch.empty(
                shape, dtype=s.dtype, device=s.device
            )
        noise = self._noise_buffer[shape]
        noise.normal_(0, self.config.noise_level)
        return s + noise

    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy for noisy digital substrate.

        Same as digital but with noise injection overhead.
        """
        # Use parent's estimate
        base_estimate = super().estimate_energy(
            input_shape, weight_shape, batch_size, num_layers
        )
        # Add small overhead for noise generation
        noise_overhead = 1.05  # 5% overhead
        return {k: v * noise_overhead for k, v in base_estimate.items()}


class QuantizedSubstrate(DigitalSubstrate):
    """The int8 quantise-dequantise (QDQ) digital control.

    The forward stays a float matmul on the same width, but each weight is
    rounded to 256 levels and dequantised first, so the control prices the
    representation's error with no device model. ``SubstrateConfig.digital(
    precision="int8")`` is *not* this control: its forward casts the
    operands to int8 and never quantises, so the cast alone would price a
    different apparatus.
    """

    LEVELS = 255

    def __init__(self, config: SubstrateConfig | None = None):
        if config is not None and config.precision != "float32":
            msg = (
                f"the QDQ control needs a float forward, not {config.precision!r}: "
                "an int8 cast does not quantise the weights"
            )
            raise ValueError(msg)
        super().__init__(config or SubstrateConfig.digital())

    def quantize_weights(self, w: Tensor) -> Tensor:
        return self._qdq(w)

    def _qdq(self, w: Tensor) -> Tensor:
        """Asymmetric per-tensor int8 QDQ, with a straight-through gradient."""
        if w.is_complex() or w.numel() == 0:
            return w
        low, high = w.amin(), w.amax()
        if not bool(high > low):
            return w
        scale = (high - low) / self.LEVELS
        zero = -low / scale
        quantised = ((w / scale) + zero).round().clamp(0, self.LEVELS)
        dequantised = (quantised - zero) * scale
        return w + (dequantised - w).detach()

    def get_forward_operator(self) -> Callable[[Tensor, Tensor], Tensor]:
        forward = super().get_forward_operator()

        def qdq_forward(x: Tensor, w: Tensor) -> Tensor:
            return forward(x, self._qdq(w))

        return qdq_forward

    def estimate_energy(
        self,
        input_shape: tuple[int, ...],
        weight_shape: tuple[int, ...],
        batch_size: int,
        num_layers: int = 1,
    ) -> dict[str, float]:
        """Estimate energy for int8 quantized substrate.

        INT8 MAC: ~0.2 pJ (5x more efficient than FP32)
        """
        shapes = extract_layer_shapes(input_shape, weight_shape, num_layers)
        return estimate_quantized_energy(shapes)._asdict()


#: The substrate type -> class table. One declaration; ``substrate_from_config``
#: reads it, so adding a substrate type is one row here plus its config
#: classmethod (TODO95 D1: one source of truth per rule).
_SUBSTRATE_CLASSES: dict[SubstrateType, type[Substrate]] = {
    SubstrateType.DIGITAL: DigitalSubstrate,
    SubstrateType.ANALOG: AnalogSubstrate,
    SubstrateType.MEMRISTIVE: MemristiveSubstrate,
    SubstrateType.NEUROMORPHIC: NeuromorphicSubstrate,
    SubstrateType.OPTICAL: OpticalSubstrate,
    SubstrateType.QUANTUM: QuantumSubstrate,
    SubstrateType.SPARSE: SparseSubstrate,
    SubstrateType.TERNARY: TernarySubstrate,
    SubstrateType.NOISY: NoisySubstrate,
}


__all__ = [
    "AnalogSubstrate",
    "ComplexSubstrate",
    "DigitalSubstrate",
    "MemristiveSubstrate",
    "NeuromorphicSubstrate",
    "NoisySubstrate",
    "OpticalSubstrate",
    "QuantizedSubstrate",
    "QuantumSubstrate",
    "SparseSubstrate",
    "Substrate",
    "SubstrateConfig",
    "SubstrateType",
    "TernarySubstrate",
    "substrate_from_config",
]
