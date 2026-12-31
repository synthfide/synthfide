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

LATER = re.compile(
    r"\s*(?:(?:待补|待处理|待定|以后再|todo|fixme|tbd|to be (?:done|decided)).*|(?:占位符?|placeholder)[\s.。!！]*)$",
    re.I,
)
IGNORE = re.compile(r"^#\s*ignore:(.*)")


def explains(comment):
    """`ignore:` and a few words: three Chinese characters or eight letters, and no "later". eslint.config.mjs asks for the same."""
    found = IGNORE.match(comment)
    reason = found[1] if found else ""
    if LATER.match(reason):
        return False
    return len(re.findall(r"[\u4e00-\u9fff]", reason)) >= 3 or len(re.findall(r"[A-Za-z]", reason)) >= 8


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
    # each place with the names of the functions and classes around it, so the same code elsewhere is another place
    places = [(ast.parse(source), "")]
    for node, scope in places:
        inside = (
            f"{scope}.{node.name}" if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else scope
        )
        places.extend((child, inside) for child in ast.iter_child_nodes(node))
        for handler in getattr(node, "handlers", []):
            if not drops(handler):
                continue
            if any(explains(comments.get(n, "")) for n in range(handler.lineno, handler.end_lineno + 1)):
                continue
            text = " ".join((scope + " " + ast.get_source_segment(source, node) + ast.unparse(handler)).split())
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
