"""Tests for the grounding gate orchestration and the verification node."""

from tradingagents.verification.gate import GateStatus, run_gate
from tradingagents.verification.ledger import ComputationLedger
from tradingagents.verification.node import (
    create_verification_node,
    should_route_verification,
)


class _FakeLLM:
    """Classifier stub returning a fixed JSON payload."""

    def __init__(self, content: str):
        self._content = content

    def invoke(self, _messages):
        class _Resp:
            content = self._content

        return _Resp()


_NO_FLAGS = _FakeLLM('{"flagged": []}')
_ONE_FLAG = _FakeLLM(
    '{"flagged": [{"metric": "beta", "value": "1.2", "why": "no stamp"}]}'
)


def _ledger_with(result: str):
    ledger = ComputationLedger()
    cid = ledger.register(code="x", stdout="", result=result)
    return ledger, cid


def test_gate_passes_when_everything_is_grounded():
    ledger, cid = _ledger_with("1.1762")
    report = f"beta is 1.18 [calc:{cid}]"
    outcome = run_gate(report, ledger, _NO_FLAGS, attempt=0, max_retries=1)
    assert outcome.status == GateStatus.PASS


def test_gate_retries_on_fabricated_citation_with_compute_instruction():
    ledger = ComputationLedger()
    report = "beta is 1.18 [calc:dead00]"
    outcome = run_gate(report, ledger, _NO_FLAGS, attempt=0, max_retries=1)
    assert outcome.status == GateStatus.RETRY
    # Feedback must demand real computation, never "just add a tag".
    assert "execute_python" in outcome.feedback
    assert "invent" in outcome.feedback.lower()


def test_gate_retries_on_llm_flagged_ungrounded_metric():
    ledger = ComputationLedger()
    report = "beta is 1.2 with no stamp at all"
    outcome = run_gate(report, ledger, _ONE_FLAG, attempt=0, max_retries=1)
    assert outcome.status == GateStatus.RETRY
    assert "beta" in outcome.feedback


def test_gate_falls_back_and_annotates_when_retries_exhausted():
    ledger = ComputationLedger()
    report = "beta is 1.18 [calc:dead00]"
    outcome = run_gate(report, ledger, _NO_FLAGS, attempt=1, max_retries=1)
    assert outcome.status == GateStatus.FALLBACK
    assert "Verification notes" in outcome.report
    assert report in outcome.report  # original content preserved


def test_gate_deterministic_only_when_no_classifier():
    ledger, cid = _ledger_with("1.1762")
    report = f"beta is 1.18 [calc:{cid}], and p/e of 28 (uncomputed)"
    # Without the classifier, an un-stamped number is not flagged.
    outcome = run_gate(report, ledger, None, attempt=0, max_retries=1)
    assert outcome.status == GateStatus.PASS


def test_node_retry_appends_feedback_and_sets_decision():
    node = create_verification_node(
        report_key="market_report",
        agent_node="Market Analyst",
        clear_node="Msg Clear Market",
        classifier_llm=_NO_FLAGS,
        max_retries=1,
    )
    state = {"market_report": "beta is 1.18 [calc:dead00]"}
    update = node(state)
    assert update["verification_decision"] == "retry"
    assert update["verification_rounds"]["market_report"] == 1
    assert len(update["messages"]) == 1
    assert should_route_verification(update, "Market Analyst", "Msg Clear Market") == "Market Analyst"


def test_node_proceeds_and_annotates_on_exhausted_retries():
    node = create_verification_node(
        report_key="market_report",
        agent_node="Market Analyst",
        clear_node="Msg Clear Market",
        classifier_llm=_NO_FLAGS,
        max_retries=1,
    )
    # Already retried once.
    state = {
        "market_report": "beta is 1.18 [calc:dead00]",
        "verification_rounds": {"market_report": 1},
    }
    update = node(state)
    assert update["verification_decision"] == "proceed"
    assert "Verification notes" in update["market_report"]
    assert should_route_verification(update, "Market Analyst", "Msg Clear Market") == "Msg Clear Market"


def test_node_passes_clean_report_without_touching_it():
    ledger, cid = _ledger_with("1.1762")
    from tradingagents.verification import ledger as ledger_mod

    ledger_mod._CURRENT["ledger"] = ledger
    try:
        node = create_verification_node(
            report_key="market_report",
            agent_node="Market Analyst",
            clear_node="Msg Clear Market",
            classifier_llm=_NO_FLAGS,
            max_retries=1,
        )
        state = {"market_report": f"beta is 1.18 [calc:{cid}]"}
        update = node(state)
        assert update["verification_decision"] == "proceed"
        assert "market_report" not in update  # clean report left untouched
    finally:
        ledger_mod._CURRENT.pop("ledger", None)
