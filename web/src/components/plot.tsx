/* A Plotly chart as a React component, KaTeX formulas, and the theme revision that makes both follow light/dark. */
import * as React from "react";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { isNarrow, plot, tex, type Obj } from "../charts";

/** Bumped whenever the host page switches light/dark: charts redraw with the new colours. */
export const ThemeRev = createContext(0);

/** What a chart draws: Plotly traces and layout overrides (see charts.plot), or null for nothing yet. */
export interface Fig { traces: Obj[]; layout?: Obj }

/**
 * A chart drawn by fig() whenever one of deps changes, the theme changes, or the chart crosses the narrow width
 * (where legend entries and axis titles are wrapped). Draws are serialised; the chart is purged on unmount.
 */
export function Plot({ fig, deps, tall }: { fig: () => Fig | null; deps: readonly unknown[]; tall?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const rev = useContext(ThemeRev);
  const [narrowRev, setNarrowRev] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const figRef = useRef(fig);
  figRef.current = fig;
  const s = useRef({ busy: false, again: false, alive: true, narrow: false });

  async function draw(): Promise<void> {
    const st = s.current;
    if (st.busy) { st.again = true; return; }
    st.busy = true;
    try {
      do {
        st.again = false;
        const el = ref.current;
        if (!el || !st.alive) break;
        const f = figRef.current();
        if (!f) continue;
        st.narrow = isNarrow(el);
        await plot(el, f.traces, f.layout || {});
      } while (st.again && st.alive);
      setErr(null);
    } catch (e) {
      console.error(e);
      if (st.alive) setErr(String((e as Error).message || e));
    } finally {
      st.busy = false;
    }
  }

  useEffect(() => { void draw(); }, [...deps, rev, narrowRev]);

  useEffect(() => {
    const el = ref.current;
    const st = s.current;
    st.alive = true;
    let ro: ResizeObserver | null = null;
    if (el && typeof ResizeObserver !== "undefined") {
      ro = new ResizeObserver(() => { if (isNarrow(el) !== st.narrow) setNarrowRev((n) => n + 1); });
      ro.observe(el);
    }
    return () => {
      st.alive = false;
      if (ro) ro.disconnect();
      if (el && window.Plotly) window.Plotly.purge(el);
    };
  }, []);

  return (
    <>
      <div ref={ref} className={tall ? "hmd-plot tall" : "hmd-plot"} />
      {err ? <div className="hmd-err">Chart not drawn: {err}</div> : null}
    </>
  );
}

/** A display formula (KaTeX from the CDN; the raw TeX in monospace if KaTeX cannot load). */
export function Tex({ src, display = true }: { src: string; display?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => { if (ref.current) void tex(ref.current, src, display); }, [src, display]);
  return <div className="hmd-math" ref={ref} />;
}
