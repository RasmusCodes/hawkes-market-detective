/* Overview: the five questions, headline numbers and the data. */
import * as React from "react";
import { Badge, type BadgeKind, Ext, Kpi, Panel, Table } from "../components/ui";
import type { Data, Json } from "../data";
import { fmt, pct } from "../format";

export const GH = "https://github.com/RasmusCodes/hawkes-market-detective/blob/main/";
export const REPO = "https://github.com/RasmusCodes/hawkes-market-detective";

/** A metric of an experiment in overview.json (undefined when missing). */
export const metric = (O: Json, id: string, key: string): any => O.experiments.find((e: Json) => e.experiment_id === id)?.metrics?.[key];

export function Overview({ D }: { D: Data }) {
  const O = D.overview;
  const m = (id: string, k: string): any => metric(O, id, k);
  const qs: { id: string; q: string; kind: BadgeKind; a: string }[] = [
    { id: "Q1", q: "Does a Hawkes model beat a Poisson baseline?", kind: "mixed",
      a: `Intraday, everywhere: ${m("HMD-Q1-ITCH-TRADES", "n_supported_H1_vs_P1")}/23 trade and ${m("HMD-Q1-ITCH-MID", "n_supported_H1_vs_P1")}/23 mid-price series out of sample on 2019-12-30, and ${m("HMD-M1-ITCH-TRADES", "n_symbol_days_supported_new")}/${m("HMD-M1-ITCH-TRADES", "n_symbol_days_new")} trade and ${m("HMD-M1-ITCH-MID", "n_symbol_days_supported_new")}/${m("HMD-M1-ITCH-MID", "n_symbol_days_new")} mid-price symbol-days on six more days (addendum M1). Daily large moves scaled by recent volatility: ${m("HMD-Q1-DAILY", "n_supported_H1_vs_P1")}/14.` },
    { id: "Q2", q: "How stable are the excitation parameters?", kind: "mixed",
      a: `They drift (equal parameters across half-hours rejected for ${m("HMD-Q2-ITCH", "n_equality_rejected_1pct")}/23 symbols, across the six new days for ${m("HMD-M2-ITCH-DAYS", "n_equality_rejected_1pct_new")}/23) but the clustering persists: branching ratio above 0.1 in every window for ${m("HMD-Q2-ITCH", "n_min_branching_above_0p1")}/23, and on every new day for ${m("HMD-M2-ITCH-DAYS", "n_symbols_branching_above_0p1_every_new_day")}/23.` },
    { id: "Q3", q: "Can intensity predict volatility bursts?", kind: "no",
      a: `Not beyond a volatility model: daily Hawkes vs EWMA log-score t = ${fmt(m("HMD-Q3-DAILY", "test_t_hawkes_vs_ewma"))}; next-minute activity: EWMA rank correlation ${fmt(m("HMD-Q3-ITCH", "median_spearman_ewma"))} vs Hawkes ${fmt(m("HMD-Q3-ITCH", "median_spearman_hawkes"))}.` },
    { id: "Q4", q: "Directional or merely correlated?", kind: "mixed",
      a: `Daily: correlated (same-day co-occurrence ${fmt(m("HMD-Q4-DAILY", "median_cooccurrence_ratio"), 1)}x chance, ${m("HMD-Q4-DAILY", "n_significant_holm")}/182 lagged links). Milliseconds: ETFs lead stocks. SMH → NVDA, QQQ → NVDA, QQQ → SPY and NVDA → AMD are directional on at least 5 of the 6 new days (${m("HMD-M4-ITCH-DAYS", "n_links_directional_across_days")}/10 links), checked against a 1,000-shift placebo.` },
    { id: "Q5", q: "Does clustering survive out of sample?", kind: "mixed",
      a: `On another venue and on other days, yes: Nasdaq-fitted excitation improves BX for ${pct(m("HMD-Q5-ITCH-BX", "share_positive_gain"))} of symbols (t = ${fmt(m("HMD-Q5-ITCH-BX", "pooled_nw_t"), 1)}), and a fit from one sample day improves the next for ${pct(m("HMD-M7-ITCH-TRANSFER", "share_positive_gain"))} of ${m("HMD-M7-ITCH-TRANSFER", "n_symbol_transfers")} symbol-transfers (M7). In fresh 2025-26 daily data, no (${pct(m("HMD-Q5-DAILY", "share_positive_fresh_gain"))}, t = ${fmt(m("HMD-Q5-DAILY", "pooled_fresh_t"))}).` },
    { id: "L1", q: "Does it hold on live data? (exploratory)", kind: "mixed",
      a: `On a two-hour live session of public crypto trade feeds (${fmt(m("HMD-L1-LIVE-CRYPTO", "events") / 1000, 0)}k trades), the continuously refitted model beat Poisson in every five-minute block on all three streams. Its alerts were not followed by busier minutes (lift 1.00-1.03). See the Live tab.` },
  ];
  const words: Record<BadgeKind, string> = { yes: "supported", no: "not supported", mixed: "depends on scale", info: "" };
  const short = ["intraday yes · daily no", "drift, but persists", "not supported", "daily: correlated · ms: ETFs lead", "other venue & days yes · fresh daily no", "fit yes · alerts no"];
  return (
    <div className="hmd-grid">
      <Panel span={12}>
        <p className="hmd-lead">Do financial events trigger more events? This terminal estimates Hawkes processes, point processes in which every event raises the chance of the next, on Nasdaq trade and quote data from seven trading days, 35 years of daily semiconductor moves, SEC filings and live crypto trade feeds, and tests five pre-registered questions out of sample. Everything on the Simulator, Estimation and Math tabs is computed live in your browser by a TypeScript port of the Python engine.</p>
        <div className="hmd-kpis">
          <Kpi v={`${m("HMD-Q1-ITCH-TRADES", "n_supported_H1_vs_P1")}/23`} l="trade series where Hawkes beats Poisson out of sample" />
          <Kpi v={fmt(m("HMD-Q1-ITCH-TRADES", "median_branching_H1"))} l="median branching ratio of trades" />
          <Kpi v={`${fmt(1000 * m("HMD-Q1-ITCH-TRADES", "median_mean_lag_s_H1"), 2)} ms`} l="median mean excitation lag" />
          <Kpi v={`${fmt(m("HMD-Q4-DAILY", "median_cooccurrence_ratio"), 1)}x`} l="same-day co-moves vs chance (daily)" />
          <Kpi v={`${m("HMD-Q4-DAILY", "n_significant_holm")}/182`} l="lagged daily links after Holm" />
          <Kpi v="none" l="tradable edge after costs" />
        </div>
      </Panel>
      {qs.map((q, i) => (
        <div key={q.id} className="hmd-panel hmd-s12">
          <div className={"hmd-q " + q.kind}>
            <div><span className="id">{q.id + "  "}</span><b>{q.q}</b>{"  "}<Badge kind={q.kind}>{short[i] || words[q.kind]}</Badge></div>
            <p style={{ margin: "4px 0 0" }}>{q.a}</p>
          </div>
        </div>
      ))}
      <Panel span={7} title="Data and what leaves the machine">
        <Table rows={O.project.datasets} columns={[{ key: "id", label: "dataset" }, { key: "source", label: "source" }, { key: "licence", label: "licence" }, { key: "committed", label: "published" }]} />
      </Panel>
      <Panel span={5} title="Read more">
        <p><Ext href={GH + "docs/RESEARCH_REPORT.md"}>Research report</Ext> – every number with its experiment id.</p>
        <p><Ext href={GH + "docs/PREREGISTRATION.md"}>Pre-registration</Ext> – fixed before any real-data fit (commit 9cc3682).</p>
        <p><Ext href={GH + "docs/tutorial/README.md"}>Tutorial</Ext> – ten chapters of derivations, from Poisson processes to live streaming estimation.</p>
        <p><Ext href={REPO}>Code on GitHub</Ext> – engine, tests (incl. checks against the tick library), research scripts.</p>
        <p className="hmd-note">Keyboard: press 1-9 and 0 to switch tabs.</p>
      </Panel>
    </div>
  );
}
