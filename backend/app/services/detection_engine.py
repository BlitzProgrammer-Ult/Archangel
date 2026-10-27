
"""Security event detection rules for Archangel."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Iterable, Protocol


class EventLike(Protocol):
    """Minimum event information required by detection rules."""

    endpoint_id: int
    event_type: str
    timestamp: datetime


@dataclass(frozen=True)
class DetectionResult:
    """A structured result produced by a detection rule."""

    rule_id: str
    endpoint_id: int
    severity: str
    event_count: int
    message: str


def get_event_time(event: EventLike) -> datetime:
    """Get the best available timestamp for an event.

    Prefer the original event occurrence time.
    Fall back to timestamp for older test fixtures.

    The database detection service will separately exclude
    legacy events that have no original occurrence time.
    """

    occurred_at = getattr(event, "occurred_at", None)

    if occurred_at is not None:
        return occurred_at

    return event.timestamp


def detect_application_error_burst(
    events: Iterable[EventLike],
    endpoint_id: int,
    now: datetime | None = None,
    threshold: int = 5,
    window_minutes: int = 5,
) -> DetectionResult | None:
    """Detect repeated application errors on one endpoint."""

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

    error_count = 0

    for event in events:

        # Ignore events from other endpoints.
        if event.endpoint_id != endpoint_id:
            continue

        # This rule only detects application errors.
        if event.event_type != "application_error":
            continue

        event_time = get_event_time(event)

        if (
            event_time.tzinfo is None
            or event_time.utcoffset() is None
        ):
            raise ValueError(
                "Event timestamp must be timezone-aware"
            )

        # Compare actual event time against the detection window.
        if window_start <= event_time <= current_time:
            error_count += 1

    if error_count < threshold:
        return None

    return DetectionResult(
        rule_id="APP_ERROR_BURST",
        endpoint_id=endpoint_id,
        severity="medium",
        event_count=error_count,
        message=(
            f"Endpoint {endpoint_id} generated "
            f"{error_count} application errors "
            f"within {window_minutes} minutes."
        ),
    )
