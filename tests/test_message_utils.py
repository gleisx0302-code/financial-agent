"""Tests for the shared message-inspection helpers."""

from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from tradingagents.message_utils import classify_message_type, extract_content_string


def test_extract_content_string_basic():
    assert extract_content_string("  hello  ") == "hello"
    assert extract_content_string(None) is None
    assert extract_content_string("") is None
    assert extract_content_string([]) is None


def test_extract_content_string_dict_and_list():
    assert extract_content_string({"text": "hi"}) == "hi"
    assert extract_content_string({"type": "text", "text": "x"}) == "x"
    assert extract_content_string([{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]) == "a b"


def test_extract_content_string_placeholder_strings():
    # "None" / "[]" parse as empty, so they are treated as no content.
    assert extract_content_string("None") is None
    assert extract_content_string("[]") is None
    assert extract_content_string("real text") == "real text"


def test_classify_control_continue():
    assert classify_message_type(HumanMessage(content="Continue")) == ("Control", "Continue")


def test_classify_user_agent_tool():
    assert classify_message_type(HumanMessage(content="NVDA")) == ("User", "NVDA")
    assert classify_message_type(AIMessage(content="Buy it")) == ("Agent", "Buy it")
    assert classify_message_type(ToolMessage(content="data", tool_call_id="1")) == ("Data", "data")


def test_classify_unknown_falls_back_to_system():
    class Unknown:
        content = "mystery"

    assert classify_message_type(Unknown()) == ("System", "mystery")
