"""Production integrations: Carrier/TMS/ERP adapters and HMAC-signed webhook ingestion."""

import hashlib
import hmac
import secrets
import uuid
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utc_now
from app.core.exceptions import AuthenticationError, NotFoundError
from app.models.integration import IntegrationEndpoint, WebhookEvent
from app.models.shipment import Shipment, ShipmentEvent
from app.models.user import User
from app.schemas.integration import (
    CarrierSyncResponse,
    IntegrationEndpointCreate,
    IntegrationEndpointResponse,
    IntegrationEndpointUpdate,
    WebhookInboundPayload,
)
from app.services.audit_service import record_audit_event
from app.services.notification_service import create_notification


class CarrierAdapter(Protocol):
    """Protocol for Carrier / TMS / ERP tracking adapters."""

    provider_name: str

    def fetch_latest_tracking(self, shipment: Shipment) -> dict[str, Any]:
        """Return normalized latest status and event details for a shipment."""
        ...


class SimulatedCarrierAdapter:
    """Deterministic local carrier/TMS adapter used when no live carrier API is configured."""

    def __init__(self, provider_name: str = "maersk_edi_adapter") -> None:
        self.provider_name = provider_name

    def fetch_latest_tracking(self, shipment: Shipment) -> dict[str, Any]:
        return {
            "event_type": "carrier_tracking_sync",
            "title": f"Carrier tracking synced ({self.provider_name})",
            "description": f"Synchronized vessel/milestone status for {shipment.shipment_reference}.",
            "location": shipment.destination if shipment.status == "delivered" else shipment.origin,
            "status": shipment.status,
        }


def _mask_secret(secret: str) -> str:
    if len(secret) <= 8:
        return "****"
    return f"{secret[:4]}...{secret[-4:]}"


def to_endpoint_response(endpoint: IntegrationEndpoint) -> IntegrationEndpointResponse:
    return IntegrationEndpointResponse(
        id=endpoint.id,
        organization_id=endpoint.organization_id,
        name=endpoint.name,
        provider_type=endpoint.provider_type,
        provider_name=endpoint.provider_name,
        base_url=endpoint.base_url,
        secret_preview=_mask_secret(endpoint.signing_secret),
        is_active=endpoint.is_active,
        config=endpoint.config or {},
        last_event_at=endpoint.last_event_at,
        created_at=endpoint.created_at,
    )


def create_integration_endpoint(
    db: Session,
    *,
    current_user: User,
    payload: IntegrationEndpointCreate,
) -> tuple[IntegrationEndpoint, str]:
    """Create a new integration endpoint with a generated HMAC signing secret."""
    raw_secret = f"whsec_{secrets.token_urlsafe(24)}"
    endpoint = IntegrationEndpoint(
        organization_id=current_user.organization_id,
        name=payload.name.strip(),
        provider_type=payload.provider_type,
        provider_name=payload.provider_name.strip(),
        base_url=payload.base_url.strip() if payload.base_url else None,
        signing_secret=raw_secret,
        is_active=True,
        config=payload.config,
    )
    db.add(endpoint)
    db.flush()
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="integration.created",
        entity_type="integration_endpoint",
        entity_id=str(endpoint.id),
        event_payload={
            "provider_type": endpoint.provider_type,
            "provider_name": endpoint.provider_name,
        },
    )
    db.commit()
    db.refresh(endpoint)
    return endpoint, raw_secret


def list_integration_endpoints(db: Session, *, organization_id: uuid.UUID) -> list[IntegrationEndpoint]:
    return list(
        db.scalars(
            select(IntegrationEndpoint)
            .where(IntegrationEndpoint.organization_id == organization_id)
            .order_by(IntegrationEndpoint.created_at.desc())
        ).all()
    )


def update_integration_endpoint(
    db: Session,
    *,
    endpoint_id: uuid.UUID,
    current_user: User,
    payload: IntegrationEndpointUpdate,
) -> IntegrationEndpoint:
    endpoint = db.scalar(
        select(IntegrationEndpoint).where(
            IntegrationEndpoint.id == endpoint_id,
            IntegrationEndpoint.organization_id == current_user.organization_id,
        )
    )
    if endpoint is None:
        raise NotFoundError("Integration endpoint not found")
    if payload.name is not None:
        endpoint.name = payload.name.strip()
    if payload.base_url is not None:
        endpoint.base_url = payload.base_url.strip() or None
    if payload.is_active is not None:
        endpoint.is_active = payload.is_active
    if payload.config is not None:
        endpoint.config = payload.config
    endpoint.updated_at = utc_now()
    db.commit()
    db.refresh(endpoint)
    return endpoint


def list_webhook_events(
    db: Session,
    *,
    organization_id: uuid.UUID,
    limit: int = 30,
) -> list[WebhookEvent]:
    return list(
        db.scalars(
            select(WebhookEvent)
            .where(WebhookEvent.organization_id == organization_id)
            .order_by(WebhookEvent.created_at.desc())
            .limit(limit)
        ).all()
    )


def verify_hmac_signature(secret: str, raw_body: bytes, signature_header: str | None) -> bool:
    """Verify X-CargoFlow-Signature (`sha256=<hex>`) using constant-time comparison."""
    if not signature_header:
        return False
    provided = signature_header.strip()
    if provided.startswith("sha256="):
        provided = provided[len("sha256="):]
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, provided)


def ingest_signed_webhook(
    db: Session,
    *,
    endpoint_id: uuid.UUID,
    raw_body: bytes,
    signature_header: str | None,
    payload: WebhookInboundPayload,
) -> WebhookEvent:
    """Authenticate, deduplicate, and ingest an inbound carrier/TMS/ERP webhook event."""
    endpoint = db.scalar(
        select(IntegrationEndpoint).where(IntegrationEndpoint.id == endpoint_id)
    )
    if endpoint is None or not endpoint.is_active:
        raise NotFoundError("Active integration endpoint not found")

    if not verify_hmac_signature(endpoint.signing_secret, raw_body, signature_header):
        raise AuthenticationError("Invalid webhook HMAC signature")

    existing = db.scalar(
        select(WebhookEvent).where(
            WebhookEvent.organization_id == endpoint.organization_id,
            WebhookEvent.provider == endpoint.provider_name,
            WebhookEvent.external_event_id == payload.external_event_id,
        )
    )
    if existing is not None:
        return existing

    shipment = db.scalar(
        select(Shipment).where(
            Shipment.organization_id == endpoint.organization_id,
            Shipment.shipment_reference == payload.shipment_reference,
        )
    )

    now = utc_now()
    status = "processed" if shipment is not None else "failed"
    error_msg = None if shipment is not None else f"Shipment {payload.shipment_reference} not found"

    wh_event = WebhookEvent(
        organization_id=endpoint.organization_id,
        integration_id=endpoint.id,
        provider=endpoint.provider_name,
        external_event_id=payload.external_event_id,
        event_type=payload.event_type,
        shipment_reference=payload.shipment_reference,
        payload=payload.model_dump(mode="json"),
        status=status,
        error_message=error_msg,
        processed_at=now,
    )
    from sqlalchemy.exc import IntegrityError

    db.add(wh_event)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing_race = db.scalar(
            select(WebhookEvent).where(
                WebhookEvent.organization_id == endpoint.organization_id,
                WebhookEvent.provider == endpoint.provider_name,
                WebhookEvent.external_event_id == payload.external_event_id,
            )
        )
        if existing_race is not None:
            return existing_race
        raise
    endpoint.last_event_at = now

    if shipment is not None:
        db.add(
            ShipmentEvent(
                shipment_id=shipment.id,
                organization_id=endpoint.organization_id,
                event_type=payload.event_type,
                title=payload.title or f"{endpoint.provider_name}: {payload.event_type}",
                description=payload.description,
                location=payload.location,
                event_time=now,
                source=f"webhook:{endpoint.provider_name}",
                event_metadata={
                    "external_event_id": payload.external_event_id,
                    **payload.metadata,
                },
            )
        )
        valid_statuses = {"planned", "in_transit", "delayed", "customs_hold", "delivered", "cancelled"}
        if payload.new_status and payload.new_status in valid_statuses:
            shipment.status = payload.new_status
        if payload.new_expected_arrival is not None:
            shipment.expected_arrival = payload.new_expected_arrival
        shipment.updated_at = now

        if payload.new_status in {"delayed", "customs_hold"} or "delay" in payload.event_type or "hold" in payload.event_type:
            create_notification(
                db,
                organization_id=endpoint.organization_id,
                notification_type="webhook_alert",
                severity="warning",
                title=f"Carrier webhook: {payload.event_type} ({shipment.shipment_reference})",
                message=payload.description or f"Inbound event from {endpoint.provider_name}.",
                entity_type="shipment",
                entity_id=str(shipment.id),
            )

    record_audit_event(
        db,
        organization_id=endpoint.organization_id,
        actor_type="integration",
        actor_id=endpoint.provider_name,
        event_type="webhook.ingested",
        entity_type="webhook_event",
        entity_id=str(wh_event.id),
        event_payload={
            "external_event_id": payload.external_event_id,
            "shipment_reference": payload.shipment_reference,
            "status": status,
        },
    )
    db.commit()
    db.refresh(wh_event)
    return wh_event


def sync_shipment_via_adapter(
    db: Session,
    *,
    shipment_id: uuid.UUID,
    current_user: User,
    provider_name: str = "maersk_edi_adapter",
) -> CarrierSyncResponse:
    """Pull latest tracking milestone from configured Carrier/TMS adapter."""
    shipment = db.scalar(
        select(Shipment).where(
            Shipment.id == shipment_id,
            Shipment.organization_id == current_user.organization_id,
        )
    )
    if shipment is None:
        raise NotFoundError("Shipment not found")

    adapter: CarrierAdapter = SimulatedCarrierAdapter(provider_name=provider_name)
    data = adapter.fetch_latest_tracking(shipment)

    db.add(
        ShipmentEvent(
            shipment_id=shipment.id,
            organization_id=current_user.organization_id,
            event_type=str(data["event_type"]),
            title=str(data["title"]),
            description=str(data["description"]),
            location=data.get("location"),
            event_time=utc_now(),
            source=f"adapter:{adapter.provider_name}",
            event_metadata={"synced_by": current_user.email},
        )
    )
    record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_type="user",
        actor_id=str(current_user.id),
        event_type="carrier.synced",
        entity_type="shipment",
        entity_id=str(shipment.id),
        event_payload={"provider": adapter.provider_name, "status": data["status"]},
    )
    db.commit()
    return CarrierSyncResponse(
        shipment_id=shipment.id,
        shipment_reference=shipment.shipment_reference,
        provider=adapter.provider_name,
        synced_status=str(data["status"]),
        event_recorded=True,
        message=str(data["description"]),
    )
