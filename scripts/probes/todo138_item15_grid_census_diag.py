"""TODO138 item 15 diag: the shared-kernel module escapes the census.

`discover_kernels()` walks `_KERNEL_MODULES`, and `computronium.acceleration.grid`
is not one of them. `grid` holds three module-level ``@triton.jit`` functions:

- ``batched_outer_kernel`` — launched by ``grid.launch_batched_outer``, which
  FA's and TP's triton launchers call. Two alias attributes
  (``fa_kernels._fa_batched_outer_kernel``, ``tp_kernels._tp_batched_outer_kernel``)
  resolve to the same object, so the per-family census keys one kernel twice:
  it serves two families.
- ``tile_2d`` / ``store_2d`` — inlined device helpers, called from inside other
  kernels' bodies (``hebbian_kernels`` inlines both). Neither has a launch
  site, and ``store_2d`` takes ``offs_row``/``mask_row`` produced by
  ``tile_2d`` inside a kernel, so no standalone fixture can be built for it.

Closing the hole by adding ``grid`` to `_KERNEL_MODULES` therefore cannot be
done: the two helpers have no fixture to give, and an allowlist row for them
would be the vacuous census this file deleted in item 13. The kernel itself is
already measured, twice. The decision is to keep `grid` out and pin the
reading with a lock.

Measured regime: this box's single CUDA device, triton 3.9.0. Informed the
`_KERNEL_MODULES` docstring and
``test_the_shared_kernel_module_is_covered_by_its_alias_rows``.
"""

from __future__ import annotations

from computronium.acceleration import availability, grid
from computronium.acceleration.availability import discover_kernels, fixtures


def main() -> None:
    discovered = discover_kernels()
    print("discovered:", len(discovered), discovered)
    censused = "computronium.acceleration.grid" in availability._KERNEL_MODULES
    print("grid in census modules:", censused)

    shared = grid.batched_outer_kernel
    print("shared kernel:", shared.fn.__name__, "defined in", shared.fn.__module__)
    for name, module_name in (
        ("_fa_batched_outer_kernel", "fa_kernels"),
        ("_tp_batched_outer_kernel", "tp_kernels"),
    ):
        module = __import__(f"computronium.acceleration.{module_name}", fromlist=[name])
        print(
            f"  {module_name}.{name} is the same object:",
            getattr(module, name) is shared,
        )

    resolved = [
        __import__(f.module, fromlist=[f.attr]).__dict__[f.attr] is shared
        for f in fixtures()
    ]
    print("fixture rows resolving to the shared kernel:", sum(resolved))

    for helper in (grid.tile_2d, grid.store_2d):
        print(
            "inlined helper:",
            helper.fn.__name__,
            "| same object as the shared kernel:",
            helper is shared,
            "| launched by a grid subscript: none",
        )


if __name__ == "__main__":
    main()
