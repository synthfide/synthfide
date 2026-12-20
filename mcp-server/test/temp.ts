import { onTestFinished } from "vitest";
import { removeTemp, tempDir } from "../../tests/temp.mjs";

export function testDir(prefix: string) {
  const dir = tempDir(prefix);
  onTestFinished(() => removeTemp(dir));
  return dir;
}
