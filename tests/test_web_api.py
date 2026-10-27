"""Tests for the web API (FastAPI + SSE + run lifecycle)."""

from __future__ import annotations

import asyncio
import time

from fastapi.testclient import TestClient

import web.engine as engine_module
from web.app import create_app


def _client() -> TestClient:
    return TestClient(create_app())


def test_health():
    assert _client().get("/api/health").json() == {"ok": True}


def test_meta():
    r = _client().get("/api/meta")
    assert r.status_code == 200
    assert len(r.json()["providers"]) > 10


def test_runs_initially_empty():
    assert _client().get("/api/runs").json() == {"runs": []}


def test_create_run_validation():
    # Empty body fails Pydantic validation before any run starts.
    assert _client().post("/api/runs", json={}).status_code == 422


def test_missing_run_404():
    c = _client()
    assert c.get("/api/runs/nope").status_code == 404
    assert c.get("/api/runs/nope/report").status_code == 404
    assert c.get("/api/runs/nope/events").status_code == 404


def test_create_run_and_complete(monkeypatch):
    def fake_execute(run):
        run.emit("run_started", {"ticker": "NVDA"})
        run.emit("phase", {"phase": "analysts"})
        run.finish("succeeded")

    monkeypatch.setattr(engine_module, "execute_run", fake_execute)
    c = _client()
    r = c.post("/api/runs", json={"ticker": "NVDA", "analysis_date": "2024-01-01"})
    assert r.status_code == 200
    run_id = r.json()["run_id"]

    snap = None
    for _ in range(100):
        snap = c.get(f"/api/runs/{run_id}").json()
        if snap["status"] == "succeeded":
            break
        time.sleep(0.05)
    assert snap["status"] == "succeeded"
    assert snap["summary"]["ticker"] == "NVDA"
    assert len(snap["agents"]) >= 0


def test_cancel_missing_run_404():
    assert _client().post("/api/runs/nope/cancel").status_code == 404


def test_stream_events_replay_and_done():
    from web.manager import RunManager
    from web.record import RunRecord

    async def run():
        mgr = RunManager("/tmp/web_test_stream")
        record = RunRecord("abc", {"run_id": "abc"})
        record.emit("run_started", {"ticker": "X"})
        record.emit("phase", {"phase": "analysts"})
        record.finish("succeeded")
        mgr._runs["abc"] = record

        full = "".join([f async for f in mgr.stream_events(record, 0)])
        assert "run_started" in full and "phase" in full and "done" in full

        resumed = "".join([f async for f in mgr.stream_events(record, 1)])
        assert "run_started" not in resumed and "done" in resumed

    asyncio.run(run())
