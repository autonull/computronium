"""README.md is the build of the snippets: it cannot drift by hand.

The builder renders every generated block from its one home (the measure
CLI table, the harvested schema, the registries); this lock is the rendered
bytes against the committed README.
"""

from __future__ import annotations

from pathlib import Path

from tests.property._readme import load_readme_builder

README = Path(__file__).resolve().parents[2] / "README.md"


def test_readme_matches_the_build() -> None:
    builder = load_readme_builder()
    assert README.read_text(encoding="utf-8") == builder.build_readme()
