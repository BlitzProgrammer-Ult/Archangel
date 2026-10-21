
"""Persistent endpoint registration for Archangel."""

import json
import platform
import socket
import uuid
import urllib.request
from pathlib import Path


IDENTITY_FILE = Path(__file__).with_name("agent_identity.json")


def load_agent_uuid():
    """Load and validate this agent's existing identity."""

    if not IDENTITY_FILE.exists():
        raise FileNotFoundError(
            "Agent identity file is missing. "
            "Registration stopped to prevent duplicate identities."
        )

    data = json.loads(IDENTITY_FILE.read_text(encoding="utf-8"))

    return str(uuid.UUID(data["agent_uuid"]))


def register_endpoint(api_url, agent_version="0.1.0"):
    """Register the agent or retrieve its existing endpoint."""

    agent_uuid = load_agent_uuid()

    payload = {
        "agent_uuid": agent_uuid,
        "hostname": socket.gethostname(),
        "operating_system": platform.platform(),
        "agent_version": agent_version,
        "status": "offline",
    }

    request = urllib.request.Request(
        url=f"{api_url.rstrip('/')}/endpoints",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=10) as response:
        endpoint = json.load(response)

    if str(uuid.UUID(endpoint["agent_uuid"])) != agent_uuid:
        raise ValueError("Server returned a different agent UUID.")

    if not isinstance(endpoint.get("id"), int) or endpoint["id"] < 1:
        raise ValueError("Server returned an invalid endpoint ID.")

    return endpoint
