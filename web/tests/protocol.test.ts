/* The protocol labels of the Experiment comparison table (web/src/protocol.ts): one id per kind of record. */
import { protocol } from "../src/protocol";
import { check, test } from "./harness";

test("protocol labels", () => {
  const cases: Array<[string, string, string]> = [
    ["HMD-Q1-ITCH-TRADES", "Q1", "pre-registered question"],
    ["HMD-Q5-DAILY", "Q5", "pre-registered question"],
    ["HMD-X4-CREDIT", "X4", "pre-registered, additional"],
    ["HMD-X1-BASELINE-DAYS", "X1", "pre-registered, addendum 1"],
    ["HMD-M5-ITCH-BX-DAYS", "M5", "pre-registered, addendum 1"],
    ["HMD-M6-PLACEBO", "M6", "pre-registered, addendum 1"],
    ["HMD-S2-BASELINE", "S2", "synthetic check"],
    ["HMD-L1-LIVE-CRYPTO", "L1", "exploratory (live)"],
    ["HMD-R2-PIT-UNIVERSE", "R2", "robustness, not pre-registered"],
    ["HMD-Q4-DAILY-YF", "Q4", "Yahoo-only re-run, added later"],
    ["HMD-X2-DIRECTION-DAILY-YF", "X2", "Yahoo-only re-run, added later"],
  ];
  const bad = cases.filter(([id, q, want]) => protocol({ experiment_id: id, question: q }) !== want);
  check("each kind of record gets its protocol label", bad.length === 0, bad.map(([id]) => id).join(", "));
  check("an unknown question gets no label", protocol({ experiment_id: "HMD-Z9", question: "Z9" }) === "");
});
