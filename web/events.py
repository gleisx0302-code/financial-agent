"""SSE event serialization for the live run stream."""

from __future__ import annotations

import json
from typing import Any


def sse_message(event_type: str, data: dict[str, Any], event_id: int) -> str:
    """Format one SSE frame with an id (for Last-Event-ID reconnect replay)."""
    payload = json.dumps(data, ensure_ascii=False, default=str)
    return f"id: {event_id}\nevent: {event_type}\ndata: {payload}\n\n"


def heartbeat() -> str:
    """SSE comment line used to keep the connection alive between events."""
    return ": ping\n\n"
