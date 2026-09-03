"""API routes for monitored endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.endpoint import Endpoint
from app.schemas.endpoint import EndpointCreate, EndpointRead


router = APIRouter(prefix="/endpoints", tags=["endpoints"])


@router.post(
    "",
    response_model=EndpointRead,
    status_code=status.HTTP_201_CREATED,
)
def create_endpoint(
    endpoint_data: EndpointCreate,
    db: Session = Depends(get_db),
) -> Endpoint:
    """Register a new monitored endpoint."""

    endpoint = Endpoint(
        hostname=endpoint_data.hostname,
        operating_system=endpoint_data.operating_system,
        agent_version=endpoint_data.agent_version,
        status=endpoint_data.status,
    )

    db.add(endpoint)
    db.commit()
    db.refresh(endpoint)

    return endpoint


@router.get("", response_model=list[EndpointRead])
def list_endpoints(
    db: Session = Depends(get_db),
) -> list[Endpoint]:
    """Return all registered endpoints."""

    statement = select(Endpoint).order_by(Endpoint.id)

    return list(db.scalars(statement).all())


@router.get("/{endpoint_id}", response_model=EndpointRead)
def get_endpoint(
    endpoint_id: int,
    db: Session = Depends(get_db),
) -> Endpoint:
    """Return one endpoint by its ID."""

    endpoint = db.get(Endpoint, endpoint_id)

    if endpoint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Endpoint not found",
        )

    return endpoint