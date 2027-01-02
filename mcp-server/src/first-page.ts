// The part of the site owner's dashboard about the first 50 spaces: how far people got, and how long it took.
// 看板里最先建好的 50 个空间那一段：大家做到哪一步、用了多久。
import { STEPS, type FirstReport } from "./first-report.js";

export function firstSection(
  first: FirstReport | undefined,
  T: (en: string, zh: string) => string,
  esc: (text: string) => string,
): string {
  const explanation = (text: string) => `<p class="s">${esc(text)}</p>`;
  if (!first) return "";
  const head = "<h2>" + T("First spaces · counted by participation", "首批空间 · 按参加次数算") + "</h2>";
  if ("due" in first) return head + explanation(T("In progress · expected ", "进行中 · 预计出结果 ") + first.due);
  const few = T("Too few people", "人数太少");
  if (!first.steps) return head + explanation(few);
  const names = STEPS.map(([_, en, zh]) => T(en, zh));
  const stops = [T("No steps", "一步也没过"), ...names, T("All completed", "全部过了")];
  const rows = first.steps.map((r, i) => {
    const median = r.time?.map(esc).join(" / ") ?? few;
    return `<tr><td>${names[i]}</td><td>${r.reached}</td><td>${r.own}</td><td>${r.agent}</td><td>${median}</td></tr>`;
  });
  return (
    head +
    explanation(
      T("Counts are approximate and may not add up. Participants ≈ ", "各格均为约数，相加可能与总数略有出入。参加约 ") +
        first.total +
        T(" · returned in 20–48 h ", " · 20–48 小时回访 ") +
        (first.back === null ? few : first.back + "%"),
    ) +
    `<table><tr><th>${T("Step", "步骤")}</th><th>${T("Reached", "做到")}</th><th>${T("On their own", "本人做到")}</th><th>${T("Agent helped", "智能体帮忙")}</th><th>${T("Median minutes, own actions", "本人用时中位段（分钟）")}</th></tr>${rows.join("")}</table>` +
    explanation(T("Stopped at · ", "停在 · ") + first.stopped.map((n, i) => stops[i] + " " + n).join(" · ")) +
    explanation(T("Spaces with nobody / one / both · ", "空间里没人来 / 一人来 / 两人来 · ") + first.rooms.join(" / "))
  );
}
