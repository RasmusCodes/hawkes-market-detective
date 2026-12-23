/* Alerts & trading: an intensity alert on the Simulator's path, then the pre-registered alert and trading checks. */
import * as React from "react";
import { useMemo, useState } from "react";
import { type Obj, theme } from "../charts";
import { Plot } from "../components/plot";
import { Kpi, Panel, Slider, Table } from "../components/ui";
import { type Data, type Json, type SimPath, state } from "../data";
import * as E from "../engine";
import { fmt, pct } from "../format";

/** The Simulator's latest exponential-kernel path, or one simulated from its settings (not stored). */
function demoPath(): SimPath {
  const S = state.sim;
  if (S && S.params.family === "exponential") return S;
  const p = state.params;
  return { ...E.simulateBranching(p.mu, E.expKernel(p.alpha, p.beta), p.T, p.seed, 60), params: { ...p, family: "exponential" } };
}

const mean = (v: number[]): number => v.reduce((a, b) => a + b, 0) / Math.max(v.length, 1);

export function Alerts({ D }: { D: Data }) {
  const I = D.itch, Dl_ = D.daily;
  const [k, setK] = useState(2.5);
  const S = useMemo(demoPath, []);
  const pooled: Json[] = Dl_.alerts;
  const pr = (w: string, r: string): Json => pooled.find((x) => x.window === w && x.rule === r) || {};

  // the demo: alert while lambda / stationary mean > k, and what happens in the next few seconds
  const demo = useMemo(() => {
    const P = S.params, x = S.times;
    const grid = E.linspace(0, P.T, 1200);
    const lam = E.intensityExp(x, grid, P.mu, P.alpha, P.beta);
    const mbar = P.mu / (1 - P.alpha);
    const flag = lam.map((v) => v / mbar > k);
    const hzn = 2 / P.beta + 2;
    const next = grid.map((g) => { let n = 0; for (const v of x) if (v > g && v <= g + hzn) n++; return n; });
    const on = next.filter((_, i) => flag[i]), off = next.filter((_, i) => !flag[i]);
    return { P, x, grid, lam, mbar, flag, hzn, on, off };
  }, [S, k]);

  return (
    <div className="hmd-grid">
      <Panel span={12} title="Event-intensity alerts">
        <p>An alert fires when the intensity, computed only from past events, is unusually high. Below: try it on the Simulator's path, then see how the pre-registered alert rules did on real data.</p>
        <div className="hmd-controls"><Slider label="alert when lambda / stationary mean >" min={1.2} max={6} step={0.1} value={k} onInput={setK} digits={1} /></div>
        <Plot tall deps={[demo]} fig={() => {
          const t = theme(), { P, x, grid, lam, mbar, flag } = demo;
          const shapes: Obj[] = [];
          let s0: number | null = null;
          flag.forEach((f, i) => {
            if (f && s0 === null) s0 = grid[i];
            if ((!f || i === flag.length - 1) && s0 !== null) { shapes.push({ type: "rect", x0: s0, x1: grid[i], y0: 0, y1: 1, yref: "paper", fillcolor: t.warn, opacity: 0.15, line: { width: 0 } }); s0 = null; }
          });
          return {
            traces: [
              { x: grid, y: lam, mode: "lines", name: "lambda(t)", line: { color: t.acc, width: 1.2 } },
              { x: [0, P.T], y: [k * mbar, k * mbar], mode: "lines", name: "alert threshold", line: { color: t.warn, dash: "dash" } },
              { x, y: x.map(() => 0), mode: "markers", name: "events", marker: { symbol: "line-ns-open", size: 9, color: t.ink } },
            ],
            layout: { shapes, xaxis: { title: { text: "time (s), Simulator path" } }, yaxis: { title: { text: "intensity" } } },
          };
        }} />
        <div className="hmd-kpis">
          <Kpi v={pct(mean(demo.flag.map(Number)), 1)} l="time on alert" />
          <Kpi v={fmt(mean(demo.on), 2)} l={`events in next ${fmt(demo.hzn, 1)} s, alert on`} />
          <Kpi v={fmt(mean(demo.off), 2)} l="same, alert off" />
          <Kpi v={demo.off.length && demo.on.length ? fmt(mean(demo.on) / mean(demo.off), 2) + "x" : "–"} l="lift" />
        </div>
      </Panel>
      <Panel span={6} title="Daily burst alerts, out of sample">
        <Table rows={[
          { w: "2013-2024", rule: "Hawkes", p: pr("test", "hawkes").precision, r: pr("test", "hawkes").recall },
          { w: "2013-2024", rule: "EWMA-t (same alert rate)", p: pr("test", "ewma_t").precision, r: pr("test", "ewma_t").recall },
          { w: "2025-2026", rule: "Hawkes", p: pr("fresh", "hawkes").precision, r: pr("fresh", "hawkes").recall },
          { w: "2025-2026", rule: "EWMA-t (same alert rate)", p: pr("fresh", "ewma_t").precision, r: pr("fresh", "ewma_t").recall },
        ]} columns={[{ key: "w", label: "window" }, { key: "rule", label: "rule" }, { key: "p", label: "precision", num: true, fmt: (v) => pct(v, 1) }, { key: "r", label: "recall", num: true, fmt: (v) => pct(v, 1) }]} />
        <p className="hmd-note">Burst base rate: 0.8% of days in 2013-2024, 4.0% in 2025-26. The Hawkes alert is not significantly more precise than a volatility alert (z = 0.60 and 0.92).</p>
      </Panel>
      <Panel span={6} title="Intraday: activity after a 3x-intensity alert">
        <Plot deps={[]} fig={() => {
          const t = theme(), a: Json[] = [...I.alerts].sort((x: Json, y: Json) => x.lift - y.lift);
          return {
            traces: [{ y: a.map((r) => r.symbol), x: a.map((r) => r.lift), type: "bar", orientation: "h", marker: { color: a.map((r) => (r.lift > 1 ? t.acc : t.bad)) }, name: "lift" }],
            layout: { xaxis: { title: { text: "next-5-minute activity, alert vs no alert" } }, showlegend: false, margin: { l: 60 } },
          };
        }} />
        <p className="hmd-note">Trade rate over the next 5 minutes when the morning-fitted intensity is 3x its training mean, relative to other moments.</p>
      </Panel>
      <Panel span={6} title="Direction of the next mid-price move (13:00-16:00)">
        <Plot deps={[]} fig={() => {
          const t = theme(), d: Json[] = I.direction;
          return {
            traces: [
              { x: d.map((r) => r.symbol), y: d.map((r) => r.hit_rate_model), type: "bar", name: "Hawkes", marker: { color: t.acc } },
              { x: d.map((r) => r.symbol), y: d.map((r) => r.hit_rate_reverse_last), type: "bar", name: "reverse last move", marker: { color: t.series[1] } },
              { x: [d[0].symbol, d[d.length - 1].symbol], y: [0.5, 0.5], mode: "lines", name: "chance", line: { color: t.muted, dash: "dash" } },
            ],
            layout: { barmode: "group", yaxis: { title: { text: "hit rate" }, range: [0.3, 0.7] }, xaxis: { tickangle: -45 } },
          };
        }} />
        <p className="hmd-note">Up/down Hawkes model (exact next-event probability) vs the rule 'reverse the last move'. Median 50% vs 52%.</p>
      </Panel>
      <Panel span={6} title="Taker strategy P&L per trade, after the spread and fees">
        <Plot deps={[]} fig={() => {
          const t = theme(), tr: Json[] = I.direction.filter((r: Json) => r.n_trades > 0);
          return {
            traces: [
              { x: tr.map((r) => r.symbol), y: tr.map((r) => 100 * r.gross_per_trade_usd), type: "bar", name: "gross", marker: { color: t.muted } },
              { x: tr.map((r) => r.symbol), y: tr.map((r) => 100 * r.net_per_trade_usd), type: "bar", name: "net of costs", marker: { color: t.bad } },
            ],
            layout: { barmode: "group", yaxis: { title: { text: "cents per share per trade" } }, xaxis: { tickangle: -45 } },
          };
        }} />
        <p className="hmd-note">Gross P&amp;L is about zero; paying the half-spread twice plus $0.003/share each way makes every symbol lose. No tradable edge.</p>
      </Panel>
    </div>
  );
}
