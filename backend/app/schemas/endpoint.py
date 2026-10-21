
"""Pydantic schemas for endpoint API data."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EndpointCreate(BaseModel):
    """Data required to register a new endpoint."""

    agent_uuid: uuid.UUID
    hostname: str
    operating_system: str
    agent_version: str
    status: str = "offline"


class EndpointRead(BaseModel):
    """Endpoint data returned by the API."""

    id: int
    agent_uuid: uuid.UUID
    hostname: str
    operating_system: str
    agent_version: str
    status: str
    created_at: datetime
    last_seen: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
