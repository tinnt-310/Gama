"""Audit the verified recovery pair without editing either dataset or granting research gates."""
from collections import Counter
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess

BASE = Path(__file__).resolve().parent
ORIGINAL = BASE.parent
SOURCE = BASE/'source'


def read(path):
    return json.loads(path.read_text())


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            value.update(block)
    return value.hexdigest()


def main():
    from campaign import check_freeze
    from verify_fixed_compatibility import verify
    plan = read(BASE/'COLLECT_PLAN.json')
    check_freeze(plan)
    pair = read(BASE/'PAIRED_COLLECTION_RECEIPT.json')
    if pair['status'] != 'VERIFIED_PAIRED_WITH_SCOPED_FIXED_COMPATIBILITY':
        raise ValueError('No verified qualified recovery pair')
    if verify() != read(BASE/'FIXED_PHYSICAL_COMPATIBILITY_REPORT.json'):
        raise ValueError('Fixed-only compatibility changed')
    spec = importlib.util.spec_from_file_location('old_pure_coverage',ORIGINAL/'analyze_completed.py')
    coverage_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(coverage_module)
    summary = dict(source_commit=plan['source_commit'],source_commits_by_mode={
        'fixed_station':'e2f31f9e14d096de84c6064a4f91941cf3df936f',
        'mobile_robot':plan['source_commit']},
        source_identity='Distinct frozen sources; fixed-only noninterference verified',
        calibration_import_gate_granted=False,scientific_acceptance=False,datasets={})
    reviews = {}
    warning = ('Runtime error: Memory is low (0 megabytes). You should close the experiment, '
               'exit GAMA and give it more memory')
    markers = ['Runtime error','Assert failed','Error in','Exception','OutOfMemoryError',
               'GC overhead limit exceeded','A fatal error has been detected','NOT_IMPLEMENTED',
               'No parameter named','RANR_ERROR']
    for mode,job in pair['jobs'].items():
        folder = Path(job['result']['folder'])
        manifest = read(folder/'manifest.json')
        if manifest['status'] != 'complete' or not manifest['dataset_verified']:
            raise ValueError('Dataset is not sealed')
        checks = {name:digest(folder/name)==value for name,value in manifest['artifact_hashes'].items()}
        if not all(checks.values()):
            raise ValueError('Sealed artifact changed')
        metrics = read(folder/'metrics.json')
        console = (folder.parents[2]/'console.log').read_text(errors='replace')
        failures = [line for line in console.splitlines() if line.strip()!=warning and
                    any(marker in line for marker in markers)]
        kernel_base = ORIGINAL if mode=='fixed_station' else BASE
        abi = 'RANR_KERNEL_ABI=utf8-counter-v1 file:'+str(kernel_base/'kernel/ranrkernel.jar')
        resources = read(folder.parents[2]/'resources.json')['resources']
        if failures or abi not in console or any(r['exit_code'] for r in resources):
            raise ValueError('Actual native console/process verification failed')
        statuses = Counter()
        with (folder/'messages.csv').open() as stream:
            for row in csv.DictReader(stream):
                statuses[row['status']] += 1
        if statuses['delivered'] != metrics['received_messages']:
            raise ValueError('Received packet counter differs from delivery log')
        coverage = coverage_module.coverage(folder,manifest)
        summary['datasets'][mode] = dict(path=str(folder),source_sha256=manifest['source_sha256'],
            configuration_sha256=manifest['configuration_sha256'],files=len(checks),
            bytes=sum(p.stat().st_size for p in folder.iterdir() if p.is_file()),
            collection_protocol=manifest['collection_protocol'],
            measurement_validation=read(folder/'measurement_validation.json'),
            payload_validation=read(folder/'payload_validation.json'),
            physical_validation=read(folder/'physical_validation.json'),coverage=coverage,
            metrics=metrics,independent_seeds=1,
            readiness='Verified raw under its own frozen source. Two further independent seeds needed; new-source calibration import for fixed is not granted by this physical comparison report.')
        review = dict(status='SEALED_COLLECTION_INDEPENDENT_REVIEW_PASS',scientific_acceptance=False,
            path=str(folder),artifact_hashes=checks,coverage=coverage,
            resources=[{k:v for k,v in r.items() if k!='command'} for r in resources],
            console=dict(known_memory_warning_lines=sum(line.strip()==warning for line in console.splitlines()),
                         unknown_failures=failures,correct_native_ABI=True,completion_marker_present='SESSION COMPLETE' in console),
            communication=dict(logged_status_counts=dict(statuses),sent_messages=metrics['messages'],
                received_messages=metrics['received_messages'],inflight_count_inferred=metrics['messages']-sum(statuses.values()),
                sent_payload_bytes=metrics['communication_bytes'],counter_window='whole10800-minute physical episode'))
        label = 'FIXED' if mode=='fixed_station' else 'ROBOT'
        (BASE/(label+'_SEALED_REVIEW.json')).write_text(json.dumps(review,indent=2)+'\n')
        reviews[mode] = review
    robot_folder = Path(summary['datasets']['mobile_robot']['path'])
    if any(row['state'].get('telemetry_encoding')!='binary64-hex-v1' for row in read(robot_folder/'robot_ledger.json')):
        raise ValueError('Fresh actual robot data lacks exact Native producer telemetry')
    environment = dict(os.environ,RANR_WORKSPACE=str(SOURCE),PYTHONPATH=str(SOURCE/'src'),PYTHONDONTWRITEBYTECODE='1')
    for script in ('audit_consumer_schema.py','audit_state_coverage.py'):
        subprocess.run([str(SOURCE/'.venv/bin/python'),'-B',str(BASE/script),'mobile_robot'],
                       cwd=SOURCE,env=environment,check=True)
    for prefix in ('CONSUMER_SCHEMA_','STATE_COVERAGE_'):
        target = BASE/(prefix+'fixed_station.json')
        if target.exists():
            if target.read_bytes() != (ORIGINAL/target.name).read_bytes():
                raise ValueError('Reused original fixed review changed')
        else:
            target.write_bytes((ORIGINAL/target.name).read_bytes())
    # The failed run is a diagnostic reference, never a recovered training dataset.
    failed = Path(read(ORIGINAL/'ROBOT_FAILED_INVENTORY.json')['folder'])
    physical_names = ['activity_plan.json','traffic_plan.json','initial_fleet.json','vehicle_traits.json',
        'planned_exposure.json','road_graph.json','charging_intents.json','charging_needs.json',
        'request_attempts.json','intent_outcomes.json','outcomes.json','intent_time_intervals.json',
        'mobility_outcomes.json','queue_history.json','activity_events.csv','calibration_contexts.csv',
        'calibration_fractions.csv','demand.csv','demand_energy_updates.csv','driver_responses.csv',
        'events.csv','intent_events.csv','recommendations.csv','vehicles.csv','robot_events.csv']
    comparisons = {name:dict(old=digest(failed/name),new=digest(robot_folder/name)) for name in physical_names}
    changed = [name for name,row in comparisons.items() if row['old'] != row['new']]
    parity = dict(scope='Full10800-minute robot physical data; excludes affected station-counter/snapshot/packet telemetry and provenance/performance files',
                  comparisons=comparisons,unexpected_physical_differences=changed,
                  original_robot_failure_preserved=True,scientific_acceptance=False)
    (BASE/'FULL_ROBOT_PHYSICAL_PARITY.json').write_text(json.dumps(parity,indent=2)+'\n')
    (BASE/'FINAL_ANALYSIS.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
    if changed:
        raise ValueError('Full robot physical parity requires review: '+','.join(changed))
    if read(BASE/'STATE_COVERAGE_mobile_robot.json')['status']!='NO_DUPLICATES_OBSERVED':
        raise ValueError('Robot duplicate flags require semantic review')
    subprocess.run([str(SOURCE/'.venv/bin/python'),'-B',str(BASE/'render_final_report.py')],
                   cwd=BASE,env=environment,check=True)
    # Observers/finalizer may still append operational logs. Seal stable research
    # results and raw manifests, rather than hashing a file while it is written.
    stable_names = ['COLLECT_PLAN.json','SOURCE_FREEZE.json','FIXED_PHYSICAL_COMPATIBILITY_REPORT.json',
        'NUMERICAL_STRESS_REPORT.json','ROBOT_CITY_SMOKE_PARITY.json','NATIVE_PREFLIGHT.json',
        'PYTEST_FULL.xml','ACTUAL_PROCESS_BINDING.json','ACTUAL_LAUNCH_VERIFICATION.json',
        'PAIRED_COLLECTION_RECEIPT.json','FIXED_SEALED_REVIEW.json','ROBOT_SEALED_REVIEW.json',
        'CONSUMER_SCHEMA_fixed_station.json','CONSUMER_SCHEMA_mobile_robot.json',
        'STATE_COVERAGE_fixed_station.json','STATE_COVERAGE_mobile_robot.json',
        'FULL_ROBOT_PHYSICAL_PARITY.json','FINAL_ANALYSIS.json','FINAL_REPORT.md',
        'post_analysis.py','render_final_report.py','campaign.py','verify_fixed_compatibility.py']
    paths = [BASE/name for name in stable_names]
    for mode in summary['datasets']:
        folder = Path(summary['datasets'][mode]['path'])
        paths += [folder/'manifest.json',folder.parents[2]/'console.log',folder.parents[2]/'resources.json']
    (BASE/'FINAL_EVIDENCE_MANIFEST.json').write_text(json.dumps({str(p):digest(p) for p in paths},indent=2)+'\n')
    print('QUALIFIED_RECOVERY_PAIR_AUDIT_COMPLETE',flush=True)


if __name__=='__main__':
    main()
