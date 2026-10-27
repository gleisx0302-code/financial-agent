# TradingAgents/graph/reflection.py

import logging
from typing import Any

logger = logging.getLogger(__name__)


class Reflector:
    """Handles reflection on trading decisions."""

    def __init__(self, quick_thinking_llm: Any):
        """Initialize the reflector with an LLM."""
        self.quick_thinking_llm = quick_thinking_llm
        self.log_reflection_prompt = self._get_log_reflection_prompt()
        self.research_note_prompt = self._get_research_note_prompt()

    def _get_log_reflection_prompt(self) -> str:
        """Concise prompt for reflect_on_final_decision (Phase B log entries).

        Produces 2-4 sentences of plain prose — compact enough to be re-injected
        into future agent prompts without bloating the context window.
        """
        return (
            "You are a trading analyst reviewing your own past decision now that the outcome is known.\n"
            "Write exactly 2-4 sentences of plain prose (no bullets, no headers, no markdown).\n\n"
            "Cover in order:\n"
            "1. Was the directional call correct? (cite the alpha figure)\n"
            "2. Which part of the investment thesis held or failed?\n"
            "3. One concrete lesson to apply to the next similar analysis.\n\n"
            "Be specific and terse. Your output will be stored verbatim in a decision log "
            "and re-read by future analysts, so every word must earn its place."
        )

    def _get_research_note_prompt(self) -> str:
        """Prompt for distill_research_note — an outcome-independent entry.

        Unlike the reflection prompt, this is written right after an analysis,
        before the market outcome is known, so it must contain no judgement of
        whether the call was right and no price prediction — only the reusable
        framework and durable insights a future analyst could apply elsewhere.
        """
        return (
            "You are a research analyst writing one reusable notebook entry right "
            "after finishing an analysis. The market outcome is NOT yet known.\n"
            "In 2-5 sentences of plain prose (no bullets, no headers, no markdown), capture:\n"
            "1. The analytical FRAMEWORK used (e.g. which valuation model and its key assumptions).\n"
            "2. One or two durable INSIGHTS about this company or its sector that would help a "
            "future, possibly cross-company, analysis.\n\n"
            "Do NOT give a buy/sell call, a rating, or any price prediction. "
            "Your output is stored verbatim and re-read by future analysts, so every word must count."
        )

    def distill_research_note(self, final_state: dict) -> str:
        """Distill one reusable, outcome-independent research note from a run.

        Draws on the fundamentals report, the research manager's investment
        plan, and the market report. Returns an empty string if there is no
        usable material or the LLM call fails — the caller treats the notebook
        as non-critical.
        """
        context = "\n\n".join(
            part for part in (
                (final_state.get("fundamentals_report") or "")[:2000],
                (final_state.get("investment_plan") or "")[:2000],
                (final_state.get("market_report") or "")[:1000],
            ) if part.strip()
        )
        if not context.strip():
            return ""
        try:
            messages = [
                ("system", self.research_note_prompt),
                ("human", context),
            ]
            return self.quick_thinking_llm.invoke(messages).content
        except Exception as exc:  # noqa: BLE001 - note is non-critical
            logger.warning("distill_research_note failed: %s", exc)
            return ""

    def reflect_on_final_decision(
        self,
        final_decision: str,
        raw_return: float,
        alpha_return: float,
        benchmark_name: str = "SPY",
    ) -> str:
        """Single reflection call on the final trade decision with outcome context.

        Used by Phase B deferred reflection. The final_trade_decision already
        synthesises all analyst insights, so no separate market context is needed.
        ``benchmark_name`` is the label used for the alpha line (e.g. ``"SPY"``
        for US tickers, ``"^N225"`` for ``.T`` listings); defaults to SPY for
        callers that haven't been updated to thread the benchmark through.
        """
        messages = [
            ("system", self.log_reflection_prompt),
            (
                "human",
                (
                    f"Raw return: {raw_return:+.1%}\n"
                    f"Alpha vs {benchmark_name}: {alpha_return:+.1%}\n\n"
                    f"Final Decision:\n{final_decision}"
                ),
            ),
        ]
        return self.quick_thinking_llm.invoke(messages).content
