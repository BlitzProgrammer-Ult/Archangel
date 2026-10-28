
"""Integration tests for automatic event-to-alert detection."""

import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.alerts import router as alerts_router
from app.api.v1.events import router as events_router
from app.database.session import engine, get_db
from app.models.alert import Alert
from app.models.endpoint import Endpoint
from app.models.security_event import SecurityEvent


class EventDetectionAPITests(unittest.TestCase):
    """Test event ingestion and automatic alert generation."""

    def setUp(self):
        """Create an endpoint inside an isolated transaction."""

        self.connection = engine.connect()
        self.transaction = self.connection.begin()

        # API commits use savepoints, preserving our outer
        # transaction so all test data can be rolled back.
        self.db = Session(
            bind=self.connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

        self.endpoint = Endpoint(
            agent_uuid=uuid.uuid4(),
            hostname="Archangel-AutoDetection-Test",
            operating_system="Windows 11",
            agent_version="0.1.0",
            status="online",
        )

        self.db.add(self.endpoint)
        self.db.flush()

        self.endpoint_id = self.endpoint.id
        self.record_number = 900000

        self.occurred_at = (
            datetime.now(timezone.utc)
            - timedelta(seconds=10)
        )

        app = FastAPI()

        app.include_router(
            events_router,
            prefix="/api/v1",
        )

        app.include_router(
            alerts_router,
            prefix="/api/v1",
        )

        def override_get_db():
            yield self.db

        app.dependency_overrides[get_db] = override_get_db

        self.client = TestClient(
            app,
            raise_server_exceptions=False,
        )

    def tearDown(self):
        """Remove every database change made by the test."""

        try:
            self.client.close()
        finally:
            try:
                self.db.close()
            finally:
                try:
                    self.transaction.rollback()
                finally:
                    self.connection.close()

    def event_payload(
        self,
        event_type="application_error",
        occurred_at=None,
        use_original_time=True,
    ):
        """Build a unique synthetic Windows event."""

        self.record_number += 1

        payload = {
            "endpoint_id": self.endpoint_id,
            "log_name": "Application",
            "record_number": self.record_number,
            "event_type": event_type,
            "severity": "high",
            "source": "Archangel Automated Test",
            "message": "Synthetic Windows application event",
        }

        if use_original_time:
            payload["occurred_at"] = (
                occurred_at or self.occurred_at
            ).isoformat()

        return payload

    def submit_event(self, **kwargs):
        """Submit an event through the actual Events API."""

        payload = self.event_payload(**kwargs)

        response = self.client.post(
            "/api/v1/events",
            json=payload,
        )

        self.assertEqual(
            response.status_code,
            201,
            response.text,
        )

        return payload, response

    def get_alerts(self):
        """Retrieve alerts belonging to the test endpoint."""

        self.db.expire_all()

        return self.db.scalars(
            select(Alert).where(
                Alert.endpoint_id == self.endpoint_id
            )
        ).all()

    def count_events(self):
        """Count stored events for the test endpoint."""

        return self.db.scalar(
            select(func.count(SecurityEvent.id)).where(
                SecurityEvent.endpoint_id == self.endpoint_id
            )
        )

    def test_four_errors_do_not_create_alert(self):
        """Four errors must not reach the threshold."""

        for _ in range(4):
            self.submit_event()

        self.assertEqual(self.count_events(), 4)
        self.assertEqual(len(self.get_alerts()), 0)

    def test_fifth_error_creates_alert(self):
        """The fifth recent error must create an alert."""

        for _ in range(5):
            self.submit_event()

        alerts = self.get_alerts()

        self.assertEqual(self.count_events(), 5)
        self.assertEqual(len(alerts), 1)

        alert = alerts[0]

        self.assertEqual(alert.rule_id, "APP_ERROR_BURST")
        self.assertEqual(alert.event_count, 5)
        self.assertEqual(alert.status, "open")
        self.assertEqual(alert.severity, "medium")

    def test_sixth_error_updates_existing_alert(self):
        """More errors should update the existing open alert."""

        for _ in range(5):
            self.submit_event()

        original_alert = self.get_alerts()[0]
        original_id = original_alert.id

        self.submit_event()

        alerts = self.get_alerts()

        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].id, original_id)
        self.assertEqual(alerts[0].event_count, 6)

    def test_historical_and_legacy_events_ignored(self):
        """Historical and legacy records must not trigger."""

        old_time = (
            datetime.now(timezone.utc)
            - timedelta(days=30)
        )

        for _ in range(5):
            self.submit_event(
                occurred_at=old_time,
            )

        for _ in range(5):
            self.submit_event(
                use_original_time=False,
            )

        self.assertEqual(self.count_events(), 10)
        self.assertEqual(len(self.get_alerts()), 0)

    def test_duplicate_event_does_not_duplicate_alert(self):
        """Re-uploading a record must not trigger detection."""

        for _ in range(5):
            payload, response = self.submit_event()

        original_alert = self.get_alerts()[0]

        duplicate = self.client.post(
            "/api/v1/events",
            json=payload,
        )

        self.assertEqual(
            duplicate.status_code,
            200,
            duplicate.text,
        )

        alerts = self.get_alerts()

        self.assertEqual(self.count_events(), 5)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].id, original_alert.id)
        self.assertEqual(alerts[0].event_count, 5)

    def test_detection_failure_rolls_back_event(self):
        """A detection failure must roll back the new event."""

        payload = self.event_payload()

        with patch(
            "app.api.v1.events.evaluate_endpoint_events",
            side_effect=RuntimeError(
                "Simulated detection failure"
            ),
        ):
            response = self.client.post(
                "/api/v1/events",
                json=payload,
            )

        self.assertEqual(response.status_code, 500)

        # Neither the event nor an alert should be saved.
        self.assertEqual(self.count_events(), 0)
        self.assertEqual(len(self.get_alerts()), 0)


if __name__ == "__main__":
    unittest.main()
