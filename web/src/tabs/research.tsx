/* Research results: the seven-day addendum, the five questions in charts, and every experiment record. */
import * as React from "react";
import { useState } from "react";
import { theme } from "../charts";
import { Plot } from "../components/plot";
import { Badge, Dl, Kpi, Panel, Select, Table } from "../components/ui";
import { type Data, type Json, dataUrl } from "../data";
import { dayLabel, fmt, pct } from "../format";
import { protocol } from "../protocol";

const sum = (rows: Json[], k: string): number => rows.reduce((a, r) => a + (r[k] || 0), 0);

/** Panels for the pre-registered seven-day addendum (a11ac55). */
function SevenDays({ M }: { M: Json }) {
  const newT: Json[] = M.m1_trades_by_day.filter((r: Json) => r.new_day), newM: Json[] = M.m1_mid_by_day.filter((r: Json) => r.new_day);
  const m5new: Json[] = M.m5_by_day.filter((r: Json) => String(r.day) !== "20191230");
  const m7new: Json[] = M.m7_by_transfer.filter((r: Json) => String(r.day) !== "20191230");     // judged: evaluation on a new day
  const byDay: Record<string, Json> = Object.fromEntries(M.days.map((d: string) => [d, { day: dayLabel(d), original: d === "20191230" ? "original" : "new" }]));
  const merge: [Json[], string[]][] = [[M.m3_by_day, ["median_spearman_hawkes", "median_spearman_ewma"]], [M.x1_by_day, ["n", "n_const_higher"]],
    [M.x2_by_day, ["median_hit_rate", "median_net_cents"]], [M.x3_by_day, ["median_lift", "share_lift_above_1"]]];
  for (const [rows, keys] of merge) for (const r of rows) for (const k of keys) if (byDay[String(r.day)]) byDay[String(r.day)][k] = r[k];
  const V = M.verdicts;
  return (
    <>
      <Panel span={12} title="Seven trading days: pre-registered addendum (a11ac55)">
        <p className="hmd-lead">The one-day intraday results were re-tested on six more Nasdaq days from 2019-2020, and on the BX venue on all seven. The decision rules were fixed and pushed before any new day was analysed.</p>
        <div className="hmd-kpis">
          <Kpi v={`${sum(newT, "n_supported")}/${sum(newT, "n_series")}`} l="M1 trade series: Hawkes beats Poisson (new days)" />
          <Kpi v={`${sum(newM, "n_supported")}/${sum(newM, "n_series")}`} l="M1 mid-price series" />
          <Kpi v={`${sum(m5new, "n_positive")}/${sum(m5new, "n_symbols")}`} l="M5 Nasdaq excitation helps on BX" />
          <Kpi v={`${sum(m7new, "n_positive")}/${sum(m7new, "n")}`} l="M7 fitted on one day, helps on the next" />
          <Kpi v={`${M.m4_links.filter((r: Json) => r.directional_across_days).length}/${M.m4_links.length}`} l="M4 directed links directional on ≥5 of 6 days" />
        </div>
        <Plot deps={[]} fig={() => {
          const t = theme(), x = M.m1_trades_by_day.map((r: Json) => dayLabel(r.day));
          return {
            traces: [
              { x, y: M.m1_trades_by_day.map((r: Json) => r.median_branching_H1), type: "bar", name: "trades: median branching", marker: { color: t.acc },
                hovertext: M.m1_trades_by_day.map((r: Json) => `${r.n_supported}/${r.n_series} supported, median lag ${fmt(r.median_mean_lag_ms, 2)} ms`), hoverinfo: "x+y+text" },
              { x, y: M.m1_mid_by_day.map((r: Json) => r.median_branching_H1), type: "bar", name: "mid-price changes", marker: { color: t.series[1] },
                hovertext: M.m1_mid_by_day.map((r: Json) => `${r.n_supported}/${r.n_series} supported`), hoverinfo: "x+y+text" },
            ],
            layout: { barmode: "group", yaxis: { title: { text: "median branching ratio" }, rangemode: "tozero" }, xaxis: { type: "category" },
              annotations: [{ x: "2019-12-30", y: 0, yref: "paper", yanchor: "top", text: "original day", showarrow: false, font: { size: 10, color: t.muted }, yshift: -26 }] },
          };
        }} />
        <p className="hmd-note">{V["HMD-M1-ITCH-TRADES"]} Median mean lag 0.31 to 0.54 ms by day: the clustering lives below a millisecond on every day.</p>
      </Panel>
      <Panel span={6} title="M2 · branching ratio across days, by symbol">
        <Plot tall deps={[]} fig={() => {
          const t = theme(), syms: string[] = M.m2_by_symbol.map((r: Json) => r.symbol);
          return {
            traces: M.days.map((d: string, i: number) => ({
              x: syms, y: syms.map((s) => (M.m2_by_day_symbol.find((r: Json) => r.symbol === s && String(r.day) === d) || {}).branching),
              mode: "markers", type: "scatter", name: dayLabel(d), marker: { size: 7, color: d === "20191230" ? t.ink : t.series[i % t.series.length], symbol: d === "20191230" ? "diamond" : "circle", opacity: 0.85 },
            })),
            layout: { yaxis: { title: { text: "branching ratio (one day)" }, rangemode: "tozero" }, xaxis: { tickangle: -45, type: "category" } },
          };
        }} />
        <p className="hmd-note">{V["HMD-M2-ITCH-DAYS"]} So the size of the excitation moves from day to day (exact equality is rejected), but it is present on every day.</p>
      </Panel>
      <Panel span={6} title="M4 · lead-lag links across days">
        <Table rows={M.m4_links} sortKey="median_asym_z" dir={-1} columns={[
          { key: "link", label: "link (source→target)" },
          { key: "n_new_days_directional", label: "directional (of 6)", num: true },
          { key: "n_new_days_beats_placebo", label: "beats placebo (of 6)", num: true },
          { key: "median_asym_z", label: "median asym. z", num: true, fmt: (v) => fmt(v, 1) },
          { key: "median_alpha", label: "median α", num: true, fmt: (v) => fmt(v, 4) },
          { key: "directional_across_days", label: "verdict", render: (r) => (r.directional_across_days ? <Badge kind="yes">directional</Badge> : <Badge kind="no">not</Badge>) }]} />
        <p className="hmd-note">{V["HMD-M4-ITCH-DAYS"]} Every link also beats its placebo on every day, so 'beats placebo' alone does not separate cause from common reaction: the asymmetry between the two directions does.</p>
      </Panel>
      <Panel span={6} title="M6 · placebo with 1,000 shifts (2019-12-30)">
        <Table rows={M.m6_links} sortKey="placebo_observed" dir={-1} columns={[
          { key: "link", label: "link" }, { key: "placebo_observed", label: "observed", num: true, fmt: (v) => fmt(v, 4) },
          { key: "placebo_null_q95", label: "placebo 95%", num: true, fmt: (v) => fmt(v, 4) },
          { key: "placebo_null_max", label: "placebo max", num: true, fmt: (v) => fmt(v, 4) },
          { key: "placebo_p", label: "p", num: true, fmt: (v) => fmt(v, 4) },
          { key: "directional", label: "directional", render: (r) => (r.directional ? <Badge kind="yes">yes</Badge> : "–") }]} />
        <p className="hmd-note">{V["HMD-M6-PLACEBO"]} With 20 shifts the smallest possible p-value was 1/21 = 0.048; with 1,000 it is 1/1001 ≈ 0.001.</p>
      </Panel>
      <Panel span={6} title="M5 · M7 · other venue, other days">
        <Plot deps={[]} fig={() => {
          const t = theme();
          return {
            traces: [
              { x: M.m5_by_day.map((r: Json) => dayLabel(r.day)), y: M.m5_by_day.map((r: Json) => r.pooled_nw_t), type: "bar", name: "M5: Nasdaq → BX, pooled t", marker: { color: t.acc } },
              { x: m7new.map((r) => dayLabel(r.day)), y: m7new.map((r) => r.n_positive / r.n), type: "scatter", mode: "lines+markers", name: "M7: share improved, fit from the previous sample day (right)", yaxis: "y2", line: { color: t.series[1] } },
            ],
            layout: { xaxis: { type: "category" }, yaxis: { title: { text: "pooled Newey-West t" }, rangemode: "tozero" },
              yaxis2: { title: { text: "share of symbols" }, overlaying: "y", side: "right", range: [0, 1.05], tickformat: ".0%" } },
          };
        }} />
        <p className="hmd-note">{V["HMD-M5-ITCH-BX-DAYS"]} {V["HMD-M7-ITCH-TRANSFER"]}</p>
      </Panel>
      <Panel span={12} title="M3 · X1-X3 · forecasting and trading checks, by day">
        <Table rows={Object.values(byDay)} sortKey="day" dir={1} columns={[
          { key: "day", label: "day" }, { key: "original", label: "" },
          { key: "median_spearman_hawkes", label: "M3 rank corr. Hawkes", num: true, fmt: (v) => fmt(v, 2) },
          { key: "median_spearman_ewma", label: "M3 rank corr. EWMA", num: true, fmt: (v) => fmt(v, 2) },
          { key: "n_const_higher", label: "X1 const. baseline higher", num: true, render: (r) => `${r.n_const_higher}/${r.n}` },
          { key: "median_hit_rate", label: "X2 direction hit rate", num: true, fmt: (v) => pct(v, 1) },
          { key: "median_net_cents", label: "X2 net ¢/share/trade", num: true, fmt: (v) => fmt(v, 2), cls: (r) => (r.median_net_cents < 0 ? "bad" : "good") },
          { key: "median_lift", label: "X3 alert lift", num: true, fmt: (v) => fmt(v, 2) },
          { key: "share_lift_above_1", label: "X3 share lift > 1", num: true, fmt: (v) => pct(v, 0) }]} />
        <p className="hmd-note">{V["HMD-M3-ITCH-DAYS"]} {V["HMD-X2-DIRECTION-DAYS"]} {V["HMD-X3-ALERTS-DAYS"]} {V["HMD-X1-BASELINE-DAYS"]}</p>
      </Panel>
    </>
  );
}

export function Research({ D }: { D: Data }) {
  const O = D.overview, I = D.itch, Dl_ = D.daily, Ed = D.edgar;
  const [q, setQ] = useState("all");
  const qs: [string, string][] = ["all", ...new Set<string>(O.experiments.map((e: Json) => e.question))].map((x) => [x, x === "all" ? "all" : x]);
  const rows: Json[] = O.experiments.filter((e: Json) => q === "all" || e.question === q).map((e: Json) => ({ ...e, protocol: protocol(e) }));
  return (
    <div className="hmd-grid">
      {D.itch_days ? <SevenDays M={D.itch_days} /> : null}
      <Panel span={12} title="Q1 intraday, 2019-12-30: out-of-sample gain of Hawkes over Poisson (13:00-16:00)">
        <Plot tall deps={[]} fig={() => {
          const t = theme();
          const tr: Json[] = [...I.trades].sort((a: Json, b: Json) => a.H1_vs_P1_gain_per_event - b.H1_vs_P1_gain_per_event);
          const mid: Record<string, Json> = Object.fromEntries(I.mid.map((r: Json) => [r.symbol, r]));
          return {
            traces: [
              { y: tr.map((r) => r.symbol), x: tr.map((r) => r.H1_vs_P1_gain_per_event), type: "bar", orientation: "h", name: "trades", marker: { color: t.acc } },
              { y: tr.map((r) => r.symbol), x: tr.map((r) => mid[r.symbol]?.H1_vs_P1_gain_per_event), type: "bar", orientation: "h", name: "mid-price changes", marker: { color: t.series[1] } },
            ],
            layout: { barmode: "group", xaxis: { title: { text: "nats per event" } }, margin: { l: 60 } },
          };
        }} />
        <p className="hmd-note">Log-likelihood gain per event on the test window, same 30-minute baseline for both models; all 46 series significant after Holm.</p>
      </Panel>
      <Panel span={6} title="Q1 daily: gain over Poisson, 2013-2024 (total nats)">
        <Plot deps={[]} fig={() => {
          const t = theme(), d1: Json[] = Dl_.q1;
          return {
            traces: [{ x: d1.map((r) => r.series), y: d1.map((r) => r.test_H1_vs_P1_gain), type: "bar", name: "2013-2024", marker: { color: d1.map((r) => (r.test_H1_vs_P1_gain > 0 ? t.acc : t.bad)) } }],
            layout: { yaxis: { title: { text: "log-likelihood gain" } }, showlegend: false },
          };
        }} />
        <p className="hmd-note">Large moves scaled by recent volatility barely self-excite: most fitted branching ratios are zero, so the models coincide.</p>
      </Panel>
      <Panel span={6} title="Q3: burst-day log score, 2013-2024">
        <Plot deps={[]} fig={() => {
          const t = theme(), q3: Json[] = Dl_.q3.filter((r: Json) => r.window === "test");
          return {
            traces: [
              { x: q3.map((r) => r.stock), y: q3.map((r) => r.logscore_hawkes), type: "bar", name: "Hawkes", marker: { color: t.acc } },
              { x: q3.map((r) => r.stock), y: q3.map((r) => r.logscore_ewma_t), type: "bar", name: "EWMA-t", marker: { color: t.series[1] } },
              { x: q3.map((r) => r.stock), y: q3.map((r) => r.logscore_base), type: "bar", name: "base rate", marker: { color: t.muted } },
            ],
            layout: { barmode: "group", yaxis: { title: { text: "mean log score per day" } } },
          };
        }} />
        <p className="hmd-note">Higher is better. Hawkes beats the base rate but not a volatility model with fat tails (pooled Diebold-Mariano t = 0.52).</p>
      </Panel>
      <Panel span={6} title="Q5: fresh 2025-2026 data, gain over Poisson (models from 2000-2012)">
        <Plot deps={[]} fig={() => {
          const t = theme(), q5: Json[] = Dl_.q5;
          return {
            traces: [{ x: q5.map((r) => r.series), y: q5.map((r) => r.fresh_gain_H1_vs_P1), type: "bar", marker: { color: q5.map((r) => (r.fresh_gain_H1_vs_P1 > 0 ? t.acc : t.bad)) }, name: "gain" }],
            layout: { yaxis: { title: { text: "log-likelihood gain" } }, showlegend: false },
          };
        }} />
      </Panel>
      <Panel span={6} title="News: earnings-release arrivals per week (semiconductor issuers)">
        <Plot deps={[]} fig={() => {
          if (!Ed.earnings_weekly) return null;
          const t = theme();
          return {
            traces: [{ x: Ed.earnings_weekly.week, y: Ed.earnings_weekly.count, type: "bar", marker: { color: t.acc }, name: "releases" }],
            layout: { xaxis: { range: ["2021-01-01", "2026-12-01"] }, yaxis: { title: { text: "releases per week" } }, showlegend: false, bargap: 0 },
          };
        }} />
        <p className="hmd-note">Self-excitation with a yearly baseline 0.79, with a week-of-quarter calendar 0.03; out of sample the self-exciting model still forecasts arrivals far better: it learns that the season has started.</p>
      </Panel>
      <Panel span={6} title="Credit: bankruptcy 8-Ks per month, all SEC registrants">
        <Plot deps={[]} fig={() => {
          if (!Ed.bankruptcy_monthly) return null;
          const t = theme();
          return {
            traces: [{ x: Ed.bankruptcy_monthly.month, y: Ed.bankruptcy_monthly.count, type: "bar", marker: { color: t.series[1] }, name: "filings" }],
            layout: { yaxis: { title: { text: "Item 1.03 8-Ks per month" } }, showlegend: false, bargap: 0 },
          };
        }} />
        <p className="hmd-note">Every Item 1.03 filing: branching 0.35 (t = 3.6 out of sample). First filing per issuer only: 0.05 (t = 0.75). The clustering is the same company filing again.</p>
      </Panel>
      <Panel span={6} title="Earnings releases and large moves">
        <Plot deps={[]} fig={() => {
          const t = theme(), em: Json[] = Ed.earnings_moves;
          return {
            traces: [{ x: em.map((r) => r.stock), y: em.map((r) => r.enrichment), type: "bar", marker: { color: t.acc }, name: "enrichment" }],
            layout: { yaxis: { title: { text: "times more often than chance" } }, showlegend: false },
          };
        }} />
        <p className="hmd-note">Share of large-move days that fall in the two sessions after a release, relative to the share of all days in such windows.</p>
      </Panel>
      <Panel span={12} title="Experiment comparison">
        <div className="hmd-controls"><Select label="question" options={qs} value={q} onChange={setQ} /></div>
        <div>
          <Table key={q} rows={rows} sortKey="experiment_id" dir={1} columns={[
            { key: "experiment_id", label: "experiment" }, { key: "question", label: "Q" },
            { key: "protocol", label: "protocol" }, { key: "result_kind", label: "kind" },
            { key: "oos", label: "OOS", render: (r) => (r.oos ? "yes" : "no") },
            { key: "verdict", label: "verdict", render: (r) => <span style={{ whiteSpace: "normal", display: "block", minWidth: "380px" }}>{r.verdict}</span> },
            { key: "path", label: "data", render: (r) => <Dl href={dataUrl(`results/${r.path}`)}>json</Dl> }]} />
        </div>
      </Panel>
    </div>
  );
}
