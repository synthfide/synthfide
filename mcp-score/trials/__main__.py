"""python -m trials HISTORY_DIR SCAN_DAY > trials.json"""

import json
import sys
from pathlib import Path

import history
import trials


def daily(hdir, day, *, replace=False):
    last = history._last_line(Path(hdir) / "manifest.jsonl")
    if replace:
        if day != history._today() or not last or last["date"] != day:
            raise ValueError("trials_only requires today's daily record")
        return trials.run(day=day)
    if day != history._today() or (last and last["date"] >= day):
        return {}
    return trials.run(day=day)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("history")
    parser.add_argument("day")
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()
    print(json.dumps(daily(args.history, args.day, replace=args.replace)))
