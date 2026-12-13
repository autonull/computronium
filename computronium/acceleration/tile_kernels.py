"""Tile acceleration module (declared dependency of the tile_mesh rung).

Composed tile cells train through the bound TileMesh backend
(``acceleration.bound_backends``), whose step is autograd backprop over
the assembled block matmuls. The standalone tile launchers that once
lived here were deleted in TODO137 P12: no bound-step counterpart
exists for them (activity relaxation, free/nudged contrastive updates
and tensor routing are not steps the bound tile system runs), and two
of them were buggy (prediction stride indexing, contrastive argument
order/sign). This module remains importable because
``primitives.kernels`` declares it as the tile_mesh rung's acceleration
module.
"""

from __future__ import annotations

__all__: list[str] = []
