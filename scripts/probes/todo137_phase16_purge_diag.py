"""TODO137 Phase 16 diag: acceleration package-root re-export layer.

Before: ``computronium/acceleration/__init__.py`` re-exports 34 names
(backend flags, dispatcher, compile helpers, activations utilities,
availability census) with zero in-tree consumers through the package
root — every in-tree import goes to the defining submodule directly.
After: root is registration-only (the ``KernelRegistry`` binding call
stays, since submodule imports execute package init first); canonical
homes are the defining submodules. Registry population is the smoke.
"""

from __future__ import annotations


def main() -> None:
    import computronium.acceleration as acc
    from computronium.acceleration.kernel_backend import KernelRegistry

    names = list(getattr(acc, "__all__", ()))
    print(f"root __all__ names: {len(names)}")
    print(f"registry families: {len(KernelRegistry._backends)}")
    print(f"registry entries: {sum(len(v) for v in KernelRegistry._backends.values())}")
    # Defining-submodule homes still resolve every former root name.
    from computronium.acceleration import availability, backends, compile
    from computronium.core.utils.activations import get_backend  # ruff: ignore[unused-import]

    print(
        f"backends.HAS_CUPY={backends.HAS_CUPY} compile.compile_model={callable(compile.compile_model)}"
    )
    print(f"availability.compile_report={callable(availability.compile_report)}")


if __name__ == "__main__":
    main()
