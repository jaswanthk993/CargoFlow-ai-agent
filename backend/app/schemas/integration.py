"""Pydantic schemas for integrations, webhooks, email delivery, and SSO."""

import uuid
from datetime import datetime
from typing import Any, Literal

from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _validate_http_base_url(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        raise ValueError("base_url must be a valid http:// or https:// URL")
    return cleaned


class IntegrationEndpointCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    provider_type: Literal["carrier", "tms", "erp", "webhook"] = "webhook"
    provider_name: str = Field(min_length=2, max_length=64)
    base_url: str | None = Field(default=None, max_length=500)
    config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str | None) -> str | None:
        return _validate_http_base_url(value)


class IntegrationEndpointUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    base_url: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
    config: dict[str, Any] | None = None

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str | None) -> str | None:
        return _validate_http_base_url(value)


class IntegrationEndpointResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    provider_type: str
    provider_name: str
    base_url: str | None = None
    secret_preview: str
    is_active: bool
    config: dict[str, Any]
    last_event_at: datetime | None = None
    created_at: datetime


class IntegrationEndpointCreatedResponse(IntegrationEndpointResponse):
    """Returned only upon creation so the admin can copy the signing secret once."""

    signing_secret: str


class WebhookInboundPayload(BaseModel):
    external_event_id: str = Field(min_length=1, max_length=128)
    event_type: str = Field(min_length=2, max_length=64)
    shipment_reference: str = Field(min_length=2, max_length=100)
    title: str | None = Field(default=None, max_length=200)
    description: str | None = None
    location: str | None = Field(default=None, max_length=200)
    new_status: str | None = None
    new_expected_arrival: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class WebhookEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    integration_id: uuid.UUID | None = None
    provider: str
    external_event_id: str
    event_type: str
    shipment_reference: str | None = None
    status: str
    error_message: str | None = None
    processed_at: datetime | None = None
    created_at: datetime


class CarrierSyncResponse(BaseModel):
    shipment_id: uuid.UUID
    shipment_reference: str
    provider: str
    synced_status: str
    event_recorded: bool
    message: str


class SSOConfigResponse(BaseModel):
    enabled: bool
    provider_name: str
    authorize_url: str | None = None
    state: str | None = None


class SSOExchangeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=2048)
    state: str | None = Field(default=None, max_length=2048)
    redirect_uri: str | None = Field(default=None, max_length=500)
    email_hint: str | None = None
