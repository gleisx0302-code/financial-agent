"""Tests for the hard computation ledger (provenance for computed numbers)."""

from tradingagents.verification.ledger import (
    ComputationLedger,
    extract_numbers,
    format_stamp,
    get_current_ledger,
    reset_current_ledger,
)


def test_register_mints_unforgeable_id_and_stores_entry():
    ledger = ComputationLedger()
    calc_id = ledger.register(code="result = 1.17", stdout="", result="1.17")
    # 6-hex-char id the model could not have guessed.
    assert len(calc_id) == 6
    assert all(c in "0123456789abcdef" for c in calc_id)
    entry = ledger.get(calc_id)
    assert entry is not None
    assert entry.code == "result = 1.17"
    assert calc_id in ledger
    assert len(ledger) == 1


def test_ids_are_distinct_across_registrations():
    ledger = ComputationLedger()
    ids = {ledger.register("c", "", str(i)) for i in range(50)}
    assert len(ids) == 50


def test_entry_numbers_pulls_from_stdout_and_result():
    ledger = ComputationLedger()
    calc_id = ledger.register(code="x", stdout="beta vs SPY\n", result="1.1762")
    assert 1.1762 in ledger.get(calc_id).numbers


def test_extract_numbers_handles_separators_and_signs():
    nums = extract_numbers("fair value $1,234.50, growth -3.5%, beta 1.2e0")
    assert 1234.50 in nums
    assert -3.5 in nums
    assert 1.2 in nums


def test_format_stamp():
    assert format_stamp("a1b2c3") == "[calc:a1b2c3]"


def test_reset_and_get_current_ledger():
    first = reset_current_ledger()
    assert get_current_ledger() is first
    first.register("c", "", "1")
    second = reset_current_ledger()
    # A new run gets a fresh, empty ledger.
    assert get_current_ledger() is second
    assert len(second) == 0
