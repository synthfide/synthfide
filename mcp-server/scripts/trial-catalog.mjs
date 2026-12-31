// Bundle the same questions into the worker and the standalone npm package.
import { readFileSync, writeFileSync } from "node:fs";

const source = new URL("../../mcp-score/trials/tasks.json", import.meta.url);
const catalog = JSON.parse(readFileSync(source, "utf8"));
const wording = JSON.parse(readFileSync(new URL("../wording.json", source), "utf8"));
writeFileSync(
  new URL("../src/trial-catalog.generated.ts", import.meta.url),
  "// Generated from mcp-score/trials/tasks.json and mcp-score/wording.json.\nexport default " +
    JSON.stringify(catalog, null, 2) +
    ";\nexport const wording = " +
    JSON.stringify(wording, null, 2) +
    ";\n",
);
