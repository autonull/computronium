"""The generated reference matches the primitive registry.

The table is the registry's own surface: one row per available primitive,
carrying the axis, public symbol, config factory, kernel status and the
generated identity page. The legal-task column comes from the capability
inventory, so the reference and ``comp capabilities`` read one population.
"""

from __future__ import annotations

from pathlib import Path

from computronium.experiment.schema.axis import AXES_REGISTRIES, StructuralAxis
from computronium.primitives.registry import REGISTRY

REFERENCE = Path("docs/reference/primitives.md")
#: Runtime axis name -> registry id segment.
ID_SEGMENT = {
    "substrate": "substrate",
    "geometry": "geometry",
    "dynamics": "state_dynamics",
    "plasticity": "plasticity",
    "credit": "credit_assignment",
    "update": "parameter_update",
}


def _available() -> dict[str, set[str]]:
    return {
        axis.value: {
            name for name, spec in AXES_REGISTRIES[axis].items() if spec.available
        }
        for axis in StructuralAxis
    }


def _cells(row: str) -> list[str]:
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _rows() -> list[list[str]]:
    lines = REFERENCE.read_text(encoding="utf-8").splitlines()
    start = next(
        index for index, line in enumerate(lines) if line.startswith("|---|---")
    )
    return [_cells(line) for line in lines[start + 1 :] if line.startswith("| ")]


def test_one_reference_row_per_available_primitive() -> None:
    available = _available()
    expected = {
        primitive_id
        for primitive_id, spec in REGISTRY.items()
        if spec.id.rsplit(".", 1)[-1] in available[spec.axis]
    }
    rows = _rows()

    assert len(rows) == len(expected) == 79
    assert {
        f"primitive.{ID_SEGMENT[axis]}.{name}" for axis, name, *_ in rows
    } == expected


def test_every_reference_row_matches_the_registry() -> None:
    for axis, name, symbol, factory, identity, kernel, legal in _rows():
        primitive_id = f"primitive.{ID_SEGMENT[axis]}.{name}"
        spec = REGISTRY[primitive_id]
        segment = spec.id.split(".")[1]
        page = f"../generated/primitives/{segment}/{spec.id.replace('.', '_')}.md"

        assert symbol == f"`{spec.ontology_class}`", primitive_id
        assert factory == f"`{spec.config_factory}`", primitive_id
        assert kernel.startswith(spec.kernel_status), primitive_id
        assert f"[page]({page})" in identity, primitive_id
        assert legal.isdigit(), primitive_id


def test_the_formerly_parked_plasticity_laws_have_reference_rows() -> None:
    reference = REFERENCE.read_text(encoding="utf-8")
    names = {row[1] for row in _rows()}

    for name in ("rule_state", "substrate_coupled"):
        assert name in reference
        assert name in names
