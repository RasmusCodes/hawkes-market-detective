// @ts-check
/** Hawkes Market Detective research terminal: bootstrap, tabs, data loading, theme following. */
import { h } from "./ui.js?v=111529ed64";
import * as L from "./tabs_lab.js?v=111529ed64";
import * as R from "./tabs_data.js?v=111529ed64";
import * as V from "./tabs_live.js?v=111529ed64";

const DATA = new URL("../data/", import.meta.url);
const VERSION = "111529ed64";
const TABS = [
  { id: "overview", label: "Overview", needs: ["overview"], render: L.overview },
  { id: "simulate", label: "Simulator", needs: [], render: L.simulator },
  { id: "estimate", label: "Estimation", needs: [], render: L.estimation },
  { id: "market", label: "Market data", needs: ["itch"], render: R.market },
  { id: "network", label: "Contagion network", needs: ["networks"], render: R.networkTab },
  { id: "research", label: "Research results", needs: ["overview", "itch", "itch_days", "daily", "edgar"], render: R.research },
  { id: "alerts", label: "Alerts & trading", needs: ["itch", "daily"], render: R.alerts },
  { id: "live", label: "Live", needs: ["live"], render: V.live },
  { id: "math", label: "Math", needs: [], render: L.math },
  { id: "downloads", label: "Downloads", needs: ["overview"], render: R.downloads },
];
const keyOf = (i) => (i === 9 ? "0" : String(i + 1));       // keys 1-9, then 0 for the tenth tab

/** @type {Record<string, any>} */
const D = {};
const cache = {};
function load(name) {
  if (!cache[name]) cache[name] = fetch(new URL(`${name}.json?v=${VERSION}`, DATA)).then((r) => {
    if (!r.ok) throw new Error(`${name}.json: HTTP ${r.status}`);
    return r.json();
  }).then((j) => { D[name] = j; return j; });
  return cache[name];
}

export function mount(host) {
  if (!host) return;
  host.classList.add("hmd");
  const body = h("div.hmd-body", { role: "tabpanel" });
  const tabs = h("div.hmd-tabs", { role: "tablist", "aria-label": "Terminal sections" });
  const btns = TABS.map((t, i) => {
    const b = h("button.hmd-tab", { type: "button", role: "tab", "aria-selected": "false", id: `hmd-tab-${t.id}`, "aria-controls": "hmd-panel" },
      h("kbd", keyOf(i)), t.label);
    b.addEventListener("click", () => show(t.id, true));
    return b;
  });
  tabs.append(...btns);
  body.id = "hmd-panel";
  const top = h("div.hmd-top",
    h("div.hmd-brand", "HMD ", h("span", "▸"), " HAWKES MARKET DETECTIVE"),
    h("div.hmd-status",
      h("span.hmd-chip", h("span.hmd-dot"), "engine ", h("b", "hmd-engine-1.0.0")),
      h("span.hmd-chip", "intraday ", h("b", "ITCH, 7 days 2019-20")),
      h("span.hmd-chip", "daily ", h("b", "CRSP 1990-2024 + 2025-26")),
      h("span.hmd-chip", "events ", h("b", "SEC EDGAR 2004-2026")),
      h("span.hmd-chip", "live ", h("b", "Coinbase + Kraken"))));
  const foot = h("div.hmd-foot",
    h("span", "Pre-registered (9cc3682; seven-day addendum a11ac55). Synthetic, historical and live results are labelled; nothing here is a claim of a tradable edge."),
    h("span", h("a", { href: "https://github.com/RasmusCodes/hawkes-market-detective", target: "_blank", rel: "noopener" }, "source"), " · MIT"));
  host.replaceChildren(top, tabs, body, foot);
  let current = null;

  async function show(id, focus = false) {
    const tab = TABS.find((t) => t.id === id) || TABS[0];
    current = tab.id;
    btns.forEach((b, i) => b.setAttribute("aria-selected", String(TABS[i].id === tab.id)));
    body.setAttribute("aria-labelledby", `hmd-tab-${tab.id}`);
    body.replaceChildren(h("div.hmd-loading", "loading…"));
    try {
      await Promise.all(tab.needs.map(load));
      if (current !== tab.id) return;
      body.replaceChildren();
      tab.render(body, D);
    } catch (e) {
      body.replaceChildren(h("div.hmd-err", `Could not load this section: ${e.message || e}`));
    }
    try { history.replaceState(null, "", `#${tab.id}`); } catch (e) { /* embedded */ }
    if (focus) btns[TABS.indexOf(tab)].focus();
  }

  host.addEventListener("keydown", (ev) => {
    const tgt = /** @type {HTMLElement} */ (ev.target);
    if (["INPUT", "SELECT", "TEXTAREA"].includes(tgt.tagName)) return;
    const n = TABS.findIndex((_, i) => keyOf(i) === ev.key);
    if (n >= 0 && !ev.ctrlKey && !ev.metaKey && !ev.altKey) { show(TABS[n].id, true); ev.preventDefault(); }
    if (tgt.getAttribute("role") === "tab" && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) {
      const i = TABS.findIndex((t) => t.id === current);
      const j = (i + (ev.key === "ArrowRight" ? 1 : TABS.length - 1)) % TABS.length;
      show(TABS[j].id, true); ev.preventDefault();
    }
  });
  // re-render when the host page switches light/dark
  const rerender = () => current && show(current);
  new MutationObserver(rerender).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  window.matchMedia?.("(prefers-color-scheme: dark)").addEventListener?.("change", rerender);
  const start = (location.hash || "").slice(1);
  show(TABS.some((t) => t.id === start) ? start : "overview");
}

mount(document.getElementById("hmd-app"));
