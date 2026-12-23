/* The data files under web/data/ (written by scripts/export_web.py) and the shared simulator state. */
import type { OgataTrace } from "./engine";

/** Cache-busting query of the entry script (?v=<content stamp>), reused for every data file. */
const VQ = new URL(__HMD_URL).search;
/** web/ (or /apps/hawkes-detective/ on the website): the folder holding app/, data/ and vendor/. */
const BASE = new URL("../", __HMD_URL);

export const DATA_FILES = ["overview", "itch", "itch_days", "networks", "daily", "edgar", "live"] as const;
export type DataName = (typeof DATA_FILES)[number];
/** Parsed JSON as written by scripts/export_web.py; each tab reads the parts it needs. */
export type Json = any;
export type Data = Partial<Record<DataName, Json>>;

const cache: Partial<Record<DataName, Promise<Json>>> = {};

/** Fetch web/data/<name>.json once. */
export function load(name: DataName): Promise<Json> {
  let p = cache[name];
  if (!p) {
    p = fetch(new URL(`data/${name}.json${VQ}`, BASE)).then((r) => {
      if (!r.ok) throw new Error(`${name}.json: HTTP ${r.status}`);
      return r.json();
    });
    cache[name] = p;
  }
  return p;
}

/** Absolute URL of a file under web/data (for download links), valid standalone and embedded. */
export const dataUrl = (path: string): string => new URL(path, new URL("data/", BASE)).href;

// ------------------------------------------------------------------------------------------------ new fields
/** 5%, 50% and 95% quantiles over the simulated paths, one value per bin width. */
export interface Quantiles { q05: number[]; q50: number[]; q95: number[] }

/** itch.json snapshots[sym].sim: simulated paths of the fitted Hawkes model and the same-baseline Poisson model. */
export interface SimSnapshot {
  /** simulated paths per model */
  paths: number;
  /** one simulated path: trades per second, 13:00-13:10 */
  example_hawkes: number[];
  example_poisson: number[];
  /** share of 1-second bins with k trades (the last k means "k or more"), 13:00-13:10; models averaged over paths */
  count_hist: { k: number[]; observed: number[]; hawkes: number[]; poisson: number[] };
  /** variance / mean of the counts in bins of each width, 13:00-16:00 */
  fano: { width_s: number[]; observed: number[]; hawkes: Quantiles; poisson: Quantiles };
}

const nums = (x: unknown): boolean => Array.isArray(x) && x.length > 0;
const quant = (q: any): boolean => !!q && nums(q.q05) && nums(q.q50) && nums(q.q95);

/** True when a snapshot carries a complete `sim` object (scripts/export_web.py adds it). */
export function hasSim(s: any): s is SimSnapshot {
  return !!s && typeof s === "object" && nums(s.example_hawkes) && nums(s.example_poisson) && !!s.count_hist
    && nums(s.count_hist.k) && nums(s.count_hist.observed) && nums(s.count_hist.hawkes) && nums(s.count_hist.poisson)
    && !!s.fano && nums(s.fano.width_s) && nums(s.fano.observed) && quant(s.fano.hawkes) && quant(s.fano.poisson);
}

// ------------------------------------------------------------------------------------------------ simulator state
export type Family = "exponential" | "power_law";
export type Method = "branching" | "ogata";
export interface SimParams { family: Family; mu: number; alpha: number; beta: number; c: number; theta: number; T: number; seed: number; method: Method }

/** A simulated path with the parameters that made it (branching paths carry the family tree, Ogata paths the trace). */
export interface SimPath {
  times: number[]; parent?: number[]; generation?: number[]; cluster?: number[]; trace?: OgataTrace; params: SimParams;
}

/** Shared simulation state: the Estimation and Alerts tabs use the Simulator's latest path. Survives tab switches. */
export const state: { sim: SimPath | null; params: SimParams } = {
  sim: null,
  params: { family: "exponential", mu: 0.6, alpha: 0.6, beta: 1.5, c: 0.2, theta: 1.2, T: 400, seed: 7, method: "branching" },
};
