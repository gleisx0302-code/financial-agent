"""The ``execute_python`` tool: let an analyst compute, not just estimate.

Analysts can fetch data but cannot do real math — a regression, a correlation,
a custom indicator, or a DCF. A language model asked to do that arithmetic in
its head produces plausible but unverifiable numbers. This tool runs the
model's own Python in :func:`tradingagents.sandbox.run_in_sandbox` and returns
only a short summary.

Point-in-time safety is enforced here, not by the model: the tool pre-fetches a
price DataFrame clamped to the current run's ``trade_date`` and injects it as
``df``. The sandbox blocks network imports, so model code cannot fetch anything
on its own — in particular nothing dated after the analysis date.
"""

import io
from typing import Annotated

from langchain_core.tools import tool

from tradingagents.dataflows.config import get_config
from tradingagents.dataflows.interface import route_to_vendor
from tradingagents.sandbox import run_in_sandbox
from tradingagents.verification.ledger import format_stamp, get_current_ledger


def _strip_vendor_header(raw):
    """Return the CSV body of a vendor string, or None.

    Vendors return ``#``-prefixed header/comment lines, a blank line, then CSV,
    or a ``NO_DATA_AVAILABLE:`` / ``DATA_UNAVAILABLE:`` sentinel. Any of those
    degrades to ``None`` so the sandbox still runs without the variable.
    """
    if not isinstance(raw, str) or not raw.strip():
        return None
    if raw.startswith("NO_DATA_AVAILABLE") or raw.startswith("DATA_UNAVAILABLE"):
        return None
    body = "\n".join(
        line for line in raw.splitlines() if not line.lstrip().startswith("#")
    ).strip()
    return body or None


def _parse_price_frame(raw):
    """Turn ``get_stock_data`` output into a DataFrame, or ``None``.

    Any failure degrades to ``None`` so the sandbox still runs (the model's code
    can handle a missing ``df``).
    """
    body = _strip_vendor_header(raw)
    if body is None:
        return None
    try:
        import pandas as pd
        df = pd.read_csv(io.StringIO(body))
        return df if not df.empty else None
    except Exception:
        return None


def _parse_financial_frame(raw):
    """Turn a financial statement CSV into a DataFrame, or ``None``.

    Financial statements are transposed relative to prices: the first column is
    the line item (``Total Revenue``, ``Net Income``, ...) and the remaining
    columns are fiscal period end dates. ``index_col=0`` keeps those line items
    as the index so ``financials["income_stmt"].loc["Total Revenue"]`` works.
    """
    body = _strip_vendor_header(raw)
    if body is None:
        return None
    try:
        import pandas as pd
        df = pd.read_csv(io.StringIO(body), index_col=0)
        return df if not df.empty else None
    except Exception:
        return None


def _fetch_ohlcv_frame(ticker: str, as_of: str):
    """Fetch point-in-time OHLCV for ``ticker`` clamped to ``as_of``, or None.

    Shared by the primary ``df`` and the market-benchmark ``benchmark_df``
    injections. Degrades to ``None`` (fail-open) so a missing or unreachable
    benchmark never breaks the sandbox — the model's code can simply check
    whether the variable exists.
    """
    if not ticker or not as_of:
        return None
    try:
        raw = route_to_vendor("get_stock_data", ticker, "1900-01-01", as_of)
    except Exception:
        return None
    return _parse_price_frame(raw)


def _fetch_financials(ticker: str, as_of: str) -> dict:
    """Fetch point-in-time annual financial statements as a dict of DataFrames.

    Returns ``{"income_stmt": df, "balance_sheet": df, "cashflow": df}`` with
    any statement the vendor cannot serve omitted (fail-open). Columns are fiscal
    period end dates, already clamped to ``as_of`` by the vendor; the index holds
    the line items. Annual frequency is used because DCF and ratio analysis are
    built on fiscal-year figures.
    """
    if not ticker or not as_of:
        return {}
    statements = {
        "income_stmt": "get_income_statement",
        "balance_sheet": "get_balance_sheet",
        "cashflow": "get_cashflow",
    }
    financials = {}
    for key, method in statements.items():
        try:
            raw = route_to_vendor(method, ticker, "annual", as_of)
        except Exception:
            continue
        df = _parse_financial_frame(raw)
        if df is not None:
            financials[key] = df
    return financials


@tool
def execute_python(
    code: Annotated[
        str,
        "Python code to run. Assign your final answer to a variable named "
        "`result`, or print() a short summary. A pandas DataFrame `df` of "
        "point-in-time OHLCV (up to the analysis date) is preloaded, plus a "
        "point-in-time `benchmark_df` of the market benchmark (e.g. SPY) when "
        "available — use it for beta or correlation against the index. A dict "
        "`financials` with point-in-time annual statements is also preloaded "
        "when available, with keys 'income_stmt', 'balance_sheet', 'cashflow' "
        "(line items are the index, fiscal year-end dates are the columns) — "
        "use it for DCF or financial ratios. pandas and numpy are importable. "
        "No network access. The tool returns a provenance stamp [calc:<id>]; "
        "when you state the computed number in your report, write the number "
        "immediately followed by that exact [calc:<id>] so it can be verified.",
    ],
) -> str:
    """Run Python in a sandbox to compute real numbers instead of estimating them.

    Use this for regressions, correlations, volatility/beta, custom indicators,
    or valuation models (e.g. DCF). A point-in-time price DataFrame ``df`` is
    preloaded, a point-in-time ``benchmark_df`` of the market benchmark is
    preloaded when available, and a point-in-time ``financials`` dict of annual
    statements is preloaded when available. There is no network access, a time
    and memory limit apply, and only a short summary is returned — so assign the
    answer to ``result`` or print only what matters. Never report a computed
    number you did not compute with this tool. The returned summary ends with a
    provenance stamp ``[calc:<id>]``; cite it next to the number in the report so
    the grounding verifier can confirm the figure is real.
    """
    cfg = get_config()
    if not cfg.get("code_execution_enabled"):
        return (
            "Code execution is disabled. Set code_execution_enabled=True "
            "(or TRADINGAGENTS_CODE_EXECUTION_ENABLED=1) to use execute_python."
        )

    # Pre-fetch point-in-time data: end clamped to this run's trade_date, written
    # into the global config by begin_run. The model never fetches it itself.
    ticker = cfg.get("current_ticker")
    as_of = cfg.get("current_trade_date")
    benchmark = cfg.get("current_benchmark")
    injected = {}
    df = _fetch_ohlcv_frame(ticker, as_of)
    if df is not None:
        injected["df"] = df

    # Inject the market benchmark (resolved once in begin_run, e.g. SPY for US
    # tickers) so beta / correlation / relative-return computations use real
    # benchmark prices instead of numbers the model hand-copied from a report.
    if benchmark and benchmark.upper() != (ticker or "").upper():
        bench_df = _fetch_ohlcv_frame(benchmark, as_of)
        if bench_df is not None:
            injected["benchmark_df"] = bench_df

    # Inject the annual financial statements so DCF / ratio computations use the
    # real statements instead of figures the model hand-copied from a report.
    financials = _fetch_financials(ticker, as_of)
    if financials:
        injected["financials"] = financials

    out = run_in_sandbox(
        code,
        injected,
        timeout_s=int(cfg.get("code_execution_timeout_s", 15)),
        max_memory_mb=int(cfg.get("code_execution_max_memory_mb", 2048)),
    )
    if not out.get("ok"):
        return f"[sandbox error] {out.get('error')}"

    parts = []
    stdout = (out.get("stdout") or "").strip()
    if stdout:
        parts.append(stdout)
    if out.get("error"):  # user code raised, but the harness still ran
        parts.append(f"[exception in your code] {out['error']}")
    result = out.get("result")
    if result not in (None, "None"):
        parts.append(f"result = {result}")
    summary = "\n".join(parts).strip()
    if not summary:
        return "(no output — assign your answer to `result` or print() it)"
    summary = summary[:4000]

    # Provenance: register this computation in the run-scoped ledger and hand the
    # model a system-generated, unforgeable id to cite as [calc:<id>]. A number
    # is grounded because it came out of here — not because the model appended a
    # tag afterwards — so a fabricated citation can always be detected later. No
    # active ledger (e.g. the tool called outside a run) degrades to no stamp.
    if cfg.get("code_provenance_enabled", True):
        ledger = get_current_ledger()
        if ledger is not None:
            calc_id = ledger.register(code=code, stdout=stdout, result=out.get("result"))
            summary = f"{summary}\n{format_stamp(calc_id)}"
    return summary
