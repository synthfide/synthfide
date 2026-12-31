// Large files do not grow. A code file over LARGE is listed with the size it may have; everything else stays under it.
// 大文件不再变大。超过 LARGE 的代码文件都列在清单里，写明最多能多大；其他文件不能超过 LARGE。
export const LARGE = 40_000; // bytes
/** A small fix is free, up to this much in all, so that two people can each make one at the same time. */
export const SLACK = 1_000; // 小修小改不用登记，合计不超过这么多

/** Code written by hand. Tests may grow: a fix brings one. */
const COUNTED = (f) =>
  (/\.([cm]?[jt]s|css|py)$/.test(f) || /^mcp-server\/owner\/page\/.*\.txt$/.test(f)) &&
  !/(^|\/)tests?\/|\.test\.|(^|\/)test_[^/]*\.py$|\.generated\.|\/page\/three\.js$/.test(f);

/**
 * `size` gives a file's bytes. `listed` holds {bytes, least, why}: the size a large file has, the smallest it has been,
 * and the reason when it had to grow again. / bytes 是登记的大小，least 是到过的最小值，比它大就要在 why 写明理由。
 */
export const grown = (files, size, listed) =>
  files.filter(COUNTED).flatMap((file) => {
    const [bytes, was] = [size(file), listed[file]];
    const problem = (message) => [{ file, line: 1, key: "size", message }];
    if (!was)
      return bytes <= LARGE
        ? []
        : problem(
            `This file is ${bytes} bytes; ${LARGE} is the most. Split it by subject. / 这个文件有 ${bytes} 字节，最多 ${LARGE}，请按内容拆开。`,
          );
    if (bytes > was.bytes + SLACK)
      return problem(
        `This large file grew by ${bytes - was.bytes} bytes. Put new code in a file of its own. For a fix that has to be here, set "bytes" to ${bytes} in large-files.json and say why in "why". / 这个大文件又大了 ${bytes - was.bytes} 字节。新代码请放进单独的文件；必须改在这里的修正，把 large-files.json 里的 bytes 改成 ${bytes}，并在 why 写明理由。`,
      );
    if (bytes < was.bytes - SLACK)
      return problem(
        "This large file got smaller. Keep it so: node tools/lint/check.mjs --write / 这个大文件变小了，请运行 node tools/lint/check.mjs --write 记下来。",
      );
    if (!(was.bytes <= was.least) && !((was.why?.trim().length ?? 0) >= 8))
      return problem(
        'Say in "why" in large-files.json what had to be put into this large file / 请在 large-files.json 的 why 里写明为什么必须改在这个大文件里',
      );
    return [];
  });

/** The list with every size brought down to what the file has now, and files that are small again or gone left out. */
export const lower = (files, size, listed) =>
  Object.fromEntries(
    Object.entries(listed)
      .filter(([file]) => files.includes(file) && size(file) > LARGE)
      .map(([file, was]) => {
        const bytes = Math.min(was.bytes, size(file));
        return [file, bytes <= was.least ? { bytes, least: bytes } : { ...was, bytes }];
      }),
  );
