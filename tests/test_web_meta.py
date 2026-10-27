"""Tests for the web /api/meta payload and pure engine helpers."""

from __future__ import annotations

from web.engine import (
    _build_investment_section,
    _build_risk_section,
    _normalize_analysts,
    _recompute_agents,
)
from web.meta import build_meta
from web.record import RunRecord


def test_build_meta_has_expected_shape():
    meta = build_meta()
    assert len(meta["providers"]) > 10
    assert len(meta["models"]) == len(meta["providers"])
    assert any(p["key"] == "openai" for p in meta["providers"])
    assert [a["key"] for a in meta["analysts"]] == ["market", "social", "news", "fundamentals"]
    assert "English" in meta["languages"]
    assert meta["models"]["openai"]["quick"]
    assert meta["models"]["openai"]["deep"]


def test_build_meta_marks_key_optional_providers():
    meta = build_meta()
    ollama = next(p for p in meta["providers"] if p["key"] == "ollama")
    assert ollama["key_optional"] is True


def test_normalize_analysts_orders_and_dedupes():
    assert _normalize_analysts(["fundamentals", "market", "news"], "stock") == ["market", "news", "fundamentals"]
    assert _normalize_analysts([], "stock") == ["market"]


def test_normalize_analysts_drops_fundamentals_for_crypto():
    assert _normalize_analysts(["market", "fundamentals"], "crypto") == ["market"]
    assert _normalize_analysts(["fundamentals"], "crypto") == ["market"]


def test_build_investment_section_combines_debate():
    section = _build_investment_section({
        "bull_history": "bull says buy",
        "bear_history": "bear says sell",
        "judge_decision": "manager decides",
    })
    assert "### Bull Researcher Analysis" in section
    assert "### Bear Researcher Analysis" in section
    assert "### Research Manager Decision" in section
    assert "bull says buy" in section


def test_build_risk_section_excludes_judge():
    section = _build_risk_section({
        "aggressive_history": "agg",
        "neutral_history": "neu",
        "judge_decision": "PM decides",
    })
    assert "### Aggressive Analyst Analysis" in section
    assert "### Neutral Analyst Analysis" in section
    assert "Portfolio Manager Decision" not in section


def _run_with_state(**kwargs):
    run = RunRecord("test", {"run_id": "test"})
    for key, value in kwargs.items():
        setattr(run, key, value)
    return run


def test_recompute_agents_progresses():
    selected = ["market", "social", "news", "fundamentals"]
    run = _run_with_state(
        sections={"market_report": "m"},
        research={"bull": True, "bear": False, "judge": False},
        risk={"aggressive": False, "conservative": False, "neutral": False, "judge": False},
    )
    agents = {a["name"]: a for a in _recompute_agents(run, selected)}
    assert agents["Market Analyst"]["status"] == "completed"
    assert agents["Sentiment Analyst"]["status"] == "in_progress"
    assert agents["Bull Researcher"]["status"] == "completed"
    assert agents["Bear Researcher"]["status"] == "in_progress"
    assert agents["Portfolio Manager"]["status"] == "pending"


def test_recompute_agents_all_done():
    selected = ["market", "news"]
    run = _run_with_state(
        sections={"market_report": "m", "news_report": "n", "trader_investment_plan": "t"},
        research={"bull": True, "bear": True, "judge": True},
        risk={"aggressive": True, "conservative": True, "neutral": True, "judge": True},
    )
    agents = {a["name"]: a for a in _recompute_agents(run, selected)}
    assert all(a["status"] == "completed" for a in agents.values())
