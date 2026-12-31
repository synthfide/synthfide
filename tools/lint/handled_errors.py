"""An `except Exception` that only passes or continues must say why: `# ignore: reason` inside the block.
只写 pass 或 continue 的 except Exception，要在块内写明原因：`# ignore: 原因`。

  python tools/lint/handled_errors.py [FILE ...]    # every tracked Python file when none is named"""

import ast
import re
import subprocess
import sys

REASON = re.compile(r"#.*\bignore:\s*\S.{4,}")


def broad(kind):
    """Whether it catches everything: a bare except, Exception or BaseException, alone or in a tuple."""
    kinds = kind.elts if isinstance(kind, ast.Tuple) else [kind]
    return any(k is None or isinstance(k, ast.Name) and k.id in ("Exception", "BaseException") for k in kinds)


def silent(source):
    """Line numbers of the handlers that drop an error without a reason."""
    lines = source.splitlines()
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.ExceptHandler) or not broad(node.type):
            continue
        if not all(isinstance(x, (ast.Pass, ast.Continue)) for x in node.body):
            continue
        if not any(REASON.search(line) for line in lines[node.lineno - 1 : node.end_lineno]):
            found.append(node.lineno)
    return found


def main(files):
    files = files or subprocess.check_output(["git", "ls-files", "-z", "*.py"], encoding="utf-8").split("\0")[:-1]
    bad = 0
    for path in files:
        with open(path, encoding="utf-8") as f:
            for line in silent(f.read()):
                bad += 1
                print(f"{path}:{line}: say why this error is safe to ignore (# ignore: reason), log it or raise it")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
