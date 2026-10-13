"""Database model for monitored endpoints."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Endpoint(Base):
    """Represents a device monitored by Archangel."""

    __tablename__ = "endpoints"

    id: Mapped[int] = mapped_column(primary_key=True)

    agent_uuid: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        unique=True,
        nullable=False,
        default=uuid.uuid4,
    )

    hostname: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    operating_system: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    agent_version: Mapped[str] = mapped_column(
        String(50), nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="offline",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    last_seen: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )