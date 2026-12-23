/* The terminal shell: top bar, tabs (hash routes, keys 1-9 and 0), lazy data loading and theme following. */
import * as React from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import { onThemeChange } from "./charts";
import { ThemeRev } from "./components/plot";
import { type Data, type DataName, load } from "./data";
import { Alerts } from "./tabs/alerts";
import { Contagion } from "./tabs/contagion";
import { Downloads } from "./tabs/downloads";
import { Estimation } from "./tabs/estimation";
import { Live } from "./tabs/live";
import { Market } from "./tabs/market";
import { MathTab } from "./tabs/math";
import { Overview, REPO } from "./tabs/overview";
import { Research } from "./tabs/research";
import { Simulator } from "./tabs/simulator";

interface TabDef { id: string; label: string; needs: DataName[]; C: React.ComponentType<{ D: Data }> }

const TABS: TabDef[] = [
  { id: "overview", label: "Overview", needs: ["overview"], C: Overview },
  { id: "simulate", label: "Simulator", needs: [], C: Simulator },
  { id: "estimate", label: "Estimation", needs: [], C: Estimation },
  { id: "market", label: "Market data", needs: ["itch"], C: Market },
  { id: "network", label: "Contagion network", needs: ["networks"], C: Contagion },
  { id: "research", label: "Research results", needs: ["overview", "itch", "itch_days", "daily", "edgar"], C: Research },
  { id: "alerts", label: "Alerts & trading", needs: ["itch", "daily"], C: Alerts },
  { id: "live", label: "Live", needs: ["live"], C: Live },
  { id: "math", label: "Math", needs: [], C: MathTab },
  { id: "downloads", label: "Downloads", needs: ["overview"], C: Downloads },
];
const keyOf = (i: number): string => (i === 9 ? "0" : String(i + 1));       // keys 1-9, then 0 for the tenth tab

/** What the body shows: a tab (remounted on every visit, as n changes), its loading state or its loading error. */
interface View { id: string; n: number; status: "loading" | "ready" | "error"; err?: string }

export function App({ host }: { host: HTMLElement }) {
  const [view, setView] = useState<View>({ id: "", n: 0, status: "loading" });
  const [rev, setRev] = useState(0);
  const data = useRef<Data>({});
  const seq = useRef(0);
  const current = useRef("");
  const btns = useRef<(HTMLButtonElement | null)[]>([]);

  const show = useCallback(async (id: string, focus = false): Promise<void> => {
    const tab = TABS.find((t) => t.id === id) || TABS[0];
    current.current = tab.id;
    const n = ++seq.current;
    setView({ id: tab.id, n, status: "loading" });
    try {
      const got = await Promise.all(tab.needs.map(load));
      tab.needs.forEach((k, i) => { data.current[k] = got[i]; });
      if (seq.current !== n) return;
      setView({ id: tab.id, n, status: "ready" });
    } catch (e) {
      if (seq.current !== n) return;
      setView({ id: tab.id, n, status: "error", err: String((e as Error).message || e) });
    }
    try { history.replaceState(null, "", `#${tab.id}`); } catch (e) { /* embedded */ }
    if (focus) btns.current[TABS.indexOf(tab)]?.focus();
  }, []);

  useEffect(() => {
    const start = (location.hash || "").slice(1);
    void show(TABS.some((t) => t.id === start) ? start : "overview");
  }, [show]);

  // keys 1-9 and 0 switch tabs; arrow keys move between tabs when a tab has the focus
  useEffect(() => {
    const onKey = (ev: KeyboardEvent): void => {
      const tgt = ev.target as HTMLElement;
      if (["INPUT", "SELECT", "TEXTAREA"].includes(tgt.tagName)) return;
      const n = TABS.findIndex((_, i) => keyOf(i) === ev.key);
      if (n >= 0 && !ev.ctrlKey && !ev.metaKey && !ev.altKey) { void show(TABS[n].id, true); ev.preventDefault(); }
      if (tgt.getAttribute && tgt.getAttribute("role") === "tab" && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) {
        const i = TABS.findIndex((t) => t.id === current.current);
        const j = (i + (ev.key === "ArrowRight" ? 1 : TABS.length - 1)) % TABS.length;
        void show(TABS[j].id, true); ev.preventDefault();
      }
    };
    host.addEventListener("keydown", onKey);
    return () => host.removeEventListener("keydown", onKey);
  }, [host, show]);

  // redraw the charts when the host page switches light/dark
  useEffect(() => onThemeChange(() => setRev((r) => r + 1)), []);

  const tab = TABS.find((t) => t.id === view.id);
  return (
    <ThemeRev.Provider value={rev}>
      <div className="hmd-top">
        <div className="hmd-brand">HMD <span>▸</span> HAWKES MARKET DETECTIVE</div>
        <div className="hmd-status">
          <span className="hmd-chip"><span className="hmd-dot" />engine <b>hmd-engine-1.0.0</b></span>
          <span className="hmd-chip">intraday <b>ITCH, 7 days 2019-20</b></span>
          <span className="hmd-chip">daily <b>CRSP 1990-2024 + 2025-26</b></span>
          <span className="hmd-chip">events <b>SEC EDGAR 2004-2026</b></span>
          <span className="hmd-chip">live <b>Coinbase + Kraken</b></span>
        </div>
      </div>
      <div className="hmd-tabs" role="tablist" aria-label="Terminal sections">
        {TABS.map((t, i) => (
          <button key={t.id} ref={(b) => { btns.current[i] = b; }} className="hmd-tab" type="button" role="tab" aria-selected={t.id === view.id}
            id={`hmd-tab-${t.id}`} aria-controls="hmd-panel" onClick={() => void show(t.id, true)}>
            <kbd>{keyOf(i)}</kbd>{t.label}
          </button>
        ))}
      </div>
      <div className="hmd-body" role="tabpanel" id="hmd-panel" aria-labelledby={tab ? `hmd-tab-${tab.id}` : undefined}>
        {!tab || view.status === "loading" ? <div className="hmd-loading">loading…</div>
          : view.status === "error" ? <div className="hmd-err">Could not load this section: {view.err}</div>
            : <tab.C key={view.n} D={data.current} />}
      </div>
      <div className="hmd-foot">
        <span>Pre-registered (9cc3682; seven-day addendum a11ac55). Synthetic, historical and live results are labelled; nothing here is a claim of a tradable edge.</span>
        <span><a href={REPO} target="_blank" rel="noopener">source</a> · MIT</span>
      </div>
    </ThemeRev.Provider>
  );
}
