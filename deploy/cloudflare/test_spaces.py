import contextlib
import io
import sqlite3
import unittest
from unittest.mock import patch

import spaces

DAY = 86400
TABLES = """CREATE TABLE logins(provider,subject,account);CREATE TABLE profiles(id,account);
CREATE TABLE pairs(id,a,b);CREATE TABLE spaces(place,host,pair,joined);CREATE TABLE space_seen(place,at);
INSERT INTO logins VALUES('github','7','me'),('email','7','someone');
INSERT INTO profiles VALUES('did:key:zTest','trial'),('did:key:zFar','far');
INSERT INTO pairs VALUES('p1','me','trial'),('p2','me','far');"""


def count(rows):
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(TABLES + rows)
    return dict(db.execute(spaces.COUNT, ["7", '["zTest"]']).fetchone())


class Spaces(unittest.TestCase):
    def test_a_space_is_its_hosts(self):
        r = count("""INSERT INTO spaces VALUES('a','me',NULL,0),('b','trial',NULL,0),('c','me','p1',1),
            ('asked','me','p2',0),('with','me','p2',1),('far','far',NULL,0),('mail','someone',NULL,0);
            INSERT INTO space_seen VALUES('a',900),('with',300),('far',500);""")
        self.assertEqual([r["spaces"], r["others"], r["seen"], r["gaps"], r["known"]], [7, 2, 500, 1, 1])

    def test_no_space_at_all(self):
        r = count("")
        self.assertEqual([r["spaces"], r["others"]], [0, 0])
        self.assertIn("没有别人的空间", spaces.letter(r, 0)[1])

    def test_the_email_says_what_is_not_on_record(self):
        r = {"spaces": 9, "others": 3, "seen": 1000 * DAY, "gaps": 1}
        self.assertIn("最近一次有人进是 4 天前（有的空间没有记录）", spaces.letter(r, 5 * DAY + 9)[1])
        self.assertIn("多久没人进：没有记录", spaces.letter({**r, "seen": None}, 0)[1])

    def test_an_owner_who_is_not_found_stops_it(self):
        with patch.object(spaces.pathlib.Path, "read_text", return_value='[vars]\nSTATS_OWNER_ID="7"'):
            with self.assertRaises(SystemExit):
                spaces.numbers(lambda sql, params: [{"known": 0}])

    def test_the_numbers_go_into_the_email_only(self):
        r = {"spaces": 4321, "others": 987, "seen": None, "gaps": 1, "known": 1}
        for how in ("read", "mail"):
            with (
                patch.object(spaces.rescue, "named", return_value="d"),
                patch.object(spaces, "numbers", return_value=r),
                patch.object(spaces.usage, "post") as post,
                contextlib.redirect_stdout(io.StringIO()) as out,
            ):
                spaces.main([how])
            self.assertEqual(post.call_count, how == "mail")
            self.assertNotRegex(out.getvalue(), r"\d")

    def test_a_failure_shows_no_number_either(self):
        r = {"spaces": 4321, "others": 987, "seen": None, "gaps": 1, "known": 1}
        with (
            patch.object(spaces.rescue, "named", return_value="d"),
            patch.object(spaces, "numbers", return_value=r),
            patch.dict(spaces.os.environ, {"RESEND_API_KEY": "k"}),
            patch.object(
                spaces.usage.urllib.request,
                "urlopen",
                side_effect=spaces.usage.urllib.error.HTTPError("u", 500, "m", {}, io.BytesIO(b"4321")),
            ),
            self.assertRaises(RuntimeError) as e,
        ):
            spaces.main(["mail"])
        self.assertNotIn("4321", str(e.exception))


if __name__ == "__main__":
    unittest.main()
