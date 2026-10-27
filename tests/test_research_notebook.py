"""Tests for the cross-session research notebook and note distillation."""

from unittest.mock import MagicMock

import pytest

from tradingagents.agents.utils.research_notebook import ResearchNotebook
from tradingagents.graph.reflection import Reflector


@pytest.fixture()
def notebook(tmp_path):
    return ResearchNotebook({
        "research_memory_enabled": True,
        "research_notebook_path": str(tmp_path / "research_notebook.md"),
        "research_notebook_max_entries": 200,
    })


# --- Write / read round-trip ---

def test_write_then_read_back(notebook):
    notebook.add_note(
        trade_date="2024-06-03", ticker="NVDA", sector="Technology",
        tags=["semiconductors", "ai"],
        content="Used DCF with 3% terminal growth; core driver is data-center demand.",
    )
    entries = notebook.load_entries()
    assert len(entries) == 1
    e = entries[0]
    assert e["date"] == "2024-06-03"
    assert e["ticker"] == "NVDA"
    assert e["sector"] == "Technology"
    assert set(e["tags"]) == {"semiconductors", "ai"}
    assert "data-center demand" in e["content"]


def test_recall_prefers_same_ticker(notebook):
    notebook.add_note("2024-01-01", "AAPL", "Services growth thesis.", sector="Technology")
    notebook.add_note("2024-02-01", "NVDA", "Data-center demand thesis.", sector="Technology")
    out = notebook.get_relevant_notes("NVDA", sector="Technology")
    # Same-ticker note comes first.
    assert out.index("Data-center") < out.index("Services")


# --- Cross-company recall by sector/tags ---

def test_cross_company_recall_by_sector(notebook):
    notebook.add_note("2024-01-01", "AAPL", "AAPL framework note.", sector="Technology")
    out = notebook.get_relevant_notes("NVDA", sector="Technology")
    # A NVDA run surfaces the AAPL note because they share a sector.
    assert "AAPL framework note" in out


def test_cross_company_recall_by_tag(notebook):
    notebook.add_note("2024-01-01", "AAPL", "Chip supply note.", tags=["semiconductors"])
    out = notebook.get_relevant_notes("NVDA", sector="Energy", tags=["semiconductors"])
    assert "Chip supply note" in out


def test_unrelated_company_not_recalled(notebook):
    notebook.add_note("2024-01-01", "XOM", "Oil note.", sector="Energy")
    out = notebook.get_relevant_notes("NVDA", sector="Technology")
    assert out == ""


# --- Point-in-time filtering ---

def test_as_of_hides_future_notes(notebook):
    notebook.add_note("2024-01-01", "NVDA", "Past note.")
    notebook.add_note("2024-12-31", "NVDA", "Future note.")
    out = notebook.get_relevant_notes("NVDA", as_of="2024-06-01")
    assert "Past note" in out
    assert "Future note" not in out


def test_as_of_none_sees_all(notebook):
    notebook.add_note("2024-01-01", "NVDA", "Past note.")
    notebook.add_note("2024-12-31", "NVDA", "Later note.")
    out = notebook.get_relevant_notes("NVDA", as_of=None)
    assert "Past note" in out and "Later note" in out


# --- Rotation ---

def test_rotation_drops_oldest(tmp_path):
    nb = ResearchNotebook({
        "research_notebook_path": str(tmp_path / "nb.md"),
        "research_notebook_max_entries": 3,
    })
    for i in range(5):
        nb.add_note(f"2024-01-0{i+1}", "NVDA", f"note number {i}.")
    entries = nb.load_entries()
    assert len(entries) == 3
    contents = " ".join(e["content"] for e in entries)
    assert "note number 0" not in contents  # oldest dropped
    assert "note number 4" in contents       # newest kept


# --- Safe degradation ---

def test_no_path_is_safe():
    nb = ResearchNotebook({})  # no research_notebook_path
    nb.add_note("2024-01-01", "NVDA", "ignored")   # no error
    assert nb.load_entries() == []
    assert nb.get_relevant_notes("NVDA") == ""


def test_disabled_recall_returns_empty(tmp_path):
    nb = ResearchNotebook({
        "research_memory_enabled": False,
        "research_notebook_path": str(tmp_path / "nb.md"),
    })
    nb.add_note("2024-01-01", "NVDA", "should not be written")
    assert nb.get_relevant_notes("NVDA") == ""


def test_empty_content_not_written(notebook):
    notebook.add_note("2024-01-01", "NVDA", "   ")
    assert notebook.load_entries() == []


# --- distill_research_note (outcome-independent) ---

def test_distill_research_note_uses_llm():
    llm = MagicMock()
    llm.invoke.return_value = MagicMock(content="DCF framework; data-center driver.")
    reflector = Reflector(llm)
    note = reflector.distill_research_note({
        "fundamentals_report": "Revenue up 20%, margins expanding.",
        "investment_plan": "Overweight on durable demand.",
        "market_report": "Uptrend above 200 SMA.",
    })
    assert note == "DCF framework; data-center driver."
    # The prompt must forbid an outcome/price call.
    system_prompt = llm.invoke.call_args[0][0][0][1]
    assert "NOT yet known" in system_prompt


def test_distill_empty_state_returns_empty():
    reflector = Reflector(MagicMock())
    assert reflector.distill_research_note({}) == ""


def test_distill_llm_failure_degrades_to_empty():
    llm = MagicMock()
    llm.invoke.side_effect = RuntimeError("boom")
    reflector = Reflector(llm)
    note = reflector.distill_research_note({"fundamentals_report": "something"})
    assert note == ""
