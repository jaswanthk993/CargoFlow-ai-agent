"""Abstract private file storage interface and safe storage key validation."""

from abc import ABC, abstractmethod
from pathlib import PurePosixPath

from app.core.exceptions import AppError


def sanitize_storage_key(storage_key: str) -> str:
    """Validate storage key against path traversal, null bytes, and leading slashes."""
    if not storage_key or "\x00" in storage_key:
        raise AppError("Invalid storage key", status_code=400, code="invalid_storage_key")
    normalized = storage_key.replace("\\", "/").lstrip("/")
    parts = PurePosixPath(normalized).parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise AppError("Invalid storage key path", status_code=400, code="invalid_storage_key")
    return "/".join(parts)


class BaseStorage(ABC):
    """Abstract storage backend for uploaded shipping documents."""

    @abstractmethod
    def save_bytes(self, storage_key: str, content: bytes) -> None:
        """Persist raw bytes under the given private storage key."""

    @abstractmethod
    def read_bytes(self, storage_key: str) -> bytes:
        """Retrieve raw bytes for the given storage key."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete the stored object if it exists."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Return True if the stored object exists."""
