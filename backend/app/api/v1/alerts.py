
"""API routes for Archangel security alerts."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.alert import Alert


router = APIRouter(prefix="/alerts", tags=["Security Alerts"])


AlertStatus = Literal[
    "open",
    "acknowledged",
    "resolved",
]

AlertSeverity = Literal[
    "informational",
    "low",
    "medium",
    "high",
    "critical",
]


class AlertRead(BaseModel):
    """Security alert data returned by Archangel."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    endpoint_id: int
    rule_id: str
    severity: str
    message: str
    event_count: int
    status: str
    first_seen: datetime
    last_seen: datetime
    created_at: datetime


class AlertStatusUpdate(BaseModel):
    """Allowed changes to an alert."""

    status: AlertStatus


@router.get("", response_model=list[AlertRead])
def list_alerts(
    endpoint_id: int | None = Query(default=None, gt=0),
    severity: AlertSeverity | None = None,
    status: AlertStatus | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Retrieve security alerts with optional filters."""

    statement = select(Alert)

    if endpoint_id is not None:
        statement = statement.where(
            Alert.endpoint_id == endpoint_id
        )

    if severity is not None:
        statement = statement.where(
            Alert.severity == severity
        )

    if status is not None:
        statement = statement.where(
            Alert.status == status
        )

    statement = (
        statement
        .order_by(Alert.created_at.desc(), Alert.id.desc())
        .offset(offset)
        .limit(limit)
    )

    return db.scalars(statement).all()


@router.get("/{alert_id}", response_model=AlertRead)
def get_alert(
    alert_id: int,
    db: Session = Depends(get_db),
):
    """Retrieve a single security alert."""

    alert = db.get(Alert, alert_id)

    if alert is None:
        raise HTTPException(
            status_code=404,
            detail="Security alert not found",
        )

    return alert


@router.patch("/{alert_id}", response_model=AlertRead)
def update_alert_status(
    alert_id: int,
    update: AlertStatusUpdate,
    db: Session = Depends(get_db),
):
    """Acknowledge, resolve, or reopen an alert."""

    alert = db.get(Alert, alert_id)

    if alert is None:
        raise HTTPException(
            status_code=404,
            detail="Security alert not found",
        )

    alert.status = update.status

    db.commit()
    db.refresh(alert)

    return alert
