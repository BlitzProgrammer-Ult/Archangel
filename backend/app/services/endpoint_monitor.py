from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.endpoint import Endpoint


OFFLINE_TIMEOUT_SECONDS = 180


def mark_stale_endpoints_offline(db: Session) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(
        seconds=OFFLINE_TIMEOUT_SECONDS
    )

    result = db.execute(
        update(Endpoint)
        .where(Endpoint.status == "online")
        .where(
            (Endpoint.last_seen < cutoff)
            | (Endpoint.last_seen.is_(None))
        )
        .values(status="offline")
        .execution_options(synchronize_session=False)
    )

    db.commit()
    return result.rowcount


def get_online_endpoints(db: Session):
    return db.scalars(
        select(Endpoint).where(Endpoint.status == "online")
    ).all()