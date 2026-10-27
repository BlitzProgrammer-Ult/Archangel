
"""Tests for Archangel alert storage and duplicate suppression."""

import unittest
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models.alert import Alert
from app.models.endpoint import Endpoint
from app.services.alert_service import store_detection
from app.services.detection_engine import DetectionResult


class AlertServiceTests(unittest.TestCase):

    def setUp(self):
        """Create an isolated test database."""

        self.engine = create_engine("sqlite:///:memory:")

        Base.metadata.create_all(self.engine)

        self.db = Session(self.engine)

        self.now = datetime(
            2026, 10, 27, 12, 0, tzinfo=timezone.utc
        )

        for endpoint_id in (3, 4):
            self.db.add(
                Endpoint(
                    id=endpoint_id,
                    agent_uuid=uuid.uuid4(),
                    hostname=f"TestPC-{endpoint_id}",
                    operating_system="Windows 11",
                    agent_version="0.1.0",
                    status="online",
                )
            )

        self.db.flush()

    def tearDown(self):
        """Close and remove the temporary database."""

        self.db.rollback()
        self.db.close()
        self.engine.dispose()

    def make_detection(
        self,
        endpoint_id=3,
        rule_id="APP_ERROR_BURST",
        count=5,
    ):
        return DetectionResult(
            rule_id=rule_id,
            endpoint_id=endpoint_id,
            severity="medium",
            event_count=count,
            message=f"Detected {count} application errors",
        )

    def get_alerts(self):
        return self.db.scalars(
            select(Alert).order_by(Alert.id)
        ).all()

    def test_creates_new_alert(self):
        alert, created = store_detection(
            self.db,
            self.make_detection(),
            observed_at=self.now,
        )

        self.assertTrue(created)
        self.assertEqual(alert.endpoint_id, 3)
        self.assertEqual(alert.rule_id, "APP_ERROR_BURST")
        self.assertEqual(alert.status, "open")
        self.assertEqual(len(self.get_alerts()), 1)

    def test_reuses_recent_open_alert(self):
        original, created = store_detection(
            self.db,
            self.make_detection(count=5),
            observed_at=self.now,
        )

        updated, created_again = store_detection(
            self.db,
            self.make_detection(count=8),
            observed_at=self.now + timedelta(minutes=2),
        )

        self.assertTrue(created)
        self.assertFalse(created_again)
        self.assertEqual(original.id, updated.id)
        self.assertEqual(updated.event_count, 8)
        self.assertEqual(len(self.get_alerts()), 1)

    def test_separate_endpoints_get_separate_alerts(self):
        store_detection(
            self.db,
            self.make_detection(endpoint_id=3),
            observed_at=self.now,
        )

        store_detection(
            self.db,
            self.make_detection(endpoint_id=4),
            observed_at=self.now,
        )

        self.assertEqual(len(self.get_alerts()), 2)

    def test_old_alert_does_not_suppress_new_alert(self):
        store_detection(
            self.db,
            self.make_detection(),
            observed_at=self.now,
        )

        _, created = store_detection(
            self.db,
            self.make_detection(),
            observed_at=self.now + timedelta(minutes=6),
        )

        self.assertTrue(created)
        self.assertEqual(len(self.get_alerts()), 2)

    def test_resolved_alert_does_not_suppress_new_alert(self):
        original, _ = store_detection(
            self.db,
            self.make_detection(),
            observed_at=self.now,
        )

        original.status = "resolved"
        self.db.flush()

        _, created = store_detection(
            self.db,
            self.make_detection(),
            observed_at=self.now + timedelta(minutes=1),
        )

        self.assertTrue(created)
        self.assertEqual(len(self.get_alerts()), 2)

    def test_service_does_not_commit_automatically(self):
        store_detection(
            self.db,
            self.make_detection(),
            observed_at=self.now,
        )

        self.db.rollback()

        self.assertEqual(len(self.get_alerts()), 0)


if __name__ == "__main__":
    unittest.main()
