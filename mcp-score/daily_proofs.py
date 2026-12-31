"""Public time proofs for daily manifests. 每日清单的公开时间证明。"""

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from verify_daily import (
    CERTS,
    PUBLIC,
    REKOR,
    TSR,
    b64,
    encode,
    local_roots,
    openssl,
    rekord,
    timestamp_query,
    unb64,
    verify_rekor,
    verify_tsr,
)

DEFAULT_TSA = "https://freetsa.org/tsr"
ENTRIES = "https://rekor.sigstore.dev/api/v1/log/entries"
CONFLICT_EXIT = 9


def _read_response(req, timeout):
    with urlopen(req, timeout=timeout) as response:
        data = response.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024 or getattr(response, "length", 0):
            raise ValueError
        return data


def _run_http(req, timeout):
    # A socket timeout alone restarts as more bytes arrive. Kill the whole
    # operation on expiry, including DNS, redirects, headers and body reads.
    payload = encode([req.full_url, req.headers, b64(req.data) if req.data is not None else None, timeout])
    try:
        result = subprocess.run([sys.executable, __file__], input=payload, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise TimeoutError from None
    if result.returncode == CONFLICT_EXIT:
        raise HTTPError(req.full_url, 409, "Conflict", {"Location": result.stdout.decode()}, None)
    result.check_returncode()
    return result.stdout


def request(url, deadline, body=None, content_type=None):
    timeout = min(8, deadline - time.monotonic())
    if timeout <= 0:
        raise TimeoutError
    headers = {"Content-Type": content_type} if body is not None else {}
    return _run_http(Request(url, body, headers), timeout)


# The archive processes the head, retries and older records serially.
_next_freetsa = 0.0


def request_timestamp(url, deadline, query):
    global _next_freetsa
    host = (urlsplit(url).hostname or "").rstrip(".")
    limited = host == "freetsa.org" or host.endswith(".freetsa.org")
    if limited:
        if _next_freetsa >= deadline:
            raise TimeoutError
        wait = _next_freetsa - time.monotonic()
        if wait > 0:
            time.sleep(wait)
    if time.monotonic() >= deadline:
        raise TimeoutError
    try:
        return request(url, deadline, query, "application/timestamp-query")
    finally:
        if limited:
            # Start the gap after the worker exits, even on a lost reply.
            _next_freetsa = time.monotonic() + 1


def certificate_chain(response, url, deadline):
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding

    token = openssl("-reply", "-token_out", data=response, deadline=deadline)
    pem = openssl("-inform", "DER", "-print_certs", data=token, tool="pkcs7", deadline=deadline)
    certs = x509.load_pem_x509_certificates(pem)
    if not certs:
        raise ValueError
    # Some issuers omit their root from the response.
    missing = {c.issuer for c in certs} - {c.subject for c in certs}
    if missing:
        if url == DEFAULT_TSA:
            certs.append(x509.load_pem_x509_certificate(request("https://freetsa.org/files/cacert.pem", deadline)))
        else:
            for der in local_roots():
                root = x509.load_der_x509_certificate(der)
                if root.subject in missing:
                    certs.append(root)
    return b"".join(c.public_bytes(Encoding.PEM) for c in certs)


def save(path, data):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        part = Path(tmp, path.name)
        part.write_bytes(data)
        part.replace(path)


def stamp(manifest, raw, deadline):
    proof, chain = Path(str(manifest) + TSR), Path(str(manifest) + CERTS)
    if proof.exists() and chain.exists():
        try:
            verify_tsr(raw, proof.read_bytes(), chain.read_bytes(), deadline=deadline)
            return
        except ValueError:
            pass
    query = timestamp_query(raw, deadline)
    urls = os.environ.get("SYNTHFIDE_TSA_URLS", "").strip() or DEFAULT_TSA
    urls = [url for url in re.split(r"[,\s]+", urls) if url.startswith(("https://", "http://"))]
    for i, url in enumerate(urls):
        now = time.monotonic()
        if now >= deadline:
            break
        until = now + (deadline - now) / (len(urls) - i)
        try:
            data = request_timestamp(url, until, query)
            pem = certificate_chain(data, url, until)
            verify_tsr(raw, data, pem, deadline=until)
        except Exception as exc:
            print(f"{manifest.name} timestamp unavailable / 时间戳暂不可用 ({type(exc).__name__})")
            continue
        save(chain, pem)
        save(proof, data)
        return


def log_record(manifest, raw, deadline):
    if json.loads(raw)["key_sha256"] is None:
        return
    proof = Path(str(manifest) + REKOR)
    expected = rekord(raw, (manifest.parent / PUBLIC).read_bytes(), Path(str(manifest) + ".sig").read_bytes())
    if proof.exists():
        try:
            verify_rekor(proof.read_bytes(), expected)
            return
        except Exception:
            pass  # ignore: an unreadable or outdated proof is asked for again below
    proposal = copy.deepcopy(expected)
    proposal["spec"]["data"]["content"] = b64(raw)
    try:
        data = request(ENTRIES, deadline, encode(proposal), "application/json")
    except HTTPError as exc:
        # Recover after a previous POST succeeded but its response was lost.
        if exc.code != 409:
            raise
        uuid = exc.headers.get("Location", "").rsplit("/", 1)[-1]
        data = None
    else:
        ((uuid, entry),) = json.loads(data).items()
        if not entry.get("verification", {}).get("inclusionProof"):
            data = None
    if data is None:
        if not re.fullmatch(r"(?:[0-9a-f]{16})?[0-9a-f]{64}", uuid):
            raise ValueError
        data = request(ENTRIES + "/" + uuid, deadline)
    verify_rekor(data, expected)
    save(proof, data)


def try_timestamp(manifest, deadline):
    try:
        raw = manifest.read_bytes()
    except OSError:
        print(f"{manifest.name} cannot read manifest / 无法读取清单")
        return
    for action, seconds in ((stamp, 24), (log_record, 16)):
        try:
            now = time.monotonic()
            if now >= deadline:
                return
            action(manifest, raw, min(deadline, now + seconds))
        except Exception as exc:
            print(f"{manifest.name} {action.__name__} deferred / 下次重试时间证明 ({type(exc).__name__})")


if __name__ == "__main__":
    url, headers, body, timeout = json.load(sys.stdin.buffer)
    req = Request(url, unb64(body) if body is not None else None, headers)
    try:
        sys.stdout.buffer.write(_read_response(req, timeout))
    except HTTPError as exc:
        if exc.code != 409:
            raise
        sys.stdout.buffer.write(exc.headers.get("Location", "").encode())
        sys.exit(CONFLICT_EXIT)
