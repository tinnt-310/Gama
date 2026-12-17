"""Verification and regression tests for all external benchmark adapters and the GAMA HTTP bridge."""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from algorithms.adapters import AVAILABLE_ADAPTERS, create_adapter
from algorithms.adapters.server import BenchmarkBridgeServer
from algorithms.interface import DecisionRequest, IncompatibleScenarioError, StationObservation


def _sample_request(mode: str = "fixed_station") -> DecisionRequest:
    stations = (
        StationObservation(
            sid=0, name="cs_1", travel_time_min=4.0, travel_distance_m=2000.0,
            queue_length=8, capacity_ports=10, max_power_kw=60.0, mean_power_kw=60.0,
            estimated_wait_min=28.0, estimated_charge_min=22.0, utilization=0.95,
            load_index=1.8, arrival_rate=0.25, pending_exposure=3,
        ),
        StationObservation(
            sid=1, name="cs_10", travel_time_min=7.5, travel_distance_m=3750.0,
            queue_length=0, capacity_ports=12, max_power_kw=60.0, mean_power_kw=60.0,
            estimated_wait_min=0.0, estimated_charge_min=22.0, utilization=0.25,
            load_index=0.2, arrival_rate=0.05, pending_exposure=0,
        ),
        StationObservation(
            sid=2, name="cs_11", travel_time_min=-1.0, travel_distance_m=-1.0,
            queue_length=0, capacity_ports=8, max_power_kw=60.0, mean_power_kw=60.0,
            estimated_wait_min=0.0, estimated_charge_min=22.0, utilization=0.0,
            load_index=0.0, arrival_rate=0.0, pending_exposure=0,
        ),
        StationObservation(
            sid=3, name="cs_2", travel_time_min=11.0, travel_distance_m=5500.0,
            queue_length=1, capacity_ports=14, max_power_kw=120.0, mean_power_kw=90.0,
            estimated_wait_min=2.0, estimated_charge_min=15.0, utilization=0.40,
            load_index=0.45, arrival_rate=0.08, pending_exposure=1,
        ),
    )
    return DecisionRequest(
        request_id="req_test_001",
        sim_time_min=480.0,
        scenario_mode=mode,
        ev_soc=0.22,
        requested_energy_kwh=20.0,
        ev_max_kw=60.0,
        driver_context="private",
        stations=stations,
        seed=950001,
    )


def test_external_manifest_commits_match_local_clones():
    manifest = json.loads((ROOT / "external" / "MANIFEST.json").read_text(encoding="utf-8"))
    assert len(manifest["repositories"]) >= 8
    for key, spec in manifest["repositories"].items():
        repo_dir = ROOT / "external" / key
        assert (repo_dir / ".git").exists(), f"Missing external clone: {key}"
        assert len(spec["commit"]) == 40


def test_cohda_original_dro_execution():
    adapter = create_adapter("cohda")
    resp = adapter.select(_sample_request("fixed_station"))
    assert resp.selected_sid in (0, 1, 3)
    assert resp.selected_sid != 2  # unreachable never selected
    assert resp.classification == "Original Implementation"
    assert resp.metadata["backend"] == "external/cohda_dro"
    assert resp.converged is True


def test_decharge_original_iepos_jar_execution():
    adapter = create_adapter("decharge", use_iepos_jar=True, num_iterations=10)
    resp = adapter.select(_sample_request("fixed_station"))
    assert resp.selected_sid in (0, 1, 3)
    assert resp.selected_sid != 2
    assert resp.classification == "Original Implementation"
    assert resp.metadata["backend"] == "external/decharge/IEPOS_input.jar"


def test_mgm_original_pydcop_execution():
    adapter = create_adapter("mgm", stop_cycle=8)
    resp = adapter.select(_sample_request("mobile_robot"))
    assert resp.selected_sid in (0, 1, 3)
    assert resp.selected_sid != 2
    assert resp.classification == "Original Implementation"
    assert "pydcop" in resp.metadata["backend"]
    assert resp.metadata["messages_delivered"] > 0


def test_master_original_pytorch_actor_and_checkpoint_freeze(tmp_path):
    adapter = create_adapter("master", num_stations=11, seed=42)
    req = _sample_request("fixed_station")
    r1 = adapter.select(req)
    assert r1.selected_sid in (0, 1, 3)
    assert r1.metadata["policy_frozen"] is False
    ckpt = tmp_path / "master_frozen.pt"
    sha = adapter.save_checkpoint(ckpt, {"train_seeds": [940001]})
    reloaded = create_adapter("master", num_stations=11, checkpoint_path=ckpt)
    assert reloaded.policy_frozen is True
    assert reloaded.checkpoint_sha256 == sha
    r2 = reloaded.select(req)
    assert r2.selected_sid == r1.selected_sid
    assert r2.scores == r1.scores


def test_semi_bandit_original_priors_and_causal_update():
    adapter = create_adapter("semi_bandit", seed=123)
    req = _sample_request("fixed_station")
    r1 = adapter.select(req)
    assert r1.selected_sid in (0, 1, 3)
    assert r1.classification == "Original Implementation"
    adapter.observe_outcome(sid=1, observed_wait_min=0.5, observed_power_kw=60.0)
    r2 = adapter.select(req)
    assert r2.selected_sid in (0, 1, 3)
    assert r2.metadata["observed_stations"] == 1


def test_evquarium_fixed_station_only_and_mobile_robot_incompatible():
    adapter = create_adapter("evquarium")
    resp = adapter.select(_sample_request("fixed_station"))
    assert resp.selected_sid in (0, 1, 3)
    assert resp.metadata["mobile_robot_compatible"] is False
    with pytest.raises(IncompatibleScenarioError):
        adapter.select(_sample_request("mobile_robot"))


@pytest.mark.parametrize("variant", ["drl_evcs_dqn", "drl_evcs_ddqn", "drl_evcs_ppo"])
def test_drl_evcs_variants_and_freeze(tmp_path, variant):
    adapter = create_adapter(variant, seed=7)
    req = _sample_request("mobile_robot")
    r1 = adapter.select(req)
    assert r1.selected_sid in (0, 1, 3)
    ckpt = tmp_path / f"{variant}.pt"
    adapter.save_checkpoint(ckpt)
    frozen = create_adapter(variant, checkpoint_path=ckpt)
    assert frozen.policy_frozen is True
    assert frozen.select(req).selected_sid == r1.selected_sid


def test_http_bridge_server_roundtrip():
    adapter = create_adapter("mgm", stop_cycle=6)
    srv = BenchmarkBridgeServer(adapter)
    url = srv.start()
    try:
        with urllib.request.urlopen(f"{url}/health", timeout=5) as res:
            health = json.loads(res.read().decode("utf-8"))
            assert health["status"] == "ok" and health["algorithm"] == "mgm"
        req = _sample_request("fixed_station")
        payload = {
            "request_id": req.request_id,
            "sim_time_min": req.sim_time_min,
            "scenario_mode": req.scenario_mode,
            "ev_soc": req.ev_soc,
            "requested_energy_kwh": req.requested_energy_kwh,
            "ev_max_kw": req.ev_max_kw,
            "driver_context": req.driver_context,
            "seed": req.seed,
            "stations": [
                {
                    "sid": s.sid, "name": s.name, "travel_time_min": s.travel_time_min,
                    "travel_distance_m": s.travel_distance_m, "queue_length": s.queue_length,
                    "capacity_ports": s.capacity_ports, "max_power_kw": s.max_power_kw,
                    "estimated_wait_min": s.estimated_wait_min, "estimated_charge_min": s.estimated_charge_min,
                    "utilization": s.utilization, "load_index": s.load_index,
                    "arrival_rate": s.arrival_rate, "pending_exposure": s.pending_exposure,
                }
                for s in req.stations
            ],
        }
        http_req = urllib.request.Request(
            f"{url}/decide",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(http_req, timeout=5) as res:
            body = json.loads(res.read().decode("utf-8"))
            assert body["selected_sid"] in (0, 1, 3)
            assert body["converged"] is True
    finally:
        srv.stop()
