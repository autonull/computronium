"""TODO137 Phase 15 diag: empty tile_kernels shell disposition.

Before: ``acceleration/tile_kernels.py`` is an empty module kept only
because ``primitives.kernels`` declares it as the tile_mesh rung's
acceleration module (TODO97 §7) and the availability census lists it
as a kernel module. The tile kernel backend actually lives in
``acceleration/bound_backends`` (``TileMeshKernelBackend``).
After: declaration repoints to ``bound_backends``, shell deleted,
census module list drops it; discovered-kernel count unchanged.
"""

from __future__ import annotations

from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    from computronium.primitives.kernels import _ACCELERATION_MODULES

    declared = _ACCELERATION_MODULES["tile_mesh"]
    print(f"tile_mesh acceleration module: {declared}")
    mod = import_module(f"computronium.acceleration.{declared}")
    print(f"declared module imports ok: {mod.__name__}")
    print(
        f"tile_kernels.py exists: {(ROOT / 'computronium/acceleration/tile_kernels.py').exists()}"
    )
    from computronium.acceleration import bound_backends

    print(
        f"TileMeshKernelBackend in bound_backends: {hasattr(bound_backends, 'TileMeshKernelBackend')}"
    )
    from computronium.acceleration.availability import discover_kernels

    print(f"discovered kernels: {len(discover_kernels())}")
    from computronium.acceleration.availability import _KERNEL_MODULES

    print(
        f"tile_kernels in census modules: {'computronium.acceleration.tile_kernels' in _KERNEL_MODULES}"
    )


if __name__ == "__main__":
    main()
