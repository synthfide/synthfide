/** The problems beyond the known ones, each known place used once, and the known places still there. */
export function compare(problems, known) {
  const left = Object.fromEntries(Object.entries(known).map(([file, keys]) => [file, [...keys]]));
  const still = {};
  const fresh = problems.filter(({ file, key }) => {
    const at = left[file]?.indexOf(key) ?? -1;
    if (at < 0) return true;
    left[file].splice(at, 1);
    (still[file] ??= []).push(key);
    return false;
  });
  return { fresh, still };
}
