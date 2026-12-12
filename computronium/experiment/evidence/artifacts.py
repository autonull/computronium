"""Artifact value types and external-store adapters.

An artifact is content addressed by digest. Small payloads travel in
``Artifact.bytes``; large ones live in an external store behind an
``ExternalStore`` adapter and travel as a URI plus checksum. There is
no database here: an ``Artifact`` is a value a record carries, and
persistence (if any) is the caller's ExperimentBatch file.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any


class ArtifactRole(StrEnum):
    """Role of an artifact in the experiment."""

    CONFIG = "config"
    FIGURE = "figure"
    REPRODUCER = "reproducer"
    KERNEL = "kernel"
    MODEL_CHECKPOINT = "model_checkpoint"
    LOG = "log"
    DATA = "data"
    OTHER = "other"


class ArtifactStorage(StrEnum):
    """Storage backend for an artifact."""

    INLINE = "inline"  # Bytes carried on the Artifact value
    EXTERNAL = "external"  # Stored externally, manifest in DB


@dataclass(frozen=True, slots=True)
class ArtifactInput:
    """Input for storing an artifact."""

    bytes: bytes | None = None
    role: ArtifactRole = ArtifactRole.OTHER
    external_uri: str | None = None
    external_size: int | None = None
    external_checksum: str | None = None
    digest: str | None = None  # Pre-computed digest (optional)

    def __post_init__(self) -> None:
        if self.bytes is None and self.external_uri is None:
            raise ValueError("Either bytes or external_uri must be provided")
        if self.bytes is not None and self.external_uri is not None:
            raise ValueError("Provide either bytes or external_uri, not both")


@dataclass(frozen=True, slots=True)
class Artifact:
    """Stored artifact metadata."""

    digest: str
    role: ArtifactRole
    storage: ArtifactStorage
    size: int
    record_id: str
    created_at: str
    # Inline storage
    bytes: bytes | None = None
    # External storage
    external_uri: str | None = None
    external_checksum: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "digest": self.digest,
            "role": self.role.value,
            "storage": self.storage.value,
            "size": self.size,
            "record_id": self.record_id,
            "created_at": self.created_at,
            "external_uri": self.external_uri,
            "external_checksum": self.external_checksum,
        }


# =============================================================================
# External Store Adapters (S3, GCS, etc.)
# =============================================================================


class ExternalStore:
    """Abstract base for external artifact stores."""

    def put(self, digest: str, data: bytes) -> tuple[str, str]:
        """Store data externally. Returns (uri, checksum)."""
        raise NotImplementedError

    def get(self, uri: str) -> bytes | None:
        """Retrieve data from external URI."""
        raise NotImplementedError

    def delete(self, uri: str) -> bool:
        """Delete external artifact."""
        raise NotImplementedError


class FilesystemExternalStore(ExternalStore):
    """External artifact store on local filesystem."""

    def __init__(self, base_path: Path) -> None:
        self.base_path = base_path
        self.base_path.mkdir(parents=True, exist_ok=True)

    def put(self, digest: str, data: bytes) -> tuple[str, str]:
        path = self.base_path / digest[:2] / digest
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return f"file://{path.absolute()}", digest

    def get(self, uri: str) -> bytes | None:
        if uri.startswith("file://"):
            path = Path(uri[7:])
            if path.exists():
                return path.read_bytes()
        return None

    def delete(self, uri: str) -> bool:
        if uri.startswith("file://"):
            path = Path(uri[7:])
            if path.exists():
                path.unlink()
                return True
        return False


__all__ = [
    "Artifact",
    "ArtifactInput",
    "ArtifactRole",
    "ArtifactStorage",
    "ExternalStore",
    "FilesystemExternalStore",
]
