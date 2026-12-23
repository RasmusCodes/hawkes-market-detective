/* Estimation: maximum likelihood, EM and diagnostics on the Simulator's latest path. */
import * as React from "react";
import { useEffect, useRef, useState } from "react";
import { type Obj, theme } from "../charts";
import { Plot } from "../components/plot";
import { Panel, Table } from "../components/ui";
import { type SimPath, state } from "../data";
import * as E from "../engine";
import { fmt } from "../format";

interface Fit {
  n: number; S: SimPath; x: number[]; T: number; f: E.ExpFit; pois: { mu: number; loglik: number }; em: E.EmStep[];
  al: number[]; be: number[]; z: number[][]; qH: { theo: number[]; emp: number[] }; qP: { theo: number[]; emp: number[] };
  kH: { D: number }; kP: { D: number }; R: number[][];
}

/** The latest simulated path; an exponential-kernel one is simulated from the Simulator's settings if needed. */
function currentPath(): SimPath {
  if (!state.sim || state.sim.params.family !== "exponential") {
    const p = { ...state.params, family: "exponential" as const };
    const s = E.simulateBranching(p.mu, E.expKernel(p.alpha, p.beta), p.T, p.seed, Math.min(p.T, 60));
    state.sim = { ...s, params: p };
  }
  return state.sim;
}

export function Estimation() {
  const [info, setInfo] = useState("");
  const [fit, setFit] = useState<Fit | null>(null);
  const runs = useRef(0);

  async function run(): Promise<void> {
    const S = currentPath(), P = S.params, x = S.times, T = P.T;
    if (x.length < 10) { setInfo("Too few events: raise mu, alpha or T on the Simulator tab."); return; }
    setInfo(`Fitting ${x.length} events on [0, ${T}) s ...`);
    await new Promise((r) => setTimeout(r, 10));
    const f = E.fitExp(x, T), pois = E.poissonFit(x, T);
    const em = E.emExp(x, T, 60, { mu: pois.mu * 0.5, alpha: 0.3, beta: f.beta * 3 });
    const al = E.linspace(Math.max(0.02, f.alpha - 0.3), Math.min(0.98, f.alpha + 0.3), 36);
    const be = E.linspace(Math.log(f.beta / 4), Math.log(f.beta * 4), 36).map(Math.exp);
    const z = be.map((b) => al.map((a) => E.loglikExp(x, T, f.mu, a, b) - f.loglik));
    const xiH = E.rescaledGaps(E.compensatorExp(x, x, f.mu, f.alpha, f.beta));
    const xiP = x.map((v, i) => pois.mu * (v - (i ? x[i - 1] : 0)));
    const R = E.responsibilities(x, f.mu, f.alpha, f.beta, 50);
    setInfo(`${x.length} events. Likelihood-ratio Hawkes vs Poisson: ${fmt(2 * (f.loglik - pois.loglik), 1)} (the decay is not identified under the Poisson null, so this is not chi-square: compare out of sample instead).`);
    setFit({ n: ++runs.current, S, x, T, f, pois, em, al, be, z, qH: E.qqExp(xiH), qP: E.qqExp(xiP), kH: E.ksExp(xiH), kP: E.ksExp(xiP), R });
  }

  useEffect(() => { void run(); }, []);

  const P = fit ? fit.S.params : null;
  return (
    <div className="hmd-grid">
      <Panel span={12} title="Maximum likelihood on the Simulator's latest path">
        <p>The exponential-kernel likelihood is concave in (mu, alpha) once the decay beta is fixed, so the fit solves that inner problem exactly (projected Newton) and searches beta on its profile likelihood. EM, an independent route, must reach the same optimum.</p>
        <button className="hmd-btn primary" type="button" onClick={() => void run()}>Fit the simulated path</button>
        <p className="hmd-note">{info}</p>
        <div>{fit && P ? (
          <Table key={fit.n} rows={[
            { p: "mu", truth: P.mu, est: fit.f.mu, se: fit.f.se.mu, pois: fit.pois.mu },
            { p: "alpha (branching ratio)", truth: P.alpha, est: fit.f.alpha, se: fit.f.se.alpha, pois: 0 },
            { p: "beta (decay)", truth: P.beta, est: fit.f.beta, se: fit.f.se.beta, pois: NaN },
            { p: "log-likelihood", truth: E.loglikExp(fit.x, fit.T, P.mu, P.alpha, P.beta), est: fit.f.loglik, se: NaN, pois: fit.pois.loglik },
          ]} columns={[{ key: "p", label: "parameter" }, { key: "truth", label: "truth", num: true, fmt: (v) => fmt(v, 3) },
            { key: "est", label: "Hawkes MLE", num: true, fmt: (v) => fmt(v, 3) }, { key: "se", label: "std. error", num: true, fmt: (v) => fmt(v, 3) },
            { key: "pois", label: "Poisson MLE", num: true, fmt: (v) => fmt(v, 3) }]} />
        ) : null}</div>
      </Panel>
      <Panel span={6} title="Profile log-likelihood in beta">
        <Plot deps={[fit]} fig={() => {
          if (!fit || !P) return null;
          const t = theme(), f = fit.f;
          return {
            traces: [
              { x: f.profile.beta, y: f.profile.loglik, mode: "lines+markers", name: "profile", line: { color: t.acc }, marker: { size: 4 } },
              { x: [f.beta], y: [f.loglik], mode: "markers", name: "MLE", marker: { color: t.bad, size: 10, symbol: "star" } },
              { x: [P.beta, P.beta], y: [Math.min(...f.profile.loglik.filter(isFinite)), f.loglik], mode: "lines", name: "true beta", line: { color: t.muted, dash: "dot" } },
            ],
            layout: { xaxis: { type: "log", title: { text: "beta" } }, yaxis: { title: { text: "max over (mu, alpha)" }, range: [f.loglik - 60, f.loglik + 5] } },
          };
        }} />
      </Panel>
      <Panel span={6} title="Expectation-maximisation, step by step">
        <Plot deps={[fit]} fig={() => {
          if (!fit) return null;
          const t = theme(), f = fit.f, em = fit.em;
          return {
            traces: [
              { x: em.map((e) => e.iter), y: em.map((e) => e.loglik), mode: "lines", name: "log-likelihood", line: { color: t.acc } },
              { x: em.map((e) => e.iter), y: em.map((e) => e.alpha), mode: "lines", name: "alpha", yaxis: "y2", line: { color: t.series[1] } },
              { x: [1, em.length], y: [f.loglik, f.loglik], mode: "lines", name: "MLE", line: { color: t.bad, dash: "dash" } },
            ],
            layout: { xaxis: { title: { text: "iteration" } }, yaxis: { title: { text: "log-likelihood" }, range: [f.loglik - 40, f.loglik + 3] },
              yaxis2: { title: { text: "alpha" }, overlaying: "y", side: "right", showgrid: false } },
          };
        }} />
      </Panel>
      <Panel span={7} title="Log-likelihood surface over (alpha, beta), mu at its MLE">
        <Plot tall deps={[fit]} fig={() => {
          if (!fit || !P) return null;
          const t = theme(), f = fit.f;
          return {
            traces: [
              { x: fit.al, y: fit.be, z: fit.z.map((r) => r.map((v) => Math.max(v, -60))), type: "contour", colorscale: [[0, t.bg], [1, t.acc]], contours: { coloring: "heatmap", showlabels: true, labelfont: { size: 9, color: t.ink } }, line: { width: 0.5 }, showscale: false, name: "log-lik" },
              { x: [f.alpha], y: [f.beta], mode: "markers", name: "MLE", marker: { color: t.bad, size: 11, symbol: "star" } },
              { x: [P.alpha], y: [P.beta], mode: "markers", name: "truth", marker: { color: t.ink, size: 10, symbol: "x" } },
            ],
            layout: { xaxis: { title: { text: "alpha" } }, yaxis: { title: { text: "beta" }, type: "log" } },
          };
        }} />
      </Panel>
      <Panel span={5} title="Time-rescaled gaps vs Exp(1)">
        <Plot deps={[fit]} fig={() => {
          if (!fit) return null;
          const t = theme(), { qH, qP, kH, kP } = fit;
          return {
            traces: [
              { x: qP.theo, y: qP.emp, mode: "markers", name: `Poisson (KS D ${fmt(kP.D, 3)})`, marker: { color: t.bad, size: 5 } },
              { x: qH.theo, y: qH.emp, mode: "markers", name: `Hawkes (KS D ${fmt(kH.D, 3)})`, marker: { color: t.acc, size: 5 } },
              { x: [0, 5], y: [0, 5], mode: "lines", name: "Exp(1)", line: { color: t.muted, dash: "dash" } },
            ],
            layout: { xaxis: { title: { text: "Exp(1) quantile" } }, yaxis: { title: { text: "rescaled gap quantile" } } },
          };
        }} />
        <p className="hmd-note">If the model is right, Lambda(t_i) - Lambda(t_{"{i-1}"}) are i.i.d. Exp(1): points on the diagonal. Poisson leaves the clustering in the residuals.</p>
      </Panel>
      <Panel span={12} title="E-step: who triggered whom? (first 50 events)">
        <Plot tall deps={[fit]} fig={() => {
          if (!fit) return null;
          const t = theme(), R = fit.R, S = fit.S;
          const tr: Obj[] = [{ z: R, type: "heatmap", colorscale: [[0, t.bg], [1, t.acc]], showscale: true, name: "p_ij", hovertemplate: "event %{y}, parent %{x}: %{z:.2f}<extra></extra>" }];
          if (S.parent) {
            const n = R.length;
            tr.push({ x: S.parent.slice(0, n).map((p, i) => (p >= 0 ? p : i)), y: Array.from({ length: n }, (_, i) => i), mode: "markers", type: "scatter", name: "true parent (diagonal = immigrant)", marker: { symbol: "x", color: t.bad, size: 7 } });
          }
          return { traces: tr, layout: { xaxis: { title: { text: "j (candidate parent)" } }, yaxis: { title: { text: "i (event)" }, autorange: "reversed" } } };
        }} />
        <p className="hmd-note">Row i: probability that event i was an immigrant (diagonal) or a child of event j. Crosses mark the true parents of the simulated path.</p>
      </Panel>
    </div>
  );
}
