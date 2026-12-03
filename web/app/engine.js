// @ts-check
/**
 * Hawkes Market Detective - browser engine.
 * A JavaScript port of the core of src/hawkes_detective (univariate exponential and power-law Hawkes processes):
 * seeded simulation, decay sums, likelihood, profile maximum likelihood, EM, time-rescaling diagnostics.
 * Checked against values computed in Python (web/data/golden.json) by web/test/engine.test.mjs.
 */

/** xoshiro128** seeded PRNG with exponential and Poisson draws. @param {number} seed */
export function makeRng(seed) {
  let s0 = 0x9e3779b9 ^ seed, s1 = 0x243f6a88 ^ (seed * 7 + 1), s2 = 0xb7e15162 ^ (seed * 13 + 3), s3 = 0x7f4a7c15 ^ (seed * 31 + 5);
  const rotl = (x, k) => (x << k) | (x >>> (32 - k));
  function next() {
    const r = Math.imul(rotl(Math.imul(s1, 5), 7), 9);
    const t = s1 << 9;
    s2 ^= s0; s3 ^= s1; s1 ^= s2; s0 ^= s3; s2 ^= t; s3 = rotl(s3, 11);
    return (r >>> 0) / 4294967296;
  }
  for (let i = 0; i < 20; i++) next();
  const random = () => { let u = next(); while (u === 0) u = next(); return u; };
  return {
    random,
    exponential: (rate) => -Math.log(random()) / rate,
    poisson(lam) {
      if (lam <= 0) return 0;
      if (lam < 30) { const L = Math.exp(-lam); let k = 0, p = 1; do { k++; p *= random(); } while (p > L); return k - 1; }
      // normal approximation for large means (only used for immigrant counts)
      const u1 = random(), u2 = random();
      return Math.max(0, Math.round(lam + Math.sqrt(lam) * Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2)));
    },
  };
}

/** Kernel objects: phi(t) = alpha * density(t). */
export function expKernel(alpha, beta) {
  return {
    family: "exponential", alpha, beta,
    density: (t) => (t > 0 ? beta * Math.exp(-beta * t) : 0),
    cdf: (t) => (t > 0 ? -Math.expm1(-beta * t) : 0),
    sample: (rng) => rng.exponential(beta),
    meanLag: () => 1 / beta,
  };
}

export function powerLawKernel(alpha, c, theta) {
  return {
    family: "power_law", alpha, c, theta,
    density: (t) => (t > 0 ? theta * Math.pow(c, theta) * Math.pow(t + c, -1 - theta) : 0),
    cdf: (t) => (t > 0 ? -Math.expm1(-theta * Math.log1p(t / c)) : 0),
    sample: (rng) => c * Math.expm1(-Math.log(rng.random()) / theta),
    meanLag: () => (theta > 1 ? c / (theta - 1) : Infinity),
  };
}

/** Cluster (branching) simulation on [0, T) with burn-in. Returns sorted times, parent index, generation, cluster id. */
export function simulateBranching(mu, kernel, T, seed, burnIn = 0, maxEvents = 200000) {
  if (kernel.alpha >= 1) throw new Error("branching ratio must be < 1");
  const rng = makeRng(seed);
  const start = -burnIn;
  /** @type {{t:number,p:number,g:number}[]} */
  const ev = [];
  let t = start;
  while (true) { t += rng.exponential(mu); if (t >= T) break; ev.push({ t, p: -1, g: 0 }); }
  let gen = ev.map((_, i) => i);
  let g = 0;
  while (gen.length) {
    g++;
    const next = [];
    for (const i of gen) {
      const k = rng.poisson(kernel.alpha);
      for (let j = 0; j < k; j++) {
        const ct = ev[i].t + kernel.sample(rng);
        if (ct < T) { ev.push({ t: ct, p: i, g }); next.push(ev.length - 1); }
      }
    }
    if (ev.length > maxEvents) throw new Error("too many events");
    gen = next;
  }
  const order = ev.map((_, i) => i).sort((a, b) => ev[a].t - ev[b].t);
  const rank = new Int32Array(ev.length);
  order.forEach((o, r) => { rank[o] = r; });
  const keep = order.filter((o) => ev[o].t >= 0);
  const newIndex = new Map();
  keep.forEach((o, i) => newIndex.set(o, i));
  const times = keep.map((o) => ev[o].t);
  const parent = keep.map((o) => (ev[o].p >= 0 && newIndex.has(ev[o].p) ? /** @type {number} */ (newIndex.get(ev[o].p)) : -1));
  const generation = keep.map((o) => ev[o].g);
  const cluster = parent.map((_, i) => i);
  for (let i = 0; i < parent.length; i++) if (parent[i] >= 0) cluster[i] = cluster[parent[i]];
  return { times, parent, generation, cluster };
}

/** Ogata thinning for a non-increasing kernel; records every proposal. */
export function simulateOgata(mu, kernel, T, seed, maxEvents = 100000) {
  const rng = makeRng(seed);
  const times = [];
  const trace = { t: [], bound: [], lam: [], accepted: [] };
  const isExp = kernel.family === "exponential";
  let t = 0, excite = 0;
  const excitation = (s) => {
    if (isExp) return excite * Math.exp(-kernel.beta * (s - t));
    let v = 0;
    for (let j = times.length - 1; j >= 0; j--) v += kernel.alpha * kernel.density(s - times[j]);
    return v;
  };
  while (true) {
    const bound = mu + (isExp ? excite : excitation(t + 1e-12));
    const s = t + rng.exponential(bound);
    if (s >= T) break;
    const ex = excitation(s);
    const lam = mu + ex;
    const acc = rng.random() * bound <= lam;
    trace.t.push(s); trace.bound.push(bound); trace.lam.push(lam); trace.accepted.push(acc);
    if (isExp) excite = ex;
    t = s;
    if (acc) {
      times.push(s);
      if (isExp) excite += kernel.alpha * kernel.beta;
      if (times.length > maxEvents) throw new Error("too many events");
    }
  }
  return { times, trace };
}

/** S(q) = sum_{t_j < q} exp(-beta (q - t_j)) for sorted times and sorted queries (strict inequality, ties excluded). */
export function decaySums(times, query, beta) {
  const out = new Float64Array(query.length);
  let j = 0, s = 0, tp = -Infinity, pending = 0;
  for (let k = 0; k < query.length; k++) {
    const q = query[k];
    while (j < times.length && times[j] < q) {
      const tj = times[j];
      if (tj > tp) { if (tp > -Infinity) s = Math.exp(-beta * (tj - tp)) * (s + pending); pending = 0; tp = tj; }
      pending++; j++;
    }
    out[k] = tp === -Infinity ? 0 : Math.exp(-beta * (q - tp)) * (s + pending);
  }
  return out;
}

export function intensityExp(times, grid, mu, alpha, beta) {
  const S = decaySums(times, grid, beta);
  return Array.from(S, (v) => mu + alpha * beta * v);
}

export function intensityPowerLaw(times, grid, mu, alpha, c, theta) {
  const k = powerLawKernel(alpha, c, theta);
  return grid.map((q) => { let v = mu; for (const tj of times) { if (tj >= q) break; v += alpha * k.density(q - tj); } return v; });
}

/** Compensator Lambda(q) from 0 for the exponential kernel: mu q + alpha [N(q-) - S(q)]. */
export function compensatorExp(times, query, mu, alpha, beta) {
  const S = decaySums(times, query, beta);
  let j = 0;
  return query.map((q, k) => { while (j < times.length && times[j] < q) j++; return mu * q + alpha * (j - S[k]); });
}

export function compensatorPowerLaw(times, query, mu, alpha, c, theta) {
  return query.map((q) => {
    let v = mu * q;
    for (const tj of times) { if (tj >= q) break; v += alpha * -Math.expm1(-theta * Math.log1p((q - tj) / c)); }
    return v;
  });
}

export function loglikExp(times, T, mu, alpha, beta) {
  const A = decaySums(times, times, beta);
  let ll = 0;
  for (let i = 0; i < times.length; i++) { const l = mu + alpha * beta * A[i]; if (!(l > 0)) return -Infinity; ll += Math.log(l); }
  let c = 0;
  for (const t of times) c += -Math.expm1(-beta * (T - t));
  return ll - mu * T - alpha * c;
}

export function loglikPowerLaw(times, T, mu, alpha, c, theta) {
  const lam = intensityPowerLaw(times, times, mu, alpha, c, theta);
  let ll = 0;
  for (const l of lam) ll += Math.log(l);
  let comp = mu * T;
  for (const t of times) comp += alpha * -Math.expm1(-theta * Math.log1p((T - t) / c));
  return ll - comp;
}

export function poissonFit(times, T) {
  const mu = times.length / T;
  return { mu, loglik: times.length > 0 ? times.length * Math.log(mu) - mu * T : 0, se: Math.sqrt(times.length) / T };
}

/** Maximise f(mu, a) = sum log(mu + a x_i) - mu T - a c over mu, a >= 0 (concave; projected Newton). */
function innerMax(x, T, c, init) {
  let mu = init ? init[0] : (0.5 * x.length) / T, a = init ? init[1] : 0.3;
  const f = (m, al) => { let s = 0; for (const xi of x) { const l = m + al * xi; if (!(l > 0)) return -Infinity; s += Math.log(l); } return s - m * T - al * c; };
  let fv = f(mu, a);
  for (let it = 0; it < 100; it++) {
    let g0 = -T, g1 = -c, h00 = 0, h01 = 0, h11 = 0;
    for (const xi of x) { const l = mu + a * xi, r = 1 / l, r2 = r * r; g0 += r; g1 += xi * r; h00 -= r2; h01 -= xi * r2; h11 -= xi * xi * r2; }
    let d0, d1;
    const atZero = a <= 0 && g1 <= 0;
    if (atZero) { d0 = -g0 / h00; d1 = 0; } else {
      const det = h00 * h11 - h01 * h01;
      d0 = -(h11 * g0 - h01 * g1) / det; d1 = -(-h01 * g0 + h00 * g1) / det;
      if (!isFinite(d0) || !isFinite(d1)) { d0 = g0 * 1e-6; d1 = g1 * 1e-6; }
    }
    let step = 1, ok = false, nm = mu, na = a, nf = fv;
    for (let k = 0; k < 60; k++) {
      nm = Math.max(mu + step * d0, 1e-12); na = Math.max(a + step * d1, 0); nf = f(nm, na);
      if (isFinite(nf) && nf >= fv - 1e-12) { ok = true; break; }
      step /= 2;
    }
    if (!ok) break;
    const change = nf - fv;
    mu = nm; a = na; fv = nf;
    if (Math.abs(change) < 1e-11 * Math.max(1, Math.abs(fv))) break;
  }
  return { mu, alpha: a, loglik: fv };
}

/** Profile log-likelihood at a given decay, with the inner (mu, alpha) solved exactly. */
export function profileAt(times, T, beta, init) {
  const S = decaySums(times, times, beta);
  const x = Array.from(S, (v) => beta * v);
  let c = 0;
  for (const t of times) c += -Math.expm1(-beta * (T - t));
  return innerMax(x, T, c, init);
}

/** Exponential Hawkes MLE: log-spaced grid over beta, then golden-section refinement. */
export function fitExp(times, T, nGrid = 28) {
  const gaps = [];
  for (let i = 1; i < times.length; i++) if (times[i] > times[i - 1]) gaps.push(times[i] - times[i - 1]);
  gaps.sort((a, b) => a - b);
  const med = gaps.length ? gaps[Math.floor(gaps.length / 2)] : T / Math.max(times.length, 1);
  const lo = Math.log(2 / T), hi = Math.log(Math.max(1000 / med, 4 / T));
  const grid = [], prof = [];
  let best = -Infinity, kb = 0;
  for (let i = 0; i < nGrid; i++) {
    const b = Math.exp(lo + ((hi - lo) * i) / (nGrid - 1));
    const r = profileAt(times, T, b);
    grid.push(b); prof.push(r.loglik);
    if (r.loglik > best) { best = r.loglik; kb = i; }
  }
  let a = Math.log(grid[Math.max(kb - 1, 0)]), bnd = Math.log(grid[Math.min(kb + 1, nGrid - 1)]);
  const gr = (Math.sqrt(5) - 1) / 2;
  let x1 = bnd - gr * (bnd - a), x2 = a + gr * (bnd - a);
  let f1 = profileAt(times, T, Math.exp(x1)).loglik, f2 = profileAt(times, T, Math.exp(x2)).loglik;
  for (let it = 0; it < 80 && bnd - a > 1e-9; it++) {
    if (f1 > f2) { bnd = x2; x2 = x1; f2 = f1; x1 = bnd - gr * (bnd - a); f1 = profileAt(times, T, Math.exp(x1)).loglik; }
    else { a = x1; x1 = x2; f1 = f2; x2 = a + gr * (bnd - a); f2 = profileAt(times, T, Math.exp(x2)).loglik; }
  }
  let beta = Math.exp((a + bnd) / 2);
  let r = profileAt(times, T, beta);
  if (best > r.loglik) { beta = grid[kb]; r = profileAt(times, T, beta); }
  // standard errors: (mu, alpha) from the inner Hessian, log beta from the profile curvature
  const S = decaySums(times, times, beta);
  let h00 = 0, h01 = 0, h11 = 0;
  for (let i = 0; i < times.length; i++) { const xi = beta * S[i]; const l = r.mu + r.alpha * xi; const r2 = 1 / (l * l); h00 += r2; h01 += xi * r2; h11 += xi * xi * r2; }
  const det = h00 * h11 - h01 * h01;
  const h = 1e-3, lb = Math.log(beta);
  const fp = profileAt(times, T, Math.exp(lb + h)).loglik, fm = profileAt(times, T, Math.exp(lb - h)).loglik;
  const curv = -(fp - 2 * r.loglik + fm) / (h * h);
  return {
    mu: r.mu, alpha: r.alpha, beta, loglik: r.loglik,
    se: { mu: Math.sqrt(h11 / det), alpha: r.alpha > 0 ? Math.sqrt(h00 / det) : NaN, beta: curv > 0 ? beta / Math.sqrt(curv) : NaN },
    profile: { beta: grid, loglik: prof },
  };
}

/** EM for the exponential kernel (O(n) per iteration); returns the trajectory. */
export function emExp(times, T, iters = 60, start) {
  let mu = start ? start.mu : (0.5 * times.length) / T, alpha = start ? start.alpha : 0.5, beta = start ? start.beta : (10 * times.length) / T;
  const hist = [];
  for (let it = 0; it < iters; it++) {
    const A = decaySums(times, times, beta);
    // U_i = sum (t_i - t_j) e^{-beta (t_i - t_j)} via a second recursion
    const U = new Float64Array(times.length);
    let u = 0, s = 0;
    for (let i = 1; i < times.length; i++) {
      const d = times[i] - times[i - 1], e = Math.exp(-beta * d);
      u = e * (u + d * (s + 1)); s = e * (s + 1); U[i] = u;
    }
    let ll = 0, imm = 0, off = 0, lag = 0;
    for (let i = 0; i < times.length; i++) {
      const l = mu + alpha * beta * A[i];
      ll += Math.log(l); imm += mu / l; off += (alpha * beta * A[i]) / l; lag += (alpha * beta * U[i]) / l;
    }
    let c0 = 0;
    for (const t of times) c0 += -Math.expm1(-beta * (T - t));
    ll -= mu * T + alpha * c0;
    hist.push({ iter: it + 1, loglik: ll, mu, alpha, beta });
    mu = imm / T;
    // M-step for beta with the edge correction (alpha profiled out):
    //   N_off / b - L - N_off * S1(b) / S0(b) = 0,  S0 = sum (1 - e^{-b(T - t)}),  S1 = sum (T - t) e^{-b(T - t)}
    const score = (b) => {
      let s0 = 0, s1 = 0;
      for (const t of times) { const e = Math.exp(-b * (T - t)); s0 += 1 - e; s1 += (T - t) * e; }
      return off / b - lag - (off * s1) / s0;
    };
    let lo = beta / 50, hi = beta * 50;
    if (score(lo) > 0 && score(hi) < 0) {
      for (let k = 0; k < 100; k++) {
        const mid = Math.sqrt(lo * hi);
        if (score(mid) > 0) lo = mid; else hi = mid;
        if (hi / lo < 1 + 1e-13) break;
      }
      beta = Math.sqrt(lo * hi);
    } else if (lag > 0) {
      beta = off / lag;
    }
    let c1 = 0;
    for (const t of times) c1 += -Math.expm1(-beta * (T - t));
    alpha = off / c1;
  }
  return hist;
}

/** E-step responsibilities p_ij for the first n events (diagonal = immigrant probability). */
export function responsibilities(times, mu, alpha, beta, n = 60) {
  const m = Math.min(n, times.length);
  const P = [];
  for (let i = 0; i < m; i++) {
    const row = new Array(m).fill(0);
    let lam = mu;
    for (let j = 0; j < i; j++) { const v = alpha * beta * Math.exp(-beta * (times[i] - times[j])); row[j] = v; lam += v; }
    row[i] = mu;
    for (let j = 0; j <= i; j++) row[j] /= lam;
    P.push(row);
  }
  return P;
}

export function rescaledGaps(comp) {
  const xi = [];
  let prev = 0;
  for (const c of comp) { xi.push(c - prev); prev = c; }
  return xi;
}

/** One-sample KS test against Exp(1) with the Kolmogorov limit distribution. */
export function ksExp(xi) {
  const u = xi.map((x) => -Math.expm1(-x)).sort((a, b) => a - b);
  const n = u.length;
  let D = 0;
  for (let i = 0; i < n; i++) D = Math.max(D, (i + 1) / n - u[i], u[i] - i / n);
  const x = (Math.sqrt(n) + 0.12 + 0.11 / Math.sqrt(n)) * D;
  let p = 0;
  if (x < 0.2) p = 1; else for (let k = 1; k <= 100; k++) p += 2 * (k % 2 ? 1 : -1) * Math.exp(-2 * k * k * x * x);
  return { D, p: Math.min(Math.max(p, 0), 1), n };
}

export function qqExp(xi, nPoints = 100) {
  const s = [...xi].sort((a, b) => a - b);
  const theo = [], emp = [];
  for (let i = 0; i < nPoints; i++) {
    const p = (i + 0.5) / nPoints;
    theo.push(-Math.log1p(-p));
    const pos = p * (s.length - 1), lo = Math.floor(pos), hi = Math.ceil(pos);
    emp.push(s[lo] + (s[hi] - s[lo]) * (pos - lo));
  }
  return { theo, emp };
}

export function borelPmf(k, n) {
  let lg = 0;
  for (let i = 2; i <= k; i++) lg += Math.log(i);
  return Math.exp(-n * k + (k - 1) * Math.log(n * k) - lg);
}

export function linspace(a, b, n) {
  return Array.from({ length: n }, (_, i) => a + ((b - a) * i) / (n - 1));
}
