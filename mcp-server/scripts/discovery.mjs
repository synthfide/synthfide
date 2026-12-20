import { writeFileSync } from "node:fs";
import { aiCatalog } from "../dist/discovery.js";

const data = aiCatalog("https://mcp.synthfide.com");
writeFileSync(new URL("../../.well-known/ai-catalog.json", import.meta.url), JSON.stringify(data, null, 2) + "\n");
