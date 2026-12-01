"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1.agents import router as agents_router
from app.api.v1.auth import router as auth_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.demo import router as demo_router
from app.api.v1.documents import router as documents_router
from app.api.v1.enterprise import router as enterprise_router
from app.api.v1.exceptions import router as exceptions_router
from app.api.v1.health import router as health_router
from app.api.v1.integrations import router as integrations_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.resolutions import router as resolutions_router
from app.api.v1.shipments import router as shipments_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(shipments_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(exceptions_router)
api_v1_router.include_router(resolutions_router)
api_v1_router.include_router(agents_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(jobs_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(integrations_router)
api_v1_router.include_router(enterprise_router)
api_v1_router.include_router(demo_router)
