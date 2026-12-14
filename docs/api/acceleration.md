# Acceleration API Reference

This document provides a complete reference for the `computronium.acceleration` module, which contains all kernel backends, export utilities, and hardware target facades.

## Module Structure

```
computronium.acceleration
├── kernel_backend.py        # KernelBackend protocol, KernelConfig, enums
├── coordinate.py            # the axes that decide which backend serves a system
├── dispatch.py              # dispatch policy (select_backend, finish_with_backend)
├── bound_backends.py        # bound-rung backends (TileMesh etc.)
├── fa_kernels.py            # Feedback Alignment
├── hebbian_kernels.py       # Hebbian
├── ff_kernels.py            # Forward-Forward / PEPITA
├── tp_kernels.py            # Target Propagation
├── pc_kernels.py            # Predictive Coding
├── pcalm_kernels.py         # PC-ALM fused primal-dual kernels
├── snn_kernels.py           # Spiking STDP
├── mep_kernels.py           # MEP (Muon Newton–Schulz, routing)
├── backprop_kernels.py      # Backprop baseline
├── eqprop_kernel_backend.py # EqProp bound mirror
├── triton_kernels.py        # Triton ops for MEP and the EqProp step
├── triton_launch.py         # safe kernel launch utilities
├── grid.py                  # one grid convention for every tiled triton kernel
├── contrastive_primitives.py# shared batched outer product
├── activations.py           # activation table and its derivative
├── availability.py          # measured compile census (fixtures, baseline)
├── backends.py              # backend availability flags
├── matrix.py                # implementation matrix
├── parity.py                # parity comparison utilities
├── registry.py              # ImplementationSpec registry (no KernelRegistry)
├── spec.py                  # ImplementationSpec
├── status.py                # one line per rung: exists, compiles, verified, measured
└── __init__.py              # package surface (no re-exports)
```

---

## KernelBackend Protocol

### `KernelBackend` (Protocol)

```python
class KernelBackend(Protocol):
    """Protocol for all kernel backends."""

    name: AlgorithmFamily
    supports_momentum: bool = False

    def initialize(self, config: KernelConfig) -> None: ...
    def bind_system(self, system) -> None: ...
    def train_step(self, x: Tensor, y: Tensor) -> dict[str, float]: ...
    def forward(self, *args, **kwargs) -> object: ...
```

**Required attributes:**
- `name`: the algorithm family the backend serves
- `supports_momentum`: Declared euclidean heavy-ball support (TODO137); the attach gate threads momentum only to backends that declare it

**Required methods:**
- `initialize(config)`: Initialize backend with kernel config
- `bind_system(system)`: Bind the composed system (the only layer source; backends are bound-only)
- `train_step(x, y)`: One training step, returning the metrics the rung reports
- `forward(...)`: Forward pass returning whatever the family's step produces

---

### `KernelConfig` (dataclass)

```python
@dataclass(frozen=True, slots=True)
class KernelConfig:
    algorithm: AlgorithmFamily
    hardware: HardwareTarget
    dtype: torch.dtype = torch.float32
    settle_steps: int = 0
    extra: dict[str, object] = field(default_factory=dict)
```

`extra` carries the algorithm-specific overrides and is read only through the
`cfg_*` / `extra_*` accessors in `kernel_backend.py`; unread keys are inert.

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
```

---

## Backend selection (no registry)

There is no registration table (TODO138 deleted the write-only
`KernelRegistry`): the backend class for a system is chosen by the
coordinate match in `computronium.acceleration.coordinate`
(`select_backend_class`), driven by ``ImplementationSpec`` through
`dispatch.select_backend`. Hardware targets are selected per library
call (CUDA-or-CPU from the kernel config), not per registration.

---

## Kernel Backends

### FA Kernels (`fa_kernels.py`)

| Backend | Hardware | Description |
|---------|----------|-------------|
| `FAKernelBackend` | CPU, CUDA, Triton | Fused FA forward + feedback projection |

**Features:**
- Fused forward + feedback projection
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
    supports_momentum = True
```

**Usage:**
```python
from computronium.acceleration.eqprop_kernel_backend import EqPropKernelBackend

backend_cls = EqPropKernelBackend  # selected by the coordinate match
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

The bound step runs in the composed system's dtype/device, threaded
via `kernel_config_of`.

---

## Settle Telemetry

Settling telemetry is reported by the composed system's dynamics
(`SettleTelemetry`), not by kernel backends. The backend
`get_settle_telemetry`/`get_memory_stats` protocol methods were
deleted in TODO137 P23: no production caller read them (most
implementations returned `None`, and the EqProp/PC/SNN telemetry
stores existed only for the getter). The declared-field surface
(`memory_complexity`, `complexity_verified`, `supported_dtypes`,
`requires_settle`, `locality_level`, …) was deleted in TODO137 P25
for the same reason: no production reader.

---

## Adding Custom Kernels

1. Implement `KernelBackend` protocol (including `bind_system` — backends are bound-only)
2. Add a dispatch arm in `coordinate.select_backend_class` for the new family's coordinate (see guide §4); there is no registration call (TODO138)

```python
from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    KernelBackend,
    KernelConfig,
)
import torch
from torch import Tensor


class MyCustomKernel:
    name = AlgorithmFamily.EQPROP
    supports_momentum = False

    def initialize(self, config: KernelConfig) -> None:
        self.config = config

    def bind_system(self, system) -> None:
        self._system = system

    def forward(self, x: Tensor, weight: Tensor) -> tuple[Tensor, ...]:
        return (x @ weight.T,)


# selected via its coordinate arm in coordinate.select_backend_class
```