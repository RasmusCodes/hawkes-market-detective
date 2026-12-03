// @ts-check
/** Plotly wrappers that follow the host page's colours (light/dark), an SVG network renderer and KaTeX loading. */
import { h } from "./ui.js?v=27c5a028c2";

const PLOTLY = "https://cdn.jsdelivr.net/npm/plotly.js-dist-min@2.35.2/plotly.min.js";
const KATEX = "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/";

let plotlyPromise = null;
/** @returns {Promise<any>} */
export function loadPlotly() {
  const w = /** @type {any} */ (window);
  if (w.Plotly) return Promise.resolve(w.Plotly);
  if (!plotlyPromise) plotlyPromise = new Promise((res, rej) => {
    const s = document.createElement("script");
    s.src = PLOTLY; s.async = true; s.crossOrigin = "anonymous";
    s.onload = () => res(w.Plotly); s.onerror = () => rej(new Error("could not load Plotly from cdn.jsdelivr.net"));
    document.head.append(s);
  });
  return plotlyPromise;
}

let katexPromise = null;
export function loadKatex() {
  const w = /** @type {any} */ (window);
  if (w.katex) return Promise.resolve(w.katex);
  if (!katexPromise) katexPromise = new Promise((res) => {
    const l = document.createElement("link"); l.rel = "stylesheet"; l.href = KATEX + "katex.min.css"; document.head.append(l);
    const s = document.createElement("script"); s.src = KATEX + "katex.min.js"; s.async = true; s.crossOrigin = "anonymous";
    s.onload = () => res(w.katex); s.onerror = () => res(null);
    document.head.append(s);
  });
  return katexPromise;
}

/** Render TeX into an element (falls back to the raw TeX in monospace). */
export async function tex(el, src, display = true) {
  const k = await loadKatex();
  if (k) { try { k.render(src, el, { displayMode: display, throwOnError: false }); return; } catch (e) { /* fall through */ } }
  el.textContent = src; el.classList.add("hmd-eq");
}

/** Theme colours from the CSS custom properties of the terminal root. */
export function theme(root) {
  const cs = getComputedStyle(root || document.documentElement);
  const v = (n, d) => (cs.getPropertyValue(n) || "").trim() || d;
  const ink = v("--h-ink", "#1a1a18");
  return {
    ink, muted: v("--h-muted", "#6b6963"), rule: v("--h-rule", "#e6e2d8"), bg: v("--h-bg", "#ffffff"),
    acc: v("--h-acc", "#14594b"), good: v("--h-good", "#157347"), bad: v("--h-bad", "#b42318"), warn: v("--h-warn", "#8a5a00"),
    // categorical series (validated for contrast on light and dark surfaces)
    series: [v("--h-acc", "#14594b"), "#c2410c", "#2563eb", "#9333ea", "#0891b2", "#a16207", "#be185d", "#4d7c0f"],
    mono: v("--h-mono", "monospace"), sans: v("--h-sans", "sans-serif"),
  };
}

/** Plot with shared layout defaults. */
export async function plot(el, traces, layout = {}, root) {
  const Plotly = await loadPlotly();
  const t = theme(root || el.closest(".hmd"));
  const axis = (a = {}) => ({
    gridcolor: t.rule, zerolinecolor: t.rule, linecolor: t.rule, tickfont: { size: 11, color: t.muted },
    title: { font: { size: 12, color: t.muted }, ...(a.title || {}) }, automargin: true, ...a,
  });
  const L = {
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", font: { family: t.sans, size: 12, color: t.ink },
    margin: { l: 52, r: 14, t: (layout.showlegend ?? true) ? 34 : 12, b: 42 }, showlegend: layout.showlegend ?? true,
    legend: { orientation: "h", x: 0, y: 1.02, xanchor: "left", yanchor: "bottom", font: { size: 11, color: t.muted }, bgcolor: "rgba(0,0,0,0)" },
    hovermode: layout.hovermode || "closest",
    hoverlabel: { font: { family: t.mono, size: 11 } }, ...layout,
    xaxis: axis(layout.xaxis), yaxis: axis(layout.yaxis),
  };
  if (layout.yaxis2) L.yaxis2 = axis(layout.yaxis2);
  if (layout.title && typeof layout.title === "string") L.title = { text: layout.title, font: { size: 13, color: t.ink }, x: 0.01 };
  await Plotly.react(el, traces, L, { displayModeBar: false, responsive: true });
}

export function plotDiv(cls = "") {
  return h(`div.hmd-plot${cls ? "." + cls : ""}`);
}

/**
 * Directed network on a circle. matrix[d][e] = excitation of target d by source e.
 * @param {string[]} names @param {number[][]} matrix @param {{threshold?:number, highlight?:(d:number,e:number)=>string|null, size?:number}} opts
 */
export function network(names, matrix, opts = {}, root) {
  const t = theme(root);
  const n = names.length, W = opts.size || 520, R = W / 2 - 60, cx = W / 2, cy = W / 2;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${W}`); svg.setAttribute("class", "hmd-net"); svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Excitation network: arrows point from source to target; width shows the branching ratio");
  const pos = names.map((_, i) => [cx + R * Math.cos((2 * Math.PI * i) / n - Math.PI / 2), cy + R * Math.sin((2 * Math.PI * i) / n - Math.PI / 2)]);
  const thr = opts.threshold ?? 0;
  let max = 0;
  for (let d = 0; d < n; d++) for (let e = 0; e < n; e++) if (d !== e) max = Math.max(max, matrix[d][e] || 0);
  const defs = document.createElementNS(svg.namespaceURI, "defs");
  const mk = (id, col) => {
    const m = document.createElementNS(svg.namespaceURI, "marker");
    m.setAttribute("id", id); m.setAttribute("viewBox", "0 0 10 10"); m.setAttribute("refX", "9"); m.setAttribute("refY", "5");
    m.setAttribute("markerWidth", "5"); m.setAttribute("markerHeight", "5"); m.setAttribute("orient", "auto-start-reverse");
    const p = document.createElementNS(svg.namespaceURI, "path"); p.setAttribute("d", "M0,0 L10,5 L0,10 z"); p.setAttribute("fill", col);
    m.append(p); defs.append(m);
  };
  const uid = "m" + Math.floor(Math.random() * 1e9);
  mk(uid + "a", t.acc); mk(uid + "b", t.warn); mk(uid + "c", t.muted);
  svg.append(defs);
  const edges = [];
  for (let d = 0; d < n; d++) for (let e = 0; e < n; e++) {
    const v = matrix[d][e] || 0;
    if (d === e || v <= thr || max === 0) continue;
    edges.push({ d, e, v });
  }
  edges.sort((a, b) => a.v - b.v);
  for (const { d, e, v } of edges) {
    const [x1, y1] = pos[e], [x2, y2] = pos[d];
    const dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy);
    const ux = dx / L, uy = dy / L, off = 18;
    const sx = x1 + ux * off, sy = y1 + uy * off, ex = x2 - ux * off, ey = y2 - uy * off;
    const mx = (sx + ex) / 2 - uy * 18, my = (sy + ey) / 2 + ux * 18;          // curve so that a->b and b->a separate
    const kind = opts.highlight ? opts.highlight(d, e) : null;
    const col = kind === "dir" ? t.acc : kind === "mutual" ? t.warn : t.muted;
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.setAttribute("d", `M${sx},${sy} Q${mx},${my} ${ex},${ey}`);
    path.setAttribute("class", "edge");
    path.setAttribute("stroke", col);
    path.setAttribute("stroke-opacity", String(0.25 + 0.75 * (v / max)));
    path.setAttribute("stroke-width", String(0.6 + 5 * (v / max)));
    path.setAttribute("marker-end", `url(#${uid}${kind === "dir" ? "a" : kind === "mutual" ? "b" : "c"})`);
    const title = document.createElementNS(svg.namespaceURI, "title");
    title.textContent = `${names[e]} → ${names[d]}: ${v.toFixed(4)}`;
    path.append(title);
    svg.append(path);
  }
  names.forEach((nm, i) => {
    const [x, y] = pos[i];
    const c = document.createElementNS(svg.namespaceURI, "circle");
    c.setAttribute("cx", String(x)); c.setAttribute("cy", String(y)); c.setAttribute("r", "15");
    c.setAttribute("fill", t.bg); c.setAttribute("stroke", t.acc); c.setAttribute("stroke-width", "1.5");
    const self = matrix[i][i] || 0;
    const ttl = document.createElementNS(svg.namespaceURI, "title"); ttl.textContent = `${nm}: self-excitation ${self.toFixed(3)}`;
    c.append(ttl);
    svg.append(c);
    const tx = document.createElementNS(svg.namespaceURI, "text");
    const lx = cx + (R + 34) * Math.cos((2 * Math.PI * i) / n - Math.PI / 2), ly = cy + (R + 34) * Math.sin((2 * Math.PI * i) / n - Math.PI / 2);
    tx.setAttribute("x", String(lx)); tx.setAttribute("y", String(ly + 4)); tx.setAttribute("text-anchor", "middle");
    tx.textContent = nm;
    svg.append(tx);
  });
  return svg;
}
