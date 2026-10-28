
"""Archangel endpoint monitoring and Windows event agent."""

import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from event_collector import collect_application_events
from registration import register_endpoint


API_URL = "http://127.0.0.1:8001/api/v1"
AGENT_VERSION = "0.1.0"

# Assigned automatically during endpoint registration.
ENDPOINT_ID = None

HEARTBEAT_INTERVAL = 60
IDLE_SCAN_INTERVAL = 60
BACKLOG_SCAN_INTERVAL = 1
ERROR_RETRY_INTERVAL = 10
MAX_RECORDS_PER_SCAN = 100

CHECKPOINT_FILE = Path(__file__).with_name(
    "event_checkpoint.json"
)


def send_request(path, payload):
    """Send JSON data to the Archangel backend."""

    request = urllib.request.Request(
        url=f"{API_URL}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def send_heartbeat():
    """Notify the backend that this endpoint is online."""

    request = urllib.request.Request(
        url=f"{API_URL}/endpoints/{ENDPOINT_ID}/heartbeat",
        data=b"",
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def load_checkpoint():
    """Load the last successfully processed Windows record."""

    if not CHECKPOINT_FILE.exists():
        return None

    try:
        data = json.loads(
            CHECKPOINT_FILE.read_text(encoding="utf-8")
        )

        return int(data["last_record_number"])

    except (ValueError, KeyError, OSError, TypeError):
        return None


def save_checkpoint(record_number):
    """Safely save the Windows event checkpoint."""

    temporary = CHECKPOINT_FILE.with_suffix(".tmp")

    temporary.write_text(
        json.dumps({
            "last_record_number": record_number
        }),
        encoding="utf-8",
    )

    temporary.replace(CHECKPOINT_FILE)


def process_events():
    """Collect and deliver a batch of Windows Application events."""

    checkpoint = load_checkpoint()

    events, scanned_checkpoint = collect_application_events(
        checkpoint,
        max_records=MAX_RECORDS_PER_SCAN,
    )

    for event in events:
        payload = {
            "endpoint_id": ENDPOINT_ID,
            "log_name": "Application",
            "record_number": event["record_number"],
            "event_type": event["event_type"],
            "severity": event["severity"],
            "source": event["source"],
            "message": event["message"],
            "occurred_at": event["occurred_at"],
        }

        # Only advance after the backend accepts the event.
        send_request("/events", payload)

        save_checkpoint(event["record_number"])

        print(
            f"Event sent: {event['event_type']} "
            f"(record {event['record_number']})",
            flush=True,
        )

    # Advance past nonmatching records only after
    # every matching event has been delivered.
    if scanned_checkpoint is not None:
        save_checkpoint(scanned_checkpoint)

    return len(events)


def main():
    """Register the agent and begin continuous monitoring."""

    global ENDPOINT_ID

    print(f"Archangel Agent v{AGENT_VERSION}")
    print("----------------------")

    try:
        endpoint = register_endpoint(
            API_URL,
            AGENT_VERSION,
        )

        ENDPOINT_ID = endpoint["id"]

    except Exception as error:
        print(
            f"Endpoint registration failed: {error}",
            flush=True,
        )
        return

    print(f"Endpoint ID: {ENDPOINT_ID}")
    print(f"Agent UUID: {endpoint['agent_uuid']}")
    print(f"Hostname: {endpoint['hostname']}")
    print(f"Heartbeat interval: {HEARTBEAT_INTERVAL} seconds")
    print("Windows Application Event Monitoring Enabled")
    print("Original Event Timestamp Collection Enabled")
    print("Automatic Backlog Processing Enabled")
    print("Press Ctrl+C to stop.\n")

    # Monotonic time is unaffected by system clock changes.
    next_heartbeat = time.monotonic()

    try:
        while True:

            # Send a heartbeat when it is due.
            if time.monotonic() >= next_heartbeat:
                try:
                    endpoint = send_heartbeat()

                    timestamp = datetime.now(
                        timezone.utc
                    ).strftime("%H:%M:%S UTC")

                    print(
                        f"[{timestamp}] Heartbeat successful | "
                        f"Status: {endpoint['status']}",
                        flush=True,
                    )

                except Exception as error:
                    print(
                        f"Heartbeat error: {error}",
                        flush=True,
                    )

                next_heartbeat = (
                    time.monotonic() + HEARTBEAT_INTERVAL
                )

            # Read the saved position before scanning.
            previous_checkpoint = load_checkpoint()

            try:
                count = process_events()

                # Read the new position after delivery.
                current_checkpoint = load_checkpoint()

                progressed = (
                    current_checkpoint is not None
                    and (
                        previous_checkpoint is None
                        or current_checkpoint > previous_checkpoint
                    )
                )

                print(
                    f"Event scan complete | {count} events sent",
                    flush=True,
                )

                if progressed:
                    # Continue processing the backlog.
                    scan_delay = BACKLOG_SCAN_INTERVAL
                else:
                    # No new records were processed.
                    scan_delay = IDLE_SCAN_INTERVAL

            except Exception as error:
                print(
                    f"Event collection error: {error}",
                    flush=True,
                )

                # Retry later without discarding the checkpoint.
                scan_delay = ERROR_RETRY_INTERVAL

            # Do not sleep past the next scheduled heartbeat.
            until_heartbeat = max(
                0,
                next_heartbeat - time.monotonic(),
            )

            time.sleep(
                min(scan_delay, until_heartbeat)
            )

    except KeyboardInterrupt:
        print("\nArchangel Agent stopped.")


if __name__ == "__main__":
    main()
