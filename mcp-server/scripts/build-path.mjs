export function built(file) {
  const testDist = process.env.VITEST && process.env.SF_TEST_DIST;
  return new URL(file, testDist || new URL("../dist/", import.meta.url));
}
