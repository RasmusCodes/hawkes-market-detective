/* A minimal harness for `python scripts/build_web.py --test`, which runs every web/tests/*.test.ts in V8 (no DOM).
   Each check appends {name, ok, detail} to __RESULTS; __GOLDEN is web/data/golden.json, the reference values that
   scripts/export_web.py computes with the Python engine. */
declare const __RESULTS: Array<{ name: string; ok: boolean; detail?: string }>;
declare const __GOLDEN: any;

export const golden: any = __GOLDEN;

export function check(name: string, ok: boolean, detail = ""): void {
  __RESULTS.push(ok ? { name, ok } : { name, ok, detail });
}

/** Run a group of checks; an exception fails the group instead of stopping the run. */
export function test(name: string, fn: () => void): void {
  try { fn(); } catch (e) { check(name, false, "threw " + String((e && (e as Error).stack) || e)); }
}

/** |a - b| <= atol + rtol |b| (the same tolerance rule as the JavaScript engine tests before the React port). */
export const close = (a: number, b: number, rtol: number, atol = 0): boolean => Math.abs(a - b) <= atol + rtol * Math.abs(b);
