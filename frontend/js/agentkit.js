// Shared helpers for the agent pages: fetch, toast, small SVG charts. Pure functions are unit-tested
// (frontend/tests/agentkit.test.mjs); the DOM helpers are thin.

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export async function api(path, opts) {
  const r = await fetch(path, opts);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(body.detail ? String(body.detail) : `HTTP ${r.status}`);
  return body;
}

export function toast(msg) {
  const t = document.getElementById("toast");
  if (!t) return;
  t.textContent = msg; t.style.display = "block";
  clearTimeout(toast.timer); toast.timer = setTimeout(() => { t.style.display = "none"; }, 4000);
}

/** Shows whether the LLM steps can run; returns true when a Groq key is configured. */
export async function llmStatus(badgeId = "llm") {
  const b = document.getElementById(badgeId);
  try {
    const { groq_configured } = await api("/health");
    if (b) { b.textContent = groq_configured ? "LLM ready" : "LLM key missing"; b.className = `badge ${groq_configured ? "ok" : "warn"}`; }
    return groq_configured;
  } catch { if (b) b.textContent = "server offline"; return false; }
}

/** Trailing moving average; null until the window is full. */
export function movingAverage(values, window) {
  return values.map((_, i) => (i + 1 < window ? null
    : values.slice(i + 1 - window, i + 1).reduce((a, b) => a + b, 0) / window));
}

/** SVG path for values spread evenly from x0 to x1, scaled 0..max onto y0..y1. Nulls break the line. */
export function linePath(values, { x0, x1, y0, y1, max }) {
  const step = values.length > 1 ? (x1 - x0) / (values.length - 1) : 0;
  let d = "", pen = false;
  values.forEach((v, i) => {
    if (v == null) { pen = false; return; }
    const x = x0 + i * step, y = y0 + (y1 - y0) * (max ? v / max : 0);
    d += `${d ? " " : ""}${pen ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`;
    pen = true;
  });
  return d;
}

/** Display urgency for a flagged item from how many days of stock are left. */
export function urgencyOf(item) {
  if (!item.flagged) return "ok";
  const d = item.days_of_cover;
  if (d == null) return "med";
  return d <= 7 ? "crit" : d <= 21 ? "high" : "med";
}
export const URGENCY_LABEL = { crit: "critical", high: "high", med: "medium", ok: "ok" };

export const coverText = (d) => (d == null ? "no sales" : `${(Math.round(d * 10) / 10).toFixed(1)} days`);

/** What ordering `need` units costs at this supplier, rounding up to its minimum order. */
export function supplierCost(offer, need) {
  const qty = Math.max(need, offer.min_order);
  return { qty, cost: Math.round(qty * offer.unit_price * 100) / 100 };
}

/** Stock bar: fill = current/max, a tick at the reorder point. */
export function stockBar(item) {
  const pct = Math.min(100, item.stock_pct);
  const rp = item.max_stock ? Math.min(100, (item.reorder_point / item.max_stock) * 100) : 0;
  const color = item.below_reorder ? "var(--red)" : item.below_threshold ? "var(--amber2)" : "var(--sage2)";
  return `<div style="position:relative" title="stock ${item.current_stock} / max ${item.max_stock}, reorder point ${item.reorder_point}">
    <div class="bar"><div style="width:${pct}%;background:${color}"></div></div>
    <div style="position:absolute;top:-3px;left:${rp}%;width:2px;height:12px;background:var(--text);opacity:.7"></div></div>`;
}

const CHART = { width: 760, height: 280, pad: { l: 40, r: 14, t: 14, b: 26 } };

function chartScale(history, forecast) {
  const { width, height, pad } = CHART;
  const all = history.length + forecast.length;
  const max = Math.max(1, ...history, ...forecast) * 1.1;
  const xAt = (i) => pad.l + (all > 1 ? (i / (all - 1)) * (width - pad.l - pad.r) : 0);
  const yAt = (v) => height - pad.b - (v / max) * (height - pad.t - pad.b);
  return { all, max, xAt, yAt };
}

/** Line chart: daily sales (grey context), 7-day average (amber), optional LLM forecast (blue, dashed). */
export function historyChart(history, { forecast = [], window = 7 } = {}) {
  const { width, height, pad } = CHART;
  const { max, xAt } = chartScale(history, forecast);
  const box = (from, n) => ({ x0: xAt(from), x1: xAt(from + n - 1), y0: height - pad.b, y1: pad.t, max });
  const ma = movingAverage(history, window);
  const fc = forecast.length ? [history[history.length - 1], ...forecast] : [];
  const today = xAt(history.length - 1);
  const grid = [0, 0.5, 1].map((f) => {
    const y = height - pad.b - f * (height - pad.t - pad.b);
    return `<line x1="${pad.l}" x2="${width - pad.r}" y1="${y}" y2="${y}" stroke="rgba(237,232,223,.07)"/>
      <text x="${pad.l - 8}" y="${y + 4}" text-anchor="end">${Math.round(f * max)}</text>`;
  }).join("");
  return `<svg viewBox="0 0 ${width} ${height}" width="100%" role="img" aria-label="units sold per day, 7-day average and forecast">${grid}
    <line x1="${today}" x2="${today}" y1="${pad.t}" y2="${height - pad.b}" stroke="rgba(237,232,223,.25)" stroke-dasharray="3 4"/>
    <text x="${today - 6}" y="${pad.t + 12}" text-anchor="end">past</text>
    ${forecast.length ? `<text x="${today + 6}" y="${pad.t + 12}">forecast</text>` : ""}
    <path d="${linePath(history, box(0, history.length))}" fill="none" stroke="#8a7e6e" stroke-width="1" opacity=".75"/>
    <path d="${linePath(ma, box(0, history.length))}" fill="none" stroke="var(--avg)" stroke-width="2.5"/>
    ${fc.length ? `<path d="${linePath(fc, box(history.length - 1, fc.length))}" fill="none" stroke="var(--fc)" stroke-width="2.5" stroke-dasharray="6 4"/>` : ""}
    <g class="hover" style="display:none"><line class="hx" y1="${pad.t}" y2="${height - pad.b}" stroke="rgba(237,232,223,.5)"/>
      <circle class="h1" r="4" fill="var(--avg)" stroke="var(--card)" stroke-width="2"/><circle class="h2" r="4" fill="var(--fc)" stroke="var(--card)" stroke-width="2"/></g>
    <text x="${pad.l}" y="${height - 6}">${history.length} days ago</text>
    <text x="${today}" y="${height - 6}" text-anchor="${forecast.length ? "middle" : "end"}">today</text>
    ${forecast.length ? `<text x="${width - pad.r}" y="${height - 6}" text-anchor="end">+${forecast.length} days</text>` : ""}
    <rect class="hit" x="${pad.l}" y="0" width="${width - pad.l - pad.r}" height="${height}" fill="transparent"/></svg>`;
}

/** Crosshair + tooltip for historyChart. `box` is the element holding the svg and a .tip div. */
export function bindChartHover(box, history, { forecast = [], window = 7 } = {}) {
  const svg = box.querySelector("svg"), tip = box.querySelector(".tip");
  if (!svg || !tip) return;
  const { all, xAt, yAt } = chartScale(history, forecast);
  const ma = movingAverage(history, window);
  const g = svg.querySelector(".hover"), hx = svg.querySelector(".hx"), h1 = svg.querySelector(".h1"), h2 = svg.querySelector(".h2");
  const hit = svg.querySelector(".hit");
  hit.addEventListener("mousemove", (ev) => {
    const r = svg.getBoundingClientRect(), sx = CHART.width / r.width;
    const x = (ev.clientX - r.left) * sx;
    let i = Math.round(((x - CHART.pad.l) / (CHART.width - CHART.pad.l - CHART.pad.r)) * (all - 1));
    i = Math.max(0, Math.min(all - 1, i));
    const past = i < history.length, X = xAt(i);
    hx.setAttribute("x1", X); hx.setAttribute("x2", X); g.style.display = "";
    const avg = past ? ma[i] : null, fc = past ? null : forecast[i - history.length];
    h1.style.display = avg == null ? "none" : ""; if (avg != null) { h1.setAttribute("cx", X); h1.setAttribute("cy", yAt(avg)); }
    h2.style.display = fc == null ? "none" : ""; if (fc != null) { h2.setAttribute("cx", X); h2.setAttribute("cy", yAt(fc)); }
    const when = past ? (i === history.length - 1 ? "today" : `${history.length - 1 - i} days ago`) : `in ${i - history.length + 1} days`;
    tip.innerHTML = past
      ? `<div class="muted">${when}</div>sold <b>${history[i]}</b>${avg != null ? ` · 7-day avg <b>${avg.toFixed(1)}</b>` : ""}`
      : `<div class="muted">${when}</div>forecast <b>${fc}</b> units`;
    tip.style.display = "block";
    const left = (X / sx) + 14, w = tip.offsetWidth;
    tip.style.left = `${left + w > r.width ? left - w - 28 : left}px`; tip.style.top = "10px";
  });
  hit.addEventListener("mouseleave", () => { g.style.display = "none"; tip.style.display = "none"; });
}

/** Tiny sparkline for tables. */
export function sparkline(values, { width = 120, height = 26, color = "var(--amber2)" } = {}) {
  const max = Math.max(1, ...values);
  return `<svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}">
    <path d="${linePath(values, { x0: 1, x1: width - 1, y0: height - 2, y1: 2, max })}" fill="none" stroke="${color}" stroke-width="1.3"/></svg>`;
}
