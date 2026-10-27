
"""Automated tests for Archangel's detection engine."""

import unittest
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.services.detection_engine import (
    detect_application_error_burst,
)


@dataclass
class TestEvent:
    endpoint_id: int
    event_type: str
    timestamp: datetime


class DetectionEngineTests(unittest.TestCase):

    def setUp(self):
        self.now = datetime(
            2026, 10, 27, 12, 0, tzinfo=timezone.utc
        )

    def make_event(
        self,
        endpoint_id=3,
        event_type="application_error",
        minutes_ago=1,
    ):
        return TestEvent(
            endpoint_id=endpoint_id,
            event_type=event_type,
            timestamp=self.now - timedelta(
                minutes=minutes_ago
            ),
        )

    def test_five_errors_trigger_detection(self):
        events = [self.make_event() for _ in range(5)]

        result = detect_application_error_burst(
            events, endpoint_id=3, now=self.now
        )

        self.assertIsNotNone(result)
        self.assertEqual(result.rule_id, "APP_ERROR_BURST")
        self.assertEqual(result.event_count, 5)
        self.assertEqual(result.severity, "medium")

    def test_four_errors_do_not_trigger(self):
        events = [self.make_event() for _ in range(4)]

        result = detect_application_error_burst(
            events, endpoint_id=3, now=self.now
        )

        self.assertIsNone(result)

    def test_different_endpoints_are_separate(self):
        events = (
            [self.make_event(endpoint_id=3) for _ in range(3)]
            + [self.make_event(endpoint_id=4) for _ in range(3)]
        )

        result = detect_application_error_burst(
            events, endpoint_id=3, now=self.now
        )

        self.assertIsNone(result)

    def test_old_events_are_ignored(self):
        events = [
            self.make_event(minutes_ago=10)
            for _ in range(5)
        ]

        result = detect_application_error_burst(
            events, endpoint_id=3, now=self.now
        )

        self.assertIsNone(result)

    def test_invalid_threshold_rejected(self):
        with self.assertRaises(ValueError):
            detect_application_error_burst(
                [],
                endpoint_id=3,
                now=self.now,
                threshold=0,
            )


if __name__ == "__main__":
    unittest.main()
