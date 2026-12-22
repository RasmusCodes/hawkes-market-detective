// @ts-check
/** Overview, Simulator, Estimation and Math tabs (everything computed in the browser). */
import * as E from "./engine.js?v=35cc1ba566";
import { network, plot, plotDiv, tex, theme } from "./charts.js?v=35cc1ba566";
import { badge, fmt, h, int, kpi, panel, pct, segmented, slider, table } from "./ui.js?v=35cc1ba566";

const GH = "https://github.com/RasmusCodes/hawkes-market-detective/blob/main/";

/** Shared simulation state (the Estimation tab fits the Simulator's latest path). */
export const state = { sim: null, params: { family: "exponential", mu: 0.6, alpha: 0.6, beta: 1.5, c: 0.2, theta: 1.2, T: 400, seed: 7, method: "branching" } };

const metric = (O, id, key) => O.experiments.find((e) => e.experiment_id === id)?.metrics?.[key];

// ------------------------------------------------------------------------------------------------ overview
export function overview(root, D) {
  const O = D.overview;
  const m = (id, k) => metric(O, id, k);
  const qs = [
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
  const words = { yes: "supported", no: "not supported", mixed: "depends on scale" };
  const short = ["intraday yes · daily no", "drift, but persists", "not supported", "daily: correlated · ms: ETFs lead", "other venue & days yes · fresh daily no", "fit yes · alerts no"];
  root.append(h("div.hmd-grid",
    panel(12, null,
      h("p.hmd-lead", "Do financial events trigger more events? This terminal estimates Hawkes processes, point processes in which every event raises the chance of the next, on Nasdaq trade and quote data from seven trading days, 35 years of daily semiconductor moves, SEC filings and live crypto trade feeds, and tests five pre-registered questions out of sample. Everything on the Simulator, Estimation and Math tabs is computed live in your browser by a JavaScript port of the Python engine."),
      h("div.hmd-kpis",
        kpi(`${m("HMD-Q1-ITCH-TRADES", "n_supported_H1_vs_P1")}/23`, "trade series where Hawkes beats Poisson out of sample"),
        kpi(fmt(m("HMD-Q1-ITCH-TRADES", "median_branching_H1")), "median branching ratio of trades"),
        kpi(`${fmt(1000 * m("HMD-Q1-ITCH-TRADES", "median_mean_lag_s_H1"), 2)} ms`, "median mean excitation lag"),
        kpi(`${fmt(m("HMD-Q4-DAILY", "median_cooccurrence_ratio"), 1)}x`, "same-day co-moves vs chance (daily)"),
        kpi(`${m("HMD-Q4-DAILY", "n_significant_holm")}/182`, "lagged daily links after Holm"),
        kpi("none", "tradable edge after costs"))),
    ...qs.map((q, i) => h("div.hmd-panel.hmd-s12", h("div.hmd-q." + q.kind,
      h("div", h("span.id", q.id + "  "), h("b", q.q), "  ", badge(q.kind, short[i] || words[q.kind])), h("p", { style: { margin: "4px 0 0" } }, q.a)))),
    panel(7, "Data and what leaves the machine",
      table(O.project.datasets, [{ key: "id", label: "dataset" }, { key: "source", label: "source" }, { key: "licence", label: "licence" }, { key: "committed", label: "published" }])),
    panel(5, "Read more",
      h("p", h("a", { href: GH + "docs/RESEARCH_REPORT.md", target: "_blank", rel: "noopener" }, "Research report"), " – every number with its experiment id."),
      h("p", h("a", { href: GH + "docs/PREREGISTRATION.md", target: "_blank", rel: "noopener" }, "Pre-registration"), " – fixed before any real-data fit (commit 9cc3682)."),
      h("p", h("a", { href: GH + "docs/tutorial/README.md", target: "_blank", rel: "noopener" }, "Tutorial"), " – ten chapters of derivations, from Poisson processes to live streaming estimation."),
      h("p", h("a", { href: "https://github.com/RasmusCodes/hawkes-market-detective", target: "_blank", rel: "noopener" }, "Code on GitHub"), " – engine, tests (incl. checks against the tick library), research scripts."),
      h("p.hmd-note", "Keyboard: press 1-9 and 0 to switch tabs."))));
}

// ------------------------------------------------------------------------------------------------ simulator
export function simulator(root, D) {
  const P = state.params;
  const out = h("div");
  let timer = 0;
  const schedule = () => { clearTimeout(timer); timer = window.setTimeout(run, 120); };
  const ctrls = h("div.hmd-controls");
  const famSeg = segmented([["exponential", "Exponential"], ["power_law", "Power law"]], P.family, (v) => { P.family = v; drawControls(); schedule(); });
  const methSeg = segmented([["branching", "Branching"], ["ogata", "Ogata thinning"]], P.method, (v) => { P.method = v; schedule(); });
  function drawControls() {
    const items = [
      slider("mu (baseline / s)", 0.05, 3, 0.05, P.mu, (v) => { P.mu = v; schedule(); }),
      slider("alpha (branching ratio)", 0, 0.95, 0.01, P.alpha, (v) => { P.alpha = v; schedule(); }),
    ];
    if (P.family === "exponential") items.push(slider("beta (decay / s)", 0.1, 20, 0.1, P.beta, (v) => { P.beta = v; schedule(); }, 1));
    else items.push(slider("c (onset, s)", 0.01, 2, 0.01, P.c, (v) => { P.c = v; schedule(); }), slider("theta (tail)", 0.2, 3, 0.05, P.theta, (v) => { P.theta = v; schedule(); }));
    items.push(slider("T (horizon, s)", 50, 2000, 10, P.T, (v) => { P.T = v; schedule(); }, 0), slider("seed", 1, 999, 1, P.seed, (v) => { P.seed = v; schedule(); }, 0));
    ctrls.replaceChildren(...items.map((x) => x.el));
  }
  drawControls();
  const pI = plotDiv("tall"), pN = plotDiv(), pT = plotDiv(), pC = plotDiv();
  const kpis = h("div.hmd-kpis");
  root.append(h("div.hmd-grid",
    panel(12, "Simulate a Hawkes process", h("div", { style: { display: "flex", gap: "10px", flexWrap: "wrap", marginBottom: "10px" } }, famSeg, methSeg), ctrls,
      h("p.hmd-note", "Branching: immigrants arrive at rate mu, every event has Poisson(alpha) children at delays drawn from the kernel. Ogata: propose at the current intensity, accept with probability lambda(s)/bound; both give the same process.")),
    panel(12, "Conditional intensity and events", pI, kpis),
    panel(6, "Counting process vs compensator", pN, h("p.hmd-note", "N(t) - Lambda(t) is a martingale: the compensator is the model's running forecast of the count.")),
    panel(6, "Family tree / thinning trace", pT),
    panel(12, "Cluster sizes vs the Borel distribution", pC, h("p.hmd-note", "With Poisson(alpha) offspring, cluster sizes follow P(S = k) = e^{-alpha k} (alpha k)^{k-1} / k!, mean 1/(1 - alpha), whatever the kernel shape."))), out);

  async function run() {
    const t = theme(root.closest(".hmd"));
    const k = P.family === "exponential" ? E.expKernel(P.alpha, P.beta) : E.powerLawKernel(P.alpha, P.c, P.theta);
    let sim;
    try {
      if (P.method === "branching") sim = E.simulateBranching(P.mu, k, P.T, P.seed, Math.min(P.T, 60));
      else { const o = E.simulateOgata(P.mu, k, P.T, P.seed); sim = { times: o.times, trace: o.trace }; }
    } catch (e) { kpis.replaceChildren(h("div.hmd-err", String(e.message || e))); return; }
    state.sim = { ...sim, params: { ...P } };
    const times = sim.times;
    const grid = E.linspace(0, P.T, 900);
    const lam = P.family === "exponential" ? E.intensityExp(times, grid, P.mu, P.alpha, P.beta) : E.intensityPowerLaw(times, grid, P.mu, P.alpha, P.c, P.theta);
    const comp = P.family === "exponential" ? E.compensatorExp(times, grid, P.mu, P.alpha, P.beta) : E.compensatorPowerLaw(times, grid, P.mu, P.alpha, P.c, P.theta);
    const stat = P.alpha < 1 ? P.mu / (1 - P.alpha) : NaN;
    await plot(pI, [
      { x: grid, y: lam, type: "scatter", mode: "lines", name: "lambda(t)", line: { color: t.acc, width: 1.3 } },
      { x: [0, P.T], y: [P.mu, P.mu], mode: "lines", name: "baseline mu", line: { color: t.muted, dash: "dash", width: 1 } },
      { x: [0, P.T], y: [stat, stat], mode: "lines", name: "stationary mean mu/(1-alpha)", line: { color: t.series[1], dash: "dot", width: 1.2 } },
      { x: times, y: times.map(() => 0), mode: "markers", name: "events", marker: { symbol: "line-ns-open", size: 9, color: t.ink } },
    ], { xaxis: { title: { text: "time (s)" } }, yaxis: { title: { text: "events per second" }, rangemode: "tozero" } });
    let j = 0;
    const N = grid.map((g) => { while (j < times.length && times[j] <= g) j++; return j; });
    await plot(pN, [
      { x: grid, y: N, mode: "lines", name: "N(t)", line: { color: t.ink, shape: "hv", width: 1 } },
      { x: grid, y: comp, mode: "lines", name: "Lambda(t)", line: { color: t.acc, width: 1.5 } },
    ], { xaxis: { title: { text: "time (s)" } }, yaxis: { title: { text: "count" } } });
    const items = [kpi(int(times.length), "events"), kpi(fmt(times.length / P.T, 3), "observed rate"), kpi(fmt(stat, 3), "theory mu/(1-alpha)")];
    if (P.method === "branching") {
      const sizes = new Map();
      sim.cluster.forEach((c) => sizes.set(c, (sizes.get(c) || 0) + 1));
      const sz = [...sizes.values()];
      const imm = sim.parent.filter((p) => p < 0).length;
      items.push(kpi(pct(imm / Math.max(times.length, 1)), `immigrant share (theory ${pct(1 - P.alpha)})`),
        kpi(fmt(sz.reduce((a, b) => a + b, 0) / Math.max(sz.length, 1)), `mean cluster size (theory ${fmt(1 / (1 - P.alpha))})`),
        kpi(int(Math.max(...sz, 0)), "largest cluster"));
      const lim = Math.min(times.length, 500);
      const xs = [], ys = [];
      for (let i = 0; i < lim; i++) if (sim.parent[i] >= 0 && sim.parent[i] < lim) { xs.push(times[sim.parent[i]], times[i], null); ys.push(sim.generation[sim.parent[i]], sim.generation[i], null); }
      await plot(pT, [
        { x: xs, y: ys, mode: "lines", name: "parent → child", line: { color: t.rule, width: 1 }, hoverinfo: "skip" },
        { x: times.slice(0, lim), y: sim.generation.slice(0, lim), mode: "markers", name: "events", marker: { size: 6, color: sim.cluster.slice(0, lim).map((c) => t.series[c % t.series.length]) } },
      ], { xaxis: { title: { text: "time (s), first 500 events" } }, yaxis: { title: { text: "generation" } }, showlegend: false });
      const maxK = 12, counts = new Array(maxK + 1).fill(0);
      sz.forEach((s) => { if (s <= maxK) counts[s]++; });
      const ks = Array.from({ length: maxK }, (_, i) => i + 1);
      await plot(pC, [
        { x: ks, y: ks.map((k2) => counts[k2] / Math.max(sz.length, 1)), type: "bar", name: "simulated", marker: { color: t.acc, opacity: 0.7 } },
        { x: ks, y: ks.map((k2) => E.borelPmf(k2, P.alpha)), mode: "markers+lines", name: "Borel(alpha)", line: { color: t.series[1] } },
      ], { xaxis: { title: { text: "cluster size" }, dtick: 1 }, yaxis: { title: { text: "share of clusters" } } });
    } else {
      const tr = sim.trace;
      const acc = tr.accepted.filter(Boolean).length;
      items.push(kpi(int(tr.t.length), "proposals"), kpi(pct(acc / Math.max(tr.t.length, 1)), "acceptance rate"));
      const lim = Math.min(tr.t.length, 600);
      const idx = Array.from({ length: lim }, (_, i) => i);
      await plot(pT, [
        { x: idx.map((i) => tr.t[i]), y: idx.map((i) => tr.bound[i]), mode: "lines", name: "bound", line: { color: t.muted, shape: "vh", width: 1 } },
        { x: idx.filter((i) => tr.accepted[i]).map((i) => tr.t[i]), y: idx.filter((i) => tr.accepted[i]).map((i) => tr.lam[i]), mode: "markers", name: "accepted", marker: { color: t.acc, size: 6 } },
        { x: idx.filter((i) => !tr.accepted[i]).map((i) => tr.t[i]), y: idx.filter((i) => !tr.accepted[i]).map((i) => tr.lam[i]), mode: "markers", name: "rejected", marker: { color: t.bad, size: 6, symbol: "circle-open" } },
      ], { xaxis: { title: { text: "time (s), first 600 proposals" } }, yaxis: { title: { text: "intensity" } } });
      pC.replaceChildren(h("p.hmd-note", "Switch to branching simulation to see cluster sizes."));
    }
    kpis.replaceChildren(...items);
  }
  run();
}

// ------------------------------------------------------------------------------------------------ estimation
export function estimation(root, D) {
  const tbl = h("div"), pProf = plotDiv(), pSurf = plotDiv("tall"), pEM = plotDiv(), pQQ = plotDiv(), pResp = plotDiv("tall");
  const info = h("p.hmd-note");
  const btn = h("button.hmd-btn.primary", { type: "button", onclick: () => run() }, "Fit the simulated path");
  root.append(h("div.hmd-grid",
    panel(12, "Maximum likelihood on the Simulator's latest path", h("p", "The exponential-kernel likelihood is concave in (mu, alpha) once the decay beta is fixed, so the fit solves that inner problem exactly (projected Newton) and searches beta on its profile likelihood. EM, an independent route, must reach the same optimum."), btn, info, tbl),
    panel(6, "Profile log-likelihood in beta", pProf),
    panel(6, "Expectation-maximisation, step by step", pEM),
    panel(7, "Log-likelihood surface over (alpha, beta), mu at its MLE", pSurf),
    panel(5, "Time-rescaled gaps vs Exp(1)", pQQ, h("p.hmd-note", "If the model is right, Lambda(t_i) - Lambda(t_{i-1}) are i.i.d. Exp(1): points on the diagonal. Poisson leaves the clustering in the residuals.")),
    panel(12, "E-step: who triggered whom? (first 50 events)", pResp, h("p.hmd-note", "Row i: probability that event i was an immigrant (diagonal) or a child of event j. Crosses mark the true parents of the simulated path."))));

  async function run() {
    const t = theme(root.closest(".hmd"));
    if (!state.sim || state.sim.params.family !== "exponential") {
      const p = { ...state.params, family: "exponential" };
      const s = E.simulateBranching(p.mu, E.expKernel(p.alpha, p.beta), p.T, p.seed, Math.min(p.T, 60));
      state.sim = { ...s, params: p };
    }
    const S = state.sim, P = S.params, x = S.times, T = P.T;
    if (x.length < 10) { info.textContent = "Too few events: raise mu, alpha or T on the Simulator tab."; return; }
    info.textContent = `Fitting ${x.length} events on [0, ${T}) s ...`;
    await new Promise((r) => setTimeout(r, 10));
    const f = E.fitExp(x, T), pois = E.poissonFit(x, T);
    tbl.replaceChildren(table([
      { p: "mu", truth: P.mu, est: f.mu, se: f.se.mu, pois: pois.mu },
      { p: "alpha (branching ratio)", truth: P.alpha, est: f.alpha, se: f.se.alpha, pois: 0 },
      { p: "beta (decay)", truth: P.beta, est: f.beta, se: f.se.beta, pois: NaN },
      { p: "log-likelihood", truth: E.loglikExp(x, T, P.mu, P.alpha, P.beta), est: f.loglik, se: NaN, pois: pois.loglik },
    ], [{ key: "p", label: "parameter" }, { key: "truth", label: "truth", num: true, fmt: (v) => fmt(v, 3) },
      { key: "est", label: "Hawkes MLE", num: true, fmt: (v) => fmt(v, 3) }, { key: "se", label: "std. error", num: true, fmt: (v) => fmt(v, 3) },
      { key: "pois", label: "Poisson MLE", num: true, fmt: (v) => fmt(v, 3) }]));
    info.textContent = `${x.length} events. Likelihood-ratio Hawkes vs Poisson: ${fmt(2 * (f.loglik - pois.loglik), 1)} (the decay is not identified under the Poisson null, so this is not chi-square: compare out of sample instead).`;
    await plot(pProf, [
      { x: f.profile.beta, y: f.profile.loglik, mode: "lines+markers", name: "profile", line: { color: t.acc }, marker: { size: 4 } },
      { x: [f.beta], y: [f.loglik], mode: "markers", name: "MLE", marker: { color: t.bad, size: 10, symbol: "star" } },
      { x: [P.beta, P.beta], y: [Math.min(...f.profile.loglik.filter(isFinite)), f.loglik], mode: "lines", name: "true beta", line: { color: t.muted, dash: "dot" } },
    ], { xaxis: { type: "log", title: { text: "beta" } }, yaxis: { title: { text: "max over (mu, alpha)" }, range: [f.loglik - 60, f.loglik + 5] } });
    const em = E.emExp(x, T, 60, { mu: pois.mu * 0.5, alpha: 0.3, beta: f.beta * 3 });
    await plot(pEM, [
      { x: em.map((e) => e.iter), y: em.map((e) => e.loglik), mode: "lines", name: "log-likelihood", line: { color: t.acc } },
      { x: em.map((e) => e.iter), y: em.map((e) => e.alpha), mode: "lines", name: "alpha", yaxis: "y2", line: { color: t.series[1] } },
      { x: [1, em.length], y: [f.loglik, f.loglik], mode: "lines", name: "MLE", line: { color: t.bad, dash: "dash" } },
    ], { xaxis: { title: { text: "iteration" } }, yaxis: { title: { text: "log-likelihood" }, range: [f.loglik - 40, f.loglik + 3] },
      yaxis2: { title: { text: "alpha" }, overlaying: "y", side: "right", showgrid: false } });
    const al = E.linspace(Math.max(0.02, f.alpha - 0.3), Math.min(0.98, f.alpha + 0.3), 36);
    const be = E.linspace(Math.log(f.beta / 4), Math.log(f.beta * 4), 36).map(Math.exp);
    const z = be.map((b) => al.map((a) => E.loglikExp(x, T, f.mu, a, b) - f.loglik));
    await plot(pSurf, [
      { x: al, y: be, z: z.map((r) => r.map((v) => Math.max(v, -60))), type: "contour", colorscale: [[0, t.bg], [1, t.acc]], contours: { coloring: "heatmap", showlabels: true, labelfont: { size: 9, color: t.ink } }, line: { width: 0.5 }, showscale: false, name: "log-lik" },
      { x: [f.alpha], y: [f.beta], mode: "markers", name: "MLE", marker: { color: t.bad, size: 11, symbol: "star" } },
      { x: [P.alpha], y: [P.beta], mode: "markers", name: "truth", marker: { color: t.ink, size: 10, symbol: "x" } },
    ], { xaxis: { title: { text: "alpha" } }, yaxis: { title: { text: "beta" }, type: "log" } });
    const xiH = E.rescaledGaps(E.compensatorExp(x, x, f.mu, f.alpha, f.beta));
    const xiP = x.map((v, i) => pois.mu * (v - (i ? x[i - 1] : 0)));
    const qH = E.qqExp(xiH), qP = E.qqExp(xiP), kH = E.ksExp(xiH), kP = E.ksExp(xiP);
    await plot(pQQ, [
      { x: qP.theo, y: qP.emp, mode: "markers", name: `Poisson (KS D ${fmt(kP.D, 3)})`, marker: { color: t.bad, size: 5 } },
      { x: qH.theo, y: qH.emp, mode: "markers", name: `Hawkes (KS D ${fmt(kH.D, 3)})`, marker: { color: t.acc, size: 5 } },
      { x: [0, 5], y: [0, 5], mode: "lines", name: "Exp(1)", line: { color: t.muted, dash: "dash" } },
    ], { xaxis: { title: { text: "Exp(1) quantile" } }, yaxis: { title: { text: "rescaled gap quantile" } } });
    const R = E.responsibilities(x, f.mu, f.alpha, f.beta, 50);
    const tr = [{ z: R, type: "heatmap", colorscale: [[0, t.bg], [1, t.acc]], showscale: true, name: "p_ij", hovertemplate: "event %{y}, parent %{x}: %{z:.2f}<extra></extra>" }];
    if (S.parent) {
      const n = R.length;
      tr.push({ x: S.parent.slice(0, n).map((p, i) => (p >= 0 ? p : i)), y: Array.from({ length: n }, (_, i) => i), mode: "markers", type: "scatter", name: "true parent (diagonal = immigrant)", marker: { symbol: "x", color: t.bad, size: 7 } });
    }
    await plot(pResp, tr, { xaxis: { title: { text: "j (candidate parent)" } }, yaxis: { title: { text: "i (event)" }, autorange: "reversed" } });
  }
  run();
}

// ------------------------------------------------------------------------------------------------ math
export function math(root, D) {
  const eq = (src) => { const d = h("div.hmd-math"); tex(d, src); return d; };
  const sec = (span, title, ...kids) => panel(span, title, ...kids);
  // 1. recursion stepper
  const ev = [0.4, 0.9, 1.0, 2.3, 2.5, 2.55, 4.0, 4.2];
  let beta = 1.5, step = 0;
  const stepBox = h("div.hmd-steps");
  const drawSteps = () => {
    const rows = [];
    let A = 0;
    ev.forEach((t, i) => {
      const dt = i ? t - ev[i - 1] : NaN, decay = i ? Math.exp(-beta * dt) : NaN;
      if (i) A = decay * (1 + A);
      rows.push({ i: i + 1, t, dt, decay, A, lam: 0.5 + 0.6 * beta * A, cur: i === step });
    });
    stepBox.replaceChildren(table(rows.slice(0, step + 1), [
      { key: "i", label: "i", num: true }, { key: "t", label: "t_i", num: true, fmt: (v) => fmt(v, 2) },
      { key: "dt", label: "t_i - t_{i-1}", num: true, fmt: (v) => fmt(v, 3) }, { key: "decay", label: "e^{-beta dt}", num: true, fmt: (v) => fmt(v, 4) },
      { key: "A", label: "A_i = e^{-beta dt}(1 + A_{i-1})", num: true, fmt: (v) => fmt(v, 4) },
      { key: "lam", label: "lambda(t_i) = mu + alpha beta A_i", num: true, fmt: (v) => fmt(v, 4) }]));
  };
  drawSteps();
  const bSl = slider("beta", 0.2, 5, 0.1, beta, (v) => { beta = v; drawSteps(); }, 1);
  const stepBtns = h("div", { style: { display: "flex", gap: "6px", margin: "8px 0" } },
    h("button.hmd-btn", { type: "button", onclick: () => { step = Math.max(0, step - 1); drawSteps(); } }, "◀ back"),
    h("button.hmd-btn.primary", { type: "button", onclick: () => { step = Math.min(ev.length - 1, step + 1); drawSteps(); } }, "next event ▶"));
  // 2. thinning demo
  const pThin = plotDiv();
  let lmax = 2.2;
  const drawThin = async () => {
    const t = theme(root.closest(".hmd"));
    const rate = (s) => 1 + 0.9 * Math.sin((2 * Math.PI * s) / 10);
    const rng = E.makeRng(5);
    const cand = [];
    let s = 0;
    while (true) { s += rng.exponential(lmax); if (s > 30) break; cand.push({ s, u: rng.random() * lmax }); }
    const acc = cand.filter((c) => c.u < rate(c.s)), rej = cand.filter((c) => c.u >= rate(c.s));
    const g = E.linspace(0, 30, 300);
    await plot(pThin, [
      { x: g, y: g.map(rate), mode: "lines", name: "lambda(t)", line: { color: t.acc } },
      { x: [0, 30], y: [lmax, lmax], mode: "lines", name: "proposal rate", line: { color: t.muted, dash: "dash" } },
      { x: acc.map((c) => c.s), y: acc.map((c) => c.u), mode: "markers", name: `kept ${acc.length}`, marker: { color: t.acc, size: 6 } },
      { x: rej.map((c) => c.s), y: rej.map((c) => c.u), mode: "markers", name: `rejected ${rej.length}`, marker: { color: t.bad, size: 6, symbol: "circle-open" } },
    ], { xaxis: { title: { text: "time" } }, yaxis: { title: { text: "u x proposal rate" } } });
  };
  const lSl = slider("proposal rate lambda_max", 1.9, 6, 0.1, lmax, (v) => { lmax = v; drawThin(); }, 1);
  // 3. Laplace representation of the power law
  const pLap = plotDiv();
  let hstep = 0.5;
  const drawLap = async () => {
    const t = theme(root.closest(".hmd"));
    const c = 0.05, th = 0.4;
    const us = []; for (let u = Math.log(1e-6); u <= Math.log(1e5); u += hstep) us.push(u);
    const lg = (z) => { // log Gamma via Lanczos
      const g = 7, p = [0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059, 12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
      z -= 1; let a = p[0]; const tt = z + g + 0.5; for (let i = 1; i < 9; i++) a += p[i] / (z + i);
      return 0.5 * Math.log(2 * Math.PI) + (z + 0.5) * Math.log(tt) - tt + Math.log(a);
    };
    const w = us.map((u) => Math.exp(Math.log(th) + th * Math.log(c) - lg(1 + th) + (th + 1) * u - Math.exp(u) * c + Math.log(hstep)));
    const xs = E.linspace(-3, 3, 120).map((v) => Math.pow(10, v));
    const exact = xs.map((x) => th * Math.pow(c, th) * Math.pow(x + c, -1 - th));
    const approx = xs.map((x) => us.reduce((s, u, i) => s + w[i] * Math.exp(-Math.exp(u) * x), 0));
    const err = xs.map((x, i) => Math.abs(approx[i] - exact[i]) / exact[i]);
    await plot(pLap, [
      { x: xs, y: exact, mode: "lines", name: "Lomax density", line: { color: t.series[1], width: 4 }, opacity: 0.5 },
      { x: xs, y: approx, mode: "lines", name: `${us.length} exponentials`, line: { color: t.ink, dash: "dash" } },
      { x: xs, y: err, mode: "lines", name: "relative error (right axis)", yaxis: "y2", line: { color: t.bad, width: 1 } },
    ], { xaxis: { type: "log", title: { text: "lag" } }, yaxis: { type: "log", title: { text: "density" } },
      yaxis2: { type: "log", overlaying: "y", side: "right", showgrid: false, title: { text: "relative error" } } });
  };
  const hSl = slider("trapezoid step h (log s)", 0.2, 2, 0.05, hstep, (v) => { hstep = v; drawLap(); }, 2);
  root.append(h("div.hmd-grid",
    sec(12, "1. Conditional intensity and likelihood",
      h("p", "A point process is described by its intensity given the past. Hawkes: every event adds a kernel bump."),
      eq("\\lambda(t) = \\mu(t) + \\sum_{t_j < t} \\alpha f(t - t_j), \\qquad \\ell = \\sum_i \\log \\lambda(t_i) - \\int_0^T \\lambda(s)\\,ds"),
      h("p", "The first term rewards intensity where events happened; the integral (the compensator) penalises intensity where nothing happened."),
      h("p.hmd-note", h("a", { href: GH + "docs/tutorial/02_likelihood.md", target: "_blank", rel: "noopener" }, "Derivation (tutorial chapter 2)"))),
    sec(6, "2. Branching ratio and stationarity",
      eq("n = \\int_0^\\infty \\phi(t)\\,dt = \\alpha, \\qquad \\bar\\lambda = \\frac{\\mu}{1 - n}, \\qquad \\text{cluster size} = \\frac{1}{1-n}"),
      h("p", "Each event has on average n direct children. n is the share of events that are triggered by other events; n ≥ 1 explodes. With D types the branching matrix G must have spectral radius below 1, and the mean rates are (I - G)^{-1} mu."),
      h("p.hmd-note", h("a", { href: GH + "docs/tutorial/03_hawkes.md", target: "_blank", rel: "noopener" }, "Tutorial chapter 3"))),
    sec(6, "3. Concave estimation",
      eq("\\ell(\\vartheta) = \\sum_i \\log(x_i^\\top \\vartheta) - c^\\top \\vartheta, \\qquad H = -X^\\top \\mathrm{diag}(1/\\lambda^2) X \\preceq 0"),
      h("p", "For a fixed decay, every model here (Poisson, Hawkes, multivariate, histogram kernels) has an intensity linear in non-negative parameters, so the likelihood is concave: a projected Newton method finds the unique optimum; EM attributes each event to its likely parent and climbs monotonically."),
      h("p.hmd-note", h("a", { href: GH + "docs/tutorial/04_estimation.md", target: "_blank", rel: "noopener" }, "Tutorial chapter 4"))),
    sec(12, "4. The O(n) recursion, one event at a time", eq("A_i = \\sum_{j<i} e^{-\\beta(t_i - t_j)} = e^{-\\beta(t_i - t_{i-1})}\\,(1 + A_{i-1})"),
      h("div.hmd-controls", bSl.el), stepBtns, stepBox, h("p.hmd-note", "mu = 0.5, alpha = 0.6. Events at 2.5 and 2.55 sit close together: the second inherits almost all of the first's excitation plus one.")),
    sec(6, "5. Thinning (Lewis-Shedler)", eq("\\text{keep } s \\text{ with probability } \\lambda(s)/\\lambda_{\\max}"), h("div.hmd-controls", lSl.el), pThin,
      h("p.hmd-note", "A higher proposal rate wastes more proposals but stays exact; below max lambda(t) = 1.9 thinning would be biased.")),
    sec(6, "6. A power law is a mixture of exponentials", eq("(x+c)^{-(1+\\theta)} = \\frac{1}{\\Gamma(1+\\theta)}\\int_0^\\infty s^{\\theta} e^{-s(x+c)}\\,ds \\approx \\sum_m w_m e^{-s_m x}"),
      h("div.hmd-controls", hSl.el), pLap, h("p.hmd-note", "The trapezoidal rule on log s converges geometrically: the decay sums of each exponential are computed once, which made power-law fits 100x faster.")),
    sec(12, "7. Time rescaling and goodness of fit", eq("\\xi_i = \\Lambda(t_i) - \\Lambda(t_{i-1}) \\sim \\text{i.i.d. Exp}(1) \\text{ under the true model}"),
      h("p", "Out of sample, the research compares models by their log-likelihood per block with a Newey-West t-statistic (a Diebold-Mariano test on log scores), because Hawkes vs Poisson is a non-standard testing problem: under the null the decay is not identified."),
      h("p.hmd-note", h("a", { href: GH + "docs/tutorial/08_diagnostics.md", target: "_blank", rel: "noopener" }, "Tutorial chapter 8"), " · ",
        h("a", { href: GH + "docs/tutorial/README.md", target: "_blank", rel: "noopener" }, "all ten chapters")))));
  drawThin(); drawLap();
}
