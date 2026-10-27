"""Personalized portfolio-context feature.

Covers the serialization helper (``build_portfolio_context``), the state
threading (``create_initial_state``), the structured schema + render path, and
the Portfolio Manager prompt injection.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from tradingagents.agents.utils.agent_utils import build_portfolio_context
from tradingagents.graph.propagation import Propagator


# --- build_portfolio_context serialization ---

def test_portfolio_context_none_is_empty():
    assert build_portfolio_context(None) == ""


def test_portfolio_context_string_is_stripped():
    assert build_portfolio_context("  hold NVDA  \n") == "hold NVDA"


def test_portfolio_context_dict_serializes_holdings_and_profile():
    portfolio = {
        "positions": [
            {"ticker": "NVDA", "shares": 100, "cost_basis": 450,
             "unrealized_pnl": "+82%"},
            {"symbol": "AAPL", "shares": 50, "weight": "8%"},
        ],
        "cash": 50000,
        "risk_profile": "conservative",
        "horizon": "1 year",
    }
    text = build_portfolio_context(portfolio)
    assert "- NVDA 100 shares cost basis 450 unrealized P&L +82%" in text
    assert "- AAPL 50 shares weight 8%" in text
    assert "Available cash: 50000" in text
    assert "Risk profile: conservative" in text
    assert "Investment horizon: 1 year" in text


def test_portfolio_context_dict_accepts_holdings_alias():
    portfolio = {"holdings": [{"ticker": "TSLA", "shares": 10}],
                 "available_cash": 1000}
    text = build_portfolio_context(portfolio)
    assert "- TSLA 10 shares" in text
    assert "Available cash: 1000" in text


def test_portfolio_context_unsupported_type_is_empty():
    assert build_portfolio_context(["not", "a", "portfolio"]) == ""


# --- state threading ---

def test_initial_state_includes_portfolio_context():
    state = Propagator().create_initial_state(
        "NVDA", "2024-05-10", portfolio_context="hold 100 NVDA",
    )
    assert state["portfolio_context"] == "hold 100 NVDA"


def test_initial_state_default_portfolio_context_is_empty():
    state = Propagator().create_initial_state("NVDA", "2024-05-10")
    assert state["portfolio_context"] == ""


# --- schema render ---

def test_render_pm_decision_includes_position_action():
    from tradingagents.agents.schemas import (
        PortfolioDecision,
        PortfolioRating,
        PositionAction,
        render_pm_decision,
    )
    decision = PortfolioDecision(
        rating=PortfolioRating.BUY,
        executive_summary="es",
        investment_thesis="it",
        position_action=PositionAction(
            action="add", shares=20, reasoning="Up 82%, still room to grow.",
        ),
    )
    md = render_pm_decision(decision)
    assert "**Rating**: Buy" in md
    assert "**Position Action**: Add (increase existing position) (20 shares)" in md
    assert "**Action Reasoning**: Up 82%" in md


def test_render_pm_decision_omits_position_action_when_absent():
    from tradingagents.agents.schemas import (
        PortfolioDecision,
        PortfolioRating,
        render_pm_decision,
    )
    decision = PortfolioDecision(
        rating=PortfolioRating.HOLD,
        executive_summary="es",
        investment_thesis="it",
    )
    md = render_pm_decision(decision)
    assert "Position Action" not in md


# --- Portfolio Manager prompt ---

def _capturing_llm(captured, result):
    structured = MagicMock()
    structured.invoke.side_effect = lambda prompt: (
        captured.__setitem__("prompt", prompt) or result
    )
    llm = MagicMock()
    llm.with_structured_output.return_value = structured
    return llm


def _prompt_text(prompt) -> str:
    if isinstance(prompt, str):
        return prompt
    return "\n".join(str(m.get("content", "")) for m in prompt)


def _pm_state(**extra):
    risk = {
        "history": "h", "aggressive_history": "a", "conservative_history": "c",
        "neutral_history": "n", "current_aggressive_response": "",
        "current_conservative_response": "", "current_neutral_response": "",
        "latest_speaker": "Neutral", "count": 1,
    }
    state = {
        "company_of_interest": "NVDA",
        "risk_debate_state": risk,
        "investment_plan": "plan",
        "trader_investment_plan": "trader plan",
    }
    state.update(extra)
    return state


def test_pm_prompt_includes_portfolio_block_when_present():
    from tradingagents.agents.managers.portfolio_manager import create_portfolio_manager
    from tradingagents.agents.schemas import PortfolioDecision, PortfolioRating

    captured = {}
    llm = _capturing_llm(captured, PortfolioDecision(
        rating=PortfolioRating.BUY, executive_summary="es", investment_thesis="it",
    ))
    create_portfolio_manager(llm)(_pm_state(
        portfolio_context="Current holdings:\n- NVDA 100 shares cost basis 450",
    ))
    text = _prompt_text(captured["prompt"])
    assert "User's Portfolio Context" in text
    assert "NVDA 100 shares cost basis 450" in text
    assert "Position Action" in text


def test_pm_prompt_omits_portfolio_block_when_absent():
    from tradingagents.agents.managers.portfolio_manager import create_portfolio_manager
    from tradingagents.agents.schemas import PortfolioDecision, PortfolioRating

    captured = {}
    llm = _capturing_llm(captured, PortfolioDecision(
        rating=PortfolioRating.HOLD, executive_summary="es", investment_thesis="it",
    ))
    create_portfolio_manager(llm)(_pm_state())
    text = _prompt_text(captured["prompt"])
    assert "User's Portfolio Context" not in text
    assert "Position Action" not in text
