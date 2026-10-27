"""Price-series data for the dashboard sparkline."""

from __future__ import annotations

from tradingagents.dataflows.stockstats_utils import load_ohlcv


def price_series(ticker: str, as_of: str, days: int = 180) -> dict | None:
    """Return a point-in-time close series clamped to ``as_of``, or None.

    Uses ``load_ohlcv`` (already cached and look-ahead filtered) so the sparkline
    shows exactly the data the pipeline sees, never future prices.
    """
    try:
        data = load_ohlcv(ticker, as_of)
    except Exception:
        return None
    if data is None or data.empty or "Close" not in data.columns:
        return None

    recent = data.tail(int(days))
    return {
        "ticker": ticker,
        "dates": [d.strftime("%Y-%m-%d") for d in recent["Date"]],
        "close": [round(float(c), 2) for c in recent["Close"]],
    }
