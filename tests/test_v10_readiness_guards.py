"""Regression tests for V10 isolated dev fixes (P0/P1 readiness & cross-platform guards)."""
from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

from ranr import paths
from ranr.gama import long_collection, pipeline, precollect


def test_verify_vinfast_infrastructure_passes_unmanaged_flag():
    src = (paths.ROOT / "scripts" / "verify_vinfast_infrastructure.py").read_text(encoding="utf-8")
    assert "ranr_managed_session=('BOOLEAN','false')" in src


def test_precollect_uses_posix_keys_and_utf8():
    src = inspect.getsource(precollect)
    assert ".relative_to(ROOT).as_posix()" in src
    assert "encoding='utf-8'" in src


def test_paths_utf8_and_posix_manifest(tmp_path):
    target = tmp_path / "vietnamese.json"
    paths.write_json(target, {"street": "Hoàng Hoa Thám, Nguyễn Cơ Thạch"})
    loaded = json.loads(target.read_text(encoding="utf-8"))
    assert loaded["street"] == "Hoàng Hoa Thám, Nguyễn Cơ Thạch"
    manifest = paths.source_manifest()
    assert manifest
    assert all("\\" not in k for k in manifest)


def test_long_collection_uses_mode_qualified_calibration_pointer():
    src = inspect.getsource(long_collection)
    assert 'OUTPUT / "gui_calibration" / mode / "latest.json"' in src


def test_pipeline_validates_recorded_context_when_schema_present():
    src = inspect.getsource(pipeline.collect_calibration)
    assert "validate_recorded_context(context)" in src
    from ranr.gama.persistent_turns import validate_recorded_context

    valid = {
        "routing_context_schema": "persistent-turn-context-v1",
        "route_turn_prefix": [12, 34],
        "route_via_relations": ["rel_1"],
        "origin_speed_mps": 8.5,
        "origin_path_active": True,
    }
    validate_recorded_context(valid)

    bad = dict(valid, origin_speed_mps=float("nan"))
    with pytest.raises(ValueError):
        validate_recorded_context(bad)
