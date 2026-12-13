"""Acceleration package: kernel backend registration only.

Importing this package registers the standard kernel backends with
``KernelRegistry`` (the one stated call site, TODO36 §4.3); importing
any submodule executes this init first, so registration always
precedes use. Names live in their defining submodules — there is no
package-root re-export surface (TODO137 P16: the former 34-name
re-export layer had zero in-tree consumers).
"""

import importlib

from computronium.acceleration.kernel_backend import (
    AlgorithmFamily,
    HardwareTarget,
    KernelRegistry,
)


def _register_standard_kernels() -> None:  # ruff: ignore[non-empty-init-module]
    """Register standard kernel backends with KernelRegistry.

    Replaces the former families.register_all() binding table. Each backend is
    registered explicitly so the registry contents don't depend on import order.
    """
    standard_kernels: tuple[tuple[AlgorithmFamily, str, str], ...] = (
        (
            AlgorithmFamily.EQPROP,
            "computronium.acceleration.eqprop_kernel_backend",
            "EqPropKernelBackend",
        ),
        (
            AlgorithmFamily.BACKPROP,
            "computronium.acceleration.backprop_kernels",
            "BackpropKernelBackend",
        ),
        (AlgorithmFamily.FA, "computronium.acceleration.fa_kernels", "FAKernelBackend"),
        (
            AlgorithmFamily.HEBBIAN,
            "computronium.acceleration.hebbian_kernels",
            "HebbianKernelBackend",
        ),
        (AlgorithmFamily.FF, "computronium.acceleration.ff_kernels", "FFKernelBackend"),
        (
            AlgorithmFamily.PEPITA,
            "computronium.acceleration.ff_kernels",
            "PEPITAKernelBackend",
        ),
        (AlgorithmFamily.TP, "computronium.acceleration.tp_kernels", "TPKernelBackend"),
        (AlgorithmFamily.PC, "computronium.acceleration.pc_kernels", "PCKernelBackend"),
        (
            AlgorithmFamily.SNN,
            "computronium.acceleration.snn_kernels",
            "SNNKernelBackend",
        ),
        (
            AlgorithmFamily.MEP,
            "computronium.acceleration.mep_kernels",
            "MEPKernelBackend",
        ),
    )
    for family, module_path, class_name in standard_kernels:
        backend_cls = getattr(importlib.import_module(module_path), class_name)
        for hardware in HardwareTarget:
            KernelRegistry.register(family, hardware, backend_cls)


# The one stated call site for the binding layer (TODO36 §4.3). Every family is
# bound here, explicitly, so no kernel module registers as an import side effect
# and the registry's contents cannot depend on which module was imported first.
_register_standard_kernels()  # ruff: ignore[non-empty-init-module]  (the stated call site)
