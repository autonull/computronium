"""Acceleration package.

Intentionally empty of registration and re-exports (TODO137 P16,
TODO138): importing this package has no side effects. Backend classes
live in their defining submodules and are selected by the coordinate
match in :mod:`computronium.acceleration.coordinate`; names are
imported from the defining submodule, never from the package root.
"""
