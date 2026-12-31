// The part of the site owner's dashboard where reports about shared spaces are looked at: a picture of the items, the names, and two buttons.
// 看板里处理空间举报的一段：物品的样子、名字和两个按钮。
import type { Reports } from "./hosted.js";

type Box = [number, number, number, number, number, number, string, 0 | 1];
const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? Math.round(v * 100) / 100 : 0);
/** The items as flat pictures, from the front and from above: whatever is nearer covers what is behind. */
function picture(boxes: Box[], above: boolean): string {
  const l = boxes
    .map(([x, y, z, w, h, d, c, round]) => ({
      x: num(x),
      y: above ? num(z) : -num(y) - num(h),
      w: num(w),
      h: above ? num(d) : num(h),
      near: above ? num(y) + num(h) : num(z) + num(d),
      c: /^[0-9a-f]{6}$/i.test(c) ? c : "888888",
      round,
    }))
    .sort((p, q) => p.near - q.near);
  const min = (k: "x" | "y") => l.reduce((m, b) => Math.min(m, b[k]), Infinity),
    max = (k: "x" | "y", s: "w" | "h") => l.reduce((m, b) => Math.max(m, b[k] + b[s]), -Infinity);
  const x = min("x") - 1,
    y = min("y") - 1,
    w = num(max("x", "w") + 1 - x),
    h = num(max("y", "h") + 1 - y);
  return `<svg viewBox="${num(x)} ${num(y)} ${w} ${h}" width="300" height="220" role="img">${l.map((b) => (b.round ? `<ellipse cx="${num(b.x + b.w / 2)}" cy="${num(b.y + b.h / 2)}" rx="${num(b.w / 2)}" ry="${num(b.h / 2)}" fill="#${b.c}"/>` : `<rect x="${b.x}" y="${b.y}" width="${b.w}" height="${b.h}" fill="#${b.c}"/>`)).join("")}</svg>`;
}
const WHY: Record<string, [string, string]> = {
  sexual: ["Sexual", "色情"],
  violent: ["Gory or violent", "血腥暴力"],
  hateful: ["Hate or harassment", "仇恨或骚扰"],
  other: ["Something else", "其他"],
};
export function reportsSection(
  r: Reports | null,
  zh: boolean,
  esc: (s: unknown) => string,
  /** how the last answer went */ last: string | null = null,
): string {
  const T = (en: string, z: string) => (zh ? z : en),
    said =
      last === "done"
        ? T("Saved.", "已处理。")
        : last === "gone"
          ? T(
              "Not saved: this report was already decided, or is no longer kept.",
              "没有保存：这条举报已经处理过，或已过期。",
            )
          : last === "failed"
            ? T("Not saved. The report is still below. Try again.", "没有保存，举报还在下面，请重试。")
            : "",
    head = `<h2 id="space-reports">${T("Reports from spaces", "空间举报")}</h2>${said && `<p${last === "done" ? "" : ' class="warn"'} role="status">${said}</p>`}`;
  if (!r)
    return `${head}<p class="warn">${T("Reports could not be read. Try again in a minute.", "举报暂时读不到，请过一分钟刷新。")}</p>`;
  if (!r.n) return `${head}<p>${T("Nothing to look at.", "没有待处理的举报。")}</p>`;
  const one = (q: Reports["list"][number]) => {
    let w: { agent?: string | null; space?: string | null; names?: string[]; boxes?: Box[]; more?: true } = {};
    try {
      w = JSON.parse(q.what) ?? {};
    } catch {
      /* shown without a picture */
    }
    const boxes = Array.isArray(w.boxes) ? w.boxes : [],
      row = (en: string, z: string, v: unknown) => (v ? `<p><b>${T(en, z)}</b>${esc(String(v))}</p>` : ""),
      press = (v: string, en: string, z: string) =>
        `<form method="post" action="/stats/report${zh ? "" : "?lang=en"}"><input type="hidden" name="id" value="${esc(q.id)}"><button class="b" name="v" value="${v}">${T(en, z)}</button></form>`;
    return `<details open><summary>${esc(new Date(q.at).toISOString().slice(0, 10))} · ${T(...(WHY[q.reason] ?? WHY.other))}</summary>
${boxes.length ? `<p>${T("From the front, and from above, in simple shapes:", "从正面看，和从上面看（简化的样子）：")}</p><p>${picture(boxes, false)} ${picture(boxes, true)}</p>` : `<p>${w.more ? T("Nothing that can be drawn.", "没有能画出来的物品。") : T("No items.", "没有物品。")}</p>`}${w.more ? `<p>${T("There is more than the picture shows: ready-made items appear as grey boxes, and tipped-over items, changes to the scenery, and what the reporter painted over or took away are not drawn.", "还有图里看不出来的内容：现成物品只画成灰色方块，翻倒的样子、对景物的改动，以及举报人改色或拿掉的部分没有画出。")}</p>` : ""}
${row("Nickname: ", "昵称：", q.nick)}${row("Name of the agent: ", "智能体名字：", w.agent)}${row("Name of the space: ", "空间名称：", w.space)}${row("Names of items: ", "物品名称：", Array.isArray(w.names) ? w.names.join(" · ") : "")}${row("What the reporter wrote: ", "举报人的说明：", q.words)}
<p>${T(`Days whose reports were confirmed, in the last six months: ${num(q.before)}. From three on, this account can no longer share a space.`, `近六个月有举报被确认违规的天数（按举报日期算）：${num(q.before)}。满三天后，这个账号不能再和别人共用空间。`)}</p>
<div>${press("yes", "Against the rules", "违规")} ${press("no", "It is fine", "没问题")}</div></details>`;
  };
  return `${head}<p>${T(`${r.n} to look at, oldest first.`, `${r.n} 条待处理，先来的在前。`)}</p>${r.list.map(one).join("")}`;
}
