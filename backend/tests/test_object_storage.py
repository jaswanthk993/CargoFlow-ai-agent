"""Tests for local storage, S3-compatible object storage, traversal prevention, and document deletion."""

import io

from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
import pymupdf
import pytest

from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError
from app.storage.local_storage import LocalStorageBackend
from app.storage.s3_storage import S3StorageBackend


class _FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], tuple[bytes, str]] = {}

    def put_object(self, *, Bucket: str, Key: str, Body: bytes, ACL: str = "private"):
        self.objects[(Bucket, Key)] = (Body, ACL)

    def get_object(self, *, Bucket: str, Key: str):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "Not found"}}, "GetObject")
        data, _ = self.objects[(Bucket, Key)]
        return {"Body": io.BytesIO(data)}

    def delete_object(self, *, Bucket: str, Key: str):
        self.objects.pop((Bucket, Key), None)

    def head_object(self, *, Bucket: str, Key: str):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "404", "Message": "Not found"}}, "HeadObject")
        return {"ContentLength": len(self.objects[(Bucket, Key)][0])}


def test_local_and_s3_storage_backends_and_traversal_guards(tmp_path) -> None:
    local = LocalStorageBackend(str(tmp_path / "local_store"))
    local.save_bytes("org1/ship1/doc.txt", b"hello")
    assert local.exists("org1/ship1/doc.txt") is True
    assert local.read_bytes("org1/ship1/doc.txt") == b"hello"
    local.delete("org1/ship1/doc.txt")
    assert local.exists("org1/ship1/doc.txt") is False

    for bad_key in ("../escape.txt", "org1/../../secret", "bad\x00key.txt", ""):
        with pytest.raises(AppError):
            local.save_bytes(bad_key, b"x")

    fake_s3 = _FakeS3Client()
    s3 = S3StorageBackend(
        bucket_name="cargoflow-private",
        key_prefix="tenant-docs",
        client=fake_s3,
    )
    s3.save_bytes("org1/ship1/inv.pdf", b"%PDF-1.4\n...")
    assert fake_s3.objects[("cargoflow-private", "tenant-docs/org1/ship1/inv.pdf")][1] == "private"
    assert s3.exists("org1/ship1/inv.pdf") is True
    assert s3.read_bytes("org1/ship1/inv.pdf") == b"%PDF-1.4\n..."
    s3.delete("org1/ship1/inv.pdf")
    assert s3.exists("org1/ship1/inv.pdf") is False
    with pytest.raises(NotFoundError):
        s3.read_bytes("org1/ship1/inv.pdf")

    with pytest.raises(AppError):
        s3.save_bytes("../escape.pdf", b"x")


def test_document_upload_download_delete_over_s3_backend(
    client: TestClient, monkeypatch
) -> None:
    fake_s3 = _FakeS3Client()
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setenv("S3_BUCKET_NAME", "cargoflow-e2e-bucket")
    get_settings.cache_clear()

    s3_backend = S3StorageBackend(bucket_name="cargoflow-e2e-bucket", client=fake_s3)
    monkeypatch.setattr("app.storage.local_storage.get_storage_backend", lambda: s3_backend)
    monkeypatch.setattr("app.services.document_service.get_storage_backend", lambda: s3_backend)
    monkeypatch.setattr("app.api.v1.documents.get_storage_backend", lambda: s3_backend)

    try:
        mgr = client.post(
            "/api/v1/auth/login",
            json={"email": "ops.manager@cargoflow.demo", "password": "DemoPassword123!"},
        ).json()["access_token"]
        coord = client.post(
            "/api/v1/auth/login",
            json={"email": "coordinator@cargoflow.demo", "password": "DemoPassword123!"},
        ).json()["access_token"]

        ship_id = client.get("/api/v1/shipments", headers={"Authorization": f"Bearer {mgr}"}).json()["items"][0]["id"]
        doc_pdf = pymupdf.open()
        doc_pdf.new_page().insert_text((72, 72), "COMMERCIAL INVOICE\nTotal Quantity: 100 units")
        pdf_bytes = doc_pdf.tobytes()
        doc_pdf.close()

        up = client.post(
            f"/api/v1/shipments/{ship_id}/documents",
            headers={"Authorization": f"Bearer {coord}"},
            files={"file": ("s3_inv.pdf", pdf_bytes, "application/pdf")},
        )
        assert up.status_code == 201, up.text
        doc_id = up.json()["id"]
        assert len(fake_s3.objects) == 1

        dl = client.get(f"/api/v1/documents/{doc_id}/download", headers={"Authorization": f"Bearer {coord}"})
        assert dl.status_code == 200
        assert dl.content == pdf_bytes

        # Coordinator cannot delete documents; Ops Manager can delete and removes S3 object
        forbid = client.delete(f"/api/v1/documents/{doc_id}", headers={"Authorization": f"Bearer {coord}"})
        assert forbid.status_code == 403

        deleted = client.delete(f"/api/v1/documents/{doc_id}", headers={"Authorization": f"Bearer {mgr}"})
        assert deleted.status_code == 200
        assert len(fake_s3.objects) == 0
    finally:
        get_settings.cache_clear()
