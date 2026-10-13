"""Archangel endpoint monitoring agent."""

import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone


API_URL = "http://127.0.0.1:8000/api/v1"
AGENT_VERSION = "0.1.0"

# Temporary ID for our local development test.
ENDPOINT_ID = 3

HEARTBEAT_INTERVAL = 60


def send_heartbeat():
    """Send a heartbeat to the Archangel backend."""

    request = urllib.request.Request(
        url=f"{API_URL}/endpoints/{ENDPOINT_ID}/heartbeat",
        data=b"",
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def main():
    print("Archangel Agent v0.1.0")
    print("----------------------")
    print(f"Endpoint ID: {ENDPOINT_ID}")
    print(f"Heartbeat interval: {HEARTBEAT_INTERVAL} seconds")
    print("Monitoring started. Press Ctrl+C to stop.\n")

    try:
        while True:
            try:
                endpoint = send_heartbeat()

                timestamp = datetime.now(timezone.utc).strftime(
                    "%H:%M:%S UTC"
                )

                print(
                    f"[{timestamp}] Heartbeat successful | "
                    f"Status: {endpoint['status']}",
                    flush=True,
                )

            except urllib.error.HTTPError as error:
                print(f"API error: HTTP {error.code}", flush=True)

            except urllib.error.URLError as error:
                print(f"Connection error: {error}", flush=True)

            except (KeyError, ValueError) as error:
                print(f"Unexpected API response: {error}", flush=True)

            time.sleep(HEARTBEAT_INTERVAL)

    except KeyboardInterrupt:
        print("\nArchangel Agent stopped.")


if __name__ == "__main__":
    main()