"""IndexNow announces each listed page once, only after the host serves the key, and never fails a deploy."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import indexnow as I  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
KEY = "0123456789abcdef0123456789abcdef"  # a stand-in: the real key is derived from a deploy secret


def site(urls, per_file=3, extra=()):
    d = tempfile.mkdtemp()
    for n, i in enumerate(range(0, len(urls), per_file), 1):
        body = "".join(f"<url><loc>{u.replace('&', '&amp;')}</loc></url>\n" for u in urls[i:i + per_file])
        open(os.path.join(d, f"sitemap-{n}.xml"), "w").write(f'<urlset xmlns="x">\n{body}</urlset>\n')
    for name in extra:
        open(os.path.join(d, name), "w").write("<loc>https://synthfide.com/not-a-shard/</loc>")
    return d


class Http:
    def __init__(self, key_status=200, key_body=KEY, post_status=200):
        self.key_status, self.key_body, self.post_status, self.posts = key_status, key_body, post_status, []

    def __call__(self, url, data=None):
        if data is None:
            return self.key_status, self.key_body.encode()
        self.posts.append((url, data))
        return self.post_status, b""

    def sent(self, i=0):
        return self.posts[i][1]["urlList"]


H = "https://synthfide.com"
ALWAYS = [H + "/", H + "/mcp/", H + "/agents/"]
PAGES = ALWAYS + [H + "/mcp/s/a/", H + "/mcp/s/b/", H + "/agents/a/x.com/", H + "/q?a=1&b=2"]


class IndexNow(unittest.TestCase):
    def setUp(self):
        self.state = os.path.join(tempfile.mkdtemp(), "state.json")

    def go(self, s, http, **k):
        k.setdefault("key", KEY)
        return I.run(s, self.state, H, http=http, **k)

    def test_no_key_file_in_the_repository(self):
        self.assertEqual([n for n in os.listdir(ROOT) if I.KEY.match(n[:-4]) and n.endswith(".txt")], [])

    def test_without_a_key_nothing_is_sent(self):
        os.environ.pop("INDEXNOW_KEY", None)
        http = Http()
        self.assertEqual(I.run(site(PAGES), self.state, H, http=http), 0)
        self.assertEqual(http.posts, [])
        os.environ["INDEXNOW_KEY"] = "not-a-key"
        self.assertIsNone(I.key_from_env())
        os.environ["INDEXNOW_KEY"] = KEY
        self.assertEqual(I.key_from_env(), KEY)
        del os.environ["INDEXNOW_KEY"]

    def test_sitemaps_are_read_in_numeric_order_and_other_files_ignored(self):
        urls = [H + f"/p{i}/" for i in range(25)]
        self.assertEqual(I.site_urls(site(urls, per_file=2, extra=["sitemap-index.xml", "sitemap-1.xml.bak"])), urls)
        self.assertIn(H + "/q?a=1&b=2", I.site_urls(site(PAGES)))

    def test_nothing_is_sent_before_the_host_serves_the_key(self):
        for http in (Http(key_status=404), Http(key_body="other"), Http(key_status=0)):
            self.assertEqual(self.go(site(PAGES), http), 0)
            self.assertEqual(http.posts, [])
            self.assertFalse(os.path.exists(self.state))

    def test_each_page_is_sent_once_with_the_key_and_its_location(self):
        http = Http()
        self.assertEqual(self.go(site(PAGES), http), len(PAGES))
        url, body = http.posts[0]
        self.assertEqual(url, I.ENDPOINT)
        self.assertEqual((body["host"], body["key"], body["keyLocation"]), ("synthfide.com", KEY, f"{H}/{KEY}.txt"))
        self.assertEqual(body["urlList"][:3], ALWAYS)
        http2 = Http()
        self.go(site(PAGES + [H + "/mcp/s/new/"]), http2)
        self.assertEqual(http2.sent(), ALWAYS + [H + "/mcp/s/new/"])

    def test_a_backlog_moves_on_even_with_a_tiny_limit(self):
        urls = ALWAYS + [H + f"/p{i}/" for i in range(20)]
        s, seen = site(urls), []
        for _ in range(25):
            http = Http()
            self.go(s, http, limit=2)
            if http.posts:
                self.assertLessEqual(len(http.sent()), 2)
                seen += http.sent()
        self.assertTrue(set(urls) - set(ALWAYS) <= set(seen))

    def test_limit_must_be_positive(self):
        for bad in (0, -1):
            with self.assertRaises(ValueError):
                self.go(site(PAGES), Http(), limit=bad)

    def test_one_request_never_exceeds_the_protocol_limit(self):
        urls = [H + f"/p{i}/" for i in range(10_050)]
        http = Http()
        self.go(site(urls, per_file=45_000), http, limit=10**9)
        self.assertEqual(len(http.sent()), 10_000)

    def test_202_before_the_key_is_confirmed_keeps_pages_pending_and_retries_daily(self):
        s = site(PAGES)
        http = Http(post_status=202)
        self.go(s, http, now=1000)
        first = http.sent()
        for t in (1000 + 3600, 1000 + I.RETRY_PENDING - 1):  # too soon: nothing sent
            h = Http(post_status=202)
            self.go(s, h, now=t)
            self.assertEqual(h.posts, [])
        h = Http(post_status=202)
        self.go(s, h, now=1000 + I.RETRY_PENDING)
        self.assertEqual(h.sent(), first)  # sent again, still pending
        h = Http(post_status=200)
        self.go(s, h, now=1000 + 2 * I.RETRY_PENDING)
        self.assertEqual(h.sent(), first)  # confirmed now
        st = I.load(self.state, "synthfide.com")
        self.assertTrue(st["confirmed"])
        self.assertEqual(st["pending"], [])
        self.assertTrue(set(first) <= st["sent"])
        h = Http(post_status=202)  # after confirmation a 202 counts as accepted
        self.go(site(PAGES + [H + "/n/"]), h, now=1000 + 2 * I.RETRY_PENDING + 1)
        self.assertIn(H + "/n/", I.load(self.state, "synthfide.com")["sent"])

    def test_a_refusal_records_nothing_so_the_next_run_retries(self):
        for code in (400, 403, 422, 429, 0):
            http = Http(post_status=code)
            self.assertEqual(self.go(site(PAGES), http), 0)
            self.assertFalse(os.path.exists(self.state))
        http = Http()
        self.go(site(PAGES), http)
        self.assertEqual(len(http.sent()), len(PAGES))

    def test_pages_of_another_host_are_never_sent(self):
        http = Http()
        self.go(site(PAGES + ["https://evil.example/x", "https://synthfide.com.evil.example/x"]), http)
        self.assertTrue(all(u.startswith(H + "/") for u in http.sent()))

    def test_a_damaged_state_file_starts_over(self):
        for bad in ("{not json", "[{}]", "[null]", '{"sent":[null,1,"https://evil.example/x"],"pending":"x","pending_at":"y","confirmed":"yes"}'):
            open(self.state, "w").write(bad)
            http = Http()
            self.go(site(PAGES), http)
            self.assertEqual(len(http.sent()), len(PAGES), bad)
            json.load(open(self.state))  # saved again, readable


if __name__ == "__main__":
    unittest.main()
