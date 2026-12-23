/* Parity of the TypeScript engine with the Python engine (golden values from scripts/export_web.py).
   Run: python scripts/build_web.py --test */
import * as E from "../src/engine";
import { check, close, golden as G, test } from "./harness";

test("engine parity", () => {
  const t: number[] = G.events;
  const S = E.decaySums(t, t, 2.0);
  check("decay sums equal Python", (G.decay_sums_beta2 as number[]).every((v, i) => close(S[i], v, 1e-10, 1e-14)));
  const ll = E.loglikExp(t, G.T, G.mu, G.alpha, G.beta);
  check("exponential log-likelihood", close(ll, G.loglik_true, 1e-11), `${ll} vs ${G.loglik_true}`);
  const lam = E.intensityExp(t, G.intensity_grid, G.mu, G.alpha, G.beta);
  check("intensity on a grid", (G.intensity_true as number[]).every((v, i) => close(lam[i], v, 1e-10)));
  const comp = E.compensatorExp(t, G.intensity_grid, G.mu, G.alpha, G.beta);
  check("compensator", (G.compensator_true as number[]).every((v, i) => close(comp[i], v, 1e-10, 1e-12)));
  const pl = G.powerlaw;
  const lpl = E.intensityPowerLaw(t, G.intensity_grid, G.mu, pl.alpha, pl.c, pl.theta);
  check("power-law intensity", (pl.intensity as number[]).every((v, i) => close(lpl[i], v, 1e-10)));
  const llpl = E.loglikPowerLaw(t, G.T, G.mu, pl.alpha, pl.c, pl.theta);
  check("power-law log-likelihood", close(llpl, pl.loglik, 1e-10), `${llpl} vs ${pl.loglik}`);
  const f = E.fitExp(t, G.T);
  check("MLE log-likelihood matches Python", close(f.loglik, G.fit.loglik, 1e-7), `${f.loglik} vs ${G.fit.loglik}`);
  check("MLE parameters match Python", close(f.mu, G.fit.mu, 2e-3) && close(f.alpha, G.fit.alpha, 2e-3) && close(f.beta, G.fit.beta, 5e-3),
    `mu ${f.mu} alpha ${f.alpha} beta ${f.beta}`);
  check("Poisson log-likelihood", close(E.poissonFit(t, G.T).loglik, G.poisson_loglik, 1e-12));
  const xi = E.rescaledGaps(E.compensatorExp(t, t, G.fit.mu, G.fit.alpha, G.fit.beta));
  check("KS statistic of rescaled gaps", close(E.ksExp(xi).D, G.ks_D_fit, 1e-6), `${E.ksExp(xi).D} vs ${G.ks_D_fit}`);
  const em = E.emExp(t, G.T, 300, { mu: 0.4, alpha: 0.5, beta: 1.5 });
  const mono = em.every((h, i) => i === 0 || h.loglik >= em[i - 1].loglik - 1e-7);
  check("EM is monotone", mono);
  check("EM reaches the MLE", close(em[em.length - 1].loglik, G.fit.loglik, 1e-5), `${em[em.length - 1].loglik}`);
  // simulation sanity: mean rate of a long branching path ~ mu / (1 - alpha)
  const sim = E.simulateBranching(1.0, E.expKernel(0.5, 3.0), 20000, 7, 100);
  check("simulated rate ~ mu/(1-alpha)", close(sim.times.length / 20000, 2.0, 0.05), `${sim.times.length / 20000}`);
  const og = E.simulateOgata(1.0, E.expKernel(0.5, 3.0), 5000, 9);
  check("Ogata rate ~ mu/(1-alpha)", close(og.times.length / 5000, 2.0, 0.08), `${og.times.length / 5000}`);
});

/** Mean event count of Ogata thinning minus that of the branching simulator, in standard errors (seeded paths). */
function countGap(mu: number, kernel: E.Kernel, T: number, paths: number): { z: number; detail: string } {
  const stats = (xs: number[]): { m: number; v: number } => {
    const m = xs.reduce((a, b) => a + b, 0) / xs.length;
    return { m, v: xs.reduce((a, b) => a + (b - m) * (b - m), 0) / (xs.length - 1) };
  };
  const og: number[] = [], br: number[] = [];
  for (let i = 1; i <= paths; i++) {
    og.push(E.simulateOgata(mu, kernel, T, i).times.length);
    br.push(E.simulateBranching(mu, kernel, T, 1000 + i).times.length);
  }
  const a = stats(og), b = stats(br);
  const z = (a.m - b.m) / Math.sqrt(a.v / paths + b.v / paths);
  return { z, detail: `Ogata ${a.m.toFixed(2)} vs branching ${b.m.toFixed(2)} events per path, z = ${z.toFixed(2)}` };
}

test("Ogata thinning, power-law kernel", () => {
  // The thinning bound just after an event must include that event's full jump phi(0+). Both simulators start from
  // an empty history, so their mean counts must agree (within 3.5 standard errors over a few hundred paths).
  const kernel = E.powerLawKernel(0.6, 0.2, 1.2);
  const dense = countGap(0.6, kernel, 200, 200);
  check("Ogata power-law mean count ~ branching (Simulator defaults, T = 200)", Math.abs(dense.z) <= 3.5, dense.detail);
  // Long sparse paths: past t = 2^14 = 16384 s, t + 1e-12 rounds back to t, which is where an offset-based bound
  // loses the newest event's jump (that bias gave z of about -19 here).
  const long = countGap(0.0005, kernel, 50000, 300);
  check("Ogata power-law mean count ~ branching past t = 16384 (T = 50000)", Math.abs(long.z) <= 3.5, long.detail);
});
