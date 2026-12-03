// node web/test/run_node.mjs  -> exits 1 on any failure (used in CI)
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { runTests } from "./engine.test.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const golden = JSON.parse(readFileSync(join(here, "..", "data", "golden.json"), "utf8"));
const res = runTests(golden);
let bad = 0;
for (const r of res) {
  console.log(`${r.ok ? "PASS" : "FAIL"}  ${r.name}${r.ok ? "" : "  " + r.detail}`);
  if (!r.ok) bad++;
}
console.log(`${res.length - bad}/${res.length} passed`);
process.exit(bad ? 1 : 0);
