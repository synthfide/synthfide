// node scripts/find-index.mjs <site address or folder of find-tool> <output folder>
// Reads the site's full lists for find_tool and writes the small files deployed with the Worker.
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { buildIndex } from "../src/find-index.js";

const [from, to] = process.argv.slice(2);
async function read(file) {
  if (!/^https:/.test(from)) return readFileSync(`${from}/${file}.json`);
  for (let i = 0; ; i++) {
    try {
      const r = await fetch(`${from}/${file}.json`, { cache: "no-store" });
      if (!r.ok) throw new Error(`HTTP ${r.status} from ${file}`);
      return Buffer.from(await r.arrayBuffer());
    } catch (e) {
      if (i === 3) throw e;
      await new Promise((ok) => setTimeout(ok, 5000 * (i + 1)));
    }
  }
}
/** All files of one build, each matching the digest in its list. */
async function whole() {
  const rules = JSON.parse(await read("rules")),
    servers = {};
  for (let i = 0; i < rules.server_shards; i++) {
    const bytes = await read("server-" + i);
    if (createHash("sha256").update(bytes).digest("hex") !== rules.hashes["server-" + i])
      throw new Error("The site changed while its lists were read");
    Object.assign(servers, JSON.parse(bytes).rows);
  }
  return [rules, servers];
}
const [rules, servers] = await whole().catch(async (e) => {
  console.error(String(e));
  await new Promise((ok) => setTimeout(ok, 60_000));
  return whole();
});
if (!Object.keys(servers).length) throw new Error("No servers");
mkdirSync(to, { recursive: true });
let files = 0,
  bytes = 0,
  largest = 0;
for (const [name, data] of buildIndex(rules, servers, rules.build_id)) {
  const text = JSON.stringify(data);
  writeFileSync(`${to}/${name}.json`, text);
  files++;
  bytes += text.length;
  largest = Math.max(largest, text.length);
}
console.log(
  `${Object.keys(servers).length} servers, ${files} files, ${(bytes / 1e6).toFixed(0)} MB, largest ${(largest / 1e3).toFixed(0)} KB`,
);
