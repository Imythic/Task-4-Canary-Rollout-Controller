"""Three tests of the rule with small made-up numbers.

    python -m unittest -v
"""
import unittest

from canary_rule import judge_run, should_stop

CHOSEN = dict(ratio=3.0, min_requests=200, min_gap=0.005)


class TestRule(unittest.TestCase):
    def test_stops_when_new_version_clearly_has_more_errors(self):
        # old: 2 errors in 1000 (0.2%), new: 10 errors in 250 (4%)
        self.assertTrue(should_stop(1000, 2, 250, 10, **CHOSEN))

    def test_goes_on_with_too_few_requests(self):
        # new version looks bad (5 errors in 100 = 5%), but 100 requests is too few to judge
        self.assertFalse(should_stop(1000, 2, 100, 5, **CHOSEN))

    def test_goes_on_when_both_versions_have_the_same_errors(self):
        # a database problem hits both: old 30 in 1000 (3%), new 9 in 300 (3%) -> not the release's fault
        self.assertFalse(should_stop(1000, 30, 300, 9, **CHOSEN))

    def test_skips_warm_up_minutes(self):
        # minute 0 is bad (cold cache), then the new version is fine -> never stop
        minutes = {
            0: {"baseline": [1000, 1], "canary": [300, 30]},
            1: {"baseline": [1000, 1], "canary": [300, 30]},
            2: {"baseline": [1000, 1], "canary": [300, 0]},
            3: {"baseline": [1000, 1], "canary": [300, 0]},
        }
        self.assertIsNone(judge_run(minutes, window=None, warmup=2, **CHOSEN))
        self.assertEqual(judge_run(minutes, window=None, warmup=0, **CHOSEN), 0)


if __name__ == "__main__":
    unittest.main()
