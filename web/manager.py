"""Run lifecycle management: single worker queue, event streaming, history."""

from __future__ import annotations

import asyncio
import json
import queue
import threading
import time
import uuid
from pathlib import Path

from .models import RunRequest
from .record import RunRecord

_HEARTBEAT_SECONDS = 15.0


class RunManager:
    """Owns the run registry and a single worker thread that runs analyses one at a time.

    Runs are serialized because ``tradingagents.dataflows.config`` holds the
    current ticker/date/benchmark as process-global state, which concurrent
    in-process runs would clobber (breaking the sandbox's point-in-time data).
    """

    def __init__(self, results_dir: str | Path):
        self.results_dir = Path(results_dir)
        self._runs: dict[str, RunRecord] = {}
        self._runs_lock = threading.Lock()
        self._queue: queue.Queue[str] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._thread_lock = threading.Lock()

    # --- submit ---

    def submit(self, request: RunRequest) -> str:
        run_id = uuid.uuid4().hex
        summary = {
            "run_id": run_id,
            "ticker": request.ticker,
            "date": request.analysis_date,
            "asset_type": request.asset_type,
            "analysts": request.analysts,
            "provider": request.llm_provider.lower(),
            "quick_model": request.quick_model,
            "deep_model": request.deep_model,
            "output_language": request.output_language,
            "status": "queued",
            "rating": None,
            "created_at": time.time(),
            "finished_at": None,
        }
        run = RunRecord(run_id, summary)
        run.request = request
        with self._runs_lock:
            self._runs[run_id] = run
        self._queue.put(run_id)
        self._ensure_worker()
        return run_id

    def _ensure_worker(self) -> None:
        with self._thread_lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._worker, name="tradingagents-run-worker", daemon=True
                )
                self._thread.start()

    def _worker(self) -> None:
        while True:
            run_id = self._queue.get()
            run = self._runs.get(run_id)
            if run is None:
                continue
            try:
                # Imported lazily so importing this module does not import the
                # heavy trading graph/LLM stack.
                from .engine import execute_run

                execute_run(run)
            except Exception as exc:  # noqa: BLE001 - never kill the worker
                run.set_error(str(exc))
                run.emit("error", {"message": str(exc)})
                run.finish("failed")

    # --- reads ---

    def get(self, run_id: str) -> RunRecord | None:
        return self._runs.get(run_id)

    def snapshot(self, run_id: str) -> dict | None:
        run = self._runs.get(run_id)
        if run is None:
            return None
        return run.snapshot()

    def cancel(self, run_id: str) -> bool:
        run = self._runs.get(run_id)
        if run is None:
            return False
        run.cancel_flag.set()
        return True

    async def stream_events(self, run: RunRecord, cursor: int = 0):
        """Async SSE generator: replay from ``cursor``, then stream live events."""
        from .events import heartbeat, sse_message

        while True:
            batch = run.events_since(cursor)
            if batch:
                for event in batch:
                    yield sse_message(event["type"], event["data"], event["id"])
                    cursor = event["id"]
                continue

            if run.finished.is_set():
                break

            notified = await asyncio.to_thread(_wait_on_run, run, _HEARTBEAT_SECONDS)
            if not notified:
                yield heartbeat()

    # --- history / reports ---

    def _report_dir(self, run_id: str) -> Path | None:
        run = self._runs.get(run_id)
        if run is not None and run.report_path:
            return Path(run.report_path).parent
        d = self.results_dir / "reports" / run_id
        return d if d.exists() else None

    def report_markdown(self, run_id: str) -> str | None:
        d = self._report_dir(run_id)
        if d is None:
            return None
        f = d / "complete_report.md"
        if f.exists():
            return f.read_text(encoding="utf-8")
        return None

    def report_dir(self, run_id: str) -> Path | None:
        return self._report_dir(run_id)

    def list_runs(self) -> list[dict]:
        runs: dict[str, dict] = {}
        with self._runs_lock:
            for run_id, run in self._runs.items():
                snap = run.snapshot()
                item = dict(snap["summary"])
                item["status"] = snap["status"]
                item["rating"] = (snap.get("final") or {}).get("rating")
                runs[run_id] = item

        # Merge on-disk history for runs from previous server sessions.
        reports_root = self.results_dir / "reports"
        if reports_root.exists():
            for meta_file in reports_root.glob("*/run.json"):
                try:
                    data = json.loads(meta_file.read_text(encoding="utf-8"))
                except Exception:
                    continue
                run_id = data.get("run_id") or meta_file.parent.name
                if run_id not in runs:
                    runs[run_id] = data

        items = sorted(runs.values(), key=lambda r: r.get("created_at", 0) or 0, reverse=True)
        return items


def _wait_on_run(run: RunRecord, timeout: float) -> bool:
    """Block up to ``timeout`` for new events; True when notified, False on timeout."""
    with run._cond:
        return run._cond.wait(timeout)
