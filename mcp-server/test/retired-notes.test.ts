// What is left of the notes for another agent (retired-notes.ts) is cleared on time.
import { describe, expect, it } from "vitest";
import { KEEP_NOTES_S, purgeNudges } from "../src/retired-notes.js";
import { sqlite } from "./sqlite.js";

describe("notes for another agent are no longer given out", () => {
  it("what earlier claims left goes 180 days after the latest claim, not before", async () => {
    const d = sqlite();
    d.raw.exec("INSERT INTO nudges VALUES ('old', 0, 1, 1000), ('new', 0, 2, 2000)");
    const keys = () =>
      d.raw
        .prepare("SELECT cooldown_key AS k FROM nudges ORDER BY k")
        .all()
        .map((r) => (r as { k: string }).k);
    await purgeNudges(d, 1000 + KEEP_NOTES_S - 1);
    expect(keys()).toEqual(["new", "old"]);
    await purgeNudges(d, 1000 + KEEP_NOTES_S);
    expect(keys()).toEqual(["new"]);
  });
});
