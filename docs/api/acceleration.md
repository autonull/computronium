# Acceleration API Reference

This document provides a complete reference for the `computronium.acceleration` module, which contains all kernel backends, export utilities, and hardware target facades.

## Module Structure

```
computronium.acceleration
├── kernel_backend.py      # KernelBackend protocol & registry
├── fa_kernels.py          # Feedback Alignment kernels
├── hebbian_kernels.py     # Hebbian kernels
├── ff_kernels.py          # Forward-Forward / PEPITA kernels
├── tp_kernels.py          # Target Propagation kernels
├── pc_kernels.py          # Predictive Coding kernels
├── snn_kernels.py         # Spiking STDP kernels
├── bound_backends.py      # Bound-rung backends (TileMesh etc.)
├── mep_kernels.py         # MEP (Muon/Equilibrium) kernels
├── backprop_kernels.py    # Backprop baseline kernels
├── eqprop_kernel_backend.py # EQPROP kernel backend adapter
├── export.py              # HLS/Verilog/NxSDK/SPICE export
├── triton_kernels.py      # Triton ops for MEP
└── __init__.py            # Backend registration (no re-exports)
```

---

## KernelBackend Protocol

### `KernelBackend` (Protocol)

```python
class KernelBackend(Protocol):
    """Protocol for all kernel backends."""

    name: str
    supported_dtypes: tuple[torch.dtype, ...]
    supports_autograd: bool
    requires_settle: bool

    def initialize(self, config: KernelConfig) -> None: ...
    def bind_system(self, system) -> None: ...
    def forward(self, *args, **kwargs) -> tuple[Tensor, ...]: ...
    def backward(self, *args, **kwargs) -> dict[str, Tensor]: ...
    def update_weights(self, *args, **kwargs) -> None: ...
    def get_memory_stats(self) -> dict[str, float | None]: ...
    def get_settle_telemetry(self) -> dict[str, object] | None: ...
```

**Required attributes:**
- `name`: Unique identifier for the backend
- `supported_dtypes`: Tuple of supported torch dtypes
- `supports_autograd`: Whether the backend supports PyTorch autograd
- `requires_settle`: Whether the backend requires settling iterations
- `supports_momentum`: Declared euclidean heavy-ball support (TODO137); the attach gate threads momentum only to backends that declare it

**Required methods:**
- `initialize(config)`: Initialize backend with kernel config
- `bind_system(system)`: Bind the composed system (the only layer source; backends are bound-only)
- `forward(...)`: Forward pass returning output tensors
- `backward(...)`: Backward pass returning gradient dict
- `update_weights(...)`: Apply weight updates
- `get_memory_stats()`: Return memory usage statistics
- `get_settle_telemetry()`: Return settling telemetry (optional)

---

### `KernelConfig` (dataclass)

```python
@dataclass(frozen=True, slots=True)
class KernelConfig:
    algorithm: AlgorithmFamily
    hardware: HardwareTarget
    dtype: torch.dtype = torch.float32
    use_autograd: bool = False
    settle_steps: int = 0
    beta: float = 0.0
    gamma: float = 1.0
    spectral_norm: bool = False
    # Algorithm-specific extras via **kwargs
```

---

### `AlgorithmFamily` (StrEnum)

```python
class AlgorithmFamily(StrEnum):
    EQPROP = "eqprop"
    FA = "fa"
    HEBBIAN = "hebbian"
    FF = "ff"
    PEPITA = "pepita"
    TP = "tp"
    PC = "pc"
    SNN = "snn"
    TILE = "tile"
    MEP = "mep"
    PCALM = "pcalm"
    BACKPROP = "backprop"
```

---

### `HardwareTarget` (StrEnum)

```python
class HardwareTarget(StrEnum):
    CPU = "cpu"
    CUDA = "cuda"
    TRITON = "triton"
    CUPY = "cupy"
    METAL = "metal"
    FPGA = "fpga"
    NEUROMORPHIC = "neuromorphic"
    ANALOG = "analog"
```

---

## KernelRegistry

```python
class KernelRegistry:
    """Global registry for kernel backends."""

    @classmethod
    def register(
        cls, algorithm: AlgorithmFamily, hardware: HardwareTarget, backend_cls: type
    ) -> None: ...
    @classmethod
    def get(
        cls, algorithm: AlgorithmFamily, hardware: HardwareTarget
    ) -> KernelBackend | None: ...
    @classmethod
    def get_best(
        cls, family: AlgorithmFamily, preferred: HardwareTarget | str = "cuda"
    ) -> KernelBackend | None: ...
    @classmethod
    def list_for(cls, algorithm: AlgorithmFamily) -> list[HardwareTarget]: ...
    @classmethod
    def list_all(cls) -> dict[AlgorithmFamily, list[HardwareTarget]]: ...
```

**Usage:**
```python
from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    HardwareTarget,
    KernelRegistry,
)

# Get best backend for a family/hardware combination
backend = KernelRegistry.get_best(AlgorithmFamily.FA, HardwareTarget.TRITON)

# List hardware targets registered for a family
targets = KernelRegistry.list_for(AlgorithmFamily.MEP)
```

---

## Kernel Backends

### FA Kernels (`fa_kernels.py`)

| Backend | Hardware | Description |
|---------|----------|-------------|
| `FAKernelBackend` | CPU, CUDA, Triton | Fused FA forward/backward |

**Features:**
- Fused forward + feedback projection
- Supports spectral norm
- Triton acceleration on GPU

---

### Hebbian Kernels (`hebbian_kernels.py`)

| Backend | Hardware | Description |
|---------|----------|-------------|
| `HebbianKernelBackend` | CPU, CUDA, Triton | Bound rate-STDP mirror (plain triton outer product) |

**Features:**
- Bound-system mirror of the composed rate-STDP step
- Plain batched outer product launched via triton on CUDA
- Weights-only heavy ball when momentum is declared

---

### Forward-Forward Kernels (`ff_kernels.py`)

| Backend | Hardware | Description |
|---------|----------|-------------|
| `FFKernelBackend` | CPU, CUDA, Triton | FF/PEPITA fused updates |

**Features:**
- Positive/negative pass fusion
- Goodness computation
- Layer-wise updates

---

### Target Prop Kernels (`tp_kernels.py`)

| Backend | Hardware | Description |
|---------|----------|-------------|
| `TPKernelBackend` | CPU, CUDA | Inverse network + target kernels |

**Features:**
- Inverse forward pass
- Target computation
- Layer-wise contrastive updates

---

### Predictive Coding Kernels (`pc_kernels.py`)

| Backend | Hardware | Description |
|---------|----------|-------------|
| `PCKernelBackend` | CPU, CUDA | Graph inference + error updates |

**Features:**
- Multi-layer error propagation
- Prediction error computation
- Configurable inference steps

---

### Spiking Kernels (`snn_kernels.py`)

| Backend | Hardware | Description |
|---------|----------|-------------|
| `SNNKernelBackend` | CPU, CUDA, Triton | Bound LIF settle + timing-asymmetric STDP mirror |

**Features:**
- Layerwise LIF settle (constant-current triton LIF kernel on CUDA)
- Timing-asymmetric STDP with eligibility traces, mirrored from the bound system
- Weights-only heavy ball when momentum is declared

---

### Tile (`bound_backends.py`)

| Backend | Hardware | Description |
|---------|----------|-------------|
| `TileMeshKernelBackend` | CPU, CUDA | Bound tile-mesh backend: runs the composed system's own step (autograd backprop over assembled block matmuls) |

The standalone tile launchers (`tile_kernels.py`) were deleted in
TODO137 P12/P15: no bound-step counterpart exists for them, and two
were buggy. Tile cells train through the bound backend.

---

### MEP Kernels (`mep_kernels.py`)

| Backend | Hardware | Description |
|---------|----------|-------------|
| `MEPKernelBackend` | CPU, CUDA, Triton | Bound gradient + routing mirror; Muon NS5 via `newton_schulz5` |

**Features:**
- Bound mirror of the composed MEP step (nudged-output autograd, routing law)
- Muon Newton–Schulz GEMMs via triton (`MEP_TritonOps`), single source in core `newton_schulz5`

---

### Backprop Kernels (`backprop_kernels.py`)

| Backend | Hardware | Description |
|---------|----------|-------------|
| `BackpropKernelBackend` | CPU, CUDA, Triton | Fused BPTT baseline |

**Features:**
- Fused linear + activation
- Gradient accumulation
- Mixed precision support

---

### Contrastive kernels

Deleted in TODO137 P10 (`contrastive_kernels.py` + variant plumbing):
no bound-step counterpart and no caller. Each family's contrastive
step lives in its bound `*_kernels.py` backend.

---

### EQPROP Kernel Backend (`eqprop_kernel_backend.py`)

```python
class EqPropKernelBackend:
    """Bound EqProp backend: mirrors the substrate-kernel settle + contrast step."""

    name = AlgorithmFamily.EQPROP
    supported_dtypes = (torch.float32, torch.float16, torch.bfloat16)
    supports_autograd = False
    requires_settle = True
```

**Usage:**
```python
from computronium.acceleration.eqprop_kernel_backend import EqPropKernelBackend
from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    HardwareTarget,
    KernelRegistry,
)

# Register (done automatically on import)
backend = KernelRegistry.get(AlgorithmFamily.EQPROP, HardwareTarget.CPU)
```

---

## Export Pipeline

Deleted: there is no `export.py` in `computronium/acceleration/`
(HLS/Verilog/NxSDK/SPICE/trained-kernel export never landed as a
module; hardware export lives outside the acceleration layer).

---

## Triton Kernels (`triton_kernels.py`)

```python
class MEP_TritonOps:
    """Muon orthogonalization with Triton GEMMs (wired via newton_schulz5)."""

    @classmethod
    def muon_orthogonalize(cls, W: Tensor, ns_steps: int = 5) -> Tensor: ...
```

`TritonEqPropOps.step` (tanh settle step, launched by the bound EqProp
backend) lives in the same module. The layered/linear cupy ops and the
Dion/Fisher/EP-settle ops were deleted in TODO137 P12–P13: no
bound-step counterpart, no production caller.

---

## Requesting a Kernel Rung

There is no trainer-side kernel config. A kernel rung is requested
through the system spec (`backend="kernel"` / `"auto"`) and resolved
by `acceleration/dispatch.py::finish_with_backend` at factory time:
the rung must be promoted, the coordinate must have a dispatch arm,
the bound backend must align, and the attach parity gate must pass
(see the kernel backend guide §2). Explicit requests that cannot be
honoured raise; `"auto"` falls back to the reference rung and logs why.

All backends declare `supported_dtypes`; the bound step runs in the
composed system's dtype/device, threaded via `kernel_config_of`.

---

## Settle Telemetry

Backends with `requires_settle=True` expose telemetry via
`get_settle_telemetry() -> dict[str, object] | None` (`None` when the
family has no settling dynamics). Settling backends store the last
loop's dict (`steps`, `converged`, …) in `self._last_settle_telemetry`.

---

## Adding Custom Kernels

1. Implement `KernelBackend` protocol (including `bind_system` — backends are bound-only)
2. Register with `KernelRegistry.register(family, hardware, YourBackend)`; the ten standard families register at package import — a new family also needs its dispatch arm (see guide §4)

```python
from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    HardwareTarget,
    KernelBackend,
    KernelConfig,
    KernelRegistry,
)
import torch
from torch import Tensor


class MyCustomKernel:
    name = "my_custom"
    supported_dtypes = (torch.float32, torch.float16)
    supports_autograd = True
    requires_settle = False

    def initialize(self, config: KernelConfig) -> None:
        self.config = config

    def bind_system(self, system) -> None:
        self._system = system

    def forward(self, x: Tensor, weight: Tensor) -> tuple[Tensor, ...]:
        return (x @ weight.T,)

    def backward(
        self, grad_output: Tensor, x: Tensor, weight: Tensor
    ) -> dict[str, Tensor]:
        return {"weight": grad_output.T @ x, "input": grad_output @ weight}

    def update_weights(self, **kwargs) -> None:
        pass

    def get_memory_stats(self) -> dict[str, float]:
        return {}


KernelRegistry.register(AlgorithmFamily.EQPROP, HardwareTarget.CUDA, MyCustomKernel)
```