
"""Database model for security events."""

from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class SecurityEvent(Base):
    """Represents a security event collected by Archangel."""

    __tablename__ = "security_events"

    __table_args__ = (
        UniqueConstraint(
            "endpoint_id",
            "log_name",
            "record_number",
            name="uq_security_event_record",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        index=True,
    )

    endpoint_id: Mapped[int] = mapped_column(
        ForeignKey("endpoints.id"),
        nullable=False,
        index=True,
    )

    log_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    record_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    event_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    source: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # Time when Archangel stored the event.
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Original time when the event occurred on the endpoint.
    # Nullable to preserve previously collected events.
    occurred_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
