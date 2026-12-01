#!/usr/bin/env python3
"""Execute and parse small native calibration-collection pilots for both modes.

These development data are never installed as an accepted training calibration.
"""
import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import sys
import hashlib
import zipfile


def execute(source, prerequisites, output):
    sys.path.insert(0, str(source.resolve()/'src'))
    from ranr.paths import ROOT, digest, write_json
    from ranr.gama.headless import RunConfig, provenance, checked_result
    from ranr.gama.native_dispatch import NativeDispatcher
    from ranr.gama.pipeline import collect_calibration
    if ROOT.resolve() != source.resolve():
        raise ValueError('Wrong execution checkout')
    physical = prerequisites/'full_fleet_registered120_v1/receipt.json'
    if json.loads(physical.read_text())['passed'] is not True:
        raise ValueError('Full-population controlled physics is not verified')
    identity = provenance()
    parent = json.loads((prerequisites/'full_fleet_physical_v1/registration.json').read_text())['source']
    for bucket in ['gaml', 'orchestrator', 'configuration_fixtures']:
        for key, value in parent[bucket].items():
            if not key.startswith('models/tests/') and identity[bucket].get(key) != value:
                raise ValueError('Runtime source differs from physical verification: '+key)
    parent_java = {Path(a['path']).name: a['sha256'] for a in parent['native_kernel']['artifacts']
                   if not a['path'].endswith('.jar')}
    actual_java = {Path(a['path']).name: a['sha256'] for a in identity['native_kernel']['artifacts']
                   if not a['path'].endswith('.jar')}
    if parent_java != actual_java:
        raise ValueError('Native kernel sources differ from physical verification')
    def jar_contents(kernel):
        if digest(Path(kernel['jar'])) != kernel['sha256']:
            raise ValueError('Registered kernel container changed')
        with zipfile.ZipFile(kernel['jar']) as archive:
            return {n: hashlib.sha256(archive.read(n)).hexdigest() for n in archive.namelist()}
    content = jar_contents(parent['native_kernel'])
    if content != jar_contents(identity['native_kernel']):
        raise ValueError('Native compiled class or resource contents differ')
    if any(parent[k] != identity[k] for k in ['gama_config', 'gama_bundles']):
        raise ValueError('GAMA installation differs from physical verification')
    output.mkdir(parents=True, exist_ok=False)
    jobs = []
    for mode in ['fixed_station', 'mobile_robot']:
        config = replace(RunConfig.load(
            ROOT/'configs/gama/S01_smoke.json'), calibrating=True, charging_system_mode=mode)
        jobs.append((config, [0.]*20, output/(mode+'_native')))
    write_json(output/'registration.json', {
        'kind': 'native_collection_pipeline_development_pilot', 'source': identity,
        'controller_sha256': digest(Path(__file__)), 'physical_receipt_sha256': digest(physical),
        'compiled_kernel_contents': content,
        'kernel_binding': 'Sources and every archived class/resource are identical; ZIP container timestamps may differ.',
        'jobs': [{'config': asdict(c), 'parameters': theta, 'output': str(p)} for c, theta, p in jobs],
        'criteria': 'strict native collection then unchanged-source parser; fleet/mode and per-EV context fields preserved',
        'not_for_official_training': True, 'scientific_acceptance': False,
        'limitations': 'Small development population and seed91001; not the registered three-seed full-population collection.'})
    write_json(output/'state.json', {'phase': 'NATIVE_RUNNING'})
    results = NativeDispatcher(source=identity).map(jobs, workers=2)
    parsed = []
    for config, _, folder in jobs:
        checked_result(folder, {}, validate_raw=True)
        target = output/(config.charging_system_mode+'_provisional_calibration.json')
        data = collect_calibration([folder], target)
        assert data['fleet_identity'] == 'vinfast-heterogeneous-v1'
        assert data['charging_system_mode'] == config.charging_system_mode
        contexts = data['arrival_prior']
        assert contexts and all(c['capacity'] > 0 and c['max_kw'] > 0 and c['vehicle_model'] for c in contexts)
        if config.charging_system_mode == 'mobile_robot':
            assert all('robot_state' in p for p in data['prior_snapshots'])
        parsed.append({'mode': config.charging_system_mode, 'sha256': digest(target),
                       'contexts': len(contexts), 'prior_snapshots': len(data['prior_snapshots']),
                       'energy_samples': len(data['energy_samples']), 'eta_factors': len(data['eta_factors'])})
    passed = provenance() == identity
    write_json(output/'receipt.json', {'kind': 'native_collection_pipeline_pilot_verification',
        'passed': passed, 'source_unchanged': passed, 'native_runs': len(results), 'parsed': parsed,
        'not_for_official_training': True, 'scientific_acceptance': False,
        'calibration_accepted': False, 'official_training_started': False})
    write_json(output/'state.json', {'phase': 'COMPLETED' if passed else 'SOURCE_CHANGED'})
    return passed


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--prerequisites', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(0 if execute(args.source, args.prerequisites, args.output) else 1)
