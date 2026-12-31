"""Stable name-only partition shared by the HTML builder and sitemap writer."""

from hashlib import sha256

WIDTH = (1 << 256) * 1_000 // 117_000
INLINE, CONTROL = 901, 902  # numeric sitemap shards, also read by IndexNow


def shard(name):
    value = int.from_bytes(sha256(name.encode("utf-8")).digest(), "big")
    if value < WIDTH:
        return INLINE
    if value < WIDTH * 2:
        return CONTROL
