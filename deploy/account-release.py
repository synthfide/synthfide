"""An account update can be pinned independently of the current rooms release."""
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path


def select(base, pin):
    if pin is None:
        return base, False
    if not re.fullmatch(r"[0-9a-f]{40} [0-9a-f]{40}", pin):
        raise SystemExit("Invalid account version pair")
    parent, version = pin.split()
    if parent != base:
        raise SystemExit("Reconcile the account release before changing the rooms version")
    return version, True


def verify(repo, base, version):
    def git(*args):
        return subprocess.check_output(["git", "-C", repo, *args]).strip()
    if git("rev-parse", "HEAD").decode() != version:
        raise SystemExit("Account checkout mismatch")
    git("merge-base", "--is-ancestor", base, version)
    # No changed room, pass, database schema, service configuration or shared source files.
    allowed = {
        b"mcp-server/keys/owner.ts", b"mcp-server/keys/worker.mjs",
        b"mcp-server/keys/deploy.py", b"mcp-server/keys/test_setup.py",
        b"mcp-server/owner/worker.mjs", b"mcp-server/owner/page/app.txt",
        b"mcp-server/test/owner.test.ts", b"tests/owner-site.test.mjs", b"tests/browser/owner-card.mjs",
    }
    paths = git("diff", "--no-renames", "--name-only", "-z", base, version).split(b"\0")
    if set(paths) - {b""} - allowed:
        raise SystemExit("Account release includes unrelated files")
    if json.loads(Path("site/space.json").read_text())["open"] is not False:
        raise SystemExit("Unexpected space activation")
    with (Path(repo) / "mcp-server/owner/wrangler.toml").open("rb") as config:
        if any(s["binding"] == "ROOMS" for s in tomllib.load(config)["services"]):
            raise SystemExit("Unexpected space binding")


if __name__ == "__main__":
    base = subprocess.check_output(["deploy/space.sh", "version"], text=True).strip()
    pin = Path("deploy/account-version")
    version, isolated = select(base, pin.read_text().strip() if pin.exists() else None)
    if len(sys.argv) == 1:
        print("version=" + version)
        print("account_only=" + str(int(isolated)))
    elif isolated:
        verify(sys.argv[1], base, version)
