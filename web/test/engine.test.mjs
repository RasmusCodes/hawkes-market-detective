// Parity of the browser engine with the Python engine (golden values from scripts/export_web.py).
import * as E from "../app/engine.js";

const close = (a, b, rtol, atol = 0) => Math.abs(a - b) <= atol + rtol * Math.abs(b);

/** @param {any} G golden.json */
export function runTests(G) {
  const out = [];
  const check = (name, ok, detail = "") => out.push({ name, ok: !!ok, detail });
  const t = G.events;
  const S = E.decaySums(t, t, 2.0);
  check("decay sums equal Python", G.decay_sums_beta2.every((v, i) => close(S[i], v, 1e-10, 1e-14)));
  const ll = E.loglikExp(t, G.T, G.mu, G.alpha, G.beta);
  check("exponential log-likelihood", close(ll, G.loglik_true, 1e-11), `${ll} vs ${G.loglik_true}`);
  const lam = E.intensityExp(t, G.intensity_grid, G.mu, G.alpha, G.beta);
  check("intensity on a grid", G.intensity_true.every((v, i) => close(lam[i], v, 1e-10)));
  const comp = E.compensatorExp(t, G.intensity_grid, G.mu, G.alpha, G.beta);
  check("compensator", G.compensator_true.every((v, i) => close(comp[i], v, 1e-10, 1e-12)));
  const pl = G.powerlaw;
  const lpl = E.intensityPowerLaw(t, G.intensity_grid, G.mu, pl.alpha, pl.c, pl.theta);
  check("power-law intensity", pl.intensity.every((v, i) => close(lpl[i], v, 1e-10)));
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
  return out;
}
