"""An `except` that drops the error must say why: `# ignore: reason` inside it.
丢掉错误的 except，要在里面写明原因：`# ignore: 原因`。

  python tools/lint/handled_errors.py [FILE ...]    # every tracked Python file when none is named

Prints one JSON line for each place; check.mjs compares them with the older ones it knows."""

import ast
import hashlib
import io
import json
import re
import subprocess
import sys
import tokenize

REASON = re.compile(r"^#\s*ignore:\s*\S.{2,}\S")


def nothing(value):
    """Nothing in it: missing, None, False, 0, an empty text or an empty collection."""
    if isinstance(value, (ast.List, ast.Tuple)):
        return not value.elts
    if isinstance(value, ast.Dict):
        return not value.keys
    return value is None or isinstance(value, ast.Constant) and not value.value


def drops(node):
    """The handler only passes, moves on or gives back nothing."""
    return all(
        isinstance(x, (ast.Pass, ast.Continue, ast.Break)) or isinstance(x, ast.Return) and nothing(x.value)
        for x in node.body
    )


def silent(source):
    """(line, key) of the handlers that drop an error without a reason."""
    comments = {
        t.start[0]: t.string
        for t in tokenize.generate_tokens(io.StringIO(source).readline)
        if t.type == tokenize.COMMENT
    }
    found = []
    for node in ast.walk(ast.parse(source)):
        for handler in getattr(node, "handlers", []):
            if not drops(handler):
                continue
            if any(REASON.match(comments.get(n, "")) for n in range(handler.lineno, handler.end_lineno + 1)):
                continue
            text = " ".join((ast.get_source_segment(source, node) + ast.unparse(handler)).split())
            found.append((handler.lineno, hashlib.sha256(text.encode()).hexdigest()[:12]))
    return found


def main(files):
    files = files or subprocess.check_output(["git", "ls-files", "-z", "*.py"], encoding="utf-8").split("\0")[:-1]
    for path in files:
        with open(path, encoding="utf-8") as f:
            for line, key in silent(f.read()):
                print(json.dumps({"file": path, "line": line, "key": key}))


if __name__ == "__main__":
    main(sys.argv[1:])
