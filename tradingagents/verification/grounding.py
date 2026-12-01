"""Deterministic grounding verifier: check report stamps against the ledger.

This is the authoritative, LLM-free half of the pipeline.  For every
``[calc:<id>]`` stamp in a report it answers two questions with code:

1. Does the id actually exist in the computation ledger?  If not, the model
   invented the citation -> ``FABRICATED_CITATION``.
2. Does the number the report states next to the stamp match what that
   computation returned (within a rounding tolerance)?  If not, the model ran
   something but reported a different figure -> ``VALUE_MISMATCH``.

Otherwise the claim is ``OK``.  The same function is used two ways: online by
the verification gate, and offline as the grounding-audit tool over saved
reports (pair it with a ledger reconstructed from the run's tool trace).

Note the deliberate limit: this only verifies *stamped* numbers.  Deciding which
*un-stamped* numbers ought to have been computed (and are therefore ungrounded)
is an open-ended judgement left to the LLM classifier — a missing stamp is not,
by itself, proof of a hallucination.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .ledger import STAMP_RE, ComputationLedger, extract_numbers

# Relative tolerance for "the stated value matches the computed value".  This is
# a *faithfulness* check (report vs its own cited computation), so the only slack
# needed is display rounding: a report writing 1.18 for a computed 1.1762 is
# faithful.  It is NOT the looser methodology tolerance used when independently
# recomputing a metric for an accuracy audit.
MATCH_REL_TOL = 0.01

# How far back from a stamp to look for the number it annotates.
_LOOKBACK_CHARS = 80


class Verdict(str, Enum):
    OK = "ok"
    VALUE_MISMATCH = "value_mismatch"
    FABRICATED_CITATION = "fabricated_citation"


@dataclass
class StampedClaim:
    """One ``[calc:<id>]`` occurrence in a report and how it checked out."""

    calc_id: str
    value: float | None
    verdict: Verdict
    context: str


def _values_match(stated: float, candidates: list[float], rel_tol: float = MATCH_REL_TOL) -> bool:
    for c in candidates:
        if stated == c:
            return True
        denom = max(abs(stated), abs(c), 1e-9)
        if abs(stated - c) / denom <= rel_tol:
            return True
    return False


def audit_stamps(report: str, ledger: ComputationLedger | None) -> list[StampedClaim]:
    """Classify every ``[calc:<id>]`` stamp in ``report`` against ``ledger``.

    A ``None`` ledger is treated as empty, so every stamp reads as a fabricated
    citation — the correct result when no computation was recorded at all.
    """
    report = report or ""
    claims: list[StampedClaim] = []
    for m in STAMP_RE.finditer(report):
        calc_id = m.group(1)
        preceding = report[max(0, m.start() - _LOOKBACK_CHARS) : m.start()]
        nums = extract_numbers(preceding)
        value = nums[-1] if nums else None
        context = report[max(0, m.start() - _LOOKBACK_CHARS) : m.end()]
        context = " ".join(context.split())

        entry = ledger.get(calc_id) if ledger is not None else None
        if entry is None:
            verdict = Verdict.FABRICATED_CITATION
        elif value is None:
            # Stamp present but no adjacent number to check (e.g. tagging a
            # sentence rather than a figure): the citation is real, nothing to
            # contradict.
            verdict = Verdict.OK
        elif _values_match(value, entry.numbers):
            verdict = Verdict.OK
        else:
            verdict = Verdict.VALUE_MISMATCH

        claims.append(StampedClaim(calc_id=calc_id, value=value, verdict=verdict, context=context))
    return claims


def summarize_claims(claims: list[StampedClaim]) -> dict[str, int]:
    """Aggregate claim verdicts into counts for reporting/metrics."""
    counts = {v.value: 0 for v in Verdict}
    for c in claims:
        counts[c.verdict.value] += 1
    counts["total"] = len(claims)
    counts["grounded"] = counts[Verdict.OK.value]
    counts["ungrounded"] = (
        counts[Verdict.VALUE_MISMATCH.value] + counts[Verdict.FABRICATED_CITATION.value]
    )
    return counts
