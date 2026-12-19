"""IndexNow announces each listed page once, only after the host serves the key, and never fails a deploy."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import indexnow as I  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
KEY = I.key_of(ROOT)


def site(urls, per_file=3):
    d = tempfile.mkdtemp()
    for n, i in enumerate(range(0, len(urls), per_file), 1):
        body = "".join(f"<url><loc>{u.replace('&', '&amp;')}</loc></url>\n" for u in urls[i:i + per_file])
        open(os.path.join(d, f"sitemap-{n}.xml"), "w").write(f'<urlset xmlns="x">\n{body}</urlset>\n')
    return d


class Http:
    def __init__(self, key_status=200, key_body=KEY, post_status=202):
        self.key_status, self.key_body, self.post_status, self.posts = key_status, key_body, post_status, []

    def __call__(self, url, data=None):
        if data is None:
            return self.key_status, self.key_body.encode()
        self.posts.append((url, data))
        return self.post_status, b""


H = "https://synthfide.com"
PAGES = [H + "/", H + "/mcp/", H + "/agents/", H + "/mcp/s/a/", H + "/mcp/s/b/", H + "/agents/a/x.com/", H + "/q?a=1&b=2"]


class IndexNow(unittest.TestCase):
    def setUp(self):
        self.state = os.path.join(tempfile.mkdtemp(), "state.json")

    def test_key_file_is_served_from_the_repository_root_and_holds_its_name(self):
        self.assertRegex(KEY, r"^[0-9a-f]{32}$")
        self.assertEqual(open(os.path.join(ROOT, KEY + ".txt")).read().strip(), KEY)

    def test_sitemaps_are_read_in_numeric_order_and_entities_decoded(self):
        urls = [H + f"/p{i}/" for i in range(25)]
        self.assertEqual(I.site_urls(site(urls, per_file=2)), urls)  # sitemap-10 after sitemap-9
        self.assertIn(H + "/q?a=1&b=2", I.site_urls(site(PAGES)))

    def test_nothing_is_sent_before_the_host_serves_the_key(self):
        for http in (Http(key_status=404), Http(key_body="other"), Http(key_status=0)):
            self.assertEqual(I.run(site(PAGES), self.state, H, root=ROOT, http=http), 0)
            self.assertEqual(http.posts, [])
            self.assertFalse(os.path.exists(self.state))

    def test_each_page_is_sent_once_with_the_key_and_its_location(self):
        s, http = site(PAGES), Http()
        self.assertEqual(I.run(s, self.state, H, root=ROOT, http=http), len(PAGES) + 1)  # + llms.txt
        url, body = http.posts[0]
        self.assertEqual(url, I.ENDPOINT)
        self.assertEqual(body["host"], "synthfide.com")
        self.assertEqual(body["key"], KEY)
        self.assertEqual(body["keyLocation"], f"{H}/{KEY}.txt")
        self.assertEqual(body["urlList"][:4], [H + "/", H + "/mcp/", H + "/agents/", H + "/llms.txt"])
        self.assertEqual(len(set(body["urlList"])), len(body["urlList"]))
        # the next run sends only the pages rebuilt every time, and a new page
        http2 = Http()
        I.run(site(PAGES + [H + "/mcp/s/new/"]), self.state, H, root=ROOT, http=http2)
        self.assertEqual(http2.posts[0][1]["urlList"], [H + "/", H + "/mcp/", H + "/agents/", H + "/llms.txt", H + "/mcp/s/new/"])

    def test_a_backlog_is_spread_over_runs_at_most_max_each(self):
        urls = [H + "/"] + [H + f"/p{i}/" for i in range(20)]
        s = site(urls)
        seen = []
        for _ in range(6):
            http = Http()
            I.run(s, self.state, H, limit=6, root=ROOT, http=http)
            if http.posts:
                lst = http.posts[0][1]["urlList"]
                self.assertLessEqual(len(lst), 6)
                seen += lst
        self.assertTrue(set(urls) <= set(seen))

    def test_a_refusal_records_nothing_so_the_next_run_retries(self):
        http = Http(post_status=429)
        self.assertEqual(I.run(site(PAGES), self.state, H, root=ROOT, http=http), 0)
        self.assertFalse(os.path.exists(self.state))
        http = Http()
        I.run(site(PAGES), self.state, H, root=ROOT, http=http)
        self.assertEqual(len(http.posts[0][1]["urlList"]), len(PAGES) + 1)

    def test_pages_of_another_host_are_never_sent(self):
        http = Http()
        I.run(site(PAGES + ["https://evil.example/x"]), self.state, H, root=ROOT, http=http)
        self.assertNotIn("https://evil.example/x", http.posts[0][1]["urlList"])

    def test_a_damaged_state_file_starts_over(self):
        open(self.state, "w").write("{not json")
        http = Http()
        I.run(site(PAGES), self.state, H, root=ROOT, http=http)
        self.assertEqual(len(http.posts[0][1]["urlList"]), len(PAGES) + 1)

    def test_one_request_never_exceeds_the_protocol_limit(self):
        self.assertEqual(I.PER_REQUEST, 10_000)
        urls = [H + f"/p{i}/" for i in range(10_050)]
        self.assertEqual(len(I.pick(urls, set(), "synthfide.com", 10**9)), 10_051)  # pick itself does not cap (+ llms.txt)
        http = Http()
        I.run(site(urls, per_file=45_000), self.state, H, limit=10**9, root=ROOT, http=http)
        self.assertEqual(len(http.posts[0][1]["urlList"]), 10_000)


if __name__ == "__main__":
    unittest.main()
