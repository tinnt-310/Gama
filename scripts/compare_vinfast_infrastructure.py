#!/usr/bin/env python3
"""Audit a matched pair of sealed development episodes without selecting a winner."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from ranr.paths import digest, write_json
from ranr.gama.headless import checked_result
from ranr.gama.infrastructure import validate_robot_state


def compare(fixed, mobile, output):
    if output.exists():
        raise ValueError('Comparison output already exists')
    folders = {'fixed_station': fixed.resolve(), 'mobile_robot': mobile.resolve()}
    manifests = {mode: json.loads((p/'manifest.json').read_text()) for mode, p in folders.items()}
    metrics = {mode: checked_result(p, {}, validate_raw=True) for mode, p in folders.items()}
    configs = []
    for mode, manifest in manifests.items():
        config = dict(manifest['config'])
        if config.pop('charging_system_mode') != mode:
            raise ValueError('Incorrect infrastructure mode')
        configs.append(config)
    if configs[0] != configs[1]:
        raise ValueError('Pair differs beyond infrastructure mode')
    if manifests['fixed_station']['source'] != manifests['mobile_robot']['source']:
        raise ValueError('Pair does not share the same source identity')
    exogenous = ['activity_plan.json', 'vehicle_traits.json', 'traffic_plan.json', 'initial_fleet.json']
    if any(digest(fixed/n) != digest(mobile/n) for n in exogenous):
        raise ValueError('Matched seeds did not produce identical exogenous inputs')
    ledgers = json.loads((mobile/'robot_ledger.json').read_text())
    audits = [validate_robot_state(row['state']) for row in ledgers]
    states = [row['state'] for row in ledgers]
    fixed_inventory = json.loads((fixed/'station_inventory.json').read_text())
    grid_fixed = sum(r['grid_kwh'] for r in json.loads((fixed/'intent_outcomes.json').read_text()))
    totals = {key: sum(s[key] for s in states) for key in (
        'initial_kwh', 'grid_kwh', 'ev_kwh', 'movement_kwh', 'movement_m',
        'transfer_loss_kwh', 'dock_loss_kwh')}
    totals['stored_final_kwh'] = sum(a['stored_kwh'] for a in audits)
    totals['energy_residual_kwh'] = sum(a['energy_residual_kwh'] for a in audits)
    fields = ['all_demand_count', 'served_count', 'mean_wait_min', 'p95_wait_min',
              'mean_completed_time_min', 'mean_charging_min', 'stranded_count',
              'unserved_count', 'unmet_kwh', 'utilization', 'fitness_vector',
              'wall_seconds', 'cpu_seconds', 'max_rss_kib']
    resources = {
        'fixed_station': {'service_ports': sum(len(s['ports']) for s in fixed_inventory),
                          'nominal_output_kw': sum(sum(s['ports'].values()) for s in fixed_inventory),
                          'intent_grid_kwh': grid_fixed},
        'mobile_robot': {'robots': sum(len(s['robots']) for s in states),
                         'docks': sum(s['config']['docks'] for s in states),
                         'parking': sum(s['config']['parking'] for s in states),
                         'nominal_robot_output_kw': sum(len(s['robots'])*s['config']['ev_power_kw'] for s in states),
                         'dock_grid_limit_kw': sum(s['config']['grid_limit_kw'] for s in states),
                         **totals}}
    report = {
        'kind': 'matched_development_infrastructure_audit', 'passed': True,
        'runs': {mode: str(p) for mode, p in folders.items()},
        'manifest_sha256': {mode: digest(p/'manifest.json') for mode, p in folders.items()},
        'raw_fitness_validation_passed': True, 'exogenous_inputs_identical': True,
        'seed': configs[0]['seed'], 'population': {k: configs[0][k] for k in
            ('background_cars', 'private_evs', 'electric_taxis')},
        'metrics': {mode: {k: m.get(k) for k in fields} for mode, m in metrics.items()},
        'resources': resources, 'scientific_acceptance': False,
        'limitations': [
            'One development seed and a small population; no superiority inference.',
            'Infrastructure resource counts and grid powers differ.',
            'Robot initial stored energy is not free grid energy savings.',
            'Fixed grid energy is summed from all intent outcomes; no independent station-wide grid ledger.',
            'Wall times were measured during concurrent execution, not a controlled performance benchmark.',
            'No calibration, predictive validity, official training or held-out acceptance is conferred.']}
    write_json(output, report)
    print(json.dumps({'passed': True, 'output': str(output), 'scientific_acceptance': False}))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixed', type=Path, required=True)
    parser.add_argument('--mobile', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    compare(args.fixed, args.mobile, args.output)
