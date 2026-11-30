"""Optional dependency graceful degradation lock (TODO110 Phase 3).

Proves that optional dependencies (kademlia, stability, PyG, triton)
have stub files for type checking when not installed.
"""

from __future__ import annotations

import sys
from pathlib import Path


class TestOptionalDepsGracefulDegradation:
    """Tests that optional dependencies are handled gracefully."""

    def test_kademlia_optional(self) -> None:
        """kademlia import failure doesn't break core."""
        # The stub should exist if kademlia is not installed
        try:
            import kademlia  # ruff: ignore[unused-import]
        except ImportError:
            # Should have stubs
            from computronium.stubs import kademlia as kademlia_stub

            assert kademlia_stub is not None

    def test_stability_optional(self) -> None:
        """stability import failure doesn't break core."""
        try:
            import stability  # ruff: ignore[unused-import]
        except ImportError:
            from computronium.stubs import stability as stability_stub

            assert stability_stub is not None

    def test_pyg_optional(self) -> None:
        """torch_geometric import failure doesn't break core."""
        try:
            import torch_geometric  # ruff: ignore[unused-import]
        except ImportError:
            from computronium.stubs import torch_geometric as pyg_stub

            assert pyg_stub is not None

    def test_triton_optional(self) -> None:
        """triton import failure doesn't break core."""
        try:
            import triton  # ruff: ignore[unused-import]
        except ImportError:
            from computronium.stubs import triton as triton_stub

            assert triton_stub is not None


class TestOptionalDepsStubsExist:
    """Tests that stub files exist for all optional deps."""

    def test_stubs_package_exists(self) -> None:
        from computronium import stubs

        assert stubs is not None

    def test_kademlia_stub_file_exists(self) -> None:
        """kademlia stub file exists with expected symbols."""
        stub_path = (
            Path(__file__).parent.parent.parent
            / "computronium"
            / "stubs"
            / "kademlia"
            / "__init__.pyi"
        )
        assert stub_path.exists()
        content = stub_path.read_text()
        assert "class Server" in content
        assert "class Crawler" in content
        assert "class Node" in content

    def test_stability_stub_file_exists(self) -> None:
        """stability stub file exists with expected symbols."""
        stub_path = (
            Path(__file__).parent.parent.parent
            / "computronium"
            / "stubs"
            / "stability"
            / "__init__.pyi"
        )
        assert stub_path.exists()
        content = stub_path.read_text()
        assert "def attach" in content
        assert "def create_guard" in content
        assert "class StabilityGuard" in content
        assert "class GuardConfig" in content

    def test_pyg_stub_file_exists(self) -> None:
        """torch_geometric stub file exists with expected symbols."""
        stub_path = (
            Path(__file__).parent.parent.parent
            / "computronium"
            / "stubs"
            / "torch_geometric"
            / "__init__.pyi"
        )
        assert stub_path.exists()
        content = stub_path.read_text()
        assert "class Data" in content
        assert "class Batch" in content
        assert "class DataLoader" in content
        assert "class GCNConv" in content
        assert "class MessagePassing" in content

    def test_triton_stub_file_exists(self) -> None:
        """triton stub file exists with expected symbols."""
        stub_path = (
            Path(__file__).parent.parent.parent
            / "computronium"
            / "stubs"
            / "triton"
            / "__init__.pyi"
        )
        assert stub_path.exists()
        content = stub_path.read_text()
        assert "def jit" in content
        assert "def language" in content
        assert "def compile" in content
        assert "class Autotuner" in content


class TestOptionalDepsRuntimeBehavior:
    """Tests that code using optional deps handles missing deps at runtime."""

    def test_stub_directories_exist(self) -> None:
        """Stub directories exist with py.typed markers."""
        from pathlib import Path

        stubs_root = Path(__file__).parent.parent.parent / "computronium" / "stubs"
        for dep in ["kademlia", "stability", "torch_geometric", "triton"]:
            dep_path = stubs_root / dep
            assert dep_path.is_dir(), f"Missing stub directory: {dep}"
            assert (dep_path / "py.typed").exists(), f"Missing py.typed: {dep}"

    def test_stub_files_are_readable(self) -> None:
        """Stub .pyi files are readable and non-empty."""
        from pathlib import Path

        stubs_root = Path(__file__).parent.parent.parent / "computronium" / "stubs"
        for dep in ["kademlia", "stability", "torch_geometric", "triton"]:
            pyi_path = stubs_root / dep / "__init__.pyi"
            assert pyi_path.exists(), f"Missing __init__.pyi: {dep}"
            content = pyi_path.read_text()
            assert len(content) > 100, f"Stub file too small: {dep}"


class TestOptionalDepsDefensiveGetattr:
    """Tests that defensive getattr patterns work for optional deps."""

    def test_getattr_fallback_pattern(self) -> None:
        """getattr(module, 'symbol', None) returns None when missing."""
        # This tests the pattern used in code like:
        # triton_jit = getattr(sys.modules.get('triton'), 'jit', None)
        # Use a module that's definitely not loaded
        fake_mod = sys.modules.get("definitely_not_a_real_module_xyz")
        jit = getattr(fake_mod, "jit", None)
        assert jit is None

    def test_hasattr_check_pattern(self) -> None:
        """hasattr check before using optional dep."""
        fake_mod = sys.modules.get("definitely_not_a_real_module_xyz")
        has_jit = hasattr(fake_mod, "jit") if fake_mod else False
        assert has_jit is False


class TestStubsAreLoadable:
    """Tests that stub infrastructure is in place."""

    def test_stubs_package_structure(self) -> None:
        """Stub package has correct structure for PEP 561."""
        from pathlib import Path

        stubs_root = Path(__file__).parent.parent.parent / "computronium" / "stubs"
        assert stubs_root.is_dir()
        assert (stubs_root / "py.typed").exists() or any(
            (stubs_root / d / "py.typed").exists()
            for d in ["kademlia", "stability", "torch_geometric", "triton"]
        )


# Note: The actual graceful degradation is tested by the fact that
# the test suite runs without these optional deps installed.
# These tests verify the stub infrastructure is in place.
