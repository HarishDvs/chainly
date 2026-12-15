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

export const coverText = (d) => (d == null ? "no sales" : `${(Math.round(d * 10) / 10).toFixed(1)} d`);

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

/** Line chart: history (+ moving average) and an optional forecast continuing after it. */
export function historyChart(history, { forecast = [], window = 7, width = 760, height = 220 } = {}) {
  const pad = { l: 34, r: 10, t: 10, b: 22 };
  const all = history.length + forecast.length;
  const max = Math.max(1, ...history, ...forecast) * 1.1;
  const xAt = (i) => pad.l + (all > 1 ? (i / (all - 1)) * (width - pad.l - pad.r) : 0);
  const box = (from, n) => ({ x0: xAt(from), x1: xAt(from + n - 1), y0: height - pad.b, y1: pad.t, max });
  const ma = movingAverage(history, window);
  const fc = forecast.length ? [history[history.length - 1], ...forecast] : [];
  const grid = [0, 0.5, 1].map((f) => {
    const y = height - pad.b - f * (height - pad.t - pad.b);
    return `<line x1="${pad.l}" x2="${width - pad.r}" y1="${y}" y2="${y}" stroke="rgba(212,130,26,.12)"/>
      <text x="${pad.l - 6}" y="${y + 3}" text-anchor="end">${Math.round(f * max)}</text>`;
  }).join("");
  const split = forecast.length ? `<line x1="${xAt(history.length - 1)}" x2="${xAt(history.length - 1)}" y1="${pad.t}" y2="${height - pad.b}"
      stroke="var(--dim)" stroke-dasharray="3 3"/><text x="${xAt(history.length - 1) + 4}" y="${pad.t + 10}">forecast →</text>` : "";
  return `<svg viewBox="0 0 ${width} ${height}" width="100%" role="img" aria-label="sales history chart">${grid}${split}
    <path d="${linePath(history, box(0, history.length))}" fill="none" stroke="var(--dim)" stroke-width="1.2"/>
    <path d="${linePath(ma, box(0, history.length))}" fill="none" stroke="var(--amber2)" stroke-width="2"/>
    ${fc.length ? `<path d="${linePath(fc, box(history.length - 1, fc.length))}" fill="none" stroke="var(--cyan)" stroke-width="2" stroke-dasharray="5 4"/>` : ""}
    <text x="${pad.l}" y="${height - 6}">day -${history.length}</text>
    <text x="${xAt(history.length - 1)}" y="${height - 6}" text-anchor="${forecast.length ? "middle" : "end"}">today</text>
    ${forecast.length ? `<text x="${width - pad.r}" y="${height - 6}" text-anchor="end">+${forecast.length} d</text>` : ""}</svg>`;
}

/** Tiny sparkline for tables. */
export function sparkline(values, { width = 120, height = 26, color = "var(--amber2)" } = {}) {
  const max = Math.max(1, ...values);
  return `<svg viewBox="0 0 ${width} ${height}" width="${width}" height="${height}">
    <path d="${linePath(values, { x0: 1, x1: width - 1, y0: height - 2, y1: 2, max })}" fill="none" stroke="${color}" stroke-width="1.3"/></svg>`;
}
