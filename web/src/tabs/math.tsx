/* Math: the formulas behind the engine, with three small interactive demonstrations. */
import * as React from "react";
import { useState } from "react";
import { theme } from "../charts";
import { Plot, Tex } from "../components/plot";
import { Ext, Panel, Slider, Table } from "../components/ui";
import * as E from "../engine";
import { fmt } from "../format";
import { GH } from "./overview";

const EV = [0.4, 0.9, 1.0, 2.3, 2.5, 2.55, 4.0, 4.2];

/** log Gamma via Lanczos. */
function lgamma(z: number): number {
  const g = 7, p = [0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059, 12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
  z -= 1; let a = p[0]; const tt = z + g + 0.5; for (let i = 1; i < 9; i++) a += p[i] / (z + i);
  return 0.5 * Math.log(2 * Math.PI) + (z + 0.5) * Math.log(tt) - tt + Math.log(a);
}

export function MathTab() {
  const [beta, setBeta] = useState(1.5);
  const [step, setStep] = useState(0);
  const [lmax, setLmax] = useState(2.2);
  const [hstep, setHstep] = useState(0.5);

  // 1. recursion stepper
  const rows: Record<string, number | boolean>[] = [];
  let A = 0;
  EV.forEach((t, i) => {
    const dt = i ? t - EV[i - 1] : NaN, decay = i ? Math.exp(-beta * dt) : NaN;
    if (i) A = decay * (1 + A);
    rows.push({ i: i + 1, t, dt, decay, A, lam: 0.5 + 0.6 * beta * A, cur: i === step });
  });

  return (
    <div className="hmd-grid">
      <Panel span={12} title="1. Conditional intensity and likelihood">
        <p>A point process is described by its intensity given the past. Hawkes: every event adds a kernel bump.</p>
        <Tex src={"\\lambda(t) = \\mu(t) + \\sum_{t_j < t} \\alpha f(t - t_j), \\qquad \\ell = \\sum_i \\log \\lambda(t_i) - \\int_0^T \\lambda(s)\\,ds"} />
        <p>The first term rewards intensity where events happened; the integral (the compensator) penalises intensity where nothing happened.</p>
        <p className="hmd-note"><Ext href={GH + "docs/tutorial/02_likelihood.md"}>Derivation (tutorial chapter 2)</Ext></p>
      </Panel>
      <Panel span={6} title="2. Branching ratio and stationarity">
        <Tex src={"n = \\int_0^\\infty \\phi(t)\\,dt = \\alpha, \\qquad \\bar\\lambda = \\frac{\\mu}{1 - n}, \\qquad \\text{cluster size} = \\frac{1}{1-n}"} />
        <p>Each event has on average n direct children. n is the share of events that are triggered by other events; n ≥ 1 explodes. With D types the branching matrix G must have spectral radius below 1, and the mean rates are (I - G)^{"{-1}"} mu.</p>
        <p className="hmd-note"><Ext href={GH + "docs/tutorial/03_hawkes.md"}>Tutorial chapter 3</Ext></p>
      </Panel>
      <Panel span={6} title="3. Concave estimation">
        <Tex src={"\\ell(\\vartheta) = \\sum_i \\log(x_i^\\top \\vartheta) - c^\\top \\vartheta, \\qquad H = -X^\\top \\mathrm{diag}(1/\\lambda^2) X \\preceq 0"} />
        <p>For a fixed decay, every model here (Poisson, Hawkes, multivariate, histogram kernels) has an intensity linear in non-negative parameters, so the likelihood is concave: a projected Newton method finds the unique optimum; EM attributes each event to its likely parent and climbs monotonically.</p>
        <p className="hmd-note"><Ext href={GH + "docs/tutorial/04_estimation.md"}>Tutorial chapter 4</Ext></p>
      </Panel>
      <Panel span={12} title="4. The O(n) recursion, one event at a time">
        <Tex src={"A_i = \\sum_{j<i} e^{-\\beta(t_i - t_j)} = e^{-\\beta(t_i - t_{i-1})}\\,(1 + A_{i-1})"} />
        <div className="hmd-controls"><Slider label="beta" min={0.2} max={5} step={0.1} value={beta} onInput={setBeta} digits={1} /></div>
        <div style={{ display: "flex", gap: "6px", margin: "8px 0" }}>
          <button className="hmd-btn" type="button" onClick={() => setStep((s) => Math.max(0, s - 1))}>◀ back</button>
          <button className="hmd-btn primary" type="button" onClick={() => setStep((s) => Math.min(EV.length - 1, s + 1))}>next event ▶</button>
        </div>
        <div className="hmd-steps">
          <Table rows={rows.slice(0, step + 1)} columns={[
            { key: "i", label: "i", num: true }, { key: "t", label: "t_i", num: true, fmt: (v) => fmt(v, 2) },
            { key: "dt", label: "t_i - t_{i-1}", num: true, fmt: (v) => fmt(v, 3) }, { key: "decay", label: "e^{-beta dt}", num: true, fmt: (v) => fmt(v, 4) },
            { key: "A", label: "A_i = e^{-beta dt}(1 + A_{i-1})", num: true, fmt: (v) => fmt(v, 4) },
            { key: "lam", label: "lambda(t_i) = mu + alpha beta A_i", num: true, fmt: (v) => fmt(v, 4) }]} />
        </div>
        <p className="hmd-note">mu = 0.5, alpha = 0.6. Events at 2.5 and 2.55 sit close together: the second inherits almost all of the first's excitation plus one.</p>
      </Panel>
      <Panel span={6} title="5. Thinning (Lewis-Shedler)">
        <Tex src={"\\text{keep } s \\text{ with probability } \\lambda(s)/\\lambda_{\\max}"} />
        <div className="hmd-controls"><Slider label="proposal rate lambda_max" min={1.9} max={6} step={0.1} value={lmax} onInput={setLmax} digits={1} /></div>
        <Plot deps={[lmax]} fig={() => {
          const t = theme();
          const rate = (s: number): number => 1 + 0.9 * Math.sin((2 * Math.PI * s) / 10);
          const rng = E.makeRng(5);
          const cand: { s: number; u: number }[] = [];
          let s = 0;
          while (true) { s += rng.exponential(lmax); if (s > 30) break; cand.push({ s, u: rng.random() * lmax }); }
          const acc = cand.filter((c) => c.u < rate(c.s)), rej = cand.filter((c) => c.u >= rate(c.s));
          const g = E.linspace(0, 30, 300);
          return {
            traces: [
              { x: g, y: g.map(rate), mode: "lines", name: "lambda(t)", line: { color: t.acc } },
              { x: [0, 30], y: [lmax, lmax], mode: "lines", name: "proposal rate", line: { color: t.muted, dash: "dash" } },
              { x: acc.map((c) => c.s), y: acc.map((c) => c.u), mode: "markers", name: `kept ${acc.length}`, marker: { color: t.acc, size: 6 } },
              { x: rej.map((c) => c.s), y: rej.map((c) => c.u), mode: "markers", name: `rejected ${rej.length}`, marker: { color: t.bad, size: 6, symbol: "circle-open" } },
            ],
            layout: { xaxis: { title: { text: "time" } }, yaxis: { title: { text: "u x proposal rate" } } },
          };
        }} />
        <p className="hmd-note">A higher proposal rate wastes more proposals but stays exact; below max lambda(t) = 1.9 thinning would be biased.</p>
      </Panel>
      <Panel span={6} title="6. A power law is a mixture of exponentials">
        <Tex src={"(x+c)^{-(1+\\theta)} = \\frac{1}{\\Gamma(1+\\theta)}\\int_0^\\infty s^{\\theta} e^{-s(x+c)}\\,ds \\approx \\sum_m w_m e^{-s_m x}"} />
        <div className="hmd-controls"><Slider label="trapezoid step h (log s)" min={0.2} max={2} step={0.05} value={hstep} onInput={setHstep} digits={2} /></div>
        <Plot deps={[hstep]} fig={() => {
          const t = theme();
          const c = 0.05, th = 0.4;
          const us: number[] = []; for (let u = Math.log(1e-6); u <= Math.log(1e5); u += hstep) us.push(u);
          const w = us.map((u) => Math.exp(Math.log(th) + th * Math.log(c) - lgamma(1 + th) + (th + 1) * u - Math.exp(u) * c + Math.log(hstep)));
          const xs = E.linspace(-3, 3, 120).map((v) => Math.pow(10, v));
          const exact = xs.map((x) => th * Math.pow(c, th) * Math.pow(x + c, -1 - th));
          const approx = xs.map((x) => us.reduce((s, u, i) => s + w[i] * Math.exp(-Math.exp(u) * x), 0));
          const err = xs.map((x, i) => Math.abs(approx[i] - exact[i]) / exact[i]);
          return {
            traces: [
              { x: xs, y: exact, mode: "lines", name: "Lomax density", line: { color: t.series[1], width: 4 }, opacity: 0.5 },
              { x: xs, y: approx, mode: "lines", name: `${us.length} exponentials`, line: { color: t.ink, dash: "dash" } },
              { x: xs, y: err, mode: "lines", name: "relative error (right axis)", yaxis: "y2", line: { color: t.bad, width: 1 } },
            ],
            layout: { xaxis: { type: "log", title: { text: "lag" } }, yaxis: { type: "log", title: { text: "density" } },
              yaxis2: { type: "log", overlaying: "y", side: "right", showgrid: false, title: { text: "relative error" } } },
          };
        }} />
        <p className="hmd-note">The trapezoidal rule on log s converges geometrically: the decay sums of each exponential are computed once, which made power-law fits 100x faster.</p>
      </Panel>
      <Panel span={12} title="7. Time rescaling and goodness of fit">
        <Tex src={"\\xi_i = \\Lambda(t_i) - \\Lambda(t_{i-1}) \\sim \\text{i.i.d. Exp}(1) \\text{ under the true model}"} />
        <p>Out of sample, the research compares models by their log-likelihood per block with a Newey-West t-statistic (a Diebold-Mariano test on log scores), because Hawkes vs Poisson is a non-standard testing problem: under the null the decay is not identified.</p>
        <p className="hmd-note"><Ext href={GH + "docs/tutorial/08_diagnostics.md"}>Tutorial chapter 8</Ext>{" · "}<Ext href={GH + "docs/tutorial/README.md"}>all ten chapters</Ext></p>
      </Panel>
    </div>
  );
}
