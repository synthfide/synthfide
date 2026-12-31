// The small files behind find_tool: made once per deployment from the site's full lists, so a question reads a few kilobytes.
// 每次部署时由网站的完整清单算出的小文件：提一个问题只读几十 KB。

export const PARTS = 4096;
const enc = new TextEncoder();

/** The file that holds a key: FNV-1a over the UTF-8 bytes.
 * @param {string} key */
export function place(key) {
  let h = 0x811c9dc5;
  for (const b of enc.encode(key)) {
    h ^= b;
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h % PARTS;
}

/** Compares Unicode code points, including characters outside the BMP.
 * @param {string} a @param {string} b */
export function compareText(a, b) {
  let i = 0;
  while (i < a.length && i < b.length) {
    const x = /** @type {number} */ (a.codePointAt(i)),
      y = /** @type {number} */ (b.codePointAt(i));
    if (x !== y) return x - y;
    i += x > 0xffff ? 2 : 1;
  }
  return a.length - b.length;
}

// What a way offers, as one of eight kinds: online (4), its list was read without signing in (2), marked read-only (1).
/** @param {any} way @param {any} [op] */
const kind = (way, op) =>
  1 <<
  ((way.kind === "remote" ? 4 : 0) +
    (way.kind === "remote" && way.read_at && way.declared_keys === false ? 2 : 0) +
    (op?.marked === "reads" ? 1 : 0));

/** Word lists hold one row per server, best score first: [name, score, address owner, kinds with features, kinds without,
 * kinds whose features carry the word, 1 if the server's own text carries it + 2 if public exercises may rank it].
 * A server reached at more than one address owner, or also installed locally, has lists instead of the address owner and the
 * three kinds: one place for each stretch of ways with the same owner (null for a local one), in the order of its ways.
 * A word carried by too many servers is 0.
 * @param {{ skip: string[], zh: Record<string, string[]>, max_servers_per_word: number }} rules
 * @param {Record<string, any>} servers @param {string} build @returns {Generator<[string, any]>} */
export function* buildIndex({ skip, zh, max_servers_per_word }, servers, build) {
  const names = Object.keys(servers).sort(
    (a, b) => (servers[b].score ?? -1) - (servers[a].score ?? -1) || compareText(a, b),
  );
  /** @type {Map<string, any>} */
  const words = new Map();
  /** @type {Record<string, any>[]} */
  const records = Array.from({ length: PARTS }, () => ({}));
  for (const name of names) {
    const s = servers[name];
    records[place(name)][name] = s;
    /** @type {(string | null)[]} */
    const domains = [];
    /** @type {number[]} */
    const full = [],
      bare = [];
    /** @type {Map<string, number[]>} */
    const hits = new Map(s.terms.map((/** @type {string} */ t) => [t, []]));
    const own = new Set(s.terms);
    for (const way of s.ways) {
      const domain = way.kind === "remote" ? (way.domain ?? null) : null;
      if (!domains.length || domains[domains.length - 1] !== domain) {
        domains.push(domain);
        full.push(0);
        bare.push(0);
      }
      const i = domains.length - 1;
      if (!way.operations?.length) {
        bare[i] |= kind(way);
        continue;
      }
      for (const op of way.operations) {
        const k = kind(way, op);
        full[i] |= k;
        for (const t of op.terms) {
          let hit = hits.get(t);
          if (!hit) hits.set(t, (hit = []));
          hit[i] = (hit[i] ?? 0) | k;
        }
      }
    }
    const few = (/** @type {any[]} */ list) => (domains.length === 1 ? list[0] : list);
    const ranked = s.ways.some((/** @type {any} */ w) => w.trial) ? 2 : 0;
    for (const [term, hit] of hits) {
      let list = words.get(term);
      if (list === 0) continue;
      if (!list) words.set(term, (list = []));
      if (list.length === max_servers_per_word) {
        words.set(term, 0);
        continue;
      }
      list.push([
        name,
        s.score,
        few(domains),
        few(full),
        few(bare),
        few(domains.map((_, i) => hit[i] ?? 0)),
        (own.has(term) ? 1 : 0) + ranked,
      ]);
    }
  }
  /** @type {Record<string, any>[]} */
  const lists = Array.from({ length: PARTS }, () => ({}));
  for (const [term, list] of words) lists[place(term)][term] = list;
  for (let i = 0; i < PARTS; i++) {
    yield ["w" + i, { build, rows: lists[i] }];
    yield ["s" + i, { build, rows: records[i] }];
  }
  yield ["rules", { build, skip, zh }];
}
