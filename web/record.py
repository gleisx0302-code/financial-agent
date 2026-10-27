"""Per-run state container shared by the run engine and the API layer."""

from __future__ import annotations

import threading
import time
from typing import Any


class RunRecord:
    """Mutable state for one analysis run, with a thread-safe event log.

    The worker thread (engine) writes; the SSE generator and snapshot endpoints
    read. The event log is append-only and gated by ``_lock``; ``_cond`` wakes
    live SSE subscribers on each new event.
    """

    def __init__(self, run_id: str, summary: dict[str, Any]):
        self.id = run_id
        self.summary = summary
        self._lock = threading.RLock()
        self._cond = threading.Condition()
        self._next_event_id = 1
        self.event_log: list[dict[str, Any]] = []

        self.status = "queued"  # queued | running | succeeded | failed | cancelled
        self.finished = threading.Event()
        self.cancel_flag = threading.Event()

        self.sections: dict[str, str] = {}
        self.agents: list[dict[str, Any]] = []
        self.phase: str | None = None
        self.stats: dict[str, Any] = {
            "llm_calls": 0, "tool_calls": 0, "tokens_in": 0, "tokens_out": 0,
            "elapsed_s": 0.0, "wall_times": {},
        }
        self.final: dict[str, Any] | None = None
        self.error: str | None = None
        self.report_path: str | None = None

        self._seen_message_ids: set = set()
        self.research = {"bull": False, "bear": False, "judge": False}
        self.risk = {"aggressive": False, "conservative": False, "neutral": False, "judge": False}

        self.created_at = time.time()
        self.started_at: float | None = None
        self.finished_at: float | None = None

    # --- event log ---

    def emit(self, event_type: str, data: dict[str, Any]) -> None:
        with self._lock:
            event_id = self._next_event_id
            self._next_event_id += 1
            self.event_log.append({"id": event_id, "type": event_type, "data": data})
        with self._cond:
            self._cond.notify_all()

    def events_since(self, cursor: int) -> list[dict[str, Any]]:
        with self._lock:
            return [e for e in self.event_log if e["id"] > cursor]

    def has_new_after(self, cursor: int) -> bool:
        with self._lock:
            return self.event_log and self.event_log[-1]["id"] > cursor

    # --- state updates ---

    def set_section(self, key: str, content: str) -> None:
        with self._lock:
            self.sections[key] = content

    def set_agents(self, agents: list[dict[str, Any]]) -> None:
        with self._lock:
            self.agents = agents

    def set_phase(self, phase: str) -> None:
        with self._lock:
            self.phase = phase

    def set_stats(self, stats: dict[str, Any]) -> None:
        with self._lock:
            self.stats = stats

    def set_status(self, status: str) -> None:
        with self._lock:
            self.status = status

    def set_final(self, final: dict[str, Any]) -> None:
        with self._lock:
            self.final = final

    def set_error(self, error: str) -> None:
        with self._lock:
            self.error = error

    def seen(self, message_id: str) -> bool:
        with self._lock:
            if message_id in self._seen_message_ids:
                return True
            self._seen_message_ids.add(message_id)
            return False

    # --- finish ---

    def finish(self, status: str) -> None:
        self.set_status(status)
        self.finished_at = time.time()
        self.emit("done", {"status": status, "report_path": self.report_path})
        self.finished.set()
        with self._cond:
            self._cond.notify_all()

    # --- read ---

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "id": self.id,
                "status": self.status,
                "phase": self.phase,
                "agents": list(self.agents),
                "sections": dict(self.sections),
                "stats": dict(self.stats),
                "final": self.final,
                "error": self.error,
                "report_path": self.report_path,
                "summary": dict(self.summary),
                "created_at": self.created_at,
                "started_at": self.started_at,
                "finished_at": self.finished_at,
            }
