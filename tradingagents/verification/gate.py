"""The grounding gate: orchestrate verifier + classifier into a decision.

This is the pure, graph-independent core of the corrected online pipeline:

    report ->  deterministic verifier  (bad stamps: fabricated / mismatched)
           +   LLM classifier          (computed metrics with no valid stamp)
           ->  decide:
                 PASS      nothing ungrounded
                 RETRY     ungrounded + retries left: demand the model ACTUALLY
                           compute each item via execute_python and cite the id
                           the tool returns (never "just append a tag")
                 FALLBACK  retries exhausted: annotate the figures as unverified
                           so nothing ungrounded is stated as plain fact

The crucial design point lives in :func:`_build_feedback`: the retry instruction
is "go compute it, then cite the real id", not "add provenance".  Because ids
are minted by the ledger, the only way to satisfy it is to run the computation —
retrofitting a tag cannot pass the deterministic check on the next round.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .classifier import classify_ungrounded
from .grounding import StampedClaim, Verdict, audit_stamps
from .ledger import ComputationLedger


class GateStatus(str, Enum):
    PASS = "pass"
    RETRY = "retry"
    FALLBACK = "fallback"


@dataclass
class GateOutcome:
    status: GateStatus
    report: str
    feedback: str = ""
    problems: list[StampedClaim] = field(default_factory=list)
    ungrounded: list[dict] = field(default_factory=list)


def run_gate(
    report: str,
    ledger: ComputationLedger | None,
    classifier_llm,
    attempt: int,
    max_retries: int,
) -> GateOutcome:
    """Run the gate once for ``report`` at retry index ``attempt``.

    ``attempt`` is 0 on the first pass.  ``classifier_llm`` may be ``None`` to
    run the deterministic check only.
    """
    report = report or ""
    claims = audit_stamps(report, ledger)
    problems = [c for c in claims if c.verdict != Verdict.OK]
    valid_ids = ledger.ids() if ledger is not None else []
    ungrounded = classify_ungrounded(report, valid_ids, classifier_llm)

    if not problems and not ungrounded:
        return GateOutcome(GateStatus.PASS, report)

    if attempt < max_retries:
        return GateOutcome(
            GateStatus.RETRY,
            report,
            feedback=_build_feedback(problems, ungrounded),
            problems=problems,
            ungrounded=ungrounded,
        )

    return GateOutcome(
        GateStatus.FALLBACK,
        _annotate(report, problems, ungrounded),
        problems=problems,
        ungrounded=ungrounded,
    )


def _build_feedback(problems: list[StampedClaim], ungrounded: list[dict]) -> str:
    lines = [
        "GROUNDING CHECK FAILED. Your report states computed numbers that are "
        "not backed by a real computation. Keep your analysis and wording; fix "
        "ONLY the grounding of the figures below.",
        "",
    ]
    for c in problems:
        if c.verdict == Verdict.FABRICATED_CITATION:
            lines.append(
                f"- The tag [calc:{c.calc_id}] does not refer to any computation "
                "you actually ran. Do NOT invent provenance tags. Recompute the "
                "value with execute_python and cite the [calc:<id>] it returns, "
                "or drop the claim."
            )
        elif c.verdict == Verdict.VALUE_MISMATCH:
            lines.append(
                f"- The value near [calc:{c.calc_id}] ({c.value}) does not match "
                "what that computation returned. State exactly the number "
                "execute_python produced."
            )
    for f in ungrounded:
        metric = f.get("metric", "a computed metric")
        value = f.get("value", "")
        lines.append(
            f"- '{metric}' ({value}) is a computed metric stated without a valid "
            "[calc:<id>] stamp. Use execute_python to compute it for real, then "
            "state the result followed immediately by the [calc:<id>] the tool "
            "returns. If you cannot compute it, do not state it as a number."
        )
    lines += [
        "",
        "Call execute_python for each item above and rewrite the report so every "
        "computed number is immediately followed by the [calc:<id>] returned by "
        "the tool. Appending a tag without running the computation will fail the "
        "next check.",
    ]
    return "\n".join(lines)


def _annotate(report: str, problems: list[StampedClaim], ungrounded: list[dict]) -> str:
    notes = [
        "",
        "---",
        "**⚠️ Verification notes (automated):** the figures below could "
        "not be grounded in a verified computation and should be treated as "
        "unverified:",
    ]
    for c in problems:
        detail = "fabricated citation" if c.verdict == Verdict.FABRICATED_CITATION else "value does not match the computation"
        val = f" (stated {c.value})" if c.value is not None else ""
        notes.append(f"- `[calc:{c.calc_id}]`{val} — {detail}")
    for f in ungrounded:
        metric = f.get("metric", "computed metric")
        value = f.get("value", "")
        notes.append(f"- {metric} {value} — no verified computation")
    return report + "\n" + "\n".join(notes)
