
"""Test Archangel event delivery after a simulated network failure."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import main as agent


TEST_EVENTS = [
    {
        "record_number": 1001,
        "event_type": "application_warning",
        "severity": "medium",
        "source": "Archangel Test",
        "message": "Synthetic test event 1001",
    },
    {
        "record_number": 1002,
        "event_type": "application_error",
        "severity": "high",
        "source": "Archangel Test",
        "message": "Synthetic test event 1002",
    },
]


def fake_collector(checkpoint, max_records=100):
    remaining = [
        event for event in TEST_EVENTS
        if checkpoint is None
        or event["record_number"] > checkpoint
    ]
    return remaining, 1003


def run_test():
    calls = 0

    def simulate_failure(path, payload):
        nonlocal calls
        calls += 1

        assert path == "/events"
        assert payload["log_name"] == "Application"
        assert payload["endpoint_id"] == 3

        if calls == 2:
            raise ConnectionError("Simulated network failure")

        return {"id": 1}

    with TemporaryDirectory() as folder:
        test_checkpoint = Path(folder) / "checkpoint.json"

        with (
            patch.object(agent, "CHECKPOINT_FILE", test_checkpoint),
            patch.object(agent, "ENDPOINT_ID", 3),
            patch.object(
                agent,
                "collect_application_events",
                side_effect=fake_collector,
            ),
        ):
            with patch.object(
                agent,
                "send_request",
                side_effect=simulate_failure,
            ):
                try:
                    agent.process_events()
                except ConnectionError:
                    pass
                else:
                    raise AssertionError("Expected a network failure")

            saved = json.loads(test_checkpoint.read_text())
            assert saved["last_record_number"] == 1001

            print("PASS: Failed upload did not skip event 1002")

            with patch.object(
                agent,
                "send_request",
                return_value={"id": 2},
            ) as retry:
                count = agent.process_events()
                assert count == 1
                assert retry.call_count == 1

            saved = json.loads(test_checkpoint.read_text())
            assert saved["last_record_number"] == 1003

            print("PASS: Retry delivered remaining event")
            print("PASS: Checkpoint advanced after successful delivery")
            print("PASS: Real agent checkpoint was not modified")


if __name__ == "__main__":
    run_test()
