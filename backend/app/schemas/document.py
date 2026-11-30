"""Pydantic schemas for documents, extracted fields, and AI extraction contracts."""

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class DocumentType(str, Enum):
    COMMERCIAL_INVOICE = "commercial_invoice"
    PACKING_LIST = "packing_list"
    BILL_OF_LADING = "bill_of_lading"
    PURCHASE_ORDER = "purchase_order"
    SHIPPING_INSTRUCTIONS = "shipping_instructions"
    DELIVERY_ORDER = "delivery_order"
    SUPPORTING_DOCUMENT = "supporting_document"
    UNKNOWN = "unknown"


class ProcessingStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ReviewStatus(str, Enum):
    PENDING_REVIEW = "pending_review"
    NEEDS_REVIEW = "needs_review"
    CONFIRMED = "confirmed"
    CORRECTED = "corrected"
    REJECTED = "rejected"


class ExtractedFieldSchema(BaseModel):
    """Structured field item emitted by document extraction."""

    field_name: str
    extracted_value: str | None = None
    normalized_value: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    page_number: int | None = None
    source_text: str | None = None


class DocumentExtractionOutput(BaseModel):
    """Schema-validated output from Document Intelligence extraction."""

    document_type: DocumentType = DocumentType.UNKNOWN
    classification_confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    fields: list[ExtractedFieldSchema] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ExtractedFieldResponse(BaseModel):
    """API response schema for an extracted document field."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    field_name: str
    extracted_value: str | None
    normalized_value: str | None
    confidence: float
    page_number: int | None
    source_text: str | None
    review_status: str
    reviewed_by: uuid.UUID | None
    created_at: datetime


class ExtractedFieldUpdate(BaseModel):
    """Human review or correction payload for an extracted field."""

    extracted_value: str | None = None
    normalized_value: str | None = None
    review_status: ReviewStatus = ReviewStatus.CONFIRMED


class DocumentResponse(BaseModel):
    """API response schema for a document record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    shipment_id: uuid.UUID
    organization_id: uuid.UUID
    document_type: str
    original_filename: str
    mime_type: str
    file_size: int
    checksum: str
    processing_status: str
    processing_error: str | None
    scan_status: str = "not_scanned"
    scan_result: str | None = None
    scanned_at: datetime | None = None
    job_id: uuid.UUID | None = None
    raw_text_excerpt: str | None
    uploaded_by: uuid.UUID | None
    created_at: datetime


class DocumentDetailResponse(DocumentResponse):
    """Document details including extracted fields."""

    extracted_fields: list[ExtractedFieldResponse] = Field(default_factory=list)


class DocumentListResponse(BaseModel):
    """Paginated document list response."""

    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int
