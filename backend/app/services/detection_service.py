
"""Connect stored security events to Archangel's detection engine."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.security_event import SecurityEvent
from app.services.alert_service import store_detection
from app.services.detection_engine import (
    detect_application_error_burst,
)


def evaluate_endpoint_events(
    db: Session,
    endpoint_id: int,
    now: datetime | None = None,
    threshold: int = 5,
    window_minutes: int = 5,
):
    """Evaluate recent application errors for one endpoint.

    Only events with original occurrence timestamps are eligible
    for automatic detection.

    Returns (alert, created) when detection succeeds,
    or None when no detection occurs.

    The caller is responsible for committing the transaction.
    """

    if endpoint_id < 1:
        raise ValueError("Endpoint ID must be positive")

    if threshold < 1:
        raise ValueError("Threshold must be at least 1")

    if window_minutes < 1:
        raise ValueError("Window must be at least 1 minute")

    current_time = (
        now if now is not None
        else datetime.now(timezone.utc)
    )

    if (
        current_time.tzinfo is None
        or current_time.utcoffset() is None
    ):
        raise ValueError(
            "Current time must be timezone-aware"
        )

    window_start = current_time - timedelta(
        minutes=window_minutes
    )

    # Query actual event occurrence times, not ingestion times.
    statement = (
        select(SecurityEvent)
        .where(
            SecurityEvent.endpoint_id == endpoint_id,
            SecurityEvent.event_type == "application_error",
            SecurityEvent.occurred_at.is_not(None),
            SecurityEvent.occurred_at >= window_start,
            SecurityEvent.occurred_at <= current_time,
        )
        .order_by(SecurityEvent.occurred_at)
    )

    events = db.scalars(statement).all()

    detection = detect_application_error_burst(
        events=events,
        endpoint_id=endpoint_id,
        now=current_time,
        threshold=threshold,
        window_minutes=window_minutes,
    )

    if detection is None:
        return None

    return store_detection(
        db=db,
        detection=detection,
        observed_at=current_time,
        window_minutes=window_minutes,
    )
