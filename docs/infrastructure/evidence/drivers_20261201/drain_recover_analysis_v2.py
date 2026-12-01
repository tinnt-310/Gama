"""Read-only native recovery: distinguish resident EVs from planned visitors."""
import collections
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / 'PLAN.json').read_text())
SOURCE = Path(PLAN['source']['path'])
sys.path.insert(0, str(SOURCE / 'src'))
from ranr.paths import digest, write_json
from ranr.gama.headless import checked_result, provenance
from ranr.gama.infrastructure import validate_fleet_traits


def analyze():
    assert provenance() == PLAN['source_provenance']
    assert subprocess.check_output(['git', '-C', str(SOURCE), 'rev-parse', 'HEAD'], text=True).strip() == PLAN['source']['commit']
    for ref in PLAN['input_refs']:
        assert digest(Path(ref['path'])) == ref['sha256']
    results = {}
    for mode in ('fixed_station', 'mobile_robot'):
        folder = HERE / mode / 'native'
        metrics = checked_result(folder, {'source': PLAN['source_provenance'], 'config': PLAN['configs'][mode]})
        read = lambda name: json.loads((folder / name).read_text())
        manifest = read('manifest.json')
        assert manifest['status'] == 'complete'
        assert all(read(name)['passed'] is True for name in ('physical_validation.json', 'fitness_validation.json'))
        assert read('completion.json')['finished_min'] == 361
        initial, traits, traffic = map(read, ('initial_fleet.json', 'vehicle_traits.json', 'traffic_plan.json'))
        assert len(initial) == 4700 and len({v['id'] for v in initial}) == 4700
        assert collections.Counter(v['kind'] for v in initial) == {'car': 3000, 'private': 1000, 'taxi': 700}
        resident_ids = {v['id'] for v in initial if v['kind'] != 'car'}
        visitor_ids = {v['id'] for v in traffic if v['kind'] != 'car'}
        assert len(resident_ids) == 1700 and not resident_ids & visitor_ids
        assert len(traits) == len({v['id'] for v in traits})
        assert {v['id'] for v in traits} == resident_ids | visitor_ids
        validate_fleet_traits(traits, 1000, 700)
        resident = [v for v in traits if v['id'] in resident_ids]
        for v in initial:
            if v['id'] in resident_ids:
                t = next(t for t in resident if t['id'] == v['id'])
                assert all(t[k] == v[k] for k in ('kind', 'vehicle_model', 'battery_capacity_kwh'))
        results[mode] = dict(
            native_folder=str(folder), source_commit=PLAN['source']['commit'],
            resident_vehicles=len(initial), resident_EV_count=len(resident),
            planned_visitor_EV_count=len(visitor_ids),
            resident_profiles={f'{kind}:{model}': count for (kind, model), count in collections.Counter((v['kind'], v['vehicle_model']) for v in resident).items()},
            physical_minutes=361, native_physical_valid=True, native_fitness_valid=True,
            fitness_vector=metrics['fitness_vector'], wall_seconds=metrics['wall_seconds'],
            cpu_seconds=metrics['cpu_seconds'], max_rss_kib=metrics['max_rss_kib'],
            sealed_manifest_sha256=digest(folder/'manifest.json'),
            exogenous={name: digest(folder/name) for name in ('initial_fleet.json', 'vehicle_traits.json', 'activity_plan.json', 'traffic_plan.json')},
        )
    assert results['fixed_station']['exogenous'] == results['mobile_robot']['exogenous']
    return dict(status='VINFAST_DRAIN_ANALYSIS_RECOVERED', passed=True, at=time.time(),
                analyzer_sha256=digest(Path(__file__)), plan_sha256=digest(HERE/'PLAN.json'),
                source=PLAN['source_provenance'], results=results, matched_exogenous=True,
                original_wrapper_failures_preserved=True, native_rerun=False,
                root_cause='Analyzer counted planned rush visitors as resident EVs; native ledgers correctly distinguish them.',
                scope='One-minute measurement plus 360-minute drain; full resident fleet engineering only.',
                full_collection_gate_passed=False, calibration_acceptance=False,
                predictive_validity=False, MODEL=False, official_training=False)


if __name__ == '__main__':
    target = HERE / 'ANALYSIS_RECOVERY_V2.json'
    if target.exists():
        raise FileExistsError('Preserve sealed analysis')
    report = analyze()
    write_json(target, report)
    print(json.dumps({k: report[k] for k in ('status', 'passed', 'matched_exogenous', 'native_rerun')}))
