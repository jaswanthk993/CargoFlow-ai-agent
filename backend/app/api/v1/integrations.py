"""Production integrations & inbound webhook endpoints (/api/v1/integrations/*)."""

import json
import uuid

from fastapi import APIRouter, Depends, Header, Query, Request, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import UserRole, get_current_user, require_roles
from app.models.user import User
from app.schemas.integration import (
    CarrierSyncResponse,
    IntegrationEndpointCreate,
    IntegrationEndpointCreatedResponse,
    IntegrationEndpointResponse,
    IntegrationEndpointUpdate,
    WebhookEventResponse,
    WebhookInboundPayload,
)
from app.services import integration_service

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("/endpoints", response_model=list[IntegrationEndpointResponse])
def list_endpoints(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER)),
    db: Session = Depends(get_db),
) -> list[IntegrationEndpointResponse]:
    endpoints = integration_service.list_integration_endpoints(
        db, organization_id=current_user.organization_id
    )
    return [integration_service.to_endpoint_response(ep) for ep in endpoints]


@router.post(
    "/endpoints",
    response_model=IntegrationEndpointCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_endpoint(
    payload: IntegrationEndpointCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER)),
    db: Session = Depends(get_db),
) -> IntegrationEndpointCreatedResponse:
    ep, raw_secret = integration_service.create_integration_endpoint(
        db, current_user=current_user, payload=payload
    )
    base = integration_service.to_endpoint_response(ep)
    return IntegrationEndpointCreatedResponse(
        **base.model_dump(),
        signing_secret=raw_secret,
    )


@router.patch("/endpoints/{endpoint_id}", response_model=IntegrationEndpointResponse)
def update_endpoint(
    endpoint_id: uuid.UUID,
    payload: IntegrationEndpointUpdate,
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER)),
    db: Session = Depends(get_db),
) -> IntegrationEndpointResponse:
    ep = integration_service.update_integration_endpoint(
        db, endpoint_id=endpoint_id, current_user=current_user, payload=payload
    )
    return integration_service.to_endpoint_response(ep)


@router.get("/webhook-events", response_model=list[WebhookEventResponse])
def list_webhook_events(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER)),
    db: Session = Depends(get_db),
) -> list[WebhookEventResponse]:
    events = integration_service.list_webhook_events(
        db, organization_id=current_user.organization_id, limit=limit
    )
    return [WebhookEventResponse.model_validate(ev) for ev in events]


@router.post("/webhooks/{endpoint_id}", response_model=WebhookEventResponse)
async def receive_webhook(
    endpoint_id: uuid.UUID,
    request: Request,
    x_cargoflow_signature: str | None = Header(default=None, alias="X-CargoFlow-Signature"),
    db: Session = Depends(get_db),
) -> WebhookEventResponse:
    """Receive HMAC-SHA256 signed carrier/TMS/ERP webhook events."""
    max_bytes = 2 * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            raise AppError("Webhook payload exceeds maximum allowed size (2 MB).", status_code=413, code="payload_too_large")
        chunks.append(chunk)
    raw_body = b"".join(chunks)
    try:
        parsed_json = json.loads(raw_body.decode("utf-8"))
        payload = WebhookInboundPayload.model_validate(parsed_json)
    except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
        raise AppError(f"Invalid webhook JSON payload: {exc}", status_code=422, code="validation_error") from exc

    ev = integration_service.ingest_signed_webhook(
        db,
        endpoint_id=endpoint_id,
        raw_body=raw_body,
        signature_header=x_cargoflow_signature,
        payload=payload,
    )
    return WebhookEventResponse.model_validate(ev)


@router.post("/sync-carrier/{shipment_id}", response_model=CarrierSyncResponse)
def sync_carrier(
    shipment_id: uuid.UUID,
    provider_name: str = Query(default="maersk_edi_adapter", min_length=2, max_length=64),
    current_user: User = Depends(
        require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER, UserRole.COORDINATOR)
    ),
    db: Session = Depends(get_db),
) -> CarrierSyncResponse:
    """Sync latest carrier tracking milestone for a shipment."""
    return integration_service.sync_shipment_via_adapter(
        db,
        shipment_id=shipment_id,
        current_user=current_user,
        provider_name=provider_name,
    )
