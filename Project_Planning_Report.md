# Project Planning Report

**Project title:** A Multi-Agent System for Financial Research and Trading Decisions

**Author:** Ruixuan Xu ·  **Supervisor:** Hong Xu ·  **Date:** *2026-09*

---

## 1. Project Goal

This project builds a multi-agent system, driven by large language models (LLMs), that works like a small trading firm and gives an explainable investment recommendation for a chosen stock or asset.

The system splits the work across several agents. A group of analysts each looks at one angle: technical charts, market sentiment, news, and company fundamentals. A bull agent and a bear agent then debate the findings and settle on an investment plan. A trader turns that plan into a concrete proposal with an entry price, a stop-loss, and a position size. Finally, a risk team debates the proposal and a portfolio manager issues a final rating on a five-point scale (Buy, Overweight, Hold, Underweight, Sell).

On top of this pipeline, the project adds three things that make the system more useful: a back-testing engine to check whether its decisions make money, a way for agents to run their own calculations, and a memory that carries research across sessions.

## 2. Significance (What, Who, Why)

- What. The project delivers a decision engine that reasons like a coordinated team instead of a single black-box prediction, and lets its decisions be measured and its research continue over time.
- Who. It is aimed at researchers and students working on multi-agent LLM systems and computational finance, and at everyday or quantitative users who want an assistant they can question and check rather than a signal they must trust blindly.
- Why. Many financial AI tools today forget everything between sessions, hide the reasoning behind their conclusions, and cannot test whether their advice actually works. Adding memory, calculation, and back-testing fixes these gaps and lets the system prove its value through experiments, which is what a research project needs.

## 3. Problem Statement

A multi-agent pipeline that only writes a nicely worded recommendation runs into three problems:

1. No continuity. Every analysis starts from scratch. The system cannot reuse an earlier framework or compare a company with one it studied before, so it only answers single, one-off questions.
2. No calculation. When agents are limited to fixed data-fetching tools, they can only reason in words. They cannot run a regression, build a custom indicator, or test a strategy on their own.
3. No evaluation. Without a way to replay the agents' decisions over history and report returns, Sharpe ratio, and drawdown, there is no way to tell whether the decisions are any good.

The three problems build on each other: continuity makes longer research possible, calculation lets the agents act on it, and back-testing lets us check the outcome.

## 4. Proposed Solution and Deliverables

The pipeline is built on a graph-based orchestration layer (LangGraph) with support for several LLM providers, tool-based data access (yfinance, Alpha Vantage, FRED, Polymarket, Reddit, StockTwits, chosen through a vendor-routing layer), and point-in-time data handling so no future data leaks into a historical run. On this base, the project delivers:

Deliverable 1 — Back-testing engine. A module that runs the full pipeline across a series of historical dates and turns each rating into a simulated position. It produces an equity curve and the usual metrics: total and annualised return, alpha against a benchmark, Sharpe ratio, max drawdown, and win rate. The point-in-time checks are carried into the back-test loop so no step can see the future. This is the basis for evaluating everything else.

Deliverable 2 — Agent-driven calculation. A sandboxed `execute_python` tool that the analyst agents can call to run their own code in an isolated environment (Docker or a restricted subprocess). Agents can run regressions, correlations, custom indicators, or simple valuation models such as a DCF, and get back only a short summary. This keeps the amount of text sent to the LLM small while giving it real number-crunching ability.

Deliverable 3 — Cross-session research memory. A saved research notebook that holds reusable analysis frameworks and notes across companies, loaded automatically at the start of each session. This lets research continue over several sessions and makes comparisons possible, such as "compare AAPL with the NVDA analysis from last week."

Deliverable 4 — Evaluation and write-up. A comparison of the system before and after these additions (using Deliverable 1), plus the final dissertation and a demonstration.

## 5. Proposed Timeline

The work is planned in three stages, each ending in a checkpoint.

Stage 1 — by October 2026. Get the base multi-agent pipeline running end to end, finish studying the codebase and locking down the scope, and build the back-testing engine so the system can be measured from early on.

Stage 2 — by December 2026. Add the sandboxed calculation tool and connect it to the analysts, and build the cross-session memory so research carries over between sessions.

Stage 3 — by February 2027. Run the before-and-after experiments, tune the system based on the results, and finish the dissertation and demonstration.

