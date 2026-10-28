
"""API routes for security event collection and automatic detection."""

from datetime import datetime, timedelta, timezone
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
from app.services.detection_service import evaluate_endpoint_events


router = APIRouter(prefix="/events", tags=["Security Events"])

DETECTION_WINDOW_MINUTES = 5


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

    occurred_at: datetime | None = None

    @field_validator("occurred_at")
    @classmethod
    def validate_occurrence_time(cls, value):
        """Require timezone-aware original timestamps."""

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
        """Require Windows record identity fields together."""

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
    timestamp: datetime


def find_existing_event(db: Session, event: EventCreate):
    """Find a previously stored Windows event."""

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


def should_evaluate_detection(
    event: EventCreate,
    now: datetime,
) -> bool:
    """Only evaluate recent application errors."""

    if event.event_type != "application_error":
        return False

    if event.occurred_at is None:
        return False

    window_start = now - timedelta(
        minutes=DETECTION_WINDOW_MINUTES
    )

    return window_start <= event.occurred_at <= now


def lock_endpoint(db: Session, endpoint_id: int):
    """Serialize event ingestion for a single endpoint.

    PostgreSQL holds this row lock until the transaction
    commits or rolls back.

    Requests for the same endpoint wait for the lock.
    """

    statement = (
        select(Endpoint)
        .where(Endpoint.id == endpoint_id)
        .with_for_update()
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
    """Store events and evaluate detection atomically.

    Concurrent requests for the same endpoint are serialized
    using a PostgreSQL row-level lock.
    """

    # Acquire the endpoint lock BEFORE checking duplicates
    # or evaluating security rules.
    endpoint = lock_endpoint(
        db=db,
        endpoint_id=event.endpoint_id,
    )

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

        # Make the event visible to our detection query.
        db.flush()

        now = datetime.now(timezone.utc)

        if should_evaluate_detection(event, now):
            evaluate_endpoint_events(
                db=db,
                endpoint_id=event.endpoint_id,
                now=now,
                window_minutes=DETECTION_WINDOW_MINUTES,
            )

        # Commit the event and resulting alert together.
        # The endpoint lock is released on commit.
        db.commit()

    except IntegrityError:
        db.rollback()

        # Handle duplicate insertion attempts safely.
        existing_event = find_existing_event(db, event)

        if existing_event is not None:
            response.status_code = 200
            return existing_event

        raise HTTPException(
            status_code=409,
            detail="Database constraint conflict",
        )

    except Exception:
        db.rollback()
        raise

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
    """Retrieve a single security event."""

    event = db.get(SecurityEvent, event_id)

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Security event not found",
        )

    return event
