"""FastAPI application for the TradingAgents web dashboard."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from tradingagents.default_config import DEFAULT_CONFIG

from .manager import RunManager
from .meta import build_meta
from .models import RunRequest
from .price import price_series

STATIC_DIR = Path(__file__).parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="TradingAgents Web", version="0.1.0")
    manager = RunManager(DEFAULT_CONFIG["results_dir"])
    app.state.manager = manager

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/meta")
    def meta() -> dict:
        return build_meta()

    @app.get("/api/price")
    def price(ticker: str = Query(...), date: str = Query(...), days: int = 180) -> dict:
        data = price_series(ticker, date, days)
        if data is None:
            raise HTTPException(status_code=404, detail="no price data available")
        return data

    @app.post("/api/runs")
    def create_run(req: RunRequest) -> dict:
        run_id = manager.submit(req)
        return {"run_id": run_id}

    @app.get("/api/runs")
    def list_runs() -> dict:
        return {"runs": manager.list_runs()}

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str) -> dict:
        snap = manager.snapshot(run_id)
        if snap is None:
            raise HTTPException(status_code=404, detail="run not found")
        return snap

    @app.get("/api/runs/{run_id}/events")
    async def events(
        run_id: str,
        request: Request,
        cursor: int = Query(0),
    ) -> StreamingResponse:
        run = manager.get(run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="run not found")
        last_event_id = request.headers.get("last-event-id")
        if last_event_id and last_event_id.isdigit():
            cursor = max(cursor, int(last_event_id))
        return StreamingResponse(
            manager.stream_events(run, cursor),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.post("/api/runs/{run_id}/cancel")
    def cancel(run_id: str) -> dict:
        if not manager.cancel(run_id):
            raise HTTPException(status_code=404, detail="run not found")
        return {"cancelled": True}

    @app.get("/api/runs/{run_id}/report")
    def report(run_id: str) -> dict:
        markdown = manager.report_markdown(run_id)
        if markdown is None:
            raise HTTPException(status_code=404, detail="report not found")
        return {"markdown": markdown}

    @app.get("/api/runs/{run_id}/report.zip")
    def report_zip(run_id: str) -> Response:
        report_dir = manager.report_dir(run_id)
        if report_dir is None or not report_dir.exists():
            raise HTTPException(status_code=404, detail="report not found")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for file in sorted(report_dir.rglob("*")):
                if file.is_file():
                    zf.write(file, file.relative_to(report_dir))
        buf.seek(0)
        return Response(
            buf.getvalue(),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{run_id}.zip"'},
        )

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> Response:
        # Serve index.html with cache-busting query strings on our own assets so
        # browsers always pick up edits (vendored libs are left cacheable).
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        for name in ("styles.css", "i18n.js", "app.js"):
            asset = STATIC_DIR / name
            if asset.exists():
                version = int(asset.stat().st_mtime)
                html = html.replace(f"/static/{name}", f"/static/{name}?v={version}")
        return Response(
            html,
            media_type="text/html",
            headers={"Cache-Control": "no-cache"},
        )

    return app


app = create_app()


def main() -> None:
    import uvicorn

    uvicorn.run("web.app:app", host="127.0.0.1", port=8000, reload=False)
