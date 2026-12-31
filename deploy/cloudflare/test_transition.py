import unittest
from unittest import mock
import routes
import split


class Transition(unittest.TestCase):
    def test_large(self):
        worker = lambda n: split.PREFIX + f"{n:02d}"
        live = {"": worker(0)}
        old = ["index.html"]
        for i in range(1, 39):
            prefix = f"mcp/s/{i:02d}/"
            live[prefix] = worker(i)
            old.extend(f"{prefix}{j}/index.html" for j in range(18090 if i <= 22 else 6500))
        table, held = split.allocate(old, live)
        self.assertEqual(table, live)
        paths = (
            old
            + [f"mcp/browse/{i}/index.html" for i in range(3000)]
            + [f"agents/page/{i}/index.html" for i in range(2, 82)]
        )
        table, held = split.allocate(paths, live)
        self.assertTrue({"mcp/browse/", "agents/page/"} <= table.keys())
        self.assertLessEqual(len(held), 100)
        self.assertTrue(all(len(v) + 2 <= split.LIMIT for v in held.values()))
        current = live.copy()

        def verify():
            lookup = split.matcher(current)
            for p in paths:
                prefix = lookup(p.removesuffix("index.html"))
                if p not in held[current[prefix]]:
                    self.fail(p)

        verify()
        for pat in sorted(table, key=len, reverse=True):
            if current.get(pat) != table[pat]:
                current[pat] = table[pat]
                verify()
        self.assertEqual(current, table)

    def test_overflow_and_move(self):
        a, b = split.PREFIX + "00", split.PREFIX + "01"
        live = {"": a, "mcp/api/": b, "mcp/s/": b}
        paths = [f"mcp/api/{j}.json" for j in range(14000)] + [f"mcp/s/{j}/index.html" for j in range(4500)]
        table, held = split.allocate(paths, live)
        self.assertNotEqual(table["mcp/s/"], b)
        self.assertTrue(set(paths) <= held[b])
        self.assertTrue(set(paths[14000:]) <= held[table["mcp/s/"]])
        with self.assertRaisesRegex(SystemExit, b):
            split.allocate(paths + [f"mcp/api/n{i}.json" for i in range(2000)], live)

    def test_partial_hosts_and_account_limit(self):
        a, b = split.PREFIX + "00", split.PREFIX + "01"
        paths = ["mcp/browse/index.html", "mcp/s/x/index.html"]
        table, held = split.allocate(paths, [{"": a}, {"": b, "mcp/browse/": a}])
        self.assertTrue(set(paths) <= held[a])
        self.assertIn(paths[1], held[b])
        with self.assertRaisesRegex(SystemExit, "limit"):
            split.allocate(paths, {"": a}, [str(i) for i in range(100)])

    def test_live_keeps_both_hosts(self):
        a, b = split.PREFIX + "00", split.PREFIX + "01"
        records = [{"pattern": "a.test/*", "script": a}, {"pattern": "b.test/*", "script": b}]
        with (
            mock.patch.object(routes, "zone_id", return_value="z"),
            mock.patch.object(routes, "routes", return_value=records),
            mock.patch.dict(routes.os.environ, CLOUDFLARE_ACCOUNT_ID="test"),
            mock.patch.object(routes, "call", return_value={"result": [{"id": a}, {"id": b}, {"id": "other"}]}),
        ):
            snapshot = routes.live({"a.test", "b.test"})
        self.assertEqual(snapshot, {"snapshots": [{"": a}, {"": b}], "occupied": [a, b, "other"]})

    def test_growing_prefix_is_split_before_running_out_of_room(self):
        a, b = split.PREFIX + "00", split.PREFIX + "01"
        paths = [f"mcp/api/{i:05}.json" for i in range(split.CAP + 100)]
        table, held = split.allocate(paths, {"": a, "mcp/api/": b})
        self.assertTrue(set(paths) <= held[b])
        lookup = split.matcher(table)
        counts = {}
        for p in paths:
            w = table[lookup(p)]
            counts[w] = counts.get(w, 0) + 1
            self.assertIn(p, held[w])
        self.assertLessEqual(max(counts.values()), split.CAP)

    def test_rerun_after_a_switch_stopped_between_two_hosts(self):
        a, b, c = (split.PREFIX + f"{i:02d}" for i in range(3))
        paths = ["index.html"] + [f"mcp/s/{j}/index.html" for j in range(50)]
        # c holds only this prefix, and only on the host whose routes come first
        for snapshots in ([{"": a, "mcp/s/": c}, {"": a, "mcp/s/": b}], [{"": a, "mcp/s/": b}, {"": a, "mcp/s/": c}]):
            table, held = split.allocate(paths, snapshots, [a, b, c])
            for live in snapshots:
                current = dict(live)
                for pat in [None] + sorted(table, key=len, reverse=True):
                    if pat is not None:
                        current[pat] = table[pat]
                    lookup = split.matcher(current)
                    for p in paths:
                        self.assertIn(p, held[current[lookup(p.removesuffix("index.html"))]])
