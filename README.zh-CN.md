# Financial Agent

**面向金融研究与交易决策的多智能体系统。**

[English](README.md) | 简体中文

> 这是一个研究原型，不构成金融、投资或交易建议。系统不会发送真实订单。

---

## 项目简介

Financial Agent 把一次投资问题拆解成一套结构化的研究流程。它不会让单个模型直接预测涨跌，而是运行一家小型"交易公司"：

- 四位分析师从不同角度研究标的；
- 多头与空头就证据展开辩论；
- 交易员把观点落成包含入场价、止损和仓位的具体方案；
- 风控团队对方案进行三方质询；
- 组合经理给出五档评级：**Buy / Overweight / Hold / Underweight / Sell**。

项目围绕一个简单的理念构建：有用的金融 AI 应该**可检查、可计算、对时间诚实**。每个阶段都会写入共享状态和 markdown 报告；分析师可以在沙箱里执行真实 Python；历史运行严格时点安全；整个流程可以在浏览器仪表盘中实时观察。

---

## 核心特性

- **多智能体决策流水线** — 分析师、研究、交易、风控、组合管理是彼此独立的图节点，交接关系明确。
- **沙箱计算** — 分析师可以运行回归、相关性、beta、自定义指标或 DCF，而不是凭语言估算数字。
- **时点安全** — 价格、新闻、社交情绪、宏观数据、记忆和沙箱代码都被裁剪到分析日期，历史运行看不到未来。
- **双存储记忆** — 决策日志记录一次判断之后真实发生了什么；研究笔记本则立即保存可复用框架和跨公司洞察。
- **组合感知建议** — 可选的用户持仓上下文，把通用评级转成具体的 `buy / add / trim / exit / none` 动作。
- **实时 Web 仪表盘** — FastAPI + SSE 实时推送 agent 状态、消息、工具调用、报告、辩论和最终决策。
- **多 LLM provider** — 同一套代码支持 OpenAI、Anthropic、Google、xAI、DeepSeek、Qwen、GLM、MiniMax、Kimi、Groq、Mistral、OpenRouter、NVIDIA NIM、Azure、Bedrock、Ollama，以及任意 OpenAI 兼容端点。
- **结构化决策** — 研究主管、交易员、组合经理通过 Pydantic schema 返回结构化对象，并在失败时优雅回退到自由文本。
- **可审计产物** — 每次运行都会生成分章节 markdown、合并报告和完整 state JSON。

---

## 系统架构

```mermaid
flowchart TD
    START([Ticker + 分析日期]) --> IDENT[解析标的身份<br/>公司名 / 行业 / 交易所]
    IDENT --> MEM[召回记忆<br/>决策复盘 + 研究笔记]

    subgraph DATA[数据层 · 供应商路由]
        D1[(行情数据<br/>价格 / 财报 / 新闻)]
        D2[(宏观数据<br/>FRED)]
        D3[(预测市场<br/>Polymarket)]
        D4[(社交情绪<br/>Reddit / StockTwits)]
    end

    subgraph A[1. 分析师团队]
        A1[技术面分析师]
        A2[情绪面分析师]
        A3[新闻面分析师]
        A4[基本面分析师]
        A1 --> A2 --> A3 --> A4
    end

    MEM --> A1
    DATA -. 工具调用 .-> A

    A4 --> B

    subgraph B[2. 研究员辩论]
        BULL[多头研究员] <-->|多轮| BEAR[空头研究员]
        BULL --> RM[研究主管<br/>深度模型]
        BEAR --> RM
    end

    RM -->|投资计划| TRADER[3. 交易员<br/>入场价 / 止损 / 仓位]

    TRADER --> C

    subgraph C[4. 风控辩论]
        AGG[激进派] <--> CON[保守派]
        CON <--> NEU[中立派]
        AGG --> PM[组合经理<br/>深度模型 · 最终评级]
        CON --> PM
        NEU --> PM
    end

    PM --> DECISION([最终评级<br/>Buy / Overweight / Hold / Underweight / Sell])
    DECISION -.写入决策日志.-> MEM

    classDef data fill:#e8f0fe,stroke:#4285f4,color:#1a1a1a;
    classDef team fill:#f4f4f4,stroke:#888,color:#1a1a1a;
    class D1,D2,D3,D4,MEM data;
```

### 流水线一览

| 阶段 | 团队 | 职责 | 输出 |
|---|---|---|---|
| 1 | 分析师团队 | 技术面、情绪面、新闻面、基本面研究 | 四份分析师报告 |
| 2 | 研究团队 | 多空辩论，研究主管裁决 | 结构化投资计划 |
| 3 | 交易 | 把计划转成交易提案 | Buy / Hold / Sell、入场价、止损、仓位 |
| 4 | 风控团队 | 激进、保守、中立三方辩论 | 三种风险视角 |
| 5 | 组合管理 | 最终决策 | 五档评级 + 可选个性化动作 |

---

## 快速开始

### 环境要求

- Python 3.10+
- 至少一个 LLM provider 的 API key
- 可选：FRED key（宏观数据）、Alpha Vantage key（备用行情数据）

### 安装

```bash
git clone <your-repository-url>
cd financial-agent

python -m venv .venv
source .venv/bin/activate

pip install -e ".[web,dev]"
```

### 配置

```bash
cp .env.example .env
```

填入你使用的 provider key：

```bash
OPENAI_API_KEY=...
# 或
ANTHROPIC_API_KEY=...
# 或
GOOGLE_API_KEY=...
```

其他支持的 key 包括 `XAI_API_KEY`、`DEEPSEEK_API_KEY`、`DASHSCOPE_API_KEY`、`ZHIPU_API_KEY`、`MINIMAX_API_KEY`、`OPENROUTER_API_KEY`、`MISTRAL_API_KEY`、`MOONSHOT_API_KEY`、`GROQ_API_KEY`、`NVIDIA_API_KEY`。

使用本地模型时，可以选择 Ollama，或任意 OpenAI 兼容服务器（vLLM、LM Studio、llama.cpp、自定义 relay），并在应用中设置端点。

### 运行 CLI

```bash
python -m cli.main
```

交互流程会依次询问：

1. 股票代码
2. 分析日期
3. 输出语言
4. 分析师团队
5. 研究深度
6. LLM provider
7. 快模型与深模型
8. provider 专属的 thinking 选项
9. 可选的用户持仓上下文

### 运行 Web 仪表盘

```bash
python -m web
```

然后打开 `http://127.0.0.1:8000`。

仪表盘提供：

- 设置表单：ticker、日期、分析师、模型、语言、研究深度、持仓；
- 实时视图：agent 状态、消息、工具调用、分析师报告、辩论、统计和最终决策；
- 历史运行记录与报告重新打开；
- markdown 和 zip 下载；
- 明暗主题；
- 中英文界面。

### 使用 Docker

```bash
docker build -t financial-agent .
docker run --rm -it --env-file .env financial-agent
```

### 作为 Python 包使用

核心引擎可以作为 Python 包导入。最小示例见 `main.py`：

```bash
python main.py
```

---

## 运行机制

### 1. 解析标的身份

在任何 agent 运行之前，系统先把 ticker 解析成确定的身份信息：公司名、行业、板块和交易所。这样可以避免模型根据价格走势"猜"成另一家公司，并把错误一路带到后续所有报告。

### 2. 召回记忆

一次运行开始时读取两类记忆：

- **决策日志**：返回同一 ticker 过去的决策和真实结果，以及最近的跨股票教训；
- **研究笔记本**：返回可复用框架，以及同行业 / 同标签的相关洞察。

历史运行时，两类记忆都按 `as_of` 截止日期过滤，只保留分析日当天已经可知的内容。

### 3. 分析师团队

每位分析师职责单一，工具集也很小：

| 分析师 | 关注点 | 工具 |
|---|---|---|
| 技术面 | 趋势、动量、波动、支撑阻力 | 行情、技术指标、核验快照、Python 沙箱 |
| 情绪面 | 新闻框架、StockTwits、Reddit | 预取的三源情绪数据块 |
| 新闻面 | 公司新闻、全球宏观、内部人交易、预测市场 | 新闻、宏观、内部人、Polymarket 工具 |
| 基本面 | 财务报表、比率、估值 | 财报、资产负债表、现金流、利润表、Python 沙箱 |

情绪分析采用"先预取数据，再让模型分析"的方式，而不是让模型调用社交工具。这样可以从结构上避免一种常见失败：模型被要求分析社交媒体，但手里只有新闻工具，于是编造社交内容。

### 4. 研究员辩论

多头和空头研究员会拿到四份分析师报告以及对方最新的论点，进行可配置轮数的辩论。之后研究主管（使用深度模型）输出结构化投资计划：评级建议、理由和策略动作。

提示词明确允许在证据平衡、冲突或不足时选择 `Hold`，不强迫模型为了"显得果断"而给方向。

### 5. 交易员

交易员把研究计划转成交易提案：

- 动作：Buy / Hold / Sell
- 理由
- 入场价（绝对价格，不是百分比）
- 止损价（绝对价格）
- 仓位建议

技术面报告会作为上下文传入，让入场价和止损锚定在真实的支撑位、阻力位、ATR 和波动率上，而不是凭空编造。

### 6. 风控辩论与组合经理

三种风险视角对提案展开辩论：

- **激进派**：强调上行空间和机会成本；
- **保守派**：强调回撤和本金保护；
- **中立派**：在两者之间平衡。

随后组合经理输出最终 `PortfolioDecision`：

- 五档评级；
- 执行摘要；
- 投资逻辑；
- 可选目标价和持有期限；
- 当用户提供持仓上下文时，可选 `PositionAction`。

### 7. 持久化与报告

每次完成的运行都会落盘：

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

完整 state 还会保存为 JSON；Web 应用会额外保存 `run.json` 摘要，因此服务器重启后仍能重新打开历史运行。

---

## 设计说明

### 时点安全

未来函数（look-ahead bias）是金融回测中最危险的错误。这个项目把时点安全当作系统不变量，而不是提示词里的一句叮嘱。

| 层 | 风险 | 保护机制 |
|---|---|---|
| 价格 / 指标 | 历史运行读到分析日之后的 K 线 | OHLCV 和技术指标按分析日期截断 |
| 新闻 | 抓到交易日之后发布的文章 | 统一的 UTC 时间窗过滤；历史运行丢弃无日期条目 |
| 社交情绪 | 今天的 Reddit / StockTwits 帖子泄漏到过去 | 使用同一套时间窗过滤 |
| 宏观 | FRED 后续修订值或未来值 | 按发布时点过滤 |
| 基本面 | 只有"今天"的公司 profile（市值、估值倍数） | 历史日期直接不提供，只使用财务报表 |
| 记忆 | 读到结果尚未揭晓的复盘 | 每条 resolved 记录保存 `resolution_date`，`as_of` 过滤未来教训 |
| 研究笔记 | 读到分析日之后写下的笔记 | 笔记带日期，按 `as_of` 过滤 |
| 沙箱 | 模型代码联网抓未来数据 | 阻断网络导入；数据由工具预取并以时点安全的 DataFrame 注入 |
| 仪表盘 | sparkline 展示未来价格 | 价格序列走同一个时点安全加载器 |

### 沙箱计算

分析师可以调用 `execute_python` 工具。该工具在隔离子进程中运行模型写的代码，只返回一段短摘要。

沙箱会：

- 启动全新的子进程，使用最小环境变量，API key 不会进入代码；
- 阻断 `socket`、`ssl`、`requests`、`httpx`、`yfinance`、`fredapi` 等网络和市场数据导入；
- 设置墙钟超时（默认 15 秒）；
- 施加 best-effort 的内存上限（默认 2048 MB）；
- 使用临时工作目录；
- 预加载时点安全的 `df`、`benchmark_df` 和 `financials`，模型不需要自己取数。

这是研究级子进程沙箱，不是生产级容器隔离。`os` 和 `subprocess` 因为 pandas / numpy 依赖而保持可导入，因此理论上仍可 shell out。Docker 后端是计划中的加固方向。

### 两类记忆

单一记忆存储无法同时回答两个不同的问题：

1. **"我上次的判断对不对？"** —— 必须等市场结果出来才能回答。
2. **"我用了什么框架？对这家公司 / 行业学到了什么？"** —— 分析结束就可以写。

因此项目使用两个追加式 markdown 存储：

**决策日志**

- 一次运行结束后写入 `pending`；
- 下次分析同一 ticker 时结算；
- 保存 raw return、相对 benchmark 的 alpha、持有天数和一段简短复盘；
- 召回时优先同 ticker 最近记录，再补充跨 ticker 最近教训。

**研究笔记本**

- 分析结束后立即写入；
- 保存可复用框架和持久洞察；
- 标签包括日期、ticker、sector、industry；
- 召回时同 ticker 优先，然后同 sector / tag；
- 历史运行按 `as_of` 过滤。

两个存储都使用原子写和简单的 HTML 注释分隔符，崩溃不会损坏文件，也不需要数据库。

### 结构化输出与回退

三个决策 agent 使用 Pydantic schema 和 provider 原生结构化输出：

- OpenAI / xAI 使用 JSON schema；
- Gemini 使用 response schema；
- Anthropic 使用 tool use。

如果 provider 不支持结构化输出，或调用失败，agent 会回退到自由文本，保证流水线不被阻塞。解析后的对象会渲染回原有 markdown 形状，供记忆日志、CLI 和报告继续使用。

schema 还能容忍常见的 LLM 格式问题，例如数字字段里的 `"N/A"`、`"None"`、`"15%"`、`"$1,234.50"`。

### 为什么 Web 应用一次只跑一个任务

数据层把当前 ticker、交易日期和 benchmark 保存在进程级全局状态中。如果在同一进程里并发运行两个分析，它们会互相覆盖，破坏沙箱的时点安全。因此 Web 应用通过单 worker 队列串行执行。这是正确性优先的取舍，不是性能承诺。

---

## 配置

配置集中在 `default_config.py`，也可以通过环境变量覆盖。可编辑模板见 `.env.example`。

主要配置项包括：

| 类别 | 可配置内容 |
|---|---|
| LLM | provider、快模型、深模型、backend URL、temperature、重试预算、输出 token 上限 |
| 推理 | OpenAI reasoning effort、Google thinking level、Anthropic effort |
| 研究 | 分析师角色数量、辩论轮数、风控讨论轮数 |
| 输出 | 报告语言 |
| 数据 | 按类别或按工具配置供应商链 |
| 基准 | 显式 benchmark ticker，或按交易所后缀自动匹配 |
| 沙箱 | 开关、后端、超时、内存上限 |
| 记忆 | 决策日志路径、研究笔记本路径、轮转上限 |
| Checkpoint | 开启节点级断点续跑，按 ticker 保存 SQLite |

---

## 支持的 LLM provider

OpenAI、Google、Anthropic、xAI、DeepSeek、Qwen（国际站与中国站）、GLM（Z.ai 与 BigModel）、MiniMax（全球与中国）、Kimi、Groq、Mistral、OpenRouter、NVIDIA NIM、Azure OpenAI、Amazon Bedrock、Ollama，以及任意 OpenAI 兼容端点（vLLM、LM Studio、llama.cpp、自定义 relay）。

---

## 支持的市场

支持 Yahoo Finance 覆盖的市场，使用带交易所后缀的 ticker：

- 美国：`AAPL`、`SPY`
- 香港：`0700.HK`
- 东京：`7203.T`
- 伦敦：`AZN.L`
- 印度：`RELIANCE.NS`、`.BO`
- 加拿大：`.TO`
- 澳大利亚：`.AX`
- 中国 A 股：`600519.SS`、`000001.SZ`
- 加密资产：`BTC-USD`、`ETH-USD`

Alpha benchmark 会按市场自动解析（例如香港用 `^HSI`，东京用 `^N225`），也可以显式指定。

---

## 测试

```bash
pytest
```

仓库包含 68 个测试文件、600 多个测试函数。本项目新增功能有专门的测试覆盖：

- 沙箱执行及其安全边界；
- 研究笔记本的写入、召回、轮转和时点过滤；
- 组合上下文的序列化与 schema 渲染；
- Web API 生命周期、SSE 重放、meta 和价格序列；
- CLI 与 Web 共享的消息分类。

只跑新增功能相关测试：

```bash
pytest tests/test_sandbox.py tests/test_research_notebook.py \
       tests/test_portfolio_context.py tests/test_web_api.py \
       tests/test_web_meta.py tests/test_web_price.py
```

---

## 可复现性

系统由 LLM 驱动，因此同一 ticker、同一日期的两次运行可能不同。对于基于语言模型的研究工具，这是预期行为。

变化来源包括：

- 模型采样（reasoning model 差异最大）；
- 两次运行之间实时新闻和社交数据发生变化；
- provider 对工具调用和结构化输出的行为变化。

确定性的部分包括：

- 标的身份在任何 agent 运行前解析；
- 精确价格和指标声明锚定到核验过的市场快照；
- 图结构和报告布局固定；
- checkpoint 支持中断后继续运行。

请把这个项目当作研究多智能体分析的研究脚手架，而不是一个具有固定、可复现收益的策略。

---

## 局限

- **尚无回测引擎。** 当前一次只能分析一个交易日，还无法回答"这套流程过去一年能不能赚钱"。回测引擎、绩效指标和 before/after 评估是下一阶段。
- **没有实盘交易。** 系统只输出评级和建议，不连接券商，不发送订单。
- **沙箱不是生产级容器。** 它是研究级子进程，具备导入阻断、超时和内存限制。Docker 后端仍在计划中。
- **数据质量不稳定。** 免费数据源可能缺数据、延迟、限流或格式变化。
- **LLM 输出非确定。** 项目选择明确说明，而不是掩盖。

这些局限是刻意的：项目定位是研究原型，不是投资建议来源。

---

## 路线图

- 构建回测引擎：回放历史日期，把评级映射为仓位，计算累计 / 年化收益、相对 benchmark 的 alpha、Sharpe、最大回撤和胜率。
- 对沙箱计算和跨会话记忆做 before/after 实验。
- 增加 Docker / 云沙箱后端，强化隔离。
- 改进研究笔记检索，超越 ticker / sector / tag 匹配。
- 为 agent 输出增加校准和人工评估。
- 扩展到更多资产类别和市场。

---

## 项目结构

```text
.
├── cli/          交互式终端界面
├── web/          FastAPI + SSE 仪表盘
├── tests/        单元与集成测试
├── reports/      生成的示例报告
├── assets/       图表与截图
├── main.py       最小程序化示例
└── pyproject.toml
```

核心引擎是一个已安装的 Python 包，CLI 和 Web 都调用它。两个入口运行同一个图，因此生成一致的报告。

---

## 参与贡献

欢迎贡献：bug 修复、测试、文档和功能建议。请保持以下不变量：

- 历史运行不能使用未来数据；
- 工具能算的数字，不允许编造；
- 数据源不可用不能静默失败；
- CLI 与 Web 的分析逻辑不能分叉。

---

## 许可证

本项目采用 Apache License 2.0。完整文本见 [LICENSE](LICENSE)。

---

## 免责声明

本软件仅用于研究与教育，不构成金融、投资或交易建议。市场有风险；请自行研究，并在做出投资决策前咨询合格专业人士。
