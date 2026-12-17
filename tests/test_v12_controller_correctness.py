"""Controller fault injection against the proposed module; zero GAMA episodes."""
import copy
from dataclasses import asdict
import importlib.util
import json
from pathlib import Path
import pickle
import tempfile
import unittest
import numpy as np
from ranr.gama.headless import provenance

from ranr.gama import v12_joint_training as jt


class ControllerCorrectness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        cal = self.root / "cal.json"
        cal.write_text('{}')
        self.protocol = {
            "architecture": "T-C_ModeBiasedShared_24p", "parameter_dim": 24,
            "modes": ["fixed_station", "mobile_robot"],
            "calibrations": {m: str(cal) for m in ["fixed_station", "mobile_robot"]},
            "v12_flags": {"state_mode": "repaired", "cost_mode": "k0_linear", "policy_mode": "r2_exposure_argmin", "p2p_protocol": "delta_ttl", "incremental_externality": True},
            "horizon_config": {"initial_hour": 0, "warmup_minutes": 0, "measure_minutes": 1440, "deadline_minutes": 360, "step_seconds": 60, "coupled_physics": True, "prediction_physical_clock": True},
            "val_horizon_config": {"initial_hour": 0, "warmup_minutes": 0, "measure_minutes": 1440, "deadline_minutes": 360, "step_seconds": 60, "coupled_physics": True, "prediction_physical_clock": True},
            "train_scenarios": [{"scenario_id": "train", "case": "normal", "seed": 940001}],
            "val_scenarios": [{"scenario_id": "val", "case": "normal", "seed": 950001}],
            "optimizer_seed": 41001, "popsize": 4, "max_generations": 2, "sigma0": .4, "workers": 1,
            "early_stopping_patience": 4, "frozen_references": {"J_F_ref": .1, "J_R_ref": .2}}

    def runner(self, cfg, th, folder, resume=False):
        folder.mkdir(parents=True, exist_ok=True)
        def put(name, value):
            (folder / name).write_text(json.dumps(value))
        j = .1 + .01 * float(np.mean((np.array(th) - .5) ** 2))
        intent = {"intent_id": "i1", "issued_min": 10, "status": "completed", "on_time": True,
                  "energy_complete": True, "queue_eligible": True, "waiting_min": 0,
                  "completion_time_min": j * 720, "requested_kwh": 20, "delivered_kwh": 20}
        metrics = {"fitness_valid": True, "fitness_vector": [0, 0, 0, 0, j], "operational_objective": j,
                   "queue_pressure": 0, "planned_ev_days": 1, "stranded_vehicle_count": 0, "mobility_unserved_count": 0}
        put("configuration.json", asdict(cfg))
        put("completion.json", {"status": "complete", "finished_min": 1800})
        put("effective_runtime_config.json", {**self.protocol["v12_flags"], "coupled_physics": cfg.coupled_physics,
            "prediction_physical_clock": cfg.prediction_physical_clock, "step_seconds": cfg.step_seconds,
            "physical_substep_seconds": cfg.physical_substep_seconds, "p2p_keyframe_every": cfg.p2p_keyframe_every,
            "use_nominal_prior": cfg.use_nominal_prior})
        put("intent_outcomes.json", [intent])
        put("initial_fleet.json", [{"kind": "private_ev"}])
        put("traffic_plan.json", [])
        put("queue_history.json", [{"pressure": [0.] * 11}])
        put("stranded_ev_ids.json", [])
        put("activity_plan.json", [{"activity_id": "a", "at": 10}])
        put("mobility_outcomes.json", [{"activity_id": "a", "at": 10, "status": "completed"}])
        put("metrics.json", metrics)
        return metrics

    def run_training(self, name, **kwargs):
        return jt.run_joint_cmaes_training(self.protocol, self.root / name, native_runner=self.runner, **kwargs)

    def test_continuous_vs_validation_interruption_identical_and_no_duplicate_rows(self):
        continuous = self.run_training("continuous")
        def crash(cid, mode, scenario):
            if cid == "g001_val_best" and mode == "fixed_station":
                raise RuntimeError("VALIDATION_INTERRUPTION")
        with self.assertRaisesRegex(RuntimeError, "VALIDATION_INTERRUPTION"):
            self.run_training("resumed", before_episode=crash)
        resumed = self.run_training("resumed", resume=True)
        for name in ["shared_24p", "fixed_effective_20p", "robot_effective_20p"]:
            a = json.loads(Path(continuous["artifacts"][name]["path"]).read_text())["parameters"]
            b = json.loads(Path(resumed["artifacts"][name]["path"]).read_text())["parameters"]
            self.assertEqual(a, b)
        self.assertEqual(continuous["total_episodes_done"], resumed["total_episodes_done"])
        self.assertEqual(resumed["total_episodes_done"], 24)
        folder = self.root / "resumed"
        rows = [json.loads(x) for x in (folder / "CANDIDATE_EVALUATION_LEDGER.jsonl").read_text().splitlines()]
        self.assertEqual(len(rows), 12)
        self.assertEqual(len({(r["stage"], r["candidate_id"]) for r in rows}), 12)
        self.assertTrue(list((folder / "recovery_history").iterdir()))

    def test_resume_rejects_changed_validation_clock_references_or_stopping(self):
        self.run_training("original")
        for change in [lambda p: p["val_horizon_config"].update(coupled_physics=False),
                       lambda p: p["frozen_references"].update(J_F_ref=.12),
                       lambda p: p.update(early_stopping_patience=1)]:
            p = copy.deepcopy(self.protocol)
            change(p)
            with self.assertRaisesRegex(ValueError, "Incompatible checkpoint"):
                jt.run_joint_cmaes_training(p, self.root / "original", resume=True, native_runner=self.runner)

    def test_valid_pickle_tampering_rejected_by_digest(self):
        self.run_training("original")
        p = self.root / "original/checkpoint.pkl"
        state = pickle.loads(p.read_bytes())
        state["optimizer"]["mean"][0] += .2
        p.write_bytes(pickle.dumps(state))
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.run_training("original", resume=True)

    def test_resume_without_checkpoint_never_restarts_optimizer(self):
        with self.assertRaisesRegex(ValueError, "checkpoint is missing"):
            self.run_training("missing", resume=True)

    def test_missing_runtime_and_short_or_invalid_fitness_rejected(self):
        for tag, mutation in [("missing_runtime", lambda f, m: (f / "effective_runtime_config.json").unlink()),
                              ("invalid", lambda f, m: m.update(fitness_valid=False)),
                              ("short", lambda f, m: m.update(fitness_vector=[0, 0])),
                              ("nan", lambda f, m: m.update(fitness_vector=[0, 0, 0, 0, float("nan")]))]:
            def bad(cfg, th, folder, resume=False):
                metrics = self.runner(cfg, th, folder, resume)
                mutation(folder, metrics)
                return metrics
            with self.assertRaises(ValueError):
                jt.run_joint_cmaes_training(self.protocol, self.root / tag, native_runner=bad)

    def test_raw_ledger_fitness_forgery_rejected(self):
        for tag, mutation in [("pressure", lambda f, m: m.update(queue_pressure=.5)),
                              ("exposure", lambda f, m: m.update(planned_ev_days=2)),
                              ("mobility", lambda f, m: m.update(mobility_unserved_count=1)),
                              ("stranded", lambda f, m: m.update(stranded_vehicle_count=1))]:
            def bad(cfg, th, folder, resume=False):
                metrics = self.runner(cfg, th, folder, resume)
                mutation(folder, metrics)
                return metrics
            with self.assertRaises(ValueError):
                jt.run_joint_cmaes_training(self.protocol, self.root / tag, native_runner=bad)

    def test_raw_real_A_B_fitness_parity(self):
        import os
        from ranr.paths import ROOT
        data_root = Path(os.environ.get("RANR_DATA_ROOT", ROOT / "results/raw"))
        root = data_root / "ranr-v12-unified-20261209/audit/physical_clock_ab"
        count = 0
        for folder in root.iterdir():
            if (folder / "completion.json").exists():
                native = json.loads((folder / "metrics.json").read_text())
                rc = jt.independent_recompute_fitness(folder, native)
                self.assertEqual(len(rc["fitness_vector"]), 5)
                self.assertLess(max(abs(a-b) for a, b in zip(rc["fitness_vector"], native["fitness_vector"])), 1e-7)
                count += 1
        self.assertGreaterEqual(count, 14)

    def test_pooled_exposure_aggregation_matches_contract(self):
        rows = []
        for exposure, unserved, j in [(1., 1, .1), (3., 0, .3)]:
            rc = {"fitness_vector": [0, unserved/exposure, 0, 0, j], "planned_ev_days": exposure,
                  "stranded_vehicle_count": 0, "mobility_unserved_count": unserved, "not_on_time_count": 0, "unmet_kwh": 0,
                  "mean_completed_time_min": 20, "mean_wait_min": 0, "p95_wait_min": 0, "queue_pressure": 0}
            rows.append({"recomputed": rc})
        agg = jt.aggregate_mode_episodes(rows)
        self.assertEqual(agg["fitness_vector"], [0., .25, 0., 0., .2])


if __name__ == "__main__":
    unittest.main()
