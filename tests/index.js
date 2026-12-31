// Node versions that resolve "node --test tests/" as a module need a directory entry.
const { readdirSync } = require("node:fs");
for (const file of readdirSync(__dirname).filter((name) => name.endsWith(".test.mjs"))) {
  require("./" + file);
}
