"""Authentication and user Pydantic schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    """Credentials payload for user authentication."""

    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class OrganizationSummary(BaseModel):
    """Compact organization payload returned inside user responses."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    organization_type: str


class UserResponse(BaseModel):
    """Authenticated user profile response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    email: EmailStr
    role: str
    organization_id: uuid.UUID
    is_active: bool
    created_at: datetime
    organization: OrganizationSummary | None = None


class TokenResponse(BaseModel):
    """JWT access token response issued on successful login."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse
