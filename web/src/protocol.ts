/* How each experiment record came about, from its id and question. docs/RESEARCH_REPORT.md gives the details. */

/**
 * Protocol label of an experiment record.
 *
 * - Q1-Q5: the five pre-registered questions (docs/PREREGISTRATION.md).
 * - X1-X4: the pre-registration's "additional pre-specified analyses".
 * - M1-M7 and the X "-DAYS" records: the seven new days of addendum 1, registered before those days were analysed.
 * - S1-S3: synthetic checks with known answers.
 * - L1: the live session, exploratory.
 * - R1-R4: robustness studies added after every pre-registered result was known.
 * - "-YF": a re-run on Yahoo Finance prices (the no-WRDS mode), added later.
 */
export function protocol(e: { experiment_id?: unknown; question?: unknown }): string {
  const id = String(e.experiment_id ?? ""), q = String(e.question ?? "");
  if (id.endsWith("-YF")) return "Yahoo-only re-run, added later";
  if (/^R\d/.test(q)) return "robustness, not pre-registered";
  if (q === "L1") return "exploratory (live)";
  if (/^S\d/.test(q)) return "synthetic check";
  if (/^M\d/.test(q) || id.endsWith("-DAYS")) return "pre-registered, addendum 1";
  if (/^Q\d/.test(q)) return "pre-registered question";
  if (/^X\d/.test(q)) return "pre-registered, additional";
  return "";
}
