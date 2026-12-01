/**
 * Lightweight zero-dependency interactive SVG chart library for Startup Sarthi.
 * Renders vertical bar charts, horizontal bar charts, multi-series line charts, and donut charts.
 */
window.SarthiCharts = (function () {
  const PALETTE = ["#2457D6", "#F28C28", "#16A36A", "#101B35", "#D94E34", "#E7A329", "#0EA5E9", "#6366F1", "#14B8A6", "#8B5CF6"];

  function getTooltip() {
    let tip = document.getElementById("sarthi-chart-tooltip");
    if (!tip) {
      tip = document.createElement("div");
      tip.id = "sarthi-chart-tooltip";
      tip.className = "chart-tooltip";
      document.body.appendChild(tip);
    }
    return tip;
  }

  function showTip(evt, html) {
    const tip = getTooltip();
    tip.innerHTML = html;
    tip.style.display = "block";
    tip.style.left = Math.min(window.innerWidth - 220, evt.clientX + 12) + "px";
    tip.style.top = Math.max(8, evt.clientY - 34) + "px";
  }

  function hideTip() {
    const tip = document.getElementById("sarthi-chart-tooltip");
    if (tip) tip.style.display = "none";
  }

  function fmtShort(val) {
    if (val === null || val === undefined) return "0";
    const abs = Math.abs(val);
    if (abs >= 1e9) return (val / 1e9).toFixed(1) + "B";
    if (abs >= 1e6) return (val / 1e6).toFixed(1) + "M";
    if (abs >= 1e3) return (val / 1e3).toFixed(1) + "K";
    return Number.isInteger(val) ? String(val) : val.toFixed(1);
  }

  function esc(str) {
    return String(str ?? "").replace(/[&<>"']/g, s => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[s]));
  }

  function bar(containerId, items, options = {}) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items || !items.length) {
      el.innerHTML = `<div style="padding:2rem;text-align:center;color:#64748B;font-size:0.88rem;">No dataset records match this chart.</div>`;
      return;
    }
    const labelKey = options.labelKey || "label";
    const valueKey = options.valueKey || "value";
    const prefix = options.prefix || "";
    const color = options.color || "#2457D6";
    const height = options.height || 250;
    const width = Math.max(360, el.clientWidth || 520);
    const pad = { top: 20, right: 16, bottom: 54, left: 54 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;
    const maxVal = Math.max(1, ...items.map(d => Number(d[valueKey] || 0)));

    let svg = `<svg viewBox="0 0 ${width} ${height}" style="width:100%;height:${height}px;display:block;">`;
    // Y gridlines
    for (let i = 0; i <= 4; i++) {
      const y = pad.top + (plotH * i) / 4;
      const tickVal = maxVal * (1 - i / 4);
      svg += `<line x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}" stroke="#E2E8F0" stroke-dasharray="3,3" />`;
      svg += `<text x="${pad.left - 8}" y="${y + 4}" text-anchor="end" font-size="10.5" fill="#64748B">${esc(prefix + fmtShort(tickVal))}</text>`;
    }
    const step = plotW / items.length;
    const barW = Math.max(8, Math.min(44, step * 0.64));
    items.forEach((d, idx) => {
      const v = Number(d[valueKey] || 0);
      const barH = (v / maxVal) * plotH;
      const x = pad.left + idx * step + (step - barW) / 2;
      const y = pad.top + plotH - barH;
      const lbl = String(d[labelKey] || "");
      const shortLbl = lbl.length > 10 ? lbl.slice(0, 9) + "…" : lbl;
      svg += `<rect x="${x}" y="${y}" width="${barW}" height="${Math.max(2, barH)}" rx="4" fill="${color}" data-tip="${esc(lbl)}: ${esc(prefix + Number(v).toLocaleString())}" class="chart-hover" />`;
      if (items.length <= 16 || idx % Math.ceil(items.length / 10) === 0) {
        svg += `<text x="${x + barW / 2}" y="${height - 32}" text-anchor="middle" font-size="10" fill="#475569" transform="rotate(-22 ${x + barW / 2} ${height - 32})">${esc(shortLbl)}</text>`;
      }
    });
    svg += `</svg>`;
    el.innerHTML = svg;
    bindTips(el);
  }

  function hbar(containerId, items, options = {}) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items || !items.length) {
      el.innerHTML = `<div style="padding:2rem;text-align:center;color:#64748B;font-size:0.88rem;">No data available.</div>`;
      return;
    }
    const labelKey = options.labelKey || "label";
    const valueKey = options.valueKey || "value";
    const prefix = options.prefix || "";
    const color = options.color || "#F28C28";
    const maxVal = Math.max(1, ...items.map(d => Number(d[valueKey] || 0)));
    const rowH = 30;
    const height = items.length * rowH + 16;
    const width = Math.max(360, el.clientWidth || 520);
    const labelW = 148;
    const plotW = width - labelW - 70;

    let svg = `<svg viewBox="0 0 ${width} ${height}" style="width:100%;height:${height}px;display:block;">`;
    items.forEach((d, idx) => {
      const v = Number(d[valueKey] || 0);
      const lbl = String(d[labelKey] || "");
      const shortLbl = lbl.length > 20 ? lbl.slice(0, 19) + "…" : lbl;
      const y = 8 + idx * rowH;
      const w = Math.max(3, (v / maxVal) * plotW);
      svg += `<text x="${labelW - 8}" y="${y + 16}" text-anchor="end" font-size="11" fill="#172033">${esc(shortLbl)}</text>`;
      svg += `<rect x="${labelW}" y="${y + 4}" width="${w}" height="18" rx="4" fill="${color}" data-tip="${esc(lbl)}: ${esc(prefix + Number(v).toLocaleString())}" class="chart-hover" />`;
      svg += `<text x="${labelW + w + 6}" y="${y + 16}" font-size="10.5" fill="#475569">${esc(prefix + fmtShort(v))}</text>`;
    });
    svg += `</svg>`;
    el.innerHTML = svg;
    bindTips(el);
  }

  function line(containerId, items, options = {}) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items || !items.length) {
      el.innerHTML = `<div style="padding:2rem;text-align:center;color:#64748B;font-size:0.88rem;">No trend data available.</div>`;
      return;
    }
    const labelKey = options.labelKey || "label";
    const series = options.series || [{ key: "value", name: "Value", color: "#2457D6" }];
    const prefix = options.prefix || "";
    const height = options.height || 250;
    const width = Math.max(360, el.clientWidth || 560);
    const pad = { top: 20, right: 20, bottom: 42, left: 56 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;

    let minVal = 0;
    let maxVal = 1;
    series.forEach(s => {
      items.forEach(d => {
        const val = Number(d[s.key] || 0);
        if (val < minVal) minVal = val;
        if (val > maxVal) maxVal = val;
      });
    });
    const span = Math.max(1, maxVal - minVal);

    let svg = `<svg viewBox="0 0 ${width} ${height}" style="width:100%;height:${height}px;display:block;">`;
    for (let i = 0; i <= 4; i++) {
      const y = pad.top + (plotH * i) / 4;
      const tick = maxVal - (span * i) / 4;
      svg += `<line x1="${pad.left}" y1="${y}" x2="${width - pad.right}" y2="${y}" stroke="#E2E8F0" stroke-dasharray="3,3" />`;
      svg += `<text x="${pad.left - 8}" y="${y + 4}" text-anchor="end" font-size="10.5" fill="#64748B">${esc(prefix + fmtShort(tick))}</text>`;
    }

    series.forEach(s => {
      const pts = items.map((d, i) => {
        const x = pad.left + (items.length === 1 ? plotW / 2 : (i / (items.length - 1)) * plotW);
        const y = pad.top + ((maxVal - Number(d[s.key] || 0)) / span) * plotH;
        return { x, y, v: Number(d[s.key] || 0), lbl: d[labelKey] };
      });
      const poly = pts.map(p => `${p.x},${p.y}`).join(" ");
      svg += `<polyline fill="none" stroke="${s.color}" stroke-width="2.5" points="${poly}" />`;
      pts.forEach((p, idx) => {
        if (items.length <= 36 || idx % Math.ceil(items.length / 24) === 0) {
          svg += `<circle cx="${p.x}" cy="${p.y}" r="3.5" fill="${s.color}" data-tip="${esc(s.name)} (${esc(p.lbl)}): ${esc(prefix + p.v.toLocaleString())}" class="chart-hover" />`;
        }
      });
    });

    const stepX = Math.max(1, Math.ceil(items.length / 8));
    items.forEach((d, i) => {
      if (i % stepX === 0 || i === items.length - 1) {
        const x = pad.left + (items.length === 1 ? plotW / 2 : (i / (items.length - 1)) * plotW);
        svg += `<text x="${x}" y="${height - 14}" text-anchor="middle" font-size="10" fill="#475569">${esc(d[labelKey])}</text>`;
      }
    });
    svg += `</svg>`;
    if (series.length > 1) {
      svg += `<div style="display:flex;gap:1rem;flex-wrap:wrap;justify-content:center;font-size:0.78rem;margin-top:0.25rem;">` +
        series.map(s => `<span style="display:inline-flex;align-items:center;gap:0.35rem;"><span style="width:10px;height:10px;border-radius:2px;background:${s.color};display:inline-block;"></span>${esc(s.name)}</span>`).join("") +
        `</div>`;
    }
    el.innerHTML = svg;
    bindTips(el);
  }

  function donut(containerId, items, options = {}) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!items || !items.length) {
      el.innerHTML = `<div style="padding:2rem;text-align:center;color:#64748B;font-size:0.88rem;">No data available.</div>`;
      return;
    }
    const labelKey = options.labelKey || "label";
    const valueKey = options.valueKey || "value";
    const topItems = items.slice(0, 8);
    const total = topItems.reduce((acc, d) => acc + Number(d[valueKey] || 0), 0) || 1;
    const size = 210;
    const cx = size / 2, cy = size / 2, r = 74, sw = 28;
    const circ = 2 * Math.PI * r;
    let offset = 0;

    let svg = `<div style="display:flex;align-items:center;gap:1.25rem;flex-wrap:wrap;justify-content:center;">`;
    svg += `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">`;
    topItems.forEach((d, idx) => {
      const val = Number(d[valueKey] || 0);
      const frac = val / total;
      const dash = frac * circ;
      const color = PALETTE[idx % PALETTE.length];
      svg += `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${color}" stroke-width="${sw}" stroke-dasharray="${dash} ${circ - dash}" stroke-dashoffset="${-offset}" transform="rotate(-90 ${cx} ${cy})" data-tip="${esc(d[labelKey])}: ${val.toLocaleString()} (${(frac * 100).toFixed(1)}%)" class="chart-hover" />`;
      offset += dash;
    });
    svg += `<text x="${cx}" y="${cy + 4}" text-anchor="middle" font-size="13" font-weight="700" fill="#101B35">${fmtShort(total)}</text>`;
    svg += `</svg>`;
    svg += `<div style="display:grid;gap:0.35rem;font-size:0.8rem;">`;
    topItems.forEach((d, idx) => {
      const color = PALETTE[idx % PALETTE.length];
      svg += `<div style="display:flex;align-items:center;gap:0.45rem;"><span style="width:10px;height:10px;border-radius:3px;background:${color};flex-shrink:0;"></span><span>${esc(d[labelKey])} <strong>(${Number(d[valueKey]).toLocaleString()})</strong></span></div>`;
    });
    svg += `</div></div>`;
    el.innerHTML = svg;
    bindTips(el);
  }

  function bindTips(root) {
    root.querySelectorAll(".chart-hover").forEach(node => {
      node.style.cursor = "pointer";
      node.addEventListener("mousemove", evt => showTip(evt, node.getAttribute("data-tip")));
      node.addEventListener("mouseleave", hideTip);
    });
  }

  return { bar, hbar, line, donut };
})();
