"""S3-compatible private object storage backend using boto3."""

from typing import Any

import boto3
from botocore.exceptions import ClientError

from app.core.exceptions import AppError, NotFoundError
from app.storage.base_storage import BaseStorage, sanitize_storage_key


class S3StorageBackend(BaseStorage):
    """Stores private documents in an S3-compatible bucket (AWS S3, MinIO, Cloudflare R2)."""

    def __init__(
        self,
        *,
        bucket_name: str,
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        region_name: str = "us-east-1",
        use_ssl: bool = True,
        key_prefix: str = "documents",
        client: Any | None = None,
    ) -> None:
        if not bucket_name.strip():
            raise AppError("S3 bucket name must be configured.", status_code=500, code="storage_misconfigured")
        self._bucket_name = bucket_name.strip()
        self._key_prefix = key_prefix.strip().strip("/")
        if client is not None:
            self._client = client
        else:
            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint_url or None,
                aws_access_key_id=access_key_id or None,
                aws_secret_access_key=secret_access_key or None,
                region_name=region_name,
                use_ssl=use_ssl,
            )

    def _object_key(self, storage_key: str) -> str:
        safe_key = sanitize_storage_key(storage_key)
        return f"{self._key_prefix}/{safe_key}" if self._key_prefix else safe_key

    def save_bytes(self, storage_key: str, content: bytes) -> None:
        obj_key = self._object_key(storage_key)
        try:
            self._client.put_object(
                Bucket=self._bucket_name,
                Key=obj_key,
                Body=content,
                ACL="private",
            )
        except ClientError as exc:
            raise AppError("Object storage upload failed", status_code=502, code="storage_error") from exc

    def read_bytes(self, storage_key: str) -> bytes:
        obj_key = self._object_key(storage_key)
        try:
            resp = self._client.get_object(Bucket=self._bucket_name, Key=obj_key)
            body = resp["Body"]
            return body.read() if hasattr(body, "read") else bytes(body)
        except ClientError as exc:
            err_code = str(exc.response.get("Error", {}).get("Code", ""))
            if err_code in {"NoSuchKey", "404", "NotFound"}:
                raise NotFoundError("Stored document object not found") from exc
            raise AppError("Object storage download failed", status_code=502, code="storage_error") from exc

    def delete(self, storage_key: str) -> None:
        obj_key = self._object_key(storage_key)
        try:
            self._client.delete_object(Bucket=self._bucket_name, Key=obj_key)
        except ClientError as exc:
            raise AppError("Object storage deletion failed", status_code=502, code="storage_error") from exc

    def exists(self, storage_key: str) -> bool:
        obj_key = self._object_key(storage_key)
        try:
            self._client.head_object(Bucket=self._bucket_name, Key=obj_key)
            return True
        except ClientError as exc:
            err_code = str(exc.response.get("Error", {}).get("Code", ""))
            if err_code in {"NoSuchKey", "404", "NotFound"}:
                return False
            raise AppError("Object storage check failed", status_code=502, code="storage_error") from exc
