import unittest

from nkt_agent.analysis import InputError
from nkt_agent.thinning import mean_thinning_rate, thinning_scenario


class ThinningTests(unittest.TestCase):
    def test_analog_hits_threshold_at_inclusive_horizon(self):
        rate = mean_thinning_rate(7.0, 6.4, 60)
        result = thinning_scenario(6.1, 5.5, rate, 60)
        self.assertAlmostEqual(rate, 3.65)
        self.assertAlmostEqual(result["days_to_limit"], 60)
        self.assertAlmostEqual(result["wall_at_horizon_mm"], 5.5)
        self.assertTrue(result["reaches_limit_by_horizon_under_assumptions"])
        self.assertIsNone(result["probability_reaching_limit_by_horizon"])

    def test_short_horizon_and_zero_rate_do_not_reach_limit(self):
        self.assertFalse(thinning_scenario(6.1, 5.5, 3.65, 59)["reaches_limit_by_horizon_under_assumptions"])
        result = thinning_scenario(6.1, 5.5, mean_thinning_rate(6, 6, 60), 60)
        self.assertIsNone(result["days_to_limit"])
        self.assertEqual(result["wall_at_horizon_mm"], 6.1)
        self.assertFalse(result["reaches_limit_by_horizon_under_assumptions"])

    def test_already_below_limit(self):
        result = thinning_scenario(5, 5.5, 0, 60)
        self.assertEqual(result["days_to_limit"], 0)
        self.assertTrue(result["reaches_limit_by_horizon_under_assumptions"])

    def test_rejects_invalid_values(self):
        for earlier, later, days in ((7, 7.1, 60), (7, 6.4, 0), (float("inf"), 6.4, 60)):
            with self.subTest(earlier=earlier, later=later, days=days), self.assertRaises(InputError):
                mean_thinning_rate(earlier, later, days)
        for current, limit, rate, horizon in ((5, 0, 1, 60), (5, 4, -1, 60), (5, 4, 1, float("nan"))):
            with self.subTest(current=current, limit=limit, rate=rate, horizon=horizon), self.assertRaises(InputError):
                thinning_scenario(current, limit, rate, horizon)
