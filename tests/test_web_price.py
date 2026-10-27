"""Tests for the sparkline price-series endpoint."""

from __future__ import annotations

import pandas as pd

import web.price as wp
from web.price import price_series


def test_price_series_returns_clamped_data(monkeypatch):
    df = pd.DataFrame({
        "Date": pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]),
        "Close": [10.0, 11.0, 12.0],
    })
    monkeypatch.setattr(wp, "load_ohlcv", lambda ticker, as_of: df)
    out = price_series("AAPL", "2024-01-03", days=180)
    assert out["ticker"] == "AAPL"
    assert out["close"] == [10.0, 11.0, 12.0]
    assert len(out["dates"]) == 3


def test_price_series_missing_close_column(monkeypatch):
    df = pd.DataFrame({"Date": pd.to_datetime(["2024-01-01"])})
    monkeypatch.setattr(wp, "load_ohlcv", lambda ticker, as_of: df)
    assert price_series("AAPL", "2024-01-01") is None


def test_price_series_failure_returns_none(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("vendor down")

    monkeypatch.setattr(wp, "load_ohlcv", boom)
    assert price_series("AAPL", "2024-01-01") is None
