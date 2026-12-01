#!/usr/bin/env python3
"""Schema-only audit of sealed development collection pilots; never builds calibration."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
import sys


def validate_context_profile(context, profiles):
    selected = {p['name']: p for p in profiles if p['key'] != 'vf5'}
    shared = next(p for p in profiles if p['key'] == 'vf5')
    selected.update({'VF 5': shared, 'Herio Green': shared})
    expected = selected.get(context.get('vehicle_model'))
    if (expected is None or context.get('capacity') != expected['battery_capacity_kwh']
            or context.get('max_kw') != expected['max_kw']):
        raise ValueError('Calibration context does not match the selected VinFast profile')


def audit_pilot(source, pilot, output):
    sys.path.insert(0, str(source.resolve()/'src'))
    from ranr.paths import ROOT, digest, write_json
    from ranr.gama.headless import checked_result, provenance
    from ranr.gama.pipeline import arrival_context
    from ranr.gama.infrastructure import FLEET, validate_robot_state
    if ROOT.resolve() != source.resolve():
        raise ValueError('Incorrect execution checkout')
    registration = json.loads((pilot/'registration.json').read_text())
    identity = provenance()
    if (registration['kind'] != 'native_collection_pipeline_development_pilot'
            or registration.get('not_for_official_training') is not True
            or registration['source'] != identity):
        raise ValueError('Schema audit only accepts matching explicitly development-only pilots')
    output.mkdir(parents=True, exist_ok=False)
    cases = []
    for job in registration['jobs']:
        config = job['config']; folder = Path(job['output'])
        if config.get('development') is not True or config.get('calibrating') is not True:
            raise ValueError('Not a development collection')
        assert config['fleet_identity'] == 'vinfast-heterogeneous-v1'
        manifest = json.loads((folder/'manifest.json').read_text())
        checked_result(folder, {'source': identity, 'config': config}, validate_raw=True)
        def records(filename, column):
            with (folder/filename).open() as stream:
                return [json.loads(row[column]) for row in csv.DictReader(stream) if row.get(column)]
        contexts = records('calibration_contexts.csv', 'context')
        snapshots = records('calibration_snapshots.csv', 'snapshot')
        assert contexts and snapshots
        for row in contexts:
            context = arrival_context(row)
            assert isinstance(context['capacity'], (int, float)) and context['capacity'] > 0
            assert 0 <= context['soc'] <= 100 and context['vehicle_model']
            assert context['energy'] <= context['capacity']+1e-7
            validate_context_profile(context, FLEET['profiles'])
        mode = config['charging_system_mode']
        counts = Counter(s['sid'] for s in snapshots)
        assert set(counts) == set(range(11))
        residuals = []
        for snapshot in snapshots:
            assert len(snapshot['powers']) == len(snapshot['release_lo']) == len(snapshot['release_hi'])
            assert isinstance(snapshot['busy'], list) and isinstance(snapshot['queue'], list)
            if mode == 'mobile_robot':
                assert snapshot['charging_system_mode'] == mode
                residuals.append(abs(validate_robot_state(snapshot['robot_state'])['energy_residual_kwh']))
            else:
                assert 'robot_state' not in snapshot
                for job in snapshot['busy']+snapshot['queue']:
                    assert job['capacity'] > 0 and job['max_kw'] > 0 and 0 <= job['soc'] <= 100
        fractions = Counter()
        with (folder/'calibration_fractions.csv').open() as stream:
            for row in csv.DictReader(stream):
                for key in ['release_fraction', 'energy_fraction']:
                    value = float(row[key]); assert math.isfinite(value)
                    assert value == -1 or 0 <= value <= 1
                    if value >= 0:
                        fractions[key] += 1
        cases.append({'mode': mode, 'contexts': len(contexts), 'profile_checked_contexts': len(contexts),
                      'snapshots': len(snapshots),
                      'snapshot_stations': dict(counts), 'fraction_counts': dict(fractions),
                      'maximum_robot_energy_residual_kwh': max(residuals, default=None),
                      'native_manifest_sha256': digest(folder/'manifest.json')})
    unchanged = provenance() == identity
    report = {'kind': 'development_collection_schema_audit', 'schema_passed': unchanged,
              'source_unchanged': unchanged, 'cases': cases,
              'auditor_sha256': digest(Path(__file__)),
              'parent_registration_sha256': digest(pilot/'registration.json'),
              'full_collection_gate_passed': False, 'calibration_created': False,
              'calibration_accepted': False, 'scientific_acceptance': False,
              'scope': 'Raw native row schemas and physical metadata only. Full registered collection-duration and independent-seed requirements remain mandatory.'}
    write_json(output/'report.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--pilot', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = audit_pilot(args.source, args.pilot, args.output)
    print(json.dumps(result))
    raise SystemExit(0 if result['schema_passed'] else 1)
