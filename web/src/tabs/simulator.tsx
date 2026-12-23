/* Simulator: simulate a Hawkes process in the browser (branching or Ogata thinning). */
import * as React from "react";
import { useEffect, useRef, useState } from "react";
import { theme } from "../charts";
import { Plot } from "../components/plot";
import { Kpi, Panel, Segmented, Slider } from "../components/ui";
import { type Family, type Method, type SimParams, type SimPath, state } from "../data";
import * as E from "../engine";
import { fmt, int, pct } from "../format";

interface SimOut { sim: SimPath; P: SimParams; grid: number[]; lam: number[]; comp: number[]; stat: number }

/** Simulate with the given parameters and store the path for the Estimation and Alerts tabs. */
function simulate(P: SimParams): SimOut {
  const k = P.family === "exponential" ? E.expKernel(P.alpha, P.beta) : E.powerLawKernel(P.alpha, P.c, P.theta);
  let sim: SimPath;
  if (P.method === "branching") sim = { ...E.simulateBranching(P.mu, k, P.T, P.seed, Math.min(P.T, 60)), params: { ...P } };
  else { const o = E.simulateOgata(P.mu, k, P.T, P.seed); sim = { times: o.times, trace: o.trace, params: { ...P } }; }
  state.sim = sim;
  const times = sim.times;
  const grid = E.linspace(0, P.T, 900);
  const lam = P.family === "exponential" ? E.intensityExp(times, grid, P.mu, P.alpha, P.beta) : E.intensityPowerLaw(times, grid, P.mu, P.alpha, P.c, P.theta);
  const comp = P.family === "exponential" ? E.compensatorExp(times, grid, P.mu, P.alpha, P.beta) : E.compensatorPowerLaw(times, grid, P.mu, P.alpha, P.c, P.theta);
  return { sim, P: { ...P }, grid, lam, comp, stat: P.alpha < 1 ? P.mu / (1 - P.alpha) : NaN };
}

export function Simulator() {
  const [P, setP] = useState<SimParams>(() => ({ ...state.params }));
  const set = (patch: Partial<SimParams>): void => { Object.assign(state.params, patch); setP({ ...state.params }); };
  const [out, setOut] = useState<SimOut | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const first = useRef(true);

  useEffect(() => {
    const run = (): void => {
      try { setOut(simulate(P)); setErr(null); } catch (e) { setErr(String((e as Error).message || e)); }
    };
    if (first.current) { first.current = false; run(); return; }
    const timer = window.setTimeout(run, 120);
    return () => clearTimeout(timer);
  }, [P]);

  const sliders = [
    <Slider key="mu" label="mu (baseline / s)" min={0.05} max={3} step={0.05} value={P.mu} onInput={(v) => set({ mu: v })} />,
    <Slider key="alpha" label="alpha (branching ratio)" min={0} max={0.95} step={0.01} value={P.alpha} onInput={(v) => set({ alpha: v })} />,
  ];
  if (P.family === "exponential") sliders.push(<Slider key="beta" label="beta (decay / s)" min={0.1} max={20} step={0.1} value={P.beta} onInput={(v) => set({ beta: v })} digits={1} />);
  else sliders.push(<Slider key="c" label="c (onset, s)" min={0.01} max={2} step={0.01} value={P.c} onInput={(v) => set({ c: v })} />,
    <Slider key="theta" label="theta (tail)" min={0.2} max={3} step={0.05} value={P.theta} onInput={(v) => set({ theta: v })} />);
  sliders.push(<Slider key="T" label="T (horizon, s)" min={50} max={2000} step={10} value={P.T} onInput={(v) => set({ T: v })} digits={0} />,
    <Slider key="seed" label="seed" min={1} max={999} step={1} value={P.seed} onInput={(v) => set({ seed: v })} digits={0} />);

  // KPIs and the branching / thinning summaries of the latest path
  const kpis: React.ReactNode[] = [];
  let sizes: number[] = [];
  if (out) {
    const { sim, P: Q, stat } = out, n = sim.times.length;
    kpis.push(<Kpi key="n" v={int(n)} l="events" />, <Kpi key="r" v={fmt(n / Q.T, 3)} l="observed rate" />, <Kpi key="th" v={fmt(stat, 3)} l="theory mu/(1-alpha)" />);
    if (Q.method === "branching" && sim.cluster && sim.parent) {
      const m = new Map<number, number>();
      sim.cluster.forEach((c) => m.set(c, (m.get(c) || 0) + 1));
      sizes = [...m.values()];
      const imm = sim.parent.filter((p) => p < 0).length;
      kpis.push(<Kpi key="imm" v={pct(imm / Math.max(n, 1))} l={`immigrant share (theory ${pct(1 - Q.alpha)})`} />,
        <Kpi key="cs" v={fmt(sizes.reduce((a, b) => a + b, 0) / Math.max(sizes.length, 1))} l={`mean cluster size (theory ${fmt(1 / (1 - Q.alpha))})`} />,
        <Kpi key="lc" v={int(Math.max(...sizes, 0))} l="largest cluster" />);
    } else if (sim.trace) {
      const tr = sim.trace, acc = tr.accepted.filter(Boolean).length;
      kpis.push(<Kpi key="pr" v={int(tr.t.length)} l="proposals" />, <Kpi key="ar" v={pct(acc / Math.max(tr.t.length, 1))} l="acceptance rate" />);
    }
  }
  const branching = !!out && out.P.method === "branching";

  return (
    <div className="hmd-grid">
      <Panel span={12} title="Simulate a Hawkes process">
        <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", marginBottom: "10px" }}>
          <Segmented<Family> options={[["exponential", "Exponential"], ["power_law", "Power law"]]} value={P.family} onChange={(v) => set({ family: v })} />
          <Segmented<Method> options={[["branching", "Branching"], ["ogata", "Ogata thinning"]]} value={P.method} onChange={(v) => set({ method: v })} />
        </div>
        <div className="hmd-controls">{sliders}</div>
        <p className="hmd-note">Branching: immigrants arrive at rate mu, every event has Poisson(alpha) children at delays drawn from the kernel. Ogata: propose at the current intensity, accept with probability lambda(s)/bound; both give the same process.</p>
      </Panel>
      <Panel span={12} title="Conditional intensity and events">
        <Plot tall deps={[out]} fig={() => {
          if (!out) return null;
          const t = theme(), { grid, lam, P: Q, stat } = out, times = out.sim.times;
          return {
            traces: [
              { x: grid, y: lam, type: "scatter", mode: "lines", name: "lambda(t)", line: { color: t.acc, width: 1.3 } },
              { x: [0, Q.T], y: [Q.mu, Q.mu], mode: "lines", name: "baseline mu", line: { color: t.muted, dash: "dash", width: 1 } },
              { x: [0, Q.T], y: [stat, stat], mode: "lines", name: "stationary mean mu/(1-alpha)", line: { color: t.series[1], dash: "dot", width: 1.2 } },
              { x: times, y: times.map(() => 0), mode: "markers", name: "events", marker: { symbol: "line-ns-open", size: 9, color: t.ink } },
            ],
            layout: { xaxis: { title: { text: "time (s)" } }, yaxis: { title: { text: "events per second" }, rangemode: "tozero" } },
          };
        }} />
        <div className="hmd-kpis">{err ? <div className="hmd-err">{err}</div> : kpis}</div>
      </Panel>
      <Panel span={6} title="Counting process vs compensator">
        <Plot deps={[out]} fig={() => {
          if (!out) return null;
          const t = theme(), { grid, comp } = out, times = out.sim.times;
          let j = 0;
          const N = grid.map((g) => { while (j < times.length && times[j] <= g) j++; return j; });
          return {
            traces: [
              { x: grid, y: N, mode: "lines", name: "N(t)", line: { color: t.ink, shape: "hv", width: 1 } },
              { x: grid, y: comp, mode: "lines", name: "Lambda(t)", line: { color: t.acc, width: 1.5 } },
            ],
            layout: { xaxis: { title: { text: "time (s)" } }, yaxis: { title: { text: "count" } } },
          };
        }} />
        <p className="hmd-note">N(t) - Lambda(t) is a martingale: the compensator is the model's running forecast of the count.</p>
      </Panel>
      <Panel span={6} title="Family tree / thinning trace">
        <Plot deps={[out]} fig={() => {
          if (!out) return null;
          const t = theme(), sim = out.sim, times = sim.times;
          if (out.P.method === "branching" && sim.parent && sim.generation && sim.cluster) {
            const parent = sim.parent, gen = sim.generation, cl = sim.cluster;
            const lim = Math.min(times.length, 500);
            const xs: (number | null)[] = [], ys: (number | null)[] = [];
            for (let i = 0; i < lim; i++) if (parent[i] >= 0 && parent[i] < lim) { xs.push(times[parent[i]], times[i], null); ys.push(gen[parent[i]], gen[i], null); }
            return {
              traces: [
                { x: xs, y: ys, mode: "lines", name: "parent → child", line: { color: t.rule, width: 1 }, hoverinfo: "skip" },
                { x: times.slice(0, lim), y: gen.slice(0, lim), mode: "markers", name: "events", marker: { size: 6, color: cl.slice(0, lim).map((c) => t.series[c % t.series.length]) } },
              ],
              layout: { xaxis: { title: { text: "time (s), first 500 events" } }, yaxis: { title: { text: "generation" } }, showlegend: false },
            };
          }
          const tr = sim.trace;
          if (!tr) return null;
          const lim = Math.min(tr.t.length, 600);
          const idx = Array.from({ length: lim }, (_, i) => i);
          const yes = idx.filter((i) => tr.accepted[i]), no = idx.filter((i) => !tr.accepted[i]);
          return {
            traces: [
              { x: idx.map((i) => tr.t[i]), y: idx.map((i) => tr.bound[i]), mode: "lines", name: "bound", line: { color: t.muted, shape: "vh", width: 1 } },
              { x: yes.map((i) => tr.t[i]), y: yes.map((i) => tr.lam[i]), mode: "markers", name: "accepted", marker: { color: t.acc, size: 6 } },
              { x: no.map((i) => tr.t[i]), y: no.map((i) => tr.lam[i]), mode: "markers", name: "rejected", marker: { color: t.bad, size: 6, symbol: "circle-open" } },
            ],
            layout: { xaxis: { title: { text: "time (s), first 600 proposals" } }, yaxis: { title: { text: "intensity" } } },
          };
        }} />
      </Panel>
      <Panel span={12} title="Cluster sizes vs the Borel distribution">
        {out && !branching ? <div className="hmd-plot"><p className="hmd-note">Switch to branching simulation to see cluster sizes.</p></div> : (
          <Plot deps={[out]} fig={() => {
            if (!out) return null;
            const t = theme(), maxK = 12, counts = new Array<number>(maxK + 1).fill(0);
            sizes.forEach((s) => { if (s <= maxK) counts[s]++; });
            const ks = Array.from({ length: maxK }, (_, i) => i + 1);
            return {
              traces: [
                { x: ks, y: ks.map((k) => counts[k] / Math.max(sizes.length, 1)), type: "bar", name: "simulated", marker: { color: t.acc, opacity: 0.7 } },
                { x: ks, y: ks.map((k) => E.borelPmf(k, out.P.alpha)), mode: "markers+lines", name: "Borel(alpha)", line: { color: t.series[1] } },
              ],
              layout: { xaxis: { title: { text: "cluster size" }, dtick: 1 }, yaxis: { title: { text: "share of clusters" } } },
            };
          }} />
        )}
        <p className="hmd-note">With Poisson(alpha) offspring, cluster sizes follow P(S = k) = e^{"{-alpha k}"} (alpha k)^{"{k-1}"} / k!, mean 1/(1 - alpha), whatever the kernel shape.</p>
      </Panel>
    </div>
  );
}
