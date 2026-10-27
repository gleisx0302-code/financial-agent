"""Tests for the code-execution sandbox and the execute_python tool.

Covers the safety boundary (blocked network imports, timeout, injected vars)
and the tool wrapper (disabled by default, point-in-time data clamping).
"""

import pandas as pd
import pytest

from tradingagents.sandbox import run_in_sandbox


# --- run_in_sandbox: core behaviour ---

def test_computes_and_returns_result():
    out = run_in_sandbox("result = sum(range(10))")
    assert out["ok"] is True
    assert out["result"] == "45"
    assert out["error"] is None


def test_captures_stdout():
    out = run_in_sandbox("print('hello from sandbox')")
    assert out["ok"] is True
    assert "hello from sandbox" in out["stdout"]


def test_pandas_and_numpy_are_importable():
    code = (
        "import pandas as pd, numpy as np\n"
        "result = float(np.mean([1.0, 2.0, 3.0]))"
    )
    out = run_in_sandbox(code)
    assert out["ok"] is True
    assert out["result"] == "2.0"


def test_injected_dataframe_is_available():
    df = pd.DataFrame({"Close": [10.0, 11.0, 12.0]})
    out = run_in_sandbox("result = float(round(df['Close'].mean(), 2))", {"df": df})
    assert out["ok"] is True
    assert out["result"] == "11.0"


def test_user_exception_is_surfaced_not_crashing_harness():
    out = run_in_sandbox("result = 1 / 0")
    assert out["ok"] is True            # harness ran fine
    assert "ZeroDivisionError" in out["error"]


# --- Safety boundary ---

@pytest.mark.parametrize("module", ["socket", "ssl", "requests", "httpx", "yfinance"])
def test_network_and_fetch_imports_are_blocked(module):
    out = run_in_sandbox(f"import {module}\nresult = 'should not reach here'")
    assert out["ok"] is True
    assert "blocked" in (out["error"] or "")
    assert out["result"] in (None, "None")


def test_stdlib_network_blocked_via_socket():
    # urllib.parse imports fine (pandas needs it), but any attempt to actually
    # open a connection goes through socket, which is blocked.
    out = run_in_sandbox(
        "import urllib.request\nresult = 'should not reach here'"
    )
    assert out["ok"] is True
    assert "blocked" in (out["error"] or "")


def test_os_import_is_allowed():
    # os is NOT blocked — pandas/numpy depend on it. Confirm it imports.
    out = run_in_sandbox("import os\nresult = bool(os.getcwd())")
    assert out["ok"] is True
    assert out["result"] == "True"


def test_timeout_kills_runaway_code():
    out = run_in_sandbox("while True:\n    pass", timeout_s=2)
    assert out["ok"] is False
    assert "timed out" in out["error"]


def test_no_output_message():
    out = run_in_sandbox("x = 1  # assigns nothing to result, prints nothing")
    assert out["ok"] is True
    assert out["result"] in (None, "None")
    assert out["stdout"].strip() == ""


# --- execute_python tool wrapper ---

def _make_tool_config(**overrides):
    cfg = {
        "code_execution_enabled": True,
        "code_execution_timeout_s": 10,
        "code_execution_max_memory_mb": 2048,
        "current_ticker": None,
        "current_trade_date": None,
    }
    cfg.update(overrides)
    return cfg


def test_tool_disabled_by_default(monkeypatch):
    from tradingagents.agents.utils import code_execution_tools as cet
    monkeypatch.setattr(cet, "get_config", lambda: {"code_execution_enabled": False})
    msg = cet.execute_python.invoke({"code": "result = 1"})
    assert "disabled" in msg.lower()


def test_tool_runs_when_enabled(monkeypatch):
    from tradingagents.agents.utils import code_execution_tools as cet
    monkeypatch.setattr(cet, "get_config", lambda: _make_tool_config())
    msg = cet.execute_python.invoke({"code": "result = 6 * 7"})
    assert "result = 42" in msg


def test_tool_injects_point_in_time_frame(monkeypatch):
    """The tool pre-fetches data clamped to current_trade_date and injects df."""
    from tradingagents.agents.utils import code_execution_tools as cet

    captured = {}

    def fake_route(method, ticker, start, end):
        captured["end"] = end
        # Mimic the vendor's "#"-comment header + CSV body format.
        return (
            "# ticker: AAPL\n"
            "# source: test\n"
            "\n"
            "Date,Close\n"
            "2024-05-31,190.0\n"
            "2024-06-03,194.0\n"
        )

    monkeypatch.setattr(cet, "get_config", lambda: _make_tool_config(
        current_ticker="AAPL", current_trade_date="2024-06-03"))
    monkeypatch.setattr(cet, "route_to_vendor", fake_route)

    msg = cet.execute_python.invoke(
        {"code": "result = [str(df['Date'].max()), int(len(df))]"})
    assert captured["end"] == "2024-06-03"      # end clamped to trade_date
    assert "2024-06-03" in msg
    assert "2" in msg


def test_tool_degrades_when_no_data(monkeypatch):
    from tradingagents.agents.utils import code_execution_tools as cet
    monkeypatch.setattr(cet, "get_config", lambda: _make_tool_config(
        current_ticker="AAPL", current_trade_date="2024-06-03"))
    monkeypatch.setattr(cet, "route_to_vendor",
                        lambda *a, **k: "NO_DATA_AVAILABLE: AAPL")
    # df should be absent; code that doesn't need df still works.
    msg = cet.execute_python.invoke({"code": "result = 'ok'; print('ran')"})
    assert "ran" in msg


def test_tool_injects_benchmark_frame(monkeypatch):
    """benchmark_df is fetched (clamped to trade_date) and injected alongside df."""
    from tradingagents.agents.utils import code_execution_tools as cet

    calls = []

    def fake_route(method, ticker, start, end):
        if method != "get_stock_data":
            return "NO_DATA_AVAILABLE"
        calls.append((ticker, end))
        close = "150.0" if ticker == "AAPL" else "500.0"
        return (
            "# header\n"
            "\n"
            "Date,Close\n"
            f"2024-06-03,{close}\n"
        )

    monkeypatch.setattr(cet, "get_config", lambda: _make_tool_config(
        current_ticker="AAPL", current_trade_date="2024-06-03",
        current_benchmark="SPY"))
    monkeypatch.setattr(cet, "route_to_vendor", fake_route)

    msg = cet.execute_python.invoke({
        "code": "result = [str(df['Close'].iloc[-1]), "
                "str(benchmark_df['Close'].iloc[-1])]",
    })
    # Both frames fetched with the same point-in-time end date.
    assert [c[0] for c in calls] == ["AAPL", "SPY"]
    assert all(c[1] == "2024-06-03" for c in calls)
    assert "150.0" in msg and "500.0" in msg


def test_tool_benchmark_degrades_when_unavailable(monkeypatch):
    """A benchmark fetch failure leaves benchmark_df out but keeps df working."""
    from tradingagents.agents.utils import code_execution_tools as cet

    def fake_route(method, ticker, start, end):
        if method != "get_stock_data":
            return "NO_DATA_AVAILABLE"
        if ticker == "SPY":
            raise RuntimeError("benchmark unavailable")
        return "# header\n\nDate,Close\n2024-06-03,150.0\n"

    monkeypatch.setattr(cet, "get_config", lambda: _make_tool_config(
        current_ticker="AAPL", current_trade_date="2024-06-03",
        current_benchmark="SPY"))
    monkeypatch.setattr(cet, "route_to_vendor", fake_route)

    msg = cet.execute_python.invoke(
        {"code": "result = ['benchmark_df' in dir(), 'df' in dir()]"})
    assert "False" in msg and "True" in msg


def test_tool_skips_benchmark_when_same_as_ticker(monkeypatch):
    """Analyzing the benchmark itself (e.g. SPY) does not inject a duplicate."""
    from tradingagents.agents.utils import code_execution_tools as cet

    calls = []

    def fake_route(method, ticker, start, end):
        if method != "get_stock_data":
            return "NO_DATA_AVAILABLE"
        calls.append(ticker)
        return "# header\n\nDate,Close\n2024-06-03,500.0\n"

    monkeypatch.setattr(cet, "get_config", lambda: _make_tool_config(
        current_ticker="SPY", current_trade_date="2024-06-03",
        current_benchmark="SPY"))
    monkeypatch.setattr(cet, "route_to_vendor", fake_route)

    msg = cet.execute_python.invoke(
        {"code": "result = ['benchmark_df' in dir(), 'df' in dir()]"})
    assert calls == ["SPY"]
    assert "False" in msg and "True" in msg


def test_tool_injects_financials(monkeypatch):
    """financials dict is injected with line items as index, columns as periods."""
    from tradingagents.agents.utils import code_execution_tools as cet

    def fake_route(method, ticker, *args):
        if method == "get_stock_data":
            return "# header\n\nDate,Close\n2024-06-03,150.0\n"
        if method == "get_income_statement":
            return "# header\n\n,2023-12-31\nTotal Revenue,1000\nNet Income,200\n"
        if method == "get_balance_sheet":
            return "# header\n\n,2023-12-31\nTotal Assets,5000\n"
        if method == "get_cashflow":
            return "# header\n\n,2023-12-31\nFree Cash Flow,300\n"
        raise AssertionError(f"unexpected method {method}")

    monkeypatch.setattr(cet, "get_config", lambda: _make_tool_config(
        current_ticker="AAPL", current_trade_date="2024-06-03"))
    monkeypatch.setattr(cet, "route_to_vendor", fake_route)

    msg = cet.execute_python.invoke({
        "code": (
            "result = [sorted(financials.keys()),\n"
            "          float(financials['income_stmt'].loc['Total Revenue'].iloc[-1]),\n"
            "          float(financials['cashflow'].loc['Free Cash Flow'].iloc[-1])]"
        ),
    })
    assert "balance_sheet" in msg
    assert "1000.0" in msg
    assert "300.0" in msg


def test_tool_financials_fail_open(monkeypatch):
    """Missing statements are omitted; the ones that load still inject."""
    from tradingagents.agents.utils import code_execution_tools as cet

    def fake_route(method, ticker, *args):
        if method == "get_stock_data":
            return "# header\n\nDate,Close\n2024-06-03,150.0\n"
        if method == "get_income_statement":
            raise RuntimeError("income statement unavailable")
        if method == "get_balance_sheet":
            return "# header\n\n,2023-12-31\nTotal Assets,5000\n"
        if method == "get_cashflow":
            return "NO_DATA_AVAILABLE: AAPL"
        raise AssertionError(f"unexpected method {method}")

    monkeypatch.setattr(cet, "get_config", lambda: _make_tool_config(
        current_ticker="AAPL", current_trade_date="2024-06-03"))
    monkeypatch.setattr(cet, "route_to_vendor", fake_route)

    msg = cet.execute_python.invoke({"code": "result = sorted(financials.keys())"})
    assert "balance_sheet" in msg
    assert "income_stmt" not in msg
    assert "cashflow" not in msg
