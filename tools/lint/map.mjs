// docs/map.md says which files make up each part, and the space repository has one of its own. This keeps them true:
// the tables under "## Title: `folder/`" name every code file of that folder, and nothing that is gone.
// 让功能地图一直准确：每节列全该文件夹里的代码文件，不留已删除的。

/** Folders whose code files are all on a map. / 代码文件都要上地图的文件夹。 */
const FOLDERS = [
  "agents/",
  "mcp-score/",
  "mcp-server/src/",
  "mcp-server/keys/",
  "mcp-server/rooms/",
  "mcp-server/rooms/page/",
  "mcp-server/owner/",
  "mcp-server/owner/page/",
];
const CODE = /\.(ts|mjs|js|py)$|\/page\/[^/]+\.txt$/; // the owner site keeps its scripts as .txt

/** What a map says: its sections with a folder, and each path it names in a table. */
function read(file, text) {
  const [sections, named] = [[], []];
  let folder = "";
  for (const [i, line] of text.split(/\r?\n/).entries()) {
    if (line.startsWith("## ")) {
      folder = /: `([^`]+\/)`$/.exec(line)?.[1] ?? "";
      if (folder) sections.push({ file, line: i + 1, folder });
    } else if (line.startsWith("|"))
      for (const [, name] of line.matchAll(/`([^`]+)`/g)) named.push({ file, line: i + 1, path: folder + name });
  }
  return { sections, named };
}

/** What is wrong with the maps ({ file: text }), for the tracked `files`. */
export function map(maps, files) {
  const all = Object.entries(maps).map(([file, text]) => read(file, text));
  const [sections, named] = [all.flatMap((m) => m.sections), all.flatMap((m) => m.named)];
  const paths = new Set(named.map((n) => n.path));
  const gone = named
    .filter(({ path }) => !files.some((f) => f === path || (path.endsWith("/") && f.startsWith(path))))
    .map(({ file, line, path }) => ({
      file,
      line,
      key: path,
      message: `${path} is gone: take it off the map. / 这个文件已不在，请从地图上去掉。`,
    }));
  const missing = files
    .filter((f) => FOLDERS.includes(f.slice(0, f.lastIndexOf("/") + 1)) && CODE.test(f) && !paths.has(f))
    .map((f) => {
      const { file, line } = sections.findLast((s) => f === s.folder + f.split("/").at(-1)) ?? {
        file: Object.keys(maps).at(-1),
        line: 1,
      };
      return {
        file,
        line,
        key: f,
        message: `${f} is not on the map: add it to the part it belongs to. / 地图上没有这个文件，请加到它所属的功能里。`,
      };
    });
  return [...gone, ...missing];
}
