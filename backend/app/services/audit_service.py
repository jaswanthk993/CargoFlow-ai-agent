"""Audit trail recording service."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent


def record_audit_event(
    db: Session,
    *,
    organization_id: uuid.UUID,
    actor_type: str,
    actor_id: str,
    event_type: str,
    entity_type: str,
    entity_id: str,
    event_payload: dict[str, Any] | None = None,
) -> AuditEvent:
    """Persist an immutable audit event record inside the current transaction."""
    event = AuditEvent(
        organization_id=organization_id,
        actor_type=actor_type,
        actor_id=actor_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        event_payload=event_payload or {},
    )
    db.add(event)
    return event
