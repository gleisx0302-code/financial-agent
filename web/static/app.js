/* TradingAgents Web — single-page app (no build step) */
(function () {
  "use strict";

  const app = document.getElementById("app");
  const t = (k) => window.i18n.t(k);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function md(text) {
    if (!text) return "";
    const html = marked.parse(String(text));
    return DOMPurify.sanitize(html);
  }

  const CRYPTO_SUFFIXES = ["-USD", "-USDT", "-USDC", "-BTC", "-ETH"];

  const SECTION_META = {
    market_report: { label: { zh: "市场分析", en: "Market" }, team: "Analyst Team", analyst: "market" },
    sentiment_report: { label: { zh: "舆情分析", en: "Sentiment" }, team: "Analyst Team", analyst: "social" },
    news_report: { label: { zh: "新闻分析", en: "News" }, team: "Analyst Team", analyst: "news" },
    fundamentals_report: { label: { zh: "基本面分析", en: "Fundamentals" }, team: "Analyst Team", analyst: "fundamentals" },
    investment_plan: { label: { zh: "研究团队", en: "Research" }, team: "Research Team" },
    trader_investment_plan: { label: { zh: "交易团队", en: "Trader" }, team: "Trading Team" },
    risk_debate: { label: { zh: "风险辩论", en: "Risk Debate" }, team: "Risk Management" },
    final_trade_decision: { label: { zh: "最终决策", en: "Final" }, team: "Portfolio Management" },
  };
  const SECTION_ORDER = ["market_report", "sentiment_report", "news_report", "fundamentals_report", "investment_plan", "trader_investment_plan", "risk_debate", "final_trade_decision"];
  const PHASES = ["analysts", "research", "trading", "risk", "portfolio"];
  const PHASE_KEYS = ["phaseAnalysts", "phaseResearch", "phaseTrading", "phaseRisk", "phasePortfolio"];

  let meta = null;
  let activeRunId = null;
  let es = null;
  let selectedAnalysts = ["market", "social", "news", "fundamentals"];
  let currentTab = null;
  let autoFollow = true;
  let feed = []; // {kind, content}
  let runStatus = null;

  const state = {
    sections: {},
    agents: [],
    stats: {},
    phase: null,
    final: null,
    ticker: "",
    date: "",
  };

  // ---------- toast ----------
  function toast(msg, isError) {
    const el = document.createElement("div");
    el.className = "toast" + (isError ? " error" : "");
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 4200);
  }

  // ---------- theme / lang ----------
  function applyTheme() {
    document.documentElement.setAttribute("data-theme", localStorage.getItem("ta_theme") || "dark");
  }
  function applyLang() {
    document.documentElement.lang = window.i18n.lang;
  }

  // ---------- shell ----------
  function topbar(showRunMeta) {
    let metaHtml = "";
    if (showRunMeta && state.ticker) {
      metaHtml = `
        <div class="run-meta">
          <b>${esc(state.ticker)}</b>
          <span>${esc(state.date || "")}</span>
        </div>`;
    }
    return `
      <header class="topbar">
        <div class="brand"><span class="logo">T</span><span>${t("appTitle")}</span></div>
        ${metaHtml}
        <div class="spacer"></div>
        <button class="icon-btn" id="btn-history">${t("history")}</button>
        <button class="icon-btn" id="btn-lang">${window.i18n.lang === "zh" ? "EN" : "中文"}</button>
        <button class="icon-btn" id="btn-theme">${t("theme")}</button>
        <button class="icon-btn primary" id="btn-new">${t("newAnalysis")}</button>
      </header>`;
  }

  function renderShell(view) {
    const isRun = view === "run";
    app.innerHTML = topbar(isRun) + `<div class="container" id="view"></div>`;
    document.getElementById("btn-theme").onclick = () => {
      const cur = localStorage.getItem("ta_theme") || "dark";
      localStorage.setItem("ta_theme", cur === "dark" ? "light" : "dark");
      applyTheme();
    };
    document.getElementById("btn-lang").onclick = () => {
      window.i18n.lang = window.i18n.lang === "zh" ? "en" : "zh";
      applyLang();
      if (isRun) renderRunView(); else renderSetupView();
    };
    document.getElementById("btn-history").onclick = openHistory;
    document.getElementById("btn-new").onclick = () => {
      stopEventStream();
      renderSetupView();
    };
  }

  // ---------- setup ----------
  function renderSetupView() {
    renderShell("setup");
    const view = document.getElementById("view");
    view.innerHTML = `
      <div class="setup-hero">
        <h1>${t("appSubtitle")}</h1>
        <p>${t("setup")}</p>
      </div>
      <div class="setup-grid">
        <div class="card">
          <h2><span class="step">01</span>${t("instrument")}</h2>
          <div class="field">
            <label>${t("instrumentHint")}</label>
            <input type="text" id="f-ticker" placeholder="NVDA" />
          </div>
          <div class="row cols-2">
            <div class="field">
              <label>${t("assetType")}</label>
              <div class="segmented" id="f-asset">
                <button data-v="stock" class="on">${t("stock")}</button>
                <button data-v="crypto">${t("crypto")}</button>
              </div>
            </div>
            <div class="field">
              <label>${t("date")}</label>
              <input type="text" id="f-date" />
            </div>
          </div>
          <div class="field">
            <label>${t("language_opt")}</label>
            <select id="f-lang">${(meta.languages || []).map((l) => `<option value="${esc(l)}" ${l === meta.defaults.output_language ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>
          </div>
        </div>

        <div class="card">
          <h2><span class="step">02</span>${t("team")}</h2>
          <p class="sub">${t("depth")}</p>
          <div class="segmented" id="f-depth">
            ${meta.depth_options.map((d, i) => `<button data-v="${d.value}" class="${i === 0 ? "on" : ""}">${t(["depthShallow", "depthMedium", "depthDeep"][i])}</button>`).join("")}
          </div>
          <p class="sub" style="margin-top:16px">${t("team")}</p>
          <div class="pills" id="f-analysts">
            ${meta.analysts.map((a) => `<label class="pill on"><input type="checkbox" value="${esc(a.key)}" checked />${esc(a.label)}</label>`).join("")}
          </div>
          <p class="muted" id="crypto-hint" style="display:none;margin-top:10px">${t("detectCryptoFundamentals")}</p>
        </div>

        <div class="card span-2">
          <h2><span class="step">03</span>${t("models")}</h2>
          <div class="row cols-2">
            <div class="field">
              <label>${t("provider")} <span class="badge" id="key-badge"></span></label>
              <select id="f-provider">${meta.providers.map((p) => `<option value="${esc(p.key)}">${esc(p.label)}</option>`).join("")}</select>
            </div>
            <div class="field">
              <label>${t("backendUrl")}</label>
              <input type="text" id="f-backend" placeholder="https://…" />
            </div>
          </div>
          <div class="row cols-2">
            <div class="field" id="quick-pick"></div>
            <div class="field" id="deep-pick"></div>
          </div>
          <div class="row cols-3" id="thinking-config" style="display:none"></div>
        </div>

        <div class="card span-2">
          <h2><span class="step">04</span>${t("portfolio")}</h2>
          <p class="sub">${t("portfolioHint")}</p>
          <div id="holdings"></div>
          <button class="icon-btn" id="add-holding" type="button">+ ${t("addHolding")}</button>
          <div class="row cols-3" style="margin-top:12px">
            <div class="field"><label>${t("cash")}</label><input type="text" id="f-cash" placeholder="50000" /></div>
            <div class="field"><label>${t("riskProfile")}</label><select id="f-risk"><option value="">—</option><option value="conservative">${t("conservative")}</option><option value="balanced">${t("balanced")}</option><option value="aggressive">${t("aggressive")}</option></select></div>
            <div class="field"><label>${t("horizon")}</label><input type="text" id="f-horizon" placeholder="1 year" /></div>
          </div>
        </div>

        <div class="card span-2">
          <h2><span class="step">05</span>${t("advanced")}</h2>
          <div class="row cols-2">
            <div class="field"><label>${t("checkpoint")}</label><div class="segmented" id="f-checkpoint"><button data-v="" class="on">Default</button><button data-v="1">On</button><button data-v="0">Off</button></div></div>
            <div class="field"></div>
          </div>
        </div>
      </div>
      <div class="start-wrap"><button class="icon-btn primary start-btn" id="btn-start">${t("start")}</button></div>`;

    // defaults
    const today = new Date().toISOString().slice(0, 10);
    document.getElementById("f-date").value = today;

    // asset type segmented
    document.querySelectorAll("#f-asset button").forEach((b) => {
      b.onclick = () => {
        document.querySelectorAll("#f-asset button").forEach((x) => x.classList.remove("on"));
        b.classList.add("on");
        onAssetChange();
      };
    });

    // ticker -> auto detect asset type
    document.getElementById("f-ticker").oninput = () => {
      const v = document.getElementById("f-ticker").value.toUpperCase();
      if (CRYPTO_SUFFIXES.some((s) => v.endsWith(s))) {
        document.querySelectorAll("#f-asset button").forEach((x) => x.classList.toggle("on", x.dataset.v === "crypto"));
      } else {
        document.querySelectorAll("#f-asset button").forEach((x) => x.classList.toggle("on", x.dataset.v === "stock"));
      }
      onAssetChange();
    };

    // depth segmented
    document.querySelectorAll("#f-depth button").forEach((b) => {
      b.onclick = () => {
        document.querySelectorAll("#f-depth button").forEach((x) => x.classList.remove("on"));
        b.classList.add("on");
      };
    });

    // checkpoint segmented
    document.querySelectorAll("#f-checkpoint button").forEach((b) => {
      b.onclick = () => {
        document.querySelectorAll("#f-checkpoint button").forEach((x) => x.classList.remove("on"));
        b.classList.add("on");
      };
    });

    // provider -> models + thinking + key badge + backend url
    const providerSelect = document.getElementById("f-provider");
    providerSelect.onchange = renderModelPickers;
    renderModelPickers();

    // portfolio rows
    document.getElementById("add-holding").onclick = () => addHoldingRow();
    addHoldingRow();

    // start
    document.getElementById("btn-start").onclick = startRun;

    onAssetChange();
  }

  function onAssetChange() {
    const isCrypto = document.querySelector("#f-asset button.on")?.dataset.v === "crypto";
    document.querySelectorAll("#f-analysts .pill").forEach((pill) => {
      const input = pill.querySelector("input");
      if (input.value === "fundamentals" && isCrypto) {
        pill.classList.remove("on");
        input.checked = false;
        pill.style.opacity = 0.4;
        pill.style.pointerEvents = "none";
      } else {
        pill.style.opacity = "";
        pill.style.pointerEvents = "";
      }
    });
    document.getElementById("crypto-hint").style.display = isCrypto ? "block" : "none";
  }

  function currentProvider() {
    return document.getElementById("f-provider").value;
  }

  function providerInfo(key) {
    return (meta.providers || []).find((p) => p.key === key) || {};
  }

  function renderModelPickers() {
    const key = currentProvider();
    const info = providerInfo(key);
    const badge = document.getElementById("key-badge");
    if (info.key_optional) {
      badge.className = "badge mute";
      badge.textContent = t("keyNotNeeded");
    } else if (info.key_present) {
      badge.className = "badge ok";
      badge.textContent = t("keyOk");
    } else {
      badge.className = "badge warn";
      badge.textContent = t("keyMissing");
    }

    const backend = document.getElementById("f-backend");
    if (!backend.value) backend.value = info.default_url || "";

    const mods = meta.models[key] || { quick: [], deep: [] };
    document.getElementById("quick-pick").innerHTML = modelPicker("quick", mods.quick || []);
    document.getElementById("deep-pick").innerHTML = modelPicker("deep", mods.deep || []);

    // thinking config
    const tc = document.getElementById("thinking-config");
    const tKey = key.toLowerCase();
    if (tKey === "google") {
      tc.style.display = "";
      tc.innerHTML = thinkSelect("google_thinking_level", t("googleThinking"), [["high", t("high")], ["minimal", t("minimal")]]);
    } else if (tKey === "openai") {
      tc.style.display = "";
      tc.innerHTML = thinkSelect("openai_reasoning_effort", t("openaiEffort"), [["medium", t("medium")], ["high", t("high")], ["low", t("low")]]);
    } else if (tKey === "anthropic") {
      tc.style.display = "";
      tc.innerHTML = thinkSelect("anthropic_effort", t("anthropicEffort"), [["high", t("high")], ["medium", t("medium")], ["low", t("low")]]);
    } else {
      tc.style.display = "none";
      tc.innerHTML = "";
    }
  }

  function modelPicker(mode, options) {
    const label = mode === "quick" ? t("quickModel") : t("deepModel");
    if (!options.length) {
      return `<div class="field"><label>${label}</label><input type="text" id="model-${mode}" placeholder="${t("customModelHint")}" /></div>`;
    }
    const hasCustom = options.some((o) => o.value === "custom");
    const selectId = `model-${mode}`;
    const customId = `model-${mode}-custom`;
    return `
      <div class="field">
        <label>${label}</label>
        <select id="${selectId}">
          ${options.map((o) => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join("")}
        </select>
        ${hasCustom ? `<input type="text" id="${customId}" placeholder="${t("customModelHint")}" style="display:none;margin-top:6px" />` : ""}
      </div>
      <script>
        (function(){
          var s = document.getElementById("${selectId}");
          ${hasCustom ? `var c = document.getElementById("${customId}"); s.onchange = function(){ c.style.display = s.value === "custom" ? "" : "none"; };` : ""}
        })();
      </script>`;
  }

  function addHoldingRow() {
    const wrap = document.getElementById("holdings");
    const row = document.createElement("div");
    row.className = "row cols-3";
    row.innerHTML = `
      <div class="field"><label>${t("holdingTicker")}</label><input type="text" class="h-ticker" placeholder="NVDA" /></div>
      <div class="field"><label>${t("shares")}</label><input type="number" class="h-shares" placeholder="100" /></div>
      <div class="field"><label>${t("costBasis")}</label><input type="text" class="h-cost" placeholder="450" /></div>`;
    wrap.appendChild(row);
  }

  function thinkSelect(id, label, options) {
    return `<div class="field"><label>${label}</label><select id="${id}"><option value="">—</option>${options.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join("")}</select></div>`;
  }

  function selectedAnalystKeys() {
    return Array.from(document.querySelectorAll("#f-analysts input:checked")).map((i) => i.value);
  }

  function collectPortfolio() {
    const positions = [];
    document.querySelectorAll("#holdings .row").forEach((row) => {
      const ticker = row.querySelector(".h-ticker").value.trim();
      if (!ticker) return;
      const shares = row.querySelector(".h-shares").value.trim();
      const cost = row.querySelector(".h-cost").value.trim();
      positions.push({ ticker, shares: shares ? parseInt(shares, 10) : null, cost_basis: cost || null });
    });
    const cash = document.getElementById("f-cash").value.trim();
    const risk = document.getElementById("f-risk").value;
    const horizon = document.getElementById("f-horizon").value.trim();
    if (!positions.length && !cash && !risk && !horizon) return null;
    return { positions, cash: cash || null, risk_profile: risk || null, horizon: horizon || null };
  }

  function segValue(containerId) {
    const el = document.querySelector(`#${containerId} button.on`);
    return el ? el.dataset.v : "";
  }

  function startRun() {
    const ticker = document.getElementById("f-ticker").value.trim();
    const date = document.getElementById("f-date").value.trim();
    if (!ticker || !date) {
      toast(t("required"), true);
      return;
    }
    const provider = currentProvider();
    const quickSel = document.getElementById("model-quick");
    const deepSel = document.getElementById("model-deep");
    const quickCustom = document.getElementById("model-quick-custom");
    const deepCustom = document.getElementById("model-deep-custom");
    const quickModel = quickSel ? (quickSel.value === "custom" && quickCustom ? quickCustom.value.trim() : quickSel.value) : (quickSel?.value || "");
    const deepModel = deepSel ? (deepSel.value === "custom" && deepCustom ? deepCustom.value.trim() : deepSel.value) : (deepSel?.value || "");

    const payload = {
      ticker,
      analysis_date: date,
      asset_type: segValue("f-asset") || null,
      analysts: selectedAnalystKeys(),
      research_depth: parseInt(segValue("f-depth") || "1", 10),
      llm_provider: provider,
      backend_url: document.getElementById("f-backend").value.trim() || null,
      quick_model: quickModel,
      deep_model: deepModel,
      output_language: document.getElementById("f-lang").value,
      portfolio: collectPortfolio(),
      checkpoint: segValue("f-checkpoint") === "" ? null : segValue("f-checkpoint") === "1",
      google_thinking_level: document.getElementById("google_thinking_level")?.value || null,
      openai_reasoning_effort: document.getElementById("openai_reasoning_effort")?.value || null,
      anthropic_effort: document.getElementById("anthropic_effort")?.value || null,
    };

    fetch("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    })
      .then((r) => r.json().then((j) => ({ ok: r.ok, j })))
      .then(({ ok, j }) => {
        if (!ok) throw new Error(j.detail || "bad request");
        activeRunId = j.run_id;
        resetRunState();
        state.ticker = ticker;
        state.date = date;
        selectedAnalysts = payload.analysts;
        runStatus = "queued";
        renderRunView();
        openEventStream();
      })
      .catch((e) => toast(String(e.message || e), true));
  }

  // ---------- run view ----------
  function resetRunState() {
    state.sections = {};
    state.agents = [];
    state.stats = {};
    state.phase = null;
    state.final = null;
    feed = [];
    currentTab = null;
    autoFollow = true;
  }

  function renderRunView() {
    renderShell("run");
    const view = document.getElementById("view");

    view.innerHTML = `
      <div class="stepper" id="stepper"></div>
      <div class="card stats-bar" id="stats-bar" style="margin-bottom:16px"></div>
      <div class="run-grid">
        <div class="card"><h2>${t("agents")}</h2><div class="agent-list" id="agent-list"></div></div>
        <div class="card">
          <div class="report-tabs" id="report-tabs"></div>
          <div class="markdown-body" id="report-body"><p class="muted">${t("waiting")}</p></div>
          <div id="final-card"></div>
        </div>
        <div class="card"><h2>${t("activity")}</h2><div class="feed" id="feed"></div></div>
      </div>`;

    if (runStatus === "queued") {
      document.getElementById("report-body").innerHTML = `<p class="muted">${t("statusQueued")}…</p>`;
    }

    renderStepper();
    renderStatsBar();
    renderAgentList();
    renderTabs();
    loadSparkline();
  }

  function renderStepper() {
    const el = document.getElementById("stepper");
    const idx = PHASES.indexOf(state.phase);
    let html = "";
    PHASES.forEach((p, i) => {
      const cls = i < idx ? "done" : i === idx ? "active" : "";
      if (i > 0) html += `<div class="step-line ${i <= idx ? "done" : ""}"></div>`;
      html += `<div class="step ${cls}"><span class="dot">${i < idx ? "✓" : i + 1}</span><span class="lbl">${t(PHASE_KEYS[i])}</span></div>`;
    });
    el.innerHTML = html;
  }

  function renderStatsBar() {
    const s = state.stats || {};
    const elapsed = s.elapsed_s != null ? s.elapsed_s + "s" : "—";
    const wall = s.wall_times || {};
    const wallStr = Object.entries(wall).map(([k, v]) => `${k}: ${Number(v).toFixed(1)}s`).join(" · ") || "—";
    document.getElementById("stats-bar").innerHTML = `
      <div class="stat">${t("statsLlm")}: <b>${s.llm_calls ?? 0}</b></div>
      <div class="stat">${t("statsTools")}: <b>${s.tool_calls ?? 0}</b></div>
      <div class="stat">${t("statsTokens")}: <b>${s.tokens_in ?? 0}↑ ${s.tokens_out ?? 0}↓</b></div>
      <div class="stat">${t("elapsed")}: <b>${esc(elapsed)}</b></div>
      <div class="stat" title="${esc(wallStr)}">${t("analystWall")}: <b>${esc(wallStr)}</b></div>`;
  }

  function renderAgentList() {
    const el = document.getElementById("agent-list");
    const teams = {};
    (state.agents || []).forEach((a) => {
      (teams[a.team] = teams[a.team] || []).push(a);
    });
    if (!Object.keys(teams).length) {
      el.innerHTML = `<div class="muted">${t("statusQueued")}…</div>`;
      return;
    }
    el.innerHTML = Object.entries(teams).map(([team, rows]) => `
      <div class="agent-team">${esc(team)}</div>
      ${rows.map((a) => `<div class="agent-row"><span class="status-dot ${esc(a.status)}"></span><span>${esc(a.name)}</span></div>`).join("")}
    `).join("");
  }

  function visibleSectionKeys() {
    return SECTION_ORDER.filter((key) => {
      const m = SECTION_META[key];
      if (m.analyst) return selectedAnalysts.includes(m.analyst);
      return true;
    });
  }

  function renderTabs() {
    const el = document.getElementById("report-tabs");
    const keys = visibleSectionKeys();
    el.innerHTML = keys.map((key) => {
      const filled = state.sections[key] ? "filled" : "";
      const on = currentTab === key || (!currentTab && state.sections[key]) ? "on" : "";
      return `<button class="report-tab ${on} ${filled}" data-key="${key}">${esc(SECTION_META[key].label[window.i18n.lang] || key)}</button>`;
    }).join("");
    el.querySelectorAll(".report-tab").forEach((btn) => {
      btn.onclick = () => {
        autoFollow = false;
        currentTab = btn.dataset.key;
        renderTabs();
        renderReportBody();
      };
    });
  }

  function renderReportBody() {
    const body = document.getElementById("report-body");
    let key = currentTab;
    if (!key || !state.sections[key]) {
      const firstFilled = visibleSectionKeys().find((k) => state.sections[k]);
      key = firstFilled || currentTab || visibleSectionKeys()[0];
    }
    currentTab = key;
    const content = state.sections[key];
    if (content) {
      const streaming = runStatus === "running" && key === visibleSectionKeys().filter((k) => state.sections[k]).pop();
      body.className = "markdown-body" + (streaming ? " streaming-caret" : "");
      body.innerHTML = md(content);
    } else {
      body.className = "markdown-body";
      body.innerHTML = `<p class="muted">${t("waiting")}</p>`;
    }
  }

  function renderFeed() {
    const el = document.getElementById("feed");
    const items = feed.slice(-120).reverse();
    el.innerHTML = items.map((it) => {
      const kind = it.kind;
      const tag = kind === "tool" ? t("tools") : kind;
      const body = kind === "tool" ? it.content : it.content;
      const bodyHtml = kind === "tool" || kind === "Data"
        ? `<div class="body">${esc(String(body).slice(0, 500))}</div>`
        : `<div class="body">${esc(String(body).slice(0, 400))}</div>`;
      return `<div class="feed-item kind-${esc(kind)}"><span class="tag ${kind === "tool" ? "tool" : ""}">${esc(tag)}</span>${bodyHtml}</div>`;
    }).join("") || `<div class="muted">${t("noMessages")}</div>`;
  }

  function renderFinalCard() {
    const el = document.getElementById("final-card");
    if (!state.final) {
      el.innerHTML = "";
      return;
    }
    const rating = state.final.rating || "review";
    const cls = rating.toLowerCase();
    el.innerHTML = `
      <div class="final-card">
        <div class="rating-badge ${esc(cls)}">${t("rating")}: ${esc(rating)}</div>
        <div class="markdown-body">${md(state.final.markdown)}</div>
        <div style="display:flex;gap:10px;margin-top:16px">
          <a class="icon-btn primary" href="/api/runs/${esc(activeRunId)}/report.zip">${t("downloadZip")}</a>
          <button class="icon-btn" onclick="window.open('/api/runs/${esc(activeRunId)}/report.md','_blank')" style="display:none"></button>
        </div>
      </div>`;
  }

  function loadSparkline() {
    if (!state.ticker || !state.date) return;
    fetch(`/api/price?ticker=${encodeURIComponent(state.ticker)}&date=${encodeURIComponent(state.date)}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!data || !data.close || data.close.length < 2) return;
        const card = document.querySelector(".run-grid .card:nth-child(2)");
        if (!card) return;
        let spark = document.getElementById("spark-wrap");
        if (!spark) {
          spark = document.createElement("div");
          spark.id = "spark-wrap";
          spark.style.marginBottom = "12px";
          card.prepend(spark);
        }
        spark.innerHTML = sparklineSvg(data);
      })
      .catch(() => {});
  }

  function sparklineSvg(data) {
    const w = 1000, h = 200, pad = 4;
    const closes = data.close;
    const min = Math.min(...closes), max = Math.max(...closes);
    const range = max - min || 1;
    const step = (w - pad * 2) / (closes.length - 1);
    const pts = closes.map((c, i) => [pad + i * step, h - pad - ((c - min) / range) * (h - pad * 2)]);
    const line = pts.map((p, i) => (i === 0 ? "M" : "L") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");
    const area = line + ` L${pts[pts.length - 1][0].toFixed(1)},${h} L${pts[0][0].toFixed(1)},${h} Z`;
    return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
      <defs><linearGradient id="sparkgrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="var(--accent-2)" stop-opacity="0.35"/><stop offset="100%" stop-color="var(--accent-2)" stop-opacity="0"/></linearGradient></defs>
      <path class="fill" d="${area}"/>
      <path class="line" d="${line}"/>
    </svg>`;
  }

  // ---------- SSE ----------
  function openEventStream() {
    stopEventStream();
    es = new EventSource(`/api/runs/${activeRunId}/events`);
    es.addEventListener("run_started", (e) => { const d = JSON.parse(e.data); state.ticker = d.ticker; state.date = d.date; selectedAnalysts = d.analysts || selectedAnalysts; renderTabs(); });
    es.addEventListener("phase", (e) => { state.phase = JSON.parse(e.data).phase; runStatus = "running"; renderStepper(); });
    es.addEventListener("agents", (e) => { state.agents = JSON.parse(e.data).agents; renderAgentList(); });
    es.addEventListener("stats", (e) => { state.stats = JSON.parse(e.data); renderStatsBar(); });
    es.addEventListener("section", (e) => {
      const d = JSON.parse(e.data);
      state.sections[d.key] = d.content;
      renderTabs();
      if (autoFollow) {
        currentTab = d.key;
        renderTabs();
        renderReportBody();
      } else {
        renderReportBody();
      }
    });
    es.addEventListener("message", (e) => { const d = JSON.parse(e.data); feed.push({ kind: d.kind, content: d.content }); renderFeed(); });
    es.addEventListener("tool_call", (e) => {
      const d = JSON.parse(e.data);
      const args = typeof d.args === "string" ? d.args : JSON.stringify(d.args || {});
      feed.push({ kind: "tool", content: `${d.name}(${args})` });
      renderFeed();
    });
    es.addEventListener("final", (e) => { state.final = JSON.parse(e.data); renderFinalCard(); });
    es.addEventListener("error", (e) => {
      try { const d = JSON.parse(e.data); if (d.message) feed.push({ kind: "error", content: d.message }); } catch (_) {}
      renderFeed();
    });
    es.addEventListener("done", (e) => {
      const d = JSON.parse(e.data);
      runStatus = d.status;
      stopEventStream();
      renderStepper();
      renderTabs();
      renderReportBody();
      renderStatsBar();
      if (d.status === "failed" || d.status === "cancelled") {
        const body = document.getElementById("report-body");
        if (state.final) { /* keep final */ } else if (d.status === "failed") {
          body.innerHTML = `<p class="muted">${t("statusFailed")}</p>`;
        }
      }
      fetch(`/api/runs/${activeRunId}`).then((r) => r.json()).then((snap) => {
        if (snap && snap.final) { state.final = snap.final; renderFinalCard(); }
        if (snap && snap.sections) { state.sections = { ...snap.sections, ...state.sections }; }
        renderTabs(); renderReportBody();
      }).catch(() => {});
    });
    es.onerror = () => { /* EventSource auto-reconnects; snapshot fallback below not needed */ };
  }

  function stopEventStream() {
    if (es) {
      es.close();
      es = null;
    }
  }

  // ---------- history ----------
  function openHistory() {
    fetch("/api/runs")
      .then((r) => r.json())
      .then(({ runs }) => {
        const modal = document.createElement("div");
        modal.className = "modal-backdrop";
        modal.innerHTML = `
          <div class="modal">
            <div class="modal-head"><h3>${t("historyTitle")}</h3><div class="spacer" style="flex:1"></div><button class="icon-btn" id="close-history">✕</button></div>
            <div class="modal-body">
              <div class="history-list">
                ${runs.length ? runs.map((r) => `
                  <div class="history-item">
                    <div class="tick">${esc(r.ticker)}</div>
                    <div class="info">${esc(r.date)} · ${esc(r.provider)} · ${esc(r.rating || "—")} · ${esc(r.status || "")}</div>
                    <div class="spacer" style="flex:1"></div>
                    <button class="icon-btn" data-id="${esc(r.run_id)}">${t("reopen")}</button>
                  </div>`).join("") : `<div class="muted">${t("historyEmpty")}</div>`}
              </div>
            </div>
          </div>`;
        document.body.appendChild(modal);
        modal.querySelector("#close-history").onclick = () => modal.remove();
        modal.addEventListener("click", (e) => { if (e.target === modal) modal.remove(); });
        modal.querySelectorAll("[data-id]").forEach((btn) => {
          btn.onclick = () => openReport(btn.dataset.id);
        });
      })
      .catch(() => toast("history failed", true));
  }

  function openReport(runId) {
    fetch(`/api/runs/${runId}/report`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => {
        if (!j || !j.markdown) { toast("report not found", true); return; }
        document.querySelectorAll(".modal-backdrop").forEach((m) => m.remove());
        const modal = document.createElement("div");
        modal.className = "modal-backdrop";
        modal.innerHTML = `
          <div class="modal">
            <div class="modal-head"><h3>${t("reportTitle")}</h3><div class="spacer" style="flex:1"></div><a class="icon-btn" href="/api/runs/${esc(runId)}/report.zip">${t("downloadZip")}</a><button class="icon-btn" id="close-report">✕</button></div>
            <div class="modal-body"><div class="markdown-body">${md(j.markdown)}</div></div>
          </div>`;
        document.body.appendChild(modal);
        modal.querySelector("#close-report").onclick = () => modal.remove();
        modal.addEventListener("click", (e) => { if (e.target === modal) modal.remove(); });
      })
      .catch(() => toast("report failed", true));
  }

  // ---------- boot ----------
  async function init() {
    applyTheme();
    applyLang();
    try {
      meta = await (await fetch("/api/meta")).json();
    } catch (e) {
      app.innerHTML = `<div class="container"><div class="card">Failed to load /api/meta — is the server running?</div></div>`;
      return;
    }
    renderSetupView();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
