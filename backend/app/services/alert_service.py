
"""Store detection results as Archangel security alerts."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.alert import Alert
from app.services.detection_engine import DetectionResult


def store_detection(
    db: Session,
    detection: DetectionResult,
    observed_at: datetime | None = None,
    window_minutes: int = 5,
) -> tuple[Alert, bool]:
    """Create an alert or update a recent open alert.

    Returns (alert, created).
    The caller is responsible for committing the transaction.
    """

    if window_minutes < 1:
        raise ValueError("Window must be at least one minute")

    now = (
        observed_at
        if observed_at is not None
        else datetime.now(timezone.utc)
    )

    if now.tzinfo is None:
        raise ValueError("Alert timestamp must be timezone-aware")

    window_start = now - timedelta(minutes=window_minutes)

    statement = (
        select(Alert)
        .where(
            Alert.endpoint_id == detection.endpoint_id,
            Alert.rule_id == detection.rule_id,
            Alert.status == "open",
            Alert.last_seen >= window_start,
        )
        .order_by(Alert.last_seen.desc(), Alert.id.desc())
        .limit(1)
    )

    existing_alert = db.scalar(statement)

    if existing_alert is not None:
        existing_alert.last_seen = now
        existing_alert.event_count = max(
            existing_alert.event_count,
            detection.event_count,
        )
        existing_alert.message = detection.message

        db.flush()
        return existing_alert, False

    new_alert = Alert(
        endpoint_id=detection.endpoint_id,
        rule_id=detection.rule_id,
        severity=detection.severity,
        message=detection.message,
        event_count=detection.event_count,
        status="open",
        first_seen=now,
        last_seen=now,
    )

    db.add(new_alert)
    db.flush()

    return new_alert, True
