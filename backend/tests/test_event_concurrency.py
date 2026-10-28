
"""PostgreSQL concurrency tests for Archangel event ingestion."""

import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from app.api.v1.events import (
    lock_endpoint,
    router as events_router,
)
from app.database.session import SessionLocal, engine
from app.models.alert import Alert
from app.models.endpoint import Endpoint
from app.models.security_event import SecurityEvent


class EventConcurrencyTests(unittest.TestCase):
    """Verify concurrent requests use PostgreSQL locks correctly."""

    def setUp(self):
        """Create a temporary endpoint for each test."""

        self.endpoint_id = None

        with SessionLocal() as db:
            endpoint = Endpoint(
                agent_uuid=uuid.uuid4(),
                hostname="Archangel-Concurrency-Test",
                operating_system="Windows 11",
                agent_version="0.1.0",
                status="online",
            )

            db.add(endpoint)
            db.commit()
            db.refresh(endpoint)

            self.endpoint_id = endpoint.id

        self.app = FastAPI()
        self.app.include_router(
            events_router,
            prefix="/api/v1",
        )

    def tearDown(self):
        """Remove test events, alerts, and endpoint."""

        if self.endpoint_id is None:
            return

        with SessionLocal() as db:
            db.execute(
                delete(Alert).where(
                    Alert.endpoint_id == self.endpoint_id
                )
            )

            db.execute(
                delete(SecurityEvent).where(
                    SecurityEvent.endpoint_id == self.endpoint_id
                )
            )

            db.execute(
                delete(Endpoint).where(
                    Endpoint.id == self.endpoint_id
                )
            )

            db.commit()

    @classmethod
    def tearDownClass(cls):
        """Close pooled database connections."""
        engine.dispose()

    def make_payload(self, record_number):
        """Create a recent synthetic application error."""

        occurred_at = (
            datetime.now(timezone.utc)
            - timedelta(seconds=10)
        )

        return {
            "endpoint_id": self.endpoint_id,
            "log_name": "Application",
            "record_number": record_number,
            "event_type": "application_error",
            "severity": "high",
            "source": "Archangel Concurrency Test",
            "message": "Synthetic concurrency test event",
            "occurred_at": occurred_at.isoformat(),
        }

    def post_event(self, payload, barrier):
        """Send one request using an independent API client."""

        with TestClient(self.app) as client:
            barrier.wait(timeout=10)

            response = client.post(
                "/api/v1/events",
                json=payload,
            )

            return response.status_code, response.text

    def counts(self):
        """Count events and alerts for the temporary endpoint."""

        with SessionLocal() as db:
            event_count = db.scalar(
                select(func.count(SecurityEvent.id)).where(
                    SecurityEvent.endpoint_id == self.endpoint_id
                )
            )

            alerts = db.scalars(
                select(Alert).where(
                    Alert.endpoint_id == self.endpoint_id
                )
            ).all()

            return event_count, [
                (alert.id, alert.event_count)
                for alert in alerts
            ]

    def test_second_session_waits_for_endpoint_lock(self):
        """A second transaction must wait for the first."""

        lock_held = threading.Event()
        attempted = threading.Event()
        second_acquired = threading.Event()
        release_first = threading.Event()

        def first_transaction():
            with SessionLocal() as db:
                endpoint = lock_endpoint(
                    db, self.endpoint_id
                )

                assert endpoint is not None

                lock_held.set()

                try:
                    if not release_first.wait(timeout=10):
                        raise TimeoutError(
                            "First transaction timed out"
                        )
                finally:
                    db.rollback()

        def second_transaction():
            if not lock_held.wait(timeout=10):
                raise TimeoutError(
                    "First transaction never acquired lock"
                )

            with SessionLocal() as db:
                attempted.set()

                endpoint = lock_endpoint(
                    db, self.endpoint_id
                )

                assert endpoint is not None

                second_acquired.set()
                db.rollback()

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(first_transaction)

            try:
                self.assertTrue(
                    lock_held.wait(timeout=5)
                )

                second = pool.submit(second_transaction)

                self.assertTrue(
                    attempted.wait(timeout=5)
                )

                # The second session should still be blocked.
                self.assertFalse(
                    second_acquired.wait(timeout=0.5)
                )

            finally:
                release_first.set()

            first.result(timeout=10)
            second.result(timeout=10)

        self.assertTrue(second_acquired.is_set())

    def test_five_simultaneous_errors_create_one_alert(self):
        """Concurrent errors should create exactly one alert."""

        barrier = threading.Barrier(5)

        payloads = [
            self.make_payload(number)
            for number in range(800001, 800006)
        ]

        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = [
                pool.submit(
                    self.post_event,
                    payload,
                    barrier,
                )
                for payload in payloads
            ]

            results = [
                future.result(timeout=20)
                for future in futures
            ]

        for status, body in results:
            self.assertEqual(status, 201, body)

        event_count, alerts = self.counts()

        self.assertEqual(event_count, 5)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0][1], 5)

    def test_simultaneous_duplicates_store_one_event(self):
        """Duplicate submissions must not create extra records."""

        barrier = threading.Barrier(5)
        payload = self.make_payload(900001)

        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = [
                pool.submit(
                    self.post_event,
                    payload,
                    barrier,
                )
                for _ in range(5)
            ]

            results = [
                future.result(timeout=20)
                for future in futures
            ]

        statuses = sorted(
            status for status, _ in results
        )

        self.assertEqual(
            statuses,
            [200, 200, 200, 200, 201],
            str(results),
        )

        event_count, alerts = self.counts()

        self.assertEqual(event_count, 1)
        self.assertEqual(len(alerts), 0)


if __name__ == "__main__":
    unittest.main()
