"""LangGraph node that drives the grounding gate's retry loop.

Placed between an analyst and its message-clear node.  After the analyst
produces a report it runs :func:`run_gate` against the run's computation ledger
and decides:

* **retry** — append the gate's feedback as a HumanMessage and route back to the
  analyst, which will call ``execute_python`` to actually compute the flagged
  figures (reusing the existing analyst<->tools loop) and rewrite the report;
* **proceed** — route on to the clear node, having replaced the report with the
  annotated version when the retries were exhausted (fallback).

A per-report counter in state bounds the loop.  Kept in a separate module so the
ledger/verifier can be imported by offline eval scripts without pulling in
langchain.
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage

from .gate import GateStatus, run_gate
from .ledger import ComputationLedger, get_current_ledger


def create_verification_node(
    report_key: str,
    agent_node: str,
    clear_node: str,
    classifier_llm,
    max_retries: int,
    use_llm_classifier: bool = True,
):
    """Build the verification node for one analyst.

    ``agent_node`` / ``clear_node`` are the retry and proceed targets the paired
    router (:func:`should_route_verification`) selects between.
    """

    def verification_node(state):
        report = state.get(report_key) or ""
        ledger = get_current_ledger() or ComputationLedger()
        rounds = dict(state.get("verification_rounds") or {})
        attempt = rounds.get(report_key, 0)

        llm = classifier_llm if use_llm_classifier else None
        outcome = run_gate(report, ledger, llm, attempt, max_retries)

        rounds[report_key] = attempt + 1
        if outcome.status == GateStatus.RETRY:
            return {
                "messages": [HumanMessage(content=outcome.feedback)],
                "verification_rounds": rounds,
                "verification_decision": "retry",
            }

        update = {"verification_rounds": rounds, "verification_decision": "proceed"}
        if outcome.status == GateStatus.FALLBACK:
            # Replace the report with the annotated version so nothing ungrounded
            # is handed downstream as plain fact.
            update[report_key] = outcome.report
        return update

    return verification_node


def should_route_verification(state, agent_node: str, clear_node: str) -> str:
    """Route a verification node to the analyst (retry) or clear node (proceed)."""
    return agent_node if state.get("verification_decision") == "retry" else clear_node
