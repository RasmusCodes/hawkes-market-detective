/* Number and time formatting shared by the tabs (no DOM). */

/** Fixed decimals; null, NaN and anything that is not a number as an en dash. */
export function fmt(x: unknown, d = 2): string {
  if (x == null || typeof x !== "number" || !isFinite(x)) return "–";
  return x.toFixed(d);
}

/** A share as a percentage. */
export const pct = (x: number | null | undefined, d = 0): string => (x == null || !isFinite(x) ? "–" : (100 * x).toFixed(d) + "%");

/** A rounded count with thousands separators. */
export const int = (x: number | null | undefined): string => (x == null || !isFinite(x) ? "–" : Math.round(x).toLocaleString("en-US"));

/** Seconds after 09:30 ET as hh:mm. */
export const hhmm = (s: number): string => {
  const m = 570 + s / 60;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(Math.floor(m % 60)).padStart(2, "0")}`;
};

/** 20191230 -> 2019-12-30. */
export const dayLabel = (d: string | number): string => { const s = String(d); return `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}`; };

/** Median of the finite numbers (NaN if none). */
export function median(v: unknown[]): number {
  const a = v.filter((x): x is number => typeof x === "number" && isFinite(x)).sort((x, y) => x - y);
  if (!a.length) return NaN;
  const m = Math.floor(a.length / 2);
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}
