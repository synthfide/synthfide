"""Enabled only for workflow commands. Count HTTP request headers handed to the transport."""

import atexit
import os
import re
import sys
import threading

path = os.environ.get("SCORE_REQUESTS")
count = 0
lock = threading.Lock()


def observe(event, args):
    global count
    if event == "http.client.send":
        data = args[1]
        if isinstance(data, bytes) and re.match(rb"[A-Z]+ [^\r\n ]+ HTTP/1\.[01]\r\n", data):
            with lock:
                count += 1


def report():
    with open(path, "a") as out:
        print(count, file=out)


if path:
    sys.addaudithook(observe)
    atexit.register(report)
