"""Endpoint heartbeat monitoring logic."""

from datetime import datetime, timedelta, timezone

from app.models.endpoint import Endpoint


HEARTBEAT_TIMEOUT = timedelta(seconds=180)


def get_endpoint_status(endpoint: Endpoint) -> str:
    """Determine endpoint status using its last heartbeat."""

    if endpoint.last_seen is None:
        return "offline"

    now = datetime.now(timezone.utc)
    last_seen = endpoint.last_seen

    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)

    if now - last_seen > HEARTBEAT_TIMEOUT:
        return "offline"

    return "online"