"""python -m trials HISTORY_DIR SCAN_DAY > trials.json"""
import json
import sys
from pathlib import Path

import history
import trials


def daily(hdir, day):
    last = history._last_line(Path(hdir) / "manifest.jsonl")
    if day != history._today() or (last and last["date"] >= day):
        return {}
    return trials.run(day=day)


if __name__ == "__main__":
    print(json.dumps(daily(*sys.argv[1:])))
