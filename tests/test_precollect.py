from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import json
import pytest
from ranr.paths import ROOT
from ranr.gama.headless import RunConfig
from ranr.gama.session import validate_session_kind, run_headless
from ranr.gama.precollect import require_collect_readiness


@pytest.mark.parametrize('mode',['fixed_station','mobile_robot'])
def test_canonical_frozen_collect_readiness_passes(mode):
    require_collect_readiness()
    config = replace(RunConfig.load(ROOT/'configs/gama/calibration_7day.json'), charging_system_mode=mode, agent_query_cache=True)
    validate_session_kind(config, 'collection')


@pytest.mark.parametrize('mode',['fixed_station','mobile_robot'])
def test_unready_registered_collect_rejected_before_native_execution(tmp_path, mode):
    target = tmp_path/'configs/gama/station_access_review.json'
    target.parent.mkdir(parents=True)
    review = json.loads((ROOT/'configs/gama/station_access_review.json').read_text())
    review['ready_for_official_collect'] = False
    target.write_text(json.dumps(review))
    config = replace(RunConfig.load(ROOT/'configs/gama/calibration_7day.json'), charging_system_mode=mode)
    with patch('ranr.gama.precollect.ROOT', tmp_path):
        with patch('ranr.gama.validation.run_model',side_effect=AssertionError('native must not launch')):
            with pytest.raises(ValueError,match='COLLECT pending simulation verification'):
                run_headless(config,tmp_path/mode,kind='collection')
    assert not (tmp_path/mode).exists()


def test_bounded_smoke_and_manual_remain_available():
    config = RunConfig.load(ROOT/'configs/gama/calibration_7day.json')
    validate_session_kind(replace(config,warmup_minutes=0,measure_minutes=1), 'collection')
    validate_session_kind(config,'manual')


def test_ready_boolean_cannot_replace_missing_field_or_graph_evidence(tmp_path):
    target = tmp_path/'configs/gama/station_access_review.json'
    target.parent.mkdir(parents=True)
    review = json.loads((ROOT/'tests/fixtures/station_access_review_v1.json').read_text())
    review['ready_for_official_collect'] = True
    target.write_text(json.dumps(review))
    with patch('ranr.gama.precollect.ROOT',tmp_path):
        with pytest.raises(ValueError,match='entrance/rights unverified'):
            require_collect_readiness()


def test_simulation_ready_boolean_cannot_skip_actual_evidence(tmp_path):
    target=tmp_path/'configs/gama/station_access_review.json';target.parent.mkdir(parents=True)
    review=json.loads((ROOT/'configs/gama/station_access_review.json').read_text())
    review['checks'] = {}
    review['ready_for_official_collect']=True
    target.write_text(json.dumps(review))
    with patch('ranr.gama.precollect.ROOT',tmp_path):
        with pytest.raises(ValueError,match='verified evidence missing or changed'):
            require_collect_readiness()


def test_field_status_is_separate_from_missing_simulation_checks(tmp_path):
    target=tmp_path/'configs/gama/station_access_review.json';target.parent.mkdir(parents=True)
    review=json.loads((ROOT/'configs/gama/station_access_review.json').read_text())
    review['ready_for_official_collect']=False
    target.write_text(json.dumps(review))
    with patch('ranr.gama.precollect.ROOT',tmp_path):
        with pytest.raises(ValueError) as e:require_collect_readiness()
    assert 'entrance/rights unverified' not in str(e.value)
    assert 'simulation readiness not yet established' in str(e.value)
