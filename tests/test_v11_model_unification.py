"""Regression tests for V11 full model unification and P0/P1 root-cause repairs."""
import json
from pathlib import Path
import pytest

from ranr.paths import ROOT
from ranr.gama import headless, launcher


def test_environment_version_unified_across_all_configs():
    expected = "vinfast-selectable-infrastructure-8-unified-core"
    for name in (
        "environment.json",
        "calibration.json",
        "calibration_7day.json",
        "S01_smoke.json",
        "S02_smoke.json",
        "smoke.json",
        "research.json",
    ):
        data = json.loads((ROOT / "configs/gama" / name).read_text(encoding="utf-8"))
        assert data["environment_version"] == expected, name


def test_main_gaml_configures_motorcar_routing_before_building_snapping():
    text = (ROOT / "models/main.gaml").read_text(encoding="utf-8")
    idx_cfg = text.index('ranr_kernel_route(["op"::"configure"')
    idx_snap = text.index("ask building { closest_intersection <- access_intersections closest_to self; }")
    assert idx_cfg < idx_snap
    assert 'routing["accessible_nodes"]' in text
    assert "assert closest_intersection in access_intersections;" in text


def test_charging_service_unifies_robot_pressure_and_snapshot_load():
    text = (ROOT / "models/ChargingService.gaml").read_text(encoding="utf-8")
    assert 'ranr_kernel_robot(["action"::"snapshot_state","state"::robot_state])' in text
    assert 'list<float> release <- list<float>(snap["release_minutes"]);' in text
    assert '"release_lo"::release,"release_hi"::copy(release),"queue"::queue,"busy"::busy' in text
    # Robot pressure uses shadow DES clearing rate rather than crude nameplate capacity
    pressure_block = text.split("action ranr_measure_pressure", 1)[1].split("action ranr_advance_service", 1)[0]
    assert 'ranr_kernel_robot(["action"::"shadow"' in pressure_block
    assert 'bool(forecast["cleared"])' in pressure_block
    assert "backlog*60.0/float(forecast[\"duration\"])" in pressure_block


def test_drain_energy_hold_does_not_deadlock_low_soc_without_open_intent():
    text = (ROOT / "models/ranr/Fleet.gaml").read_text(encoding="utf-8")
    assert (
        'ev.ranr_energy_hold <- insufficient or open_intent or (low and ev.charging_intent_id="" and ranr_event_minutes<ranr_warmup+ranr_measure);'
        in text
    )


def test_official_protocol_accepts_both_60h_and_7day_horizons():
    for measure in (3600, 10080):
        cfg = headless.RunConfig(
            method="RANR-AW",
            recommendation_method="RANR-AW",
            development=False,
            warmup_minutes=360,
            measure_minutes=measure,
            deadline_minutes=360,
            calibration="/tmp/dummy_cal.json",
            coupled_physics=False,
            prediction_physical_clock=False,
            step_seconds=60,
        )
        assert cfg.measure_minutes == measure
    with pytest.raises(ValueError, match="Official protocol requires"):
        headless.RunConfig(
            method="RANR-AW",
            recommendation_method="RANR-AW",
            development=False,
            warmup_minutes=360,
            measure_minutes=1440,
            deadline_minutes=360,
            calibration="/tmp/dummy_cal.json",
            coupled_physics=False,
            prediction_physical_clock=False,
            step_seconds=60,
        )


def test_launcher_uri_and_jdk_helpers(tmp_path):
    uri = launcher._file_uri_prefix(tmp_path)
    assert uri.startswith("file://")
    assert uri.endswith("/")
    tool = launcher._jdk_tool(tmp_path, "java")
    assert tool.endswith("java") or tool.endswith("java.exe")
