
"""PostgreSQL integration tests for Archangel detection services."""

import unittest
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.database.session import SessionLocal, engine
from app.models.alert import Alert
from app.models.endpoint import Endpoint
from app.models.security_event import SecurityEvent
from app.services.detection_service import evaluate_endpoint_events


class DetectionServiceTests(unittest.TestCase):

    @classmethod
    def tearDownClass(cls):
        """Close pooled PostgreSQL connections after testing."""
        engine.dispose()

    def setUp(self):
        """Create an isolated test endpoint in a transaction."""

        self.db = SessionLocal()
        self.now = datetime.now(timezone.utc)

        try:
            self.endpoint = Endpoint(
                agent_uuid=uuid.uuid4(),
                hostname="Archangel-Test-Endpoint",
                operating_system="Windows Test",
                agent_version="0.1.0",
                status="offline",
            )

            self.db.add(self.endpoint)
            self.db.flush()

        except Exception:
            self.db.rollback()
            self.db.close()
            raise

    def tearDown(self):
        """Roll back test data and close the session."""

        self.db.rollback()
        self.db.close()

    def add_errors(
        self,
        count,
        minutes_ago=1,
        include_occurrence=True,
    ):
        """Insert synthetic Windows application errors."""

        for _ in range(count):

            occurred_at = None

            if include_occurrence:
                occurred_at = self.now - timedelta(
                    minutes=minutes_ago
                )

            self.db.add(
                SecurityEvent(
                    endpoint_id=self.endpoint.id,
                    event_type="application_error",
                    severity="high",
                    source="Archangel Integration Test",
                    message="Synthetic application error",

                    # Simulate ingestion happening now.
                    timestamp=self.now,

                    # Original Windows event timestamp.
                    occurred_at=occurred_at,
                )
            )

        self.db.flush()

    def get_alerts(self):
        """Return alerts associated with this test endpoint."""

        return self.db.scalars(
            select(Alert).where(
                Alert.endpoint_id == self.endpoint.id
            )
        ).all()

    def test_five_errors_create_alert(self):
        """Five recent errors should generate an alert."""

        self.add_errors(5)

        result = evaluate_endpoint_events(
            self.db,
            endpoint_id=self.endpoint.id,
            now=self.now,
        )

        self.assertIsNotNone(result)

        alert, created = result

        self.assertTrue(created)
        self.assertEqual(alert.rule_id, "APP_ERROR_BURST")
        self.assertEqual(alert.event_count, 5)
        self.assertEqual(len(self.get_alerts()), 1)

    def test_four_errors_do_not_create_alert(self):
        """Four errors should not trigger detection."""

        self.add_errors(4)

        result = evaluate_endpoint_events(
            self.db,
            endpoint_id=self.endpoint.id,
            now=self.now,
        )

        self.assertIsNone(result)
        self.assertEqual(len(self.get_alerts()), 0)

    def test_old_errors_do_not_create_alert(self):
        """Historical errors received today must not trigger."""

        self.add_errors(
            count=5,
            minutes_ago=10,
        )

        result = evaluate_endpoint_events(
            self.db,
            endpoint_id=self.endpoint.id,
            now=self.now,
        )

        self.assertIsNone(result)
        self.assertEqual(len(self.get_alerts()), 0)

    def test_legacy_events_do_not_create_alert(self):
        """Events without occurred_at must be excluded."""

        self.add_errors(
            count=5,
            include_occurrence=False,
        )

        result = evaluate_endpoint_events(
            self.db,
            endpoint_id=self.endpoint.id,
            now=self.now,
        )

        self.assertIsNone(result)
        self.assertEqual(len(self.get_alerts()), 0)

    def test_historical_backlog_does_not_trigger(self):
        """Old events uploaded together should not look recent."""

        self.add_errors(
            count=20,
            minutes_ago=60 * 24 * 30,
        )

        result = evaluate_endpoint_events(
            self.db,
            endpoint_id=self.endpoint.id,
            now=self.now,
        )

        self.assertIsNone(result)
        self.assertEqual(len(self.get_alerts()), 0)

    def test_repeated_detection_updates_alert(self):
        """A repeated detection should reuse an existing alert."""

        self.add_errors(5)

        first_alert, first_created = evaluate_endpoint_events(
            self.db,
            endpoint_id=self.endpoint.id,
            now=self.now,
        )

        self.assertTrue(first_created)

        self.db.add(
            SecurityEvent(
                endpoint_id=self.endpoint.id,
                event_type="application_error",
                severity="high",
                source="Archangel Integration Test",
                message="Additional synthetic error",
                timestamp=self.now + timedelta(seconds=1),
                occurred_at=self.now + timedelta(seconds=1),
            )
        )

        self.db.flush()

        second_alert, second_created = evaluate_endpoint_events(
            self.db,
            endpoint_id=self.endpoint.id,
            now=self.now + timedelta(seconds=2),
        )

        self.assertFalse(second_created)
        self.assertEqual(first_alert.id, second_alert.id)
        self.assertEqual(second_alert.event_count, 6)
        self.assertEqual(len(self.get_alerts()), 1)


if __name__ == "__main__":
    unittest.main()
