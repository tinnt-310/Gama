"""Regression tests for RANR-AW V12.1 technical corrections, P2P hardening, baseline fairness, and ablation controls."""
from pathlib import Path
import unittest

from ranr.gama.headless import RunConfig, native_parameter_values, parameter_record


ROOT = Path(__file__).resolve().parents[1]


class V121CorrectionsTests(unittest.TestCase):
    def test_v12_1_runconfig_defaults_preserve_v12(self):
        rc = RunConfig(development=True)
        vals = native_parameter_values(rc, Path("/tmp/v121-test"), "test_run")
        self.assertEqual(vals["ranr_feature_mask"], "11111")
        self.assertTrue(vals["ranr_behavior_aware"])
        self.assertTrue(vals["ranr_immediate_exposure"])
        self.assertTrue(vals["ranr_age_penalty"])
        self.assertFalse(vals["ranr_nonnegative_h"])
        self.assertFalse(vals["ranr_no_background_demand"])
        self.assertEqual(vals["ranr_compliance_estimator"], "fixed")
        self.assertAlmostEqual(vals["ranr_compliance_ema_alpha"], 0.15)
        self.assertAlmostEqual(vals["ranr_compliance_beta_prior"], 10.0)

    def test_v12_1_ablation_and_baseline_validation(self):
        rc = RunConfig(
            development=True,
            method="Fixed-Weights",
            feature_mask="11000",
            behavior_aware=False,
            immediate_exposure=False,
            age_penalty=False,
            nonnegative_h=True,
            no_background_demand=True,
            compliance_estimator="beta",
            compliance_ema_alpha=0.2,
            compliance_beta_prior=12.0,
        )
        vals = native_parameter_values(rc, Path("/tmp/v121-ablation"), "ablation_run")
        self.assertEqual(vals["ranr_feature_mask"], "11000")
        self.assertFalse(vals["ranr_behavior_aware"])
        self.assertFalse(vals["ranr_immediate_exposure"])
        self.assertFalse(vals["ranr_age_penalty"])
        self.assertTrue(vals["ranr_nonnegative_h"])
        self.assertTrue(vals["ranr_no_background_demand"])
        self.assertEqual(vals["ranr_compliance_estimator"], "beta")

        # Random baseline accepted cleanly
        rc_rand = RunConfig(development=True, recommendation_method="Random")
        self.assertEqual(rc_rand.effective_recommendation_method, "Random")
        self.assertEqual(
            native_parameter_values(rc_rand, Path("/tmp/v121-rand"), "rand_run")["ranr_recommendation_method"],
            "Random",
        )

        # Invalid masks / estimators rejected
        with self.assertRaises(ValueError):
            RunConfig(development=True, feature_mask="00000")
        with self.assertRaises(ValueError):
            RunConfig(development=True, feature_mask="111")
        with self.assertRaises(ValueError):
            RunConfig(development=True, feature_mask="12011")
        with self.assertRaises(ValueError):
            RunConfig(development=True, compliance_estimator="oracle")

    def test_fixed_weights_parameter_dim(self):
        rec = parameter_record("Fixed-Weights", [0.0, 0.0, 0.0, 0.0])
        self.assertEqual(len(rec["parameters"]), 4)
        with self.assertRaises(ValueError):
            parameter_record("Fixed-Weights", [0.0] * 20)

    def test_source_guards_for_all_v12_1_fixes(self):
        math_txt = (ROOT / "models/ranr/Math.gaml").read_text()
        policy_txt = (ROOT / "models/ranr/Policy.gaml").read_text()
        pred_txt = (ROOT / "models/ranr/Prediction.gaml").read_text()
        runtime_txt = (ROOT / "models/ranr/Runtime.gaml").read_text()
        eval_txt = (ROOT / "models/ranr/Evaluation.gaml").read_text()
        service_txt = (ROOT / "models/ChargingService.gaml").read_text()
        java_txt = (ROOT / "scripts/java/RanrKernel.java").read_text()

        # ISS-02: IEEE-754 P95 coverage tolerance + strict side-by-side metric
        self.assertIn("wait_val<=p95_bound+1e-6", runtime_txt)
        self.assertIn('metrics["prediction_p95_coverage_strict"]', runtime_txt)

        # ISS-03: Delta-TTL sequence gap NACK, versioned resolution key, peer purge, decoupled pruning
        self.assertIn("ranr_send_keyframe_nack", policy_txt)
        self.assertIn("ranr_send_keyframe_nack", runtime_txt)
        self.assertIn('tk+":"+string(sender.ranr_resolutions[tk]["version"])', runtime_txt)
        self.assertIn("do ranr_prune_local(at);", runtime_txt)
        self.assertIn("if tk in ranr_local_exposure.keys { remove key:tk from:ranr_local_exposure; }", policy_txt)

        # ISS-04: Baseline zero ghost P2P + explicit effective_method label + Random baseline
        self.assertIn('if ranr_method="No-P2P" or ranr_baseline { return nil; }', runtime_txt)
        self.assertIn('"effective_method"::ranr_effective_method', runtime_txt)
        self.assertIn('else if ranr_effective_method="Random"', runtime_txt)

        # ISS-14: Finite outage load cap instead of 1e196 blowup
        self.assertIn("if empty(powers) or eff_power<=1e-6 { return 5.0; }", math_txt)
        self.assertIn("return min(5.0,max(0.0,raw));", math_txt)

        # Evaluation deadline uses ranr_deadline rather than hardcoded 360.0
        self.assertIn("ranr_deadline", eval_txt)

        # Online compliance estimator strictly uses observed arrival token feedback, NEVER ground-truth ranr_true_compliance
        self.assertIn("do ranr_observe_arrival_compliance(ev.ranr_token);", service_txt)
        self.assertNotIn("ranr_true_compliance", policy_txt)
        self.assertNotIn("ranr_behavior_case", policy_txt)

        # Java native kernel supports no_background_demand and age_penalty
        self.assertIn('input.get("no_background_demand")', java_txt)
        self.assertIn('payload.get("age_penalty")', java_txt)
        self.assertIn('"age_penalty"::ranr_age_penalty', pred_txt)


if __name__ == "__main__":
    unittest.main()
