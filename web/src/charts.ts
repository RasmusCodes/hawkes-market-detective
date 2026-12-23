/* Plotly wrappers that follow the host page's colours (light/dark), theme-change notifications and KaTeX.
   Plotly and KaTeX load from their CDN the first time a chart or formula is drawn. */

const PLOTLY = "https://cdn.jsdelivr.net/npm/plotly.js-dist-min@2.35.2/plotly.min.js";
const KATEX = "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/";

/** Plotly traces and layouts are plain objects. */
export type Obj = Record<string, any>;

let root: HTMLElement = document.documentElement;

/** The terminal's root element (.hmd): its CSS custom properties define the chart colours. */
export function setRoot(el: HTMLElement): void { root = el; }

let plotlyPromise: Promise<PlotlyStatic> | null = null;
export function loadPlotly(): Promise<PlotlyStatic> {
  if (window.Plotly) return Promise.resolve(window.Plotly);
  if (!plotlyPromise) plotlyPromise = new Promise<PlotlyStatic>((res, rej) => {
    const s = document.createElement("script");
    s.src = PLOTLY; s.async = true; s.crossOrigin = "anonymous";
    s.onload = () => (window.Plotly ? res(window.Plotly) : rej(new Error("Plotly did not initialise")));
    s.onerror = () => rej(new Error("could not load Plotly from cdn.jsdelivr.net"));
    document.head.append(s);
  });
  return plotlyPromise;
}

let katexPromise: Promise<KatexStatic | null> | null = null;
export function loadKatex(): Promise<KatexStatic | null> {
  if (window.katex) return Promise.resolve(window.katex);
  if (!katexPromise) katexPromise = new Promise<KatexStatic | null>((res) => {
    const l = document.createElement("link"); l.rel = "stylesheet"; l.href = KATEX + "katex.min.css"; document.head.append(l);
    const s = document.createElement("script"); s.src = KATEX + "katex.min.js"; s.async = true; s.crossOrigin = "anonymous";
    s.onload = () => res(window.katex || null); s.onerror = () => res(null);
    document.head.append(s);
  });
  return katexPromise;
}

/** Render TeX into an element (falls back to the raw TeX in monospace). */
export async function tex(el: HTMLElement, src: string, display = true): Promise<void> {
  const k = await loadKatex();
  if (k) { try { k.render(src, el, { displayMode: display, throwOnError: false }); return; } catch (e) { /* fall through */ } }
  el.textContent = src; el.classList.add("hmd-eq");
}

export interface Theme {
  ink: string; muted: string; rule: string; bg: string; acc: string; good: string; bad: string; warn: string;
  series: string[]; mono: string; sans: string;
}

/** Theme colours from the CSS custom properties of the terminal root. */
export function theme(): Theme {
  const cs = getComputedStyle(root);
  const v = (n: string, d: string): string => (cs.getPropertyValue(n) || "").trim() || d;
  const ink = v("--h-ink", "#1a1a18");
  return {
    ink, muted: v("--h-muted", "#6b6963"), rule: v("--h-rule", "#e6e2d8"), bg: v("--h-bg", "#ffffff"),
    acc: v("--h-acc", "#14594b"), good: v("--h-good", "#157347"), bad: v("--h-bad", "#b42318"), warn: v("--h-warn", "#8a5a00"),
    // categorical series (validated for contrast on light and dark surfaces)
    series: [v("--h-acc", "#14594b"), "#c2410c", "#2563eb", "#9333ea", "#0891b2", "#a16207", "#be185d", "#4d7c0f"],
    mono: v("--h-mono", "monospace"), sans: v("--h-sans", "sans-serif"),
  };
}

/** A CSS colour with opacity a, as rgba() for Plotly (fills ignore the trace opacity); grey if it cannot be parsed. */
export function alpha(color: string, a: number): string {
  let s = color.trim();
  const ctx = document.createElement("canvas").getContext("2d");
  if (ctx) { ctx.fillStyle = "#808080"; ctx.fillStyle = s; s = String(ctx.fillStyle); }   // normalises names, hsl() etc.
  const hex = /^#([0-9a-f]{6})$/i.exec(s);
  if (hex) return `rgba(${[0, 2, 4].map((i) => parseInt(hex[1].slice(i, i + 2), 16)).join(",")},${a})`;
  const rgb = /^rgba?\(\s*([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)/i.exec(s);
  return rgb ? `rgba(${rgb[1]},${rgb[2]},${rgb[3]},${a})` : `rgba(128,128,128,${a})`;
}

// ------------------------------------------------------------------------------------------------ narrow screens
const NARROW = 520;

/** Charts narrower than this get their legend entries and x-axis titles wrapped, so that nothing is cut off. */
export const isNarrow = (el: HTMLElement): boolean => el.clientWidth > 0 && el.clientWidth < NARROW;

/** Break text at spaces into lines of at most n characters (Plotly draws <br> as a line break). */
export function wrap(s: string, n: number): string {
  if (s.length <= n || s.includes("<br>")) return s;
  const lines: string[] = [];
  let cur = "";
  for (const w of s.split(" ")) {
    if (cur && cur.length + 1 + w.length > n) { lines.push(cur); cur = w; } else cur = cur ? cur + " " + w : w;
  }
  if (cur) lines.push(cur);
  return lines.join("<br>");
}

function fitNarrow(el: HTMLElement, traces: Obj[], L: Obj): Obj[] {
  if (!isNarrow(el)) return traces;
  const w = el.clientWidth;
  const nLegend = Math.max(14, Math.floor((w - 70) / 6.6)), nTitle = Math.max(14, Math.floor((w - 50) / 7));
  for (const k of Object.keys(L)) {
    const ax = L[k];
    if (/^xaxis\d*$/.test(k) && ax && ax.title && typeof ax.title.text === "string") L[k] = { ...ax, title: { ...ax.title, text: wrap(ax.title.text, nTitle) } };
  }
  if (L.title && typeof L.title.text === "string") L.title = { ...L.title, text: wrap(L.title.text, nTitle) };
  return traces.map((tr) => (typeof tr.name === "string" && tr.showlegend !== false ? { ...tr, name: wrap(tr.name, nLegend) } : tr));
}

/** Plot with shared layout defaults (Plotly.react; transparent backgrounds, colours from the theme). */
export async function plot(el: HTMLElement, traces: Obj[], layout: Obj = {}): Promise<void> {
  const Plotly = await loadPlotly();
  const t = theme();
  const axis = (a: Obj = {}): Obj => ({
    gridcolor: t.rule, zerolinecolor: t.rule, linecolor: t.rule, tickfont: { size: 11, color: t.muted },
    title: { font: { size: 12, color: t.muted }, ...(a.title || {}) }, automargin: true, ...a,
  });
  const L: Obj = {
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", font: { family: t.sans, size: 12, color: t.ink },
    margin: { l: 52, r: 14, t: (layout.showlegend ?? true) ? 34 : 12, b: 42 }, showlegend: layout.showlegend ?? true,
    legend: { orientation: "h", x: 0, y: 1.02, xanchor: "left", yanchor: "bottom", font: { size: 11, color: t.muted }, bgcolor: "rgba(0,0,0,0)" },
    hovermode: layout.hovermode || "closest",
    hoverlabel: { font: { family: t.mono, size: 11 } }, ...layout,
    xaxis: axis(layout.xaxis), yaxis: axis(layout.yaxis),
  };
  for (const k of Object.keys(layout)) if (/^[xy]axis\d+$/.test(k)) L[k] = axis(layout[k]);
  if (layout.title && typeof layout.title === "string") L.title = { text: layout.title, font: { size: 13, color: t.ink }, x: 0.01 };
  await Plotly.react(el, fitNarrow(el, traces, L), L, { displayModeBar: false, responsive: true });
}

// ------------------------------------------------------------------------------------------------ theme changes
const subs = new Set<() => void>();
let timer = 0;
let lastSig = "";
function signature(): string {
  const cs = getComputedStyle(root);
  return ["--h-ink", "--h-bg", "--h-acc", "--h-page"].map((n) => cs.getPropertyValue(n).trim()).join("|");
}
function fire(): void {
  clearTimeout(timer);
  timer = window.setTimeout(() => {
    const s = signature();
    if (s === lastSig) return;
    lastSig = s;
    subs.forEach((cb) => { try { cb(); } catch (e) { console.error(e); } });
  }, 40);
}

/** Call cb whenever the host page switches light/dark (OS preference, or data-theme / class on <html> or <body>). */
export function onThemeChange(cb: () => void): () => void {
  if (!subs.size && !lastSig) {
    lastSig = signature();
    const mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
    if (mq && mq.addEventListener) mq.addEventListener("change", fire);
    const mo = new MutationObserver(fire);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "class"] });
    if (document.body) mo.observe(document.body, { attributes: true, attributeFilter: ["data-theme", "class"] });
  }
  subs.add(cb);
  return () => { subs.delete(cb); };
}
