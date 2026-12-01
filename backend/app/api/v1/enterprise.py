"""Enterprise multi-tenant admin, policy, and SLA analytics endpoints (/api/v1/enterprise/*)."""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, get_current_user, require_roles
from app.models.user import User
from app.schemas.auth import UserResponse
from app.schemas.enterprise import (
    AutomationPolicyResponse,
    AutomationPolicyUpdate,
    EnterpriseAnalyticsResponse,
    EnterpriseUserCreate,
    EnterpriseUserUpdate,
    OrganizationResponse,
    OrganizationUpdate,
)
from app.services import enterprise_service

router = APIRouter(prefix="/enterprise", tags=["enterprise"])


@router.get("/organization", response_model=OrganizationResponse)
def get_organization(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    org = enterprise_service.get_organization(db, organization_id=current_user.organization_id)
    return OrganizationResponse.model_validate(org)


@router.patch("/organization", response_model=OrganizationResponse)
def update_organization(
    payload: OrganizationUpdate,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> OrganizationResponse:
    org = enterprise_service.update_organization(db, current_user=current_user, payload=payload)
    return OrganizationResponse.model_validate(org)


@router.get("/users", response_model=list[UserResponse])
def list_users(
    current_user: User = Depends(require_roles(UserRole.ADMIN, UserRole.OPS_MANAGER)),
    db: Session = Depends(get_db),
) -> list[UserResponse]:
    users = enterprise_service.list_org_users(db, organization_id=current_user.organization_id)
    return [UserResponse.model_validate(u) for u in users]


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: EnterpriseUserCreate,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> UserResponse:
    user = enterprise_service.create_org_user(db, current_user=current_user, payload=payload)
    return UserResponse.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: uuid.UUID,
    payload: EnterpriseUserUpdate,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> UserResponse:
    user = enterprise_service.update_org_user(
        db, user_id=user_id, current_user=current_user, payload=payload
    )
    return UserResponse.model_validate(user)


@router.get("/policy", response_model=AutomationPolicyResponse)
def get_policy(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationPolicyResponse:
    policy = enterprise_service.get_or_create_policy(
        db, organization_id=current_user.organization_id
    )
    return AutomationPolicyResponse.model_validate(policy)


@router.put("/policy", response_model=AutomationPolicyResponse)
def update_policy(
    payload: AutomationPolicyUpdate,
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> AutomationPolicyResponse:
    policy = enterprise_service.update_policy(db, current_user=current_user, payload=payload)
    return AutomationPolicyResponse.model_validate(policy)


@router.get("/analytics", response_model=EnterpriseAnalyticsResponse)
def enterprise_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EnterpriseAnalyticsResponse:
    return enterprise_service.get_enterprise_analytics(
        db, organization_id=current_user.organization_id
    )
