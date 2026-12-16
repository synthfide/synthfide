// 发布前检查：ABI 一致性测试需要合约编译产物，缺了就不让发布（否则那项测试会被跳过）。
// Release check: the ABI test needs the Foundry build; refuse to publish without it (it would be skipped).
import { existsSync } from "node:fs";
const need = ["../../out/TrustRegistry.sol/TrustRegistry.json", "../../out/TestStablecoins.sol/TestUSDC3009.json"];
const missing = need.filter((p) => !existsSync(new URL(p, import.meta.url)));
if (missing.length) {
  console.error(`Missing Foundry build output (${missing.join(", ")}). Run \`forge build\` in the repo root first.`);
  process.exit(1);
}
