"""Regression tests for RANR-AW V12 unified architecture, 24p mode-bias folding, station mapping, and joint CMA-ES."""
import json
import math
from pathlib import Path
import unittest
import numpy as np

from ranr.gama.headless import (
    RunConfig,
    fold_mode_biased_parameters,
    native_parameter_values,
    parameter_record,
)
from ranr.gama.contracts import rank_fitness_vectors
from ranr.gama.v12_joint_training import JointCMAES, aggregate_joint_fitness


class V12UnifiedArchitectureTests(unittest.TestCase):
    def test_v12_runconfig_defaults_preserve_canonical_v11(self):
        rc = RunConfig(development=True)
        vals = native_parameter_values(rc, Path("/tmp/v12-test"), "test_run")
        self.assertFalse(vals["ranr_incremental_externality"])
        self.assertEqual(vals["ranr_p2p_protocol"], "full_mesh")
        self.assertEqual(vals["ranr_state_mode"], "canonical")
        self.assertEqual(vals["ranr_cost_mode"], "k0_linear")
        self.assertEqual(vals["ranr_policy_mode"], "r0_softmax")
        self.assertTrue(vals["ranr_use_nominal_prior"])

    def test_v12_runconfig_binds_final_flags(self):
        rc = RunConfig(
            development=True,
            incremental_externality=True,
            p2p_protocol="delta_ttl",
            p2p_keyframe_every=6,
            state_mode="unified",
            cost_mode="k0_linear",
            policy_mode="r2_exposure_argmin",
            use_nominal_prior=False,
            margin_delta=0.015,
        )
        vals = native_parameter_values(rc, Path("/tmp/v12-test"), "test_run")
        self.assertTrue(vals["ranr_incremental_externality"])
        self.assertEqual(vals["ranr_p2p_protocol"], "delta_ttl")
        self.assertEqual(vals["ranr_state_mode"], "unified")
        self.assertEqual(vals["ranr_cost_mode"], "k0_linear")
        self.assertEqual(vals["ranr_policy_mode"], "r2_exposure_argmin")
        self.assertFalse(vals["ranr_use_nominal_prior"])

    def test_24p_mode_biased_folding_exact_identity(self):
        rng = np.random.default_rng(12345)
        th24 = rng.uniform(-2.0, 2.0, size=24).tolist()
        rec = parameter_record("RANR-AW", th24)
        self.assertEqual(len(rec["parameters"]), 24)
        st = [1.0, 0.4, 0.7, 0.25, 0.1]
        for mode, m_flag in (("fixed_station", 0.0), ("mobile_robot", 1.0)):
            eff20 = fold_mode_biased_parameters(th24, mode)
            self.assertEqual(len(eff20), 20)
            for k in range(4):
                z_direct = sum(th24[k * 5 + j] * st[j] for j in range(5)) + th24[20 + k] * m_flag
                z_folded = sum(eff20[k * 5 + j] * st[j] for j in range(5))
                self.assertAlmostEqual(z_direct, z_folded, places=12)

    def test_station_inventory_mapping_is_not_sid_plus_one(self):
        # Verify canonical Nha Trang station inventory does NOT satisfy cs_{sid+1} (sid=1 is cs_10, sid=3 is cs_2, sid=7 is cs_6)
        import os
        from ranr.paths import ROOT
        data_root = Path(os.environ.get("RANR_DATA_ROOT", ROOT / "results/raw"))
        inv_path = data_root / "legacy/ranr-context-access-20261205/canonical_collect_v11/runs/run_01_fixed_station_seed800001/attempt_1/native/collection/fixed_station/collection_1.796745083441E12_800001/station_inventory.json"
        if inv_path.is_file():
            inv = json.loads(inv_path.read_text())
            rows = inv["stations"] if isinstance(inv, dict) and "stations" in inv else inv
            by_sid = {int(s["sid"]): s.get("name", s.get("station")) for s in rows}
            self.assertEqual(by_sid[0], "cs_1")
            self.assertEqual(by_sid[1], "cs_10")
            self.assertEqual(by_sid[3], "cs_2")
            self.assertEqual(by_sid[7], "cs_6")
            self.assertNotEqual(by_sid[1], "cs_2")

    def test_joint_cmaes_lexicographic_and_zero_ref_guard(self):
        with self.assertRaises(ValueError):
            aggregate_joint_fitness({"fitness_vector": [0, 0, 0, 0, 0.1]}, {"fitness_vector": [0, 0, 0, 0, 0.2]}, 0.0, 0.1)
        ranks = rank_fitness_vectors([[0, 0, 0, 0, 0.3], [0, 0, 0.01, 0, 0.01]])
        self.assertEqual(ranks, [0.0, 1.0])
        opt = JointCMAES(24, 41001, 0.4, popsize=4)
        pop = opt.ask()
        self.assertEqual(len(pop), 4)
        self.assertTrue(np.allclose(pop[0], 0.0))
        opt.tell(pop, [[0, 0, 0, 0, 0.1 + 0.01 * i] for i in range(4)])
        self.assertEqual(opt.generation, 1)
        # All 20 shared + 4 mode-bias dimensions must update
        self.assertEqual(sum(1 for i in range(20) if abs(opt.mean[i]) > 1e-12), 20)
        self.assertEqual(sum(1 for i in range(20, 24) if abs(opt.mean[i]) > 1e-12), 4)
        # Exact checkpoint RNG roundtrip
        opt2 = JointCMAES.from_state_dict(opt.state_dict())
        for a, b in zip(opt.ask(False), opt2.ask(False)):
            self.assertTrue(np.allclose(a, b, atol=1e-15))

    def test_policy_single_feasible_station_guard_and_clock_receipt(self):
        root = Path(__file__).resolve().parents[1]
        policy_txt = (root / "models/ranr/Policy.gaml").read_text()
        self.assertIn("if length(feasible)>1 {", policy_txt)
        runtime_txt = (root / "models/ranr/Runtime.gaml").read_text()
        for key in ('"coupled_physics"::ranr_coupled_physics', '"prediction_physical_clock"::ranr_prediction_physical_clock', '"physical_substep_seconds"::ranr_physical_substep'):
            self.assertIn(key, runtime_txt)
        jt_txt = (root / "src/ranr/gama/v12_joint_training.py").read_text()
        self.assertIn('fl.get("state_mode", "repaired")', jt_txt)
        self.assertIn('protocol.get("val_horizon_config"', jt_txt)


if __name__ == "__main__":
    unittest.main()
