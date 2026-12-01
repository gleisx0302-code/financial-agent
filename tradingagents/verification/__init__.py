"""Provenance-based grounding verification for computed numbers.

The corrected pipeline (design discussion, Nov 2026):

1. **Hard ledger** (:mod:`ledger`) — every ``execute_python`` call registers its
   result under a *system-generated, unforgeable* id and hands that id back to
   the model to cite as ``[calc:<id>]``.  A number is grounded because it came
   out of the ledger, not because a citation string was appended after the fact,
   so a fabricated tag can always be detected (the id simply will not exist).

2. **Deterministic verifier** (:mod:`grounding`) — parses the stamps out of a
   report and checks each against the ledger: the id must exist (else it is a
   fabricated citation) and the stated value must match what the computation
   returned (else it is a value mismatch).  No LLM involved — this is the
   authoritative check and doubles as the offline grounding-audit tool.

3. **Classifier** (:mod:`classifier`) — an LLM pass that flags *computed*
   metrics stated as fact that carry no valid stamp (the open-ended long tail a
   fixed script cannot enumerate).

4. **Gate** (:mod:`gate`) — orchestration: run the deterministic verifier and
   the classifier; if anything is ungrounded and retries remain, demand the
   model *actually compute it via execute_python* (never "just add a tag");
   otherwise fall back to annotating the unverifiable figures.

The LangGraph node that drives the retry loop lives in :mod:`node` and is
imported lazily (it pulls in langchain) so the ledger/verifier can be used from
lightweight offline eval scripts without that dependency.
"""

from .gate import GateOutcome, GateStatus, run_gate
from .grounding import StampedClaim, Verdict, audit_stamps, summarize_claims
from .ledger import (
    ComputationLedger,
    LedgerEntry,
    format_stamp,
    get_current_ledger,
    reset_current_ledger,
)

__all__ = [
    "ComputationLedger",
    "LedgerEntry",
    "format_stamp",
    "get_current_ledger",
    "reset_current_ledger",
    "StampedClaim",
    "Verdict",
    "audit_stamps",
    "summarize_claims",
    "GateOutcome",
    "GateStatus",
    "run_gate",
]
