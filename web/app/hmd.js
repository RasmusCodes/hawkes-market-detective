// Hawkes Market Detective, research terminal: built from web/src (React + TypeScript) by
// scripts/build_web.py. Do not edit; edit the sources and rebuild.
const __HMD_URL = import.meta.url;
(function(){
var M = {
"src/app": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.App = App;
/* The terminal shell: top bar, tabs (hash routes, keys 1-9 and 0), lazy data loading and theme following. */
const React = __importStar(require("react"));
const react_1 = require("react");
const charts_1 = require("./charts");
const plot_1 = require("./components/plot");
const data_1 = require("./data");
const alerts_1 = require("./tabs/alerts");
const contagion_1 = require("./tabs/contagion");
const downloads_1 = require("./tabs/downloads");
const estimation_1 = require("./tabs/estimation");
const live_1 = require("./tabs/live");
const market_1 = require("./tabs/market");
const math_1 = require("./tabs/math");
const overview_1 = require("./tabs/overview");
const research_1 = require("./tabs/research");
const simulator_1 = require("./tabs/simulator");
const TABS = [
    { id: "overview", label: "Overview", needs: ["overview"], C: overview_1.Overview },
    { id: "simulate", label: "Simulator", needs: [], C: simulator_1.Simulator },
    { id: "estimate", label: "Estimation", needs: [], C: estimation_1.Estimation },
    { id: "market", label: "Market data", needs: ["itch"], C: market_1.Market },
    { id: "network", label: "Contagion network", needs: ["networks"], C: contagion_1.Contagion },
    { id: "research", label: "Research results", needs: ["overview", "itch", "itch_days", "daily", "edgar"], C: research_1.Research },
    { id: "alerts", label: "Alerts & trading", needs: ["itch", "daily"], C: alerts_1.Alerts },
    { id: "live", label: "Live", needs: ["live"], C: live_1.Live },
    { id: "math", label: "Math", needs: [], C: math_1.MathTab },
    { id: "downloads", label: "Downloads", needs: ["overview"], C: downloads_1.Downloads },
];
const keyOf = (i) => (i === 9 ? "0" : String(i + 1)); // keys 1-9, then 0 for the tenth tab
function App({ host }) {
    const [view, setView] = (0, react_1.useState)({ id: "", n: 0, status: "loading" });
    const [rev, setRev] = (0, react_1.useState)(0);
    const data = (0, react_1.useRef)({});
    const seq = (0, react_1.useRef)(0);
    const current = (0, react_1.useRef)("");
    const btns = (0, react_1.useRef)([]);
    const show = (0, react_1.useCallback)(async (id, focus = false) => {
        const tab = TABS.find((t) => t.id === id) || TABS[0];
        current.current = tab.id;
        const n = ++seq.current;
        setView({ id: tab.id, n, status: "loading" });
        try {
            const got = await Promise.all(tab.needs.map(data_1.load));
            tab.needs.forEach((k, i) => { data.current[k] = got[i]; });
            if (seq.current !== n)
                return;
            setView({ id: tab.id, n, status: "ready" });
        }
        catch (e) {
            if (seq.current !== n)
                return;
            setView({ id: tab.id, n, status: "error", err: String(e.message || e) });
        }
        try {
            history.replaceState(null, "", `#${tab.id}`);
        }
        catch (e) { /* embedded */ }
        if (focus)
            btns.current[TABS.indexOf(tab)]?.focus();
    }, []);
    (0, react_1.useEffect)(() => {
        const start = (location.hash || "").slice(1);
        void show(TABS.some((t) => t.id === start) ? start : "overview");
    }, [show]);
    // keys 1-9 and 0 switch tabs; arrow keys move between tabs when a tab has the focus
    (0, react_1.useEffect)(() => {
        const onKey = (ev) => {
            const tgt = ev.target;
            if (["INPUT", "SELECT", "TEXTAREA"].includes(tgt.tagName))
                return;
            const n = TABS.findIndex((_, i) => keyOf(i) === ev.key);
            if (n >= 0 && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
                void show(TABS[n].id, true);
                ev.preventDefault();
            }
            if (tgt.getAttribute && tgt.getAttribute("role") === "tab" && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) {
                const i = TABS.findIndex((t) => t.id === current.current);
                const j = (i + (ev.key === "ArrowRight" ? 1 : TABS.length - 1)) % TABS.length;
                void show(TABS[j].id, true);
                ev.preventDefault();
            }
        };
        host.addEventListener("keydown", onKey);
        return () => host.removeEventListener("keydown", onKey);
    }, [host, show]);
    // redraw the charts when the host page switches light/dark
    (0, react_1.useEffect)(() => (0, charts_1.onThemeChange)(() => setRev((r) => r + 1)), []);
    const tab = TABS.find((t) => t.id === view.id);
    return (React.createElement(plot_1.ThemeRev.Provider, { value: rev },
        React.createElement("div", { className: "hmd-top" },
            React.createElement("div", { className: "hmd-brand" },
                "HMD ",
                React.createElement("span", null, "\u25B8"),
                " HAWKES MARKET DETECTIVE"),
            React.createElement("div", { className: "hmd-status" },
                React.createElement("span", { className: "hmd-chip" },
                    React.createElement("span", { className: "hmd-dot" }),
                    "engine ",
                    React.createElement("b", null, "hmd-engine-1.0.0")),
                React.createElement("span", { className: "hmd-chip" },
                    "intraday ",
                    React.createElement("b", null, "ITCH, 7 days 2019-20")),
                React.createElement("span", { className: "hmd-chip" },
                    "daily ",
                    React.createElement("b", null, "CRSP 1990-2024 + 2025-26")),
                React.createElement("span", { className: "hmd-chip" },
                    "events ",
                    React.createElement("b", null, "SEC EDGAR 2004-2026")),
                React.createElement("span", { className: "hmd-chip" },
                    "live ",
                    React.createElement("b", null, "Coinbase + Kraken")))),
        React.createElement("div", { className: "hmd-tabs", role: "tablist", "aria-label": "Terminal sections" }, TABS.map((t, i) => (React.createElement("button", { key: t.id, ref: (b) => { btns.current[i] = b; }, className: "hmd-tab", type: "button", role: "tab", "aria-selected": t.id === view.id, id: `hmd-tab-${t.id}`, "aria-controls": "hmd-panel", onClick: () => void show(t.id, true) },
            React.createElement("kbd", null, keyOf(i)),
            t.label)))),
        React.createElement("div", { className: "hmd-body", role: "tabpanel", id: "hmd-panel", "aria-labelledby": tab ? `hmd-tab-${tab.id}` : undefined }, !tab || view.status === "loading" ? React.createElement("div", { className: "hmd-loading" }, "loading\u2026")
            : view.status === "error" ? React.createElement("div", { className: "hmd-err" },
                "Could not load this section: ",
                view.err)
                : React.createElement(tab.C, { key: view.n, D: data.current })),
        React.createElement("div", { className: "hmd-foot" },
            React.createElement("span", null, "Pre-registered (9cc3682; seven-day addendum a11ac55). Synthetic, historical and live results are labelled; nothing here is a claim of a tradable edge."),
            React.createElement("span", null,
                React.createElement("a", { href: overview_1.REPO, target: "_blank", rel: "noopener" }, "source"),
                " \u00B7 MIT"))));
}
},
"src/charts": function(require, module, exports){
"use strict";
/* Plotly wrappers that follow the host page's colours (light/dark), theme-change notifications and KaTeX.
   Plotly and KaTeX load from their CDN the first time a chart or formula is drawn. */
Object.defineProperty(exports, "__esModule", { value: true });
exports.isNarrow = void 0;
exports.setRoot = setRoot;
exports.loadPlotly = loadPlotly;
exports.loadKatex = loadKatex;
exports.tex = tex;
exports.theme = theme;
exports.alpha = alpha;
exports.wrap = wrap;
exports.plot = plot;
exports.onThemeChange = onThemeChange;
const PLOTLY = "https://cdn.jsdelivr.net/npm/plotly.js-dist-min@2.35.2/plotly.min.js";
const KATEX = "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/";
let root = document.documentElement;
/** The terminal's root element (.hmd): its CSS custom properties define the chart colours. */
function setRoot(el) { root = el; }
let plotlyPromise = null;
function loadPlotly() {
    if (window.Plotly)
        return Promise.resolve(window.Plotly);
    if (!plotlyPromise)
        plotlyPromise = new Promise((res, rej) => {
            const s = document.createElement("script");
            s.src = PLOTLY;
            s.async = true;
            s.crossOrigin = "anonymous";
            s.onload = () => (window.Plotly ? res(window.Plotly) : rej(new Error("Plotly did not initialise")));
            s.onerror = () => rej(new Error("could not load Plotly from cdn.jsdelivr.net"));
            document.head.append(s);
        });
    return plotlyPromise;
}
let katexPromise = null;
function loadKatex() {
    if (window.katex)
        return Promise.resolve(window.katex);
    if (!katexPromise)
        katexPromise = new Promise((res) => {
            const l = document.createElement("link");
            l.rel = "stylesheet";
            l.href = KATEX + "katex.min.css";
            document.head.append(l);
            const s = document.createElement("script");
            s.src = KATEX + "katex.min.js";
            s.async = true;
            s.crossOrigin = "anonymous";
            s.onload = () => res(window.katex || null);
            s.onerror = () => res(null);
            document.head.append(s);
        });
    return katexPromise;
}
/** Render TeX into an element (falls back to the raw TeX in monospace). */
async function tex(el, src, display = true) {
    const k = await loadKatex();
    if (k) {
        try {
            k.render(src, el, { displayMode: display, throwOnError: false });
            return;
        }
        catch (e) { /* fall through */ }
    }
    el.textContent = src;
    el.classList.add("hmd-eq");
}
/** Theme colours from the CSS custom properties of the terminal root. */
function theme() {
    const cs = getComputedStyle(root);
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
/** A CSS colour with opacity a, as rgba() for Plotly (fills ignore the trace opacity); grey if it cannot be parsed. */
function alpha(color, a) {
    let s = color.trim();
    const ctx = document.createElement("canvas").getContext("2d");
    if (ctx) {
        ctx.fillStyle = "#808080";
        ctx.fillStyle = s;
        s = String(ctx.fillStyle);
    } // normalises names, hsl() etc.
    const hex = /^#([0-9a-f]{6})$/i.exec(s);
    if (hex)
        return `rgba(${[0, 2, 4].map((i) => parseInt(hex[1].slice(i, i + 2), 16)).join(",")},${a})`;
    const rgb = /^rgba?\(\s*([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)/i.exec(s);
    return rgb ? `rgba(${rgb[1]},${rgb[2]},${rgb[3]},${a})` : `rgba(128,128,128,${a})`;
}
// ------------------------------------------------------------------------------------------------ narrow screens
const NARROW = 520;
/** Charts narrower than this get their legend entries and x-axis titles wrapped, so that nothing is cut off. */
const isNarrow = (el) => el.clientWidth > 0 && el.clientWidth < NARROW;
exports.isNarrow = isNarrow;
/** Break text at spaces into lines of at most n characters (Plotly draws <br> as a line break). */
function wrap(s, n) {
    if (s.length <= n || s.includes("<br>"))
        return s;
    const lines = [];
    let cur = "";
    for (const w of s.split(" ")) {
        if (cur && cur.length + 1 + w.length > n) {
            lines.push(cur);
            cur = w;
        }
        else
            cur = cur ? cur + " " + w : w;
    }
    if (cur)
        lines.push(cur);
    return lines.join("<br>");
}
function fitNarrow(el, traces, L) {
    if (!(0, exports.isNarrow)(el))
        return traces;
    const w = el.clientWidth;
    const nLegend = Math.max(14, Math.floor((w - 70) / 6.6)), nTitle = Math.max(14, Math.floor((w - 50) / 7));
    for (const k of Object.keys(L)) {
        const ax = L[k];
        if (/^xaxis\d*$/.test(k) && ax && ax.title && typeof ax.title.text === "string")
            L[k] = { ...ax, title: { ...ax.title, text: wrap(ax.title.text, nTitle) } };
    }
    if (L.title && typeof L.title.text === "string")
        L.title = { ...L.title, text: wrap(L.title.text, nTitle) };
    return traces.map((tr) => (typeof tr.name === "string" && tr.showlegend !== false ? { ...tr, name: wrap(tr.name, nLegend) } : tr));
}
/** Plot with shared layout defaults (Plotly.react; transparent backgrounds, colours from the theme). */
async function plot(el, traces, layout = {}) {
    const Plotly = await loadPlotly();
    const t = theme();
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
    for (const k of Object.keys(layout))
        if (/^[xy]axis\d+$/.test(k))
            L[k] = axis(layout[k]);
    if (layout.title && typeof layout.title === "string")
        L.title = { text: layout.title, font: { size: 13, color: t.ink }, x: 0.01 };
    await Plotly.react(el, fitNarrow(el, traces, L), L, { displayModeBar: false, responsive: true });
}
// ------------------------------------------------------------------------------------------------ theme changes
const subs = new Set();
let timer = 0;
let lastSig = "";
function signature() {
    const cs = getComputedStyle(root);
    return ["--h-ink", "--h-bg", "--h-acc", "--h-page"].map((n) => cs.getPropertyValue(n).trim()).join("|");
}
function fire() {
    clearTimeout(timer);
    timer = window.setTimeout(() => {
        const s = signature();
        if (s === lastSig)
            return;
        lastSig = s;
        subs.forEach((cb) => { try {
            cb();
        }
        catch (e) {
            console.error(e);
        } });
    }, 40);
}
/** Call cb whenever the host page switches light/dark (OS preference, or data-theme / class on <html> or <body>). */
function onThemeChange(cb) {
    if (!subs.size && !lastSig) {
        lastSig = signature();
        const mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
        if (mq && mq.addEventListener)
            mq.addEventListener("change", fire);
        const mo = new MutationObserver(fire);
        mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "class"] });
        if (document.body)
            mo.observe(document.body, { attributes: true, attributeFilter: ["data-theme", "class"] });
    }
    subs.add(cb);
    return () => { subs.delete(cb); };
}
},
"src/components/network": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.Network = Network;
/* Directed excitation network on a circle, as SVG (the Contagion network tab). */
const React = __importStar(require("react"));
const react_1 = require("react");
const charts_1 = require("../charts");
const plot_1 = require("./plot");
let seq = 0;
/** matrix[d][e] = excitation of target d by source e; links at or below the threshold are hidden. */
function Network({ names, matrix, threshold = 0, highlight = null, size = 520 }) {
    (0, react_1.useContext)(plot_1.ThemeRev); // redraw with the new colours when the host switches light/dark
    const uid = (0, react_1.useMemo)(() => "hmd-net" + ++seq, []);
    const t = (0, charts_1.theme)();
    const n = names.length, W = size, R = W / 2 - 60, cx = W / 2, cy = W / 2;
    const ang = (i) => (2 * Math.PI * i) / n - Math.PI / 2;
    const pos = names.map((_, i) => [cx + R * Math.cos(ang(i)), cy + R * Math.sin(ang(i))]);
    let max = 0;
    for (let d = 0; d < n; d++)
        for (let e = 0; e < n; e++)
            if (d !== e)
                max = Math.max(max, matrix[d][e] || 0);
    const edges = [];
    for (let d = 0; d < n; d++)
        for (let e = 0; e < n; e++) {
            const v = matrix[d][e] || 0;
            if (d === e || v <= threshold || max === 0)
                continue;
            edges.push({ d, e, v });
        }
    edges.sort((a, b) => a.v - b.v);
    const markers = [["a", t.acc], ["b", t.warn], ["c", t.muted]];
    return (React.createElement("svg", { viewBox: `0 0 ${W} ${W}`, className: "hmd-net", role: "img", "aria-label": "Excitation network: arrows point from source to target; width shows the branching ratio" },
        React.createElement("defs", null, markers.map(([k, col]) => (React.createElement("marker", { key: k, id: uid + k, viewBox: "0 0 10 10", refX: "9", refY: "5", markerWidth: "5", markerHeight: "5", orient: "auto-start-reverse" },
            React.createElement("path", { d: "M0,0 L10,5 L0,10 z", fill: col }))))),
        edges.map(({ d, e, v }) => {
            const [x1, y1] = pos[e], [x2, y2] = pos[d];
            const dx = x2 - x1, dy = y2 - y1, L = Math.hypot(dx, dy);
            const ux = dx / L, uy = dy / L, off = 18;
            const sx = x1 + ux * off, sy = y1 + uy * off, ex = x2 - ux * off, ey = y2 - uy * off;
            const mx = (sx + ex) / 2 - uy * 18, my = (sy + ey) / 2 + ux * 18; // curve so that a->b and b->a separate
            const kind = highlight ? highlight(d, e) : null;
            const col = kind === "dir" ? t.acc : kind === "mutual" ? t.warn : t.muted;
            return (React.createElement("path", { key: `${d},${e}`, d: `M${sx},${sy} Q${mx},${my} ${ex},${ey}`, className: "edge", stroke: col, strokeOpacity: String(0.25 + 0.75 * (v / max)), strokeWidth: String(0.6 + 5 * (v / max)), markerEnd: `url(#${uid}${kind === "dir" ? "a" : kind === "mutual" ? "b" : "c"})` },
                React.createElement("title", null, `${names[e]} → ${names[d]}: ${v.toFixed(4)}`)));
        }),
        names.map((nm, i) => {
            const [x, y] = pos[i];
            const lx = cx + (R + 34) * Math.cos(ang(i)), ly = cy + (R + 34) * Math.sin(ang(i));
            return (React.createElement(React.Fragment, { key: nm + i },
                React.createElement("circle", { cx: String(x), cy: String(y), r: "15", fill: t.bg, stroke: t.acc, strokeWidth: "1.5" },
                    React.createElement("title", null, `${nm}: self-excitation ${(matrix[i][i] || 0).toFixed(3)}`)),
                React.createElement("text", { x: String(lx), y: String(ly + 4), textAnchor: "middle" }, nm)));
        })));
}
},
"src/components/plot": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.ThemeRev = void 0;
exports.Plot = Plot;
exports.Tex = Tex;
/* A Plotly chart as a React component, KaTeX formulas, and the theme revision that makes both follow light/dark. */
const React = __importStar(require("react"));
const react_1 = require("react");
const charts_1 = require("../charts");
/** Bumped whenever the host page switches light/dark: charts redraw with the new colours. */
exports.ThemeRev = (0, react_1.createContext)(0);
/**
 * A chart drawn by fig() whenever one of deps changes, the theme changes, or the chart crosses the narrow width
 * (where legend entries and axis titles are wrapped). Draws are serialised; the chart is purged on unmount.
 */
function Plot({ fig, deps, tall }) {
    const ref = (0, react_1.useRef)(null);
    const rev = (0, react_1.useContext)(exports.ThemeRev);
    const [narrowRev, setNarrowRev] = (0, react_1.useState)(0);
    const [err, setErr] = (0, react_1.useState)(null);
    const figRef = (0, react_1.useRef)(fig);
    figRef.current = fig;
    const s = (0, react_1.useRef)({ busy: false, again: false, alive: true, narrow: false });
    async function draw() {
        const st = s.current;
        if (st.busy) {
            st.again = true;
            return;
        }
        st.busy = true;
        try {
            do {
                st.again = false;
                const el = ref.current;
                if (!el || !st.alive)
                    break;
                const f = figRef.current();
                if (!f)
                    continue;
                st.narrow = (0, charts_1.isNarrow)(el);
                await (0, charts_1.plot)(el, f.traces, f.layout || {});
            } while (st.again && st.alive);
            setErr(null);
        }
        catch (e) {
            console.error(e);
            if (st.alive)
                setErr(String(e.message || e));
        }
        finally {
            st.busy = false;
        }
    }
    (0, react_1.useEffect)(() => { void draw(); }, [...deps, rev, narrowRev]);
    (0, react_1.useEffect)(() => {
        const el = ref.current;
        const st = s.current;
        st.alive = true;
        let ro = null;
        if (el && typeof ResizeObserver !== "undefined") {
            ro = new ResizeObserver(() => { if ((0, charts_1.isNarrow)(el) !== st.narrow)
                setNarrowRev((n) => n + 1); });
            ro.observe(el);
        }
        return () => {
            st.alive = false;
            if (ro)
                ro.disconnect();
            if (el && window.Plotly)
                window.Plotly.purge(el);
        };
    }, []);
    return (React.createElement(React.Fragment, null,
        React.createElement("div", { ref: ref, className: tall ? "hmd-plot tall" : "hmd-plot" }),
        err ? React.createElement("div", { className: "hmd-err" },
            "Chart not drawn: ",
            err) : null));
}
/** A display formula (KaTeX from the CDN; the raw TeX in monospace if KaTeX cannot load). */
function Tex({ src, display = true }) {
    const ref = (0, react_1.useRef)(null);
    (0, react_1.useEffect)(() => { if (ref.current)
        void (0, charts_1.tex)(ref.current, src, display); }, [src, display]);
    return React.createElement("div", { className: "hmd-math", ref: ref });
}
},
"src/components/ui": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.Panel = Panel;
exports.Kpi = Kpi;
exports.Badge = Badge;
exports.Ext = Ext;
exports.Dl = Dl;
exports.Table = Table;
exports.Slider = Slider;
exports.Select = Select;
exports.Segmented = Segmented;
/* Building blocks of the terminal: panels, KPI tiles, badges, a sortable table and the controls. */
const React = __importStar(require("react"));
const react_1 = require("react");
const format_1 = require("../format");
function Panel({ span, title, children }) {
    return React.createElement("div", { className: `hmd-panel hmd-s${span}` },
        title ? React.createElement("h3", null, title) : null,
        children);
}
function Kpi({ v, l }) {
    return React.createElement("div", { className: "hmd-kpi" },
        React.createElement("div", { className: "v" }, v),
        React.createElement("div", { className: "l" }, l));
}
function Badge({ kind, children }) {
    return React.createElement("span", { className: `hmd-badge ${kind}` }, children);
}
/** An external link that opens in a new tab. */
function Ext({ href, children }) {
    return React.createElement("a", { href: href, target: "_blank", rel: "noopener" }, children);
}
/** A download link to a file under web/data. */
function Dl({ href, children }) {
    return React.createElement("a", { href: href, download: "" }, children);
}
/** A raw cell value as text: missing values as an en dash, false as an empty cell. */
function cellText(v) {
    if (v == null)
        return "–";
    if (v === false)
        return null;
    if (typeof v === "string" || typeof v === "number")
        return v;
    if (Array.isArray(v))
        return v.map(String).join("");
    return String(v);
}
/** Sortable table: a header click sorts by that column, descending first, and a second click reverses. */
function Table({ rows, columns, sortKey, dir }) {
    const [sort, setSort] = (0, react_1.useState)({ key: sortKey || null, dir: dir || -1 });
    const data = [...rows];
    const k = sort.key;
    if (k)
        data.sort((a, b) => {
            const x = a[k], y = b[k];
            if (typeof x === "number" && typeof y === "number")
                return sort.dir * (x - y);
            return sort.dir * String(x).localeCompare(String(y));
        });
    return (React.createElement("div", { className: "hmd-tablewrap" },
        React.createElement("table", null,
            React.createElement("thead", null,
                React.createElement("tr", null, columns.map((c, j) => (React.createElement("th", { key: j, className: "sortable", title: "Sort", scope: "col", onClick: () => setSort((s) => ({ key: c.key, dir: s.key === c.key ? -s.dir : -1 })) }, c.label + (sort.key === c.key ? (sort.dir > 0 ? " ▲" : " ▼") : "")))))),
            React.createElement("tbody", null, data.map((r, i) => (React.createElement("tr", { key: i }, columns.map((c, j) => {
                const cls = ((c.num ? "n " : "") + (c.cls ? c.cls(r) || "" : "")).trim();
                return React.createElement("td", { key: j, className: cls || undefined }, c.render ? c.render(r) : c.fmt ? c.fmt(r[c.key], r) : cellText(r[c.key]));
            }))))))));
}
// ------------------------------------------------------------------------------------------------ controls
const idOf = (prefix, uid) => prefix + uid.replace(/[^\w-]/g, "");
/** Range control with its live value. */
function Slider({ label, min, max, step, value, onInput, digits = 2 }) {
    const id = idOf("hmd-" + label.replace(/\W+/g, "-").toLowerCase() + "-", (0, react_1.useId)());
    return (React.createElement("div", { className: "hmd-ctl" },
        React.createElement("label", { htmlFor: id },
            React.createElement("span", null, label),
            React.createElement("b", null, (0, format_1.fmt)(value, digits))),
        React.createElement("input", { type: "range", min: min, max: max, step: step, value: value, id: id, onChange: (e) => onInput(+e.target.value) })));
}
function Select({ label, options, value, onChange }) {
    const id = idOf("hmd-sel-", (0, react_1.useId)());
    return (React.createElement("div", { className: "hmd-ctl" },
        React.createElement("label", { htmlFor: id },
            React.createElement("span", null, label)),
        React.createElement("select", { id: id, value: value, onChange: (e) => onChange(e.target.value) }, options.map(([v, t]) => React.createElement("option", { key: v, value: v }, t)))));
}
function Segmented({ options, value, onChange }) {
    return (React.createElement("div", { className: "hmd-seg", role: "group" }, options.map(([v, t]) => React.createElement("button", { key: v, type: "button", "aria-pressed": v === value, onClick: () => onChange(v) }, t))));
}
},
"src/data": function(require, module, exports){
"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
exports.state = exports.dataUrl = exports.DATA_FILES = void 0;
exports.load = load;
exports.hasSim = hasSim;
/** Cache-busting query of the entry script (?v=<content stamp>), reused for every data file. */
const VQ = new URL(__HMD_URL).search;
/** web/ (or /apps/hawkes-detective/ on the website): the folder holding app/, data/ and vendor/. */
const BASE = new URL("../", __HMD_URL);
exports.DATA_FILES = ["overview", "itch", "itch_days", "networks", "daily", "edgar", "live"];
const cache = {};
/** Fetch web/data/<name>.json once. */
function load(name) {
    let p = cache[name];
    if (!p) {
        p = fetch(new URL(`data/${name}.json${VQ}`, BASE)).then((r) => {
            if (!r.ok)
                throw new Error(`${name}.json: HTTP ${r.status}`);
            return r.json();
        });
        cache[name] = p;
    }
    return p;
}
/** Absolute URL of a file under web/data (for download links), valid standalone and embedded. */
const dataUrl = (path) => new URL(path, new URL("data/", BASE)).href;
exports.dataUrl = dataUrl;
const nums = (x) => Array.isArray(x) && x.length > 0;
const quant = (q) => !!q && nums(q.q05) && nums(q.q50) && nums(q.q95);
/** True when a snapshot carries a complete `sim` object (scripts/export_web.py adds it). */
function hasSim(s) {
    return !!s && typeof s === "object" && nums(s.example_hawkes) && nums(s.example_poisson) && !!s.count_hist
        && nums(s.count_hist.k) && nums(s.count_hist.observed) && nums(s.count_hist.hawkes) && nums(s.count_hist.poisson)
        && !!s.fano && nums(s.fano.width_s) && nums(s.fano.observed) && quant(s.fano.hawkes) && quant(s.fano.poisson);
}
/** Shared simulation state: the Estimation and Alerts tabs use the Simulator's latest path. Survives tab switches. */
exports.state = {
    sim: null,
    params: { family: "exponential", mu: 0.6, alpha: 0.6, beta: 1.5, c: 0.2, theta: 1.2, T: 400, seed: 7, method: "branching" },
};
},
"src/engine": function(require, module, exports){
"use strict";
/* Hawkes Market Detective - browser engine.
   A TypeScript port of the core of src/hawkes_detective (univariate exponential and power-law Hawkes processes):
   seeded simulation, decay sums, likelihood, profile maximum likelihood, EM, time-rescaling diagnostics.
   Checked against values computed in Python (web/data/golden.json) by web/tests/engine.test.ts, which
   `python scripts/build_web.py --test` runs in V8. No DOM access: the module also runs inside the build. */
Object.defineProperty(exports, "__esModule", { value: true });
exports.makeRng = makeRng;
exports.expKernel = expKernel;
exports.powerLawKernel = powerLawKernel;
exports.simulateBranching = simulateBranching;
exports.simulateOgata = simulateOgata;
exports.decaySums = decaySums;
exports.intensityExp = intensityExp;
exports.intensityPowerLaw = intensityPowerLaw;
exports.compensatorExp = compensatorExp;
exports.compensatorPowerLaw = compensatorPowerLaw;
exports.loglikExp = loglikExp;
exports.loglikPowerLaw = loglikPowerLaw;
exports.poissonFit = poissonFit;
exports.profileAt = profileAt;
exports.fitExp = fitExp;
exports.emExp = emExp;
exports.responsibilities = responsibilities;
exports.rescaledGaps = rescaledGaps;
exports.ksExp = ksExp;
exports.qqExp = qqExp;
exports.borelPmf = borelPmf;
exports.linspace = linspace;
/** xoshiro128** seeded PRNG with exponential and Poisson draws. */
function makeRng(seed) {
    let s0 = 0x9e3779b9 ^ seed, s1 = 0x243f6a88 ^ (seed * 7 + 1), s2 = 0xb7e15162 ^ (seed * 13 + 3), s3 = 0x7f4a7c15 ^ (seed * 31 + 5);
    const rotl = (x, k) => (x << k) | (x >>> (32 - k));
    function next() {
        const r = Math.imul(rotl(Math.imul(s1, 5), 7), 9);
        const t = s1 << 9;
        s2 ^= s0;
        s3 ^= s1;
        s1 ^= s2;
        s0 ^= s3;
        s2 ^= t;
        s3 = rotl(s3, 11);
        return (r >>> 0) / 4294967296;
    }
    for (let i = 0; i < 20; i++)
        next();
    const random = () => { let u = next(); while (u === 0)
        u = next(); return u; };
    return {
        random,
        exponential: (rate) => -Math.log(random()) / rate,
        poisson(lam) {
            if (lam <= 0)
                return 0;
            if (lam < 30) {
                const L = Math.exp(-lam);
                let k = 0, p = 1;
                do {
                    k++;
                    p *= random();
                } while (p > L);
                return k - 1;
            }
            // normal approximation for large means (only used for immigrant counts)
            const u1 = random(), u2 = random();
            return Math.max(0, Math.round(lam + Math.sqrt(lam) * Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2)));
        },
    };
}
function expKernel(alpha, beta) {
    return {
        family: "exponential", alpha, beta,
        density: (t) => (t > 0 ? beta * Math.exp(-beta * t) : 0),
        cdf: (t) => (t > 0 ? -Math.expm1(-beta * t) : 0),
        sample: (rng) => rng.exponential(beta),
        meanLag: () => 1 / beta,
    };
}
function powerLawKernel(alpha, c, theta) {
    return {
        family: "power_law", alpha, c, theta,
        density: (t) => (t > 0 ? theta * Math.pow(c, theta) * Math.pow(t + c, -1 - theta) : 0),
        cdf: (t) => (t > 0 ? -Math.expm1(-theta * Math.log1p(t / c)) : 0),
        sample: (rng) => c * Math.expm1(-Math.log(rng.random()) / theta),
        meanLag: () => (theta > 1 ? c / (theta - 1) : Infinity),
    };
}
/** Cluster (branching) simulation on [0, T) with burn-in. Returns sorted times, parent index, generation, cluster id. */
function simulateBranching(mu, kernel, T, seed, burnIn = 0, maxEvents = 200000) {
    if (kernel.alpha >= 1)
        throw new Error("branching ratio must be < 1");
    const rng = makeRng(seed);
    const start = -burnIn;
    const ev = [];
    let t = start;
    while (true) {
        t += rng.exponential(mu);
        if (t >= T)
            break;
        ev.push({ t, p: -1, g: 0 });
    }
    let gen = ev.map((_, i) => i);
    let g = 0;
    while (gen.length) {
        g++;
        const next = [];
        for (const i of gen) {
            const k = rng.poisson(kernel.alpha);
            for (let j = 0; j < k; j++) {
                const ct = ev[i].t + kernel.sample(rng);
                if (ct < T) {
                    ev.push({ t: ct, p: i, g });
                    next.push(ev.length - 1);
                }
            }
        }
        if (ev.length > maxEvents)
            throw new Error("too many events");
        gen = next;
    }
    const order = ev.map((_, i) => i).sort((a, b) => ev[a].t - ev[b].t);
    const keep = order.filter((o) => ev[o].t >= 0);
    const newIndex = new Map();
    keep.forEach((o, i) => newIndex.set(o, i));
    const times = keep.map((o) => ev[o].t);
    const parent = keep.map((o) => (ev[o].p >= 0 && newIndex.has(ev[o].p) ? newIndex.get(ev[o].p) : -1));
    const generation = keep.map((o) => ev[o].g);
    const cluster = parent.map((_, i) => i);
    for (let i = 0; i < parent.length; i++)
        if (parent[i] >= 0)
            cluster[i] = cluster[parent[i]];
    return { times, parent, generation, cluster };
}
/** Ogata thinning for a non-increasing kernel; records every proposal. */
function simulateOgata(mu, kernel, T, seed, maxEvents = 100000) {
    const rng = makeRng(seed);
    const times = [];
    const trace = { t: [], bound: [], lam: [], accepted: [] };
    const isExp = kernel.family === "exponential";
    const beta = kernel.family === "exponential" ? kernel.beta : NaN;
    let t = 0, excite = 0;
    // Excitation at s from the accepted events. With `right` set it is the right limit at s: an event at s itself adds
    // its full jump phi(0+) (the density is 0 at lag 0). The thinning bound needs this limit just after an event; adding
    // a small offset to s instead stops working once s is large enough for s + offset to round back to s.
    const excitation = (s, right = false) => {
        if (isExp)
            return excite * Math.exp(-beta * (s - t));
        let v = 0;
        for (let j = times.length - 1; j >= 0; j--) {
            const lag = s - times[j];
            v += kernel.alpha * kernel.density(right ? Math.max(lag, Number.MIN_VALUE) : lag);
        }
        return v;
    };
    while (true) {
        const bound = mu + (isExp ? excite : excitation(t, true));
        const s = t + rng.exponential(bound);
        if (s >= T)
            break;
        const ex = excitation(s);
        const lam = mu + ex;
        const acc = rng.random() * bound <= lam;
        trace.t.push(s);
        trace.bound.push(bound);
        trace.lam.push(lam);
        trace.accepted.push(acc);
        if (isExp)
            excite = ex;
        t = s;
        if (acc) {
            times.push(s);
            if (isExp)
                excite += kernel.alpha * beta;
            if (times.length > maxEvents)
                throw new Error("too many events");
        }
    }
    return { times, trace };
}
/** S(q) = sum_{t_j < q} exp(-beta (q - t_j)) for sorted times and sorted queries (strict inequality, ties excluded). */
function decaySums(times, query, beta) {
    const out = new Float64Array(query.length);
    let j = 0, s = 0, tp = -Infinity, pending = 0;
    for (let k = 0; k < query.length; k++) {
        const q = query[k];
        while (j < times.length && times[j] < q) {
            const tj = times[j];
            if (tj > tp) {
                if (tp > -Infinity)
                    s = Math.exp(-beta * (tj - tp)) * (s + pending);
                pending = 0;
                tp = tj;
            }
            pending++;
            j++;
        }
        out[k] = tp === -Infinity ? 0 : Math.exp(-beta * (q - tp)) * (s + pending);
    }
    return out;
}
function intensityExp(times, grid, mu, alpha, beta) {
    const S = decaySums(times, grid, beta);
    return Array.from(S, (v) => mu + alpha * beta * v);
}
function intensityPowerLaw(times, grid, mu, alpha, c, theta) {
    const k = powerLawKernel(alpha, c, theta);
    return grid.map((q) => { let v = mu; for (const tj of times) {
        if (tj >= q)
            break;
        v += alpha * k.density(q - tj);
    } return v; });
}
/** Compensator Lambda(q) from 0 for the exponential kernel: mu q + alpha [N(q-) - S(q)]. */
function compensatorExp(times, query, mu, alpha, beta) {
    const S = decaySums(times, query, beta);
    let j = 0;
    return query.map((q, k) => { while (j < times.length && times[j] < q)
        j++; return mu * q + alpha * (j - S[k]); });
}
function compensatorPowerLaw(times, query, mu, alpha, c, theta) {
    return query.map((q) => {
        let v = mu * q;
        for (const tj of times) {
            if (tj >= q)
                break;
            v += alpha * -Math.expm1(-theta * Math.log1p((q - tj) / c));
        }
        return v;
    });
}
function loglikExp(times, T, mu, alpha, beta) {
    const A = decaySums(times, times, beta);
    let ll = 0;
    for (let i = 0; i < times.length; i++) {
        const l = mu + alpha * beta * A[i];
        if (!(l > 0))
            return -Infinity;
        ll += Math.log(l);
    }
    let c = 0;
    for (const t of times)
        c += -Math.expm1(-beta * (T - t));
    return ll - mu * T - alpha * c;
}
function loglikPowerLaw(times, T, mu, alpha, c, theta) {
    const lam = intensityPowerLaw(times, times, mu, alpha, c, theta);
    let ll = 0;
    for (const l of lam)
        ll += Math.log(l);
    let comp = mu * T;
    for (const t of times)
        comp += alpha * -Math.expm1(-theta * Math.log1p((T - t) / c));
    return ll - comp;
}
function poissonFit(times, T) {
    const mu = times.length / T;
    return { mu, loglik: times.length > 0 ? times.length * Math.log(mu) - mu * T : 0, se: Math.sqrt(times.length) / T };
}
/** Maximise f(mu, a) = sum log(mu + a x_i) - mu T - a c over mu, a >= 0 (concave; projected Newton). */
function innerMax(x, T, c, init) {
    let mu = init ? init[0] : (0.5 * x.length) / T, a = init ? init[1] : 0.3;
    const f = (m, al) => { let s = 0; for (const xi of x) {
        const l = m + al * xi;
        if (!(l > 0))
            return -Infinity;
        s += Math.log(l);
    } return s - m * T - al * c; };
    let fv = f(mu, a);
    for (let it = 0; it < 100; it++) {
        let g0 = -T, g1 = -c, h00 = 0, h01 = 0, h11 = 0;
        for (const xi of x) {
            const l = mu + a * xi, r = 1 / l, r2 = r * r;
            g0 += r;
            g1 += xi * r;
            h00 -= r2;
            h01 -= xi * r2;
            h11 -= xi * xi * r2;
        }
        let d0, d1;
        const atZero = a <= 0 && g1 <= 0;
        if (atZero) {
            d0 = -g0 / h00;
            d1 = 0;
        }
        else {
            const det = h00 * h11 - h01 * h01;
            d0 = -(h11 * g0 - h01 * g1) / det;
            d1 = -(-h01 * g0 + h00 * g1) / det;
            if (!isFinite(d0) || !isFinite(d1)) {
                d0 = g0 * 1e-6;
                d1 = g1 * 1e-6;
            }
        }
        let step = 1, ok = false, nm = mu, na = a, nf = fv;
        for (let k = 0; k < 60; k++) {
            nm = Math.max(mu + step * d0, 1e-12);
            na = Math.max(a + step * d1, 0);
            nf = f(nm, na);
            if (isFinite(nf) && nf >= fv - 1e-12) {
                ok = true;
                break;
            }
            step /= 2;
        }
        if (!ok)
            break;
        const change = nf - fv;
        mu = nm;
        a = na;
        fv = nf;
        if (Math.abs(change) < 1e-11 * Math.max(1, Math.abs(fv)))
            break;
    }
    return { mu, alpha: a, loglik: fv };
}
/** Profile log-likelihood at a given decay, with the inner (mu, alpha) solved exactly. */
function profileAt(times, T, beta, init) {
    const S = decaySums(times, times, beta);
    const x = Array.from(S, (v) => beta * v);
    let c = 0;
    for (const t of times)
        c += -Math.expm1(-beta * (T - t));
    return innerMax(x, T, c, init);
}
/** Exponential Hawkes MLE: log-spaced grid over beta, then golden-section refinement. */
function fitExp(times, T, nGrid = 28) {
    const gaps = [];
    for (let i = 1; i < times.length; i++)
        if (times[i] > times[i - 1])
            gaps.push(times[i] - times[i - 1]);
    gaps.sort((a, b) => a - b);
    const med = gaps.length ? gaps[Math.floor(gaps.length / 2)] : T / Math.max(times.length, 1);
    const lo = Math.log(2 / T), hi = Math.log(Math.max(1000 / med, 4 / T));
    const grid = [], prof = [];
    let best = -Infinity, kb = 0;
    for (let i = 0; i < nGrid; i++) {
        const b = Math.exp(lo + ((hi - lo) * i) / (nGrid - 1));
        const r = profileAt(times, T, b);
        grid.push(b);
        prof.push(r.loglik);
        if (r.loglik > best) {
            best = r.loglik;
            kb = i;
        }
    }
    let a = Math.log(grid[Math.max(kb - 1, 0)]), bnd = Math.log(grid[Math.min(kb + 1, nGrid - 1)]);
    const gr = (Math.sqrt(5) - 1) / 2;
    let x1 = bnd - gr * (bnd - a), x2 = a + gr * (bnd - a);
    let f1 = profileAt(times, T, Math.exp(x1)).loglik, f2 = profileAt(times, T, Math.exp(x2)).loglik;
    for (let it = 0; it < 80 && bnd - a > 1e-9; it++) {
        if (f1 > f2) {
            bnd = x2;
            x2 = x1;
            f2 = f1;
            x1 = bnd - gr * (bnd - a);
            f1 = profileAt(times, T, Math.exp(x1)).loglik;
        }
        else {
            a = x1;
            x1 = x2;
            f1 = f2;
            x2 = a + gr * (bnd - a);
            f2 = profileAt(times, T, Math.exp(x2)).loglik;
        }
    }
    let beta = Math.exp((a + bnd) / 2);
    let r = profileAt(times, T, beta);
    if (best > r.loglik) {
        beta = grid[kb];
        r = profileAt(times, T, beta);
    }
    // standard errors: (mu, alpha) from the inner Hessian, log beta from the profile curvature
    const S = decaySums(times, times, beta);
    let h00 = 0, h01 = 0, h11 = 0;
    for (let i = 0; i < times.length; i++) {
        const xi = beta * S[i];
        const l = r.mu + r.alpha * xi;
        const r2 = 1 / (l * l);
        h00 += r2;
        h01 += xi * r2;
        h11 += xi * xi * r2;
    }
    const det = h00 * h11 - h01 * h01;
    const h = 1e-3, lb = Math.log(beta);
    const fp = profileAt(times, T, Math.exp(lb + h)).loglik, fm = profileAt(times, T, Math.exp(lb - h)).loglik;
    const curv = -(fp - 2 * r.loglik + fm) / (h * h);
    return {
        mu: r.mu, alpha: r.alpha, beta, loglik: r.loglik,
        se: { mu: Math.sqrt(h11 / det), alpha: r.alpha > 0 ? Math.sqrt(h00 / det) : NaN, beta: curv > 0 ? beta / Math.sqrt(curv) : NaN },
        profile: { beta: grid, loglik: prof },
    };
}
/** EM for the exponential kernel (O(n) per iteration); returns the trajectory. */
function emExp(times, T, iters = 60, start) {
    let mu = start ? start.mu : (0.5 * times.length) / T, alpha = start ? start.alpha : 0.5, beta = start ? start.beta : (10 * times.length) / T;
    const hist = [];
    for (let it = 0; it < iters; it++) {
        const A = decaySums(times, times, beta);
        // U_i = sum (t_i - t_j) e^{-beta (t_i - t_j)} via a second recursion
        const U = new Float64Array(times.length);
        let u = 0, s = 0;
        for (let i = 1; i < times.length; i++) {
            const d = times[i] - times[i - 1], e = Math.exp(-beta * d);
            u = e * (u + d * (s + 1));
            s = e * (s + 1);
            U[i] = u;
        }
        let ll = 0, imm = 0, off = 0, lag = 0;
        for (let i = 0; i < times.length; i++) {
            const l = mu + alpha * beta * A[i];
            ll += Math.log(l);
            imm += mu / l;
            off += (alpha * beta * A[i]) / l;
            lag += (alpha * beta * U[i]) / l;
        }
        let c0 = 0;
        for (const t of times)
            c0 += -Math.expm1(-beta * (T - t));
        ll -= mu * T + alpha * c0;
        hist.push({ iter: it + 1, loglik: ll, mu, alpha, beta });
        mu = imm / T;
        // M-step for beta with the edge correction (alpha profiled out):
        //   N_off / b - L - N_off * S1(b) / S0(b) = 0,  S0 = sum (1 - e^{-b(T - t)}),  S1 = sum (T - t) e^{-b(T - t)}
        const score = (b) => {
            let s0 = 0, s1 = 0;
            for (const t of times) {
                const e = Math.exp(-b * (T - t));
                s0 += 1 - e;
                s1 += (T - t) * e;
            }
            return off / b - lag - (off * s1) / s0;
        };
        let lo = beta / 50, hi = beta * 50;
        if (score(lo) > 0 && score(hi) < 0) {
            for (let k = 0; k < 100; k++) {
                const mid = Math.sqrt(lo * hi);
                if (score(mid) > 0)
                    lo = mid;
                else
                    hi = mid;
                if (hi / lo < 1 + 1e-13)
                    break;
            }
            beta = Math.sqrt(lo * hi);
        }
        else if (lag > 0) {
            beta = off / lag;
        }
        let c1 = 0;
        for (const t of times)
            c1 += -Math.expm1(-beta * (T - t));
        alpha = off / c1;
    }
    return hist;
}
/** E-step responsibilities p_ij for the first n events (diagonal = immigrant probability). */
function responsibilities(times, mu, alpha, beta, n = 60) {
    const m = Math.min(n, times.length);
    const P = [];
    for (let i = 0; i < m; i++) {
        const row = new Array(m).fill(0);
        let lam = mu;
        for (let j = 0; j < i; j++) {
            const v = alpha * beta * Math.exp(-beta * (times[i] - times[j]));
            row[j] = v;
            lam += v;
        }
        row[i] = mu;
        for (let j = 0; j <= i; j++)
            row[j] /= lam;
        P.push(row);
    }
    return P;
}
function rescaledGaps(comp) {
    const xi = [];
    let prev = 0;
    for (const c of comp) {
        xi.push(c - prev);
        prev = c;
    }
    return xi;
}
/** One-sample KS test against Exp(1) with the Kolmogorov limit distribution. */
function ksExp(xi) {
    const u = xi.map((x) => -Math.expm1(-x)).sort((a, b) => a - b);
    const n = u.length;
    let D = 0;
    for (let i = 0; i < n; i++)
        D = Math.max(D, (i + 1) / n - u[i], u[i] - i / n);
    const x = (Math.sqrt(n) + 0.12 + 0.11 / Math.sqrt(n)) * D;
    let p = 0;
    if (x < 0.2)
        p = 1;
    else
        for (let k = 1; k <= 100; k++)
            p += 2 * (k % 2 ? 1 : -1) * Math.exp(-2 * k * k * x * x);
    return { D, p: Math.min(Math.max(p, 0), 1), n };
}
function qqExp(xi, nPoints = 100) {
    const s = [...xi].sort((a, b) => a - b);
    const theo = [], emp = [];
    for (let i = 0; i < nPoints; i++) {
        const p = (i + 0.5) / nPoints;
        theo.push(-Math.log1p(-p));
        const pos = p * (s.length - 1), lo = Math.floor(pos), hi = Math.ceil(pos);
        emp.push(s[lo] + (s[hi] - s[lo]) * (pos - lo));
    }
    return { theo, emp };
}
function borelPmf(k, n) {
    let lg = 0;
    for (let i = 2; i <= k; i++)
        lg += Math.log(i);
    return Math.exp(-n * k + (k - 1) * Math.log(n * k) - lg);
}
function linspace(a, b, n) {
    return Array.from({ length: n }, (_, i) => a + ((b - a) * i) / (n - 1));
}
},
"src/format": function(require, module, exports){
"use strict";
/* Number and time formatting shared by the tabs (no DOM). */
Object.defineProperty(exports, "__esModule", { value: true });
exports.dayLabel = exports.hhmm = exports.int = exports.pct = void 0;
exports.fmt = fmt;
exports.median = median;
/** Fixed decimals; null, NaN and anything that is not a number as an en dash. */
function fmt(x, d = 2) {
    if (x == null || typeof x !== "number" || !isFinite(x))
        return "–";
    return x.toFixed(d);
}
/** A share as a percentage. */
const pct = (x, d = 0) => (x == null || !isFinite(x) ? "–" : (100 * x).toFixed(d) + "%");
exports.pct = pct;
/** A rounded count with thousands separators. */
const int = (x) => (x == null || !isFinite(x) ? "–" : Math.round(x).toLocaleString("en-US"));
exports.int = int;
/** Seconds after 09:30 ET as hh:mm. */
const hhmm = (s) => {
    const m = 570 + s / 60;
    return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(Math.floor(m % 60)).padStart(2, "0")}`;
};
exports.hhmm = hhmm;
/** 20191230 -> 2019-12-30. */
const dayLabel = (d) => { const s = String(d); return `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}`; };
exports.dayLabel = dayLabel;
/** Median of the finite numbers (NaN if none). */
function median(v) {
    const a = v.filter((x) => typeof x === "number" && isFinite(x)).sort((x, y) => x - y);
    if (!a.length)
        return NaN;
    const m = Math.floor(a.length / 2);
    return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}
},
"src/main": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
/* Hawkes Market Detective research terminal: mounts into #hmd-app, standalone (web/index.html) or embedded in a page. */
const React = __importStar(require("react"));
const client_1 = require("react-dom/client");
const app_1 = require("./app");
const charts_1 = require("./charts");
const host = document.getElementById("hmd-app");
if (host && !host.dataset.hmdMounted) {
    host.dataset.hmdMounted = "1";
    host.classList.add("hmd");
    (0, charts_1.setRoot)(host);
    host.replaceChildren();
    (0, client_1.createRoot)(host).render(React.createElement(app_1.App, { host: host }));
}
},
"src/protocol": function(require, module, exports){
"use strict";
/* How each experiment record came about, from its id and question. docs/RESEARCH_REPORT.md gives the details. */
Object.defineProperty(exports, "__esModule", { value: true });
exports.protocol = protocol;
/**
 * Protocol label of an experiment record.
 *
 * - Q1-Q5: the five pre-registered questions (docs/PREREGISTRATION.md).
 * - X1-X4: the pre-registration's "additional pre-specified analyses".
 * - M1-M7 and the X "-DAYS" records: the seven new days of addendum 1, registered before those days were analysed.
 * - S1-S3: synthetic checks with known answers.
 * - L1: the live session, exploratory.
 * - R1-R4: robustness studies added after every pre-registered result was known.
 * - "-YF": a re-run on Yahoo Finance prices (the no-WRDS mode), added later.
 */
function protocol(e) {
    const id = String(e.experiment_id ?? ""), q = String(e.question ?? "");
    if (id.endsWith("-YF"))
        return "Yahoo-only re-run, added later";
    if (/^R\d/.test(q))
        return "robustness, not pre-registered";
    if (q === "L1")
        return "exploratory (live)";
    if (/^S\d/.test(q))
        return "synthetic check";
    if (/^M\d/.test(q) || id.endsWith("-DAYS"))
        return "pre-registered, addendum 1";
    if (/^Q\d/.test(q))
        return "pre-registered question";
    if (/^X\d/.test(q))
        return "pre-registered, additional";
    return "";
}
},
"src/tabs/alerts": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.Alerts = Alerts;
/* Alerts & trading: an intensity alert on the Simulator's path, then the pre-registered alert and trading checks. */
const React = __importStar(require("react"));
const react_1 = require("react");
const charts_1 = require("../charts");
const plot_1 = require("../components/plot");
const ui_1 = require("../components/ui");
const data_1 = require("../data");
const E = __importStar(require("../engine"));
const format_1 = require("../format");
/** The Simulator's latest exponential-kernel path, or one simulated from its settings (not stored). */
function demoPath() {
    const S = data_1.state.sim;
    if (S && S.params.family === "exponential")
        return S;
    const p = data_1.state.params;
    return { ...E.simulateBranching(p.mu, E.expKernel(p.alpha, p.beta), p.T, p.seed, 60), params: { ...p, family: "exponential" } };
}
const mean = (v) => v.reduce((a, b) => a + b, 0) / Math.max(v.length, 1);
function Alerts({ D }) {
    const I = D.itch, Dl_ = D.daily;
    const [k, setK] = (0, react_1.useState)(2.5);
    const S = (0, react_1.useMemo)(demoPath, []);
    const pooled = Dl_.alerts;
    const pr = (w, r) => pooled.find((x) => x.window === w && x.rule === r) || {};
    // the demo: alert while lambda / stationary mean > k, and what happens in the next few seconds
    const demo = (0, react_1.useMemo)(() => {
        const P = S.params, x = S.times;
        const grid = E.linspace(0, P.T, 1200);
        const lam = E.intensityExp(x, grid, P.mu, P.alpha, P.beta);
        const mbar = P.mu / (1 - P.alpha);
        const flag = lam.map((v) => v / mbar > k);
        const hzn = 2 / P.beta + 2;
        const next = grid.map((g) => { let n = 0; for (const v of x)
            if (v > g && v <= g + hzn)
                n++; return n; });
        const on = next.filter((_, i) => flag[i]), off = next.filter((_, i) => !flag[i]);
        return { P, x, grid, lam, mbar, flag, hzn, on, off };
    }, [S, k]);
    return (React.createElement("div", { className: "hmd-grid" },
        React.createElement(ui_1.Panel, { span: 12, title: "Event-intensity alerts" },
            React.createElement("p", null, "An alert fires when the intensity, computed only from past events, is unusually high. Below: try it on the Simulator's path, then see how the pre-registered alert rules did on real data."),
            React.createElement("div", { className: "hmd-controls" },
                React.createElement(ui_1.Slider, { label: "alert when lambda / stationary mean >", min: 1.2, max: 6, step: 0.1, value: k, onInput: setK, digits: 1 })),
            React.createElement(plot_1.Plot, { tall: true, deps: [demo], fig: () => {
                    const t = (0, charts_1.theme)(), { P, x, grid, lam, mbar, flag } = demo;
                    const shapes = [];
                    let s0 = null;
                    flag.forEach((f, i) => {
                        if (f && s0 === null)
                            s0 = grid[i];
                        if ((!f || i === flag.length - 1) && s0 !== null) {
                            shapes.push({ type: "rect", x0: s0, x1: grid[i], y0: 0, y1: 1, yref: "paper", fillcolor: t.warn, opacity: 0.15, line: { width: 0 } });
                            s0 = null;
                        }
                    });
                    return {
                        traces: [
                            { x: grid, y: lam, mode: "lines", name: "lambda(t)", line: { color: t.acc, width: 1.2 } },
                            { x: [0, P.T], y: [k * mbar, k * mbar], mode: "lines", name: "alert threshold", line: { color: t.warn, dash: "dash" } },
                            { x, y: x.map(() => 0), mode: "markers", name: "events", marker: { symbol: "line-ns-open", size: 9, color: t.ink } },
                        ],
                        layout: { shapes, xaxis: { title: { text: "time (s), Simulator path" } }, yaxis: { title: { text: "intensity" } } },
                    };
                } }),
            React.createElement("div", { className: "hmd-kpis" },
                React.createElement(ui_1.Kpi, { v: (0, format_1.pct)(mean(demo.flag.map(Number)), 1), l: "time on alert" }),
                React.createElement(ui_1.Kpi, { v: (0, format_1.fmt)(mean(demo.on), 2), l: `events in next ${(0, format_1.fmt)(demo.hzn, 1)} s, alert on` }),
                React.createElement(ui_1.Kpi, { v: (0, format_1.fmt)(mean(demo.off), 2), l: "same, alert off" }),
                React.createElement(ui_1.Kpi, { v: demo.off.length && demo.on.length ? (0, format_1.fmt)(mean(demo.on) / mean(demo.off), 2) + "x" : "–", l: "lift" }))),
        React.createElement(ui_1.Panel, { span: 6, title: "Daily burst alerts, out of sample" },
            React.createElement(ui_1.Table, { rows: [
                    { w: "2013-2024", rule: "Hawkes", p: pr("test", "hawkes").precision, r: pr("test", "hawkes").recall },
                    { w: "2013-2024", rule: "EWMA-t (same alert rate)", p: pr("test", "ewma_t").precision, r: pr("test", "ewma_t").recall },
                    { w: "2025-2026", rule: "Hawkes", p: pr("fresh", "hawkes").precision, r: pr("fresh", "hawkes").recall },
                    { w: "2025-2026", rule: "EWMA-t (same alert rate)", p: pr("fresh", "ewma_t").precision, r: pr("fresh", "ewma_t").recall },
                ], columns: [{ key: "w", label: "window" }, { key: "rule", label: "rule" }, { key: "p", label: "precision", num: true, fmt: (v) => (0, format_1.pct)(v, 1) }, { key: "r", label: "recall", num: true, fmt: (v) => (0, format_1.pct)(v, 1) }] }),
            React.createElement("p", { className: "hmd-note" }, "Burst base rate: 0.8% of days in 2013-2024, 4.0% in 2025-26. The Hawkes alert is not significantly more precise than a volatility alert (z = 0.60 and 0.92).")),
        React.createElement(ui_1.Panel, { span: 6, title: "Intraday: activity after a 3x-intensity alert" },
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    const t = (0, charts_1.theme)(), a = [...I.alerts].sort((x, y) => x.lift - y.lift);
                    return {
                        traces: [{ y: a.map((r) => r.symbol), x: a.map((r) => r.lift), type: "bar", orientation: "h", marker: { color: a.map((r) => (r.lift > 1 ? t.acc : t.bad)) }, name: "lift" }],
                        layout: { xaxis: { title: { text: "next-5-minute activity, alert vs no alert" } }, showlegend: false, margin: { l: 60 } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Trade rate over the next 5 minutes when the morning-fitted intensity is 3x its training mean, relative to other moments.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Direction of the next mid-price move (13:00-16:00)" },
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    const t = (0, charts_1.theme)(), d = I.direction;
                    return {
                        traces: [
                            { x: d.map((r) => r.symbol), y: d.map((r) => r.hit_rate_model), type: "bar", name: "Hawkes", marker: { color: t.acc } },
                            { x: d.map((r) => r.symbol), y: d.map((r) => r.hit_rate_reverse_last), type: "bar", name: "reverse last move", marker: { color: t.series[1] } },
                            { x: [d[0].symbol, d[d.length - 1].symbol], y: [0.5, 0.5], mode: "lines", name: "chance", line: { color: t.muted, dash: "dash" } },
                        ],
                        layout: { barmode: "group", yaxis: { title: { text: "hit rate" }, range: [0.3, 0.7] }, xaxis: { tickangle: -45 } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Up/down Hawkes model (exact next-event probability) vs the rule 'reverse the last move'. Median 50% vs 52%.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Taker strategy P&L per trade, after the spread and fees" },
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    const t = (0, charts_1.theme)(), tr = I.direction.filter((r) => r.n_trades > 0);
                    return {
                        traces: [
                            { x: tr.map((r) => r.symbol), y: tr.map((r) => 100 * r.gross_per_trade_usd), type: "bar", name: "gross", marker: { color: t.muted } },
                            { x: tr.map((r) => r.symbol), y: tr.map((r) => 100 * r.net_per_trade_usd), type: "bar", name: "net of costs", marker: { color: t.bad } },
                        ],
                        layout: { barmode: "group", yaxis: { title: { text: "cents per share per trade" } }, xaxis: { tickangle: -45 } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Gross P&L is about zero; paying the half-spread twice plus $0.003/share each way makes every symbol lose. No tradable edge."))));
}
},
"src/tabs/contagion": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.Contagion = Contagion;
/* Contagion network: who excites whom, at three scales (milliseconds, days, bankruptcies by sector). */
const React = __importStar(require("react"));
const react_1 = require("react");
const charts_1 = require("../charts");
const network_1 = require("../components/network");
const plot_1 = require("../components/plot");
const ui_1 = require("../components/ui");
const format_1 = require("../format");
/** Largest off-diagonal entry and the default threshold (strongest 15% of links shown first; none hidden for credit). */
function scale(N, mode) {
    const M = N[mode].matrix.values;
    let max = 0;
    const offd = [];
    M.forEach((r, i) => r.forEach((v, j) => { if (i !== j) {
        max = Math.max(max, v);
        offd.push(v);
    } }));
    offd.sort((a, b) => a - b);
    const thr = mode !== "credit" ? offd[Math.floor(0.85 * (offd.length - 1))] || 0 : 0;
    return { max, thr };
}
function Contagion({ D }) {
    const N = D.networks;
    const [mode, setMode] = (0, react_1.useState)("itch");
    const [thr, setThr] = (0, react_1.useState)(() => scale(N, "itch").thr);
    React.useContext(plot_1.ThemeRev); // the legend swatches follow the theme
    const t = (0, charts_1.theme)();
    const net = N[mode];
    const names = net.matrix.names, M = net.matrix.values;
    const { max } = scale(N, mode);
    let highlight = null;
    if (mode === "itch") {
        const dir = new Set(), mut = new Set();
        N.itch.pairs.forEach((p) => {
            const a = names.indexOf(p.a), b = names.indexOf(p.b);
            if (p.asym_p < 0.05) {
                if (p.alpha_a_from_b > p.alpha_b_from_a)
                    dir.add(`${a},${b}`);
                else
                    dir.add(`${b},${a}`);
            }
            else {
                mut.add(`${a},${b}`);
                mut.add(`${b},${a}`);
            }
        });
        highlight = (d, e) => (dir.has(`${d},${e}`) ? "dir" : mut.has(`${d},${e}`) ? "mutual" : null);
    }
    const heat = (z, x, color, hover, scaleOn) => ({
        traces: [{ z, x, y: x, type: "heatmap", colorscale: [[0, t.bg], [1, color]], hovertemplate: hover, hoverongaps: false, ...(scaleOn ? { showscale: true } : {}) }],
        layout: { xaxis: { tickangle: -45, ...(scaleOn ? { side: "bottom" } : {}), tickmode: "array", tickvals: x }, yaxis: { autorange: "reversed", tickmode: "array", tickvals: x },
            margin: { l: 70, b: 70 }, showlegend: false },
    });
    return (React.createElement(React.Fragment, null,
        React.createElement("div", { className: "hmd-grid" },
            React.createElement(ui_1.Panel, { span: 12, title: "Who excites whom?" },
                React.createElement("p", null, "Arrows point from source to target; width shows the estimated branching ratio (expected number of target events triggered by one source event). Green: directional (significant, placebo-robust and asymmetric); amber: mutual (significant both ways, symmetric)."),
                React.createElement(ui_1.Segmented, { options: [["itch", "Milliseconds: trades (ITCH)"], ["daily", "Days: large moves (CRSP)"], ["credit", "Bankruptcies by sector"]], value: mode, onChange: (v) => { setMode(v); setThr(scale(N, v).thr); } }))),
        React.createElement("div", { className: "hmd-grid" },
            React.createElement(ui_1.Panel, { span: 6, title: "Network" },
                React.createElement("div", { className: "hmd-controls" },
                    React.createElement(ui_1.Slider, { label: "hide links below", min: 0, max: +(max * 0.9).toFixed(4), step: max / 100, value: thr, onInput: setThr, digits: 3 })),
                React.createElement("div", null,
                    React.createElement(network_1.Network, { names: names, matrix: M, threshold: thr, highlight: highlight })),
                React.createElement("div", { className: "hmd-legend" },
                    React.createElement("span", null,
                        React.createElement("span", { className: "hmd-swatch", style: { background: t.acc } }),
                        "directional"),
                    React.createElement("span", null,
                        React.createElement("span", { className: "hmd-swatch", style: { background: t.warn } }),
                        "mutual"),
                    React.createElement("span", null,
                        React.createElement("span", { className: "hmd-swatch", style: { background: t.muted } }),
                        "estimated link"))),
            React.createElement(ui_1.Panel, { span: 6, title: mode === "daily" ? "Lagged cross-excitation (row = target, column = source)" : "Cross-excitation (row = target, column = source)" },
                React.createElement(plot_1.Plot, { tall: true, deps: [mode], fig: () => heat(M.map((r, i) => r.map((v, j) => (i === j ? null : v))), names, t.acc, "%{x} → %{y}: %{z:.4f}<extra></extra>", true) }),
                React.createElement("p", { className: "hmd-note" }, "Diagonal (self-excitation) left blank so the cross links are visible; hover a node in the network for its own value.")),
            mode === "itch" ? (React.createElement(ui_1.Panel, { span: 12, title: "Pre-specified pairs: significance, placebo and asymmetry" },
                React.createElement("div", { className: "hmd-kpis" },
                    React.createElement(ui_1.Kpi, { v: `${N.itch.metrics.n_significant_holm}/${N.itch.metrics.n_pairs_tested}`, l: "ETF-stock links significant (Holm)" }),
                    React.createElement(ui_1.Kpi, { v: (0, format_1.fmt)(N.itch.metrics.spectral_radius, 2), l: "spectral radius of G" }),
                    React.createElement(ui_1.Kpi, { v: `${(0, format_1.fmt)(N.itch.metrics.median_target_mean_lag_ms, 2)} ms`, l: "median mean lag" })),
                React.createElement(ui_1.Table, { rows: N.itch.pairs, columns: [
                        { key: "a", label: "a" }, { key: "b", label: "b" },
                        { key: "alpha_a_from_b", label: "a excited by b", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) }, { key: "alpha_b_from_a", label: "b excited by a", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) },
                        { key: "asym_z", label: "asymmetry z", num: true, fmt: (v) => (0, format_1.fmt)(v, 1) },
                        { key: "placebo_q95_a_from_b", label: "placebo 95% (a<-b)", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) },
                        { key: "verdict", label: "reading", render: (r) => (r.asym_p < 0.05 ? React.createElement(ui_1.Badge, { kind: "yes" }, r.alpha_a_from_b > r.alpha_b_from_a ? `${r.b} leads ${r.a}` : `${r.a} leads ${r.b}`) : React.createElement(ui_1.Badge, { kind: "mixed" }, "mutual")) }
                    ] }),
                React.createElement("p", { className: "hmd-note" }, "With tens of thousands of trades per stock, even tiny links are significant; the placebo (20 circular shifts of the source) and the asymmetry test decide what counts as directional. Effects are small: one SMH trade triggers about 0.02 NVDA trades."))) : mode === "daily" ? (React.createElement(React.Fragment, null,
                React.createElement(ui_1.Panel, { span: 6, title: "Same-day co-occurrence vs chance" },
                    React.createElement(plot_1.Plot, { tall: true, deps: [mode], fig: () => heat(N.daily.cooccurrence.values, N.daily.cooccurrence.names, t.series[1], "%{x} & %{y}: %{z:.1f}x<extra></extra>", false) }),
                    React.createElement("p", { className: "hmd-note" }, "Observed days with large moves in both series divided by the number expected if, given the past, they were independent.")),
                React.createElement(ui_1.Panel, { span: 6, title: "Directional or merely correlated?" },
                    React.createElement("div", { className: "hmd-kpis" },
                        React.createElement(ui_1.Kpi, { v: `${(0, format_1.fmt)(N.daily.metrics.median_cooccurrence_ratio, 1)}x`, l: "median same-day co-occurrence" }),
                        React.createElement(ui_1.Kpi, { v: `${N.daily.metrics.n_significant_holm}/${N.daily.metrics.n_pairs}`, l: "lagged links significant (Holm)" }),
                        React.createElement(ui_1.Kpi, { v: `${N.daily.metrics.n_nvda_links_beating_placebo}/13`, l: "NVDA links beating the placebo" }),
                        React.createElement(ui_1.Kpi, { v: (0, format_1.fmt)(N.daily.metrics.oos_test_t_network_vs_own, 2), l: "t: cross links out of sample" })),
                    React.createElement("p", null, "The semiconductor complex moves together on the same day, but yesterday's large move in one stock does not raise the chance of one in another. Cross links even hurt out of sample (they fit noise)."),
                    React.createElement(ui_1.Table, { rows: N.daily.lr.slice().sort((a, b) => a.p_value - b.p_value).slice(0, 8), columns: [
                            { key: "source", label: "source" }, { key: "target", label: "target" }, { key: "alpha", label: "alpha", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) },
                            { key: "p_value", label: "p", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) }, { key: "p_holm", label: "Holm p", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) }
                        ] })))) : (React.createElement(ui_1.Panel, { span: 12, title: "Bankruptcy filings: cross-sector excitation" },
                React.createElement("p", null, "First Item 1.03 8-K of each issuer within a year, six SIC sectors, 2004-2026, discrete-time model with yearly baselines. None of the 30 cross-sector links is significant after Holm: bankruptcies rise and fall with the credit cycle, not by spreading from sector to sector."),
                React.createElement(ui_1.Table, { rows: N.credit.lr, sortKey: "alpha", columns: [{ key: "source", label: "source" }, { key: "target", label: "target" }, { key: "alpha", label: "alpha", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) },
                        { key: "p_value", label: "p", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) }, { key: "p_holm", label: "Holm p", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) }] }))))));
}
},
"src/tabs/downloads": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.Downloads = Downloads;
/* Downloads: machine-readable outputs, every experiment record and every per-experiment table. */
const React = __importStar(require("react"));
const ui_1 = require("../components/ui");
const data_1 = require("../data");
const overview_1 = require("./overview");
/** Table names of an experiment (overview.json experiments[i].tables), as CSV file names. */
function csvNames(e) {
    if (!Array.isArray(e.tables))
        return null;
    return e.tables.filter((n) => typeof n === "string" && n).map((n) => n.replace(/\.csv$/i, "") + ".csv");
}
function Downloads({ D }) {
    const O = D.overview;
    const rows = O.experiments.map((e) => ({ ...e }));
    const listed = O.experiments.some((e) => Array.isArray(e.tables));
    const groups = [...O.experiments].sort((a, b) => String(a.experiment_id).localeCompare(String(b.experiment_id)))
        .map((e) => ({ e, files: csvNames(e) || [] }))
        .filter((g) => g.files.length);
    return (React.createElement("div", { className: "hmd-grid" },
        React.createElement(ui_1.Panel, { span: 12, title: "Machine-readable outputs" },
            React.createElement("p", null,
                "Every experiment record carries its protocol, data provenance (dataset hashes and licence classes), model version, git commit and timestamps. Schemas: ",
                React.createElement(ui_1.Ext, { href: overview_1.GH + "docs/SCHEMAS.md" }, "docs/SCHEMAS.md"),
                "."),
            React.createElement("p", null,
                React.createElement(ui_1.Dl, { href: (0, data_1.dataUrl)("results/index.json") }, "index.json"),
                " · ",
                React.createElement(ui_1.Dl, { href: (0, data_1.dataUrl)("results/terminal_experiments.json") }, "terminal_experiments.json"),
                " · ",
                React.createElement(ui_1.Ext, { href: overview_1.GH + "project.json" }, "project.json")),
            React.createElement("p", null,
                "Live outputs: ",
                React.createElement(ui_1.Dl, { href: (0, data_1.dataUrl)("results/live/session_snapshot.json") }, "session_snapshot.json"),
                " (the recorded session, aggregates only) · ",
                React.createElement(ui_1.Dl, { href: (0, data_1.dataUrl)("results/live/daily_alerts.json") }, "daily_alerts.json"),
                " · ",
                React.createElement(ui_1.Dl, { href: (0, data_1.dataUrl)("results/live/daily_track.csv") }, "daily_track.csv"),
                " · ",
                React.createElement(ui_1.Dl, { href: (0, data_1.dataUrl)("results/live/daily_alert_model.json") }, "daily_alert_model.json"),
                " (frozen daily model)"),
            React.createElement(ui_1.Table, { rows: rows, sortKey: "experiment_id", dir: 1, columns: [
                    { key: "experiment_id", label: "experiment" }, { key: "title", label: "title", render: (r) => React.createElement("span", { style: { whiteSpace: "normal", display: "block", minWidth: "280px" } }, r.title) },
                    { key: "result_kind", label: "kind" }, { key: "created_utc", label: "created (UTC)", fmt: (v) => String(v).replace("T", " ").slice(0, 16) },
                    { key: "git_commit", label: "commit" },
                    { key: "path", label: "record", render: (r) => React.createElement(ui_1.Dl, { href: (0, data_1.dataUrl)(`results/${r.path}`) }, "result.json") }
                ] })),
        React.createElement(ui_1.Panel, { span: 12, title: "Tables of each experiment (CSV)" }, !listed ? React.createElement("p", { className: "hmd-note" }, "The list of tables is not in this export yet.") : (React.createElement(React.Fragment, null,
            React.createElement("p", { className: "hmd-note" }, "The tables behind every experiment record, grouped by experiment."),
            React.createElement("div", { className: "hmd-files" }, groups.map(({ e, files }) => (React.createElement("div", { key: e.experiment_id, className: "hmd-filegroup" },
                React.createElement("h4", null,
                    e.experiment_id,
                    " ",
                    React.createElement("span", null, e.title)),
                React.createElement("p", null, files.map((f, i) => (React.createElement(React.Fragment, { key: f },
                    i ? " · " : null,
                    React.createElement(ui_1.Dl, { href: (0, data_1.dataUrl)(`results/experiments/${encodeURIComponent(e.experiment_id)}/${encodeURIComponent(f)}`) }, f))))))))))))));
}
},
"src/tabs/estimation": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.Estimation = Estimation;
/* Estimation: maximum likelihood, EM and diagnostics on the Simulator's latest path. */
const React = __importStar(require("react"));
const react_1 = require("react");
const charts_1 = require("../charts");
const plot_1 = require("../components/plot");
const ui_1 = require("../components/ui");
const data_1 = require("../data");
const E = __importStar(require("../engine"));
const format_1 = require("../format");
/** The latest simulated path; an exponential-kernel one is simulated from the Simulator's settings if needed. */
function currentPath() {
    if (!data_1.state.sim || data_1.state.sim.params.family !== "exponential") {
        const p = { ...data_1.state.params, family: "exponential" };
        const s = E.simulateBranching(p.mu, E.expKernel(p.alpha, p.beta), p.T, p.seed, Math.min(p.T, 60));
        data_1.state.sim = { ...s, params: p };
    }
    return data_1.state.sim;
}
function Estimation() {
    const [info, setInfo] = (0, react_1.useState)("");
    const [fit, setFit] = (0, react_1.useState)(null);
    const runs = (0, react_1.useRef)(0);
    async function run() {
        const S = currentPath(), P = S.params, x = S.times, T = P.T;
        if (x.length < 10) {
            setInfo("Too few events: raise mu, alpha or T on the Simulator tab.");
            return;
        }
        setInfo(`Fitting ${x.length} events on [0, ${T}) s ...`);
        await new Promise((r) => setTimeout(r, 10));
        const f = E.fitExp(x, T), pois = E.poissonFit(x, T);
        const em = E.emExp(x, T, 60, { mu: pois.mu * 0.5, alpha: 0.3, beta: f.beta * 3 });
        const al = E.linspace(Math.max(0.02, f.alpha - 0.3), Math.min(0.98, f.alpha + 0.3), 36);
        const be = E.linspace(Math.log(f.beta / 4), Math.log(f.beta * 4), 36).map(Math.exp);
        const z = be.map((b) => al.map((a) => E.loglikExp(x, T, f.mu, a, b) - f.loglik));
        const xiH = E.rescaledGaps(E.compensatorExp(x, x, f.mu, f.alpha, f.beta));
        const xiP = x.map((v, i) => pois.mu * (v - (i ? x[i - 1] : 0)));
        const R = E.responsibilities(x, f.mu, f.alpha, f.beta, 50);
        setInfo(`${x.length} events. Likelihood-ratio Hawkes vs Poisson: ${(0, format_1.fmt)(2 * (f.loglik - pois.loglik), 1)} (the decay is not identified under the Poisson null, so this is not chi-square: compare out of sample instead).`);
        setFit({ n: ++runs.current, S, x, T, f, pois, em, al, be, z, qH: E.qqExp(xiH), qP: E.qqExp(xiP), kH: E.ksExp(xiH), kP: E.ksExp(xiP), R });
    }
    (0, react_1.useEffect)(() => { void run(); }, []);
    const P = fit ? fit.S.params : null;
    return (React.createElement("div", { className: "hmd-grid" },
        React.createElement(ui_1.Panel, { span: 12, title: "Maximum likelihood on the Simulator's latest path" },
            React.createElement("p", null, "The exponential-kernel likelihood is concave in (mu, alpha) once the decay beta is fixed, so the fit solves that inner problem exactly (projected Newton) and searches beta on its profile likelihood. EM, an independent route, must reach the same optimum."),
            React.createElement("button", { className: "hmd-btn primary", type: "button", onClick: () => void run() }, "Fit the simulated path"),
            React.createElement("p", { className: "hmd-note" }, info),
            React.createElement("div", null, fit && P ? (React.createElement(ui_1.Table, { key: fit.n, rows: [
                    { p: "mu", truth: P.mu, est: fit.f.mu, se: fit.f.se.mu, pois: fit.pois.mu },
                    { p: "alpha (branching ratio)", truth: P.alpha, est: fit.f.alpha, se: fit.f.se.alpha, pois: 0 },
                    { p: "beta (decay)", truth: P.beta, est: fit.f.beta, se: fit.f.se.beta, pois: NaN },
                    { p: "log-likelihood", truth: E.loglikExp(fit.x, fit.T, P.mu, P.alpha, P.beta), est: fit.f.loglik, se: NaN, pois: fit.pois.loglik },
                ], columns: [{ key: "p", label: "parameter" }, { key: "truth", label: "truth", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) },
                    { key: "est", label: "Hawkes MLE", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) }, { key: "se", label: "std. error", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) },
                    { key: "pois", label: "Poisson MLE", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) }] })) : null)),
        React.createElement(ui_1.Panel, { span: 6, title: "Profile log-likelihood in beta" },
            React.createElement(plot_1.Plot, { deps: [fit], fig: () => {
                    if (!fit || !P)
                        return null;
                    const t = (0, charts_1.theme)(), f = fit.f;
                    return {
                        traces: [
                            { x: f.profile.beta, y: f.profile.loglik, mode: "lines+markers", name: "profile", line: { color: t.acc }, marker: { size: 4 } },
                            { x: [f.beta], y: [f.loglik], mode: "markers", name: "MLE", marker: { color: t.bad, size: 10, symbol: "star" } },
                            { x: [P.beta, P.beta], y: [Math.min(...f.profile.loglik.filter(isFinite)), f.loglik], mode: "lines", name: "true beta", line: { color: t.muted, dash: "dot" } },
                        ],
                        layout: { xaxis: { type: "log", title: { text: "beta" } }, yaxis: { title: { text: "max over (mu, alpha)" }, range: [f.loglik - 60, f.loglik + 5] } },
                    };
                } })),
        React.createElement(ui_1.Panel, { span: 6, title: "Expectation-maximisation, step by step" },
            React.createElement(plot_1.Plot, { deps: [fit], fig: () => {
                    if (!fit)
                        return null;
                    const t = (0, charts_1.theme)(), f = fit.f, em = fit.em;
                    return {
                        traces: [
                            { x: em.map((e) => e.iter), y: em.map((e) => e.loglik), mode: "lines", name: "log-likelihood", line: { color: t.acc } },
                            { x: em.map((e) => e.iter), y: em.map((e) => e.alpha), mode: "lines", name: "alpha", yaxis: "y2", line: { color: t.series[1] } },
                            { x: [1, em.length], y: [f.loglik, f.loglik], mode: "lines", name: "MLE", line: { color: t.bad, dash: "dash" } },
                        ],
                        layout: { xaxis: { title: { text: "iteration" } }, yaxis: { title: { text: "log-likelihood" }, range: [f.loglik - 40, f.loglik + 3] },
                            yaxis2: { title: { text: "alpha" }, overlaying: "y", side: "right", showgrid: false } },
                    };
                } })),
        React.createElement(ui_1.Panel, { span: 7, title: "Log-likelihood surface over (alpha, beta), mu at its MLE" },
            React.createElement(plot_1.Plot, { tall: true, deps: [fit], fig: () => {
                    if (!fit || !P)
                        return null;
                    const t = (0, charts_1.theme)(), f = fit.f;
                    return {
                        traces: [
                            { x: fit.al, y: fit.be, z: fit.z.map((r) => r.map((v) => Math.max(v, -60))), type: "contour", colorscale: [[0, t.bg], [1, t.acc]], contours: { coloring: "heatmap", showlabels: true, labelfont: { size: 9, color: t.ink } }, line: { width: 0.5 }, showscale: false, name: "log-lik" },
                            { x: [f.alpha], y: [f.beta], mode: "markers", name: "MLE", marker: { color: t.bad, size: 11, symbol: "star" } },
                            { x: [P.alpha], y: [P.beta], mode: "markers", name: "truth", marker: { color: t.ink, size: 10, symbol: "x" } },
                        ],
                        layout: { xaxis: { title: { text: "alpha" } }, yaxis: { title: { text: "beta" }, type: "log" } },
                    };
                } })),
        React.createElement(ui_1.Panel, { span: 5, title: "Time-rescaled gaps vs Exp(1)" },
            React.createElement(plot_1.Plot, { deps: [fit], fig: () => {
                    if (!fit)
                        return null;
                    const t = (0, charts_1.theme)(), { qH, qP, kH, kP } = fit;
                    return {
                        traces: [
                            { x: qP.theo, y: qP.emp, mode: "markers", name: `Poisson (KS D ${(0, format_1.fmt)(kP.D, 3)})`, marker: { color: t.bad, size: 5 } },
                            { x: qH.theo, y: qH.emp, mode: "markers", name: `Hawkes (KS D ${(0, format_1.fmt)(kH.D, 3)})`, marker: { color: t.acc, size: 5 } },
                            { x: [0, 5], y: [0, 5], mode: "lines", name: "Exp(1)", line: { color: t.muted, dash: "dash" } },
                        ],
                        layout: { xaxis: { title: { text: "Exp(1) quantile" } }, yaxis: { title: { text: "rescaled gap quantile" } } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" },
                "If the model is right, Lambda(t_i) - Lambda(t_",
                "{i-1}",
                ") are i.i.d. Exp(1): points on the diagonal. Poisson leaves the clustering in the residuals.")),
        React.createElement(ui_1.Panel, { span: 12, title: "E-step: who triggered whom? (first 50 events)" },
            React.createElement(plot_1.Plot, { tall: true, deps: [fit], fig: () => {
                    if (!fit)
                        return null;
                    const t = (0, charts_1.theme)(), R = fit.R, S = fit.S;
                    const tr = [{ z: R, type: "heatmap", colorscale: [[0, t.bg], [1, t.acc]], showscale: true, name: "p_ij", hovertemplate: "event %{y}, parent %{x}: %{z:.2f}<extra></extra>" }];
                    if (S.parent) {
                        const n = R.length;
                        tr.push({ x: S.parent.slice(0, n).map((p, i) => (p >= 0 ? p : i)), y: Array.from({ length: n }, (_, i) => i), mode: "markers", type: "scatter", name: "true parent (diagonal = immigrant)", marker: { symbol: "x", color: t.bad, size: 7 } });
                    }
                    return { traces: tr, layout: { xaxis: { title: { text: "j (candidate parent)" } }, yaxis: { title: { text: "i (event)" }, autorange: "reversed" } } };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Row i: probability that event i was an immigrant (diagonal) or a child of event j. Crosses mark the true parents of the simulated path."))));
}
},
"src/tabs/live": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.Live = Live;
/* Live: a recorded live session (static site) or the running session (local API), plus end-of-day alerts. */
const React = __importStar(require("react"));
const react_1 = require("react");
const charts_1 = require("../charts");
const plot_1 = require("../components/plot");
const ui_1 = require("../components/ui");
const format_1 = require("../format");
const LOCAL = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
const hms = (t) => new Date(t * 1000).toISOString().slice(11, 19);
const iso = (t) => new Date(t * 1000).toISOString();
const shortStream = (s) => s.replace("coinbase:", "Coinbase ").replace("kraken:", "Kraken ");
/** Fetch JSON from the local API, or null when it is not there. */
async function api(path) {
    if (!LOCAL)
        return null;
    try {
        const r = await fetch(path, { cache: "no-store" });
        return r.ok ? r.json() : null;
    }
    catch (e) {
        return null;
    }
}
/** Streams in a fixed order (by name), so KPIs, picker and tables line up. */
function ordered(snap) {
    if (snap?.streams)
        snap.streams = [...snap.streams].sort((a, b) => a.stream.localeCompare(b.stream));
    return snap;
}
function Head({ S, streaming }) {
    if (!S)
        return React.createElement("div", null,
            React.createElement("p", null, "No live session recorded yet."));
    const srcs = (S.sources || []).map((s) => s.description).join("; ");
    return (React.createElement("div", null,
        React.createElement("p", null,
            streaming ? React.createElement(ui_1.Badge, { kind: "yes" }, "streaming") : React.createElement(ui_1.Badge, { kind: "info" }, S.mode === "live" ? "live, recorded" : S.mode),
            " ",
            React.createElement("b", null, S.session),
            streaming ? " · running now on this machine" : ` · ${String(S.started_utc).replace("T", " ").slice(0, 16)} to ${String(S.ended_utc || "").replace("T", " ").slice(11, 16)} UTC`),
        React.createElement("p", { className: "hmd-note" },
            S.label_note,
            " Sources: ",
            srcs,
            "."),
        !streaming && LOCAL ? React.createElement("p", { className: "hmd-note" },
            "No running session found on this machine; showing the recorded one. Start one with ",
            React.createElement("code", null, "hawkes-detective live run --serve"),
            ".") : null));
}
function Strip({ S, live }) {
    if (live) {
        return (React.createElement("div", { className: "hmd-kpis" }, live.map((s, i) => (React.createElement(ui_1.Kpi, { key: i, v: `${(0, format_1.fmt)(s.rate_last_minute, 2)}/s${s.alert_active ? " ⚑" : ""}`, l: `${shortStream(s.stream)} · ${(0, format_1.int)(s.n_events)} trades · ratio ${(0, format_1.fmt)(s.ratio_now, 2)} · v${s.params_version ?? "–"}` })))));
    }
    if (!S)
        return React.createElement("div", { className: "hmd-kpis" });
    const st = S.streams || [];
    const blocks = st.reduce((a, s) => a + (s.prequential?.blocks || 0), 0);
    const better = st.reduce((a, s) => a + Math.round((s.prequential?.share_blocks_positive || 0) * (s.prequential?.blocks || 0)), 0);
    const fits = [...new Set(st.map((s) => s.n_fits))];
    return (React.createElement("div", { className: "hmd-kpis" },
        React.createElement(ui_1.Kpi, { v: (0, format_1.int)(S.n_events), l: "merged trades" }),
        React.createElement(ui_1.Kpi, { v: String(st.length), l: "streams" }),
        React.createElement(ui_1.Kpi, { v: (0, format_1.int)(S.data_quality?.n_gap_records ?? 0), l: "data-gap records" }),
        React.createElement(ui_1.Kpi, { v: fits.length === 1 ? String(fits[0]) : st.map((s) => s.n_fits).join(" / "), l: "refits per stream" }),
        React.createElement(ui_1.Kpi, { v: `${better}/${blocks}`, l: "blocks where Hawkes beat Poisson" }),
        React.createElement(ui_1.Kpi, { v: (0, format_1.int)(st.reduce((a, s) => a + (s.n_alerts || 0), 0)), l: "alerts, all streams" })));
}
function Daily({ d }) {
    if (!d)
        return React.createElement("div", null,
            React.createElement("p", { className: "hmd-note" }, "No end-of-day run yet (hawkes-detective live daily)."));
    const tr = d.track_record || {};
    return (React.createElement("div", null,
        React.createElement("p", null,
            React.createElement(ui_1.Badge, { kind: "info" }, "live"),
            " Forecast for the session after ",
            React.createElement("b", null, d.as_of),
            ": probability of a burst day (|return| above the stock's training 97.5% quantile)."),
        React.createElement("div", { className: "hmd-kpis" },
            React.createElement(ui_1.Kpi, { v: String(d.n_alerts_hawkes), l: "Hawkes alerts" }),
            React.createElement(ui_1.Kpi, { v: String(d.n_alerts_ewma_t), l: "EWMA-t alerts" }),
            React.createElement(ui_1.Kpi, { v: (0, format_1.int)(tr.rows), l: "track-record rows" }),
            React.createElement(ui_1.Kpi, { v: (0, format_1.int)(tr.rows_with_outcome), l: "with known outcome" }),
            React.createElement(ui_1.Kpi, { v: tr.hawkes_alerts_scored ? `${tr.hawkes_alert_hits}/${tr.hawkes_alerts_scored}` : "–", l: "Hawkes alert hits" }),
            React.createElement(ui_1.Kpi, { v: tr.ewma_alerts_scored ? `${tr.ewma_alert_hits}/${tr.ewma_alerts_scored}` : "–", l: "EWMA-t alert hits" })),
        React.createElement(ui_1.Table, { rows: d.stocks, sortKey: "p_hawkes", dir: -1, columns: [
                { key: "stock", label: "stock" },
                { key: "p_hawkes", label: "P(burst), Hawkes", num: true, fmt: (v) => (0, format_1.pct)(v, 1) },
                { key: "threshold_hawkes", label: "alert above", num: true, fmt: (v) => (0, format_1.pct)(v, 1) },
                { key: "alert_hawkes", label: "alert", render: (r) => (r.alert_hawkes ? React.createElement(ui_1.Badge, { kind: "mixed" }, "alert") : "–") },
                { key: "p_ewma_t", label: "P(burst), EWMA-t", num: true, fmt: (v) => (0, format_1.pct)(v, 1) },
                { key: "threshold_ewma_t", label: "alert above", num: true, fmt: (v) => (0, format_1.pct)(v, 1) },
                { key: "alert_ewma_t", label: "alert", render: (r) => (r.alert_ewma_t ? React.createElement(ui_1.Badge, { kind: "mixed" }, "alert") : "–") }
            ] }),
        React.createElement("p", { className: "hmd-note" }, `Model frozen on 2000-2012 (${d.source_experiment}); thresholds are the training 90th percentiles. ${d.data_source}. The research found the Hawkes alert no more precise than the EWMA-t alert, so this board is a running out-of-sample check, not a signal. Each run appends to results/live/daily_track.csv and fills in outcomes once the next session is known.`)));
}
function RunHelp() {
    return (React.createElement("div", null,
        React.createElement("p", null, "The site is static, so this tab shows a recorded session. On your own machine the same engine runs on the live feeds (public WebSockets, no API key) and this tab updates every second:"),
        React.createElement("pre", { className: "hmd-eq" }, 'pip install -e ".[live,api]"\nhawkes-detective live run --serve            # Coinbase BTC-USD, ETH-USD; open http://127.0.0.1:8823/#live\nhawkes-detective live run --kraken BTC/USD --duration 7200\nhawkes-detective live replay --day 20191230 --speed 60   # recorded ITCH day through the live engine (historical)\nhawkes-detective live synthetic --alpha 0.6 --beta 2     # known parameters (synthetic)\nhawkes-detective live daily                                # end-of-day burst alerts after the close'),
        React.createElement("p", { className: "hmd-note" }, "Every event is stored in SQLite (WAL); parameters are refitted in a worker thread and adopted only at the next 5-minute block, so every score is out of sample. Raw trades never leave your machine; the snapshot and the records carry aggregates only. Architecture: docs/LIVE.md.")));
}
function Live({ D }) {
    const L = D.live || {};
    const [S, setS] = (0, react_1.useState)(() => ordered(L.session || null)); // snapshot, schema hmd-live-1.0
    const [streaming, setStreaming] = (0, react_1.useState)(false);
    const [sel, setSel] = (0, react_1.useState)(null);
    const [liveKpis, setLiveKpis] = (0, react_1.useState)(null);
    const [daily, setDaily] = (0, react_1.useState)(L.daily);
    // A session running on this machine (hawkes-detective live run --serve): stream status, refresh charts every 15 s.
    (0, react_1.useEffect)(() => {
        let alive = true;
        let es = null;
        void (async () => {
            const st = await api("/api/live/status");
            if (!st || !st.running || !alive)
                return;
            const snap = await api("/api/live/snapshot");
            if (!alive)
                return;
            if (snap) {
                setS(ordered(snap));
                setStreaming(true);
            }
            const d = await api("/api/live/daily");
            if (!alive)
                return;
            if (d) {
                L.daily = d;
                setDaily(d);
            }
            es = new EventSource("/api/live/stream");
            let last = Date.now();
            es.onmessage = async (ev) => {
                if (!alive) {
                    es?.close();
                    return;
                }
                const msg = JSON.parse(ev.data);
                setLiveKpis(msg.streams);
                if (Date.now() - last > 15000) {
                    last = Date.now();
                    const fresh = await api("/api/live/snapshot");
                    if (fresh && alive)
                        setS(ordered(fresh));
                }
            };
            es.onerror = () => { if (!alive)
                es?.close(); };
        })();
        return () => { alive = false; es?.close(); };
    }, []);
    const streams = S?.streams || [];
    const cur = streams.some((s) => s.stream === sel) ? sel : streams[0]?.stream ?? null;
    const s = streams.find((x) => x.stream === cur);
    const tr = s ? s.trace || { t: [] } : { t: [] };
    const x = tr.t.map(iso);
    const rows = s ? [...(s.alerts || [])].reverse().slice(0, 100) : [];
    const l1 = L.l1?.by_stream || [];
    return (React.createElement("div", { className: "hmd-grid" },
        React.createElement(ui_1.Panel, { span: 12, title: "Live event-intensity monitor" },
            React.createElement(Head, { S: S, streaming: streaming }),
            React.createElement(Strip, { S: S, live: liveKpis })),
        React.createElement(ui_1.Panel, { span: 12 },
            React.createElement("div", { className: "hmd-controls" },
                React.createElement("div", null, streams.length ? (React.createElement("div", { className: "hmd-ctl" },
                    React.createElement("label", null,
                        React.createElement("span", null, "stream")),
                    React.createElement(ui_1.Segmented, { options: streams.map((x2) => [x2.stream, shortStream(x2.stream)]), value: cur || "", onChange: setSel }))) : null))),
        React.createElement(ui_1.Panel, { span: 12, title: "Trades per 5 s and the model's expectation (last hour of the session)" },
            React.createElement(plot_1.Plot, { tall: true, deps: [S, cur], fig: () => {
                    if (!s)
                        return null;
                    const t = (0, charts_1.theme)(), step = tr.step_s || 5, hz = tr.horizon_s || 60;
                    const al = (s.alerts || []).filter((a) => tr.t.length && a.start >= tr.t[0]);
                    return {
                        traces: [
                            { x, y: tr.count, type: "bar", name: `trades per ${step} s`, marker: { color: t.muted }, opacity: 0.55 },
                            { x, y: tr.expected_next.map((v) => (v * step) / hz), mode: "lines", name: "expected (model)", line: { color: t.acc, width: 1.6 } },
                            { x: al.map((a) => iso(a.start)), y: al.map(() => Math.max(...tr.count, 1) * 1.05), mode: "markers", name: "alert onset",
                                marker: { symbol: "triangle-down", size: 9, color: t.warn }, hovertext: al.map((a) => `peak ratio ${(0, format_1.fmt)(a.peak_ratio, 1)}, ${a.duration} s`), hoverinfo: "x+text" },
                        ],
                        layout: { bargap: 0, xaxis: { type: "date" }, yaxis: { title: { text: "trades" } } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Bars: merged trades per 5 seconds. Line: the expected count from the parameters in force at that moment, computed from past trades only. Markers: alert onsets. The fitted kernels forget within milliseconds, so the expectation is almost flat at the 5-second scale: the clustering is real but very short-lived.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Intensity / mean rate at the sampling instants (log scale)" },
            React.createElement(plot_1.Plot, { deps: [S, cur], fig: () => {
                    if (!s)
                        return null;
                    const t = (0, charts_1.theme)();
                    return {
                        traces: [
                            { x, y: tr.ratio, mode: "lines", name: "λ / mean rate", line: { color: t.acc, width: 1 } },
                            { x: [x[0], x[x.length - 1]], y: [s.alert_rule?.enter ?? 3, s.alert_rule?.enter ?? 3], mode: "lines", name: "alert threshold", line: { color: t.warn, dash: "dash" } },
                        ],
                        layout: { xaxis: { type: "date" }, yaxis: { type: "log", dtick: 1, title: { text: "ratio" } } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "The alert rule watches this ratio on a 1-second grid: an alert opens at 3 and closes at 1.5, with a 60-second cooldown.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Out-of-sample score per 5-minute block" },
            React.createElement(plot_1.Plot, { deps: [S, cur], fig: () => {
                    if (!s)
                        return null;
                    const t = (0, charts_1.theme)(), sc = s.scores || [];
                    return {
                        traces: [{ x: sc.map((b) => iso(b.block_start)), y: sc.map((b) => b.ll_hawkes - b.ll_poisson), type: "bar",
                                marker: { color: sc.map((b) => (b.ll_hawkes - b.ll_poisson > 0 ? t.acc : t.bad)) }, name: "gain",
                                hovertext: sc.map((b) => `${b.n_events} trades, params v${b.params_version}`), hoverinfo: "x+y+text" }],
                        layout: { xaxis: { type: "date" }, yaxis: { title: { text: "log-likelihood gain (nats)" } }, showlegend: false,
                            title: `Newey-West t = ${(0, format_1.fmt)(s.prequential?.nw_t, 1)} over ${s.prequential?.blocks} blocks` },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Log-likelihood of the refitted Hawkes model minus the Poisson model on each block, scored with the parameters adopted before the block began.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Refitted parameters (every 15 min on the trailing hour)" },
            React.createElement(plot_1.Plot, { deps: [S, cur], fig: () => {
                    if (!s)
                        return null;
                    const t = (0, charts_1.theme)(), ph = s.params_history || [];
                    return {
                        traces: [
                            { x: ph.map((p) => p.fitted_utc), y: ph.map((p) => p.alpha), mode: "lines+markers", name: "branching ratio",
                                error_y: { type: "data", array: ph.map((p) => 2 * (p.se_alpha || 0)), visible: true, color: t.acc }, line: { color: t.acc } },
                            { x: ph.map((p) => p.fitted_utc), y: ph.map((p) => 1000 * p.mean_lag_s), mode: "lines+markers", name: "mean lag (ms)", yaxis: "y2", line: { color: t.series[1], dash: "dot" } },
                        ],
                        layout: { xaxis: { type: "date" }, yaxis: { title: { text: "branching ratio" }, rangemode: "tozero" },
                            yaxis2: { title: { text: "mean lag (ms)" }, overlaying: "y", side: "right", rangemode: "tozero" } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Branching ratio with \u00B12 standard errors, and the mean lag 1/\u03B2 of the exponential kernel.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Alerts (selected stream)" },
            React.createElement("div", null, s ? (React.createElement(React.Fragment, null,
                React.createElement("p", { className: "hmd-note" }, `${(0, format_1.int)(s.n_alerts)} alerts; median duration ${(0, format_1.fmt)((0, format_1.median)(rows.map((a) => a.duration)), 0)} s. Latest first.`),
                React.createElement(ui_1.Table, { key: cur || "", rows: rows, columns: [
                        { key: "start", label: "onset (UTC)", fmt: (v) => hms(v) }, { key: "duration", label: "duration (s)", num: true, fmt: (v) => (0, format_1.fmt)(v, 0) },
                        { key: "peak_ratio", label: "peak ratio", num: true, fmt: (v) => (0, format_1.fmt)(v, 1) }, { key: "n_events", label: "trades", num: true },
                        { key: "params_version", label: "params", num: true, fmt: (v) => `v${v}` }
                    ] }))) : null)),
        React.createElement(ui_1.Panel, { span: 12, title: "Do alerts precede busier minutes?" },
            React.createElement("div", null, !l1.length ? React.createElement("p", { className: "hmd-note" }, "No session report yet (scripts/live_report.py).") : (React.createElement(React.Fragment, null,
                React.createElement(ui_1.Table, { rows: l1, columns: [
                        { key: "stream", label: "stream", fmt: (v) => shortStream(v) }, { key: "alerts", label: "alerts", num: true },
                        { key: "alert_onsets_scored", label: "scored", num: true },
                        { key: "alert_onset_lift_300s", label: "trades in next 5 min / mean", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) },
                        { key: "alert_lift_null_q95", label: "random-time 95%", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) },
                        { key: "alert_lift_p_shift", label: "p", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) },
                        { key: "nw_t", label: "Hawkes vs Poisson t", num: true, fmt: (v) => (0, format_1.fmt)(v, 1) }
                    ] }),
                React.createElement("p", { className: "hmd-note" }, "No. In the 5 minutes after an alert onset, trading is at its session average (ratios 1.00 to 1.03, no p-value below 0.05; the reference shifts all onsets together by random offsets, 2,000 times). Alerts last about a second because the kernel forgets within ~5 ms. The model is clearly better than Poisson at describing the next trades, but that does not make its alerts informative about the next minutes. One exploratory session, not pre-registered."),
                React.createElement("p", { className: "hmd-note" }, L.l1.notes))))),
        React.createElement(ui_1.Panel, { span: 12, title: "End-of-day burst alerts (daily job)" },
            React.createElement(Daily, { d: daily })),
        React.createElement(ui_1.Panel, { span: 12, title: "Run it yourself" },
            React.createElement(RunHelp, null))));
}
},
"src/tabs/market": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.Market = Market;
/* Market data: Nasdaq ITCH, 30 December 2019 (fitted values and aggregates only). */
const React = __importStar(require("react"));
const react_1 = require("react");
const charts_1 = require("../charts");
const plot_1 = require("../components/plot");
const ui_1 = require("../components/ui");
const data_1 = require("../data");
const E = __importStar(require("../engine"));
const format_1 = require("../format");
function Market({ D }) {
    const I = D.itch;
    const syms = Object.keys(I.snapshots || {});
    const [sym, setSym] = (0, react_1.useState)(syms[0] || "NVDA");
    const s = (I.snapshots || {})[sym];
    const row = I.trades.find((r) => r.symbol === sym) || {};
    return (React.createElement("div", { className: "hmd-grid" },
        React.createElement(ui_1.Panel, { span: 12, title: "Nasdaq ITCH, 30 December 2019 (the pre-registered day)" },
            React.createElement("p", null, "Trades (executions merged per aggressive order) and Nasdaq best-bid/offer midpoint changes for 23 symbols. Models were fitted 09:30-13:00 and scored 13:00-16:00. The six days added under the addendum are summarised on the Research results tab. Shown here: aggregates and fitted values only; the exchange's event-level data are not redistributed."),
            React.createElement("div", { className: "hmd-controls" },
                React.createElement(ui_1.Select, { label: "symbol", options: syms.map((x) => [x, x]), value: sym, onChange: setSym })),
            React.createElement("div", { className: "hmd-kpis" },
                React.createElement(ui_1.Kpi, { v: (0, format_1.fmt)(row.H1_branching, 3), l: "branching ratio (exp kernel)" }),
                React.createElement(ui_1.Kpi, { v: `${(0, format_1.fmt)(1000 * row.H1_mean_lag_s, 2)} ms`, l: "mean excitation lag" }),
                React.createElement(ui_1.Kpi, { v: (0, format_1.fmt)(row.HM_branching, 3), l: "branching (multi-scale)" }),
                React.createElement(ui_1.Kpi, { v: (0, format_1.fmt)(row.H1_vs_P1_gain_per_event, 2), l: "OOS gain per trade (nats)" }),
                React.createElement(ui_1.Kpi, { v: (0, format_1.int)(row.n_train + row.n_test), l: "trades in the session" }))),
        React.createElement(ui_1.Panel, { span: 12, title: "Observed vs model: trades per second, 13:00-13:10" },
            React.createElement(plot_1.Plot, { deps: [sym], fig: () => {
                    if (!s)
                        return null;
                    const t = (0, charts_1.theme)(), x = s.counts.map((_, i) => i + 0.5);
                    return {
                        traces: [
                            { x, y: s.counts, type: "bar", name: "observed trades", marker: { color: t.muted, opacity: 0.6 } },
                            { x, y: s.expected_hawkes, mode: "lines", name: "Hawkes expectation", line: { color: t.acc, width: 1.4 } },
                            { x, y: s.expected_poisson, mode: "lines", name: "Poisson expectation", line: { color: t.series[1], width: 1.6, dash: "dot" } },
                        ],
                        layout: { xaxis: { title: { text: "seconds after 13:00:00 ET" } }, yaxis: { title: { text: "trades per second" } }, bargap: 0 },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Bars: trades per second. Lines: expected counts from the Hawkes model fitted in the morning (excitation frozen) and from the same-baseline Poisson model. The Hawkes line jumps after bursts; Poisson is flat within each half-hour.")),
        React.createElement(SimPanel, { sym: sym, s: s }),
        React.createElement(ui_1.Panel, { span: 6, title: "Fitted excitation kernels (09:30-13:00)" },
            React.createElement(plot_1.Plot, { deps: [sym], fig: () => {
                    // fitted excitation kernels phi(t) = branching x density, on a log time axis (parameters only)
                    const t = (0, charts_1.theme)();
                    const lags = E.linspace(-5, 2, 200).map((v) => Math.pow(10, v));
                    const kExp = lags.map((u) => row.H1_branching * (1 / row.H1_mean_lag_s) * Math.exp(-u / row.H1_mean_lag_s));
                    const w = (I.multi_scale_weights || {})[sym];
                    const MB = [1000, 1000 / 30, 1, 1 / 30];
                    const traces = [{ x: lags, y: kExp, mode: "lines", name: `exponential (n = ${(0, format_1.fmt)(row.H1_branching, 2)})`, line: { color: t.acc } }];
                    if (w)
                        traces.push({ x: lags, y: lags.map((u) => w.reduce((acc, wk, i) => acc + wk * MB[i] * Math.exp(-MB[i] * u), 0)), mode: "lines", name: `multi-scale (n = ${(0, format_1.fmt)(w.reduce((a, b) => a + b, 0), 2)})`, line: { color: t.series[1] } });
                    if (row.HP_theta != null && row.HP_c != null)
                        traces.push({ x: lags, y: lags.map((u) => row.HP_branching * row.HP_theta * Math.pow(row.HP_c, row.HP_theta) * Math.pow(u + row.HP_c, -1 - row.HP_theta)), mode: "lines", name: `power law (theta = ${(0, format_1.fmt)(row.HP_theta, 2)})`, line: { color: t.series[2], dash: "dash" } });
                    return {
                        traces,
                        layout: { xaxis: { type: "log", title: { text: "lag after a trade (s)" }, exponentformat: "power" },
                            yaxis: { type: "log", title: { text: "excitation phi(t), trades/s" }, range: [-3, 5] } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "What one trade does to the intensity of the next, by lag. The single exponential forgets within a millisecond; the multi-scale and power-law kernels keep some memory for seconds, which is why they fit better out of sample.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Intraday activity (trades per 30 minutes)" },
            React.createElement(plot_1.Plot, { deps: [sym], fig: () => {
                    const t = (0, charts_1.theme)();
                    const prof = I.intraday_profile.counts[sym];
                    const bins = I.intraday_profile.bin_edges_s.slice(0, -1).map(format_1.hhmm);
                    return {
                        traces: [{ x: bins, y: prof, type: "bar", name: sym, marker: { color: t.acc } }],
                        layout: { xaxis: { title: { text: "half-hour starting" } }, yaxis: { title: { text: "trades" } }, showlegend: false },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "The U-shape is why every model gets a 30-minute baseline: a constant baseline would let the kernel absorb it.")),
        React.createElement(ui_1.Panel, { span: 12, title: "Branching ratio of trade arrivals by symbol (09:30-13:00)" },
            React.createElement(plot_1.Plot, { tall: true, deps: [], fig: () => {
                    const t = (0, charts_1.theme)();
                    const rows = [...I.trades].sort((a, b) => a.H1_branching - b.H1_branching);
                    const pl = rows.filter((r) => r.HP_branching != null);
                    return {
                        traces: [
                            { y: rows.map((r) => r.symbol), x: rows.map((r) => r.H1_branching), type: "bar", orientation: "h", name: "exponential kernel", marker: { color: t.acc } },
                            { y: rows.map((r) => r.symbol), x: rows.map((r) => r.HM_branching), mode: "markers", name: "multi-scale (1 ms to 30 s)", marker: { color: t.series[1], size: 8 } },
                            { y: pl.map((r) => r.symbol), x: pl.map((r) => r.HP_branching), mode: "markers", name: "power law", marker: { color: t.series[2], size: 8, symbol: "diamond" } },
                        ],
                        layout: { xaxis: { title: { text: "branching ratio n (share of trades triggered by earlier trades)" }, range: [0, 1] }, yaxis: { automargin: true }, margin: { l: 60 } },
                    };
                } })),
        React.createElement(ui_1.Panel, { span: 6, title: "Stability: branching ratio in each half-hour (Q2)" },
            React.createElement(plot_1.Plot, { deps: [sym], fig: () => {
                    const t = (0, charts_1.theme)();
                    const win = I.stability_windows;
                    const tr = [];
                    for (const sy of [...new Set(win.map((w) => w.symbol))]) {
                        const w = win.filter((r) => r.symbol === sy);
                        tr.push({ x: w.map((r) => (0, format_1.hhmm)(r.start_s)), y: w.map((r) => r.branching), mode: "lines", name: sy, showlegend: sy === sym,
                            line: { color: sy === sym ? t.acc : t.rule, width: sy === sym ? 2.5 : 1 }, hovertemplate: `${sy} %{x}: %{y:.3f}<extra></extra>` });
                    }
                    tr.sort((a, b) => (a.name === sym ? 1 : 0) - (b.name === sym ? 1 : 0));
                    return { traces: tr, layout: { xaxis: { title: { text: "half-hour starting" } }, yaxis: { title: { text: "branching ratio" }, rangemode: "tozero" } } };
                } })),
        React.createElement(ui_1.Panel, { span: 6, title: "Other venue: Nasdaq vs BX branching ratio (Q5)" },
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    const t = (0, charts_1.theme)(), bx = I.bx;
                    return {
                        traces: [
                            { x: bx.map((r) => r.nq_branching), y: bx.map((r) => r.bx_branching), text: bx.map((r) => r.symbol), mode: "markers+text", textposition: "top center", textfont: { size: 9, color: t.muted },
                                error_y: { type: "data", symmetric: false, array: bx.map((r) => r.bx_branching_hi - r.bx_branching), arrayminus: bx.map((r) => r.bx_branching - r.bx_branching_lo), color: t.rule }, marker: { color: t.acc, size: 7 }, name: "symbol" },
                            { x: [0, 0.7], y: [0, 0.7], mode: "lines", name: "equal", line: { color: t.muted, dash: "dash" } },
                        ],
                        layout: { xaxis: { title: { text: "Nasdaq (morning)" } }, yaxis: { title: { text: "BX (full day, 95% interval)" } }, showlegend: false },
                    };
                } })),
        React.createElement(ui_1.Panel, { span: 12, title: "All symbols: out-of-sample comparison (13:00-16:00)" },
            React.createElement(ui_1.Table, { rows: I.trades, sortKey: "n_train", columns: [
                    { key: "symbol", label: "symbol" }, { key: "n_train", label: "trades (train)", num: true, fmt: format_1.int },
                    { key: "H1_branching", label: "branching (exp)", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) },
                    { key: "H1_mean_lag_s", label: "mean lag (ms)", num: true, fmt: (v) => (0, format_1.fmt)(1000 * v, 2) },
                    { key: "HM_branching", label: "branching (multi-scale)", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) },
                    { key: "H1_vs_P1_gain_per_event", label: "OOS gain / event (nats)", num: true, fmt: (v) => (0, format_1.fmt)(v, 2) },
                    { key: "H1_vs_P1_t", label: "t", num: true, fmt: (v) => (0, format_1.fmt)(v, 1) },
                    { key: "P1_ks_test", label: "KS Poisson", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) },
                    { key: "H1_ks_test", label: "KS Hawkes", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) },
                    { key: "HP_theta", label: "power-law theta", num: true, fmt: (v) => (0, format_1.fmt)(v, 2) }
                ] }),
            React.createElement("p", { className: "hmd-note" }, "OOS gain: test-window log-likelihood of the exponential Hawkes model minus the same-baseline Poisson model, per trade; t: Newey-West t over 36 five-minute blocks. KS: distance of time-rescaled gaps from Exp(1) (0 = perfect)."))));
}
// ------------------------------------------------------------------------------------------------ simulated vs observed
const ROWS = ["y", "y2", "y3"];
/** Observed trade counts next to paths simulated from the fitted Hawkes model and the same-baseline Poisson model. */
function SimPanel({ sym, s }) {
    const sim = s && (0, data_1.hasSim)(s.sim) ? s.sim : null;
    if (!sim) {
        return (React.createElement(ui_1.Panel, { span: 12, title: "Simulated vs observed events" },
            React.createElement("p", { className: "hmd-note" },
                "Not available yet: this export has no simulated paths for ",
                sym,
                ".")));
    }
    const paths = (0, format_1.int)(sim.paths);
    return (React.createElement(ui_1.Panel, { span: 12, title: "Simulated vs observed events" },
        React.createElement("h4", null, "Trades per second, 13:00-13:10: observed and one simulated path from each model"),
        React.createElement(plot_1.Plot, { tall: true, deps: [sym], fig: () => {
                const t = (0, charts_1.theme)();
                const rows = [
                    { y: s.counts, name: `observed (${sym})`, color: t.ink },
                    { y: sim.example_hawkes, name: "simulated: Hawkes model", color: t.acc },
                    { y: sim.example_poisson, name: "simulated: Poisson model", color: t.series[1] },
                ];
                return {
                    traces: rows.map((r, i) => ({
                        x: r.y.map((_, j) => j + 0.5), y: r.y, customdata: r.y.map((_, j) => j), type: "bar", name: r.name, yaxis: ROWS[i],
                        marker: { color: r.color, opacity: 0.75 }, hovertemplate: `${r.name}: %{y} trades in second %{customdata} after 13:00:00<extra></extra>`,
                    })),
                    layout: {
                        showlegend: false, bargap: 0, hovermode: "closest", margin: { l: 52, r: 14, t: 22, b: 42 },
                        xaxis: { title: { text: "seconds after 13:00:00 ET" }, anchor: "y3" },
                        yaxis: { domain: [0.72, 1], rangemode: "tozero" },
                        yaxis2: { domain: [0.36, 0.64], matches: "y", title: { text: "trades per second" } },
                        yaxis3: { domain: [0, 0.28], matches: "y" },
                        annotations: rows.map((r, i) => ({
                            text: r.name, showarrow: false, xref: "paper", x: 0, xanchor: "left", yref: `${ROWS[i]} domain`, y: 1, yanchor: "bottom",
                            font: { size: 11, color: t.muted },
                        })),
                    },
                };
            } }),
        React.createElement("p", { className: "hmd-note" }, "Same ten minutes, same y-axis. A Poisson path is too even; a path of the fitted Hawkes model has bursts, though for most symbols fewer large ones than the market had."),
        React.createElement("div", { className: "hmd-grid" },
            React.createElement("div", { className: "hmd-s6" },
                React.createElement("h4", null, "Seconds with k trades (log scale)"),
                React.createElement(plot_1.Plot, { deps: [sym], fig: () => {
                        const t = (0, charts_1.theme)(), h = sim.count_hist, last = h.k.length - 1;
                        const x = h.k.map((k, i) => (i === last ? `${k}+` : String(k)));
                        const pos = (v) => (v > 0 ? v : null); // a share of 0 has no place on a log axis
                        return {
                            traces: [
                                { x, y: h.observed.map(pos), type: "bar", name: "observed", marker: { color: t.ink, opacity: 0.45 },
                                    hovertemplate: "%{x} trades: %{y:.3g} of seconds<extra>observed</extra>" },
                                { x, y: h.hawkes.map(pos), mode: "lines+markers", name: "Hawkes model", line: { color: t.acc, width: 2 }, marker: { size: 8 },
                                    hovertemplate: "%{x} trades: %{y:.3g} of seconds<extra>Hawkes model</extra>" },
                                { x, y: h.poisson.map(pos), mode: "lines+markers", name: "Poisson model", line: { color: t.series[1], width: 2, dash: "dot" }, marker: { size: 8, symbol: "square" },
                                    hovertemplate: "%{x} trades: %{y:.3g} of seconds<extra>Poisson model</extra>" },
                            ],
                            layout: { bargap: 0.15, xaxis: { type: "category", title: { text: "trades in a one-second bin" } },
                                yaxis: { type: "log", dtick: 1, exponentformat: "power", title: { text: "share of seconds" } } },
                        };
                    } }),
                React.createElement("p", { className: "hmd-note" },
                    "Share of one-second bins with k trades (the last bin is k or more); model shares are averaged over ",
                    paths,
                    " simulated paths each.")),
            React.createElement("div", { className: "hmd-s6" },
                React.createElement("h4", null, "Fano factor by bin width, 13:00-16:00 (log-log)"),
                React.createElement(plot_1.Plot, { deps: [sym], fig: () => {
                        const t = (0, charts_1.theme)(), F = sim.fano, x = F.width_s;
                        const model = (q, color, name, dash, rank) => [
                            { x, y: q.q05, mode: "lines", line: { width: 0, color }, hoverinfo: "skip", showlegend: false, legendgroup: name },
                            { x, y: q.q95, mode: "lines", line: { width: 0, color }, fill: "tonexty", fillcolor: (0, charts_1.alpha)(color, 0.2), hoverinfo: "skip", showlegend: false, legendgroup: name },
                            { x, y: q.q50, mode: "lines", name, legendgroup: name, legendrank: rank, line: { color, width: 2, dash },
                                customdata: q.q05.map((lo, i) => [lo, q.q95[i]]),
                                hovertemplate: `${name}, %{x} s bins: median %{y:.3g}, 5-95% %{customdata[0]:.3g} to %{customdata[1]:.3g}<extra></extra>` },
                        ];
                        return {
                            traces: [
                                ...model(F.poisson, t.series[1], "Poisson model", "dot", 3),
                                ...model(F.hawkes, t.acc, "Hawkes model", "solid", 2),
                                { x, y: F.observed, mode: "markers", name: "observed", legendrank: 1, marker: { color: t.ink, size: 8 },
                                    hovertemplate: "observed, %{x} s bins: %{y:.3g}<extra></extra>" },
                            ],
                            layout: { xaxis: { type: "log", title: { text: "bin width (s)" } },
                                yaxis: { type: "log", nticks: 4, exponentformat: "power", title: { text: "variance / mean of counts" } } }, // nticks: no crowded 2-9 labels
                        };
                    } }),
                React.createElement("p", { className: "hmd-note" },
                    "The Fano factor is 1 for a constant-rate Poisson process. It grows with the bin width when events cluster, and over minutes also because the rate changes through the afternoon, which is why the Poisson model's curve rises too. The single-exponential Hawkes model closes part of the gap to the observed value at one second and little of it at five minutes: its excitation fades within milliseconds, and the slower excitation that the multi-scale and power-law kernels add is missing. Lines and bands: median and 5-95% range over ",
                    paths,
                    " simulated paths per model.")))));
}
},
"src/tabs/math": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.MathTab = MathTab;
/* Math: the formulas behind the engine, with three small interactive demonstrations. */
const React = __importStar(require("react"));
const react_1 = require("react");
const charts_1 = require("../charts");
const plot_1 = require("../components/plot");
const ui_1 = require("../components/ui");
const E = __importStar(require("../engine"));
const format_1 = require("../format");
const overview_1 = require("./overview");
const EV = [0.4, 0.9, 1.0, 2.3, 2.5, 2.55, 4.0, 4.2];
/** log Gamma via Lanczos. */
function lgamma(z) {
    const g = 7, p = [0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059, 12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
    z -= 1;
    let a = p[0];
    const tt = z + g + 0.5;
    for (let i = 1; i < 9; i++)
        a += p[i] / (z + i);
    return 0.5 * Math.log(2 * Math.PI) + (z + 0.5) * Math.log(tt) - tt + Math.log(a);
}
function MathTab() {
    const [beta, setBeta] = (0, react_1.useState)(1.5);
    const [step, setStep] = (0, react_1.useState)(0);
    const [lmax, setLmax] = (0, react_1.useState)(2.2);
    const [hstep, setHstep] = (0, react_1.useState)(0.5);
    // 1. recursion stepper
    const rows = [];
    let A = 0;
    EV.forEach((t, i) => {
        const dt = i ? t - EV[i - 1] : NaN, decay = i ? Math.exp(-beta * dt) : NaN;
        if (i)
            A = decay * (1 + A);
        rows.push({ i: i + 1, t, dt, decay, A, lam: 0.5 + 0.6 * beta * A, cur: i === step });
    });
    return (React.createElement("div", { className: "hmd-grid" },
        React.createElement(ui_1.Panel, { span: 12, title: "1. Conditional intensity and likelihood" },
            React.createElement("p", null, "A point process is described by its intensity given the past. Hawkes: every event adds a kernel bump."),
            React.createElement(plot_1.Tex, { src: "\\lambda(t) = \\mu(t) + \\sum_{t_j < t} \\alpha f(t - t_j), \\qquad \\ell = \\sum_i \\log \\lambda(t_i) - \\int_0^T \\lambda(s)\\,ds" }),
            React.createElement("p", null, "The first term rewards intensity where events happened; the integral (the compensator) penalises intensity where nothing happened."),
            React.createElement("p", { className: "hmd-note" },
                React.createElement(ui_1.Ext, { href: overview_1.GH + "docs/tutorial/02_likelihood.md" }, "Derivation (tutorial chapter 2)"))),
        React.createElement(ui_1.Panel, { span: 6, title: "2. Branching ratio and stationarity" },
            React.createElement(plot_1.Tex, { src: "n = \\int_0^\\infty \\phi(t)\\,dt = \\alpha, \\qquad \\bar\\lambda = \\frac{\\mu}{1 - n}, \\qquad \\text{cluster size} = \\frac{1}{1-n}" }),
            React.createElement("p", null,
                "Each event has on average n direct children. n is the share of events that are triggered by other events; n \u2265 1 explodes. With D types the branching matrix G must have spectral radius below 1, and the mean rates are (I - G)^",
                "{-1}",
                " mu."),
            React.createElement("p", { className: "hmd-note" },
                React.createElement(ui_1.Ext, { href: overview_1.GH + "docs/tutorial/03_hawkes.md" }, "Tutorial chapter 3"))),
        React.createElement(ui_1.Panel, { span: 6, title: "3. Concave estimation" },
            React.createElement(plot_1.Tex, { src: "\\ell(\\vartheta) = \\sum_i \\log(x_i^\\top \\vartheta) - c^\\top \\vartheta, \\qquad H = -X^\\top \\mathrm{diag}(1/\\lambda^2) X \\preceq 0" }),
            React.createElement("p", null, "For a fixed decay, every model here (Poisson, Hawkes, multivariate, histogram kernels) has an intensity linear in non-negative parameters, so the likelihood is concave: a projected Newton method finds the unique optimum; EM attributes each event to its likely parent and climbs monotonically."),
            React.createElement("p", { className: "hmd-note" },
                React.createElement(ui_1.Ext, { href: overview_1.GH + "docs/tutorial/04_estimation.md" }, "Tutorial chapter 4"))),
        React.createElement(ui_1.Panel, { span: 12, title: "4. The O(n) recursion, one event at a time" },
            React.createElement(plot_1.Tex, { src: "A_i = \\sum_{j<i} e^{-\\beta(t_i - t_j)} = e^{-\\beta(t_i - t_{i-1})}\\,(1 + A_{i-1})" }),
            React.createElement("div", { className: "hmd-controls" },
                React.createElement(ui_1.Slider, { label: "beta", min: 0.2, max: 5, step: 0.1, value: beta, onInput: setBeta, digits: 1 })),
            React.createElement("div", { style: { display: "flex", gap: "6px", margin: "8px 0" } },
                React.createElement("button", { className: "hmd-btn", type: "button", onClick: () => setStep((s) => Math.max(0, s - 1)) }, "\u25C0 back"),
                React.createElement("button", { className: "hmd-btn primary", type: "button", onClick: () => setStep((s) => Math.min(EV.length - 1, s + 1)) }, "next event \u25B6")),
            React.createElement("div", { className: "hmd-steps" },
                React.createElement(ui_1.Table, { rows: rows.slice(0, step + 1), columns: [
                        { key: "i", label: "i", num: true }, { key: "t", label: "t_i", num: true, fmt: (v) => (0, format_1.fmt)(v, 2) },
                        { key: "dt", label: "t_i - t_{i-1}", num: true, fmt: (v) => (0, format_1.fmt)(v, 3) }, { key: "decay", label: "e^{-beta dt}", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) },
                        { key: "A", label: "A_i = e^{-beta dt}(1 + A_{i-1})", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) },
                        { key: "lam", label: "lambda(t_i) = mu + alpha beta A_i", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) }
                    ] })),
            React.createElement("p", { className: "hmd-note" }, "mu = 0.5, alpha = 0.6. Events at 2.5 and 2.55 sit close together: the second inherits almost all of the first's excitation plus one.")),
        React.createElement(ui_1.Panel, { span: 6, title: "5. Thinning (Lewis-Shedler)" },
            React.createElement(plot_1.Tex, { src: "\\text{keep } s \\text{ with probability } \\lambda(s)/\\lambda_{\\max}" }),
            React.createElement("div", { className: "hmd-controls" },
                React.createElement(ui_1.Slider, { label: "proposal rate lambda_max", min: 1.9, max: 6, step: 0.1, value: lmax, onInput: setLmax, digits: 1 })),
            React.createElement(plot_1.Plot, { deps: [lmax], fig: () => {
                    const t = (0, charts_1.theme)();
                    const rate = (s) => 1 + 0.9 * Math.sin((2 * Math.PI * s) / 10);
                    const rng = E.makeRng(5);
                    const cand = [];
                    let s = 0;
                    while (true) {
                        s += rng.exponential(lmax);
                        if (s > 30)
                            break;
                        cand.push({ s, u: rng.random() * lmax });
                    }
                    const acc = cand.filter((c) => c.u < rate(c.s)), rej = cand.filter((c) => c.u >= rate(c.s));
                    const g = E.linspace(0, 30, 300);
                    return {
                        traces: [
                            { x: g, y: g.map(rate), mode: "lines", name: "lambda(t)", line: { color: t.acc } },
                            { x: [0, 30], y: [lmax, lmax], mode: "lines", name: "proposal rate", line: { color: t.muted, dash: "dash" } },
                            { x: acc.map((c) => c.s), y: acc.map((c) => c.u), mode: "markers", name: `kept ${acc.length}`, marker: { color: t.acc, size: 6 } },
                            { x: rej.map((c) => c.s), y: rej.map((c) => c.u), mode: "markers", name: `rejected ${rej.length}`, marker: { color: t.bad, size: 6, symbol: "circle-open" } },
                        ],
                        layout: { xaxis: { title: { text: "time" } }, yaxis: { title: { text: "u x proposal rate" } } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "A higher proposal rate wastes more proposals but stays exact; below max lambda(t) = 1.9 thinning would be biased.")),
        React.createElement(ui_1.Panel, { span: 6, title: "6. A power law is a mixture of exponentials" },
            React.createElement(plot_1.Tex, { src: "(x+c)^{-(1+\\theta)} = \\frac{1}{\\Gamma(1+\\theta)}\\int_0^\\infty s^{\\theta} e^{-s(x+c)}\\,ds \\approx \\sum_m w_m e^{-s_m x}" }),
            React.createElement("div", { className: "hmd-controls" },
                React.createElement(ui_1.Slider, { label: "trapezoid step h (log s)", min: 0.2, max: 2, step: 0.05, value: hstep, onInput: setHstep, digits: 2 })),
            React.createElement(plot_1.Plot, { deps: [hstep], fig: () => {
                    const t = (0, charts_1.theme)();
                    const c = 0.05, th = 0.4;
                    const us = [];
                    for (let u = Math.log(1e-6); u <= Math.log(1e5); u += hstep)
                        us.push(u);
                    const w = us.map((u) => Math.exp(Math.log(th) + th * Math.log(c) - lgamma(1 + th) + (th + 1) * u - Math.exp(u) * c + Math.log(hstep)));
                    const xs = E.linspace(-3, 3, 120).map((v) => Math.pow(10, v));
                    const exact = xs.map((x) => th * Math.pow(c, th) * Math.pow(x + c, -1 - th));
                    const approx = xs.map((x) => us.reduce((s, u, i) => s + w[i] * Math.exp(-Math.exp(u) * x), 0));
                    const err = xs.map((x, i) => Math.abs(approx[i] - exact[i]) / exact[i]);
                    return {
                        traces: [
                            { x: xs, y: exact, mode: "lines", name: "Lomax density", line: { color: t.series[1], width: 4 }, opacity: 0.5 },
                            { x: xs, y: approx, mode: "lines", name: `${us.length} exponentials`, line: { color: t.ink, dash: "dash" } },
                            { x: xs, y: err, mode: "lines", name: "relative error (right axis)", yaxis: "y2", line: { color: t.bad, width: 1 } },
                        ],
                        layout: { xaxis: { type: "log", title: { text: "lag" } }, yaxis: { type: "log", title: { text: "density" } },
                            yaxis2: { type: "log", overlaying: "y", side: "right", showgrid: false, title: { text: "relative error" } } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "The trapezoidal rule on log s converges geometrically: the decay sums of each exponential are computed once, which made power-law fits 100x faster.")),
        React.createElement(ui_1.Panel, { span: 12, title: "7. Time rescaling and goodness of fit" },
            React.createElement(plot_1.Tex, { src: "\\xi_i = \\Lambda(t_i) - \\Lambda(t_{i-1}) \\sim \\text{i.i.d. Exp}(1) \\text{ under the true model}" }),
            React.createElement("p", null, "Out of sample, the research compares models by their log-likelihood per block with a Newey-West t-statistic (a Diebold-Mariano test on log scores), because Hawkes vs Poisson is a non-standard testing problem: under the null the decay is not identified."),
            React.createElement("p", { className: "hmd-note" },
                React.createElement(ui_1.Ext, { href: overview_1.GH + "docs/tutorial/08_diagnostics.md" }, "Tutorial chapter 8"),
                " · ",
                React.createElement(ui_1.Ext, { href: overview_1.GH + "docs/tutorial/README.md" }, "all ten chapters")))));
}
},
"src/tabs/overview": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.metric = exports.REPO = exports.GH = void 0;
exports.Overview = Overview;
/* Overview: the five questions, headline numbers and the data. */
const React = __importStar(require("react"));
const ui_1 = require("../components/ui");
const format_1 = require("../format");
exports.GH = "https://github.com/RasmusCodes/hawkes-market-detective/blob/main/";
exports.REPO = "https://github.com/RasmusCodes/hawkes-market-detective";
/** A metric of an experiment in overview.json (undefined when missing). */
const metric = (O, id, key) => O.experiments.find((e) => e.experiment_id === id)?.metrics?.[key];
exports.metric = metric;
function Overview({ D }) {
    const O = D.overview;
    const m = (id, k) => (0, exports.metric)(O, id, k);
    const qs = [
        { id: "Q1", q: "Does a Hawkes model beat a Poisson baseline?", kind: "mixed",
            a: `Intraday, everywhere: ${m("HMD-Q1-ITCH-TRADES", "n_supported_H1_vs_P1")}/23 trade and ${m("HMD-Q1-ITCH-MID", "n_supported_H1_vs_P1")}/23 mid-price series out of sample on 2019-12-30, and ${m("HMD-M1-ITCH-TRADES", "n_symbol_days_supported_new")}/${m("HMD-M1-ITCH-TRADES", "n_symbol_days_new")} trade and ${m("HMD-M1-ITCH-MID", "n_symbol_days_supported_new")}/${m("HMD-M1-ITCH-MID", "n_symbol_days_new")} mid-price symbol-days on six more days (addendum M1). Daily large moves scaled by recent volatility: ${m("HMD-Q1-DAILY", "n_supported_H1_vs_P1")}/14.` },
        { id: "Q2", q: "How stable are the excitation parameters?", kind: "mixed",
            a: `They drift (equal parameters across half-hours rejected for ${m("HMD-Q2-ITCH", "n_equality_rejected_1pct")}/23 symbols, across the six new days for ${m("HMD-M2-ITCH-DAYS", "n_equality_rejected_1pct_new")}/23) but the clustering persists: branching ratio above 0.1 in every window for ${m("HMD-Q2-ITCH", "n_min_branching_above_0p1")}/23, and on every new day for ${m("HMD-M2-ITCH-DAYS", "n_symbols_branching_above_0p1_every_new_day")}/23.` },
        { id: "Q3", q: "Can intensity predict volatility bursts?", kind: "no",
            a: `Not beyond a volatility model: daily Hawkes vs EWMA log-score t = ${(0, format_1.fmt)(m("HMD-Q3-DAILY", "test_t_hawkes_vs_ewma"))}; next-minute activity: EWMA rank correlation ${(0, format_1.fmt)(m("HMD-Q3-ITCH", "median_spearman_ewma"))} vs Hawkes ${(0, format_1.fmt)(m("HMD-Q3-ITCH", "median_spearman_hawkes"))}.` },
        { id: "Q4", q: "Directional or merely correlated?", kind: "mixed",
            a: `Daily: correlated (same-day co-occurrence ${(0, format_1.fmt)(m("HMD-Q4-DAILY", "median_cooccurrence_ratio"), 1)}x chance, ${m("HMD-Q4-DAILY", "n_significant_holm")}/182 lagged links). Milliseconds: ETFs lead stocks. SMH → NVDA, QQQ → NVDA, QQQ → SPY and NVDA → AMD are directional on at least 5 of the 6 new days (${m("HMD-M4-ITCH-DAYS", "n_links_directional_across_days")}/10 links), checked against a 1,000-shift placebo.` },
        { id: "Q5", q: "Does clustering survive out of sample?", kind: "mixed",
            a: `On another venue and on other days, yes: Nasdaq-fitted excitation improves BX for ${(0, format_1.pct)(m("HMD-Q5-ITCH-BX", "share_positive_gain"))} of symbols (t = ${(0, format_1.fmt)(m("HMD-Q5-ITCH-BX", "pooled_nw_t"), 1)}), and a fit from one sample day improves the next for ${(0, format_1.pct)(m("HMD-M7-ITCH-TRANSFER", "share_positive_gain"))} of ${m("HMD-M7-ITCH-TRANSFER", "n_symbol_transfers")} symbol-transfers (M7). In fresh 2025-26 daily data, no (${(0, format_1.pct)(m("HMD-Q5-DAILY", "share_positive_fresh_gain"))}, t = ${(0, format_1.fmt)(m("HMD-Q5-DAILY", "pooled_fresh_t"))}).` },
        { id: "L1", q: "Does it hold on live data? (exploratory)", kind: "mixed",
            a: `On a two-hour live session of public crypto trade feeds (${(0, format_1.fmt)(m("HMD-L1-LIVE-CRYPTO", "events") / 1000, 0)}k trades), the continuously refitted model beat Poisson in every five-minute block on all three streams. Its alerts were not followed by busier minutes (lift 1.00-1.03). See the Live tab.` },
    ];
    const words = { yes: "supported", no: "not supported", mixed: "depends on scale", info: "" };
    const short = ["intraday yes · daily no", "drift, but persists", "not supported", "daily: correlated · ms: ETFs lead", "other venue & days yes · fresh daily no", "fit yes · alerts no"];
    return (React.createElement("div", { className: "hmd-grid" },
        React.createElement(ui_1.Panel, { span: 12 },
            React.createElement("p", { className: "hmd-lead" }, "Do financial events trigger more events? This terminal estimates Hawkes processes, point processes in which every event raises the chance of the next, on Nasdaq trade and quote data from seven trading days, 35 years of daily semiconductor moves, SEC filings and live crypto trade feeds, and tests five pre-registered questions out of sample. Everything on the Simulator, Estimation and Math tabs is computed live in your browser by a TypeScript port of the Python engine."),
            React.createElement("div", { className: "hmd-kpis" },
                React.createElement(ui_1.Kpi, { v: `${m("HMD-Q1-ITCH-TRADES", "n_supported_H1_vs_P1")}/23`, l: "trade series where Hawkes beats Poisson out of sample" }),
                React.createElement(ui_1.Kpi, { v: (0, format_1.fmt)(m("HMD-Q1-ITCH-TRADES", "median_branching_H1")), l: "median branching ratio of trades" }),
                React.createElement(ui_1.Kpi, { v: `${(0, format_1.fmt)(1000 * m("HMD-Q1-ITCH-TRADES", "median_mean_lag_s_H1"), 2)} ms`, l: "median mean excitation lag" }),
                React.createElement(ui_1.Kpi, { v: `${(0, format_1.fmt)(m("HMD-Q4-DAILY", "median_cooccurrence_ratio"), 1)}x`, l: "same-day co-moves vs chance (daily)" }),
                React.createElement(ui_1.Kpi, { v: `${m("HMD-Q4-DAILY", "n_significant_holm")}/182`, l: "lagged daily links after Holm" }),
                React.createElement(ui_1.Kpi, { v: "none", l: "tradable edge after costs" }))),
        qs.map((q, i) => (React.createElement("div", { key: q.id, className: "hmd-panel hmd-s12" },
            React.createElement("div", { className: "hmd-q " + q.kind },
                React.createElement("div", null,
                    React.createElement("span", { className: "id" }, q.id + "  "),
                    React.createElement("b", null, q.q),
                    "  ",
                    React.createElement(ui_1.Badge, { kind: q.kind }, short[i] || words[q.kind])),
                React.createElement("p", { style: { margin: "4px 0 0" } }, q.a))))),
        React.createElement(ui_1.Panel, { span: 7, title: "Data and what leaves the machine" },
            React.createElement(ui_1.Table, { rows: O.project.datasets, columns: [{ key: "id", label: "dataset" }, { key: "source", label: "source" }, { key: "licence", label: "licence" }, { key: "committed", label: "published" }] })),
        React.createElement(ui_1.Panel, { span: 5, title: "Read more" },
            React.createElement("p", null,
                React.createElement(ui_1.Ext, { href: exports.GH + "docs/RESEARCH_REPORT.md" }, "Research report"),
                " \u2013 every number with its experiment id."),
            React.createElement("p", null,
                React.createElement(ui_1.Ext, { href: exports.GH + "docs/PREREGISTRATION.md" }, "Pre-registration"),
                " \u2013 fixed before any real-data fit (commit 9cc3682)."),
            React.createElement("p", null,
                React.createElement(ui_1.Ext, { href: exports.GH + "docs/tutorial/README.md" }, "Tutorial"),
                " \u2013 ten chapters of derivations, from Poisson processes to live streaming estimation."),
            React.createElement("p", null,
                React.createElement(ui_1.Ext, { href: exports.REPO }, "Code on GitHub"),
                " \u2013 engine, tests (incl. checks against the tick library), research scripts."),
            React.createElement("p", { className: "hmd-note" }, "Keyboard: press 1-9 and 0 to switch tabs."))));
}
},
"src/tabs/research": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.Research = Research;
/* Research results: the seven-day addendum, the five questions in charts, and every experiment record. */
const React = __importStar(require("react"));
const react_1 = require("react");
const charts_1 = require("../charts");
const plot_1 = require("../components/plot");
const ui_1 = require("../components/ui");
const data_1 = require("../data");
const format_1 = require("../format");
const protocol_1 = require("../protocol");
const sum = (rows, k) => rows.reduce((a, r) => a + (r[k] || 0), 0);
/** Panels for the pre-registered seven-day addendum (a11ac55). */
function SevenDays({ M }) {
    const newT = M.m1_trades_by_day.filter((r) => r.new_day), newM = M.m1_mid_by_day.filter((r) => r.new_day);
    const m5new = M.m5_by_day.filter((r) => String(r.day) !== "20191230");
    const m7new = M.m7_by_transfer.filter((r) => String(r.day) !== "20191230"); // judged: evaluation on a new day
    const byDay = Object.fromEntries(M.days.map((d) => [d, { day: (0, format_1.dayLabel)(d), original: d === "20191230" ? "original" : "new" }]));
    const merge = [[M.m3_by_day, ["median_spearman_hawkes", "median_spearman_ewma"]], [M.x1_by_day, ["n", "n_const_higher"]],
        [M.x2_by_day, ["median_hit_rate", "median_net_cents"]], [M.x3_by_day, ["median_lift", "share_lift_above_1"]]];
    for (const [rows, keys] of merge)
        for (const r of rows)
            for (const k of keys)
                if (byDay[String(r.day)])
                    byDay[String(r.day)][k] = r[k];
    const V = M.verdicts;
    return (React.createElement(React.Fragment, null,
        React.createElement(ui_1.Panel, { span: 12, title: "Seven trading days: pre-registered addendum (a11ac55)" },
            React.createElement("p", { className: "hmd-lead" }, "The one-day intraday results were re-tested on six more Nasdaq days from 2019-2020, and on the BX venue on all seven. The decision rules were fixed and pushed before any new day was analysed."),
            React.createElement("div", { className: "hmd-kpis" },
                React.createElement(ui_1.Kpi, { v: `${sum(newT, "n_supported")}/${sum(newT, "n_series")}`, l: "M1 trade series: Hawkes beats Poisson (new days)" }),
                React.createElement(ui_1.Kpi, { v: `${sum(newM, "n_supported")}/${sum(newM, "n_series")}`, l: "M1 mid-price series" }),
                React.createElement(ui_1.Kpi, { v: `${sum(m5new, "n_positive")}/${sum(m5new, "n_symbols")}`, l: "M5 Nasdaq excitation helps on BX" }),
                React.createElement(ui_1.Kpi, { v: `${sum(m7new, "n_positive")}/${sum(m7new, "n")}`, l: "M7 fitted on one day, helps on the next" }),
                React.createElement(ui_1.Kpi, { v: `${M.m4_links.filter((r) => r.directional_across_days).length}/${M.m4_links.length}`, l: "M4 directed links directional on \u22655 of 6 days" })),
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    const t = (0, charts_1.theme)(), x = M.m1_trades_by_day.map((r) => (0, format_1.dayLabel)(r.day));
                    return {
                        traces: [
                            { x, y: M.m1_trades_by_day.map((r) => r.median_branching_H1), type: "bar", name: "trades: median branching", marker: { color: t.acc },
                                hovertext: M.m1_trades_by_day.map((r) => `${r.n_supported}/${r.n_series} supported, median lag ${(0, format_1.fmt)(r.median_mean_lag_ms, 2)} ms`), hoverinfo: "x+y+text" },
                            { x, y: M.m1_mid_by_day.map((r) => r.median_branching_H1), type: "bar", name: "mid-price changes", marker: { color: t.series[1] },
                                hovertext: M.m1_mid_by_day.map((r) => `${r.n_supported}/${r.n_series} supported`), hoverinfo: "x+y+text" },
                        ],
                        layout: { barmode: "group", yaxis: { title: { text: "median branching ratio" }, rangemode: "tozero" }, xaxis: { type: "category" },
                            annotations: [{ x: "2019-12-30", y: 0, yref: "paper", yanchor: "top", text: "original day", showarrow: false, font: { size: 10, color: t.muted }, yshift: -26 }] },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" },
                V["HMD-M1-ITCH-TRADES"],
                " Median mean lag 0.31 to 0.54 ms by day: the clustering lives below a millisecond on every day.")),
        React.createElement(ui_1.Panel, { span: 6, title: "M2 \u00B7 branching ratio across days, by symbol" },
            React.createElement(plot_1.Plot, { tall: true, deps: [], fig: () => {
                    const t = (0, charts_1.theme)(), syms = M.m2_by_symbol.map((r) => r.symbol);
                    return {
                        traces: M.days.map((d, i) => ({
                            x: syms, y: syms.map((s) => (M.m2_by_day_symbol.find((r) => r.symbol === s && String(r.day) === d) || {}).branching),
                            mode: "markers", type: "scatter", name: (0, format_1.dayLabel)(d), marker: { size: 7, color: d === "20191230" ? t.ink : t.series[i % t.series.length], symbol: d === "20191230" ? "diamond" : "circle", opacity: 0.85 },
                        })),
                        layout: { yaxis: { title: { text: "branching ratio (one day)" }, rangemode: "tozero" }, xaxis: { tickangle: -45, type: "category" } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" },
                V["HMD-M2-ITCH-DAYS"],
                " So the size of the excitation moves from day to day (exact equality is rejected), but it is present on every day.")),
        React.createElement(ui_1.Panel, { span: 6, title: "M4 \u00B7 lead-lag links across days" },
            React.createElement(ui_1.Table, { rows: M.m4_links, sortKey: "median_asym_z", dir: -1, columns: [
                    { key: "link", label: "link (source→target)" },
                    { key: "n_new_days_directional", label: "directional (of 6)", num: true },
                    { key: "n_new_days_beats_placebo", label: "beats placebo (of 6)", num: true },
                    { key: "median_asym_z", label: "median asym. z", num: true, fmt: (v) => (0, format_1.fmt)(v, 1) },
                    { key: "median_alpha", label: "median α", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) },
                    { key: "directional_across_days", label: "verdict", render: (r) => (r.directional_across_days ? React.createElement(ui_1.Badge, { kind: "yes" }, "directional") : React.createElement(ui_1.Badge, { kind: "no" }, "not")) }
                ] }),
            React.createElement("p", { className: "hmd-note" },
                V["HMD-M4-ITCH-DAYS"],
                " Every link also beats its placebo on every day, so 'beats placebo' alone does not separate cause from common reaction: the asymmetry between the two directions does.")),
        React.createElement(ui_1.Panel, { span: 6, title: "M6 \u00B7 placebo with 1,000 shifts (2019-12-30)" },
            React.createElement(ui_1.Table, { rows: M.m6_links, sortKey: "placebo_observed", dir: -1, columns: [
                    { key: "link", label: "link" }, { key: "placebo_observed", label: "observed", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) },
                    { key: "placebo_null_q95", label: "placebo 95%", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) },
                    { key: "placebo_null_max", label: "placebo max", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) },
                    { key: "placebo_p", label: "p", num: true, fmt: (v) => (0, format_1.fmt)(v, 4) },
                    { key: "directional", label: "directional", render: (r) => (r.directional ? React.createElement(ui_1.Badge, { kind: "yes" }, "yes") : "–") }
                ] }),
            React.createElement("p", { className: "hmd-note" },
                V["HMD-M6-PLACEBO"],
                " With 20 shifts the smallest possible p-value was 1/21 = 0.048; with 1,000 it is 1/1001 \u2248 0.001.")),
        React.createElement(ui_1.Panel, { span: 6, title: "M5 \u00B7 M7 \u00B7 other venue, other days" },
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    const t = (0, charts_1.theme)();
                    return {
                        traces: [
                            { x: M.m5_by_day.map((r) => (0, format_1.dayLabel)(r.day)), y: M.m5_by_day.map((r) => r.pooled_nw_t), type: "bar", name: "M5: Nasdaq → BX, pooled t", marker: { color: t.acc } },
                            { x: m7new.map((r) => (0, format_1.dayLabel)(r.day)), y: m7new.map((r) => r.n_positive / r.n), type: "scatter", mode: "lines+markers", name: "M7: share improved, fit from the previous sample day (right)", yaxis: "y2", line: { color: t.series[1] } },
                        ],
                        layout: { xaxis: { type: "category" }, yaxis: { title: { text: "pooled Newey-West t" }, rangemode: "tozero" },
                            yaxis2: { title: { text: "share of symbols" }, overlaying: "y", side: "right", range: [0, 1.05], tickformat: ".0%" } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" },
                V["HMD-M5-ITCH-BX-DAYS"],
                " ",
                V["HMD-M7-ITCH-TRANSFER"])),
        React.createElement(ui_1.Panel, { span: 12, title: "M3 \u00B7 X1-X3 \u00B7 forecasting and trading checks, by day" },
            React.createElement(ui_1.Table, { rows: Object.values(byDay), sortKey: "day", dir: 1, columns: [
                    { key: "day", label: "day" }, { key: "original", label: "" },
                    { key: "median_spearman_hawkes", label: "M3 rank corr. Hawkes", num: true, fmt: (v) => (0, format_1.fmt)(v, 2) },
                    { key: "median_spearman_ewma", label: "M3 rank corr. EWMA", num: true, fmt: (v) => (0, format_1.fmt)(v, 2) },
                    { key: "n_const_higher", label: "X1 const. baseline higher", num: true, render: (r) => `${r.n_const_higher}/${r.n}` },
                    { key: "median_hit_rate", label: "X2 direction hit rate", num: true, fmt: (v) => (0, format_1.pct)(v, 1) },
                    { key: "median_net_cents", label: "X2 net ¢/share/trade", num: true, fmt: (v) => (0, format_1.fmt)(v, 2), cls: (r) => (r.median_net_cents < 0 ? "bad" : "good") },
                    { key: "median_lift", label: "X3 alert lift", num: true, fmt: (v) => (0, format_1.fmt)(v, 2) },
                    { key: "share_lift_above_1", label: "X3 share lift > 1", num: true, fmt: (v) => (0, format_1.pct)(v, 0) }
                ] }),
            React.createElement("p", { className: "hmd-note" },
                V["HMD-M3-ITCH-DAYS"],
                " ",
                V["HMD-X2-DIRECTION-DAYS"],
                " ",
                V["HMD-X3-ALERTS-DAYS"],
                " ",
                V["HMD-X1-BASELINE-DAYS"]))));
}
function Research({ D }) {
    const O = D.overview, I = D.itch, Dl_ = D.daily, Ed = D.edgar;
    const [q, setQ] = (0, react_1.useState)("all");
    const qs = ["all", ...new Set(O.experiments.map((e) => e.question))].map((x) => [x, x === "all" ? "all" : x]);
    const rows = O.experiments.filter((e) => q === "all" || e.question === q).map((e) => ({ ...e, protocol: (0, protocol_1.protocol)(e) }));
    return (React.createElement("div", { className: "hmd-grid" },
        D.itch_days ? React.createElement(SevenDays, { M: D.itch_days }) : null,
        React.createElement(ui_1.Panel, { span: 12, title: "Q1 intraday, 2019-12-30: out-of-sample gain of Hawkes over Poisson (13:00-16:00)" },
            React.createElement(plot_1.Plot, { tall: true, deps: [], fig: () => {
                    const t = (0, charts_1.theme)();
                    const tr = [...I.trades].sort((a, b) => a.H1_vs_P1_gain_per_event - b.H1_vs_P1_gain_per_event);
                    const mid = Object.fromEntries(I.mid.map((r) => [r.symbol, r]));
                    return {
                        traces: [
                            { y: tr.map((r) => r.symbol), x: tr.map((r) => r.H1_vs_P1_gain_per_event), type: "bar", orientation: "h", name: "trades", marker: { color: t.acc } },
                            { y: tr.map((r) => r.symbol), x: tr.map((r) => mid[r.symbol]?.H1_vs_P1_gain_per_event), type: "bar", orientation: "h", name: "mid-price changes", marker: { color: t.series[1] } },
                        ],
                        layout: { barmode: "group", xaxis: { title: { text: "nats per event" } }, margin: { l: 60 } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Log-likelihood gain per event on the test window, same 30-minute baseline for both models; all 46 series significant after Holm.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Q1 daily: gain over Poisson, 2013-2024 (total nats)" },
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    const t = (0, charts_1.theme)(), d1 = Dl_.q1;
                    return {
                        traces: [{ x: d1.map((r) => r.series), y: d1.map((r) => r.test_H1_vs_P1_gain), type: "bar", name: "2013-2024", marker: { color: d1.map((r) => (r.test_H1_vs_P1_gain > 0 ? t.acc : t.bad)) } }],
                        layout: { yaxis: { title: { text: "log-likelihood gain" } }, showlegend: false },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Large moves scaled by recent volatility barely self-excite: most fitted branching ratios are zero, so the models coincide.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Q3: burst-day log score, 2013-2024" },
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    const t = (0, charts_1.theme)(), q3 = Dl_.q3.filter((r) => r.window === "test");
                    return {
                        traces: [
                            { x: q3.map((r) => r.stock), y: q3.map((r) => r.logscore_hawkes), type: "bar", name: "Hawkes", marker: { color: t.acc } },
                            { x: q3.map((r) => r.stock), y: q3.map((r) => r.logscore_ewma_t), type: "bar", name: "EWMA-t", marker: { color: t.series[1] } },
                            { x: q3.map((r) => r.stock), y: q3.map((r) => r.logscore_base), type: "bar", name: "base rate", marker: { color: t.muted } },
                        ],
                        layout: { barmode: "group", yaxis: { title: { text: "mean log score per day" } } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Higher is better. Hawkes beats the base rate but not a volatility model with fat tails (pooled Diebold-Mariano t = 0.52).")),
        React.createElement(ui_1.Panel, { span: 6, title: "Q5: fresh 2025-2026 data, gain over Poisson (models from 2000-2012)" },
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    const t = (0, charts_1.theme)(), q5 = Dl_.q5;
                    return {
                        traces: [{ x: q5.map((r) => r.series), y: q5.map((r) => r.fresh_gain_H1_vs_P1), type: "bar", marker: { color: q5.map((r) => (r.fresh_gain_H1_vs_P1 > 0 ? t.acc : t.bad)) }, name: "gain" }],
                        layout: { yaxis: { title: { text: "log-likelihood gain" } }, showlegend: false },
                    };
                } })),
        React.createElement(ui_1.Panel, { span: 6, title: "News: earnings-release arrivals per week (semiconductor issuers)" },
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    if (!Ed.earnings_weekly)
                        return null;
                    const t = (0, charts_1.theme)();
                    return {
                        traces: [{ x: Ed.earnings_weekly.week, y: Ed.earnings_weekly.count, type: "bar", marker: { color: t.acc }, name: "releases" }],
                        layout: { xaxis: { range: ["2021-01-01", "2026-12-01"] }, yaxis: { title: { text: "releases per week" } }, showlegend: false, bargap: 0 },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Self-excitation with a yearly baseline 0.79, with a week-of-quarter calendar 0.03; out of sample the self-exciting model still forecasts arrivals far better: it learns that the season has started.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Credit: bankruptcy 8-Ks per month, all SEC registrants" },
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    if (!Ed.bankruptcy_monthly)
                        return null;
                    const t = (0, charts_1.theme)();
                    return {
                        traces: [{ x: Ed.bankruptcy_monthly.month, y: Ed.bankruptcy_monthly.count, type: "bar", marker: { color: t.series[1] }, name: "filings" }],
                        layout: { yaxis: { title: { text: "Item 1.03 8-Ks per month" } }, showlegend: false, bargap: 0 },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Every Item 1.03 filing: branching 0.35 (t = 3.6 out of sample). First filing per issuer only: 0.05 (t = 0.75). The clustering is the same company filing again.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Earnings releases and large moves" },
            React.createElement(plot_1.Plot, { deps: [], fig: () => {
                    const t = (0, charts_1.theme)(), em = Ed.earnings_moves;
                    return {
                        traces: [{ x: em.map((r) => r.stock), y: em.map((r) => r.enrichment), type: "bar", marker: { color: t.acc }, name: "enrichment" }],
                        layout: { yaxis: { title: { text: "times more often than chance" } }, showlegend: false },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "Share of large-move days that fall in the two sessions after a release, relative to the share of all days in such windows.")),
        React.createElement(ui_1.Panel, { span: 12, title: "Experiment comparison" },
            React.createElement("div", { className: "hmd-controls" },
                React.createElement(ui_1.Select, { label: "question", options: qs, value: q, onChange: setQ })),
            React.createElement("div", null,
                React.createElement(ui_1.Table, { key: q, rows: rows, sortKey: "experiment_id", dir: 1, columns: [
                        { key: "experiment_id", label: "experiment" }, { key: "question", label: "Q" },
                        { key: "protocol", label: "protocol" }, { key: "result_kind", label: "kind" },
                        { key: "oos", label: "OOS", render: (r) => (r.oos ? "yes" : "no") },
                        { key: "verdict", label: "verdict", render: (r) => React.createElement("span", { style: { whiteSpace: "normal", display: "block", minWidth: "380px" } }, r.verdict) },
                        { key: "path", label: "data", render: (r) => React.createElement(ui_1.Dl, { href: (0, data_1.dataUrl)(`results/${r.path}`) }, "json") }
                    ] })))));
}
},
"src/tabs/simulator": function(require, module, exports){
"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || function (mod) {
    if (mod && mod.__esModule) return mod;
    var result = {};
    if (mod != null) for (var k in mod) if (k !== "default" && Object.prototype.hasOwnProperty.call(mod, k)) __createBinding(result, mod, k);
    __setModuleDefault(result, mod);
    return result;
};
Object.defineProperty(exports, "__esModule", { value: true });
exports.Simulator = Simulator;
/* Simulator: simulate a Hawkes process in the browser (branching or Ogata thinning). */
const React = __importStar(require("react"));
const react_1 = require("react");
const charts_1 = require("../charts");
const plot_1 = require("../components/plot");
const ui_1 = require("../components/ui");
const data_1 = require("../data");
const E = __importStar(require("../engine"));
const format_1 = require("../format");
/** Simulate with the given parameters and store the path for the Estimation and Alerts tabs. */
function simulate(P) {
    const k = P.family === "exponential" ? E.expKernel(P.alpha, P.beta) : E.powerLawKernel(P.alpha, P.c, P.theta);
    let sim;
    if (P.method === "branching")
        sim = { ...E.simulateBranching(P.mu, k, P.T, P.seed, Math.min(P.T, 60)), params: { ...P } };
    else {
        const o = E.simulateOgata(P.mu, k, P.T, P.seed);
        sim = { times: o.times, trace: o.trace, params: { ...P } };
    }
    data_1.state.sim = sim;
    const times = sim.times;
    const grid = E.linspace(0, P.T, 900);
    const lam = P.family === "exponential" ? E.intensityExp(times, grid, P.mu, P.alpha, P.beta) : E.intensityPowerLaw(times, grid, P.mu, P.alpha, P.c, P.theta);
    const comp = P.family === "exponential" ? E.compensatorExp(times, grid, P.mu, P.alpha, P.beta) : E.compensatorPowerLaw(times, grid, P.mu, P.alpha, P.c, P.theta);
    return { sim, P: { ...P }, grid, lam, comp, stat: P.alpha < 1 ? P.mu / (1 - P.alpha) : NaN };
}
function Simulator() {
    const [P, setP] = (0, react_1.useState)(() => ({ ...data_1.state.params }));
    const set = (patch) => { Object.assign(data_1.state.params, patch); setP({ ...data_1.state.params }); };
    const [out, setOut] = (0, react_1.useState)(null);
    const [err, setErr] = (0, react_1.useState)(null);
    const first = (0, react_1.useRef)(true);
    (0, react_1.useEffect)(() => {
        const run = () => {
            try {
                setOut(simulate(P));
                setErr(null);
            }
            catch (e) {
                setErr(String(e.message || e));
            }
        };
        if (first.current) {
            first.current = false;
            run();
            return;
        }
        const timer = window.setTimeout(run, 120);
        return () => clearTimeout(timer);
    }, [P]);
    const sliders = [
        React.createElement(ui_1.Slider, { key: "mu", label: "mu (baseline / s)", min: 0.05, max: 3, step: 0.05, value: P.mu, onInput: (v) => set({ mu: v }) }),
        React.createElement(ui_1.Slider, { key: "alpha", label: "alpha (branching ratio)", min: 0, max: 0.95, step: 0.01, value: P.alpha, onInput: (v) => set({ alpha: v }) }),
    ];
    if (P.family === "exponential")
        sliders.push(React.createElement(ui_1.Slider, { key: "beta", label: "beta (decay / s)", min: 0.1, max: 20, step: 0.1, value: P.beta, onInput: (v) => set({ beta: v }), digits: 1 }));
    else
        sliders.push(React.createElement(ui_1.Slider, { key: "c", label: "c (onset, s)", min: 0.01, max: 2, step: 0.01, value: P.c, onInput: (v) => set({ c: v }) }), React.createElement(ui_1.Slider, { key: "theta", label: "theta (tail)", min: 0.2, max: 3, step: 0.05, value: P.theta, onInput: (v) => set({ theta: v }) }));
    sliders.push(React.createElement(ui_1.Slider, { key: "T", label: "T (horizon, s)", min: 50, max: 2000, step: 10, value: P.T, onInput: (v) => set({ T: v }), digits: 0 }), React.createElement(ui_1.Slider, { key: "seed", label: "seed", min: 1, max: 999, step: 1, value: P.seed, onInput: (v) => set({ seed: v }), digits: 0 }));
    // KPIs and the branching / thinning summaries of the latest path
    const kpis = [];
    let sizes = [];
    if (out) {
        const { sim, P: Q, stat } = out, n = sim.times.length;
        kpis.push(React.createElement(ui_1.Kpi, { key: "n", v: (0, format_1.int)(n), l: "events" }), React.createElement(ui_1.Kpi, { key: "r", v: (0, format_1.fmt)(n / Q.T, 3), l: "observed rate" }), React.createElement(ui_1.Kpi, { key: "th", v: (0, format_1.fmt)(stat, 3), l: "theory mu/(1-alpha)" }));
        if (Q.method === "branching" && sim.cluster && sim.parent) {
            const m = new Map();
            sim.cluster.forEach((c) => m.set(c, (m.get(c) || 0) + 1));
            sizes = [...m.values()];
            const imm = sim.parent.filter((p) => p < 0).length;
            kpis.push(React.createElement(ui_1.Kpi, { key: "imm", v: (0, format_1.pct)(imm / Math.max(n, 1)), l: `immigrant share (theory ${(0, format_1.pct)(1 - Q.alpha)})` }), React.createElement(ui_1.Kpi, { key: "cs", v: (0, format_1.fmt)(sizes.reduce((a, b) => a + b, 0) / Math.max(sizes.length, 1)), l: `mean cluster size (theory ${(0, format_1.fmt)(1 / (1 - Q.alpha))})` }), React.createElement(ui_1.Kpi, { key: "lc", v: (0, format_1.int)(Math.max(...sizes, 0)), l: "largest cluster" }));
        }
        else if (sim.trace) {
            const tr = sim.trace, acc = tr.accepted.filter(Boolean).length;
            kpis.push(React.createElement(ui_1.Kpi, { key: "pr", v: (0, format_1.int)(tr.t.length), l: "proposals" }), React.createElement(ui_1.Kpi, { key: "ar", v: (0, format_1.pct)(acc / Math.max(tr.t.length, 1)), l: "acceptance rate" }));
        }
    }
    const branching = !!out && out.P.method === "branching";
    return (React.createElement("div", { className: "hmd-grid" },
        React.createElement(ui_1.Panel, { span: 12, title: "Simulate a Hawkes process" },
            React.createElement("div", { style: { display: "flex", gap: "10px", flexWrap: "wrap", marginBottom: "10px" } },
                React.createElement(ui_1.Segmented, { options: [["exponential", "Exponential"], ["power_law", "Power law"]], value: P.family, onChange: (v) => set({ family: v }) }),
                React.createElement(ui_1.Segmented, { options: [["branching", "Branching"], ["ogata", "Ogata thinning"]], value: P.method, onChange: (v) => set({ method: v }) })),
            React.createElement("div", { className: "hmd-controls" }, sliders),
            React.createElement("p", { className: "hmd-note" }, "Branching: immigrants arrive at rate mu, every event has Poisson(alpha) children at delays drawn from the kernel. Ogata: propose at the current intensity, accept with probability lambda(s)/bound; both give the same process.")),
        React.createElement(ui_1.Panel, { span: 12, title: "Conditional intensity and events" },
            React.createElement(plot_1.Plot, { tall: true, deps: [out], fig: () => {
                    if (!out)
                        return null;
                    const t = (0, charts_1.theme)(), { grid, lam, P: Q, stat } = out, times = out.sim.times;
                    return {
                        traces: [
                            { x: grid, y: lam, type: "scatter", mode: "lines", name: "lambda(t)", line: { color: t.acc, width: 1.3 } },
                            { x: [0, Q.T], y: [Q.mu, Q.mu], mode: "lines", name: "baseline mu", line: { color: t.muted, dash: "dash", width: 1 } },
                            { x: [0, Q.T], y: [stat, stat], mode: "lines", name: "stationary mean mu/(1-alpha)", line: { color: t.series[1], dash: "dot", width: 1.2 } },
                            { x: times, y: times.map(() => 0), mode: "markers", name: "events", marker: { symbol: "line-ns-open", size: 9, color: t.ink } },
                        ],
                        layout: { xaxis: { title: { text: "time (s)" } }, yaxis: { title: { text: "events per second" }, rangemode: "tozero" } },
                    };
                } }),
            React.createElement("div", { className: "hmd-kpis" }, err ? React.createElement("div", { className: "hmd-err" }, err) : kpis)),
        React.createElement(ui_1.Panel, { span: 6, title: "Counting process vs compensator" },
            React.createElement(plot_1.Plot, { deps: [out], fig: () => {
                    if (!out)
                        return null;
                    const t = (0, charts_1.theme)(), { grid, comp } = out, times = out.sim.times;
                    let j = 0;
                    const N = grid.map((g) => { while (j < times.length && times[j] <= g)
                        j++; return j; });
                    return {
                        traces: [
                            { x: grid, y: N, mode: "lines", name: "N(t)", line: { color: t.ink, shape: "hv", width: 1 } },
                            { x: grid, y: comp, mode: "lines", name: "Lambda(t)", line: { color: t.acc, width: 1.5 } },
                        ],
                        layout: { xaxis: { title: { text: "time (s)" } }, yaxis: { title: { text: "count" } } },
                    };
                } }),
            React.createElement("p", { className: "hmd-note" }, "N(t) - Lambda(t) is a martingale: the compensator is the model's running forecast of the count.")),
        React.createElement(ui_1.Panel, { span: 6, title: "Family tree / thinning trace" },
            React.createElement(plot_1.Plot, { deps: [out], fig: () => {
                    if (!out)
                        return null;
                    const t = (0, charts_1.theme)(), sim = out.sim, times = sim.times;
                    if (out.P.method === "branching" && sim.parent && sim.generation && sim.cluster) {
                        const parent = sim.parent, gen = sim.generation, cl = sim.cluster;
                        const lim = Math.min(times.length, 500);
                        const xs = [], ys = [];
                        for (let i = 0; i < lim; i++)
                            if (parent[i] >= 0 && parent[i] < lim) {
                                xs.push(times[parent[i]], times[i], null);
                                ys.push(gen[parent[i]], gen[i], null);
                            }
                        return {
                            traces: [
                                { x: xs, y: ys, mode: "lines", name: "parent → child", line: { color: t.rule, width: 1 }, hoverinfo: "skip" },
                                { x: times.slice(0, lim), y: gen.slice(0, lim), mode: "markers", name: "events", marker: { size: 6, color: cl.slice(0, lim).map((c) => t.series[c % t.series.length]) } },
                            ],
                            layout: { xaxis: { title: { text: "time (s), first 500 events" } }, yaxis: { title: { text: "generation" } }, showlegend: false },
                        };
                    }
                    const tr = sim.trace;
                    if (!tr)
                        return null;
                    const lim = Math.min(tr.t.length, 600);
                    const idx = Array.from({ length: lim }, (_, i) => i);
                    const yes = idx.filter((i) => tr.accepted[i]), no = idx.filter((i) => !tr.accepted[i]);
                    return {
                        traces: [
                            { x: idx.map((i) => tr.t[i]), y: idx.map((i) => tr.bound[i]), mode: "lines", name: "bound", line: { color: t.muted, shape: "vh", width: 1 } },
                            { x: yes.map((i) => tr.t[i]), y: yes.map((i) => tr.lam[i]), mode: "markers", name: "accepted", marker: { color: t.acc, size: 6 } },
                            { x: no.map((i) => tr.t[i]), y: no.map((i) => tr.lam[i]), mode: "markers", name: "rejected", marker: { color: t.bad, size: 6, symbol: "circle-open" } },
                        ],
                        layout: { xaxis: { title: { text: "time (s), first 600 proposals" } }, yaxis: { title: { text: "intensity" } } },
                    };
                } })),
        React.createElement(ui_1.Panel, { span: 12, title: "Cluster sizes vs the Borel distribution" },
            out && !branching ? React.createElement("div", { className: "hmd-plot" },
                React.createElement("p", { className: "hmd-note" }, "Switch to branching simulation to see cluster sizes.")) : (React.createElement(plot_1.Plot, { deps: [out], fig: () => {
                    if (!out)
                        return null;
                    const t = (0, charts_1.theme)(), maxK = 12, counts = new Array(maxK + 1).fill(0);
                    sizes.forEach((s) => { if (s <= maxK)
                        counts[s]++; });
                    const ks = Array.from({ length: maxK }, (_, i) => i + 1);
                    return {
                        traces: [
                            { x: ks, y: ks.map((k) => counts[k] / Math.max(sizes.length, 1)), type: "bar", name: "simulated", marker: { color: t.acc, opacity: 0.7 } },
                            { x: ks, y: ks.map((k) => E.borelPmf(k, out.P.alpha)), mode: "markers+lines", name: "Borel(alpha)", line: { color: t.series[1] } },
                        ],
                        layout: { xaxis: { title: { text: "cluster size" }, dtick: 1 }, yaxis: { title: { text: "share of clusters" } } },
                    };
                } })),
            React.createElement("p", { className: "hmd-note" },
                "With Poisson(alpha) offspring, cluster sizes follow P(S = k) = e^",
                "{-alpha k}",
                " (alpha k)^",
                "{k-1}",
                " / k!, mean 1/(1 - alpha), whatever the kernel shape."))));
}
}
};
var X = {"react": function(){ return window.React; }, "react-dom": function(){ return window.ReactDOM; },
         "react-dom/client": function(){ return window.ReactDOM; }};
var C = {};
function res(from, req) {
  if (X[req]) return req;
  var base = from.split('/'); base.pop();
  req.split('/').forEach(function(s){ if (s === '..') base.pop(); else if (s !== '.') base.push(s); });
  var id = base.join('/');
  if (M[id]) return id;
  if (M[id + '/index']) return id + '/index';
  throw new Error('module not found: ' + req + ' from ' + from);
}
function load(id) {
  if (X[id]) return X[id]();
  if (C[id]) return C[id].exports;
  var m = {exports: {}}; C[id] = m;
  M[id](function(r){ return load(res(id, r)); }, m, m.exports);
  return m.exports;
}

function need(present, file) {
  if (present) return Promise.resolve();
  return new Promise(function(ok, fail) {
    var s = document.createElement("script");
    s.src = new URL("../vendor/" + file + "?v=18.3.1", __HMD_URL).href;
    s.onload = function(){ ok(); };
    s.onerror = function(){ fail(new Error("could not load " + file)); };
    document.head.appendChild(s);
  });
}
var has18 = function(o){ return !!(o && /^18\./.test(String(o.version || ""))); };
need(has18(window.React), "react.production.min.js")
  .then(function(){ return need(has18(window.ReactDOM), "react-dom.production.min.js"); })
  .then(function(){ load("src/main"); }, function(e){
    var host = document.getElementById("hmd-app");
    if (host) { host.textContent = "Could not load the terminal (" + e.message + ")."; }
  });

})();
