"""Object storage abstraction.

The rest of the app depends only on the ObjectStorage interface. The local
filesystem implementation is the default; a MinIO/S3 adapter would implement
the same interface later (see docs/adrs).
"""

from abc import ABC, abstractmethod
from pathlib import Path

from app.core.config import get_settings


class ObjectStorage(ABC):
    """Immutable, hash-addressed object storage."""

    @abstractmethod
    def put(self, key: str, data: bytes) -> str:
        """Store bytes under key; returns the storage key."""

    @abstractmethod
    def get(self, key: str) -> bytes:
        """Read bytes stored under key."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Whether an object exists under key."""

    @abstractmethod
    def public_url(self, key: str) -> str:
        """A URL/path under which a stored object can be served."""

    def list_keys(self) -> list[str]:  # noqa: B027 - optional capability
        """All keys currently in the store (integrity/orphan checks)."""
        return []

    def assert_writable(self) -> None:  # noqa: B027 - default no-op for read-only backends
        """Raise if the backend cannot currently accept writes."""


class LocalFilesystemStorage(ObjectStorage):
    """Local filesystem implementation: ./data/storage/<key>."""

    def __init__(self, root: str | None = None) -> None:
        self.root = (Path(root or get_settings().storage_path)).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        """Normalize a storage key and confine the result inside the root.

        Defence in depth (audit S-2): after backslash normalization and the
        obvious `..`/absolute checks, the candidate is resolved against the
        filesystem and verified to still live inside the storage root. This
        catches every traversal form - URL-encoded `%2e%2e`, nested
        `a/../..`, Windows drive letters and any encoding a middleware may
        have already decoded - without relying on pattern enumeration.
        """
        if not key or "\x00" in key:
            msg = f"Invalid storage key: {key!r}"
            raise ValueError(msg)
        clean = Path(key.replace("\\", "/"))
        # A ":" *within* a part (not just a bare ":" part) must be rejected:
        # drive letters ("C:/...") parse as absolute on Windows but as an
        # ordinary relative path on POSIX, so is_absolute() alone does not
        # catch them there. This also covers NTFS ADS-style ("file:stream")
        # keys. Deterministic on every platform.
        if clean.is_absolute() or ".." in clean.parts or any(":" in p for p in clean.parts):
            msg = f"Invalid storage key: {key!r}"
            raise ValueError(msg)
        candidate = (self.root / clean).resolve()
        if candidate != self.root and self.root not in candidate.parents:
            msg = f"Invalid storage key: {key!r}"
            raise ValueError(msg)
        return candidate

    def put(self, key: str, data: bytes) -> str:
        target = self._resolve(key)
        if target.exists():
            # Immutable by contract: never overwrite an original artifact.
            existing = target.read_bytes()
            if existing == data:
                return key
            msg = f"Refusing to overwrite existing object: {key}"
            raise RuntimeError(msg)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def get(self, key: str) -> bytes:
        target = self._resolve(key)
        if not target.exists():
            msg = f"Object not found: {key}"
            raise KeyError(msg)
        return target.read_bytes()

    def exists(self, key: str) -> bool:
        return self._resolve(key).exists()

    def list_keys(self) -> list[str]:
        return sorted(
            p.relative_to(self.root).as_posix()
            for p in self.root.rglob("*")
            if p.is_file()
        )

    def public_url(self, key: str) -> str:
        return f"/api/v1/storage/{key}"

    def assert_writable(self) -> None:
        probe = self._resolve(".write-probe")
        try:
            probe.write_bytes(b"ok")
            probe.unlink()
        except Exception as exc:
            msg = f"Storage not writable: {self.root}"
            raise RuntimeError(msg) from exc


def get_storage() -> ObjectStorage:
    mode = get_settings().storage_mode
    if mode == "local":
        return LocalFilesystemStorage()
    msg = f"Unsupported STORAGE_MODE: {mode}"
    raise ValueError(msg)
