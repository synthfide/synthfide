"""Private scan inputs, addressed by the fingerprint in the daily snapshot."""

import gzip
import tempfile
from pathlib import Path

import retention as R
import verify_daily as V

BLOCK = 32 * 1024 * 1024


def pack(data, files, tree):
    for name in files:
        with (data / name).open("rb") as source:
            number = 0
            while block := source.read(BLOCK):
                part = tree / name / f"{number:08d}.gz"
                part.parent.mkdir(parents=True, exist_ok=True)
                part.write_bytes(gzip.compress(block, compresslevel=3, mtime=0))
                number += 1
    (tree / "files.json").write_bytes(V.encode(files))


def unpack(folder, files, paths, read):
    if read("files.json") != V.encode(files):
        raise ValueError("Scan inventory differs / 扫描文件列表不符")
    for name, expected in files.items():
        dest = folder / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("wb") as out:
            for part in sorted(p for p in paths if p.startswith(name + "/")):
                out.write(gzip.decompress(read(part)))
        if V.file_digest(dest.open("rb")) != expected:
            raise ValueError("Scan files differ / 扫描文件内容不符")


def transfer(key, fingerprint, files, folder, *, save_from=None):
    """Read back into a fresh repository, including on retries of an existing scan."""
    if not key.strip():
        raise ValueError("Private scan storage unavailable / 无法保存私有扫描原件")
    ref = "refs/heads/rebuild/" + fingerprint
    with tempfile.TemporaryDirectory() as root:
        tmp = Path(root)
        remote, env = R.connect(tmp, key)
        repo = tmp / "readback"
        repo.mkdir()
        R.git(repo, "init", "--bare", "-q")
        if not R.git(repo, "ls-remote", "--heads", remote, ref, env=env):
            if save_from is None:
                return False
            tree = tmp / "inputs"
            tree.mkdir()
            R.git(tree, "init", "-q")
            pack(save_from, files, tree)
            R.git(tree, "-c", "core.autocrlf=false", "add", "-f", "--", ".")
            revision = R.git(tree, "commit-tree", R.git(tree, "write-tree"), "-m", "Daily scan inputs")
            R.git(tree, "push", "-q", remote, f"{revision}:{ref}", env=env)
        R.git(repo, "fetch", "--depth=1", "--no-tags", "-q", remote, ref, env=env)
        paths = R.git(repo, "ls-tree", "-r", "--name-only", "FETCH_HEAD").splitlines()
        unpack(folder, files, paths, lambda name: V.original(repo, "FETCH_HEAD", name))
        return True
