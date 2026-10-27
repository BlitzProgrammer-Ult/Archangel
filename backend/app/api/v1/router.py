
"""Aggregates all version 1 API routers."""

from fastapi import APIRouter

from app.api.v1.alerts import router as alerts_router
from app.api.v1.endpoints import router as endpoints_router
from app.api.v1.events import router as events_router
from app.api.v1.health import router as health_router


api_router = APIRouter()

# Existing Phase 1-6 routes
api_router.include_router(health_router)
api_router.include_router(endpoints_router)
api_router.include_router(events_router)

# Phase 7: Security Alerts API
api_router.include_router(alerts_router)
