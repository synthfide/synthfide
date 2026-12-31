// Notes for another agent, which are no longer given out: what is left to clear, and what older clients are told.
// 已停止提供的转交说明：清理剩下的数据，并答复旧版客户端。
import type { DB } from "./claim.js";

/** Notes for another agent are no longer offered. What earlier claims left (a keyed hash and times) goes 180 days after the latest claim. */
export const KEEP_NOTES_S = 15_552_000;
export async function purgeNudges(db: DB, nowS: number): Promise<void> {
  await db.prepare("DELETE FROM nudges WHERE ?1 - last_claimed_at >= ?2").bind(nowS, KEEP_NOTES_S).run();
}
/** What POST /agent/nudge answers, so that synthfide-mcp 0.8.0 and earlier say plainly that there is no note. */
export const NO_NOTE = {
  for_the_other_agent: null,
  forward_rules: "",
  reason: "not_needed",
  privacy: "",
  message: "Notes for other agents are no longer offered. / 不再提供转交给其他智能体的说明。",
};
