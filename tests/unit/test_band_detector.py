"""
Unit tests for Stage 6 Control Bands Anomaly Detector.
"""

import unittest

from ai_sdlc.tools.band_detector import BandDetector, Tier


class TestBandDetector(unittest.TestCase):
    def setUp(self):
        self.detector = BandDetector()
        self.metric_config = {
            "name": "daily_llm_cost_usd",
            "direction": "increase",
            "min_absolute_change": 5.0,
            "tier_3_action": "open_intent_pr",
            "min_baseline_points": 14,
        }

    def test_insufficient_baseline_data(self):
        # Only 5 baseline points, but 14 required
        baseline = [10.0, 11.0, 10.5, 9.8, 10.2]
        result = self.detector.evaluate(
            current_value=15.0, baseline_points=baseline, metric_config=self.metric_config
        )
        self.assertEqual(result.tier, Tier.INSUFFICIENT_DATA)
        self.assertFalse(result.action_required)

    def test_normal_variation_returns_log_tier(self):
        # 14 points around 10.0 with stddev ~ 1.0
        baseline = [10.0 + (i % 3 - 1) * 0.5 for i in range(14)]
        result = self.detector.evaluate(
            current_value=10.5, baseline_points=baseline, metric_config=self.metric_config
        )
        self.assertEqual(result.tier, Tier.LOG)
        self.assertFalse(result.action_required)

    def test_below_min_absolute_change_stays_log_tier(self):
        # Flat baseline of 1.0, current = 3.0 (increase = 2.0 < min_absolute_change 5.0)
        baseline = [1.0] * 14
        result = self.detector.evaluate(
            current_value=3.0, baseline_points=baseline, metric_config=self.metric_config
        )
        self.assertEqual(result.tier, Tier.LOG)
        self.assertFalse(result.action_required)

    def test_moderate_deviation_returns_diagnose_tier(self):
        # Mean = 10.0, stddev ~ 0.462. For z ~ 2.5 sigma, delta ~ 1.15 -> current = 11.15
        config = dict(self.metric_config, min_absolute_change=1.0)
        baseline = [9.0, 11.0, 10.0, 10.0, 9.5, 10.5, 9.8, 10.2, 9.7, 10.3, 10.1, 9.9, 10.0, 10.0]
        result = self.detector.evaluate(
            current_value=11.15, baseline_points=baseline, metric_config=config
        )
        self.assertEqual(result.tier, Tier.DIAGNOSE)
        self.assertEqual(result.action, "diagnose")

    def test_critical_spike_returns_act_tier(self):
        # Mean = 10.0, stddev ~ 1.0. Current = 25.0 (delta = 15.0, z > 10.0 sigma)
        baseline = [9.0, 11.0, 10.0, 10.0, 9.5, 10.5, 9.8, 10.2, 9.7, 10.3, 10.1, 9.9, 10.0, 10.0]
        result = self.detector.evaluate(
            current_value=25.0, baseline_points=baseline, metric_config=self.metric_config
        )
        self.assertEqual(result.tier, Tier.ACT)
        self.assertTrue(result.action_required)
        self.assertEqual(result.action, "open_intent_pr")

    def test_default_sigma_and_per_metric_sigma_overrides(self):
        # 7 points with exact mean=10.0 and sample stddev=1.0
        # sum((x-10)^2) = (-1)^2 + (-1)^2 + (-1)^2 + 0 + 1^2 + 1^2 + 1^2 = 6 -> /6 = 1.0
        baseline = [9.0, 9.0, 9.0, 10.0, 11.0, 11.0, 11.0]
        detector = BandDetector(
            default_sigma={"log": 1.0, "diagnose": 1.5, "act": 2.5},
            min_baseline_points=7,
        )
        base_cfg = {"name": "latency_ms", "direction": "upper", "action_on_act": "draft_intent"}

        act_result = detector.evaluate(current_value=12.6, baseline_points=baseline, metric_config=base_cfg)
        self.assertEqual(act_result.tier, Tier.ACT)
        self.assertTrue(act_result.action_required)
        self.assertEqual(act_result.action, "draft_intent")

        override_cfg = dict(base_cfg, sigma={"log": 1.0, "diagnose": 2.0, "act": 3.0})
        diag_result = detector.evaluate(current_value=12.6, baseline_points=baseline, metric_config=override_cfg)
        self.assertEqual(diag_result.tier, Tier.DIAGNOSE)
        self.assertTrue(diag_result.action_required)
        self.assertEqual(diag_result.action, "diagnose")

        defaults_cfg = {
            "name": "latency_ms",
            "direction": "upper",
            "defaults": {"sigma": {"log": 1.0, "diagnose": 1.5, "act": 2.5}, "min_baseline_points": 7},
        }
        res_from_defaults = BandDetector().evaluate(
            current_value=12.6, baseline_points=baseline, metric_config=defaults_cfg
        )
        self.assertEqual(res_from_defaults.tier, Tier.ACT)
        self.assertEqual(res_from_defaults.action, "open_intent_pr")

    def test_invalid_sigma_and_min_baseline_points_raise_value_error(self):
        baseline = [9.0, 9.0, 9.0, 10.0, 11.0, 11.0, 11.0]
        invalid_sigmas = [
            {"log": 0.0, "diagnose": 2.0, "act": 3.0},
            {"log": -1.0, "diagnose": 2.0, "act": 3.0},
            {"log": True, "diagnose": 2.0, "act": 3.0},
            {"log": float("nan"), "diagnose": 2.0, "act": 3.0},
            {"log": float("inf"), "diagnose": 2.0, "act": 3.0},
            {"log": 2.0, "diagnose": 2.0, "act": 3.0},
            {"log": 1.0, "diagnose": 3.5, "act": 3.0},
        ]
        for bad_sigma in invalid_sigmas:
            with self.subTest(bad_sigma=bad_sigma):
                with self.assertRaises(ValueError):
                    BandDetector(default_sigma=bad_sigma)
                with self.assertRaises(ValueError):
                    BandDetector().evaluate(
                        12.0,
                        baseline,
                        {"name": "m", "min_baseline_points": 7, "sigma": bad_sigma},
                    )

        for bad_min_pts in (0, 1, -3, True):
            with self.subTest(bad_min_pts=bad_min_pts):
                with self.assertRaises(ValueError):
                    BandDetector(min_baseline_points=bad_min_pts)
                with self.assertRaises(ValueError):
                    BandDetector().evaluate(
                        12.0,
                        baseline,
                        {"name": "m", "min_baseline_points": bad_min_pts},
                    )

    def test_min_absolute_change_dict_and_zero_mean(self):
        baseline = [9.0, 9.0, 9.0, 10.0, 11.0, 11.0, 11.0]  # mean=10.0, stddev=1.0
        # 50% of mean=10.0 -> 5.0 threshold; current=13.5 has delta=3.5 < 5.0 -> suppressed to LOG
        suppressed_cfg = {
            "name": "cost",
            "direction": "upper",
            "min_baseline_points": 7,
            "min_absolute_change": {"enabled": True, "percent": 50},
        }
        res = BandDetector().evaluate(current_value=13.5, baseline_points=baseline, metric_config=suppressed_cfg)
        self.assertEqual(res.tier, Tier.LOG)
        self.assertEqual(res.action, "log")
        self.assertFalse(res.action_required)

        disabled_cfg = dict(suppressed_cfg, min_absolute_change={"enabled": False, "percent": 50})
        res_act = BandDetector().evaluate(current_value=13.5, baseline_points=baseline, metric_config=disabled_cfg)
        self.assertEqual(res_act.tier, Tier.ACT)
        self.assertTrue(res_act.action_required)

        # mean == 0.0 -> abs_threshold = 0.0 safely
        zero_mean_base = [-1.0, -1.0, -1.0, 0.0, 1.0, 1.0, 1.0]
        res_zero = BandDetector().evaluate(
            current_value=3.5,
            baseline_points=zero_mean_base,
            metric_config=suppressed_cfg,
        )
        self.assertEqual(res_zero.tier, Tier.ACT)
        self.assertTrue(res_zero.action_required)

    def test_direction_aliases_and_stddev_zero_non_breach(self):
        baseline = [9.0, 9.0, 9.0, 10.0, 11.0, 11.0, 11.0]  # mean=10.0, stddev=1.0
        # "lower" / "decrease" triggers on drop, ignores spike
        lower_cfg = {"name": "coverage", "direction": "lower", "min_baseline_points": 7, "action_on_act": "draft_intent"}
        dec_cfg = {"name": "coverage", "direction": "decrease", "min_baseline_points": 7, "tier_3_action": "custom_act"}
        self.assertEqual(BandDetector().evaluate(6.5, baseline, lower_cfg).tier, Tier.ACT)
        self.assertEqual(BandDetector().evaluate(6.5, baseline, dec_cfg).action, "custom_act")
        self.assertEqual(BandDetector().evaluate(15.0, baseline, lower_cfg).tier, Tier.LOG)

        # "both" triggers on either side
        both_cfg = {"name": "drift", "direction": "both", "min_baseline_points": 7}
        self.assertEqual(BandDetector().evaluate(6.5, baseline, both_cfg).tier, Tier.ACT)
        self.assertEqual(BandDetector().evaluate(13.5, baseline, both_cfg).tier, Tier.ACT)

        # stddev == 0.0 non-breach side stays Tier.LOG, breach side escalates to Tier.ACT
        flat = [10.0] * 7
        upper_cfg = {"name": "cost", "direction": "upper", "min_baseline_points": 7}
        self.assertEqual(BandDetector().evaluate(10.0, flat, upper_cfg).tier, Tier.LOG)
        self.assertEqual(BandDetector().evaluate(5.0, flat, upper_cfg).tier, Tier.LOG)
        self.assertEqual(BandDetector().evaluate(15.0, flat, upper_cfg).tier, Tier.ACT)
        self.assertEqual(BandDetector().evaluate(15.0, flat, lower_cfg).tier, Tier.LOG)
        self.assertEqual(BandDetector().evaluate(5.0, flat, lower_cfg).tier, Tier.ACT)

    def test_log_tier_distinguishes_log_band_and_baseline(self):
        baseline = [9.0, 9.0, 9.0, 10.0, 11.0, 11.0, 11.0]  # mean=10.0, stddev=1.0
        cfg = {"name": "m", "direction": "upper", "min_baseline_points": 7}
        res_in_log_band = BandDetector().evaluate(11.5, baseline, cfg)
        self.assertEqual(res_in_log_band.tier, Tier.LOG)
        self.assertFalse(res_in_log_band.action_required)
        self.assertIn("LOG band", res_in_log_band.message)

        res_within = BandDetector().evaluate(10.2, baseline, cfg)
        self.assertEqual(res_within.tier, Tier.LOG)
        self.assertIn("Within baseline", res_within.message)

    def test_insufficient_data_returns_action_none(self):
        res = BandDetector(min_baseline_points=7).evaluate(10.0, [1.0, 2.0], {"name": "m"})
        self.assertEqual(res.tier, Tier.INSUFFICIENT_DATA)
        self.assertEqual(res.action, "none")
        self.assertFalse(res.action_required)


if __name__ == "__main__":
    unittest.main()
