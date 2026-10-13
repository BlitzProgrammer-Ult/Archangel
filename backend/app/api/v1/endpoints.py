"""API routes for monitored endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.endpoint import Endpoint
from app.schemas.endpoint import EndpointCreate, EndpointRead
from app.services.endpoint_monitor import get_endpoint_status


router = APIRouter(prefix="/endpoints", tags=["endpoints"])


def serialize_endpoint(endpoint: Endpoint) -> EndpointRead:
    """Return endpoint information with its calculated status."""

    return EndpointRead(
        id=endpoint.id,
        hostname=endpoint.hostname,
        operating_system=endpoint.operating_system,
        agent_version=endpoint.agent_version,
        status=get_endpoint_status(endpoint),
        created_at=endpoint.created_at,
        last_seen=endpoint.last_seen,
    )


@router.post(
    "",
    response_model=EndpointRead,
    status_code=status.HTTP_201_CREATED,
)
def create_endpoint(
    endpoint_data: EndpointCreate,
    db: Session = Depends(get_db),
) -> EndpointRead:
    """Register a new monitored endpoint."""

    endpoint = Endpoint(
        hostname=endpoint_data.hostname,
        operating_system=endpoint_data.operating_system,
        agent_version=endpoint_data.agent_version,
        status="offline",
    )

    db.add(endpoint)
    db.commit()
    db.refresh(endpoint)

    return serialize_endpoint(endpoint)


@router.get("", response_model=list[EndpointRead])
def list_endpoints(
    db: Session = Depends(get_db),
) -> list[EndpointRead]:
    """Return all registered endpoints with current status."""

    statement = select(Endpoint).order_by(Endpoint.id)
    endpoints = db.scalars(statement).all()

    return [serialize_endpoint(endpoint) for endpoint in endpoints]


@router.get("/{endpoint_id}", response_model=EndpointRead)
def get_endpoint(
    endpoint_id: int,
    db: Session = Depends(get_db),
) -> EndpointRead:
    """Return one endpoint with its current status."""

    endpoint = db.get(Endpoint, endpoint_id)

    if endpoint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Endpoint not found",
        )

    return serialize_endpoint(endpoint)


@router.post(
    "/{endpoint_id}/heartbeat",
    response_model=EndpointRead,
)
def endpoint_heartbeat(
    endpoint_id: int,
    db: Session = Depends(get_db),
) -> EndpointRead:
    """Record a heartbeat from a monitored endpoint."""

    endpoint = db.get(Endpoint, endpoint_id)

    if endpoint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Endpoint not found",
        )

    endpoint.last_seen = datetime.now(timezone.utc)
    endpoint.status = "online"

    db.commit()
    db.refresh(endpoint)

    return serialize_endpoint(endpoint)