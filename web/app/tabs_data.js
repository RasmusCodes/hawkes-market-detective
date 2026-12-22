// @ts-check
/** Market data, Network, Research, Alerts & trading and Downloads tabs (derived results of the Python studies). */
import * as E from "./engine.js?v=35cc1ba566";
import { network, plot, plotDiv, theme } from "./charts.js?v=35cc1ba566";
import { badge, dataUrl, fmt, h, int, kpi, panel, pct, segmented, select, slider, table } from "./ui.js?v=35cc1ba566";

const hhmm = (s) => { const m = 570 + s / 60; return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(Math.floor(m % 60)).padStart(2, "0")}`; };

// ------------------------------------------------------------------------------------------------ market data
export function market(root, D) {
  const I = D.itch;
  const syms = Object.keys(I.snapshots || {});
  let sym = syms[0] || "NVDA";
  const pCounts = plotDiv(), pInt = plotDiv(), pProf = plotDiv(), pStab = plotDiv(), pCross = plotDiv("tall"), pBX = plotDiv();
  const kp = h("div.hmd-kpis");
  const sel = select("symbol", syms.map((s) => [s, s]), sym, (v) => { sym = v; drawSymbol(); });
  root.append(h("div.hmd-grid",
    panel(12, "Nasdaq ITCH, 30 December 2019 (the pre-registered day)",
      h("p", "Trades (executions merged per aggressive order) and Nasdaq best-bid/offer midpoint changes for 23 symbols. Models were fitted 09:30-13:00 and scored 13:00-16:00. The six days added under the addendum are summarised on the Research results tab. Shown here: aggregates and fitted values only; the exchange's event-level data are not redistributed."),
      h("div.hmd-controls", sel), kp),
    panel(12, "Observed vs model: trades per second, 13:00-13:10", pCounts,
      h("p.hmd-note", "Bars: trades per second. Lines: expected counts from the Hawkes model fitted in the morning (excitation frozen) and from the same-baseline Poisson model. The Hawkes line jumps after bursts; Poisson is flat within each half-hour.")),
    panel(6, "Fitted excitation kernels (09:30-13:00)", pInt, h("p.hmd-note", "What one trade does to the intensity of the next, by lag. The single exponential forgets within a millisecond; the multi-scale and power-law kernels keep some memory for seconds, which is why they fit better out of sample.")),
    panel(6, "Intraday activity (trades per 30 minutes)", pProf, h("p.hmd-note", "The U-shape is why every model gets a 30-minute baseline: a constant baseline would let the kernel absorb it.")),
    panel(12, "Branching ratio of trade arrivals by symbol (09:30-13:00)", pCross),
    panel(6, "Stability: branching ratio in each half-hour (Q2)", pStab),
    panel(6, "Other venue: Nasdaq vs BX branching ratio (Q5)", pBX),
    panel(12, "All symbols: out-of-sample comparison (13:00-16:00)", table(I.trades, [
      { key: "symbol", label: "symbol" }, { key: "n_train", label: "trades (train)", num: true, fmt: int },
      { key: "H1_branching", label: "branching (exp)", num: true, fmt: (v) => fmt(v, 3) },
      { key: "H1_mean_lag_s", label: "mean lag (ms)", num: true, fmt: (v) => fmt(1000 * v, 2) },
      { key: "HM_branching", label: "branching (multi-scale)", num: true, fmt: (v) => fmt(v, 3) },
      { key: "H1_vs_P1_gain_per_event", label: "OOS gain / event (nats)", num: true, fmt: (v) => fmt(v, 2) },
      { key: "H1_vs_P1_t", label: "t", num: true, fmt: (v) => fmt(v, 1) },
      { key: "P1_ks_test", label: "KS Poisson", num: true, fmt: (v) => fmt(v, 3) },
      { key: "H1_ks_test", label: "KS Hawkes", num: true, fmt: (v) => fmt(v, 3) },
      { key: "HP_theta", label: "power-law theta", num: true, fmt: (v) => fmt(v, 2) }], { sortKey: "n_train" }),
      h("p.hmd-note", "OOS gain: test-window log-likelihood of the exponential Hawkes model minus the same-baseline Poisson model, per trade; t: Newey-West t over 36 five-minute blocks. KS: distance of time-rescaled gaps from Exp(1) (0 = perfect)."))));

  async function drawSymbol() {
    const t = theme(root.closest(".hmd"));
    const s = I.snapshots[sym];
    const row = I.trades.find((r) => r.symbol === sym) || {};
    kp.replaceChildren(kpi(fmt(row.H1_branching, 3), "branching ratio (exp kernel)"), kpi(`${fmt(1000 * row.H1_mean_lag_s, 2)} ms`, "mean excitation lag"),
      kpi(fmt(row.HM_branching, 3), "branching (multi-scale)"), kpi(fmt(row.H1_vs_P1_gain_per_event, 2), "OOS gain per trade (nats)"),
      kpi(int(row.n_train + row.n_test), "trades in the session"));
    const x = s.counts.map((_, i) => i + 0.5);
    await plot(pCounts, [
      { x, y: s.counts, type: "bar", name: "observed trades", marker: { color: t.muted, opacity: 0.6 } },
      { x, y: s.expected_hawkes, mode: "lines", name: "Hawkes expectation", line: { color: t.acc, width: 1.4 } },
      { x, y: s.expected_poisson, mode: "lines", name: "Poisson expectation", line: { color: t.series[1], width: 1.6, dash: "dot" } },
    ], { xaxis: { title: { text: "seconds after 13:00:00 ET" } }, yaxis: { title: { text: "trades per second" } }, bargap: 0 });
    // fitted excitation kernels phi(t) = branching x density, on a log time axis (parameters only)
    const lags = E.linspace(-5, 2, 200).map((v) => Math.pow(10, v));
    const kExp = lags.map((u) => row.H1_branching * (1 / row.H1_mean_lag_s) * Math.exp(-u / row.H1_mean_lag_s));
    const w = (I.multi_scale_weights || {})[sym];
    const MB = [1000, 1000 / 30, 1, 1 / 30];
    const traces = [{ x: lags, y: kExp, mode: "lines", name: `exponential (n = ${fmt(row.H1_branching, 2)})`, line: { color: t.acc } }];
    if (w) traces.push({ x: lags, y: lags.map((u) => w.reduce((acc, wk, i) => acc + wk * MB[i] * Math.exp(-MB[i] * u), 0)), mode: "lines", name: `multi-scale (n = ${fmt(w.reduce((a, b) => a + b, 0), 2)})`, line: { color: t.series[1] } });
    if (row.HP_theta != null && row.HP_c != null) traces.push({ x: lags, y: lags.map((u) => row.HP_branching * row.HP_theta * Math.pow(row.HP_c, row.HP_theta) * Math.pow(u + row.HP_c, -1 - row.HP_theta)), mode: "lines", name: `power law (theta = ${fmt(row.HP_theta, 2)})`, line: { color: t.series[2], dash: "dash" } });
    await plot(pInt, traces, { xaxis: { type: "log", title: { text: "lag after a trade (s)" }, exponentformat: "power" },
      yaxis: { type: "log", title: { text: "excitation phi(t), trades/s" }, range: [-3, 5] } });
    const prof = I.intraday_profile.counts[sym];
    const bins = I.intraday_profile.bin_edges_s.slice(0, -1).map(hhmm);
    await plot(pProf, [{ x: bins, y: prof, type: "bar", name: sym, marker: { color: t.acc } }],
      { xaxis: { title: { text: "half-hour starting" } }, yaxis: { title: { text: "trades" } }, showlegend: false });
    const win = I.stability_windows;
    const tr = [];
    for (const sy of [...new Set(win.map((w) => w.symbol))]) {
      const w = win.filter((r) => r.symbol === sy);
      tr.push({ x: w.map((r) => hhmm(r.start_s)), y: w.map((r) => r.branching), mode: "lines", name: sy, showlegend: sy === sym,
        line: { color: sy === sym ? t.acc : t.rule, width: sy === sym ? 2.5 : 1 }, hovertemplate: `${sy} %{x}: %{y:.3f}<extra></extra>` });
    }
    tr.sort((a, b) => (a.name === sym ? 1 : 0) - (b.name === sym ? 1 : 0));
    await plot(pStab, tr, { xaxis: { title: { text: "half-hour starting" } }, yaxis: { title: { text: "branching ratio" }, rangemode: "tozero" } });
  }

  async function drawStatic() {
    const t = theme(root.closest(".hmd"));
    const rows = [...I.trades].sort((a, b) => a.H1_branching - b.H1_branching);
    await plot(pCross, [
      { y: rows.map((r) => r.symbol), x: rows.map((r) => r.H1_branching), type: "bar", orientation: "h", name: "exponential kernel", marker: { color: t.acc } },
      { y: rows.map((r) => r.symbol), x: rows.map((r) => r.HM_branching), mode: "markers", name: "multi-scale (1 ms to 30 s)", marker: { color: t.series[1], size: 8 } },
      { y: rows.filter((r) => r.HP_branching != null).map((r) => r.symbol), x: rows.filter((r) => r.HP_branching != null).map((r) => r.HP_branching), mode: "markers", name: "power law", marker: { color: t.series[2], size: 8, symbol: "diamond" } },
    ], { xaxis: { title: { text: "branching ratio n (share of trades triggered by earlier trades)" }, range: [0, 1] }, yaxis: { automargin: true }, margin: { l: 60 } });
    const bx = I.bx;
    await plot(pBX, [
      { x: bx.map((r) => r.nq_branching), y: bx.map((r) => r.bx_branching), text: bx.map((r) => r.symbol), mode: "markers+text", textposition: "top center", textfont: { size: 9, color: t.muted },
        error_y: { type: "data", symmetric: false, array: bx.map((r) => r.bx_branching_hi - r.bx_branching), arrayminus: bx.map((r) => r.bx_branching - r.bx_branching_lo), color: t.rule }, marker: { color: t.acc, size: 7 }, name: "symbol" },
      { x: [0, 0.7], y: [0, 0.7], mode: "lines", name: "equal", line: { color: t.muted, dash: "dash" } },
    ], { xaxis: { title: { text: "Nasdaq (morning)" } }, yaxis: { title: { text: "BX (full day, 95% interval)" } }, showlegend: false });
  }
  drawSymbol(); drawStatic();
}

// ------------------------------------------------------------------------------------------------ network
export function networkTab(root, D) {
  const N = D.networks;
  let mode = "itch", thr = 0;
  const holder = h("div.hmd-grid");
  const seg = segmented([["itch", "Milliseconds: trades (ITCH)"], ["daily", "Days: large moves (CRSP)"], ["credit", "Bankruptcies by sector"]], mode, (v) => { mode = v; thr = 0; draw(); });
  root.append(h("div.hmd-grid", panel(12, "Who excites whom?", h("p", "Arrows point from source to target; width shows the estimated branching ratio (expected number of target events triggered by one source event). Green: directional (significant, placebo-robust and asymmetric); amber: mutual (significant both ways, symmetric)."), seg)), holder);

  function draw() {
    const t = theme(root.closest(".hmd"));
    holder.replaceChildren();
    const net = mode === "itch" ? N.itch : mode === "daily" ? N.daily : N.credit;
    const names = net.matrix.names, M = net.matrix.values;
    let max = 0;
    const offd = [];
    M.forEach((r, i) => r.forEach((v, j) => { if (i !== j) { max = Math.max(max, v); offd.push(v); } }));
    offd.sort((a, b) => a - b);
    if (thr === 0 && mode !== "credit") thr = offd[Math.floor(0.85 * (offd.length - 1))] || 0;   // show the strongest 15% first
    const netBox = h("div");
    let highlight = null;
    if (mode === "itch") {
      const dir = new Set(), mut = new Set();
      N.itch.pairs.forEach((p) => {
        const a = names.indexOf(p.a), b = names.indexOf(p.b);
        if (p.asym_p < 0.05) { if (p.alpha_a_from_b > p.alpha_b_from_a) dir.add(`${a},${b}`); else dir.add(`${b},${a}`); }
        else { mut.add(`${a},${b}`); mut.add(`${b},${a}`); }
      });
      highlight = (d, e) => (dir.has(`${d},${e}`) ? "dir" : mut.has(`${d},${e}`) ? "mutual" : null);
    }
    const drawNet = () => netBox.replaceChildren(network(names, M, { threshold: thr, highlight }, root.closest(".hmd")));
    drawNet();
    const sl = slider("hide links below", 0, +(max * 0.9).toFixed(4), max / 100, thr, (v) => { thr = v; drawNet(); }, 3);
    const heat = plotDiv("tall");
    holder.append(panel(6, "Network", h("div.hmd-controls", sl.el), netBox,
      h("div.hmd-legend", h("span", h("span.hmd-swatch", { style: { background: t.acc } }), "directional"), h("span", h("span.hmd-swatch", { style: { background: t.warn } }), "mutual"), h("span", h("span.hmd-swatch", { style: { background: t.muted } }), "estimated link"))),
      panel(6, mode === "daily" ? "Lagged cross-excitation (row = target, column = source)" : "Cross-excitation (row = target, column = source)", heat,
        h("p.hmd-note", "Diagonal (self-excitation) left blank so the cross links are visible; hover a node in the network for its own value.")));
    const Moff = M.map((r, i) => r.map((v, j) => (i === j ? null : v)));
    plot(heat, [{ z: Moff, x: names, y: names, type: "heatmap", colorscale: [[0, t.bg], [1, t.acc]], hovertemplate: "%{x} → %{y}: %{z:.4f}<extra></extra>", showscale: true, hoverongaps: false }],
      { xaxis: { tickangle: -45, side: "bottom", tickmode: "array", tickvals: names }, yaxis: { autorange: "reversed", tickmode: "array", tickvals: names },
        margin: { l: 70, b: 70 }, showlegend: false });
    if (mode === "itch") {
      const m = N.itch.metrics;
      holder.append(panel(12, "Pre-specified pairs: significance, placebo and asymmetry",
        h("div.hmd-kpis", kpi(`${m.n_significant_holm}/${m.n_pairs_tested}`, "ETF-stock links significant (Holm)"), kpi(fmt(m.spectral_radius, 2), "spectral radius of G"), kpi(`${fmt(m.median_target_mean_lag_ms, 2)} ms`, "median mean lag")),
        table(N.itch.pairs, [
          { key: "a", label: "a" }, { key: "b", label: "b" },
          { key: "alpha_a_from_b", label: "a excited by b", num: true, fmt: (v) => fmt(v, 4) }, { key: "alpha_b_from_a", label: "b excited by a", num: true, fmt: (v) => fmt(v, 4) },
          { key: "asym_z", label: "asymmetry z", num: true, fmt: (v) => fmt(v, 1) },
          { key: "placebo_q95_a_from_b", label: "placebo 95% (a<-b)", num: true, fmt: (v) => fmt(v, 4) },
          { key: "verdict", label: "reading", render: (r) => (r.asym_p < 0.05 ? badge("yes", (r.alpha_a_from_b > r.alpha_b_from_a ? `${r.b} leads ${r.a}` : `${r.a} leads ${r.b}`)) : badge("mixed", "mutual")) }]),
        h("p.hmd-note", "With tens of thousands of trades per stock, even tiny links are significant; the placebo (20 circular shifts of the source) and the asymmetry test decide what counts as directional. Effects are small: one SMH trade triggers about 0.02 NVDA trades.")));
    } else if (mode === "daily") {
      const co = plotDiv("tall");
      const m = N.daily.metrics;
      holder.append(panel(6, "Same-day co-occurrence vs chance", co,
        h("p.hmd-note", "Observed days with large moves in both series divided by the number expected if, given the past, they were independent.")),
        panel(6, "Directional or merely correlated?",
          h("div.hmd-kpis", kpi(`${fmt(m.median_cooccurrence_ratio, 1)}x`, "median same-day co-occurrence"), kpi(`${m.n_significant_holm}/${m.n_pairs}`, "lagged links significant (Holm)"),
            kpi(`${m.n_nvda_links_beating_placebo}/13`, "NVDA links beating the placebo"), kpi(fmt(m.oos_test_t_network_vs_own, 2), "t: cross links out of sample")),
          h("p", "The semiconductor complex moves together on the same day, but yesterday's large move in one stock does not raise the chance of one in another. Cross links even hurt out of sample (they fit noise)."),
          table(N.daily.lr.slice().sort((a, b) => a.p_value - b.p_value).slice(0, 8), [
            { key: "source", label: "source" }, { key: "target", label: "target" }, { key: "alpha", label: "alpha", num: true, fmt: (v) => fmt(v, 3) },
            { key: "p_value", label: "p", num: true, fmt: (v) => fmt(v, 4) }, { key: "p_holm", label: "Holm p", num: true, fmt: (v) => fmt(v, 3) }])));
      const cn = N.daily.cooccurrence.names;
      plot(co, [{ z: N.daily.cooccurrence.values, x: cn, y: cn, type: "heatmap", colorscale: [[0, t.bg], [1, t.series[1]]], hovertemplate: "%{x} & %{y}: %{z:.1f}x<extra></extra>", hoverongaps: false }],
        { xaxis: { tickangle: -45, tickmode: "array", tickvals: cn }, yaxis: { autorange: "reversed", tickmode: "array", tickvals: cn }, margin: { l: 70, b: 70 }, showlegend: false });
    } else {
      holder.append(panel(12, "Bankruptcy filings: cross-sector excitation",
        h("p", "First Item 1.03 8-K of each issuer within a year, six SIC sectors, 2004-2026, discrete-time model with yearly baselines. None of the 30 cross-sector links is significant after Holm: bankruptcies rise and fall with the credit cycle, not by spreading from sector to sector."),
        table(N.credit.lr, [{ key: "source", label: "source" }, { key: "target", label: "target" }, { key: "alpha", label: "alpha", num: true, fmt: (v) => fmt(v, 3) },
          { key: "p_value", label: "p", num: true, fmt: (v) => fmt(v, 3) }, { key: "p_holm", label: "Holm p", num: true, fmt: (v) => fmt(v, 3) }], { sortKey: "alpha" })));
    }
  }
  draw();
}

// ------------------------------------------------------------------------------------------------ seven ITCH days
const dayLabel = (d) => { const s = String(d); return `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}`; };

/** Panels for the pre-registered seven-day addendum (a11ac55); returns [panels, draw]. */
function sevenDays(root, M) {
  if (!M) return [[], async () => {}];
  const pDays = plotDiv(), pM2 = plotDiv("tall"), pM57 = plotDiv();
  const sum = (rows, k) => rows.reduce((a, r) => a + (r[k] || 0), 0);
  const newT = M.m1_trades_by_day.filter((r) => r.new_day), newM = M.m1_mid_by_day.filter((r) => r.new_day);
  const m5new = M.m5_by_day.filter((r) => String(r.day) !== "20191230");
  const m7new = M.m7_by_transfer.filter((r) => String(r.day) !== "20191230");     // judged: evaluation on a new day
  const byDay = Object.fromEntries(M.days.map((d) => [d, { day: dayLabel(d), original: d === "20191230" ? "original" : "new" }]));
  for (const [rows, keys] of [[M.m3_by_day, ["median_spearman_hawkes", "median_spearman_ewma"]], [M.x1_by_day, ["n", "n_const_higher"]],
    [M.x2_by_day, ["median_hit_rate", "median_net_cents"]], [M.x3_by_day, ["median_lift", "share_lift_above_1"]]]) {
    for (const r of rows) for (const k of keys) if (byDay[String(r.day)]) byDay[String(r.day)][k] = r[k];
  }
  const V = M.verdicts;
  const panels = [
    panel(12, "Seven trading days: pre-registered addendum (a11ac55)",
      h("p.hmd-lead", "The one-day intraday results were re-tested on six more Nasdaq days from 2019-2020, and on the BX venue on all seven. The decision rules were fixed and pushed before any new day was analysed."),
      h("div.hmd-kpis",
        kpi(`${sum(newT, "n_supported")}/${sum(newT, "n_series")}`, "M1 trade series: Hawkes beats Poisson (new days)"),
        kpi(`${sum(newM, "n_supported")}/${sum(newM, "n_series")}`, "M1 mid-price series"),
        kpi(`${sum(m5new, "n_positive")}/${sum(m5new, "n_symbols")}`, "M5 Nasdaq excitation helps on BX"),
        kpi(`${sum(m7new, "n_positive")}/${sum(m7new, "n")}`, "M7 fitted on one day, helps on the next"),
        kpi(`${M.m4_links.filter((r) => r.directional_across_days).length}/${M.m4_links.length}`, "M4 directed links directional on ≥5 of 6 days")),
      pDays, h("p.hmd-note", V["HMD-M1-ITCH-TRADES"], " Median mean lag 0.31 to 0.54 ms by day: the clustering lives below a millisecond on every day.")),
    panel(6, "M2 · branching ratio across days, by symbol", pM2, h("p.hmd-note", V["HMD-M2-ITCH-DAYS"],
      " So the size of the excitation moves from day to day (exact equality is rejected), but it is present on every day.")),
    panel(6, "M4 · lead-lag links across days", table(M.m4_links, [
      { key: "link", label: "link (source→target)" },
      { key: "n_new_days_directional", label: "directional (of 6)", num: true },
      { key: "n_new_days_beats_placebo", label: "beats placebo (of 6)", num: true },
      { key: "median_asym_z", label: "median asym. z", num: true, fmt: (v) => fmt(v, 1) },
      { key: "median_alpha", label: "median α", num: true, fmt: (v) => fmt(v, 4) },
      { key: "directional_across_days", label: "verdict", render: (r) => (r.directional_across_days ? badge("yes", "directional") : badge("no", "not")) }],
      { sortKey: "median_asym_z", dir: -1 }),
    h("p.hmd-note", V["HMD-M4-ITCH-DAYS"], " Every link also beats its placebo on every day, so 'beats placebo' alone does not separate cause from common reaction: the asymmetry between the two directions does.")),
    panel(6, "M6 · placebo with 1,000 shifts (2019-12-30)", table(M.m6_links, [
      { key: "link", label: "link" }, { key: "placebo_observed", label: "observed", num: true, fmt: (v) => fmt(v, 4) },
      { key: "placebo_null_q95", label: "placebo 95%", num: true, fmt: (v) => fmt(v, 4) },
      { key: "placebo_null_max", label: "placebo max", num: true, fmt: (v) => fmt(v, 4) },
      { key: "placebo_p", label: "p", num: true, fmt: (v) => fmt(v, 4) },
      { key: "directional", label: "directional", render: (r) => (r.directional ? badge("yes", "yes") : "–") }], { sortKey: "placebo_observed", dir: -1 }),
    h("p.hmd-note", V["HMD-M6-PLACEBO"], " With 20 shifts the smallest possible p-value was 1/21 = 0.048; with 1,000 it is 1/1001 ≈ 0.001.")),
    panel(6, "M5 · M7 · other venue, other days", pM57, h("p.hmd-note", V["HMD-M5-ITCH-BX-DAYS"], " ", V["HMD-M7-ITCH-TRANSFER"])),
    panel(12, "M3 · X1-X3 · forecasting and trading checks, by day", table(Object.values(byDay), [
      { key: "day", label: "day" }, { key: "original", label: "" },
      { key: "median_spearman_hawkes", label: "M3 rank corr. Hawkes", num: true, fmt: (v) => fmt(v, 2) },
      { key: "median_spearman_ewma", label: "M3 rank corr. EWMA", num: true, fmt: (v) => fmt(v, 2) },
      { key: "n_const_higher", label: "X1 const. baseline higher", num: true, render: (r) => `${r.n_const_higher}/${r.n}` },
      { key: "median_hit_rate", label: "X2 direction hit rate", num: true, fmt: (v) => pct(v, 1) },
      { key: "median_net_cents", label: "X2 net ¢/share/trade", num: true, fmt: (v) => fmt(v, 2), cls: (r) => (r.median_net_cents < 0 ? "bad" : "good") },
      { key: "median_lift", label: "X3 alert lift", num: true, fmt: (v) => fmt(v, 2) },
      { key: "share_lift_above_1", label: "X3 share lift > 1", num: true, fmt: (v) => pct(v, 0) }], { sortKey: "day", dir: 1 }),
    h("p.hmd-note", V["HMD-M3-ITCH-DAYS"], " ", V["HMD-X2-DIRECTION-DAYS"], " ", V["HMD-X3-ALERTS-DAYS"], " ", V["HMD-X1-BASELINE-DAYS"])),
  ];
  const draw = async () => {
    const t = theme(root.closest(".hmd"));
    const x = M.m1_trades_by_day.map((r) => dayLabel(r.day));
    await plot(pDays, [
      { x, y: M.m1_trades_by_day.map((r) => r.median_branching_H1), type: "bar", name: "trades: median branching", marker: { color: t.acc },
        hovertext: M.m1_trades_by_day.map((r) => `${r.n_supported}/${r.n_series} supported, median lag ${fmt(r.median_mean_lag_ms, 2)} ms`), hoverinfo: "x+y+text" },
      { x, y: M.m1_mid_by_day.map((r) => r.median_branching_H1), type: "bar", name: "mid-price changes", marker: { color: t.series[1] },
        hovertext: M.m1_mid_by_day.map((r) => `${r.n_supported}/${r.n_series} supported`), hoverinfo: "x+y+text" },
    ], { barmode: "group", yaxis: { title: { text: "median branching ratio" }, rangemode: "tozero" }, xaxis: { type: "category" },
      annotations: [{ x: "2019-12-30", y: 0, yref: "paper", yanchor: "top", text: "original day", showarrow: false, font: { size: 10, color: t.muted }, yshift: -26 }] });
    const syms = M.m2_by_symbol.map((r) => r.symbol);
    await plot(pM2, M.days.map((d, i) => ({
      x: syms, y: syms.map((s) => (M.m2_by_day_symbol.find((r) => r.symbol === s && String(r.day) === d) || {}).branching),
      mode: "markers", type: "scatter", name: dayLabel(d), marker: { size: 7, color: d === "20191230" ? t.ink : t.series[i % t.series.length], symbol: d === "20191230" ? "diamond" : "circle", opacity: 0.85 },
    })), { yaxis: { title: { text: "branching ratio (one day)" }, rangemode: "tozero" }, xaxis: { tickangle: -45, type: "category" } });
    await plot(pM57, [
      { x: M.m5_by_day.map((r) => dayLabel(r.day)), y: M.m5_by_day.map((r) => r.pooled_nw_t), type: "bar", name: "M5: Nasdaq → BX, pooled t", marker: { color: t.acc } },
      { x: m7new.map((r) => dayLabel(r.day)), y: m7new.map((r) => r.n_positive / r.n), type: "scatter", mode: "lines+markers", name: "M7: share improved, fit from the previous sample day (right)", yaxis: "y2", line: { color: t.series[1] } },
    ], { xaxis: { type: "category" }, yaxis: { title: { text: "pooled Newey-West t" }, rangemode: "tozero" },
      yaxis2: { title: { text: "share of symbols" }, overlaying: "y", side: "right", range: [0, 1.05], tickformat: ".0%" } });
  };
  return [panels, draw];
}

// ------------------------------------------------------------------------------------------------ research
export function research(root, D) {
  const O = D.overview, I = D.itch, Dl = D.daily, Ed = D.edgar;
  const [dayPanels, drawDays] = sevenDays(root, D.itch_days);
  const p1 = plotDiv("tall"), p1d = plotDiv(), p3 = plotDiv(), p5 = plotDiv(), pE = plotDiv(), pB = plotDiv(), pEM = plotDiv();
  let q = "all";
  const tblBox = h("div");
  const drawTable = () => {
    const rows = O.experiments.filter((e) => q === "all" || e.question === q);
    tblBox.replaceChildren(table(rows, [
      { key: "experiment_id", label: "experiment" }, { key: "question", label: "Q" }, { key: "result_kind", label: "kind" },
      { key: "oos", label: "OOS", render: (r) => (r.oos ? "yes" : "no") }, { key: "verdict", label: "verdict", render: (r) => h("span", { style: { whiteSpace: "normal", display: "block", minWidth: "380px" } }, r.verdict) },
      { key: "path", label: "data", render: (r) => h("a", { href: dataUrl(`results/${r.path}`), download: "" }, "json") }], { sortKey: "experiment_id", dir: 1 }));
  };
  const qs = ["all", ...new Set(O.experiments.map((e) => e.question))].map((x) => [x, x === "all" ? "all" : x]);
  root.append(h("div.hmd-grid", ...dayPanels,
    panel(12, "Q1 intraday, 2019-12-30: out-of-sample gain of Hawkes over Poisson (13:00-16:00)", p1,
      h("p.hmd-note", "Log-likelihood gain per event on the test window, same 30-minute baseline for both models; all 46 series significant after Holm.")),
    panel(6, "Q1 daily: gain over Poisson, 2013-2024 (total nats)", p1d, h("p.hmd-note", "Large moves scaled by recent volatility barely self-excite: most fitted branching ratios are zero, so the models coincide.")),
    panel(6, "Q3: burst-day log score, 2013-2024", p3, h("p.hmd-note", "Higher is better. Hawkes beats the base rate but not a volatility model with fat tails (pooled Diebold-Mariano t = 0.52).")),
    panel(6, "Q5: fresh 2025-2026 data, gain over Poisson (models from 2000-2012)", p5),
    panel(6, "News: earnings-release arrivals per week (semiconductor issuers)", pE,
      h("p.hmd-note", "Self-excitation with a yearly baseline 0.79, with a week-of-quarter calendar 0.03; out of sample the self-exciting model still forecasts arrivals far better: it learns that the season has started.")),
    panel(6, "Credit: bankruptcy 8-Ks per month, all SEC registrants", pB,
      h("p.hmd-note", "Every Item 1.03 filing: branching 0.35 (t = 3.6 out of sample). First filing per issuer only: 0.05 (t = 0.75). The clustering is the same company filing again.")),
    panel(6, "Earnings releases and large moves", pEM, h("p.hmd-note", "Share of large-move days that fall in the two sessions after a release, relative to the share of all days in such windows.")),
    panel(12, "Experiment comparison", h("div.hmd-controls", select("question", qs, q, (v) => { q = v; drawTable(); })), tblBox)));
  drawTable();
  (async () => {
    await drawDays();
    const t = theme(root.closest(".hmd"));
    const tr = [...I.trades].sort((a, b) => a.H1_vs_P1_gain_per_event - b.H1_vs_P1_gain_per_event);
    const mid = Object.fromEntries(I.mid.map((r) => [r.symbol, r]));
    await plot(p1, [
      { y: tr.map((r) => r.symbol), x: tr.map((r) => r.H1_vs_P1_gain_per_event), type: "bar", orientation: "h", name: "trades", marker: { color: t.acc } },
      { y: tr.map((r) => r.symbol), x: tr.map((r) => mid[r.symbol]?.H1_vs_P1_gain_per_event), type: "bar", orientation: "h", name: "mid-price changes", marker: { color: t.series[1] } },
    ], { barmode: "group", xaxis: { title: { text: "nats per event" } }, margin: { l: 60 } });
    const d1 = Dl.q1;
    await plot(p1d, [{ x: d1.map((r) => r.series), y: d1.map((r) => r.test_H1_vs_P1_gain), type: "bar", name: "2013-2024", marker: { color: d1.map((r) => (r.test_H1_vs_P1_gain > 0 ? t.acc : t.bad)) } }],
      { yaxis: { title: { text: "log-likelihood gain" } }, showlegend: false });
    const q3 = Dl.q3.filter((r) => r.window === "test");
    await plot(p3, [
      { x: q3.map((r) => r.stock), y: q3.map((r) => r.logscore_hawkes), type: "bar", name: "Hawkes", marker: { color: t.acc } },
      { x: q3.map((r) => r.stock), y: q3.map((r) => r.logscore_ewma_t), type: "bar", name: "EWMA-t", marker: { color: t.series[1] } },
      { x: q3.map((r) => r.stock), y: q3.map((r) => r.logscore_base), type: "bar", name: "base rate", marker: { color: t.muted } },
    ], { barmode: "group", yaxis: { title: { text: "mean log score per day" } } });
    const q5 = Dl.q5;
    await plot(p5, [{ x: q5.map((r) => r.series), y: q5.map((r) => r.fresh_gain_H1_vs_P1), type: "bar", marker: { color: q5.map((r) => (r.fresh_gain_H1_vs_P1 > 0 ? t.acc : t.bad)) }, name: "gain" }],
      { yaxis: { title: { text: "log-likelihood gain" } }, showlegend: false });
    if (Ed.earnings_weekly) await plot(pE, [{ x: Ed.earnings_weekly.week, y: Ed.earnings_weekly.count, type: "bar", marker: { color: t.acc }, name: "releases" }],
      { xaxis: { range: ["2021-01-01", "2026-12-01"] }, yaxis: { title: { text: "releases per week" } }, showlegend: false, bargap: 0 });
    if (Ed.bankruptcy_monthly) await plot(pB, [{ x: Ed.bankruptcy_monthly.month, y: Ed.bankruptcy_monthly.count, type: "bar", marker: { color: t.series[1] }, name: "filings" }],
      { yaxis: { title: { text: "Item 1.03 8-Ks per month" } }, showlegend: false, bargap: 0 });
    const em = Ed.earnings_moves;
    await plot(pEM, [{ x: em.map((r) => r.stock), y: em.map((r) => r.enrichment), type: "bar", marker: { color: t.acc }, name: "enrichment" }],
      { yaxis: { title: { text: "times more often than chance" } }, showlegend: false });
  })();
}

// ------------------------------------------------------------------------------------------------ alerts & trading
export function alerts(root, D) {
  const I = D.itch, Dl = D.daily;
  const pDir = plotDiv(), pPnl = plotDiv(), pLift = plotDiv(), pDemo = plotDiv("tall");
  const demoK = h("div.hmd-kpis");
  let k = 2.5;
  const sl = slider("alert when lambda / stationary mean >", 1.2, 6, 0.1, k, (v) => { k = v; demo(); }, 1);
  const pooled = Dl.alerts;
  const pr = (w, r) => pooled.find((x) => x.window === w && x.rule === r) || {};
  root.append(h("div.hmd-grid",
    panel(12, "Event-intensity alerts", h("p", "An alert fires when the intensity, computed only from past events, is unusually high. Below: try it on the Simulator's path, then see how the pre-registered alert rules did on real data."),
      h("div.hmd-controls", sl.el), pDemo, demoK),
    panel(6, "Daily burst alerts, out of sample", table([
      { w: "2013-2024", rule: "Hawkes", p: pr("test", "hawkes").precision, r: pr("test", "hawkes").recall },
      { w: "2013-2024", rule: "EWMA-t (same alert rate)", p: pr("test", "ewma_t").precision, r: pr("test", "ewma_t").recall },
      { w: "2025-2026", rule: "Hawkes", p: pr("fresh", "hawkes").precision, r: pr("fresh", "hawkes").recall },
      { w: "2025-2026", rule: "EWMA-t (same alert rate)", p: pr("fresh", "ewma_t").precision, r: pr("fresh", "ewma_t").recall },
    ], [{ key: "w", label: "window" }, { key: "rule", label: "rule" }, { key: "p", label: "precision", num: true, fmt: (v) => pct(v, 1) }, { key: "r", label: "recall", num: true, fmt: (v) => pct(v, 1) }]),
      h("p.hmd-note", "Burst base rate: 0.8% of days in 2013-2024, 4.0% in 2025-26. The Hawkes alert is not significantly more precise than a volatility alert (z = 0.60 and 0.92).")),
    panel(6, "Intraday: activity after a 3x-intensity alert", pLift, h("p.hmd-note", "Trade rate over the next 5 minutes when the morning-fitted intensity is 3x its training mean, relative to other moments.")),
    panel(6, "Direction of the next mid-price move (13:00-16:00)", pDir, h("p.hmd-note", "Up/down Hawkes model (exact next-event probability) vs the rule 'reverse the last move'. Median 50% vs 52%.")),
    panel(6, "Taker strategy P&L per trade, after the spread and fees", pPnl, h("p.hmd-note", "Gross P&L is about zero; paying the half-spread twice plus $0.003/share each way makes every symbol lose. No tradable edge."))));
  (async () => {
    const t = theme(root.closest(".hmd"));
    const d = I.direction;
    await plot(pDir, [
      { x: d.map((r) => r.symbol), y: d.map((r) => r.hit_rate_model), type: "bar", name: "Hawkes", marker: { color: t.acc } },
      { x: d.map((r) => r.symbol), y: d.map((r) => r.hit_rate_reverse_last), type: "bar", name: "reverse last move", marker: { color: t.series[1] } },
      { x: [d[0].symbol, d[d.length - 1].symbol], y: [0.5, 0.5], mode: "lines", name: "chance", line: { color: t.muted, dash: "dash" } },
    ], { barmode: "group", yaxis: { title: { text: "hit rate" }, range: [0.3, 0.7] }, xaxis: { tickangle: -45 } });
    const tr = d.filter((r) => r.n_trades > 0);
    await plot(pPnl, [
      { x: tr.map((r) => r.symbol), y: tr.map((r) => 100 * r.gross_per_trade_usd), type: "bar", name: "gross", marker: { color: t.muted } },
      { x: tr.map((r) => r.symbol), y: tr.map((r) => 100 * r.net_per_trade_usd), type: "bar", name: "net of costs", marker: { color: t.bad } },
    ], { barmode: "group", yaxis: { title: { text: "cents per share per trade" } }, xaxis: { tickangle: -45 } });
    const a = [...I.alerts].sort((x, y) => x.lift - y.lift);
    await plot(pLift, [{ y: a.map((r) => r.symbol), x: a.map((r) => r.lift), type: "bar", orientation: "h", marker: { color: a.map((r) => (r.lift > 1 ? t.acc : t.bad)) }, name: "lift" }],
      { xaxis: { title: { text: "next-5-minute activity, alert vs no alert" } }, showlegend: false, margin: { l: 60 } });
  })();
  async function demo() {
    const t = theme(root.closest(".hmd"));
    const { state } = await import("./tabs_lab.js?v=35cc1ba566");
    let S = state.sim;
    if (!S || S.params.family !== "exponential") {
      const p = state.params;
      S = { ...E.simulateBranching(p.mu, E.expKernel(p.alpha, p.beta), p.T, p.seed, 60), params: { ...p, family: "exponential" } };
    }
    const P = S.params, x = S.times;
    const grid = E.linspace(0, P.T, 1200);
    const lam = E.intensityExp(x, grid, P.mu, P.alpha, P.beta);
    const mbar = P.mu / (1 - P.alpha);
    const flag = lam.map((v) => v / mbar > k);
    const hzn = 2 / P.beta + 2;
    const next = grid.map((g) => { let n = 0; for (const v of x) if (v > g && v <= g + hzn) n++; return n; });
    const on = next.filter((_, i) => flag[i]), off = next.filter((_, i) => !flag[i]);
    const mean = (v) => v.reduce((a, b) => a + b, 0) / Math.max(v.length, 1);
    const shapes = [];
    let s0 = null;
    flag.forEach((f, i) => { if (f && s0 === null) s0 = grid[i]; if ((!f || i === flag.length - 1) && s0 !== null) { shapes.push({ type: "rect", x0: s0, x1: grid[i], y0: 0, y1: 1, yref: "paper", fillcolor: t.warn, opacity: 0.15, line: { width: 0 } }); s0 = null; } });
    await plot(pDemo, [
      { x: grid, y: lam, mode: "lines", name: "lambda(t)", line: { color: t.acc, width: 1.2 } },
      { x: [0, P.T], y: [k * mbar, k * mbar], mode: "lines", name: "alert threshold", line: { color: t.warn, dash: "dash" } },
      { x, y: x.map(() => 0), mode: "markers", name: "events", marker: { symbol: "line-ns-open", size: 9, color: t.ink } },
    ], { shapes, xaxis: { title: { text: "time (s), Simulator path" } }, yaxis: { title: { text: "intensity" } } });
    demoK.replaceChildren(kpi(pct(mean(flag.map(Number)), 1), "time on alert"), kpi(fmt(mean(on), 2), `events in next ${fmt(hzn, 1)} s, alert on`),
      kpi(fmt(mean(off), 2), "same, alert off"), kpi(off.length && on.length ? fmt(mean(on) / mean(off), 2) + "x" : "–", "lift"));
  }
  demo();
}

// ------------------------------------------------------------------------------------------------ downloads
export function downloads(root, D) {
  const O = D.overview;
  const rows = O.experiments.map((e) => ({ ...e }));
  root.append(h("div.hmd-grid",
    panel(12, "Machine-readable outputs",
      h("p", "Every experiment record carries its protocol, data provenance (dataset hashes and licence classes), model version, git commit and timestamps. Schemas: ",
        h("a", { href: "https://github.com/RasmusCodes/hawkes-market-detective/blob/main/docs/SCHEMAS.md", target: "_blank", rel: "noopener" }, "docs/SCHEMAS.md"), "."),
      h("p", h("a", { href: dataUrl("results/index.json"), download: "" }, "index.json"), " · ", h("a", { href: dataUrl("results/terminal_experiments.json"), download: "" }, "terminal_experiments.json"),
        " · ", h("a", { href: "https://github.com/RasmusCodes/hawkes-market-detective/blob/main/project.json", target: "_blank", rel: "noopener" }, "project.json")),
      h("p", "Live outputs: ", h("a", { href: dataUrl("results/live/session_snapshot.json"), download: "" }, "session_snapshot.json"),
        " (the recorded session, aggregates only) · ", h("a", { href: dataUrl("results/live/daily_alerts.json"), download: "" }, "daily_alerts.json"),
        " · ", h("a", { href: dataUrl("results/live/daily_track.csv"), download: "" }, "daily_track.csv"),
        " · ", h("a", { href: dataUrl("results/live/daily_alert_model.json"), download: "" }, "daily_alert_model.json"), " (frozen daily model)"),
      table(rows, [
        { key: "experiment_id", label: "experiment" }, { key: "title", label: "title", render: (r) => h("span", { style: { whiteSpace: "normal", display: "block", minWidth: "280px" } }, r.title) },
        { key: "result_kind", label: "kind" }, { key: "created_utc", label: "created (UTC)", fmt: (v) => String(v).replace("T", " ").slice(0, 16) },
        { key: "git_commit", label: "commit" },
        { key: "path", label: "record", render: (r) => h("a", { href: dataUrl(`results/${r.path}`), download: "" }, "result.json") }], { sortKey: "experiment_id", dir: 1 }))));
}
