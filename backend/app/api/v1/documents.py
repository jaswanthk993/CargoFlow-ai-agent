"""Document upload, processing, and extracted-field review endpoints."""

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import UserRole, get_current_user, require_roles
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.document import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentType,
    ExtractedFieldResponse,
    ExtractedFieldUpdate,
    ProcessingStatus,
)
from app.services import document_service
from app.services.shipment_service import get_shipment_for_org
from app.storage.local_storage import get_storage_backend

router = APIRouter(tags=["documents"])


async def _read_upload_bounded(upload: UploadFile, max_bytes: int) -> bytes:
    """Read multipart upload in 64KB chunks, aborting immediately if size exceeds limit."""
    chunks: list[bytes] = []
    total = 0
    chunk_size = 64 * 1024
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise AppError(
                f"File size exceeds maximum limit of {max_bytes // (1024 * 1024)} MB.",
                status_code=413,
                code="file_too_large",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(
    "/shipments/{shipment_id}/documents",
    response_model=DocumentDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    shipment_id: uuid.UUID,
    file: UploadFile = File(...),
    document_type: DocumentType | None = Form(default=None),
    auto_process: bool = Form(default=True),
    async_processing: bool = Form(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    """Upload a shipping document (PDF, DOCX, XLSX, PNG, JPEG, CSV) linked to a shipment."""
    max_bytes = get_settings().max_upload_size_mb * 1024 * 1024
    content = await _read_upload_bounded(file, max_bytes)
    doc = document_service.upload_shipment_document(
        db,
        shipment_id=shipment_id,
        current_user=current_user,
        filename=file.filename or "upload",
        mime_type=file.content_type,
        content=content,
        declared_document_type=document_type,
        auto_process=auto_process,
        async_processing=async_processing,
    )
    return DocumentDetailResponse.model_validate(doc)


@router.get("/shipments/{shipment_id}/documents", response_model=list[DocumentResponse])
def list_shipment_documents(
    shipment_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    """List all documents linked to a shipment in the caller's organization."""
    get_shipment_for_org(db, shipment_id=shipment_id, organization_id=current_user.organization_id)
    docs, _ = document_service.list_documents(
        db,
        organization_id=current_user.organization_id,
        shipment_id=shipment_id,
        page=1,
        page_size=100,
    )
    return [DocumentResponse.model_validate(doc) for doc in docs]


@router.get("/documents", response_model=DocumentListResponse)
def list_all_documents(
    shipment_id: uuid.UUID | None = Query(default=None),
    document_type: DocumentType | None = Query(default=None),
    processing_status: ProcessingStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """List documents across the authenticated user's organization."""
    docs, total = document_service.list_documents(
        db,
        organization_id=current_user.organization_id,
        shipment_id=shipment_id,
        document_type=document_type.value if document_type else None,
        processing_status=processing_status.value if processing_status else None,
        page=page,
        page_size=page_size,
    )
    return DocumentListResponse(
        items=[DocumentResponse.model_validate(d) for d in docs],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/documents/{document_id}", response_model=DocumentDetailResponse)
def get_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    """Get document metadata and extracted fields."""
    doc = document_service.get_document_for_org(
        db,
        document_id=document_id,
        organization_id=current_user.organization_id,
    )
    return DocumentDetailResponse.model_validate(doc)


@router.get("/documents/{document_id}/download")
def download_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Download the stored raw document securely within the caller's organization."""
    doc = document_service.get_document_for_org(
        db,
        document_id=document_id,
        organization_id=current_user.organization_id,
    )
    from app.core.config import get_settings

    if doc.scan_status == "quarantined":
        raise AppError(
            "Quarantined documents cannot be downloaded.",
            status_code=422,
            code="quarantined_document",
        )
    if get_settings().malware_scan_enabled and doc.scan_status != "clean":
        raise AppError(
            "Document cannot be downloaded until malware scanning completes cleanly.",
            status_code=422,
            code="document_not_scanned",
        )
    raw = get_storage_backend().read_bytes(doc.storage_key)
    safe_name = (
        "".join(ch for ch in doc.original_filename if ord(ch) >= 32 and ch != "\x7f")
        .replace('"', "")
        .replace("\\", "_")
        .strip()
        or "document"
    )
    return Response(
        content=raw,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/documents/{document_id}/fields", response_model=list[ExtractedFieldResponse])
def get_document_fields(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ExtractedFieldResponse]:
    """Return extracted fields and provenance for a document."""
    doc = document_service.get_document_for_org(
        db,
        document_id=document_id,
        organization_id=current_user.organization_id,
    )
    return [ExtractedFieldResponse.model_validate(f) for f in doc.extracted_fields]


@router.post("/documents/{document_id}/process", response_model=DocumentDetailResponse)
def process_document_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    """Trigger or re-run document classification and structured extraction."""
    doc = document_service.get_document_for_org(
        db,
        document_id=document_id,
        organization_id=current_user.organization_id,
    )
    processed = document_service.process_document(db, document=doc, actor_id=str(current_user.id))
    return DocumentDetailResponse.model_validate(processed)


@router.patch(
    "/documents/{document_id}/fields/{field_id}",
    response_model=ExtractedFieldResponse,
)
def review_document_field(
    document_id: uuid.UUID,
    field_id: uuid.UUID,
    payload: ExtractedFieldUpdate,
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> ExtractedFieldResponse:
    """Confirm or correct an extracted field value."""
    doc = document_service.get_document_for_org(
        db,
        document_id=document_id,
        organization_id=current_user.organization_id,
    )
    updated = document_service.review_extracted_field(
        db,
        document=doc,
        field_id=field_id,
        current_user=current_user,
        payload=payload,
    )
    return ExtractedFieldResponse.model_validate(updated)


@router.delete("/documents/{document_id}", response_model=MessageResponse)
def delete_document_endpoint(
    document_id: uuid.UUID,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER)),
    db: Session = Depends(get_db),
) -> MessageResponse:
    """Delete a document and its underlying private stored object (admin / ops_manager)."""
    doc = document_service.get_document_for_org(
        db,
        document_id=document_id,
        organization_id=current_user.organization_id,
    )
    document_service.delete_document(db, document=doc, current_user=current_user)
    return MessageResponse(message="Document deleted")
