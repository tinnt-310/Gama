"""Register long collection only from actual completed preflight evidence."""
from dataclasses import asdict
from pathlib import Path
import hashlib
import json
import os
import sys
import time

BASE = Path(__file__).resolve().parent
SOURCE = BASE/'source'
os.environ['RANR_WORKSPACE'] = str(SOURCE)
sys.path.insert(0,str(SOURCE/'src'))
from ranr.gama.headless import RunConfig
from ranr.gama.session import protocol_deviations

def read(path):
    return json.loads(path.read_text())

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

modes = ('fixed_station','mobile_robot')
physical_files = (
    'activity_plan.json','traffic_plan.json','initial_fleet.json','vehicle_traits.json',
    'planned_exposure.json','road_graph.json','charging_needs.json','charging_intents.json',
    'request_attempts.json','intent_outcomes.json','outcomes.json','intent_time_intervals.json',
    'mobility_outcomes.json','queue_history.json','events.csv','demand.csv','driver_responses.csv',
    'recommendations.csv','activity_events.csv','traffic.csv','vehicles.csv','messages.csv',
    'calibration_contexts.csv','calibration_snapshots.csv','calibration_fractions.csv',
    'demand_energy_updates.csv','daily_statistics.csv','population_population.csv')
reports={}
for mode in modes:
    manifests=[]
    for replication in (1,2):
        found=list((BASE/'preflight'/(mode+'_r'+str(replication))).glob('collection/*/*/manifest.json'))
        if len(found)!=1:
            raise ValueError('Missing smoke manifest')
        record=read(found[0])
        if record['status']!='complete':
            raise ValueError('Smoke is not complete: '+mode)
        manifests.append(found[0])
    checks={}
    for name in physical_files + (('robot_ledger.json','robot_events.csv') if mode=='mobile_robot' else ()):
        paths=[p.parent/name for p in manifests]
        hashes=[digest(p) for p in paths]
        checks[name]=dict(first=hashes[0],second=hashes[1],identical=hashes[0]==hashes[1])
    reports[mode]=dict(manifests=[str(p) for p in manifests],artifact_comparison=checks,
                      identical=all(c['identical'] for c in checks.values()))
(BASE/'REPRODUCIBILITY.json').write_text(json.dumps(reports,indent=2))
if not all(r['identical'] for r in reports.values()):
    raise ValueError('Native reproducibility mismatch, inspect REPRODUCIBILITY.json')
assert '591 passed' in (BASE/'PYTEST_FINAL.log').read_text()
assert '64 passed' in (BASE/'PYTEST_PAYLOADS.log').read_text()
assert (BASE/'NATIVE_PREFLIGHT.log').read_text().count('BUNDLE_IDENTITY_VERIFIED')==5
assert (BASE/'NATIVE_PREFLIGHT.log').read_text().count('COMPILE_PASS')==82
freeze=read(BASE/'SOURCE_FREEZE.json')
for mode in modes:
    folder=Path(reports[mode]['manifests'][1]).parent
    assert read(folder/'manifest.json')['source']==freeze['provenance']
    assert read(folder/'physical_validation.json')['passed']
    assert read(folder/'payload_validation.json')['sent_payload_bytes']>=0
plan=dict(kind='registered_seven_measurement_day_collection',registered_at=time.time(),
          source_commit=freeze['source_commit'],source_freeze_sha256=digest(BASE/'SOURCE_FREEZE.json'),
          preflight_passed=True,scientific_acceptance=False,
          reproducibility_sha256=digest(BASE/'REPRODUCIBILITY.json'),
          historical_recovery_diagnostics='PYTEST_RECOVERY.log preserves unrelated archived certificate/training failures',
          jobs={})
for mode in modes:
    config=BASE/'registered_configs'/(mode+'.json')
    expected=RunConfig.load(config)
    assert protocol_deviations(expected,'collection')=={}
    plan['jobs'][mode]=dict(configuration=str(config),configuration_sha256=digest(config),
        expected_configuration=asdict(expected),
        output=str(SOURCE/'outputs/gama_ranr/collection'/mode/'seven_day_seed800001'),
        seed=800001,measurement_minutes=10080,total_physical_minutes=10800,
        heap_mib=4096,gc='serial',native_checkpoint_supported=False)
(BASE/'COLLECT_PLAN.json').write_text(json.dumps(plan,indent=2)+'\n')
print('PREFLIGHT PASS: both native replications, payloads, physical ledgers and source bindings verified')
print('Registered two native Collect workloads; execution has not started yet.')
