#!/usr/bin/env python3
"""Preserve and audit the exact 120 s observation of the controlled fleet probe.

GAMA headless finalStep can continue after GUI pause. Surplus execution is retained;
it is never substituted for the registered observation or a scientific episode.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import time


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, record):
    with Path(path).open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')


def prefix_hash(path):
    result = hashlib.sha256()
    count = 0
    with path.open() as stream:
        result.update(next(stream).encode())
        for line in stream:
            if line.strip() and float(line.split(',')[0]) <= 120.:
                result.update(line.encode()); count += 1
    return {'sha256': result.hexdigest(), 'rows': count}


def execute(parent, output):
    output.mkdir(parents=True, exist_ok=True)
    registration = parent/'registration.json'
    config = json.loads(registration.read_text())
    if config['physical_seconds'] != 120 or config['world_step_seconds'] != 60:
        raise ValueError('Unexpected parent physical protocol')
    controller = output/'capture_controller.json'
    if not controller.exists():
        write_new(controller, {'controller_sha256': sha(__file__),
            'parent_registration_sha256': sha(registration), 'required_seconds': 120.,
            'criteria': ['exact 120 s native observations', '4700 vehicles / 1700 EVs',
                         'independent individual SOC/consumption conservation',
                         'mode-invariant controlled trajectory and RNG prefix',
                         'parent execution completes with unchanged source'],
            'scientific_acceptance': False})
    results = []
    for mode in ['fixed_station', 'mobile_robot']:
        captured = output/(mode+'_snapshot120.json')
        while not captured.exists():
            current = parent/mode/'output.json'
            try:
                raw = current.read_bytes(); d = json.loads(raw)
            except (FileNotFoundError, json.JSONDecodeError):
                time.sleep(5); continue
            if d['world_seconds'] > 120:
                raise ValueError('Missed exact registered observation; do not use surplus as a substitute')
            if d['world_seconds'] == 120:
                with captured.open('xb') as stream:
                    stream.write(raw)
            else:
                time.sleep(5)
        d = json.loads(captured.read_text())
        assert d['world_seconds'] == 120 and d['step_seconds'] == 60 and d['physical_substeps'] == 120
        assert d['fleet_count'] == 4700 and len(d['vehicles']) == 4700
        initial = {v['id']: v for v in d['inputs']}
        assert len(initial) == 4700
        errors, models, moving = [], Counter(), Counter()
        for v in d['vehicles']:
            x = initial[v['id']]
            if x['kind'] != 'car':
                models[x['vehicle_model']] += 1
                errors.append(abs((x['soc']-v['soc'])*x['capacity_kwh']/100-
                                  v['metres']*x['consumption_kwh_km']/1000))
            if v['metres'] > 0:
                moving[x['kind']] += 1
        assert dict(models) == {'VF 3': 619, 'VF 5': 180, 'Herio Green': 229,
                                'Limo Green': 404, 'VF 6': 121, 'VF 8': 80, 'Minio Green': 67}
        assert max(errors) < 1e-7
        results.append({'mode': mode, 'snapshot_sha256': sha(captured),
                        'max_energy_residual_kwh': max(errors), 'models': dict(models),
                        'moving_by_category': dict(moving), 'drive_calls': d['drive_calls']})
        print(json.dumps(results[-1]), flush=True)
    while not (parent/'receipt.json').exists():
        time.sleep(5)
    proof = json.loads((parent/'receipt.json').read_text())
    assert proof['passed'] is True and proof['source_unchanged'] is True
    trajectories = [prefix_hash(parent/m/'trajectory.csv') for m in ['fixed_station', 'mobile_robot']]
    rng = [prefix_hash(parent/m/'trajectory.csv.rng.csv') for m in ['fixed_station', 'mobile_robot']]
    assert trajectories[0] == trajectories[1] and rng[0] == rng[1]
    assert trajectories[0]['rows'] == 4700*121
    receipt = {'kind': 'registered120_full_fleet_physical_audit', 'passed': True,
               'results': results, 'trajectory_prefix': trajectories[0], 'rng_prefix': rng[0],
               'parent_receipt_sha256': sha(parent/'receipt.json'),
               'source_unchanged': True, 'scientific_acceptance': False,
               'protocol_deviation': 'Parent finalStep=4 continues after GUI pause. Exact original 120 s snapshots and prefixes were captured; surplus parent execution is retained and excluded from this audit.'}
    write_new(output/'receipt.json', receipt)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    execute(args.parent.resolve(), args.output.resolve())
