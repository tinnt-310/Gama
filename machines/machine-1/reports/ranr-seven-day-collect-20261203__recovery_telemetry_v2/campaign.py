"""Durable deterministic execution of the two registered seven-day Collect jobs."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

BASE = Path(__file__).resolve().parent
SOURCE = BASE / 'source'
MODES = ('fixed_station', 'mobile_robot')
STATE = BASE / 'CAMPAIGN_STATE.json'


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    temporary = path.with_suffix(path.suffix + '.pending')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')
    temporary.replace(path)


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def process_identity(pid):
    try:
        fields = Path('/proc', str(pid), 'stat').read_text().split(') ', 1)[1].split()
        return dict(pid=pid, start_ticks=int(fields[19]), state=fields[0])
    except (FileNotFoundError, ProcessLookupError):
        return None


def alive(identity):
    current = process_identity(identity['pid']) if identity else None
    return bool(current and current['start_ticks'] == identity['start_ticks']
                and current['state'] != 'Z')


def check_freeze(plan):
    if digest(Path(__file__).resolve()) != plan['control_sha256']:
        raise ValueError('Recovery executor changed')
    if digest(BASE/'SOURCE_FREEZE.json') != plan['source_freeze_sha256']:
        raise ValueError('Source freeze registration changed')
    freeze = read(BASE / 'SOURCE_FREEZE.json')
    for reference in freeze['files']:
        path = Path(reference['path'])
        value = (hashlib.sha256(os.readlink(path).encode()).hexdigest()
                 if reference.get('symlink') else digest(path))
        if value != reference['sha256']:
            raise ValueError('Frozen execution input changed: ' + str(path))
    groups = {
        'gaml': [(SOURCE/'models', '*.gaml')],
        'orchestrator': [(SOURCE/'src/ranr', '*.py')],
        'configuration_fixtures': [(SOURCE/'configs/gama', '*.json'), (SOURCE/'tests/fixtures', '*.json')],
    }
    for group, searches in groups.items():
        actual = {str(path.relative_to(SOURCE)) for folder, pattern in searches for path in folder.rglob(pattern)}
        if actual != set(freeze['provenance'][group]):
            raise ValueError('Frozen source inventory changed: ' + group)
    for job in plan['jobs'].values():
        if digest(Path(job['configuration'])) != job['configuration_sha256']:
            raise ValueError('Registered configuration changed')


def worker(mode):
    plan = read(BASE / 'COLLECT_PLAN.json')
    check_freeze(plan)
    job = plan['jobs'][mode]
    target = Path(job['output'])
    target.parent.mkdir(parents=True, exist_ok=True)
    environment = dict(os.environ,
        RANR_WORKSPACE=str(SOURCE), PYTHONPATH=str(SOURCE/'src'),
        PYTHONDONTWRITEBYTECODE='1', MPLCONFIGDIR=str(BASE/'mpl'),
        GAMA_HOME='/opt/gama-platform', RANR_JAVA_HEAP_MIB=str(plan['java_heap_mib']),
        RANR_JAVA_GC='serial')
    command = [str(SOURCE/'.venv/bin/python'), '-B', str(SOURCE/'scripts/run_session.py'),
        '--config', job['configuration'], '--kind', 'collection', '--output', str(target)]
    receipt = BASE / ('WORKER_' + mode + '.json')
    with (BASE / ('COLLECT_' + mode + '.log')).open('ab', buffering=0) as log:
        process = subprocess.Popen(command, cwd=SOURCE, env=environment,
                                   stdout=log, stderr=subprocess.STDOUT)
        record = dict(mode=mode, worker=process_identity(os.getpid()),
            child=process_identity(process.pid), started_at=time.time(), command=command,
            output=str(target), status='RUNNING')
        write(receipt, record)
        code = process.wait()
    record.update(status='EXITED', returncode=code, finished_at=time.time())
    write(receipt, record)
    return code


def verify_job(mode, job):
    folders = list((Path(job['output'])/'collection'/mode).glob('*/manifest.json'))
    if len(folders) != 1:
        raise ValueError('Expected exactly one native collection: ' + mode)
    folder = folders[0].parent
    manifest = read(folders[0])
    if (manifest.get('status') != 'complete' or not manifest.get('dataset_verified')
            or manifest['config']['measure_minutes'] != 10080
            or manifest['config']['warmup_minutes'] != 360
            or manifest['config']['deadline_minutes'] != 360
            or manifest['config']['charging_system_mode'] != mode
            or manifest['collection_protocol'] != 'collect-7day-measurement-v1'):
        raise ValueError('Native verification incomplete: ' + mode)
    for name, expected in manifest['artifact_hashes'].items():
        if digest(folder/name) != expected:
            raise ValueError('Sealed artifact changed: ' + name)
    if manifest['source'] != read(BASE/'SOURCE_FREEZE.json')['provenance']:
        raise ValueError('Run does not match its registered source freeze')
    if manifest['config'] != job['expected_configuration']:
        raise ValueError('Run does not match its registered configuration')
    coverage = read(folder/'measurement_validation.json')
    if coverage['station_snapshots'] != 22176:
        raise ValueError('Seven measurement days not covered')
    return dict(folder=str(folder), manifest_sha256=digest(folders[0]),
                source_sha256=manifest['source_sha256'],
                artifact_count=len(manifest['artifact_hashes']),
                bytes=sum(p.stat().st_size for p in folder.iterdir() if p.is_file()))


def finish_pair(jobs):
    comparisons = {}
    for name in ('activity_plan.json','traffic_plan.json','initial_fleet.json',
                 'vehicle_traits.json','planned_exposure.json','road_graph.json'):
        hashes = {mode: digest(Path(job['result']['folder'])/name)
                  for mode, job in jobs.items()}
        comparisons[name] = dict(hashes=hashes, identical=len(set(hashes.values())) == 1)
    if not all(row['identical'] for row in comparisons.values()):
        raise ValueError('Exogenous collection inputs differ')
    from verify_fixed_compatibility import verify
    plan = read(BASE/'COLLECT_PLAN.json')
    certificate = verify()
    if (digest(BASE/'FIXED_PHYSICAL_COMPATIBILITY_REPORT.json') != plan['fixed_compatibility_sha256']
            or certificate != read(BASE/'FIXED_PHYSICAL_COMPATIBILITY_REPORT.json')
            or jobs['fixed_station']['result'] != certificate['original_fixed']):
        raise ValueError('Reused fixed source/physical compatibility changed')
    original_failure = read(Path(plan['original_robot_failure_inventory']))
    if digest(Path(plan['original_robot_failure_inventory'])) != plan['original_robot_failure_inventory_sha256']:
        raise ValueError('Original failed evidence inventory changed')
    for reference in original_failure['files']:
        if digest(Path(original_failure['folder'])/reference['name']) != reference['sha256']:
            raise ValueError('Original failed robot evidence changed')
    result = dict(status='VERIFIED_PAIRED_WITH_SCOPED_FIXED_COMPATIBILITY', jobs=jobs,
                  exogenous_comparison=comparisons, scientific_acceptance=False,
                  source_identity='Distinct frozen source identities; fixed-only noninterference verified',
                  fixed_compatibility_sha256=plan['fixed_compatibility_sha256'],
                  calibration_import_gate_granted=False,
                  original_robot_failure_inventory=plan['original_robot_failure_inventory'],
                  original_robot_failure_preserved=True)
    write(BASE/'PAIRED_COLLECTION_RECEIPT.json', result)


def controller():
    plan = read(BASE/'COLLECT_PLAN.json')
    if not plan.get('preflight_passed'):
        raise ValueError('Verified preflight is required')
    check_freeze(plan)
    state = read(STATE) if STATE.exists() else dict(status='RUNNING', jobs={mode:dict(status='PENDING') for mode in MODES})
    while True:
        active = 0
        for mode, job in state['jobs'].items():
            if job['status'] == 'COMPLETED':
                continue
            receipt = BASE / ('WORKER_' + mode + '.json')
            record = read(receipt) if receipt.exists() else None
            if record and record['status'] == 'EXITED':
                if record['returncode']:
                    job.update(status='FAILED', worker_receipt=str(receipt))
                    state.update(status='FAILED', blocker=mode + ' native worker failed')
                    write(STATE, state)
                    return 1
                job.update(status='COMPLETED', result=verify_job(mode, plan['jobs'][mode]))
                continue
            identity = record['worker'] if record else job.get('worker')
            if alive(identity) or (record and alive(record.get('child'))):
                job.update(status='RUNNING', worker=identity)
                active += 1
                processes = []
                for process_path in Path('/proc').iterdir():
                    if not process_path.name.isdigit():
                        continue
                    try:
                        fields = (process_path/'stat').read_text().split(') ',1)[1].split()
                        if int(fields[2]) != identity['pid']:
                            continue
                        processes.append(dict(pid=int(process_path.name),comm=(process_path/'comm').read_text().strip(),
                            rss_kib=int(fields[21])*os.sysconf('SC_PAGE_SIZE')//1024,
                            cpu_ticks=int(fields[11])+int(fields[12])))
                    except (OSError, ValueError):
                        continue
                job['owned_processes'] = processes
                for path in (Path(plan['jobs'][mode]['output'])/'collection'/mode).glob('*/native_progress.json'):
                    try:
                        job['native_progress'] = read(path)
                        job['progress_observed_at'] = time.time()
                    except json.JSONDecodeError:
                        pass
                continue
            if identity:
                state.update(status='INTERRUPTED', blocker=mode + ' worker disappeared without completion receipt')
                write(STATE, state)
                return 1
            available = int(next(line.split()[1] for line in Path('/proc/meminfo').read_text().splitlines()
                                 if line.startswith('MemAvailable:')))
            if active >= 1 or available < plan['admission_min_available_kib']:
                job.update(status='RESOURCE_WAIT', available_memory_kib=available)
                continue
            check_freeze(plan)
            with (BASE/('WORKER_' + mode + '.log')).open('ab', buffering=0) as log:
                process = subprocess.Popen([sys.executable, '-u', str(Path(__file__).resolve()), 'worker', mode],
                    cwd=BASE, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            job.update(status='RUNNING', worker=process_identity(process.pid))
            active += 1
            write(STATE, state)
        state['updated_at'] = time.time()
        if all(job['status'] == 'COMPLETED' for job in state['jobs'].values()):
            check_freeze(plan)
            finish_pair(state['jobs'])
            state['status'] = 'COMPLETE'
            write(STATE, state)
            return 0
        write(STATE, state)
        print(json.dumps({mode:dict(status=job['status'],
            minutes=job.get('native_progress',{}).get('simulated_minutes'))
            for mode,job in state['jobs'].items()}), flush=True)
        time.sleep(60)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'worker':
        raise SystemExit(worker(sys.argv[2]))
    with (BASE/'.controller.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            code = controller()
        except Exception as error:
            try:
                state = read(STATE)
            except (OSError, ValueError):
                state = {}
            state.update(status='REQUIRES_REVIEW', blocker=str(error), updated_at=time.time())
            write(STATE, state)
            print(type(error).__name__ + ': ' + str(error), flush=True)
        # Recorded scientific failures need a new hypothesis, not identical retries.
        # Unexpected controller crashes are still restarted and reconcile owned workers.
        raise SystemExit(0)
