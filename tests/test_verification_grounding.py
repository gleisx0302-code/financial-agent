"""Tests for the deterministic grounding verifier."""

from tradingagents.verification.grounding import (
    Verdict,
    audit_stamps,
    summarize_claims,
)
from tradingagents.verification.ledger import ComputationLedger


def _ledger_with(result: str, stdout: str = "") -> tuple[ComputationLedger, str]:
    ledger = ComputationLedger()
    calc_id = ledger.register(code="x", stdout=stdout, result=result)
    return ledger, calc_id


def test_stamped_value_matching_ledger_is_ok():
    ledger, cid = _ledger_with(result="1.1762")
    report = f"The beta to SPY is 1.18 [calc:{cid}], indicating higher volatility."
    claims = audit_stamps(report, ledger)
    assert len(claims) == 1
    # 1.18 vs 1.1762 is within the rounding tolerance -> faithful.
    assert claims[0].verdict == Verdict.OK


def test_value_mismatch_is_flagged():
    ledger, cid = _ledger_with(result="0.92")
    report = f"The beta to SPY is 1.18 [calc:{cid}]."
    claims = audit_stamps(report, ledger)
    assert claims[0].verdict == Verdict.VALUE_MISMATCH
    assert claims[0].value == 1.18


def test_fabricated_citation_is_flagged():
    ledger = ComputationLedger()  # empty: no computation ever ran
    report = "The beta to SPY is 1.18 [calc:deadbe]."
    claims = audit_stamps(report, ledger)
    assert claims[0].verdict == Verdict.FABRICATED_CITATION


def test_none_ledger_treats_all_stamps_as_fabricated():
    report = "beta 1.18 [calc:abc123]"
    claims = audit_stamps(report, None)
    assert claims[0].verdict == Verdict.FABRICATED_CITATION


def test_stamp_without_adjacent_number_is_ok():
    ledger, cid = _ledger_with(result="1.1")
    report = f"We ran a regression against the benchmark [calc:{cid}]."
    claims = audit_stamps(report, ledger)
    assert claims[0].verdict == Verdict.OK
    assert claims[0].value is None


def test_summarize_counts():
    ledger, cid = _ledger_with(result="0.92")
    report = f"beta 1.18 [calc:{cid}] and corr 0.4 [calc:dead00]"
    counts = summarize_claims(audit_stamps(report, ledger))
    assert counts["total"] == 2
    assert counts["ungrounded"] == 2
    assert counts[Verdict.VALUE_MISMATCH.value] == 1
    assert counts[Verdict.FABRICATED_CITATION.value] == 1
