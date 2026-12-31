import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import type { DB, Stmt } from "../src/claim.js";

const SCHEMA = readFileSync(new URL("../worker/schema.sql", import.meta.url), "utf8");
/** D1 over the real schema in SQLite; calls counts every D1 call (a batch is one). */
export function sqlite(filename = ":memory:"): DB & { raw: DatabaseSync; calls: number } {
  const raw = new DatabaseSync(filename);
  raw.exec("PRAGMA busy_timeout=5000");
  raw.exec(SCHEMA);
  const db = { raw, calls: 0 } as DB & { raw: DatabaseSync; calls: number };
  const stmt = (sql: string, args: unknown[] = []): Stmt & { exec: () => object } => ({
    bind: (...v: unknown[]) => stmt(sql, v),
    first: async <T>() => (db.calls++, (raw.prepare(sql).get(...(args as never[])) as T) ?? null),
    all: async <T>() => (db.calls++, { results: raw.prepare(sql).all(...(args as never[])) as T[] }),
    run: async () => (db.calls++, { meta: { changes: Number(raw.prepare(sql).run(...(args as never[])).changes) } }),
    exec: () =>
      /^\s*(WITH|SELECT)\b|\bRETURNING\b/i.test(sql)
        ? { results: raw.prepare(sql).all(...(args as never[])) }
        : { meta: { changes: Number(raw.prepare(sql).run(...(args as never[])).changes) } },
  });
  db.prepare = (sql) => stmt(sql);
  db.batch = async (s: Stmt[]) => {
    db.calls++;
    raw.exec("BEGIN");
    try {
      const out = s.map((x) => (x as any).exec());
      raw.exec("COMMIT");
      return out;
    } catch (e) {
      raw.exec("ROLLBACK");
      throw e;
    }
  };
  return db;
}
