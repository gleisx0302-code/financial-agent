# Financial Agent

**A multi-agent system for financial research and trading decisions.**

English | [简体中文](README.zh-CN.md)

> This is a research prototype, not financial, investment, or trading advice. It does not place live orders.

---

## Overview

Financial Agent turns one investment question into a structured research process. Instead of asking a single model for a price prediction, it runs a small "trading firm" of LLM agents:

- four analysts examine the instrument from different angles;
- a bull and a bear debate the evidence;
- a trader converts the view into a concrete plan with entry, stop-loss, and sizing;
- a risk committee challenges the plan;
- a portfolio manager issues a five-tier rating: **Buy / Overweight / Hold / Underweight / Sell**.

The project is built around a simple idea: a useful financial AI should be **inspectable, computable, and honest about time**. Every stage writes to a shared state and a markdown report, analysts can execute real Python in a sandbox, historical runs are point-in-time safe, and the whole process is visible in a browser dashboard.

---

## Highlights

- **Multi-agent decision pipeline** — analyst, research, trading, risk, and portfolio stages are separate graph nodes with explicit hand-offs.
- **Sandboxed computation** — analysts can run regressions, correlations, beta, custom indicators, or a DCF in an isolated Python subprocess instead of estimating numbers.
- **Point-in-time safety** — prices, news, social sentiment, macro data, memory, and sandboxed code are all clamped to the analysis date, so a historical run cannot see the future.
- **Two-store memory** — a decision log records what happened after a call; a research notebook captures reusable frameworks and cross-company insights immediately.
- **Portfolio-aware advice** — an optional portfolio context turns a generic rating into a concrete `buy / add / trim / exit / none` action.
- **Real-time web dashboard** — a FastAPI + SSE interface streams agent status, messages, tool calls, reports, debates, and the final decision.
- **Multi-provider LLM support** — one code path for OpenAI, Anthropic, Google, xAI, DeepSeek, Qwen, GLM, MiniMax, Kimi, Groq, Mistral, OpenRouter, NVIDIA NIM, Azure, Bedrock, Ollama, and any OpenAI-compatible endpoint.
- **Structured decisions** — the Research Manager, Trader, and Portfolio Manager return typed objects through Pydantic schemas, with a graceful free-text fallback.
- **Auditable artifacts** — every run produces per-section markdown, a consolidated report, and a full state JSON.

---

## Architecture

```mermaid
flowchart TD
    START([Ticker + analysis date]) --> IDENT[Resolve instrument identity<br/>name / sector / exchange]
    IDENT --> MEM[Recall memory<br/>decision lessons + research notes]

    subgraph DATA[Data layer · vendor routing]
        D1[(Market data<br/>prices / financials / news)]
        D2[(Macro data<br/>FRED)]
        D3[(Prediction markets<br/>Polymarket)]
        D4[(Social sentiment<br/>Reddit / StockTwits)]
    end

    subgraph A[1. Analyst team]
        A1[Technical analyst]
        A2[Sentiment analyst]
        A3[News analyst]
        A4[Fundamentals analyst]
        A1 --> A2 --> A3 --> A4
    end

    MEM --> A1
    DATA -. tool calls .-> A

    A4 --> B

    subgraph B[2. Research debate]
        BULL[Bull researcher] <-->|multiple rounds| BEAR[Bear researcher]
        BULL --> RM[Research manager<br/>deep model]
        BEAR --> RM
    end

    RM -->|investment plan| TRADER[3. Trader<br/>entry / stop / sizing]

    TRADER --> C

    subgraph C[4. Risk debate]
        AGG[Aggressive] <--> CON[Conservative]
        CON <--> NEU[Neutral]
        AGG --> PM[Portfolio manager<br/>deep model · final rating]
        CON --> PM
        NEU --> PM
    end

    PM --> DECISION([Final rating<br/>Buy / Overweight / Hold / Underweight / Sell])
    DECISION -.write to decision log.-> MEM

    classDef data fill:#e8f0fe,stroke:#4285f4,color:#1a1a1a;
    classDef team fill:#f4f4f4,stroke:#888,color:#1a1a1a;
    class D1,D2,D3,D4,MEM data;
```

### Pipeline at a glance

| Stage | Team | Responsibility | Output |
|---|---|---|---|
| 1 | Analyst team | Technical, sentiment, news, and fundamental research | Four analyst reports |
| 2 | Research team | Bull vs. bear debate; research manager adjudicates | Structured investment plan |
| 3 | Trading | Convert the plan into a transaction proposal | Buy / Hold / Sell, entry, stop-loss, sizing |
| 4 | Risk team | Aggressive, conservative, and neutral risk debate | Three risk perspectives |
| 5 | Portfolio management | Final decision | Five-tier rating + optional position action |

---

## Quick start

### Requirements

- Python 3.10+
- An API key for at least one LLM provider
- Optional: a FRED key for macro data, and an Alpha Vantage key for fallback market data

### Installation

```bash
git clone <your-repository-url>
cd financial-agent

python -m venv .venv
source .venv/bin/activate

pip install -e ".[web,dev]"
```

### Configure

```bash
cp .env.example .env
```

Add the key for the provider you plan to use:

```bash
OPENAI_API_KEY=...
# or
ANTHROPIC_API_KEY=...
# or
GOOGLE_API_KEY=...
```

Other supported keys include `XAI_API_KEY`, `DEEPSEEK_API_KEY`, `DASHSCOPE_API_KEY`, `ZHIPU_API_KEY`, `MINIMAX_API_KEY`, `OPENROUTER_API_KEY`, `MISTRAL_API_KEY`, `MOONSHOT_API_KEY`, `GROQ_API_KEY`, and `NVIDIA_API_KEY`.

For local models, use Ollama or any OpenAI-compatible server (vLLM, LM Studio, llama.cpp, or a custom relay) and set the endpoint in the app.

### Run the CLI

```bash
python -m cli.main
```

The interactive flow asks for:

1. ticker symbol
2. analysis date
3. output language
4. analyst team
5. research depth
6. LLM provider
7. quick and deep models
8. provider-specific thinking options
9. optional portfolio context

### Run the web dashboard

```bash
python -m web
```

Then open `http://127.0.0.1:8000`.

The dashboard provides:

- a setup form for ticker, date, analysts, models, language, depth, and portfolio;
- a live view of agent statuses, messages, tool calls, analyst reports, debates, statistics, and the final decision;
- run history with report reopening;
- markdown and zip download;
- dark and light themes;
- Chinese and English UI.

### Run with Docker

```bash
docker build -t financial-agent .
docker run --rm -it --env-file .env financial-agent
```

### Programmatic use

The engine is importable as a Python package. The smallest example is in `main.py`:

```bash
python main.py
```

---

## How it works

### 1. Instrument identity

Before any agent runs, the ticker is resolved to a deterministic identity: company name, sector, industry, and exchange. This prevents the model from pattern-matching a price chart to the wrong company and then cascading that mistake through every downstream report.

### 2. Memory recall

Two memory stores are read at the start of a run:

- the **decision log** returns prior decisions and their realized outcomes for the same ticker, plus recent cross-ticker lessons;
- the **research notebook** returns reusable frameworks and sector/tag-related insights.

On a historical run, both stores are filtered by an `as_of` cutoff, so the analysis only sees lessons and notes that were already known on the trade date.

### 3. Analyst team

Each analyst has a narrow mandate and a small tool set:

| Analyst | Focus | Tools |
|---|---|---|
| Technical | Trend, momentum, volatility, support/resistance | price data, indicators, verified snapshot, Python sandbox |
| Sentiment | News framing, StockTwits, Reddit | pre-fetched three-source sentiment block |
| News | Company news, global macro, insider activity, prediction markets | news, macro, insider, Polymarket tools |
| Fundamentals | Financial statements, ratios, valuation | fundamentals, balance sheet, cash flow, income statement, Python sandbox |

The sentiment analyst pre-fetches its data before the model call rather than asking the model to call social tools. This avoids the common failure mode where a model is asked to analyze social media but only has a news tool, and invents the social content.

### 4. Research debate

The bull and bear researchers receive all four analyst reports and the latest opposing argument. They debate for a configurable number of rounds, then the research manager (using the deep model) produces a structured investment plan: recommendation, rationale, and strategic actions.

The prompt explicitly allows `Hold` when the evidence is balanced, conflicting, or insufficient. It does not force a direction just to appear decisive.

### 5. Trader

The trader turns the research plan into a transaction proposal:

- action: Buy / Hold / Sell
- reasoning
- entry price (absolute price, not a percentage)
- stop-loss (absolute price)
- position sizing

The technical report is included as context so price levels are grounded in actual support, resistance, ATR, and volatility rather than invented.

### 6. Risk debate and portfolio manager

Three risk perspectives debate the proposal:

- **Aggressive** — emphasizes upside and opportunity cost;
- **Conservative** — emphasizes drawdown and capital preservation;
- **Neutral** — balances the two.

The portfolio manager then produces the final `PortfolioDecision`:

- five-tier rating;
- executive summary;
- investment thesis;
- optional price target and time horizon;
- optional `PositionAction` when a portfolio context is supplied.

### 7. Persistence and reporting

Each completed run is written to disk:

```text
reports/<ticker>_<timestamp>/
├── 1_analysts/
│   ├── market.md
│   ├── sentiment.md
│   ├── news.md
│   └── fundamentals.md
├── 2_research/
│   ├── bull.md
│   ├── bear.md
│   └── manager.md
├── 3_trading/
│   └── trader.md
├── 4_risk/
│   ├── aggressive.md
│   ├── conservative.md
│   └── neutral.md
├── 5_portfolio/
│   └── decision.md
└── complete_report.md
```

The full state is also saved as JSON, and the web app stores a `run.json` summary so previous runs can be reopened after a server restart.

---

## Design notes

### Point-in-time safety

Look-ahead bias is the most dangerous failure mode in financial backtesting. This project treats point-in-time correctness as a system invariant, not as a prompt instruction.

| Layer | Risk | Safeguard |
|---|---|---|
| Prices / indicators | Future bars leaking into a historical run | OHLCV and indicators are clamped to the analysis date |
| News | Articles published after the trade date | Shared UTC date-window filter; undated items are dropped in historical runs |
| Social sentiment | Today's Reddit / StockTwits posts leaking into the past | The same date-window filter is applied |
| Macro | Revised or future FRED values | Filtered by publication timing |
| Fundamentals | Live-only company profiles showing today's market cap and multiples | Withheld on historical dates; only statements are used |
| Memory | Lessons whose outcome was not known yet | Each resolved entry stores a `resolution_date`; `as_of` filtering excludes future lessons |
| Research notes | Notes written after the analysis date | Notes are dated and filtered by `as_of` |
| Sandbox | Model-written code fetching future data | Network imports are blocked; data is pre-fetched and injected as point-in-time frames |
| Dashboard | Sparkline showing future prices | The price series uses the same point-in-time loader |

### Sandboxed computation

Analysts can call an `execute_python` tool. The tool runs model-written code in an isolated subprocess and returns only a short summary.

The sandbox:

- starts a fresh child process with a minimal environment, so API keys never reach the code;
- blocks network and market-data imports such as `socket`, `ssl`, `requests`, `httpx`, `yfinance`, and `fredapi`;
- enforces a wall-clock timeout (default 15 seconds);
- applies a best-effort address-space cap (default 2048 MB);
- uses a temporary working directory;
- preloads point-in-time `df`, `benchmark_df`, and `financials` so the model does not need to fetch data itself.

This is a research-grade subprocess sandbox, not a hardened production container. `os` and `subprocess` are intentionally left importable because pandas and numpy need them, which means shelling out remains a residual risk. A Docker backend is the planned hardening path.

### Two kinds of memory

A single memory store cannot answer two different questions well:

1. **"Was my previous call right?"** — requires waiting for the market outcome.
2. **"What framework did I use, and what did I learn about this sector?"** — can be written immediately.

So the project uses two append-only markdown stores:

**Decision log**

- written as `pending` after a run;
- settled on the next run for the same ticker;
- stores raw return, alpha vs. benchmark, holding days, and a short reflection;
- recalled by same-ticker recency plus cross-ticker recency.

**Research notebook**

- written immediately after an analysis;
- stores reusable frameworks and durable insights;
- tagged by date, ticker, sector, and industry;
- recalled by same ticker first, then same sector/tag;
- filtered by `as_of` on historical runs.

Both stores use atomic writes and simple HTML-comment separators, so a crash cannot corrupt the file and no database is required.

### Structured output with fallback

The three decision-making agents use Pydantic schemas with provider-native structured output:

- JSON schema for OpenAI/xAI;
- response schema for Gemini;
- tool use for Anthropic.

If a provider does not support structured output, or a call fails, the agent falls back to free-text generation so the pipeline never blocks. The parsed object is rendered back to the same markdown shape used by the memory log, CLI, and reports.

The schemas also tolerate common LLM formatting problems such as `"N/A"`, `"None"`, `"15%"`, and `"$1,234.50"` in numeric fields.

### Why the web app runs one job at a time

The data layer keeps the current ticker, trade date, and benchmark in process-global state. Running two analyses concurrently in the same process would let them overwrite each other and break the sandbox's point-in-time data. The web app therefore serializes runs through a single worker queue. This is a correctness-first trade-off, not a performance claim.

---

## Configuration

Configuration lives in `default_config.py` and can be overridden through environment variables. A ready-to-edit template is in `.env.example`.

Key options include:

| Area | What you can change |
|---|---|
| LLM | provider, quick model, deep model, backend URL, temperature, retry budget, output token cap |
| Reasoning | OpenAI reasoning effort, Google thinking level, Anthropic effort |
| Research | number of analyst roles, debate rounds, risk discussion rounds |
| Output | report language |
| Data | vendor chain per category or per tool |
| Benchmark | explicit benchmark ticker or automatic suffix map |
| Sandbox | enable/disable, backend, timeout, memory cap |
| Memory | decision log path, research notebook path, rotation limits |
| Checkpoint | enable node-level resume with per-ticker SQLite storage |

---

## Supported providers

OpenAI, Google, Anthropic, xAI, DeepSeek, Qwen (international and China endpoints), GLM (Z.ai and BigModel), MiniMax (global and China), Kimi, Groq, Mistral, OpenRouter, NVIDIA NIM, Azure OpenAI, Amazon Bedrock, Ollama, and any OpenAI-compatible endpoint (vLLM, LM Studio, llama.cpp, custom relay).

---

## Supported markets

Any market covered by Yahoo Finance, using the exchange-suffixed ticker:

- US: `AAPL`, `SPY`
- Hong Kong: `0700.HK`
- Tokyo: `7203.T`
- London: `AZN.L`
- India: `RELIANCE.NS`, `.BO`
- Canada: `.TO`
- Australia: `.AX`
- China A-shares: `600519.SS`, `000001.SZ`
- Crypto: `BTC-USD`, `ETH-USD`

The alpha benchmark resolves automatically per market (for example, `^HSI` for Hong Kong and `^N225` for Tokyo), or you can set an explicit benchmark.

---

## Testing

```bash
pytest
```

The repository contains 68 test files and more than 600 test functions. The features added in this project have dedicated coverage for:

- sandbox execution and its safety boundary;
- research-notebook write/recall/rotation and point-in-time filtering;
- portfolio-context serialization and schema rendering;
- web API lifecycle, SSE replay, meta, and price series;
- message classification shared by the CLI and web app.

For the focused feature suite:

```bash
pytest tests/test_sandbox.py tests/test_research_notebook.py \
       tests/test_portfolio_context.py tests/test_web_api.py \
       tests/test_web_meta.py tests/test_web_price.py
```

---

## Reproducibility

The system is LLM-driven, so two runs of the same ticker and date can differ. This is expected for a research tool built on language models.

Sources of variation include:

- model sampling (reasoning models vary the most);
- live news and social data changing between runs;
- provider changes in tool-call and structured-output behavior.

What is deterministic:

- instrument identity is resolved before any agent runs;
- exact price and indicator claims are anchored to a verified market snapshot;
- the graph shape and report layout are fixed;
- checkpoints make interrupted runs resumable.

Treat the project as a research scaffold for studying multi-agent analysis, not as a strategy with a fixed, replicable return.

---

## Limitations

- **No backtest engine yet.** The project can analyze one trade date at a time. It cannot yet answer "would this process have made money over the past year?" The backtest engine, performance metrics, and before/after evaluation are the next stage.
- **No live trading.** The system produces ratings and recommendations only; it does not connect to a broker or execute orders.
- **Sandbox is not a production container.** It is a research-grade subprocess with import blocking, timeouts, and memory limits. A Docker backend is planned.
- **Data quality varies.** Free data sources can be missing, delayed, rate-limited, or inconsistent.
- **LLM output is non-deterministic.** The project documents this rather than hiding it.

These limitations are deliberate: the system is presented as a research prototype, not as a source of investment advice.

---

## Roadmap

- Build the backtest engine: replay historical dates, map ratings to positions, and report cumulative/annualized return, alpha vs. benchmark, Sharpe ratio, maximum drawdown, and win rate.
- Run before/after experiments for sandboxed computation and cross-session memory.
- Add a Docker/cloud sandbox backend with stronger isolation.
- Improve research-note retrieval beyond ticker/sector/tag matching.
- Add calibration and human evaluation for agent outputs.
- Extend coverage to more asset classes and markets.

---

## Project layout

```text
.
├── cli/          interactive terminal interface
├── web/          FastAPI + SSE dashboard
├── tests/        unit and integration tests
├── reports/      generated example reports
├── assets/       diagrams and screenshots
├── main.py       minimal programmatic example
└── pyproject.toml
```

The core engine is the installed Python package used by both the CLI and the web app. Both entry points run the same graph, so they produce identical reports.

---

## Contributing

Contributions are welcome: bug fixes, tests, documentation, and feature proposals. Please keep the following invariants intact:

- no future data in a historical run;
- no fabricated numbers when a tool can compute them;
- no silent failure when a data source is unavailable;
- no divergence between CLI and web analysis logic.

---

## License

Released under the Apache License 2.0. See [LICENSE](LICENSE) for the full text.

---

## Disclaimer

This software is for research and education only. It is not financial, investment, or trading advice. Markets involve risk; do your own research and consult a qualified professional before making investment decisions.
