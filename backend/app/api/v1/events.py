
"""API routes for security event collection."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.endpoint import Endpoint
from app.models.security_event import SecurityEvent


router = APIRouter(prefix="/events", tags=["Security Events"])


class EventCreate(BaseModel):
    """Data required to submit a security event."""

    endpoint_id: int = Field(gt=0)

    log_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    record_number: int | None = Field(
        default=None,
        gt=0,
    )

    event_type: str = Field(
        min_length=1,
        max_length=100,
    )

    severity: Literal[
        "informational",
        "low",
        "medium",
        "high",
        "critical",
    ]

    source: str = Field(
        min_length=1,
        max_length=100,
    )

    message: str = Field(
        min_length=1,
        max_length=4096,
    )

    # Original time of the event on the monitored computer.
    # Optional for compatibility with older agents.
    occurred_at: datetime | None = None

    @field_validator("occurred_at")
    @classmethod
    def validate_occurrence_time(cls, value):
        """Require timezone-aware event timestamps."""

        if value is not None:
            if (
                value.tzinfo is None
                or value.utcoffset() is None
            ):
                raise ValueError(
                    "occurred_at must include a timezone"
                )

        return value

    @model_validator(mode="after")
    def validate_record_identity(self):
        """Require both Windows record identity fields together."""

        if (self.log_name is None) != (
            self.record_number is None
        ):
            raise ValueError(
                "log_name and record_number must be provided together"
            )

        return self


class EventRead(EventCreate):
    """Security event returned by Archangel."""

    model_config = ConfigDict(from_attributes=True)

    id: int

    # Time when the backend stored the event.
    timestamp: datetime


def find_existing_event(db: Session, event: EventCreate):
    """Find an existing Windows event by its unique identity."""

    if (
        event.log_name is None
        or event.record_number is None
    ):
        return None

    statement = select(SecurityEvent).where(
        SecurityEvent.endpoint_id == event.endpoint_id,
        SecurityEvent.log_name == event.log_name,
        SecurityEvent.record_number == event.record_number,
    )

    return db.scalar(statement)


@router.post(
    "",
    response_model=EventRead,
    status_code=201,
)
def create_event(
    event: EventCreate,
    response: Response,
    db: Session = Depends(get_db),
):
    """Store security events without duplicating records."""

    endpoint = db.get(Endpoint, event.endpoint_id)

    if endpoint is None:
        raise HTTPException(
            status_code=404,
            detail="Endpoint not found",
        )

    existing_event = find_existing_event(db, event)

    if existing_event is not None:
        response.status_code = 200
        return existing_event

    new_event = SecurityEvent(**event.model_dump())

    try:
        db.add(new_event)
        db.commit()

    except IntegrityError:
        db.rollback()

        # Another request may have stored the same record.
        existing_event = find_existing_event(db, event)

        if existing_event is not None:
            response.status_code = 200
            return existing_event

        raise HTTPException(
            status_code=409,
            detail="Database constraint conflict",
        )

    db.refresh(new_event)

    return new_event


@router.get("", response_model=list[EventRead])
def list_events(
    endpoint_id: int | None = Query(
        default=None,
        gt=0,
    ),
    severity: Literal[
        "informational",
        "low",
        "medium",
        "high",
        "critical",
    ] | None = None,
    limit: int = Query(
        default=100,
        ge=1,
        le=500,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
    db: Session = Depends(get_db),
):
    """Retrieve security events with optional filtering."""

    query = db.query(SecurityEvent)

    if endpoint_id is not None:
        query = query.filter(
            SecurityEvent.endpoint_id == endpoint_id
        )

    if severity is not None:
        query = query.filter(
            SecurityEvent.severity == severity
        )

    return (
        query.order_by(SecurityEvent.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )


@router.get("/{event_id}", response_model=EventRead)
def get_event(
    event_id: int,
    db: Session = Depends(get_db),
):
    """Retrieve one security event."""

    event = db.get(SecurityEvent, event_id)

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Security event not found",
        )

    return event
