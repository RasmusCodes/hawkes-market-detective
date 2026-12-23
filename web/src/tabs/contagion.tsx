/* Contagion network: who excites whom, at three scales (milliseconds, days, bankruptcies by sector). */
import * as React from "react";
import { useState } from "react";
import { theme } from "../charts";
import { type LinkKind, Network } from "../components/network";
import { Plot, ThemeRev } from "../components/plot";
import { Badge, Kpi, Panel, Segmented, Slider, Table } from "../components/ui";
import type { Data, Json } from "../data";
import { fmt } from "../format";

type Mode = "itch" | "daily" | "credit";

/** Largest off-diagonal entry and the default threshold (strongest 15% of links shown first; none hidden for credit). */
function scale(N: Json, mode: Mode): { max: number; thr: number } {
  const M: number[][] = N[mode].matrix.values;
  let max = 0;
  const offd: number[] = [];
  M.forEach((r, i) => r.forEach((v, j) => { if (i !== j) { max = Math.max(max, v); offd.push(v); } }));
  offd.sort((a, b) => a - b);
  const thr = mode !== "credit" ? offd[Math.floor(0.85 * (offd.length - 1))] || 0 : 0;
  return { max, thr };
}

export function Contagion({ D }: { D: Data }) {
  const N = D.networks;
  const [mode, setMode] = useState<Mode>("itch");
  const [thr, setThr] = useState(() => scale(N, "itch").thr);
  React.useContext(ThemeRev);                  // the legend swatches follow the theme
  const t = theme();
  const net = N[mode];
  const names: string[] = net.matrix.names, M: number[][] = net.matrix.values;
  const { max } = scale(N, mode);
  let highlight: ((d: number, e: number) => LinkKind) | null = null;
  if (mode === "itch") {
    const dir = new Set<string>(), mut = new Set<string>();
    N.itch.pairs.forEach((p: Json) => {
      const a = names.indexOf(p.a), b = names.indexOf(p.b);
      if (p.asym_p < 0.05) { if (p.alpha_a_from_b > p.alpha_b_from_a) dir.add(`${a},${b}`); else dir.add(`${b},${a}`); }
      else { mut.add(`${a},${b}`); mut.add(`${b},${a}`); }
    });
    highlight = (d, e) => (dir.has(`${d},${e}`) ? "dir" : mut.has(`${d},${e}`) ? "mutual" : null);
  }
  const heat = (z: (number | null)[][], x: string[], color: string, hover: string, scaleOn: boolean) => ({
    traces: [{ z, x, y: x, type: "heatmap", colorscale: [[0, t.bg], [1, color]], hovertemplate: hover, hoverongaps: false, ...(scaleOn ? { showscale: true } : {}) }],
    layout: { xaxis: { tickangle: -45, ...(scaleOn ? { side: "bottom" } : {}), tickmode: "array", tickvals: x }, yaxis: { autorange: "reversed", tickmode: "array", tickvals: x },
      margin: { l: 70, b: 70 }, showlegend: false },
  });

  return (
    <>
      <div className="hmd-grid">
        <Panel span={12} title="Who excites whom?">
          <p>Arrows point from source to target; width shows the estimated branching ratio (expected number of target events triggered by one source event). Green: directional (significant, placebo-robust and asymmetric); amber: mutual (significant both ways, symmetric).</p>
          <Segmented<Mode> options={[["itch", "Milliseconds: trades (ITCH)"], ["daily", "Days: large moves (CRSP)"], ["credit", "Bankruptcies by sector"]]} value={mode}
            onChange={(v) => { setMode(v); setThr(scale(N, v).thr); }} />
        </Panel>
      </div>
      <div className="hmd-grid">
        <Panel span={6} title="Network">
          <div className="hmd-controls"><Slider label="hide links below" min={0} max={+(max * 0.9).toFixed(4)} step={max / 100} value={thr} onInput={setThr} digits={3} /></div>
          <div><Network names={names} matrix={M} threshold={thr} highlight={highlight} /></div>
          <div className="hmd-legend">
            <span><span className="hmd-swatch" style={{ background: t.acc }} />directional</span>
            <span><span className="hmd-swatch" style={{ background: t.warn }} />mutual</span>
            <span><span className="hmd-swatch" style={{ background: t.muted }} />estimated link</span>
          </div>
        </Panel>
        <Panel span={6} title={mode === "daily" ? "Lagged cross-excitation (row = target, column = source)" : "Cross-excitation (row = target, column = source)"}>
          <Plot tall deps={[mode]} fig={() => heat(M.map((r, i) => r.map((v, j) => (i === j ? null : v))), names, t.acc, "%{x} → %{y}: %{z:.4f}<extra></extra>", true)} />
          <p className="hmd-note">Diagonal (self-excitation) left blank so the cross links are visible; hover a node in the network for its own value.</p>
        </Panel>
        {mode === "itch" ? (
          <Panel span={12} title="Pre-specified pairs: significance, placebo and asymmetry">
            <div className="hmd-kpis">
              <Kpi v={`${N.itch.metrics.n_significant_holm}/${N.itch.metrics.n_pairs_tested}`} l="ETF-stock links significant (Holm)" />
              <Kpi v={fmt(N.itch.metrics.spectral_radius, 2)} l="spectral radius of G" />
              <Kpi v={`${fmt(N.itch.metrics.median_target_mean_lag_ms, 2)} ms`} l="median mean lag" />
            </div>
            <Table rows={N.itch.pairs} columns={[
              { key: "a", label: "a" }, { key: "b", label: "b" },
              { key: "alpha_a_from_b", label: "a excited by b", num: true, fmt: (v) => fmt(v, 4) }, { key: "alpha_b_from_a", label: "b excited by a", num: true, fmt: (v) => fmt(v, 4) },
              { key: "asym_z", label: "asymmetry z", num: true, fmt: (v) => fmt(v, 1) },
              { key: "placebo_q95_a_from_b", label: "placebo 95% (a<-b)", num: true, fmt: (v) => fmt(v, 4) },
              { key: "verdict", label: "reading", render: (r) => (r.asym_p < 0.05 ? <Badge kind="yes">{r.alpha_a_from_b > r.alpha_b_from_a ? `${r.b} leads ${r.a}` : `${r.a} leads ${r.b}`}</Badge> : <Badge kind="mixed">mutual</Badge>) }]} />
            <p className="hmd-note">With tens of thousands of trades per stock, even tiny links are significant; the placebo (20 circular shifts of the source) and the asymmetry test decide what counts as directional. Effects are small: one SMH trade triggers about 0.02 NVDA trades.</p>
          </Panel>
        ) : mode === "daily" ? (
          <>
            <Panel span={6} title="Same-day co-occurrence vs chance">
              <Plot tall deps={[mode]} fig={() => heat(N.daily.cooccurrence.values, N.daily.cooccurrence.names, t.series[1], "%{x} & %{y}: %{z:.1f}x<extra></extra>", false)} />
              <p className="hmd-note">Observed days with large moves in both series divided by the number expected if, given the past, they were independent.</p>
            </Panel>
            <Panel span={6} title="Directional or merely correlated?">
              <div className="hmd-kpis">
                <Kpi v={`${fmt(N.daily.metrics.median_cooccurrence_ratio, 1)}x`} l="median same-day co-occurrence" />
                <Kpi v={`${N.daily.metrics.n_significant_holm}/${N.daily.metrics.n_pairs}`} l="lagged links significant (Holm)" />
                <Kpi v={`${N.daily.metrics.n_nvda_links_beating_placebo}/13`} l="NVDA links beating the placebo" />
                <Kpi v={fmt(N.daily.metrics.oos_test_t_network_vs_own, 2)} l="t: cross links out of sample" />
              </div>
              <p>The semiconductor complex moves together on the same day, but yesterday's large move in one stock does not raise the chance of one in another. Cross links even hurt out of sample (they fit noise).</p>
              <Table rows={N.daily.lr.slice().sort((a: Json, b: Json) => a.p_value - b.p_value).slice(0, 8)} columns={[
                { key: "source", label: "source" }, { key: "target", label: "target" }, { key: "alpha", label: "alpha", num: true, fmt: (v) => fmt(v, 3) },
                { key: "p_value", label: "p", num: true, fmt: (v) => fmt(v, 4) }, { key: "p_holm", label: "Holm p", num: true, fmt: (v) => fmt(v, 3) }]} />
            </Panel>
          </>
        ) : (
          <Panel span={12} title="Bankruptcy filings: cross-sector excitation">
            <p>First Item 1.03 8-K of each issuer within a year, six SIC sectors, 2004-2026, discrete-time model with yearly baselines. None of the 30 cross-sector links is significant after Holm: bankruptcies rise and fall with the credit cycle, not by spreading from sector to sector.</p>
            <Table rows={N.credit.lr} sortKey="alpha" columns={[{ key: "source", label: "source" }, { key: "target", label: "target" }, { key: "alpha", label: "alpha", num: true, fmt: (v) => fmt(v, 3) },
              { key: "p_value", label: "p", num: true, fmt: (v) => fmt(v, 3) }, { key: "p_holm", label: "Holm p", num: true, fmt: (v) => fmt(v, 3) }]} />
          </Panel>
        )}
      </div>
    </>
  );
}
