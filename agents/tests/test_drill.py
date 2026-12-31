import json
import unittest


class Drill(unittest.TestCase):
    def test_a_failing_test_stops_the_merge(self):
        self.assertEqual(1, 2)  # on purpose, and json above is unused on purpose / 故意失败，上面的 json 也故意没用到
