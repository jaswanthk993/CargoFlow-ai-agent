# CargoFlow AI — Object Storage Guide

CargoFlow AI decouples document persistence from domain and agent logic via `BaseStorage` (`backend/app/storage/base_storage.py`).

## Backends

1. **`LocalStorageBackend` (`STORAGE_BACKEND=local`):**
   - Stores files under `LOCAL_STORAGE_PATH` (`./storage_data` in dev, `/app/storage_data` volume in Docker).
   - Enforces `sanitize_storage_key` and `.resolve().relative_to(root)` traversal checks.
2. **`S3StorageBackend` (`STORAGE_BACKEND=s3`):**
   - Connects via `boto3` to any S3-compatible endpoint (`S3_ENDPOINT_URL` for MinIO/R2, or standard AWS S3).
   - Keys are normalized and prefixed under `{S3_KEY_PREFIX}/{organization_id}/{shipment_id}/{doc_id}_{clean_name}`.
   - Uploads specify `ACL="private"`; files are never exposed via public URLs and are streamed only through authenticated, organization-scoped `GET /api/v1/documents/{document_id}/download` (with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`).

## Quarantined Objects & Retention Deletion

- Files flagged by ClamAV (`scan_status == "quarantined"`) are segregated under `quarantine/{organization_id}/...`, blocked from processing (`422 quarantined_document`) and blocked from download (`422 quarantined_document`).
- Authorized `admin` and `ops_manager` users can delete documents via `DELETE /api/v1/documents/{document_id}`, which removes both the underlying object in local/S3 storage and the metadata record while recording a `document.deleted` audit event.
