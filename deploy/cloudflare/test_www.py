import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import www  # noqa: E402


class Www(unittest.TestCase):
    def connect(self, routes=(), records=()):
        calls = []

        def call(method, path, body=None):
            if method != "GET":
                calls.append((method, path, body))
            return {
                "result": [{"id": "z"}]
                if path.startswith("/zones?")
                else list(records)
                if "dns_records?" in path
                else list(routes)
            }

        with mock.patch.object(www.routes, "call", call), mock.patch("builtins.print"):
            www.connect()
        return calls

    def test_the_route_comes_before_the_record_and_the_target_stays(self):
        record = dict(id="r", type="CNAME", content="synthfide.github.io", proxied=False)
        self.assertEqual(
            self.connect(records=[record]),
            [
                ("POST", "/zones/z/workers/routes", {"pattern": "www.synthfide.com/*", "script": "synthfide-www"}),
                ("PATCH", "/zones/z/dns_records/r", {"proxied": True}),
            ],
        )

    def test_a_second_run_changes_nothing(self):
        self.assertEqual(
            self.connect(
                [dict(pattern="www.synthfide.com/*", script="synthfide-www")],
                [dict(id="r", type="CNAME", content="x", proxied=True)],
            ),
            [],
        )

    def test_a_route_of_another_worker_is_left_alone(self):
        with self.assertRaises(SystemExit):
            self.connect([dict(pattern="www.synthfide.com/*", script="other")])

    def test_check_wants_the_same_address_on_the_main_name(self):
        good = lambda url: (301, url.replace("www.", ""))
        with mock.patch("builtins.print"), mock.patch.object(www, "answer", good):
            www.check([0])
        with (
            mock.patch.object(www, "answer", lambda url: (301, "https://synthfide.com/")),
            self.assertRaises(SystemExit),
        ):
            www.check([0])

    def test_the_name_does_not_start_like_the_site_workers(
        self,
    ):  # routes.apply removes unused synthfide-site-* Workers
        config = open(os.path.join(HERE, "www", "wrangler.toml"), encoding="utf-8").read()
        self.assertIn(f'name = "{www.WORKER}"', config)
        self.assertFalse(www.WORKER.startswith(www.routes.PREFIX))


if __name__ == "__main__":
    unittest.main()
