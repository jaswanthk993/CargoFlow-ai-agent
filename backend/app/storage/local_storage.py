"""Local filesystem private storage backend for development."""

from pathlib import Path

from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError
from app.storage.base_storage import BaseStorage, sanitize_storage_key


class LocalStorageBackend(BaseStorage):
    """Stores files inside a configured private directory with path-traversal protection."""

    def __init__(self, root_path: str | None = None) -> None:
        base = root_path or get_settings().local_storage_path
        self.root = Path(base).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_safe_path(self, storage_key: str) -> Path:
        safe_key = sanitize_storage_key(storage_key)
        candidate = (self.root / safe_key).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise AppError("Invalid storage key path", status_code=400, code="invalid_storage_key") from exc
        return candidate

    def save_bytes(self, storage_key: str, content: bytes) -> None:
        target = self._resolve_safe_path(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def read_bytes(self, storage_key: str) -> bytes:
        target = self._resolve_safe_path(storage_key)
        if not target.is_file():
            raise NotFoundError("Stored document file not found")
        return target.read_bytes()

    def delete(self, storage_key: str) -> None:
        target = self._resolve_safe_path(storage_key)
        if target.is_file():
            target.unlink()

    def exists(self, storage_key: str) -> bool:
        target = self._resolve_safe_path(storage_key)
        return target.is_file()


def get_storage_backend() -> BaseStorage:
    """Return configured storage backend instance (local or S3-compatible)."""
    from app.storage.s3_storage import S3StorageBackend

    settings = get_settings()
    if settings.storage_backend == "s3":
        return S3StorageBackend(
            bucket_name=settings.s3_bucket_name,
            endpoint_url=settings.s3_endpoint_url or None,
            access_key_id=settings.s3_access_key_id or None,
            secret_access_key=settings.s3_secret_access_key or None,
            region_name=settings.s3_region,
            use_ssl=settings.s3_use_ssl,
            key_prefix=settings.s3_key_prefix,
        )
    return LocalStorageBackend()
