/* Market data: Nasdaq ITCH, 30 December 2019 (fitted values and aggregates only). */
import * as React from "react";
import { useState } from "react";
import { type Obj, alpha, theme } from "../charts";
import { Plot } from "../components/plot";
import { Kpi, Panel, Select, Table } from "../components/ui";
import { type Data, type Json, type Quantiles, type SimSnapshot, hasSim } from "../data";
import * as E from "../engine";
import { fmt, hhmm, int } from "../format";

export function Market({ D }: { D: Data }) {
  const I = D.itch;
  const syms = Object.keys(I.snapshots || {});
  const [sym, setSym] = useState(syms[0] || "NVDA");
  const s = (I.snapshots || {})[sym];
  const row: Json = I.trades.find((r: Json) => r.symbol === sym) || {};
  return (
    <div className="hmd-grid">
      <Panel span={12} title="Nasdaq ITCH, 30 December 2019 (the pre-registered day)">
        <p>Trades (executions merged per aggressive order) and Nasdaq best-bid/offer midpoint changes for 23 symbols. Models were fitted 09:30-13:00 and scored 13:00-16:00. The six days added under the addendum are summarised on the Research results tab. Shown here: aggregates and fitted values only; the exchange's event-level data are not redistributed.</p>
        <div className="hmd-controls"><Select label="symbol" options={syms.map((x) => [x, x])} value={sym} onChange={setSym} /></div>
        <div className="hmd-kpis">
          <Kpi v={fmt(row.H1_branching, 3)} l="branching ratio (exp kernel)" />
          <Kpi v={`${fmt(1000 * row.H1_mean_lag_s, 2)} ms`} l="mean excitation lag" />
          <Kpi v={fmt(row.HM_branching, 3)} l="branching (multi-scale)" />
          <Kpi v={fmt(row.H1_vs_P1_gain_per_event, 2)} l="OOS gain per trade (nats)" />
          <Kpi v={int(row.n_train + row.n_test)} l="trades in the session" />
        </div>
      </Panel>
      <Panel span={12} title="Observed vs model: trades per second, 13:00-13:10">
        <Plot deps={[sym]} fig={() => {
          if (!s) return null;
          const t = theme(), x = s.counts.map((_: number, i: number) => i + 0.5);
          return {
            traces: [
              { x, y: s.counts, type: "bar", name: "observed trades", marker: { color: t.muted, opacity: 0.6 } },
              { x, y: s.expected_hawkes, mode: "lines", name: "Hawkes expectation", line: { color: t.acc, width: 1.4 } },
              { x, y: s.expected_poisson, mode: "lines", name: "Poisson expectation", line: { color: t.series[1], width: 1.6, dash: "dot" } },
            ],
            layout: { xaxis: { title: { text: "seconds after 13:00:00 ET" } }, yaxis: { title: { text: "trades per second" } }, bargap: 0 },
          };
        }} />
        <p className="hmd-note">Bars: trades per second. Lines: expected counts from the Hawkes model fitted in the morning (excitation frozen) and from the same-baseline Poisson model. The Hawkes line jumps after bursts; Poisson is flat within each half-hour.</p>
      </Panel>
      <SimPanel sym={sym} s={s} />
      <Panel span={6} title="Fitted excitation kernels (09:30-13:00)">
        <Plot deps={[sym]} fig={() => {
          // fitted excitation kernels phi(t) = branching x density, on a log time axis (parameters only)
          const t = theme();
          const lags = E.linspace(-5, 2, 200).map((v) => Math.pow(10, v));
          const kExp = lags.map((u) => row.H1_branching * (1 / row.H1_mean_lag_s) * Math.exp(-u / row.H1_mean_lag_s));
          const w: number[] | undefined = (I.multi_scale_weights || {})[sym];
          const MB = [1000, 1000 / 30, 1, 1 / 30];
          const traces: Obj[] = [{ x: lags, y: kExp, mode: "lines", name: `exponential (n = ${fmt(row.H1_branching, 2)})`, line: { color: t.acc } }];
          if (w) traces.push({ x: lags, y: lags.map((u) => w.reduce((acc, wk, i) => acc + wk * MB[i] * Math.exp(-MB[i] * u), 0)), mode: "lines", name: `multi-scale (n = ${fmt(w.reduce((a, b) => a + b, 0), 2)})`, line: { color: t.series[1] } });
          if (row.HP_theta != null && row.HP_c != null) traces.push({ x: lags, y: lags.map((u) => row.HP_branching * row.HP_theta * Math.pow(row.HP_c, row.HP_theta) * Math.pow(u + row.HP_c, -1 - row.HP_theta)), mode: "lines", name: `power law (theta = ${fmt(row.HP_theta, 2)})`, line: { color: t.series[2], dash: "dash" } });
          return {
            traces,
            layout: { xaxis: { type: "log", title: { text: "lag after a trade (s)" }, exponentformat: "power" },
              yaxis: { type: "log", title: { text: "excitation phi(t), trades/s" }, range: [-3, 5] } },
          };
        }} />
        <p className="hmd-note">What one trade does to the intensity of the next, by lag. The single exponential forgets within a millisecond; the multi-scale and power-law kernels keep some memory for seconds, which is why they fit better out of sample.</p>
      </Panel>
      <Panel span={6} title="Intraday activity (trades per 30 minutes)">
        <Plot deps={[sym]} fig={() => {
          const t = theme();
          const prof = I.intraday_profile.counts[sym];
          const bins = I.intraday_profile.bin_edges_s.slice(0, -1).map(hhmm);
          return {
            traces: [{ x: bins, y: prof, type: "bar", name: sym, marker: { color: t.acc } }],
            layout: { xaxis: { title: { text: "half-hour starting" } }, yaxis: { title: { text: "trades" } }, showlegend: false },
          };
        }} />
        <p className="hmd-note">The U-shape is why every model gets a 30-minute baseline: a constant baseline would let the kernel absorb it.</p>
      </Panel>
      <Panel span={12} title="Branching ratio of trade arrivals by symbol (09:30-13:00)">
        <Plot tall deps={[]} fig={() => {
          const t = theme();
          const rows: Json[] = [...I.trades].sort((a: Json, b: Json) => a.H1_branching - b.H1_branching);
          const pl = rows.filter((r) => r.HP_branching != null);
          return {
            traces: [
              { y: rows.map((r) => r.symbol), x: rows.map((r) => r.H1_branching), type: "bar", orientation: "h", name: "exponential kernel", marker: { color: t.acc } },
              { y: rows.map((r) => r.symbol), x: rows.map((r) => r.HM_branching), mode: "markers", name: "multi-scale (1 ms to 30 s)", marker: { color: t.series[1], size: 8 } },
              { y: pl.map((r) => r.symbol), x: pl.map((r) => r.HP_branching), mode: "markers", name: "power law", marker: { color: t.series[2], size: 8, symbol: "diamond" } },
            ],
            layout: { xaxis: { title: { text: "branching ratio n (share of trades triggered by earlier trades)" }, range: [0, 1] }, yaxis: { automargin: true }, margin: { l: 60 } },
          };
        }} />
      </Panel>
      <Panel span={6} title="Stability: branching ratio in each half-hour (Q2)">
        <Plot deps={[sym]} fig={() => {
          const t = theme();
          const win: Json[] = I.stability_windows;
          const tr: Obj[] = [];
          for (const sy of [...new Set(win.map((w) => w.symbol as string))]) {
            const w = win.filter((r) => r.symbol === sy);
            tr.push({ x: w.map((r) => hhmm(r.start_s)), y: w.map((r) => r.branching), mode: "lines", name: sy, showlegend: sy === sym,
              line: { color: sy === sym ? t.acc : t.rule, width: sy === sym ? 2.5 : 1 }, hovertemplate: `${sy} %{x}: %{y:.3f}<extra></extra>` });
          }
          tr.sort((a, b) => (a.name === sym ? 1 : 0) - (b.name === sym ? 1 : 0));
          return { traces: tr, layout: { xaxis: { title: { text: "half-hour starting" } }, yaxis: { title: { text: "branching ratio" }, rangemode: "tozero" } } };
        }} />
      </Panel>
      <Panel span={6} title="Other venue: Nasdaq vs BX branching ratio (Q5)">
        <Plot deps={[]} fig={() => {
          const t = theme(), bx: Json[] = I.bx;
          return {
            traces: [
              { x: bx.map((r) => r.nq_branching), y: bx.map((r) => r.bx_branching), text: bx.map((r) => r.symbol), mode: "markers+text", textposition: "top center", textfont: { size: 9, color: t.muted },
                error_y: { type: "data", symmetric: false, array: bx.map((r) => r.bx_branching_hi - r.bx_branching), arrayminus: bx.map((r) => r.bx_branching - r.bx_branching_lo), color: t.rule }, marker: { color: t.acc, size: 7 }, name: "symbol" },
              { x: [0, 0.7], y: [0, 0.7], mode: "lines", name: "equal", line: { color: t.muted, dash: "dash" } },
            ],
            layout: { xaxis: { title: { text: "Nasdaq (morning)" } }, yaxis: { title: { text: "BX (full day, 95% interval)" } }, showlegend: false },
          };
        }} />
      </Panel>
      <Panel span={12} title="All symbols: out-of-sample comparison (13:00-16:00)">
        <Table rows={I.trades} sortKey="n_train" columns={[
          { key: "symbol", label: "symbol" }, { key: "n_train", label: "trades (train)", num: true, fmt: int },
          { key: "H1_branching", label: "branching (exp)", num: true, fmt: (v) => fmt(v, 3) },
          { key: "H1_mean_lag_s", label: "mean lag (ms)", num: true, fmt: (v) => fmt(1000 * v, 2) },
          { key: "HM_branching", label: "branching (multi-scale)", num: true, fmt: (v) => fmt(v, 3) },
          { key: "H1_vs_P1_gain_per_event", label: "OOS gain / event (nats)", num: true, fmt: (v) => fmt(v, 2) },
          { key: "H1_vs_P1_t", label: "t", num: true, fmt: (v) => fmt(v, 1) },
          { key: "P1_ks_test", label: "KS Poisson", num: true, fmt: (v) => fmt(v, 3) },
          { key: "H1_ks_test", label: "KS Hawkes", num: true, fmt: (v) => fmt(v, 3) },
          { key: "HP_theta", label: "power-law theta", num: true, fmt: (v) => fmt(v, 2) }]} />
        <p className="hmd-note">OOS gain: test-window log-likelihood of the exponential Hawkes model minus the same-baseline Poisson model, per trade; t: Newey-West t over 36 five-minute blocks. KS: distance of time-rescaled gaps from Exp(1) (0 = perfect).</p>
      </Panel>
    </div>
  );
}

// ------------------------------------------------------------------------------------------------ simulated vs observed
const ROWS = ["y", "y2", "y3"] as const;

/** Observed trade counts next to paths simulated from the fitted Hawkes model and the same-baseline Poisson model. */
function SimPanel({ sym, s }: { sym: string; s: Json }) {
  const sim: SimSnapshot | null = s && hasSim(s.sim) ? s.sim : null;
  if (!sim) {
    return (
      <Panel span={12} title="Simulated vs observed events">
        <p className="hmd-note">Not available yet: this export has no simulated paths for {sym}.</p>
      </Panel>
    );
  }
  const paths = int(sim.paths);
  return (
    <Panel span={12} title="Simulated vs observed events">
      <h4>Trades per second, 13:00-13:10: observed and one simulated path from each model</h4>
      <Plot tall deps={[sym]} fig={() => {
        const t = theme();
        const rows = [
          { y: s.counts as number[], name: `observed (${sym})`, color: t.ink },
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
      }} />
      <p className="hmd-note">Same ten minutes, same y-axis. A Poisson path is too even; a path of the fitted Hawkes model has bursts, though for most symbols fewer large ones than the market had.</p>
      <div className="hmd-grid">
        <div className="hmd-s6">
          <h4>Seconds with k trades (log scale)</h4>
          <Plot deps={[sym]} fig={() => {
            const t = theme(), h = sim.count_hist, last = h.k.length - 1;
            const x = h.k.map((k, i) => (i === last ? `${k}+` : String(k)));
            const pos = (v: number): number | null => (v > 0 ? v : null);       // a share of 0 has no place on a log axis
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
          }} />
          <p className="hmd-note">Share of one-second bins with k trades (the last bin is k or more); model shares are averaged over {paths} simulated paths each.</p>
        </div>
        <div className="hmd-s6">
          <h4>Fano factor by bin width, 13:00-16:00 (log-log)</h4>
          <Plot deps={[sym]} fig={() => {
            const t = theme(), F = sim.fano, x = F.width_s;
            const model = (q: Quantiles, color: string, name: string, dash: string, rank: number): Obj[] => [
              { x, y: q.q05, mode: "lines", line: { width: 0, color }, hoverinfo: "skip", showlegend: false, legendgroup: name },
              { x, y: q.q95, mode: "lines", line: { width: 0, color }, fill: "tonexty", fillcolor: alpha(color, 0.2), hoverinfo: "skip", showlegend: false, legendgroup: name },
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
                yaxis: { type: "log", nticks: 4, exponentformat: "power", title: { text: "variance / mean of counts" } } },   // nticks: no crowded 2-9 labels
            };
          }} />
          <p className="hmd-note">The Fano factor is 1 for a constant-rate Poisson process. It grows with the bin width when events cluster, and over minutes also because the rate changes through the afternoon, which is why the Poisson model's curve rises too. The single-exponential Hawkes model closes part of the gap to the observed value at one second and little of it at five minutes: its excitation fades within milliseconds, and the slower excitation that the multi-scale and power-law kernels add is missing. Lines and bands: median and 5-95% range over {paths} simulated paths per model.</p>
        </div>
      </div>
    </Panel>
  );
}
