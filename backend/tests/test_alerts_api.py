
"""Automated tests for Archangel's Security Alerts API."""

import unittest
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.v1.alerts import router as alerts_router
from app.database.base import Base
from app.database.session import get_db
from app.models.alert import Alert
from app.models.endpoint import Endpoint


class AlertsAPITests(unittest.TestCase):

    def setUp(self):
        """Create an isolated database and test application."""

        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        Base.metadata.create_all(self.engine)

        self.db = Session(self.engine)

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

        now = datetime.now(timezone.utc)

        self.db.add_all([
            Alert(
                endpoint_id=3,
                rule_id="APP_ERROR_BURST",
                severity="medium",
                message="Repeated application errors",
                event_count=5,
                status="open",
                first_seen=now,
                last_seen=now,
            ),
            Alert(
                endpoint_id=4,
                rule_id="APP_ERROR_BURST",
                severity="high",
                message="Application instability",
                event_count=8,
                status="open",
                first_seen=now,
                last_seen=now,
            ),
        ])

        self.db.commit()

        app = FastAPI()
        app.include_router(
            alerts_router,
            prefix="/api/v1",
        )

        def override_get_db():
            yield self.db

        app.dependency_overrides[get_db] = override_get_db

        self.client = TestClient(app)

    def tearDown(self):
        """Clean up the isolated test environment."""

        self.client.close()
        self.db.close()
        self.engine.dispose()

    def test_list_alerts(self):
        response = self.client.get("/api/v1/alerts")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 2)

    def test_filter_by_endpoint(self):
        response = self.client.get(
            "/api/v1/alerts",
            params={"endpoint_id": 3},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        self.assertEqual(response.json()[0]["endpoint_id"], 3)

    def test_filter_by_severity(self):
        response = self.client.get(
            "/api/v1/alerts",
            params={"severity": "high"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)
        self.assertEqual(response.json()[0]["severity"], "high")

    def test_get_single_alert(self):
        response = self.client.get("/api/v1/alerts/1")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], 1)

    def test_acknowledge_alert(self):
        response = self.client.patch(
            "/api/v1/alerts/1",
            json={"status": "acknowledged"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["status"],
            "acknowledged",
        )

        saved = self.db.get(Alert, 1)
        self.assertEqual(saved.status, "acknowledged")

    def test_resolve_alert(self):
        response = self.client.patch(
            "/api/v1/alerts/1",
            json={"status": "resolved"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "resolved")

    def test_invalid_status_rejected(self):
        response = self.client.patch(
            "/api/v1/alerts/1",
            json={"status": "deleted"},
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.db.get(Alert, 1).status, "open")

    def test_missing_alert_returns_404(self):
        response = self.client.get("/api/v1/alerts/99999")

        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
