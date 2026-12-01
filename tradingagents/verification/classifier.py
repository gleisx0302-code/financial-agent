"""LLM classifier: flag computed metrics stated without valid provenance.

The deterministic verifier can only check numbers that *carry* a stamp.  It
cannot, by itself, know that an un-stamped ``beta of 1.2`` ought to have been
computed (and so is ungrounded) while ``5% of the portfolio`` is an innocent
planning figure that needs no computation.  That classification — which numbers
are *computed metrics* vs. raw quotes/plans — is the open-ended judgement handed
to this LLM pass.

It is deliberately narrow: it does NOT judge whether a number is correct, only
whether a computed-looking metric is missing a valid ``[calc:<id>]``.  It
fails open (returns an empty list) on any error, so a flaky classifier can never
block a run — the deterministic check is the backstop.
"""

from __future__ import annotations

import json
import logging
import re

logger = logging.getLogger(__name__)

_SYSTEM = (
    "You are a grounding checker for a financial research report. Your ONLY job "
    "is to find COMPUTED numeric metrics that are stated as fact but are NOT "
    "backed by a valid provenance stamp of the form [calc:<id>].\n\n"
    "A number NEEDS a [calc:<id>] stamp when it must be CALCULATED from data, "
    "e.g.: beta, correlation, volatility/standard deviation, CAGR or other "
    "growth rates, regression coefficients/R-squared, computed financial ratios "
    "(P/E you derived, margins, ROE, debt/equity), DCF or intrinsic-value "
    "figures, Sharpe ratio, max drawdown, relative strength figures.\n\n"
    "A number does NOT need a stamp when it is: a raw datum already returned by "
    "a data tool (last close, reported revenue, shares outstanding), a round "
    "planning figure (e.g. '5% of portfolio', 'stop 8% below'), a date, a "
    "generic threshold mentioned in passing (e.g. 'RSI above 70'), or a value "
    "that already carries a valid [calc:<id>] from the provided id list.\n\n"
    "Respond with STRICT JSON and nothing else:\n"
    '{"flagged": [{"metric": "<name>", "value": "<as written>", "why": "<short>"}]}\n'
    "Return an empty list if every computed metric is properly stamped."
)


def _parse_json(content: str) -> dict:
    """Best-effort JSON extraction tolerant of code fences and stray prose."""
    if not isinstance(content, str):
        return {}
    text = content.strip()
    # Strip ```json ... ``` fences if present.
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Fall back to the first balanced-looking object.
        brace = re.search(r"\{.*\}", text, re.DOTALL)
        if brace:
            try:
                return json.loads(brace.group())
            except json.JSONDecodeError:
                return {}
    return {}


def classify_ungrounded(report: str, valid_ids: list[str], llm) -> list[dict]:
    """Return a list of ``{"metric","value","why"}`` for ungrounded computed metrics.

    ``llm`` is any LangChain chat model (``.invoke`` returning a message with
    ``.content``).  Fails open: returns ``[]`` on empty input, a missing llm, or
    any error.
    """
    if llm is None or not report or not report.strip():
        return []
    try:
        human = (
            f"Valid provenance ids registered this run: {sorted(valid_ids)}\n\n"
            f"REPORT:\n{report[:8000]}"
        )
        resp = llm.invoke([("system", _SYSTEM), ("human", human)])
        content = getattr(resp, "content", resp)
        data = _parse_json(content)
        if not isinstance(data, dict):
            return []
        flagged = data.get("flagged", [])
        if not isinstance(flagged, list):
            return []
        return [f for f in flagged if isinstance(f, dict) and f.get("metric")]
    except Exception as exc:  # noqa: BLE001 - classifier is non-critical, fail open
        logger.warning("ungrounded-metric classifier failed: %s", exc)
        return []
