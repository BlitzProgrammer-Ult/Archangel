
"""API routes for monitored endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.endpoint import Endpoint
from app.schemas.endpoint import EndpointCreate, EndpointRead


router = APIRouter(prefix="/endpoints", tags=["endpoints"])


def serialize_endpoint(endpoint: Endpoint) -> EndpointRead:
    """Convert a database endpoint into an API response."""

    return EndpointRead(
        id=endpoint.id,
        agent_uuid=endpoint.agent_uuid,
        hostname=endpoint.hostname,
        operating_system=endpoint.operating_system,
        agent_version=endpoint.agent_version,
        status=endpoint.status,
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
    """Register a monitored endpoint."""

    statement = select(Endpoint).where(
        Endpoint.agent_uuid == endpoint_data.agent_uuid
    )

    endpoint = db.scalar(statement)

    if endpoint is not None:
        return serialize_endpoint(endpoint)

    endpoint = Endpoint(
        agent_uuid=endpoint_data.agent_uuid,
        hostname=endpoint_data.hostname,
        operating_system=endpoint_data.operating_system,
        agent_version=endpoint_data.agent_version,
        status=endpoint_data.status,
    )

    db.add(endpoint)
    db.commit()
    db.refresh(endpoint)

    return serialize_endpoint(endpoint)


@router.get("", response_model=list[EndpointRead])
def list_endpoints(
    db: Session = Depends(get_db),
) -> list[EndpointRead]:
    """Return all registered endpoints."""

    statement = select(Endpoint).order_by(Endpoint.id)

    endpoints = db.scalars(statement).all()

    return [serialize_endpoint(endpoint) for endpoint in endpoints]


@router.get("/{endpoint_id}", response_model=EndpointRead)
def get_endpoint(
    endpoint_id: int,
    db: Session = Depends(get_db),
) -> EndpointRead:
    """Return one endpoint by its ID."""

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
    """Update an endpoint's heartbeat and online status."""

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
