"""Drive one TradingAgents run and emit structured events for the dashboard.

This mirrors the CLI's ``run_analysis`` (same graph, same state derivation) but
publishes events through a :class:`web.record.RunRecord` instead of drawing to a
terminal. It never forks the analysis logic — it reuses ``TradingAgentsGraph``,
the analyst-execution helpers, and the same report/section derivation the CLI
uses, so web and CLI produce identical reports.
"""

from __future__ import annotations

import contextlib
import json
import os
import time
from pathlib import Path

from cli.stats_handler import StatsCallbackHandler
from cli.utils import detect_asset_type, resolve_backend_url
from tradingagents.agents.utils.agent_utils import build_portfolio_context
from tradingagents.agents.utils.rating import extract_rating
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.graph.analyst_execution import (
    AnalystWallTimeTracker,
    build_analyst_execution_plan,
    sync_analyst_tracker_from_chunk,
)
from tradingagents.graph.trading_graph import TradingAgentsGraph
from tradingagents.message_utils import classify_message_type
from tradingagents.reporting import write_report_tree

from .models import PortfolioInput, RunRequest
from .record import RunRecord

ANALYST_ORDER = ["market", "social", "news", "fundamentals"]
ANALYST_AGENT_NAMES = {
    "market": "Market Analyst",
    "social": "Sentiment Analyst",
    "news": "News Analyst",
    "fundamentals": "Fundamentals Analyst",
}
ANALYST_REPORT_MAP = {
    "market": "market_report",
    "social": "sentiment_report",
    "news": "news_report",
    "fundamentals": "fundamentals_report",
}


def _portfolio_dict(portfolio: PortfolioInput | None) -> dict | None:
    if portfolio is None:
        return None
    return {
        "positions": [
            {"ticker": h.ticker, "shares": h.shares, "cost_basis": h.cost_basis}
            for h in portfolio.positions
        ],
        "cash": portfolio.cash,
        "risk_profile": portfolio.risk_profile,
        "horizon": portfolio.horizon,
    }


def _normalize_analysts(analysts: list[str], asset_type: str) -> list[str]:
    selected = [a for a in ANALYST_ORDER if a in analysts]
    if asset_type == "crypto":
        selected = [a for a in selected if a != "fundamentals"]
    return selected or ["market"]


def _build_config(req: RunRequest) -> dict:
    config = DEFAULT_CONFIG.copy()
    depth = req.research_depth or 1
    if not os.environ.get("TRADINGAGENTS_MAX_DEBATE_ROUNDS"):
        config["max_debate_rounds"] = depth
    if not os.environ.get("TRADINGAGENTS_MAX_RISK_ROUNDS"):
        config["max_risk_discuss_rounds"] = depth
    config["quick_think_llm"] = req.quick_model or config["quick_think_llm"]
    config["deep_think_llm"] = req.deep_model or config["deep_think_llm"]
    config["backend_url"] = resolve_backend_url(
        req.llm_provider, req.backend_url, env_url=DEFAULT_CONFIG["backend_url"]
    )
    config["llm_provider"] = req.llm_provider.lower()
    config["google_thinking_level"] = req.google_thinking_level
    config["openai_reasoning_effort"] = req.openai_reasoning_effort
    config["anthropic_effort"] = req.anthropic_effort
    config["output_language"] = req.output_language or "English"
    if req.checkpoint is not None:
        config["checkpoint_enabled"] = req.checkpoint
    return config


def _build_investment_section(debate: dict) -> str:
    parts = []
    if (debate.get("bull_history") or "").strip():
        parts.append("### Bull Researcher Analysis\n" + debate["bull_history"].strip())
    if (debate.get("bear_history") or "").strip():
        parts.append("### Bear Researcher Analysis\n" + debate["bear_history"].strip())
    if (debate.get("judge_decision") or "").strip():
        parts.append("### Research Manager Decision\n" + debate["judge_decision"].strip())
    return "\n\n".join(parts)


def _build_risk_section(risk: dict) -> str:
    parts = []
    if (risk.get("aggressive_history") or "").strip():
        parts.append("### Aggressive Analyst Analysis\n" + risk["aggressive_history"].strip())
    if (risk.get("conservative_history") or "").strip():
        parts.append("### Conservative Analyst Analysis\n" + risk["conservative_history"].strip())
    if (risk.get("neutral_history") or "").strip():
        parts.append("### Neutral Analyst Analysis\n" + risk["neutral_history"].strip())
    return "\n\n".join(parts)


def _recompute_agents(run: RunRecord, selected: list[str]) -> list[dict]:
    agents: list[dict] = []

    def add(name, team, status):
        agents.append({"name": name, "team": team, "status": status})

    # Analyst team
    found_active = False
    for key in ANALYST_ORDER:
        if key not in selected:
            continue
        name = ANALYST_AGENT_NAMES[key]
        has = bool((run.sections.get(ANALYST_REPORT_MAP[key]) or "").strip())
        if has:
            add(name, "Analyst Team", "completed")
        elif not found_active:
            add(name, "Analyst Team", "in_progress")
            found_active = True
        else:
            add(name, "Analyst Team", "pending")

    # Research team
    bull, bear, judge = run.research["bull"], run.research["bear"], run.research["judge"]
    if judge:
        add("Bull Researcher", "Research Team", "completed")
        add("Bear Researcher", "Research Team", "completed")
        add("Research Manager", "Research Team", "completed")
    elif bull or bear:
        add("Bull Researcher", "Research Team", "completed" if bull else "in_progress")
        add("Bear Researcher", "Research Team", "completed" if bear else "in_progress")
        add("Research Manager", "Research Team", "pending")
    else:
        add("Bull Researcher", "Research Team", "in_progress" if not found_active else "pending")
        add("Bear Researcher", "Research Team", "pending")
        add("Research Manager", "Research Team", "pending")

    # Trader
    trader_done = bool((run.sections.get("trader_investment_plan") or "").strip())
    add("Trader", "Trading Team", "completed" if trader_done else ("in_progress" if judge else "pending"))

    # Risk team + PM
    agg, con, neu = run.risk["aggressive"], run.risk["conservative"], run.risk["neutral"]
    rjudge = run.risk["judge"]
    order = [("Aggressive Analyst", agg), ("Conservative Analyst", con), ("Neutral Analyst", neu)]
    spoken = sum(1 for _, b in order if b)
    risk_status = {}
    for i, (name, spoken_flag) in enumerate(order):
        if spoken_flag:
            risk_status[name] = "completed"
        elif i == spoken:
            risk_status[name] = "in_progress"
        else:
            risk_status[name] = "pending"
    add("Aggressive Analyst", "Risk Management", risk_status["Aggressive Analyst"])
    add("Neutral Analyst", "Risk Management", risk_status["Neutral Analyst"])
    add("Conservative Analyst", "Risk Management", risk_status["Conservative Analyst"])
    if rjudge:
        add("Portfolio Manager", "Portfolio Management", "completed")
    elif spoken == 3:
        add("Portfolio Manager", "Portfolio Management", "in_progress")
    else:
        add("Portfolio Manager", "Portfolio Management", "pending")

    return agents


def _compute_phase(run: RunRecord, selected: list[str]) -> str:
    analysts_done = all(
        bool((run.sections.get(ANALYST_REPORT_MAP[k]) or "").strip())
        for k in ANALYST_ORDER if k in selected
    )
    if not analysts_done:
        return "analysts"
    if not run.research["judge"]:
        return "research"
    if not (run.sections.get("trader_investment_plan") or "").strip():
        return "trading"
    if not run.risk["judge"]:
        return "risk"
    return "portfolio"


def _emit_stats(run: RunRecord, handler: StatsCallbackHandler, tracker: AnalystWallTimeTracker) -> None:
    stats = handler.get_stats()
    stats["elapsed_s"] = round(time.time() - run.started_at, 1) if run.started_at else 0.0
    stats["wall_times"] = tracker.get_wall_times()
    run.set_stats(stats)
    run.emit("stats", stats)


def _process_chunk(
    run: RunRecord,
    chunk: dict,
    selected: list[str],
    tracker: AnalystWallTimeTracker,
    handler: StatsCallbackHandler,
) -> None:
    # Messages + tool calls
    for message in chunk.get("messages", []):
        message_id = getattr(message, "id", None)
        if message_id is not None and run.seen(message_id):
            continue
        kind, content = classify_message_type(message)
        if content and content.strip():
            run.emit("message", {"kind": kind, "content": content})
        for tc in getattr(message, "tool_calls", None) or []:
            if isinstance(tc, dict):
                run.emit("tool_call", {"name": tc.get("name"), "args": tc.get("args")})
            else:
                run.emit("tool_call", {"name": tc.name, "args": tc.args})

    sync_analyst_tracker_from_chunk(tracker, chunk)

    # Analyst reports
    for key in ANALYST_ORDER:
        if key not in selected:
            continue
        report_key = ANALYST_REPORT_MAP[key]
        if chunk.get(report_key):
            run.set_section(report_key, chunk[report_key])
            run.emit("section", {"key": report_key, "content": chunk[report_key]})

    # Research debate
    if chunk.get("investment_debate_state"):
        debate = chunk["investment_debate_state"]
        if (debate.get("bull_history") or "").strip():
            run.research["bull"] = True
        if (debate.get("bear_history") or "").strip():
            run.research["bear"] = True
        if (debate.get("judge_decision") or "").strip():
            run.research["judge"] = True
        section = _build_investment_section(debate)
        if section:
            run.set_section("investment_plan", section)
            run.emit("section", {"key": "investment_plan", "content": section})

    # Trader
    if chunk.get("trader_investment_plan"):
        run.set_section("trader_investment_plan", chunk["trader_investment_plan"])
        run.emit("section", {"key": "trader_investment_plan", "content": chunk["trader_investment_plan"]})

    # Risk debate
    if chunk.get("risk_debate_state"):
        risk = chunk["risk_debate_state"]
        if (risk.get("aggressive_history") or "").strip():
            run.risk["aggressive"] = True
        if (risk.get("conservative_history") or "").strip():
            run.risk["conservative"] = True
        if (risk.get("neutral_history") or "").strip():
            run.risk["neutral"] = True
        if (risk.get("judge_decision") or "").strip():
            run.risk["judge"] = True
        risk_section = _build_risk_section(risk)
        if risk_section:
            run.set_section("risk_debate", risk_section)
            run.emit("section", {"key": "risk_debate", "content": risk_section})

    # Agents + phase
    agents = _recompute_agents(run, selected)
    run.set_agents(agents)
    run.emit("agents", {"agents": agents})

    phase = _compute_phase(run, selected)
    if phase != run.phase:
        run.set_phase(phase)
        run.emit("phase", {"phase": phase})

    _emit_stats(run, handler, tracker)


def _save_report(run: RunRecord, final_state: dict, ticker: str, config: dict) -> str:
    results_dir = Path(config["results_dir"]) / "reports" / run.id
    report_file = write_report_tree(final_state, ticker, results_dir)
    run.summary.update({
        "status": "succeeded",
        "rating": (run.final or {}).get("rating"),
        "finished_at": run.finished_at,
    })
    (results_dir / "run.json").write_text(
        json.dumps(run.summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return str(report_file)


def execute_run(run: RunRecord) -> None:
    req: RunRequest = run.request
    run.set_status("running")
    run.started_at = time.time()

    asset_type = req.asset_type or detect_asset_type(req.ticker).value
    selected = _normalize_analysts(req.analysts, asset_type)
    config = _build_config(req)

    run.emit("run_started", {
        "ticker": req.ticker,
        "date": req.analysis_date,
        "asset_type": asset_type,
        "analysts": selected,
        "provider": config["llm_provider"],
        "quick_model": config["quick_think_llm"],
        "deep_model": config["deep_think_llm"],
    })

    stats_handler = StatsCallbackHandler()

    try:
        graph = TradingAgentsGraph(
            selected, config=config, debug=False, callbacks=[stats_handler]
        )
    except Exception as exc:  # noqa: BLE001 - surface config/LLM setup errors
        run.set_error(str(exc))
        run.emit("error", {"message": str(exc)})
        run.finish("failed")
        return

    try:
        research_notes = graph.begin_run(req.ticker, req.analysis_date)
        if research_notes:
            run.emit("research_notes", {"notes": research_notes})

        instrument_context = graph.resolve_instrument_context(req.ticker, asset_type)
        init_state = graph.propagator.create_initial_state(
            req.ticker,
            req.analysis_date,
            asset_type=asset_type,
            instrument_context=instrument_context,
            research_notes=research_notes,
            portfolio_context=build_portfolio_context(_portfolio_dict(req.portfolio)),
        )
        args = graph.propagator.get_graph_args(callbacks=[stats_handler])

        checkpoint_tid = graph.begin_checkpoint(req.ticker, req.analysis_date, asset_type)
        if checkpoint_tid is not None:
            args.setdefault("config", {}).setdefault("configurable", {})["thread_id"] = checkpoint_tid

        plan = build_analyst_execution_plan(selected)
        tracker = AnalystWallTimeTracker(plan)
        if selected:
            tracker.mark_started(selected[0])

        final_state: dict = {}
        try:
            for chunk in graph.graph.stream(graph.checkpoint_input(init_state), **args):
                if run.cancel_flag.is_set():
                    run.finish("cancelled")
                    return
                final_state.update(chunk)
                _process_chunk(run, chunk, selected, tracker, stats_handler)
            graph.clear_checkpoint_on_success(req.ticker, req.analysis_date, asset_type)
        finally:
            graph.end_checkpoint()

    except Exception as exc:  # noqa: BLE001 - report the failure to the UI
        run.set_error(str(exc))
        run.emit("error", {"message": str(exc)})
        run.finish("failed")
        return

    # Post-run: distill a research note (best-effort), never blocks the run.
    with contextlib.suppress(Exception):
        graph.record_research_note(final_state, req.ticker, req.analysis_date)

    final_decision = final_state.get("final_trade_decision", "")
    run.set_final({
        "markdown": final_decision,
        "rating": extract_rating(final_decision),
    })
    run.emit("final", run.final)

    report_path = _save_report(run, final_state, req.ticker, config)
    run.report_path = report_path

    run.finish("succeeded")
