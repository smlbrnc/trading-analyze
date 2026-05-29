const DEFAULT_WALLET = "0xe0229e10a858860218b6132f4234602c47bd6603";

const PRESETS = {
  "5m": 5 * 60,
  "15m": 15 * 60,
  "30m": 30 * 60,
  "1h": 60 * 60,
  "3h": 3 * 60 * 60,
  "6h": 6 * 60 * 60,
  "12h": 12 * 60 * 60,
  "24h": 24 * 60 * 60,
};

const PRESET_LABELS = {
  "5m": "5 dk",
  "15m": "15 dk",
  "30m": "30 dk",
  "1h": "1 saat",
  "3h": "3 saat",
  "6h": "6 saat",
  "12h": "12 saat",
  "24h": "24 saat",
};

let selectedPreset = "1h";
let result = null;
let loading = false;

const $ = (sel) => document.querySelector(sel);

function formatTs(ts) {
  return new Date(ts * 1000).toLocaleString("tr-TR", {
    dateStyle: "medium",
    timeStyle: "medium",
  });
}

function getTimeRange() {
  const endTime = Math.floor(Date.now() / 1000);
  if (selectedPreset !== "custom") {
    return { startTime: endTime - PRESETS[selectedPreset], endTime };
  }
  const hours = parseFloat($("#hoursAgo").value) || 0;
  return { startTime: endTime - Math.floor(hours * 3600), endTime };
}

function updateTimePreview() {
  const { startTime, endTime } = getTimeRange();
  $("#timePreview").textContent = `${formatTs(startTime)} → ${formatTs(endTime)}`;
}

function renderPresets() {
  const grid = $("#presetGrid");
  grid.innerHTML = "";

  Object.keys(PRESET_LABELS).forEach((key) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `chip${selectedPreset === key ? " active" : ""}`;
    btn.textContent = PRESET_LABELS[key];
    btn.onclick = () => {
      selectedPreset = key;
      $("#customRange").classList.add("hidden");
      renderPresets();
      updateTimePreview();
    };
    grid.appendChild(btn);
  });

  const customBtn = document.createElement("button");
  customBtn.type = "button";
  customBtn.className = `chip full${selectedPreset === "custom" ? " active" : ""}`;
  customBtn.textContent = "Özel aralık";
  customBtn.onclick = () => {
    selectedPreset = "custom";
    $("#customRange").classList.remove("hidden");
    renderPresets();
    updateTimePreview();
  };
  grid.appendChild(customBtn);
}

function formatPnl(value, resolved) {
  const sign = value >= 0 ? "+" : "-";
  const suffix = resolved ? "" : " ~";
  return {
    text: `${sign}$${Math.abs(value).toFixed(2)}${suffix}`,
    cls: resolved ? (value >= 0 ? "positive" : "negative") : "estimated",
  };
}

function setLoading(isLoading) {
  loading = isLoading;
  const label = isLoading
    ? '<span class="spinner"></span> Yükleniyor...'
    : "Trade'leri Getir";

  ["#fetchBtn", "#fetchBtnMobile"].forEach((sel) => {
    const btn = $(sel);
    if (!btn) return;
    btn.disabled = isLoading;
    btn.innerHTML = label;
  });
}

function buildFilename(slug) {
  const wallet = result?.wallet || $("#wallet").value.trim();
  const slugPart = slug ? `_${slug}` : "";
  return `polymarket_trades_${wallet.slice(0, 8)}${slugPart}_${Date.now()}.json`;
}

function downloadJson(data, slug) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = buildFilename(slug);
  a.click();
  URL.revokeObjectURL(url);
}

function buildExportPayload(trades, slug) {
  const sortedTrades = sortTradesDesc(trades);
  const slugStats = slug
    ? { [slug]: result?.slugStats?.[slug] }
    : result?.slugStats;

  return {
    exportedAt: new Date().toISOString(),
    wallet: result.wallet,
    filters: { ...result.filters, marketSlug: slug || result.filters.marketSlug || null },
    totalCount: sortedTrades.length,
    totalPnl: slug ? (result?.slugStats?.[slug]?.pnl ?? 0) : (result?.totalPnl ?? 0),
    slugStats,
    trades: sortedTrades,
  };
}

function sortTradesDesc(trades) {
  return [...trades].sort((a, b) => (b.timestamp || 0) - (a.timestamp || 0));
}

function getSlugGroups(trades, slugStats) {
  const latestBySlug = new Map();
  trades.forEach((t) => {
    const slug = t.slug || "(bilinmeyen)";
    const ts = t.timestamp || 0;
    if (!latestBySlug.has(slug) || ts > latestBySlug.get(slug)) {
      latestBySlug.set(slug, ts);
    }
  });

  const sortByLatest = (groups) =>
    groups.sort((a, b) => (b.lastTradeAt || 0) - (a.lastTradeAt || 0));

  const groups = Object.values(slugStats || {}).map((g) => ({
    ...g,
    lastTradeAt: g.lastTradeAt ?? latestBySlug.get(g.slug) ?? 0,
  }));

  if (groups.length) return sortByLatest(groups);

  const map = new Map();
  trades.forEach((t) => {
    const slug = t.slug || "(bilinmeyen)";
    if (!map.has(slug)) {
      map.set(slug, {
        slug,
        title: t.title || "",
        tradeCount: 0,
        buys: 0,
        sells: 0,
        volume: 0,
        pnl: 0,
        resolved: false,
        winner: null,
        lastTradeAt: 0,
      });
    }
    const g = map.get(slug);
    g.tradeCount += 1;
    g.volume += t.usdcSize || 0;
    g.lastTradeAt = Math.max(g.lastTradeAt, t.timestamp || 0);
    if (t.side === "BUY") g.buys += 1;
    else if (t.side === "SELL") g.sells += 1;
  });
  return sortByLatest(Array.from(map.values()));
}

function renderSlugCards(trades, slugStats) {
  const list = $("#slugList");
  list.innerHTML = "";

  getSlugGroups(trades, slugStats).forEach((g) => {
    const pnl = formatPnl(g.pnl || 0, g.resolved);
    const card = document.createElement("article");
    card.className = "slug-card";

    card.innerHTML = `
      <div class="slug-card-main">
        <div class="slug-card-top">
          <div class="slug-name" title="${escapeHtml(g.slug)}">${escapeHtml(g.slug)}</div>
          ${g.resolved && g.winner ? `<span class="winner-tag">${escapeHtml(g.winner)}</span>` : ""}
        </div>
        <div class="slug-market-title" title="${escapeHtml(g.title || "-")}">${escapeHtml(g.title || "-")}</div>
      </div>
      <div class="slug-card-stats">
        <span class="slug-stat"><span class="slug-stat-label">Trade</span><span class="slug-stat-value">${g.tradeCount}</span></span>
        <span class="slug-stat"><span class="slug-stat-label">B/S</span><span class="slug-stat-value">${g.buys}/${g.sells}</span></span>
        <span class="slug-stat"><span class="slug-stat-label">Hacim</span><span class="slug-stat-value">$${(g.volume || 0).toFixed(2)}</span></span>
        <span class="slug-stat"><span class="slug-stat-label">PnL</span><span class="slug-stat-value ${pnl.cls}" title="${g.resolved ? "Gerçekleşmiş" : "Tahmini"}">${pnl.text}</span></span>
      </div>
      <div class="slug-card-action">
        <button type="button" class="btn btn-outline btn-sm btn-download-slug" aria-label="JSON indir">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
            <path d="M12 3v12m0 0l4-4m-4 4L8 11"/><path d="M4 17v2a2 2 0 002 2h12a2 2 0 002-2v-2"/>
          </svg>
          <span class="btn-label-dl">İndir</span>
        </button>
      </div>
    `;

    const slugTrades = sortTradesDesc(trades.filter((t) => (t.slug || "(bilinmeyen)") === g.slug));
    card.querySelector(".btn-download-slug").onclick = () =>
      downloadJson(buildExportPayload(slugTrades, g.slug), g.slug);

    list.appendChild(card);
  });
}

function renderTradeTable(trades) {
  const tbody = $("#tradeTable");
  tbody.innerHTML = "";

  sortTradesDesc(trades).slice(0, 100).forEach((t) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td class="mono">${formatTs(t.timestamp)}</td>
      <td title="${escapeHtml(t.title || "")}">${escapeHtml(t.slug || "-")}</td>
      <td><span class="badge ${t.side === "BUY" ? "badge-buy" : "badge-sell"}">${t.side}</span></td>
      <td>${escapeHtml(t.outcome || "-")}</td>
      <td class="mono">${(t.price ?? 0).toFixed(4)}</td>
      <td class="mono">${t.size ?? "-"}</td>
      <td class="mono">$${(t.usdcSize ?? 0).toFixed(2)}</td>
    `;
    tbody.appendChild(tr);
  });

  const note = $("#tableNote");
  if (trades.length > 100) {
    note.textContent = `İlk 100 kayıt gösteriliyor. Tüm ${trades.length} kayıt JSON indirmede yer alır.`;
    note.classList.remove("hidden");
  } else {
    note.classList.add("hidden");
  }
}

function escapeHtml(str) {
  const d = document.createElement("div");
  d.textContent = str;
  return d.innerHTML;
}

function renderResults(data) {
  result = data;
  $("#emptyState").classList.add("hidden");
  $("#results").classList.remove("hidden");

  const trades = data.trades || [];
  const slugFilter = $("#marketSlug").value.trim();
  const hasSlugFilter = Boolean(slugFilter);

  $("#resultCount").textContent = hasSlugFilter
    ? `${data.totalCount} trade · ${slugFilter}`
    : `${data.totalCount} trade · ${new Set(trades.map((t) => t.slug)).size} market`;

  const buys = trades.filter((t) => t.side === "BUY").length;
  const sells = trades.filter((t) => t.side === "SELL").length;
  const volume = trades.reduce((s, t) => s + (t.usdcSize || 0), 0);
  const markets = new Set(trades.map((t) => t.slug)).size;

  const slugStat = hasSlugFilter
    ? (data.slugStats?.[slugFilter] || Object.values(data.slugStats || {})[0])
    : null;
  const displayPnl = slugStat?.pnl ?? (data.totalPnl ?? 0);
  const pnlResolved = hasSlugFilter
    ? Boolean(slugStat?.resolved)
    : Object.values(data.slugStats || {}).every((s) => s.resolved);

  $("#statBuys").textContent = buys;
  $("#statSells").textContent = sells;
  $("#statVolume").textContent = `$${volume.toFixed(2)}`;

  const pnl = formatPnl(displayPnl, pnlResolved);
  const statPnl = $("#statPnl");
  statPnl.textContent = pnl.text;
  statPnl.className = `stat-value ${pnl.cls}`;
  statPnl.title = pnlResolved ? "Gerçekleşmiş PnL" : "Tahmini PnL";

  $("#statMarkets").textContent = markets;

  if (hasSlugFilter) {
    $("#slugListSection").classList.add("hidden");
    $("#tradeTableSection").classList.remove("hidden");
    $("#downloadBtnText").textContent = "JSON İndir";
    renderTradeTable(trades);
  } else {
    const groups = getSlugGroups(trades, data.slugStats);
    $("#slugCount").textContent = groups.length;
    $("#slugListSection").classList.remove("hidden");
    $("#tradeTableSection").classList.add("hidden");
    $("#downloadBtnText").textContent = "Tümünü İndir";
    renderSlugCards(trades, data.slugStats);
  }

  if (window.innerWidth < 900) {
    $("#results").scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

async function fetchTrades() {
  if (loading) return;

  const wallet = $("#wallet").value.trim();
  if (!wallet) return;

  const { startTime, endTime } = getTimeRange();
  const marketSlug = $("#marketSlug").value.trim();
  const side = $("#side").value;

  $("#errorBox").classList.add("hidden");
  setLoading(true);

  try {
    const params = new URLSearchParams({ wallet, startTime, endTime });
    if (marketSlug) params.set("marketSlug", marketSlug);
    if (side) params.set("side", side);

    const res = await fetch(`/api/trades?${params}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "İstek başarısız");

    renderResults(data);
  } catch (err) {
    $("#errorBox").textContent = err.message;
    $("#errorBox").classList.remove("hidden");
    $("#results").classList.add("hidden");
    $("#emptyState").classList.remove("hidden");
  } finally {
    setLoading(false);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  $("#wallet").value = DEFAULT_WALLET;
  renderPresets();
  updateTimePreview();

  $("#hoursAgo").addEventListener("input", updateTimePreview);
  $("#fetchBtn").addEventListener("click", fetchTrades);
  $("#fetchBtnMobile").addEventListener("click", fetchTrades);
  $("#downloadBtn").addEventListener("click", () => {
    if (result) downloadJson(buildExportPayload(result.trades), null);
  });
});
