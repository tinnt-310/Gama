"""Streaming audits of sealed mode-specific collections, without native reruns."""
import argparse
import collections
import csv
import importlib.util
import json
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE/'PLAN.json').read_text())
SOURCE = Path(PLAN['source']['path'])
sys.path.insert(0, str(SOURCE/'src'))
from ranr.paths import digest, write_json
from ranr.gama.headless import checked_result, provenance
from ranr.gama.infrastructure import FLEET, validate_robot_state
from ranr.gama.pipeline import arrival_context

spec = importlib.util.spec_from_file_location('profile_audit', SOURCE/'scripts/audit_vinfast_collection_pilot.py')
profile_audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile_audit)


def audit(mode):
    assert provenance() == PLAN['source_provenance']
    reports = []
    for seed in PLAN['seeds']:
        folder = HERE/mode/str(seed)/'native'
        checked_result(folder, {'source': PLAN['source_provenance'], 'config': PLAN['configs'][mode][str(seed)]})
        contexts, models, snapshot_stations = 0, collections.Counter(), collections.Counter()
        max_robot_residual = 0.
        with (folder/'calibration_contexts.csv').open() as stream:
            for row in csv.DictReader(stream):
                context = arrival_context(json.loads(row['context']))
                profile_audit.validate_context_profile(context, FLEET['profiles'])
                assert math.isfinite(context['soc']) and 0 <= context['soc'] <= 100
                assert context['energy'] <= context['capacity'] + 1e-7
                contexts += 1
                models[context['vehicle_model']] += 1
        assert contexts > 0
        with (folder/'calibration_snapshots.csv').open() as stream:
            for row in csv.DictReader(stream):
                snapshot = json.loads(row['snapshot'])
                snapshot_stations[snapshot['sid']] += 1
                assert len(snapshot['powers']) == len(snapshot['release_lo']) == len(snapshot['release_hi'])
                if mode == 'mobile_robot':
                    assert snapshot['charging_system_mode'] == mode
                    residual = abs(validate_robot_state(snapshot['robot_state'])['energy_residual_kwh'])
                    max_robot_residual = max(max_robot_residual, residual)
                else:
                    assert 'robot_state' not in snapshot
                    for job in snapshot['busy'] + snapshot['queue']:
                        assert job['capacity'] > 0 and job['max_kw'] > 0 and 0 <= job['soc'] <= 100
        assert set(snapshot_stations) == set(range(11))
        reports.append(dict(seed=seed,contexts=contexts,models=dict(models),snapshot_stations=dict(snapshot_stations),
                            maximum_robot_energy_residual_kwh=max_robot_residual if mode=='mobile_robot' else None,
                            native_manifest_sha256=digest(folder/'manifest.json')))
    assert provenance() == PLAN['source_provenance']
    return dict(status='VINFAST_MODE_SEALED_SCHEMA_VALID',passed=True,at=time.time(),charging_system_mode=mode,
                source_commit=PLAN['source']['commit'],reports=reports,calibration_acceptance=False,
                predictive_validity=False,MODEL=False,official_training=False)


def paired():
    comparisons = []
    for seed in PLAN['seeds']:
        hashes = {}
        for mode in ('fixed_station','mobile_robot'):
            folder = HERE/mode/str(seed)/'native'
            checked_result(folder, {'source': PLAN['source_provenance'], 'config': PLAN['configs'][mode][str(seed)]})
            hashes[mode] = {f:digest(folder/f) for f in ('initial_fleet.json','vehicle_traits.json','activity_plan.json','traffic_plan.json')}
        assert hashes['fixed_station'] == hashes['mobile_robot']
        comparisons.append(dict(seed=seed,exogenous=hashes['fixed_station']))
    return dict(status='VINFAST_MODE_PAIRED_INPUTS_VALID',passed=True,at=time.time(),seeds=PLAN['seeds'],
                comparisons=comparisons,paired_seeds_are_not_independent_replications=True,
                operational_superiority_established=False,calibration_acceptance=False,MODEL=False,official_training=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode',required=True,choices=('fixed_station','mobile_robot','paired'))
    mode = parser.parse_args().mode
    target = HERE/f'{mode}_SEALED_AUDIT.json'
    if target.exists():
        raise FileExistsError('Preserve sealed analysis')
    result = paired() if mode == 'paired' else audit(mode)
    result['auditor_sha256'] = digest(Path(__file__))
    write_json(target,result)
    print(json.dumps({'status':result['status'],'passed':result['passed']}))
