"""The scan's raw readings (whole cards, keys, statements) are kept between runs in the Actions cache only encrypted,
so a copy of a card that its owner has since corrected can be read from the cache by no one without the deploy key.

  python cache_crypt.py seal   PLAIN SEALED    encrypt (the key is derived from CLOUDFLARE_API_TOKEN)
  python cache_crypt.py open   SEALED PLAIN    decrypt; a missing, foreign or damaged file gives no readings (a full scan)
Without CLOUDFLARE_API_TOKEN nothing is sealed or opened.
"""

import base64, hashlib, hmac, os, sys


def key():
    t = os.environ.get("CLOUDFLARE_API_TOKEN", "")
    if not t:
        return None
    return base64.urlsafe_b64encode(hmac.new(t.encode(), b"synthfide-agent-cache-v1", hashlib.sha256).digest())


def main(argv):
    from cryptography.fernet import Fernet, InvalidToken

    k = key()
    if not k:
        print("no deploy key: the cache is not used")
        return 0
    f = Fernet(k)
    if argv[1] == "seal":
        with open(argv[2], "rb") as a, open(argv[3] + ".tmp", "wb") as b:
            b.write(f.encrypt(a.read()))
        os.replace(argv[3] + ".tmp", argv[3])
    elif argv[1] == "open":
        try:
            with open(argv[2], "rb") as a:
                data = f.decrypt(a.read())
        except (FileNotFoundError, InvalidToken, ValueError) as e:
            print("no cached readings:", type(e).__name__)
            return 0
        with open(argv[3] + ".tmp", "wb") as b:
            b.write(data)
        os.replace(argv[3] + ".tmp", argv[3])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
