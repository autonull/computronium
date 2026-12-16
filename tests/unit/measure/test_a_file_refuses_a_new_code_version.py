"""One code version per ExperimentBatch: a new version is refused by name.

Documentation and test-only changes do not change the version; code and
dependency declarations do.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from computronium.measure.batch import (
    CodeVersionError,
    ExperimentBatch,
    code_fingerprint,
    is_code_path,
)

if TYPE_CHECKING:
    from pathlib import Path


def _header() -> dict[str, object]:
    return {
        "kind": "explore",
        "seeds": [0],
        "epochs": 1,
        "fidelity": "L1",
        "max_results": 10,
        "declared": {"systems": []},
        "tasks": ["xor"],
        "question": "code version",
        "proposed_by": "test",
    }


def test_opening_under_a_new_code_version_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "b.sqlite3"
    ExperimentBatch.create(path, _header(), version="v1").close()

    with pytest.raises(CodeVersionError, match="start a new ExperimentBatch"):
        ExperimentBatch.open(path, version="v2")

    ExperimentBatch.open(path, version="v1").close()


@pytest.mark.parametrize(
    ("path", "is_code"),
    [
        ("README.md", False),
        ("TODO135.md", False),
        ("docs/report/x.md", False),
        ("docs/figures/plot.py", False),
        ("tests/unit/measure/test_x.py", False),
        ("computronium/measure/batch.py", True),
        ("computronium/experiment/kernel/evaluate.py", True),
        ("pyproject.toml", True),
        ("uv.lock", True),
        ("results/exp/batch.sqlite3", False),
    ],
)
def test_only_code_changes_count_toward_the_version(path: str, is_code: bool) -> None:
    assert is_code_path(path) is is_code


def test_documentation_changes_do_not_move_the_fingerprint() -> None:
    libraries = {"python": "3.14", "torch": "2.x"}
    base = code_fingerprint(
        commit="abc", dirty_code=(), dep_digest="d", libraries=libraries, device="cpu"
    )
    doc_dirty = tuple(
        (path, "digest")
        for path in ("README.md", "tests/unit/measure/test_x.py", "docs/page.md")
        if is_code_path(path)
    )
    code_dirty = tuple(
        (path, "digest")
        for path in ("computronium/measure/batch.py",)
        if is_code_path(path)
    )
    dep_dirty = tuple(
        (path, "digest") for path in ("pyproject.toml",) if is_code_path(path)
    )
    assert (
        code_fingerprint(
            commit="abc",
            dirty_code=doc_dirty,
            dep_digest="d",
            libraries=libraries,
            device="cpu",
        )
        == base
    )
    assert (
        code_fingerprint(
            commit="abc",
            dirty_code=code_dirty,
            dep_digest="d",
            libraries=libraries,
            device="cpu",
        )
        != base
    )
    assert (
        code_fingerprint(
            commit="abc",
            dirty_code=dep_dirty,
            dep_digest="d",
            libraries=libraries,
            device="cpu",
        )
        != base
    )


def test_the_first_dirty_code_path_is_in_the_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git porcelain keeps its leading status space: the first path still counts."""
    from computronium.measure import batch as batch_module

    target = tmp_path / "computronium" / "measure" / "batch.py"
    target.parent.mkdir(parents=True)
    target.write_text("dirty", encoding="utf-8")

    def fake_git(root: Path, *args: str, strip: bool = True) -> str:
        _ = root, strip
        if args[:1] == ("rev-parse",):
            return "abc"
        return " M computronium/measure/batch.py\n?? README.md\n"

    monkeypatch.setattr(batch_module, "_git", fake_git)
    details = batch_module.code_version_details(tmp_path)
    assert details["dirty_code"] == ["computronium/measure/batch.py"]
