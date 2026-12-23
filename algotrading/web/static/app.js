"use strict";
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, c => ({
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;"
} [c]));
const state = {
  hosted: false,
  storageKey: "",
  view: "overview",
  catalog: [],
  coverage: [],
  runs: [],
  selectedRuns: new Set(),
  report: null,
  selectedPortfolio: "",
  holdings: [],
  trades: [],
  bars: [],
  tables: {},
  charts: new Map(),
  marketMetric: "price",
  backtestJob: null,
  syncJob: null,
  loadedPortfolio: 0,
  chartRequest: 0,
  reportRequest: 0,
  overviewRequest: 0
};
const seriesColor = (i, resolve = false) => {
  const shade = name => resolve ? color(name) : "var(--" + name + ")";
  const palette = [shade("accent"), "#be8540", "#9080c9", "#499baf",
    "#b68bce", "#e09368", "#73b0aa", "#9594d0", "#adad71", "#c578a1", "#8da6a9", "#bb936b"];
  return palette[i % palette.length];
};
const METRICS = {
  price: "Adjusted price",
  return: "Return",
  close: "Close",
  open: "Open",
  high: "High",
  low: "Low",
  volume: "Volume",
  rsi: "RSI (14)"
};
const names = {
  overview: "Overview",
  market: "Market",
  backtest: "Strategy Lab",
  portfolio: "Portfolios",
  runs: "Run Library"
};
const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumFractionDigits: 2
});
const compactUsd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumFractionDigits: 1
});
const money = v => v == null ? "-" : usd.format(Number(v));
const compactMoney = v => compactUsd.format(Number(v));
const pct = v => v == null || !Number.isFinite(Number(v)) ? "-" : (Number(v) > 0 ? "+" : "") + (Number(v) * 100).toFixed(2) + "%";
const fixed = v => v == null ? "-" : Number(v).toFixed(2);
const sign = v => v == null || !Number.isFinite(Number(v)) || Number(v) === 0 ? "" : Number(v) > 0 ? "positive" : "negative";
const icon = name => '<i data-lucide="' + name + '"></i>';
const today = () => new Date().toLocaleDateString("en-CA");
const dateAgo = years => {
  const d = new Date();
  d.setFullYear(d.getFullYear() - years);
  return d.toLocaleDateString("en-CA");
};
const parseSymbols = v => [...new Set(String(v || "").toUpperCase().split(/[\s,]+/).filter(Boolean))];
const color = name => getComputedStyle(document.documentElement).getPropertyValue("--" + name).trim();
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function decorate() {
  if (window.lucide) window.lucide.createIcons();
  $$("button:not([title]),option:not([title])").forEach(el => {
    el.title = el.getAttribute("aria-label") || el.textContent.trim();
  });
}

function toast(message) {
  $("#toast").textContent = message;
  $("#toast").classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => $("#toast").classList.remove("show"), 5500);
}
async function api(path, options = {}) {
  const controller = new AbortController(),
    timer = setTimeout(() => controller.abort(), 30000);
  try {
    const response = await fetch(path, {
      ...options,
      credentials: "same-origin",
      redirect: "manual",
      headers: {
        "Content-Type": "application/json",
        "X-Requested-With": "AlgorithmicTrading",
        ...options.headers
      },
      signal: controller.signal
    });
    if (response.type === "opaqueredirect" || response.status === 401) {
      lockSession();
      throw new Error("Session ended. Sign in again.");
    }
    const body = await response.json();
    if (response.status === 403 && body.error?.startsWith("Account")) lockSession();
    if (!response.ok || body.error) throw new Error(body.error || response.statusText);
    return body;
  } catch (error) {
    if (error.name === "AbortError") throw new Error("No server response within 30 seconds. Background work may still be running.");
    throw error;
  } finally {
    clearTimeout(timer);
  }
}
const post = (path, body = {}) => api(path, {
  method: "POST",
  body: JSON.stringify(body)
});
const storageKey = key => state.storageKey ? key + ":" + state.storageKey : key;
function clearHostedSession() {
  ["backtestJob", "syncJob"].forEach(key => sessionStorage.removeItem(storageKey(key)));
}
function lockSession() {
  clearHostedSession();
  const dialog = $("#session-dialog");
  if (!dialog.open) dialog.showModal();
}

function on(selector, event, callback) {
  $(selector).addEventListener(event, async e => {
    try {
      await callback(e);
    } catch (error) {
      toast(error.message);
    }
  });
}

function formData(form) {
  return Object.fromEntries(new FormData(form));
}
async function withBusy(button, operation) {
  button.disabled = true;
  try {
    return await operation();
  } finally {
    button.disabled = false;
  }
}

function setMetric(selector, value, format = pct, tint = true) {
  const el = $(selector);
  el.textContent = format(value);
  el.classList.toggle("positive", tint && sign(value) === "positive");
  el.classList.toggle("negative", tint && sign(value) === "negative");
}

function metric(label, value, format = pct, tint = false) {
  return '<div><span>' + esc(label) + '</span><strong class="' + (tint ? sign(value) : "") + '">' + esc(format(value)) + '</strong></div>';
}
async function confirmDelete(message) {
  const dialog = $("#confirm-dialog");
  $("#confirm-message").textContent = message;
  return new Promise(resolve => {
    $("#confirm-yes").onclick = () => {
      dialog.close();
      resolve(true);
    };
    $("#confirm-no").onclick = () => {
      dialog.close();
      resolve(false);
    };
    dialog.oncancel = () => resolve(false);
    dialog.showModal();
  });
}

function navigate(view, refresh = true) {
  const events = view === "events";
  if (events) view = "backtest";
  if (!Object.hasOwn(names, view)) view = "overview";
  state.view = view;
  $$(".view").forEach(el => el.classList.toggle("active", el.id === "view-" + view));
  $$(".nav-tab").forEach(el => {
    el.classList.toggle("active", el.dataset.view === view);
    el.setAttribute("aria-current", el.dataset.view === view ? "page" : "false");
  });
  $("#view-title").textContent = names[view];
  $("#new-test").hidden = view !== "overview";
  $("#view-subtitle").textContent = {
    overview: "Market data and your latest backtest results.",
    market: "Plot price history, manage symbols and download missing data.",
    backtest: "Choose a strategy, check data coverage and simulate a run.",
    portfolio: "Create a simulated account, place trades and inspect holdings.",
    runs: "Open a report or select two to four runs to compare."
  }[view];
  history.replaceState(null, "", "#" + view);
  $("#chart-tooltip-layer").hidden = true;
  if (view === "backtest") eventPanel(events);
  else if (refresh) refreshCurrent().catch(e => toast(e.message));
  requestAnimationFrame(redrawCharts);
}
async function refreshCurrent() {
  if (state.view === "overview") await loadOverview();
  if (state.view === "market") {
    await loadUniverse();
    if (!state.bars.length) {
      const d = formData($("#bars-form"));
      await loadBars(d.symbol, d.from, d.to, d.metric);
    }
  }
  if (state.view === "backtest" && !$("#event-panel").hidden) await compareEvents();
  if (state.view === "portfolio") await loadPortfolios();
  if (state.view === "runs") await loadRuns();
  decorate();
}

function adaptivePageSize(count) {
  return count > 10 && count < 15 ? count : 10;
}

function visiblePages(page, total) {
  const values = [...new Set([1, page - 1, page, page + 1, total])].filter(p => p > 0 && p <= total).sort((a, b) => a - b);
  return values.flatMap((p, i) => i && p - values[i - 1] > 1 ? ["...", p] : [p]);
}

function table(key, rows, render, sort = null) {
  const target = $("#" + key + "-table"),
    pager = $("#" + key + "-pager");
  if (!state.tables[key]) state.tables[key] = {
    page: 1,
    size: adaptivePageSize(rows.length),
    sort
  };
  const settings = state.tables[key];
  let sorted = rows.slice();
  if (settings.sort) {
    const {
      key: column,
      direction
    } = settings.sort;
    sorted.sort((a, b) => {
      const av = a[column],
        bv = b[column],
        delta = typeof av === "number" && typeof bv === "number" ? av - bv : String(av ?? "").localeCompare(String(bv ?? ""));
      return direction === "asc" ? delta : -delta;
    });
  }
  const pages = Math.max(1, Math.ceil(sorted.length / settings.size));
  settings.page = Math.max(1, Math.min(settings.page, pages));
  const start = (settings.page - 1) * settings.size,
    cols = target.closest("table").querySelectorAll("th").length;
  target.innerHTML = sorted.slice(start, start + settings.size).map(render).join("") || '<tr><td colspan="' + cols + '" class="muted">No entries</td></tr>';
  if (pager) {
    const sizes = [...new Set([10, 25, 50, 100, settings.size])].sort((a, b) => a - b);
    pager.innerHTML = '<label>Rows <select data-page-size="' + key + '" title="Entries per page">' + sizes.map(s => '<option ' + (s === settings.size ? "selected" : "") + '>' + s + '</option>').join("") + '</select></label><span>' + (rows.length ? start + 1 : 0) + '-' + Math.min(start + settings.size, rows.length) + ' of ' + rows.length + '</span><div class="pager-pages"><button data-page="' + (settings.page - 1) + '" data-table="' + key + '" ' + (settings.page === 1 ? "disabled" : "") + ' title="Previous page">&lsaquo;</button>' + visiblePages(settings.page, pages).map(p => p === "..." ? '<span>...</span>' : '<button data-page="' + p + '" data-table="' + key + '" class="' + (p === settings.page ? "active" : "") + '" title="Page ' + p + '">' + p + '</button>').join("") + '<button data-page="' + (settings.page + 1) + '" data-table="' + key + '" ' + (settings.page === pages ? "disabled" : "") + ' title="Next page">&rsaquo;</button></div>';
  }
  settings.redraw = () => table(key, rows, render, sort);
  $$('[data-sort-table="' + key + '"]').forEach(button => {
    const active = settings.sort?.key === button.dataset.sortKey;
    button.classList.toggle("active", active);
    button.classList.toggle("asc", active && settings.sort.direction === "asc");
    button.classList.toggle("desc", active && settings.sort.direction === "desc");
    button.closest("th").setAttribute("aria-sort", active ? (settings.sort.direction === "asc" ? "ascending" : "descending") : "none");
  });
  decorate();
}
async function loadOverview() {
  const request = ++state.overviewRequest;
  const data = await api("/api/overview");
  if (request !== state.overviewRequest) return;
  state.overview = data;
  $("#ov-symbols").textContent = data.symbols.toLocaleString();
  $("#ov-covered").textContent = data.covered_symbols + " with stored data";
  $("#ov-bars").textContent = data.bars.toLocaleString();
  $("#ov-range").textContent = data.first_date ? data.first_date.replaceAll("-", "‑") + " to " + data.last_date.replaceAll("-", "‑") : "No data downloaded";
  $("#ov-runs").textContent = data.runs;
  $("#ov-portfolios").textContent = data.portfolios;
  $("#first-run").hidden = data.bars > 0;
  $("#recent-runs").innerHTML = data.recent_runs.map(r => '<button class="recent-run" data-report="' + r.id + '" title="Open run ' + r.id + '"><span><strong>' + esc(strategyName(r.strategy_name)) + '</strong><small>#' + r.id + ' / ' + r.start_date + ' to ' + r.end_date + '</small></span><strong class="' + sign(r.result_summary.total_return) + '">' + pct(r.result_summary.total_return) + '</strong></button>').join("") || '<p class="muted">No saved backtests</p>';
  if (data.recent_runs.length) {
    const report = await api("/api/backtests/" + data.recent_runs[0].id + "/report");
    if (request !== state.overviewRequest) return;
    const link = $("#latest-link");
    link.dataset.report = report.run.id;
    link.textContent = strategyName(report.run.strategy_name) + " · Run #" + report.run.id + " ↗";
    link.title = "Open the full performance report";
    $("#latest-summary").hidden = $("#overview-mode").hidden = false;
    $("#overview-mode").onclick = event => {
      if (event.target.dataset.mode) showLatest(report, event.target.dataset.mode);
    };
    showLatest(report, $("#overview-mode .active")?.dataset.mode || "value");
  } else {
    $("#latest-summary").hidden = $("#overview-mode").hidden = true;
    $("#overview-chart-title").textContent = "Portfolio performance";
    state.charts.delete("#overview-chart");
    $("#overview-chart").innerHTML = '<div class="chart-empty">' + icon("chart-line") + '<span>No research results yet</span><button class="secondary-button" data-preset="buy-and-hold" title="Configure a market baseline">Set up a baseline</button></div>';
  }
  decorate();
}
function showLatest({run, equity, trades}, mode) {
  const loss = mode === "drawdown";
  const summary = run.result_summary;
  const title = loss ? "Drawdown from peak" : "Portfolio value";
  $("#overview-chart-title").textContent = title;
  $("#latest-value").textContent = loss ? pct(summary.max_drawdown) : money(equity.at(-1)?.total_value);
  const change = $("#latest-change");
  change.textContent = loss ? "Max drawdown" : pct(summary.total_return) + " total return";
  change.className = loss ? "negative" : sign(summary.total_return);
  $$("#overview-mode button").forEach(button => {
    const active = button.dataset.mode === mode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", String(active));
  });
  drawSeries("#overview-chart", [{
    name: title, color: "var(--danger)",
    points: equity.map(p => ({date: p.date, value: loss ? p.drawdown : p.total_value}))
  }], {title, percent: loss, points: equity, trades, overview: true, origin: loss ? 0 : run.parameters?.starting_cash ?? summary.start_value ?? equity[0]?.total_value});
}

async function loadUniverse() {
  const p = await api("/api/market/coverage");
  state.coverage = p.symbols;
  const latest = state.coverage.reduce((day, row) => row.last_date > day ? row.last_date : day, "");
  const older = state.coverage.filter(row => row.last_date && row.last_date < latest);
  const note = $("#coverage-note");
  note.hidden = !older.length;
  note.textContent = older.length + " symbols end before " + latest + " · " +
    older.slice(0, 6).map(row => row.symbol + " (" + row.last_date + ")").join(", ") +
    (older.length > 6 ? " and " + (older.length - 6) + " more" : "");
  renderUniverse();
  const caps = await api("/api/market/caps");
  state.capsFetched = caps.fetched_at;
  $("#cap-status").textContent = caps.fetched_at ? "Nasdaq caps / fetched " + caps.fetched_at.slice(0, 10) : "Market caps not cached";
}

function renderUniverse() {
  const search = $("#universe-search").value.toUpperCase();
  const rows = state.coverage.filter(r => (r.symbol + " " + (r.asset_name || "")).toUpperCase().includes(search));
  $("#symbol-count").textContent = state.coverage.length + " active";
  table("universe", rows, r => '<tr><td><button class="symbol-button" data-plot="' + esc(r.symbol) + '" title="Plot ' + esc(r.symbol) + '">' + esc(r.symbol) + '</button><small>' + esc(r.asset_name || "") + '</small></td><td title="' + esc(r.cap_fetched_at || 'No market cap') + '">' + (r.market_cap ? compactMoney(r.market_cap) : '-') + '</td><td>' + r.bar_count.toLocaleString() + '</td><td>' + (r.first_date ? r.first_date + '<small>to ' + r.last_date + '</small>' : '<span class="muted">Not synced</span>') + '</td><td><button class="table-button danger" data-remove-symbol="' + esc(r.symbol) + '" title="Deactivate ' + esc(r.symbol) + '" aria-label="Deactivate ' + esc(r.symbol) + '">' + icon("circle-minus") + '</button></td></tr>');
}

function appendActivity(selector, events, max = 250) {
  const box = $(selector),
    following = box.scrollHeight - box.scrollTop - box.clientHeight < 45,
    fragment = document.createDocumentFragment();
  events.forEach(event => {
    const line = document.createElement("div");
    line.textContent = event.message;
    if (event.side) line.className = event.side === "buy" ? "positive" : "negative";
    if (event.status === "failed" || event.type === "order_rejected") line.className = "negative";
    fragment.append(line);
  });
  box.append(fragment);
  while (box.childElementCount > max) box.firstElementChild.remove();
  if (following) box.scrollTop = box.scrollHeight;
}
function updateStatus(message) {
  $("#update-status").textContent = message;
  $("#update-status").hidden = !message;
}

async function refreshPrices() {
  const previous = state.overview?.last_date;
  await Promise.all([loadOverview(), loadUniverse()]);
  const form = $("#bars-form");
  const latest = state.overview.last_date;
  if (latest && (!previous || form.elements.to.value === previous)) {
    form.elements.to.value = latest;
    if (!previous) form.elements.from.value = latest.slice(0, 4) + "-01-01";
  }
  if (state.view === "market") {
    const d = formData(form);
    await loadBars(d.symbol, d.from, d.to, d.metric);
  } else state.bars = [];
  if (state.view === "portfolio" && state.selectedPortfolio) {
    const valuation = formData($("#valuation-form"));
    if (valuation.portfolio === state.selectedPortfolio && valuation.date)
      await selectPortfolio(state.selectedPortfolio, valuation.date);
  }
}

// Serialize automatic checks per tab. The server also enforces one sync per workspace.
let updates = Promise.resolve();
function ensurePrices(symbols, from, to, historical = false, onBatch) {
  const task = updates.then(async () => {
    let remaining = 0, changed = false, failures = 0;
    const requested = symbols ? [...new Set(symbols)] : [];
    if ($("#session-dialog").open) return false;
    if (state.syncJob) {
      if (!symbols) return 0;
      updateStatus("Waiting for the current download to finish…");
      while (state.syncJob && !$("#session-dialog").open) await sleep(750);
      if ($("#session-dialog").open) return false;
      updateStatus("");
    }
    try {
      do {
        if (onBatch && !onBatch(requested.length)) return false;
        const body = symbols ? {symbols: requested.splice(0, 100), from, to, historical} : {};
        let reply = await post("/api/market/update", body);
        while (reply.wait_for) {
          updateStatus("Another tab is downloading prices. Waiting for coverage…");
          let job;
          do {
            await sleep(1500);
            ({job} = await api("/api/market-sync-jobs/" + reply.wait_for + "?after=" + (job?.cursor || 0)));
          } while (job.status === "running");
          changed = true;
          reply = await post("/api/market/update", body);
        }
        remaining = reply.remaining;
        if (!reply.job_id) continue;
        changed = true;
        sessionStorage.setItem(storageKey("syncJob"), reply.job_id);
        const job = await watchSync(reply.job_id, true);
        if (job.status === "cancelled") {
          updateStatus("Price update cancelled. Cached prices are still available.");
          return false;
        }
        failures += job.failed_count || 0;
      } while (requested.length);
      if (changed) updateStatus(failures ? failures + " downloads failed. Using cached prices and retrying later." : "");
      return symbols ? {changed, failures} : remaining;
    } catch (error) {
      updateStatus("Price update unavailable. Using cached prices and retrying later.");
      console.warn(error.message);
      return false;
    } finally {
      if (changed) await refreshPrices();
    }
  });
  updates = task.catch(() => {});
  return task;
}

let priceTimer, checkingPrices = false;
async function checkPrices() {
  if (checkingPrices || $("#session-dialog").open) return;
  checkingPrices = true;
  clearTimeout(priceTimer);
  let remaining;
  try {
    remaining = await ensurePrices();
    // Seed new archives and keep collecting dated rankings.
    if ((!state.capsFetched || Date.now() - Date.parse(state.capsFetched) > 86400000) &&
        Date.now() - (state.capsAttempt || 0) > 7200000) {
      state.capsAttempt = Date.now();
      try {
        await post("/api/market/caps/refresh");
        await Promise.all([loadUniverse(), loadRankings()]);
      } catch {
        $("#cap-status").textContent = "Market cap refresh delayed · retrying later";
      }
    }
  } catch (error) {
    updateStatus("Could not refresh the price display. Retrying later.");
  } finally {
    checkingPrices = false;
    priceTimer = setTimeout(checkPrices, remaining ? 2000 : 15 * 60 * 1000);
  }
}

async function plotSelection(d) {
  const symbols = parseSymbols(d.symbol);
  if (symbols.length && symbols.length <= 12 && d.from <= d.to) {
    const outcome = await ensurePrices(symbols, d.from, d.to);
    if (outcome?.changed && state.view === "market") return;
  }
  await loadBars(d.symbol, d.from, d.to, d.metric);
}

async function startSync(payload) {
  $("#sync-log").textContent = "";
  const {
    job_id
  } = await post("/api/market/sync", payload);
  state.syncJob = job_id;
  sessionStorage.setItem(storageKey("syncJob"), job_id);
  return watchSync(job_id);
}
async function watchSync(id, automatic = false) {
  state.syncJob = id;
  $("#sync-cancel").hidden = false;
  $('#sync-form button[type="submit"]').disabled = true;
  let cursor = 0,
    terminal = false;
  try {
    while (true) {
      const {
        job
      } = await api("/api/market-sync-jobs/" + id + "?after=" + cursor);
      cursor = job.cursor;
      $("#sync-state").textContent = job.completed + "/" + job.total + " / " + Math.round(job.elapsed_seconds) + "s" + (job.cancel_requested ? " / cancelling" : "");
      if (automatic) updateStatus("Updating daily prices · " + job.completed + " of " + job.total + " symbols");
      $("#sync-progress").value = job.total ? job.completed / job.total * 100 : 0;
      appendActivity("#sync-log", job.events);
      if (job.status !== "running") {
        terminal = true;
        const failures = job.failed_count ?? Object.keys(job.errors || {}).length;
        $("#sync-state").textContent = job.status === "completed" ? (failures ? failures + " symbols failed" : "Complete") : job.status;
        if (job.status === "failed") throw new Error(job.error);
        if (!automatic) {
          toast(job.status === "cancelled" ? "Sync cancelled. Downloaded data was retained." : "Synced " + Object.keys(job.result || {}).length + " symbols" + (failures ? "; " + failures + " failed (see activity)" : ""));
          await refreshPrices();
        }
        return job;
      }
      await sleep(state.hosted ? 1200 : 700);
    }
  } finally {
    if (terminal || automatic) {
      sessionStorage.removeItem(storageKey("syncJob"));
    }
    // A lost polling connection must not block subsequent checks in this tab.
    state.syncJob = null;
    $("#sync-cancel").hidden = true;
    $('#sync-form button[type="submit"]').disabled = false;
  }
}

function withRsi(bars, period = 14) {
  const first = bars[0]?.price;
  return bars.map((bar, index) => {
    let rsi = null;
    if (index >= period) {
      let gains = 0,
        losses = 0;
      for (let i = index - period + 1; i <= index; i++) {
        const change = bars[i].price - bars[i - 1].price;
        gains += Math.max(change, 0);
        losses += Math.max(-change, 0);
      }
      rsi = losses === 0 ? (gains ? 100 : 50) : 100 - 100 / (1 + gains / losses);
    }
    return {
      ...bar,
      rsi,
      return: first ? bar.price / first - 1 : null
    };
  });
}
async function loadBars(symbols, from, to, metric = "price") {
  symbols = parseSymbols(symbols);
  if (!symbols.length) symbols = ["SPY"];
  if (symbols.length > 12) throw new Error("Plot up to 12 symbols at once.");
  if (from > to) throw new Error("Chart start date must be before its end.");
  const request = ++state.chartRequest;
  state.marketMetric = metric;
  $("#chart-title").textContent = symbols.join(" + ") + " / " + METRICS[metric];
  $("#bar-count").textContent = "Loading...";
  const canvas = $("#price-chart"),
    ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = color("muted");
  ctx.font = "13px RobotoMono, monospace";
  ctx.fillText("Loading...", 30, 40);
  const results = await Promise.allSettled(symbols.map(async symbol => {
    const {
      bars
    } = await api("/api/market/bars?symbol=" + encodeURIComponent(symbol) + "&from=" + from + "&to=" + to);
    return {
      symbol,
      bars: withRsi(bars)
    };
  }));
  if (request !== state.chartRequest) return;
  state.bars = results.filter(r => r.status === "fulfilled").map(r => r.value);
  const failures = results.filter(r => r.status === "rejected");
  if (failures.length) toast(failures.map(r => r.reason.message).join("; "));
  const rows = state.bars.flatMap(s => s.bars).sort((a, b) => b.date.localeCompare(a.date) || a.symbol.localeCompare(b.symbol));
  delete state.tables.bars;
  $("#bar-count").textContent = rows.length.toLocaleString() + " sessions";
  table("bars", rows, b => '<tr><td>' + esc(b.symbol) + '</td><td>' + b.date + '</td><td>' + fixed(b.open) + '</td><td>' + fixed(b.high) + '</td><td>' + fixed(b.low) + '</td><td>' + fixed(b.close) + '</td><td>' + b.volume.toLocaleString() + '</td></tr>');
  drawMarket();
}

function chartTickIndexes(count, desired = 5) {
  return count <= desired ? Array.from({
    length: count
  }, (_, i) => i) : Array.from({
    length: desired
  }, (_, i) => Math.round(i * (count - 1) / (desired - 1)));
}

function sample(points, limit = 700) {
  if (points.length <= limit) return points;
  return Array.from({
    length: limit
  }, (_, i) => points[Math.round(i * (points.length - 1) / (limit - 1))]);
}

function showTooltip(x, y, html) {
  const el = $("#chart-tooltip-layer");
  el.innerHTML = html;
  el.hidden = false;
  el.style.left = Math.max(12, Math.min(x + 14, innerWidth - el.offsetWidth - 12)) + "px";
  el.style.top = Math.max(12, Math.min(y + 14, innerHeight - el.offsetHeight - 12)) + "px";
}

function tooltipRow(label, value) {
  return "<div><span>" + esc(label) + "</span><span>" + esc(value) + "</span></div>";
}

function gainKey(label) {
  return '<b>' + esc(label) + '</b><span class="positive">+ Gain</span><span class="negative">− Loss</span>';
}

function drawSeries(selector, series, options = {}) {
  state.charts.set(selector, {
    series,
    options
  });
  const el = $(selector);
  if (!el || !el.clientWidth) return;
  const usable = series.map(s => ({
    ...s,
    points: s.points.filter(p => p.value != null && Number.isFinite(p.value))
  })).filter(s => s.points.length);
  if (!usable.length) {
    el.innerHTML = '<div class="chart-empty">No chart data</div>';
    return;
  }
  const {origin, timeline} = options;
  const signed = Number.isFinite(origin);
  const key = document.createElement("div");
  key.className = "chart-key";
  if (signed) {
    key.innerHTML = options.percent ? '<span class="negative">Below previous peak</span>' :
      gainKey("Start " + money(origin));
    if (usable[1]?.dashed) key.innerHTML += '<span class="benchmark-key">Benchmark</span>';
    if (timeline) {
      const day = options.points.at(-1).session;
      key.innerHTML += `<span class="session-count">Session ${day} of ${timeline.sessions}</span>`;
    }
    el.replaceChildren(key);
  }
  const width = el.clientWidth,
    height = Math.max(135, (el.clientHeight || 280) - key.offsetHeight),
    pad = {
      left: 62,
      right: 17,
      top: options.overview || signed ? 14 : 37,
      bottom: 32
    };
  const dates = [...new Set(usable.flatMap(s => s.points.map(p => p.date)))].sort(),
    dateIndex = new Map(dates.map((d, i) => [d, i]));
  const values = usable.flatMap(s => s.points.map(p => p.value));
  let min = values.reduce((a, b) => Math.min(a, b), Infinity),
    max = values.reduce((a, b) => Math.max(a, b), -Infinity);
  if (options.percent) {
    min = Math.min(min, 0);
    max = Math.max(max, 0);
  }
  if (signed) {
    min = Math.min(min, origin);
    max = Math.max(max, origin);
  }
  const margin = (max - min) * .09 || Math.max(1, Math.abs(max) * .01);
  min -= margin;
  max = options.overview && options.percent ? 0 : max + margin;
  const count = timeline?.sessions ?? dates.length;
  const atSession = i => pad.left + (count === 1 ? .5 : i / (count - 1)) * (width - pad.left - pad.right);
  const x = i => atSession(timeline ? options.points[i].session - 1 : i);
  const y = v => pad.top + (max - v) / (max - min) * (height - pad.top - pad.bottom),
    format = options.percent ? pct : compactMoney;
  const title = esc(options.title || "Portfolio value over time");
  let svg = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${title}">`;
  const paintId = el.id + "-direction";
  if (signed) {
    const split = Math.max(0, Math.min(1, y(origin) / height));
    svg += `<defs><linearGradient id="${paintId}" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="0" y2="${height}">
      <stop offset="${split}" stop-color="var(--ok)"/>
      <stop offset="${split}" stop-color="var(--danger)"/>
    </linearGradient></defs>`;
  } else if (!options.overview) svg += `<text x="${pad.left}" y="18" class="chart-title">${title}</text>`;
  for (let i = 0; i < 4; i++) {
    const v = max - (max - min) * i / 3,
      yy = y(v);
    svg += '<line x1="' + pad.left + '" y1="' + yy + '" x2="' + (width - pad.right) + '" y2="' + yy + '" class="chart-grid"/><text x="2" y="' + (yy + 4) + '" class="chart-label">' + esc(format(v)) + '</text>';
  }
  const ticks = timeline?.ticks ?? chartTickIndexes(count).map(index => ({index, date: dates[index]}));
  for (const tick of sample(ticks, width < 480 ? 3 : 5)) {
    const {index, date} = tick;
    const label = options.overview ? date.slice(0, 7) : width < 600 ?
      (ticks[0].date.slice(0, 4) === ticks.at(-1).date.slice(0, 4) ? date.slice(5).replace("-", "/") : date.slice(0, 7)) : date;
    const anchor = index === 0 ? "start" : index === count - 1 ? "end" : "middle";
    svg += `<text x="${atSession(index)}" y="${height - 8}" text-anchor="${anchor}" class="chart-label">${esc(label)}</text>`;
  }
  if (signed) svg += `<line class="chart-origin" x1="${pad.left}" x2="${width-pad.right}" y1="${y(origin)}" y2="${y(origin)}"/>`;
  usable.forEach((s, index) => {
    const pts = sample(s.points),
      line = pts.map(p => x(dateIndex.get(p.date)).toFixed(1) + "," + y(p.value).toFixed(1)).join(" ");
    const paint = signed && index === 0 ?
      (options.percent ? "var(--danger)" : `url(#${paintId})`) : s.color;
    if (signed && index === 0) {
      const base = y(origin);
      svg += `<polygon points="${x(dateIndex.get(pts[0].date))},${base} ${line} ${x(dateIndex.get(pts.at(-1).date))},${base}" fill="${paint}" fill-opacity=".11"/>`;
    }
    svg += `<polyline points="${line}" fill="none" stroke="${paint}" stroke-width="${s.dashed ? 1.6 : 2.2}" stroke-linejoin="round" ${s.dashed ? 'stroke-dasharray="5 4"' : ""}/>`;
    if (pts.length === 1) svg += `<circle cx="${x(dateIndex.get(pts[0].date))}" cy="${y(pts[0].value)}" r="3" fill="var(--ink)"/>`;
  });
  if (timeline) {
    const latest = options.points.at(-1);
    const xx = atSession(latest.session - 1);
    const tint = latest.total_value === origin ? "ink" : latest.total_value > origin ? "ok" : "danger";
    svg += `<line data-guide class="chart-hover-line" x1="${xx}" x2="${xx}" y1="${pad.top}" y2="${height-pad.bottom}"/>
      <circle data-playhead cx="${xx}" cy="${y(latest.total_value)}" r="5" stroke="var(--bg)" stroke-width="2" fill="var(--${tint})"/>`;
  }
  svg += '<line data-hover x1="0" x2="0" y1="' + pad.top + '" y2="' + (height - pad.bottom) + '" class="chart-hover-line" visibility="hidden"/><rect data-hitbox x="' + pad.left + '" y="' + pad.top + '" width="' + (width - pad.left - pad.right) + '" height="' + (height - pad.top - pad.bottom) + '" fill="transparent"/></svg>';
  el.innerHTML = svg;
  if (signed) {
    el.prepend(key);
    el.querySelector("svg").style.height = height + "px";
  }
  const hitbox = el.querySelector("[data-hitbox]"),
    hover = el.querySelector("[data-hover]");
  const maps = usable.map(s => new Map(s.points.map(p => [p.date, p])));
  hitbox.addEventListener("pointermove", event => {
    const bounds = hitbox.getBoundingClientRect(),
      ratio = Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width)),
      session = ratio * (count - 1);
    if (timeline && session > options.points.at(-1).session - 1) {
      hover.setAttribute("visibility", "hidden");
      $("#chart-tooltip-layer").hidden = true;
      return;
    }
    const index = timeline ? options.points.reduce((best, p, i, all) =>
      Math.abs(p.session - 1 - session) < Math.abs(all[best].session - 1 - session) ? i : best, 0)
      : Math.round(session);
    const day = dates[index];
    hover.setAttribute("x1", x(index));
    hover.setAttribute("x2", x(index));
    hover.setAttribute("visibility", "visible");
    let html = "<strong>" + day + "</strong>";
    usable.forEach((s, i) => {
      const point = maps[i].get(day);
      if (point) html += tooltipRow(s.name, options.percent ? pct(point.value) : money(point.value));
      if (i === 0 && point && signed && origin > 0) html += tooltipRow("Since start", pct(point.value / origin - 1));
    });
    if (options.points) {
      const point = options.points.find(p => p.date === day);
      if (point) html += tooltipRow("Cash", money(point.cash)) + tooltipRow("Market value", money(point.market_value));
      const trades = (options.trades || []).filter(t => String(t.execution_date) === day).sort((a, b) => Math.abs(b.shares * b.execution_price) - Math.abs(a.shares * a.execution_price)).slice(0, 5);
      html += "<strong>Largest trades</strong>" + (trades.length ? trades.map(t => tooltipRow(t.side.toUpperCase() + " " + t.symbol + " x" + t.shares, money(t.shares * t.execution_price))).join("") : '<span class="muted">No trades on this date</span>');
    }
    showTooltip(event.clientX, event.clientY, html);
  });
  hitbox.addEventListener("pointerleave", () => {
    hover.setAttribute("visibility", "hidden");
    $("#chart-tooltip-layer").hidden = true;
  });
}

function renderPortfolioChart(points, trades = [], selector = "#portfolio-value-chart", benchmark = false, startingCash = null, timeline = null) {
  const first = points?.[0];
  const origin = startingCash ?? (Number.isFinite(first?.return) && first.return > -1 ?
    first.total_value / (1 + first.return) : first?.total_value);
  const series = [{
    name: "Portfolio",
    color: "var(--ink)",
    points: (points || []).map(p => ({
      date: p.date,
      value: p.total_value
    }))
  }];
  if (benchmark) series.push({
    name: "Benchmark",
    color: "var(--info)",
    dashed: true,
    points: points.map(p => ({
      date: p.date,
      value: p.benchmark_value
    }))
  });
  drawSeries(selector, series, {
    timeline,
    origin,
    points,
    trades
  });
}

function redrawCharts() {
  for (const [selector, {
      series,
      options
    }] of state.charts) drawSeries(selector, series, options);
  if (state.view === "market") drawMarket();
}

function drawMarket() {
  const canvas = $("#price-chart");
  if (!canvas.clientWidth) return;
  const ctx = canvas.getContext("2d"),
    dpr = Math.min(devicePixelRatio || 1, 2),
    width = canvas.clientWidth,
    height = canvas.clientHeight;
  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, width, height);
  ctx.font = "11px RobotoMono, monospace";
  ctx.fillStyle = color("muted");
  const metric = state.marketMetric;
  const series = state.bars.map((s, i) => ({
    ...s,
    color: seriesColor(i, true),
    points: s.bars.filter(b => b[metric] != null && Number.isFinite(b[metric]))
  })).filter(s => s.points.length);
  if (!series.length) {
    ctx.fillText("No stored data in this window. Sync data to populate the chart.", 16, 40);
    canvas.onpointermove = null;
    canvas.onpointerleave = null;
    $("#price-chart-legend").innerHTML = "";
    return;
  }
  const dates = [...new Set(series.flatMap(s => s.points.map(p => p.date)))].sort(),
    index = new Map(dates.map((d, i) => [d, i]));
  const values = series.flatMap(s => s.points.map(p => p[metric]));
  let min = values.reduce((a, b) => Math.min(a, b), Infinity),
    max = values.reduce((a, b) => Math.max(a, b), -Infinity);
  if (metric === "rsi") {
    min = 0;
    max = 100;
  }
  if (min === max) {
    min -= Math.max(1, min * .01);
    max += Math.max(1, max * .01);
  }
  const baseline = series.length === 1 && ["price","return","open","close","high","low"].includes(metric)
    ? (metric === "return" ? 0 : series[0].points[0][metric]) : null;
  const pad = {
    left: 62,
    right: 16,
    top: 15,
    bottom: 33
  };
  const x = d => pad.left + (dates.length === 1 ? .5 : index.get(d) / (dates.length - 1)) * (width - pad.left - pad.right);
  const y = v => pad.top + (max - v) / (max - min) * (height - pad.top - pad.bottom);
  const format = v => metric === "return" ? pct(v) : metric === "volume" ? new Intl.NumberFormat("en", {
    notation: "compact"
  }).format(v) : metric === "rsi" ? v.toFixed(0) : compactMoney(v);
  ctx.strokeStyle = color("line");
  ctx.lineWidth = 1;
  for (let i = 0; i < 5; i++) {
    const val = max - (max - min) * i / 4,
      yy = y(val);
    ctx.beginPath();
    ctx.moveTo(pad.left, yy);
    ctx.lineTo(width - pad.right, yy);
    ctx.stroke();
    ctx.fillText(format(val), 0, yy + 4);
  }
  if (metric === "rsi") {
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = color("muted");
    for (const level of [30, 70]) {
      ctx.beginPath();
      ctx.moveTo(pad.left, y(level));
      ctx.lineTo(width - pad.right, y(level));
      ctx.stroke();
    }
    ctx.setLineDash([]);
  }
  if (baseline != null) {
    const yy = y(baseline);
    const gradient = ctx.createLinearGradient(0, 0, 0, height);
    const split = Math.min(1, Math.max(0, yy / height));
    gradient.addColorStop(split, color("ok"));
    gradient.addColorStop(split, color("danger"));
    series[0].color = gradient;
    ctx.setLineDash([5, 5]);
    ctx.strokeStyle = color("muted");
    ctx.beginPath();
    ctx.moveTo(pad.left, yy);
    ctx.lineTo(width - pad.right, yy);
    ctx.stroke();
    ctx.setLineDash([]);
  }
  series.forEach(s => {
    ctx.strokeStyle = s.color;
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    sample(s.points, 1200).forEach((p, i) => {
      if (i === 0) ctx.moveTo(x(p.date), y(p[metric]));
      else ctx.lineTo(x(p.date), y(p[metric]));
    });
    ctx.stroke();
  });
  ctx.fillStyle = color("muted");
  chartTickIndexes(dates.length, width < 480 ? 3 : 5).forEach(i => {
    ctx.textAlign = i === 0 ? "left" : i === dates.length - 1 ? "right" : "center";
    ctx.fillText(width < 600 ? dates[i].slice(5).replace("-", "/") : dates[i], x(dates[i]), height - 8);
  });
  ctx.textAlign = "left";
  $("#price-chart-legend").innerHTML = baseline != null ?
    gainKey(series[0].symbol + " · Start " + format(baseline)) : series.map(s => '<span class="legend-item"><span class="legend-swatch" style="background:' + s.color + '"></span>' + esc(s.symbol) + '</span>').join("");
  const base = ctx.getImageData(0, 0, canvas.width, canvas.height),
    maps = series.map(s => new Map(s.points.map(p => [p.date, p])));
  canvas.onpointermove = event => {
    const rect = canvas.getBoundingClientRect(),
      mx = event.clientX - rect.left,
      my = event.clientY - rect.top;
    ctx.putImageData(base, 0, 0);
    if (mx < pad.left || mx > width - pad.right || my < pad.top || my > height - pad.bottom) {
      $("#chart-tooltip-layer").hidden = true;
      return;
    }
    const day = dates[Math.max(0, Math.min(dates.length - 1, Math.round((mx - pad.left) / (width - pad.left - pad.right) * (dates.length - 1))))];
    let nearest = null,
      distance = Infinity;
    series.forEach((s, i) => {
      const bar = maps[i].get(day);
      if (bar && Math.abs(y(bar[metric]) - my) < distance) {
        nearest = {
          s,
          bar
        };
        distance = Math.abs(y(bar[metric]) - my);
      }
    });
    if (!nearest) {
      $("#chart-tooltip-layer").hidden = true;
      return;
    }
    const {
      s,
      bar
    } = nearest;
    ctx.strokeStyle = color("muted");
    ctx.lineWidth = 1;
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(x(day), pad.top);
    ctx.lineTo(x(day), height - pad.bottom);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = s.color;
    ctx.beginPath();
    ctx.arc(x(day), y(bar[metric]), 4, 0, Math.PI * 2);
    ctx.fill();
    let html = "<strong>" + esc(s.symbol) + " / " + day + "</strong>" + tooltipRow(METRICS[metric], format(bar[metric]));
    if (baseline > 0) html += tooltipRow("Since start", pct(bar[metric] / baseline - 1));
    for (const field of ["open", "high", "low", "close", "price"]) html += tooltipRow(field === "price" ? "Adjusted close" : field[0].toUpperCase() + field.slice(1), money(bar[field]));
    html += tooltipRow("RSI (14)", fixed(bar.rsi)) + tooltipRow("Volume", bar.volume.toLocaleString());
    showTooltip(event.clientX, event.clientY, html);
  };
  canvas.onpointerleave = () => {
    ctx.putImageData(base, 0, 0);
    $("#chart-tooltip-layer").hidden = true;
  };
}
async function loadPortfolios() {
  const {
    portfolios
  } = await api("/api/portfolios");
  state.startingCash = new Map(portfolios.map(p => [p.name, p.starting_cash]));
  $("#portfolio-count").textContent = portfolios.length;
  $("#portfolio-table").innerHTML = portfolios.map(p => '<tr class="selectable" data-portfolio="' + esc(p.name) + '"><td><button class="symbol-button" data-portfolio="' + esc(p.name) + '" title="Inspect ' + esc(p.name) + '">' + esc(p.name) + '</button></td><td>' + money(p.starting_cash) + '</td><td>' + p.created_at.slice(0, 10) + '</td><td><button class="table-button danger" data-delete-portfolio="' + esc(p.name) + '" title="Delete portfolio" aria-label="Delete portfolio">' + icon("trash-2") + '</button></td></tr>').join("") || '<tr><td colspan="4" class="muted">No portfolios yet</td></tr>';
  if (!state.selectedPortfolio && portfolios.length) await selectPortfolio(portfolios[0].name);
  decorate();
}
async function selectPortfolio(name, asOf = today()) {
  const request = ++state.loadedPortfolio;
  state.selectedPortfolio = name;
  $("#selected-portfolio").textContent = name;
  $('#trade-form input[name="portfolio"]').value = name;
  $('#valuation-form input[name="portfolio"]').value = name;
  $('#valuation-form input[name="date"]').value = asOf;
  $("#portfolio-value-chart").innerHTML = '<div class="chart-empty">Loading...</div>';
  state.charts.delete("#portfolio-value-chart");
  const root = "/api/portfolios/" + encodeURIComponent(name);
  const [v, h, t] = await Promise.all([api(root + "/value?date=" + asOf), api(root + "/value-history?to=" + asOf + "&max_points=500"), api(root + "/history")]);
  if (request !== state.loadedPortfolio) return;
  setMetric("#metric-cash", v.valuation.cash, money, false);
  setMetric("#metric-market", v.valuation.market_value, money, false);
  setMetric("#metric-total", v.valuation.total_value, money, false);
  setMetric("#metric-realized", v.valuation.realized_pnl, money);
  setMetric("#metric-unrealized", v.valuation.unrealized_pnl, money);
  state.holdings = v.valuation.holdings;
  state.trades = t.trades.filter(trade => trade.execution_date <= asOf);
  delete state.tables.holdings;
  delete state.tables.trades;
  renderHoldings();
  renderTrades();
  renderPortfolioChart(h.points, state.trades, "#portfolio-value-chart", false, state.startingCash?.get(name));
}

function renderHoldings() {
  table("holdings", state.holdings, h => '<tr><td>' + esc(h.symbol) + '</td><td>' + h.shares.toLocaleString() + '</td><td>' + money(h.average_cost) + '</td><td>' + money(h.market_value) + '</td></tr>', {
    key: "market_value",
    direction: "desc"
  });
}

function renderTrades() {
  table("trades", state.trades, t => '<tr><td>' + t.execution_date + '</td><td class="' + (t.side === "buy" ? "positive" : "negative") + '">' + t.side.toUpperCase() + '</td><td>' + esc(t.symbol) + '</td><td>' + t.shares.toLocaleString() + '</td><td>' + money(t.execution_price) + '</td><td>' + money(t.fees || 0) + '</td></tr>', {
    key: "execution_date",
    direction: "desc"
  });
}

function strategyName(id) {
  return state.catalog.find(s => s.id === id)?.name || id;
}
async function loadStrategies() {
  const {
    catalog
  } = await api("/api/backtests/strategies");
  state.catalog = catalog;
  $("#strategy-count").textContent = catalog.length + " strategies";
  $("#strategy-select").innerHTML = catalog.map(s => '<option value="' + esc(s.id) + '" title="' + esc(s.description) + '">' + esc(s.name) + '</option>').join("");
  $("#strategy-list").innerHTML = catalog.map(s => '<button class="strategy-item" data-preset="' + esc(s.id) + '" title="Configure ' + esc(s.name) + '"><span class="badge ' + (s.category === "Experimental" ? "experimental" : "") + '">' + esc(s.category) + '</span><strong>' + esc(s.name) + '</strong><p>' + esc(s.description) + '</p></button>').join("");
  setStrategy("buy-and-hold", true);
}

async function loadRankings() {
  const {snapshots} = await api("/api/market/caps/history");
  state.rankings = snapshots;
  const dates = $("#ranking-dates");
  dates.replaceChildren(new Option(snapshots.length ? "Choose a start date" : "No snapshots saved", ""));
  for (const row of snapshots) dates.add(new Option(row.as_of + " · " + row.companies.toLocaleString() + " stocks", row.as_of));
  describeSelection();
}

function describeSelection() {
  const inputs = $("#backtest-form").elements;
  $("#cost-note").textContent = money(Number(inputs.commission.value)) + " per order · " +
    (Number(inputs.slippage_bps.value) / 100).toFixed(3).replace(/0$/, "") + "% slippage";
  const value = $("#lab-symbols").value.trim().toLowerCase();
  const start = $("#backtest-form").elements.from.value;
  const info = $("#selection-info");
  const top = /^@top([1-9][0-9]*)$/.exec(value);
  $$("[data-selector]").forEach(button => button.setAttribute("aria-pressed", String(button.dataset.selector === value)));
  info.hidden = !value.includes("@");
  info.classList.remove("negative");
  if (top) {
    const row = state.rankings?.find(r => r.as_of <= start);
    if (row && Date.parse(start) - Date.parse(row.as_of) <= 7 * 86400000) {
      info.textContent = "Top " + top[1] + " fixed at start · " + row.as_of + " · " + row.source;
    } else {
      info.classList.add("negative");
      info.textContent = "No ranking within 7 days on or before " + (start || "the start date") + ". Choose a snapshot or import one below.";
    }
  } else if (/^@(liquid|volume)[1-9][0-9]*$/.test(value)) {
    const metric = value.startsWith("@liquid") ? "dollars traded (close × volume)" : "shares traded";
    info.textContent = "Highest average daily " + metric + " over 30 sessions before " +
      (start || "the start date") + ". Only stocks with all 30 sessions qualify. No replacements.";
  } else if (value === "@universe") {
    info.textContent = "New listings become eligible once priced. Confirmed exits settle on their exit date.";
  } else if (!info.hidden) {
    info.classList.add("negative");
    info.textContent = "Use @topN, @liquidN, @volumeN or @universe by itself.";
  }
}

function loadStudy(key) {
  const common = {commission: 1, slippage_bps: 5, max_position_pct: 100, cash_reserve_pct: 0,
    rebalance_tolerance_pct: 0, risk_free_rate: 0, benchmark: "SPY"};
  const leaders = {lookback_days: 189, top_n: 5, skip_days: 21, rank_buffer: 5, rebalance_days: 10};
  const selective = {symbols: "@liquid100", lookback_days: 252, switch_bps: 50, rebalance_tolerance_pct: 2};
  const [id, params] = {
    regime: ["regime-rotation", {}],
    originalRotation: ["regime-rotation", {
      rebalance_days: 5, transition_pct: 50, top_n: 5, rank_buffer: 5, volatility_target_pct: 15
    }],
    originalRidge: ["short-ridge", {lookback_days: 126, switch_bps: 0}],
    switch: ["short-ridge", selective],
    timed: ["short-ridge", {...selective, exit_after_days: 10}],
    efficient: ["efficient-trend", {
      symbols: state.catalog.find(s => s.id === "short-ridge").defaults.symbols,
      rebalance_tolerance_pct: 2
    }],
    ridge: ["short-ridge", {lookback_days: 252, switch_bps: 0}],
    stockridge: ["short-ridge", {symbols: "@liquid100", lookback_days: 252, switch_bps: 0}],
    stockbrake: ["market-brake", {
      symbols: "@liquid100", lookback_days: 20, skip_days: 1, top_n: 4,
      rank_buffer: 2, rebalance_days: 5, market_window: 50
    }],
    quick: ["buffered-momentum", {
      symbols: state.catalog.find(s => s.id === "short-ridge").defaults.symbols,
      lookback_days: 20, skip_days: 1, top_n: 4, rank_buffer: 2, positive_only: 1,
      rebalance_days: 10, cash_reserve_pct: 30
    }],
    reserve: ["buffered-momentum", {...leaders, positive_only: 1, cash_reserve_pct: 30}],
    target: ["risk-momentum", {...leaders, volatility_days: 63, volatility_target_pct: 20}],
    trend: ["multi-horizon-trend", {}],
    brake: ["market-brake", {}],
    balanced: ["equal-weight", {symbols:"SPY TLT GLD"}],
    reference: ["momentum", {}]
  }[key];
  setStrategy(id, true, {...common,...params});
  $("#study-presets").open = false;
  $("#strategy-select").focus();
  toast("Research settings loaded. Review the dates and starting balance.");
}

function setStrategy(id, useBasket = false, overrides = null) {
  const profile = state.catalog.find(s => s.id === id);
  if (!profile) return;
  state.lastStrategy = id;
  $("#strategy-select").value = id;
  $("#strategy-category").textContent = profile.category;
  $("#strategy-category").classList.toggle("experimental", profile.category === "Experimental");
  $("#strategy-description").textContent = profile.description;
  const form = $("#backtest-form"),
    defaults = {
      ...profile.defaults,
      ...overrides
    };
  $$("[data-param]").forEach(label => {
    const key = label.dataset.param,
      control = label.querySelector("input,select");
    const shown = key in profile.defaults || (key === "agent_online_research" && id === "agentic-research");
    label.hidden = !shown;
    control.disabled = !shown;
    control.value = defaults[key] ?? (key === "agent_online_research" ? "0" : "");
  });
  if (useBasket) form.elements.symbols.value = defaults.symbols || "@liquid100";
  if (overrides)
    for (const [key, value] of Object.entries(overrides)) {
      if (form.elements[key]) form.elements[key].value = Array.isArray(value) ? value.join(" ") : value;
    }
  $$(".strategy-item").forEach(item => item.classList.toggle("active", item.dataset.preset === id));
  $("#preflight-result").innerHTML = "";
  describeSelection();
  decorate();
}

function backtestPayload() {
  const raw = formData($("#backtest-form"));
  return {
    ...raw,
    symbols: parseSymbols(raw.symbols)
  };
}
async function prepareActivity(payload) {
  const status = $("#preflight-result");
  if (!payload.from || !payload.to || payload.from >= payload.to || payload.from > today())
    throw new Error("Choose a valid historical start date before the end date.");
  const first = new Date(payload.from + "T00:00:00Z");
  first.setUTCDate(first.getUTCDate() - 60);
  const last = new Date(payload.from + "T00:00:00Z");
  last.setUTCDate(last.getUTCDate() - 1);
  const unchanged = () => JSON.stringify(payload) === JSON.stringify(backtestPayload());
  const check = async (symbols, from, to, onBatch) => {
    const outcome = await ensurePrices(symbols, from, to, true, onBatch);
    if (!unchanged()) throw new Error("Settings changed. Check data again before running.");
    if (outcome === false) throw new Error("Ranking update interrupted. Check the Market activity log.");
  };
  status.textContent = "Checking the trading calendar before the start date…";
  await check(["SPY"], first.toISOString().slice(0, 10), last.toISOString().slice(0, 10));
  const plan = await api("/api/market/activity-history?from=" + encodeURIComponent(payload.from));
  if (plan.symbols.length) await check(plan.symbols, plan.from, plan.to, remaining => {
    status.textContent = "Checking Yahoo history for the starting basket · " + remaining + " stocks remaining";
    return unchanged();
  });
}

async function checkData() {
  try {
    return await checkSelection();
  } catch (error) {
    $("#preflight-result").textContent = error.message;
    throw error;
  }
}

async function checkSelection() {
  const payload = backtestPayload();
  if (payload.symbols.length === 1 && /^@(LIQUID|VOLUME)[1-9][0-9]*$/.test(payload.symbols[0]))
    await prepareActivity(payload);
  let result = await post("/api/backtests/preflight", payload);
  const from = new Date(payload.from + "T12:00:00Z");
  const lookback = Math.max(result.warmup_sessions ?? (result.parameters.lookback_days || result.parameters.long_window || 0), result.parameters.volatility_days || 0, result.parameters.market_window || 0);
  from.setUTCDate(from.getUTCDate() - Math.min(36525, lookback * 2));
  $("#preflight-result").textContent = "Checking cached prices and downloading missing history…";
  const outcome = await ensurePrices([...result.requested_symbols, ...(result.reference_symbols || []), payload.benchmark], from.toISOString().slice(0, 10), payload.to, payload.symbols[0]?.startsWith("@"));
  if (JSON.stringify(payload) !== JSON.stringify(backtestPayload())) {
    $("#preflight-result").textContent = "Settings changed. Check data again before running.";
    throw new Error($("#preflight-result").textContent);
  }
  if (outcome === false) {
    $("#preflight-result").textContent = "Price update interrupted. Check the Market activity log.";
    throw new Error($("#preflight-result").textContent);
  }
  // A queued background batch may have filled the gap while this check waited.
  if (outcome.changed || result.reference_error || result.missing_symbols.length || result.warmup_missing.length)
    result = await post("/api/backtests/preflight", payload);
  $("#preflight-result").innerHTML = '<div class="notice ' + (result.ready ? "" : "error") + '">' + result.symbols.length + " of " + result.requested_symbols.length + " selected symbols have data in this window." + (result.missing_symbols.length ? (result.ranking ? " Missing prices block this fixed basket: " : " Excluded: ") + esc(result.missing_symbols.join(", ")) : "") + '</div>';
  if (result.ranking) {
    const preview = document.createElement("details");
    preview.innerHTML = '<summary>' + esc(result.ranking.selector) + ' · ' + esc(result.ranking.as_of) + ' · View starting basket</summary>';
    preview.append(document.createTextNode(result.requested_symbols.join(", ")));
    $("#preflight-result").prepend(preview);
    const rank = result.ranking;
    if (rank.metric) {
      const note = document.createElement("p");
      note.className = "hint";
      note.textContent = "Average " + rank.metric + " · " + rank.from + " to " + rank.as_of +
        " · " + rank.eligible + " of " + rank.candidates + " tracked stocks qualified. Missing histories and delistings may bias results.";
      preview.after(note);
    }
  }
  if (result.reference_error) throw new Error(result.reference_error);
  if (!result.ready && result.symbols.length && !(result.ranking && result.missing_symbols.length)) $("#preflight-result").innerHTML += '<p class="notice error">Choose at least two trading sessions for next-open execution.</p>';
  if (result.warmup_missing.length) $("#preflight-result").innerHTML += '<p class="notice">' + result.warmup_missing.length + ' symbols need more pre-start history to trade immediately.</p>';
  if (result.missing_symbols.length || result.warmup_missing.length) {
    $("#preflight-result").innerHTML += '<button type="button" class="subtle-button" data-sync-selection="true" title="Open data sync with this universe and a warm-up buffer">' + icon("download") + 'Prepare data sync</button>';
  }
  decorate();
  return result;
}
async function runBacktest(event) {
  event.preventDefault();
  if (state.backtestJob) throw new Error("A backtest is still running. Resume it from this page or cancel it.");
  const button = event.submitter || $('#backtest-form button[type="submit"]');
  await withBusy(button, async () => {
    const payload = backtestPayload();
    $("#bt-status").textContent = "Checking";
    let checked;
    try {
      checked = await checkData();
      if (JSON.stringify(payload) !== JSON.stringify(backtestPayload()))
        throw new Error("Settings changed during the data check. Run again with the new settings.");
      if (checked.ranking && checked.missing_symbols.length)
        throw new Error("Some starting members have no price history. See Check data for details.");
      if (!checked.ready) throw new Error(checked.symbols.length ?
        "Choose at least two trading sessions for next-open execution." :
        "No prices available for these dates. Check the selected symbols and date range.");
    } catch (error) {
      $("#bt-status").textContent = "Needs attention";
      throw error;
    }
    if (!state.hosted) localStorage.setItem("backtestDraft", JSON.stringify(formData($("#backtest-form"))));
    $("#backtest-log").textContent = "";
    $("#bt-insights").innerHTML = "";
    $("#bt-report-actions").hidden = true;
    $("#bt-progress").value = 0;
    $("#bt-date").textContent = "Starting";
    $("#backtest-value-chart").innerHTML = '<div class="chart-empty">Starting...</div>';
    state.charts.delete("#backtest-value-chart");
    setMetric("#bt-return", null);
    setMetric("#bt-value", payload.cash, money, false);
    setMetric("#bt-benchmark", null);
    $("#bt-trades").textContent = "0";
    $("#bt-run").textContent = "-";
    const {
      job_id
    } = await post("/api/backtests", payload);
    const panel = $("#backtest-value-chart").closest(".lab-results");
    if (state.view === "backtest" && panel.clientWidth) {
      panel.scrollIntoView({block: panel.clientHeight > innerHeight ? "start" : "nearest"});
    }
    state.backtestJob = job_id;
    sessionStorage.setItem(storageKey("backtestJob"), job_id);
    await watchBacktest(job_id);
  });
}
// Move the front of the plot, leaving each recorded price and date untouched.
// Only the just-revealed segment is animated, never the rest of the series.
function smoothPlotEdge(chart, fromSession, current, duration) {
  const head = chart.querySelector("[data-playhead]");
  if (!head?.animate || duration <= 0 || !fromSession) return;
  const svg = head.ownerSVGElement;
  const line = svg.querySelector("polyline").points;
  const end = line.getItem(line.numberOfItems - 1);
  const startX = line.getItem(0).x;
  const fromX = startX + (end.x - startX) * (fromSession - 1) / (current - 1);
  if (end.x <= fromX) return;
  const timing = {duration, easing: "linear"};
  // All shapes share one plot-space clip. CSS inset on a line is relative to
  // its own bounding box, which can be almost zero at the start of a run.
  const clip = document.createElementNS(svg.namespaceURI, "clipPath");
  clip.id = chart.id + "-reveal";
  const rect = document.createElementNS(svg.namespaceURI, "rect");
  rect.setAttribute("width", svg.viewBox.baseVal.width);
  rect.setAttribute("height", svg.viewBox.baseVal.height);
  clip.append(rect);
  svg.querySelector("defs").append(clip);
  for (const shape of svg.querySelectorAll("polyline, polygon")) {
    shape.setAttribute("clip-path", "url(#" + clip.id + ")");
  }
  const shift = x => `translateX(${x - svg.viewBox.baseVal.width}px)`;
  rect.animate([{transform: shift(fromX)}, {transform: shift(end.x + 1)}], timing);
  // Follow the original polyline even when several sessions arrived together.
  const path = [];
  for (let i = line.numberOfItems - 1; i >= 0; i--) {
    const pt = line.getItem(i);
    let x = pt.x, y = pt.y;
    if (x < fromX) {
      const next = line.getItem(i + 1);
      y += (next.y - y) * (fromX - x) / (next.x - x);
      x = fromX;
    }
    path.push({transform: `translate(${x-end.x}px,${y-end.y}px)`, offset: (x-fromX)/(end.x-fromX)});
    if (x <= fromX) break;
  }
  head.animate(path.reverse(), timing);
  svg.querySelector("[data-guide]").animate([{transform: `translateX(${fromX-end.x}px)`}, {transform: "none"}], timing);
}

function showSession(job, index, playback, duration) {
  const {points, timeline} = job;
  const point = points[index];
  const cash = timeline.starting_cash;
  const chart = $("#backtest-value-chart");
  if (chart.matches(":hover")) $("#chart-tooltip-layer").hidden = true;
  $("#bt-date").textContent = point.date;
  setMetric("#bt-value", point.total_value, money, false);
  setMetric("#bt-return", point.total_value / cash - 1);
  setMetric("#bt-benchmark", point.benchmark_value == null ? null : point.benchmark_value / cash - 1);
  $("#bt-trades").textContent = point.trades_executed;
  $("#bt-progress").value = 100 * point.session / timeline.sessions;
  renderPortfolioChart(points.slice(0, index + 1), [], "#backtest-value-chart", true, cash, timeline);
  smoothPlotEdge(chart, playback.displayed, point.session, duration);
  playback.displayed = point.session;
  playback.day = point.date;
}

// Poll independently of the speed setting. The display clock never advances
// beyond the latest completed session, even if a request is late.
async function followSessions(job, playback, pollInterval) {
  const {timeline, points} = job;
  const terminal = job.status !== "running";
  const deadline = performance.now() + pollInterval;
  const last = points.at(-1)?.session || 0;
  const stopped = job.cancel_requested || (terminal && job.status !== "completed");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const chart = $("#backtest-value-chart");
  // A resumed job may have finished hours ago. Exclude time before this viewer joined.
  const elapsed = Math.min(job.elapsed_seconds * 1000, performance.now() - playback.started);
  const msPerSession = last > 1 ? Math.max(1400 / (timeline.sessions - 1), elapsed / (last - 1)) : 0;
  do {
    const now = performance.now();
    const speed = playbackSpeed();
    const visible = !document.hidden && chart.clientWidth > 0;
    const step = playback.displayed ? Math.min(100, now - playback.time) : 0;
    playback.time = now;
    if (last > playback.displayed) {
      if (stopped || (speed === 1 && (reduced || !visible))) {
        playback.position = last;
      } else if (visible && msPerSession) {
        playback.position = Math.min(last, playback.position + step * speed / msPerSession);
      }
      const index = points.findLastIndex(p => p.session <= playback.position);
      if (index >= 0 && points[index].session > playback.displayed) {
        const duration = reduced || stopped || !visible || points[index].session === timeline.sessions ?
          0 : Math.min(160, Math.max(32, msPerSession / speed));
        showSession(job, index, playback, duration);
      }
    }
    // A job can finish computing long before the viewer reaches its last day.
    if (playback.events.length) {
      let due = 0;
      while (due < playback.events.length) {
        const event = playback.events[due];
        if (event.date ? event.date > playback.day : !(terminal && playback.displayed === last)) break;
        due++;
      }
      if (due) appendActivity("#backtest-log", playback.events.splice(0, due));
    }
    if (playback.displayed >= last || stopped) break;
    await sleep(visible ? 32 : 150);
  } while (terminal || performance.now() < deadline);
  if (!terminal) await sleep(Math.max(0, deadline - performance.now()));
}

async function watchBacktest(id) {
  state.backtestJob = id;
  $("#bt-cancel").hidden = false;
  $('#backtest-form button[type="submit"]').disabled = true;
  const started = performance.now();
  const playback = {position: 1, displayed: 0, started, time: started, day: "", events: []};
  let cursor = 0, terminal = false;
  try {
    while (true) {
      const {
        job
      } = await api("/api/backtest-jobs/" + id + "?after=" + cursor);
      cursor = job.cursor;
      $("#bt-status").textContent = job.cancel_requested && job.status === "running" ? "Cancelling" : job.status;
      $("#bt-elapsed").textContent = job.elapsed_seconds.toFixed(1) + "s";
      terminal = job.status !== "running";
      $("#bt-cancel").hidden = terminal;
      if (job.status === "completed" && job.latest?.completed_days > playback.displayed)
        $("#bt-status").textContent = "Playback";
      playback.events.push(...job.events.filter(e => ["trade", "market_regime", "strategy_switch", "model_fold", "research", "research_sync", "order_rejected"].includes(e.type)));
      await followSessions(job, playback, state.hosted ? 1000 : 350);
      $("#bt-status").textContent = job.cancel_requested && !terminal ? "Cancelling" : job.status;
      if (terminal) {
        if (job.status === "failed") throw new Error(job.error);
        if (job.status === "completed") {
          const result = job.result;
          $("#bt-run").textContent = result.run_id;
          setMetric("#bt-return", result.metrics.total_return);
          setMetric("#bt-value", result.metrics.end_value, money, false);
          $("#bt-insights").innerHTML = metric("Max drawdown", result.metrics.max_drawdown, pct, true) + metric("Sharpe", result.metrics.sharpe, fixed) + metric("Fees + slippage", (result.metrics.fees || 0) + (result.metrics.slippage || 0), money) + metric("Cash remaining", result.metrics.cash_pct);
          $("#bt-report-actions").hidden = false;
          $("#bt-open-report").onclick = () => openReport(result.run_id).catch(e => toast(e.message));
          $("#bt-open-portfolio").onclick = async () => {
            try {
              navigate("portfolio", false);
              await loadPortfolios();
              await selectPortfolio(result.portfolio_name);
            } catch (error) {
              toast(error.message);
            }
          };
          const report = await api("/api/backtests/" + result.run_id + "/report");
          renderPortfolioChart(report.equity, report.trades, "#backtest-value-chart", true, report.run.parameters?.starting_cash);
          toast("Backtest " + result.run_id + " saved.");
          await loadRuns();
        } else {
          toast("Backtest cancelled. No partial portfolio was saved.");
        }
        break;
      }
    }
  } catch (error) {
    $("#bt-status").textContent = terminal ? "Failed" : "Connection interrupted";
    throw error;
  } finally {
    if (terminal) {
      sessionStorage.removeItem(storageKey("backtestJob"));
      state.backtestJob = null;
    }
    $("#bt-cancel").hidden = terminal;
    $('#backtest-form button[type="submit"]').disabled = false;
    decorate();
  }
}
async function loadRuns() {
  const {
    backtests
  } = await api("/api/backtests?limit=500");
  state.runs = backtests;
  if (state.report && !backtests.some(r => r.id === state.report.run.id)) clearReport();
  const ids = new Set(backtests.map(r => r.id));
  for (const id of state.selectedRuns)
    if (!ids.has(id)) {
      state.selectedRuns.delete(id);
      clearComparison();
    }
  renderRuns();
}

function renderRuns() {
  const query = $("#runs-search").value.toLowerCase();
  const rows = state.runs.filter(r => (r.id + " " + r.strategy_name + " " + strategyName(r.strategy_name)).toLowerCase().includes(query));
  $("#runs-count").textContent = state.runs.length;
  table("runs", rows, r => {
    const s = r.result_summary;
    return '<tr><td><input type="checkbox" data-compare="' + r.id + '" ' + (state.selectedRuns.has(r.id) ? "checked" : "") + ' title="Compare run ' + r.id + '" aria-label="Compare run ' + r.id + '"></td><td><button class="symbol-button" data-report="' + r.id + '" title="Open report">#' + r.id + '</button></td><td><button class="symbol-button" data-report="' + r.id + '" title="Open performance report">' + esc(strategyName(r.strategy_name)) + '</button><small>' + esc(s.engine_version || "Legacy execution") + '</small></td><td>' + r.start_date + '<small>to ' + r.end_date + '</small></td><td class="' + sign(s.total_return) + '">' + pct(s.total_return) + '</td><td class="' + sign(s.max_drawdown) + '">' + pct(s.max_drawdown) + '</td><td>' + fixed(s.sharpe) + '</td><td>' + (s.trades_executed || 0) + '</td><td><button class="table-button danger" data-delete-run="' + r.id + '" title="Delete run summary" aria-label="Delete run summary">' + icon("trash-2") + '</button></td></tr>';
  });
}
function clearComparison() {
  $("#comparison").hidden = true;
  state.charts.delete("#comparison-chart");
}

function clearReport() {
  ++state.reportRequest;
  state.report = null;
  $("#run-report").hidden = true;
  state.charts.delete("#report-chart");
}

async function openReport(id) {
  clearReport();
  const request = state.reportRequest;
  navigate("runs", false);
  await loadRuns();
  if (request !== state.reportRequest) return;
  $("#report-chart").innerHTML = '<div class="chart-empty">Loading...</div>';
  state.charts.delete("#report-chart");
  const report = await api("/api/backtests/" + id + "/report");
  if (request !== state.reportRequest) return;
  $("#run-report").hidden = false;
  state.report = report;
  renderReport();
  $("#run-report").scrollIntoView({
    behavior: "smooth",
    block: "start"
  });
}

function renderReport(mode = "equity") {
  const report = state.report;
  if (!report) return;
  const {
    run,
    equity,
    trades
  } = report, s = run.result_summary;
  $("#report-id").textContent = "RUN #" + run.id + " / " + run.start_date + " TO " + run.end_date;
  $("#report-title").textContent = strategyName(run.strategy_name);
  $("#report-metrics").innerHTML = metric("Net return", s.total_return, pct, true) + metric("Benchmark", s.benchmark_total_return, pct, true) + metric("Excess return", s.excess_return, pct, true) + metric("Max drawdown", s.max_drawdown, pct, true) + metric("Sharpe", s.sharpe, fixed) + metric("Sortino", s.sortino, fixed) + metric("Annualized return", s.cagr, pct, true) + metric("Costs", (s.fees || 0) + (s.slippage || 0), money);
  $$("[data-report-chart]").forEach(el => el.classList.toggle("active", el.dataset.reportChart === mode));
  if (mode === "drawdown") {
    drawSeries("#report-chart", [{
      name: "Drawdown",
      color: color("danger"),
      points: equity.map(p => ({
        date: p.date,
        value: p.drawdown
      }))
    }], {
      percent: true,
      origin: 0,
      title: "Drawdown from peak"
    });
    $("#report-legend").innerHTML = '<span class="legend-item">Drawdown / starting capital included in peak</span>';
  } else {
    renderPortfolioChart(equity, trades, "#report-chart", true, run.parameters?.starting_cash);
    $("#report-legend").textContent = (s.benchmark_symbol || "Benchmark") + " uses buy and hold without trading costs.";
  }
  const reviews = s.regime_history || [];
  $("#regime-log").hidden = !reviews.length;
  $("#regime-rows").innerHTML = reviews.map(({date, regime, signals: f, mix, target_invested}) => {
    const share = value => value == null ? "—" : (value * 100).toFixed(1) + "%";
    const averages = [20, 50, 200].filter(n => f["above" + n]).join(", ") || "None";
    const allocation = Object.entries(mix).map(([name, weight]) => name + " " + share(weight)).join(" · ");
    const change = f.breadth_change == null ? "—" : (100 * f.breadth_change).toFixed(1) + " pp";
    const cells = [date, regime, averages, share(f.breadth), change, f.vix?.toFixed(1) ?? "—",
      share(f.realized), f.correlation?.toFixed(2) ?? "—", share(f.drawdown), share(f.recovery),
      share(1 - target_invested), allocation];
    return "<tr>" + cells.map(value => "<td>" + esc(value) + "</td>").join("") + "</tr>";
  }).join("");
  $("#monthly-returns").innerHTML = (s.monthly_returns || []).map(m => '<div class="month-cell ' + sign(m.return) + '"><small>' + esc(m.month) + '</small>' + pct(m.return) + '</div>').join("") || '<span class="muted">Not recorded for legacy runs</span>';
  $("#attribution").innerHTML = '<table><thead><tr><th>Symbol</th><th>P&amp;L</th><th>Contribution</th></tr></thead><tbody>' + (s.attribution || []).map(a => '<tr><td>' + esc(a.symbol) + '</td><td class="' + sign(a.total_pnl) + '">' + money(a.total_pnl) + '</td><td class="' + sign(a.contribution) + '">' + pct(a.contribution) + '</td></tr>').join("") + '</tbody></table>';
  const notes = [...(s.warnings || [])];
  if (!s.engine_version) notes.unshift("Legacy run: same-close execution and earlier metric definitions. Rerun to use the audited engine.");
  $("#report-warnings").innerHTML = notes.map(w => '<p class="notice">' + esc(w) + '</p>').join("");
  const execution = {
    engine: s.engine_version || "Legacy",
    execution: s.execution || "Same-close legacy model",
    accounting: s.accounting_reconciled ? "Reconciled" : "Not recorded",
    elapsed_seconds: s.elapsed_seconds,
    rejected_orders: s.rejected_orders,
    average_exposure: pct(s.average_exposure),
    sell_fill_win_rate: pct(s.win_rate),
    ...run.parameters
  };
  $("#report-parameters").innerHTML = Object.entries(execution).map(([key, value]) => '<dt>' + esc(key.replaceAll("_", " ")) + '</dt><dd>' + esc(Array.isArray(value) ? value.join(", ") : value ?? "-") + '</dd>').join("");
  $("#export-csv").href = "/api/backtests/" + run.id + "/export?format=csv";
  $("#export-json").href = "/api/backtests/" + run.id + "/export?format=json";
  decorate();
}
async function compareRuns() {
  const ids = [...state.selectedRuns];
  if (ids.length < 2 || ids.length > 4) throw new Error("Select two to four runs to compare.");
  const reports = await Promise.all(ids.map(id => api("/api/backtests/" + id + "/report")));
  if (ids.length !== state.selectedRuns.size || ids.some(id => !state.selectedRuns.has(id))) return;
  const first = reports[0].run;
  if (reports.some(r => r.run.start_date !== first.start_date || r.run.end_date !== first.end_date)) throw new Error("Choose runs with the same start and end dates for a fair comparison.");
  if (reports.some(r => !r.equity.length)) throw new Error("One selected run has no portfolio history.");
  if (reports.some(r => r.run.result_summary.engine_version !== first.result_summary.engine_version)) throw new Error("Legacy and current execution models differ. Rerun legacy tests before comparing.");
  if (reports.some(r => r.equity[0].date !== reports[0].equity[0].date ||
      r.equity.at(-1).date !== reports[0].equity.at(-1).date))
    throw new Error("These runs cover different first or last trading sessions. Choose matching coverage.");
  const calendars = reports.slice(1).map(r => new Set(r.equity.map(p => p.date)));
  const common = reports[0].equity.map(p => p.date).filter(d => calendars.every(days => days.has(d)));
  if (common.length < 2) throw new Error("The selected runs need overlapping trading sessions.");
  const dates = new Set(common);
  $("#comparison").hidden = false;
  $("#comparison-note").textContent = "Return from starting capital / shared sessions";
  drawSeries("#comparison-chart", reports.map((r, i) => ({
    name: "#" + r.run.id + " " + strategyName(r.run.strategy_name),
    color: seriesColor(i),
    points: r.equity.filter(p => dates.has(p.date)).map(p => ({
      date: p.date,
      value: p.return
    }))
  })), {
    percent: true,
    title: "Strategy return comparison"
  });
  $("#comparison-table").innerHTML = '<table><thead><tr><th>Run</th><th>Net return</th><th>Max drawdown</th><th>Sharpe</th><th>Fees + slippage</th><th>Cash</th></tr></thead><tbody>' + reports.map((r, i) => {
    const s = r.run.result_summary;
    return '<tr><td><span class="legend-swatch" style="background:' + seriesColor(i) + '"></span> #' + r.run.id + ' ' + esc(strategyName(r.run.strategy_name)) + '</td><td class="' + sign(s.total_return) + '">' + pct(s.total_return) + '</td><td class="negative">' + pct(s.max_drawdown) + '</td><td>' + fixed(s.sharpe) + '</td><td>' + money((s.fees || 0) + (s.slippage || 0)) + '</td><td>' + pct(s.cash_pct) + '</td></tr>';
  }).join("") + '</tbody></table>';
  $("#comparison").scrollIntoView({
    behavior: "smooth",
    block: "start"
  });
}

let eventRequest = 0, eventRows = [];
function eventPanel(active) {
  history.replaceState(null, "", active ? "#events" : "#backtest");
  $("#event-panel").hidden = !active;
  $("#portfolio-panel").hidden = active;
  for (const tab of $$("#lab-switch button")) {
    const selected = (tab.id === "event-tab") === active;
    tab.classList.toggle("active", selected);
    tab.setAttribute("aria-pressed", String(selected));
  }
  if (active) return compareEvents();
  requestAnimationFrame(redrawCharts);
}

async function compareEvents() {
  const id = ++eventRequest, form = $("#event-form"), output = $("#event-results");
  const mode = form.elements.mode.value, minute = mode === "minute", forward = mode === "forward";
  for (const label of $$("#event-form [data-modes]")) {
    label.hidden = !label.dataset.modes.split(" ").includes(mode) ||
      (label.id === "beat-filter" && forward && form.elements.signal.value !== "eps");
    label.querySelector("input,select").disabled = label.hidden;
  }
  const params = formData(form);
  $("#event-title").textContent = form.elements.mode.selectedOptions[0].textContent;
  $("#event-method").textContent = {
    earnings: "Reported EPS minus the quoted estimate, divided by the larger of $0.10 or the absolute estimate. Compare qualifying surprises before and after market filters.",
    language: "Positive scores from a locally trained word and phrase classifier. Each month uses only completed five-session outcomes from prior sessions. The holding time changes evaluation, not training.",
    forward: "Observations received by 6 pm ET are locked before the next open. Initial backlog and stale stories are excluded. Entry delays use observed minute prices relative to 9:30. Exits use the daily open.",
    minute: "Buy at the selected minute and sell at 10 am ET. Compare with 9:30 entries on the same stock-days. Drift measures entry price change from 9:30. Bar opens approximate fills and exclude queue effects."
  }[mode] + (minute || forward ? "" : " Historical signals wait two calendar days, then trade after the decision session at the next open. Revisions and survivorship can bias results.");
  $("#event-download").disabled = true;
  output.textContent = "Comparing events…";
  if (!form.checkValidity()) {
    output.textContent = "Check the filter values to update results.";
    return;
  }
  try {
    const data = await post("/api/event-study", params);
    if (id !== eventRequest) return;
    const {meta, baseline, result, details} = data;
    eventRows = details;
    $("#event-download").disabled = !details.length;
    const info = meta.checked ? `Last collection ${new Date(meta.checked).toLocaleString()} · ${meta.observations} linked stories · ${meta.fresh} fresh · ${meta.locked} locked signals` : "";
    const status = meta.checked ? `<p class="hint">${esc(info)}${meta.errors.length ? " · " + esc(meta.errors.join(", ")) : ""}</p>` : "";
    const range = data.coverage ? `${data.first} – ${data.last} · ${data.coverage} stock-days` : "";
    const missing = (minute || forward) && !meta.checked ? "No collector data in this workspace. Historical studies remain available." :
      forward && !meta.locked ? "Waiting for the first eligible session. No trades have been scored." :
      "No matching events. Clear the ticker, widen the dates or relax the filters.";
    const summary = (name, stats) => `<tr><td>${name}</td><td>${stats.n} / ${stats.selected}</td><td>${pct(stats.stock)}</td><td>${pct(stats.excess)}</td><td>${stats.wins == null ? "–" : (100*stats.wins).toFixed(1)+"%"}</td></tr>`;
    const signal = minute ? "Drift" : mode === "language" ? "Score" : params.signal === "tone" ? "Tone" : "EPS gap";
    output.innerHTML = status + (range ? `<p class="badge">${esc(range)}</p>` : "") +
      (data.coverage ? `<div class="table-wrap"><table><thead><tr><th>Rule</th><th>Settled / selected</th><th>Mean net</th><th>vs SPY</th><th>Beat SPY</th></tr></thead>
      <tbody>${summary(minute ? "9:30 entry" : "Signal only", baseline)}${summary(minute ? "Chosen entry" : "With filters", result)}</tbody></table></div>
      <p class="hint">Each stock-day counts equally. Net returns subtract ${Number(params.bps)*2} bp round trip. Excess returns subtract SPY over the same interval. Overlapping events do not represent a portfolio.</p>` : "") +
      (details.length ? `<div class="panel-head"><h3>Selected events</h3><span>Latest ${Math.min(20,details.length)} of ${details.length}</span></div>
      <div class="table-wrap tall"><table><thead><tr><th>Day</th><th>Ticker</th><th>${signal}</th><th>Net</th><th>vs SPY</th></tr></thead>
      <tbody>${details.slice(0,20).map(r => `<tr><td>${esc(r.day)}</td><td>${esc(r.symbol)}</td><td>${r.signal == null ? "–" : ["Score","Tone"].includes(signal) ? r.signal.toFixed(4) : pct(r.signal)}</td><td>${r.net == null ? (r.status === "missing bar" ? "Missing bar" : "Pending") : pct(r.net)}</td><td>${pct(r.edge)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="notice">${missing}</p>`);
  } catch (error) {
    if (id === eventRequest) output.textContent = error.message;
  }
}

function exportEvents() {
  if (!eventRows.length) return;
  const rows = [Object.keys(eventRows[0]), ...eventRows.map(r => Object.values(r))];
  const url = URL.createObjectURL(new Blob([rows.map(row => row.join(",")).join("\n")], {type:"text/csv"}));
  const a = document.createElement("a");
  a.href = url;
  a.download = "events-" + $("#event-form").elements.mode.value + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const button = $("#theme-toggle");
  const label = theme === "dark" ? "Light mode" : "Dark mode";
  button.innerHTML = icon(theme === "dark" ? "sun" : "moon");
  button.title = "Switch to " + label.toLowerCase();
  button.setAttribute("aria-label", button.title);
  decorate();
}

const playbackSpeeds = [0.05, 0.1, 0.2, 0.5, 1];

function playbackSpeed() {
  return playbackSpeeds[$("#bt-speed").valueAsNumber];
}

function updateSpeedLabel() {
  const label = playbackSpeed() + "×";
  $("#bt-speed-value").value = label;
  $("#bt-speed").setAttribute("aria-valuetext", label);
  $$(".speed-labels span").forEach((el, i) => el.classList.toggle("selected", i === $("#bt-speed").valueAsNumber));
}

function bindActions() {
  const speed = $("#bt-speed");
  const saved = playbackSpeeds.indexOf(Number(localStorage.getItem("playbackSpeed")));
  if (saved >= 0) speed.value = saved;
  updateSpeedLabel();
  on("#bt-speed", "input", () => {
    updateSpeedLabel();
    localStorage.setItem("playbackSpeed", String(playbackSpeed()));
  });
  on("#start-baseline", "click", () => {
    if (!state.catalog.length) return toast("Strategies are loading. Try again in a moment.");
    setStrategy("buy-and-hold", true, {symbols: "SPY", benchmark: "SPY"});
    $("#backtest-form button[type=submit]").focus();
    toast("SPY baseline ready. Your dates, starting cash and costs are unchanged.");
  });
  on("#event-tab", "click", () => eventPanel(true));
  on("#portfolio-tab", "click", () => eventPanel(false));
  on("#event-form", "submit", e => { e.preventDefault(); return compareEvents(); });
  on("#event-form", "change", compareEvents);
  on("#event-form", "input", () => {
    eventRequest++;
    $("#event-download").disabled = true;
    $("#event-results").textContent = "Run comparison to apply changes.";
  });
  on("#event-reset", "click", () => {
    const form = $("#event-form"), mode = form.elements.mode.value;
    form.reset();
    form.elements.mode.value = mode;
    return compareEvents();
  });
  on("#event-download", "click", exportEvents);
  document.addEventListener("click", async event => {
    const el = event.target.closest("button,[data-portfolio],a.brand");
    if (!el) return;
    try {
      if (el.matches("a.brand")) {
        event.preventDefault();
        navigate("overview");
        return;
      }
      if (el.dataset.view || el.dataset.go) {
        navigate(el.dataset.view || el.dataset.go);
        return;
      }
      if (el.dataset.preset) {
        setStrategy(el.dataset.preset, true);
        navigate("backtest", false);
        $("#backtest-form").scrollIntoView({
          block: "start",
          behavior: "smooth"
        });
        return;
      }
      if (el.dataset.syncSelection) {
        const payload = backtestPayload();
        const check = await post("/api/backtests/preflight", payload);
        const form = $("#sync-form");
        form.elements.symbols.value = check.requested_symbols.join(" ");
        const from = new Date(payload.from + "T12:00:00Z");
        from.setUTCDate(from.getUTCDate() - Math.max(370, (Math.max(check.warmup_sessions ?? (check.parameters.lookback_days || check.parameters.long_window || 0), check.parameters.volatility_days || 0, check.parameters.market_window || 0)) * 2));
        form.elements.from.value = from.toISOString().slice(0, 10);
        form.elements.to.value = payload.to;
        form.elements.all.checked = false;
        navigate("market", false);
        $("#sync-form").scrollIntoView({
          block: "center"
        });
        return;
      }
      if (el.dataset.report) {
        await openReport(Number(el.dataset.report));
        return;
      }
      if (el.dataset.reportChart) {
        renderReport(el.dataset.reportChart);
        return;
      }
      if (el.dataset.plot) {
        navigate("market", false);
        const form = $("#bars-form");
        form.elements.symbol.value = el.dataset.plot;
        const f = formData(form);
        await plotSelection(f);
        return;
      }
      if (el.dataset.page) {
        const t = state.tables[el.dataset.table];
        t.page = Number(el.dataset.page);
        t.redraw();
        return;
      }
      if (el.dataset.sortTable) {
        const t = state.tables[el.dataset.sortTable];
        if (!t) return;
        const key = el.dataset.sortKey;
        t.sort = {
          key,
          direction: t.sort?.key === key && t.sort.direction === "asc" ? "desc" : "asc"
        };
        t.page = 1;
        t.redraw();
        return;
      }
      if (el.dataset.removeSymbol) {
        if (!await confirmDelete("Deactivate " + el.dataset.removeSymbol + "? Stored prices and trades will be retained.")) return;
        await api("/api/universe/" + encodeURIComponent(el.dataset.removeSymbol), {
          method: "DELETE"
        });
        await loadUniverse();
        return;
      }
      if (el.dataset.deleteRun) {
        if (!await confirmDelete("Delete run #" + el.dataset.deleteRun + "? Its portfolio and trade ledger will be retained.")) return;
        await api("/api/backtests/" + el.dataset.deleteRun, {
          method: "DELETE"
        });
        if (!state.report || state.report.run.id === Number(el.dataset.deleteRun)) clearReport();
        await loadRuns();
        return;
      }
      if (el.dataset.deletePortfolio) {
        if (!await confirmDelete("Delete " + el.dataset.deletePortfolio + ", its trades, and any linked backtest reports? This cannot be undone.")) return;
        await api("/api/portfolios/" + encodeURIComponent(el.dataset.deletePortfolio), {
          method: "DELETE"
        });
        if (state.selectedPortfolio === el.dataset.deletePortfolio) {
          ++state.loadedPortfolio;
          state.selectedPortfolio = "";
          $("#selected-portfolio").textContent = "None selected";
          for (const form of ["#trade-form", "#valuation-form"]) $(form).elements.portfolio.value = "";
          state.holdings = [];
          state.trades = [];
          renderHoldings();
          renderTrades();
          for (const id of ["cash", "market", "total", "realized", "unrealized"]) setMetric("#metric-" + id, null, money, false);
          state.charts.delete("#portfolio-value-chart");
          $("#portfolio-value-chart").innerHTML = '<div class="chart-empty">Select a portfolio</div>';
        }
        await Promise.all([loadPortfolios(), loadRuns()]);
        return;
      }
      if (el.dataset.portfolio) await selectPortfolio(el.dataset.portfolio);
    } catch (error) {
      toast(error.message);
    }
  });
  document.addEventListener("change", event => {
    const el = event.target;
    if (el.dataset.pageSize) {
      const t = state.tables[el.dataset.pageSize];
      t.size = Number(el.value);
      t.page = 1;
      t.redraw();
    }
    if (el.dataset.compare) {
      clearComparison();
      const id = Number(el.dataset.compare);
      if (el.checked) state.selectedRuns.add(id);
      else state.selectedRuns.delete(id);
    }
  });
  on("#universe-search", "input", () => {
    if (state.tables.universe) state.tables.universe.page = 1;
    renderUniverse();
  });
  on("#runs-search", "input", () => {
    if (state.tables.runs) state.tables.runs.page = 1;
    renderRuns();
  });
  for (const button of $$("[data-study]")) button.onclick = () => loadStudy(button.dataset.study);
  on("#strategy-select", "change", e => {
    const current = state.catalog.find(s => s.id === state.lastStrategy);
    const useDefault = $("#lab-symbols").value.trim() === (current?.defaults.symbols || "@liquid100");
    setStrategy(e.target.value, useDefault);
  });
  $("#backtest-form").addEventListener("invalid", event => {
    const section = event.target.closest("details");
    if (section) section.open = true;
  }, true);
  on("#backtest-form", "input", () => {
    $("#preflight-result").replaceChildren();
    describeSelection();
  });
  for (const button of $$("[data-selector]")) button.onclick = () => {
    $("#lab-symbols").value = button.dataset.selector;
    $("#lab-symbols").dispatchEvent(new Event("input", {bubbles: true}));
    if ($("#selection-info").classList.contains("negative")) $("#ranking-tools").open = true;
  };
  on("#ranking-dates", "change", e => {
    if (!e.target.value) return;
    const form = $("#backtest-form");
    form.elements.from.value = e.target.value;
    form.elements.from.dispatchEvent(new Event("input", {bubbles: true}));
    e.target.value = "";
    if (form.elements.to.value <= form.elements.from.value) toast("Choose an end date after the new start date.");
  });
  on("#import-rankings", "click", () => $("#ranking-file").click());
  on("#ranking-file", "change", async e => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    if (file.size > (state.hosted ? 65536 : 1048576)) throw new Error("File too large. Use market cap-import for larger files.");
    const result = await post("/api/market/caps/import", JSON.parse(await file.text()));
    await loadRankings();
    toast("Imported " + result.snapshots + " snapshots and " + result.listings + " listing records.");
  });
  on("#refresh-all", "click", () => refreshCurrent());
  on("#help-open", "click", () => $("#help-dialog").showModal());
  on("#help-close", "click", () => $("#help-dialog").close());
  on("#theme-toggle", "click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    localStorage.setItem("theme", next);
    applyTheme(next);
    redrawCharts();
  });
  on("#bars-form", "submit", async e => {
    e.preventDefault();
    const d = formData(e.target);
    await withBusy(e.submitter, () => plotSelection(d));
  });
  on("#add-symbol-form", "submit", async e => {
    e.preventDefault();
    await withBusy(e.submitter, async () => {
      const added = await post("/api/universe", formData(e.target));
      e.target.reset();
      await loadUniverse();
      toast("Symbol added.");
      await ensurePrices([added.symbol], dateAgo(2), today());
    });
  });
  on("#cap-refresh", "click", e => withBusy(e.currentTarget, async () => {
    await post("/api/market/caps/refresh", {});
    await Promise.all([loadUniverse(), loadRankings()]);
    toast("Market caps refreshed.");
  }));
  on("#expand-universe-form", "submit", async e => {
    e.preventDefault();
    await withBusy(e.submitter, async () => {
      const result = await post("/api/universe/expand", formData(e.target));
      await loadUniverse();
      toast(result.added + " symbols added; " + result.active + " active. Price history downloads separately.");
    });
  });
  on("#sync-form", "submit", async e => {
    e.preventDefault();
    const d = formData(e.target);
    await withBusy(e.submitter, () => startSync({
      ...d,
      all: d.all === "on",
      force: d.force === "on",
      symbols: parseSymbols(d.symbols)
    }));
  });
  on("#starter-form", "submit", async e => {
    e.preventDefault();
    const d = formData(e.target);
    for (const symbol of ["SPY", "QQQ", "TLT", "GLD"]) await post("/api/universe", {
      symbol,
      asset_type: "etf"
    });
    const form = $("#sync-form");
    form.elements.symbols.value = "SPY QQQ TLT GLD";
    form.elements.from.value = d.from;
    form.elements.to.value = d.to;
    navigate("market", false);
    await withBusy(e.submitter, () => startSync({
      ...d,
      symbols: ["SPY", "QQQ", "TLT", "GLD"]
    }));
  });
  on("#sync-cancel", "click", () => state.syncJob ? post("/api/market-sync-jobs/" + state.syncJob + "/cancel") : null);
  on("#bt-cancel", "click", () => state.backtestJob ? post("/api/backtest-jobs/" + state.backtestJob + "/cancel") : null);
  on("#check-data", "click", e => withBusy(e.currentTarget, checkData));
  on("#backtest-form", "submit", runBacktest);
  on("#portfolio-create-form", "submit", async e => {
    e.preventDefault();
    const d = formData(e.target);
    await withBusy(e.submitter, async () => {
      await post("/api/portfolios", d);
      await loadPortfolios();
      await selectPortfolio(d.name.trim());
      toast("Portfolio created.");
    });
  });
  on("#trade-form", "submit", async e => {
    e.preventDefault();
    const d = formData(e.target);
    await withBusy(e.submitter, async () => {
      const updated = await ensurePrices([d.symbol], d.date, d.date);
      if (updated === false) throw new Error("Price check interrupted. Trade not placed.");
      await post("/api/portfolios/" + encodeURIComponent(d.portfolio) + "/trades", d);
      await selectPortfolio(d.portfolio, d.date);
      toast("Trade recorded.");
    });
  });
  on("#valuation-form", "submit", async e => {
    e.preventDefault();
    const d = formData(e.target);
    await withBusy(e.submitter, () => selectPortfolio(d.portfolio, d.date));
  });
  on("#compare-runs", "click", e => withBusy(e.currentTarget, compareRuns));
  on("#rerun", "click", () => {
    if (!state.report) return;
    const r = state.report.run;
    setStrategy(r.strategy_name, true, {
      risk_free_rate: 0,
      ...r.parameters,
      symbols: r.result_summary.selector || r.parameters.symbols,
      from: r.start_date,
      to: r.end_date,
      cash: r.parameters.starting_cash,
      benchmark: r.parameters.benchmark_symbol
    });
    navigate("backtest", false);
  });
  let resizeTimer;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(redrawCharts, 120);
  });
  window.addEventListener("hashchange", () => navigate(location.hash.slice(1)));
}
async function init() {
  applyTheme(localStorage.getItem("theme") || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"));
  $$("#backtest-form [data-param] input, #backtest-form details input").forEach(input => {
    const hint = document.createElement("small");
    hint.textContent = input.title;
    input.after(hint);
  });
  const lastYear = new Date().getFullYear() - 1;
  $$('input[type="date"]').forEach(input => {
    if (input.closest("#event-form")) return;
    input.value = input.name === "from" ? lastYear + "-01-01" : input.name === "to" ? lastYear + "-12-31" : today();
  });
  $('#starter-form input[name="from"]').value = (lastYear - 1) + "-01-01";
  bindActions();
  $("#session-dialog").addEventListener("cancel", event => event.preventDefault());
  decorate();
  navigate(location.hash.slice(1) || "overview", false);
  try {
    const health = await api("/api/health");
    if (health.hosted) {
      const session = await api("/api/session");
      state.hosted = true;
      state.storageKey = session.workspace;
      $("#account-label").textContent = session.label;
      $("#account-controls").hidden = false;
      $(".local-label").textContent = "PRIVATE SIMULATION";
      $("#account-logout").onclick = clearHostedSession;
    } else {
      const collectOnOpen = () => post("/api/articles/open").catch(error => toast(error.message));
      collectOnOpen();
      window.addEventListener("pageshow", event => {
        if (event.persisted) collectOnOpen();
      });
    }
    $("#db-path").textContent = health.db.split(/[\\/]/).pop();
    $("#db-path").title = health.db;
    $("#status-text").textContent = "Connected";
    $("#status-dot").classList.add("ok");
    await loadStrategies();
    await loadRankings();
    try {
      const draft = state.hosted ? null : JSON.parse(localStorage.getItem("backtestDraft") || "null");
      if (draft) setStrategy(draft.strategy, false, draft);
    } catch {}
    const results = await Promise.allSettled([loadOverview(), loadUniverse(), loadPortfolios(), loadRuns()]);
    results.forEach(r => {
      if (r.status === "rejected") toast(r.reason.message);
    });
    const data = state.overview;
    if (data?.last_date) {
      const form = $("#bars-form");
      form.elements.to.value = data.last_date;
      form.elements.from.value = data.last_date.slice(0, 4) + "-01-01";
      if (state.view === "market") {
        const d = formData(form);
        await loadBars(d.symbol, d.from, d.to, d.metric);
      }
    }
    const bt = sessionStorage.getItem(storageKey("backtestJob")),
      sync = sessionStorage.getItem(storageKey("syncJob"));
    if (bt) watchBacktest(bt).catch(e => {
      toast(e.message);
      if (e.message.includes("not found")) {
        sessionStorage.removeItem(storageKey("backtestJob"));
        state.backtestJob = null;
        $("#bt-cancel").hidden = true;
      }
    });
    window.addEventListener("online", checkPrices);
    const refreshEvents = () => {
      const form = $("#event-form");
      if (!document.hidden && state.view === "backtest" && !$("#event-panel").hidden &&
          ["minute", "forward"].includes(form.elements.mode.value) && !form.contains(document.activeElement)) {
        compareEvents();
      }
    };
    setInterval(refreshEvents, 15 * 60 * 1000);
    document.addEventListener("visibilitychange", () => {
      refreshEvents();
      if (!document.hidden) checkPrices();
    });
    if (!sync) checkPrices();
    if (sync) watchSync(sync).catch(e => {
      toast(e.message);
      if (e.message.includes("not found")) {
        sessionStorage.removeItem(storageKey("syncJob"));
        state.syncJob = null;
        $("#sync-cancel").hidden = true;
      }
    }).finally(checkPrices);
  } catch (error) {
    $("#status-text").textContent = "Unavailable";
    toast(error.message);
  }
  decorate();
}
init();
