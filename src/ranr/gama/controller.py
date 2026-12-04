"""One durable canonical native-GAMA pipeline, from verification to training."""
from contextlib import contextmanager,ExitStack
from dataclasses import asdict
from pathlib import Path
import argparse,hashlib,json,os,signal,subprocess,sys,time,traceback
from ._compat import flock_exclusive_nb, flock_unlock, kill_process_tree, subprocess_session_kwargs
if os.name != 'nt':
    import fcntl
else:
    class _FcntlCompat:
        LOCK_EX = 2
        LOCK_NB = 4
        LOCK_UN = 8
        @staticmethod
        def flock(stream, op):
            if op & 8:
                flock_unlock(stream)
            else:
                flock_exclusive_nb(stream)
    fcntl = _FcntlCompat()
from ranr.paths import ROOT as SOURCE,digest,write_json
from .headless import OUTPUT,RunConfig,provenance,native_progress,METHODS
from .evidence import reference,verify_reference,read_evidence,verify_native
from .training_time import durable_replace,owner_token,still_alive

ROOT=SOURCE.parent
BASE=ROOT.parent
UNIT='gama-ranr-canonical.service'
STAGES=('python_tests','native_validation','compatibility','accuracy','predictive','model','smoke',
        'development','design','freeze','performance')


def load(path):return json.loads(Path(path).read_text())


def source_fingerprint(source):
    return hashlib.sha256(json.dumps(source,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def require(value,reason):
    if not value:raise ValueError(reason)


def durable_json(path,record):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    durable_replace(path,(json.dumps(record,indent=2,allow_nan=False)+'\n').encode())


def unit_properties(unit=UNIT,missing=False):
    result=subprocess.run(['systemctl','--user','show',unit,'-p','MainPID','-p','ActiveState',
        '-p','MemoryMax','-p','ControlGroup'],text=True,capture_output=True,timeout=15)
    if result.returncode and missing:return dict(MainPID='0',ActiveState='inactive',MemoryMax='0',ControlGroup='')
    require(result.returncode==0,'Cannot inspect canonical resource ownership')
    return dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)


def check(reg,require_hold=True):
    from .execution import assert_checkout_modules
    assert_checkout_modules()
    require(reg['kind']=='canonical_native_end_to_end' and reg['source']==provenance(),
            'Canonical registered source/runtime changed')
    require(reg['source_sha256']==source_fingerprint(reg['source']),'Source fingerprint changed')
    require(reg['resources']==dict(heap_mib=8192,native_overhead_mib=1024,host_reserve_gib=2,memory_max_gib=24)
            and reg['hours']==72 and reg['worker_options']==[1,2] and reg['held_out_720'] is False
            and reg['stages']==list(STAGES),'Registered resource/protocol policy changed')
    commit=subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()
    require(commit==reg['source_commit'],'Canonical source commit changed')
    require(not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip(),
            'Canonical checkout changed after source registration')
    require(int(os.environ.get('RANR_JAVA_HEAP_MIB','2048'))==reg['resources']['heap_mib'],
            'Runtime heap differs from registered budget')
    require(not any(os.environ.get(k) for k in ('JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVA_OPTIONS')),
            'Unregistered JVM options refused')
    required={ROOT/'base_config.json',ROOT/'authorization.json',ROOT/UNIT,
        BASE/'physical_fifo_recovery_20261102/registration.json',BASE/'R01_R03_PREREGISTRATION.json',
        BASE/'R01_EXECUTION_DESIGN.json',BASE/'accepted_data_v5/calibration.json',BASE/'accepted_data_v5/acceptance.json'}
    require(required<={Path(ref['path']) for ref in reg['dependencies']},'Canonical dependency inventory incomplete')
    for ref in reg['dependencies']:verify_reference(ref)
    if reg.get('recovery_profile')=='native_driving_integration':
        from .adoption import verify_driving_repair
        require(reg.get('automatic_scientific_retry') is False,'Scientific retry is forbidden')
        verify_driving_repair(verify_reference(reg['driving_repair']))
    if require_hold:
        hold=load(BASE/'TRAINING_LAUNCH_HOLD.json');guard=Path(hold['guard_path'])
        require(hold.get('active') is True and guard.is_dir() and guard.stat().st_ino==reg['hold_inode'],
                'Official launch reservation changed')
        verify_reference(reg['inherited_marker'])


@contextmanager
def legacy_locks():
    """Retain mutual exclusion with historical services; do not execute them."""
    with ExitStack() as stack:
        streams=[stack.enter_context(path.open('a')) for path in (BASE/'.end_to_end.lock',BASE/'release/.worker.lock')]
        for stream in streams:fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield streams


def assert_exclusive():
    state=load(ROOT/'state.json')
    require(state.get('owner')==owner_token(),'Canonical controller ownership changed')
    own=unit_properties()
    require(int(own['MainPID'])==os.getpid(),'Controller is not canonical service owner')


def capacity(workers=2,disk_gib=40):
    reg=load(ROOT/'registration.json');policy=reg['resources']
    require(workers in (1,2) and policy['heap_mib']==8192,'Unregistered native workload')
    available=next(int(s.split()[1]) for s in Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:'))
    native=workers*(policy['heap_mib']+policy['native_overhead_mib'])*1024
    host=native+policy['host_reserve_gib']*1024**2
    service=native+4*1024**2
    own=unit_properties();group=own.get('ControlGroup','')
    require(group,'Canonical service control group is missing')
    for folder in Path('/proc').iterdir():
        if not folder.name.isdigit():continue
        try:
            if (folder/'comm').read_text().strip()!='java':continue
            if b'gama' in (folder/'cmdline').read_bytes().lower():
                require(group in (folder/'cgroup').read_text(),'Foreign GAMA owns resources; no overlapping launch')
        except (FileNotFoundError,ProcessLookupError):continue
    require(available>=host,'Insufficient RAM for two heap8 JVMs, overhead and registered host reserve')
    fs=os.statvfs(ROOT);require(fs.f_bavail*fs.f_frsize>=disk_gib*1024**3,'Insufficient disk for native artifacts/checkpoints')
    require(own['MemoryMax']=='infinity' or int(own['MemoryMax'])>=service*1024,'Service memory limit below registered requirement')
    return dict(available_memory_kib=available,required_memory_kib=host,workers=workers,service=own)


def status(stage,**fields):
    previous=load(ROOT/'state.json') if (ROOT/'state.json').exists() else {}
    previous.update(stage=stage,updated_at=time.time(),pid=os.getpid(),owner=owner_token(),**fields)
    durable_json(ROOT/'state.json',previous)
    render(previous)
    print(json.dumps(dict(stage=stage,status=previous.get('status'),reason=previous.get('reason',''))),flush=True)


def render(state):
    report=SOURCE/'docs/CANONICAL_REFACTOR_VI.md'
    intro=report.read_text() if report.exists() else '# Canonical RANR–AW\n'
    done=state.get('completed',{})
    rows=[]
    for name in STAGES:
        verdict=('PASS' if name in done else
            'FAIL' if name==state.get('failed_stage') else
            'RUNNING' if name==state.get('stage') and state.get('status')=='running' else 'PENDING')
        rows.append((name,verdict))
    text=intro+'\n\n## Trạng thái thực thi trực tiếp\n\n'
    reg=load(ROOT/'registration.json') if (ROOT/'registration.json').exists() else {}
    text+='Source commit: `'+reg.get('source_commit','NOT REGISTERED')+'`.\n\n'
    text+='Source fingerprint SHA256: `'+reg.get('source_sha256','NOT REGISTERED')+'`.\n\n'
    text+=f"Updated epoch {state['updated_at']}; stage `{state['stage']}`; status `{state.get('status')}`.\n\n"
    text+='| Stage | Trạng thái |\n|---|---|\n'+''.join(f'|{a}|{b}|\n' for a,b in rows)
    text+='\nOfficial training: **'+state.get('official_training','BLOCKED')+'**.\n'
    progress=state.get('physical_accuracy_progress')
    if progress:
        text+=f"\nPhysical accuracy: {progress['completed_jobs']}/20 jobs completed; completion does not imply accuracy PASS.\n\n"
        text+='| Step(s) | Method | State | Simulated(min) | Requests complete |\n|---|---|---|---|---|\n'
        for row in progress['jobs']:
            native=row.get('native_progress') or {}
            text+=f"|{row['step_seconds']}|{row['method']}|{row['status']}|{native.get('simulated_minutes','')}|{native.get('completed_requests','')}|\n"
    physical=ROOT/'benchmark/physical_steps.json'
    if physical.exists():
        text+='\n| Step(s) | Method | Accuracy | Reasons |\n|---|---|---|---|\n'
        for seconds,record in load(physical).items():
            for method,row in record['methods'].items():
                text+=f"|{seconds}|{method}|{'PASS' if row['passed'] else 'FAIL'}|{', '.join(row['reasons'])}|\n"

    text+='\n'+state.get('reason','')+'\n'
    text+='\nNguồn trực tiếp: `state.json`, `diagnostic.json`, log từng stage và native manifests trong canonical/.\n'
    (ROOT/'STATUS_VI.md').write_text(text)


def wait_capacity(workers=2):
    while True:
        try:return capacity(workers)
        except ValueError as error:
            status('waiting_resources',status='running',training_ready=False,official_training='BLOCKED',reason=str(error))
            time.sleep(15)


def cli(config,*args):
    return [sys.executable,'-B',str(SOURCE/'scripts/ranr_checked.py'),'--config',str(config),*map(str,args)]


def stop_owned_native():
    owners=[]
    for folder in (ROOT/'benchmark',ROOT/'predictive',ROOT/'native_smoke',ROOT/'development',ROOT/'design',BASE/'official_training/optimizer'):
        for path in folder.rglob('owned_processes.json'):
            for owner in load(path):
                if still_alive(owner):
                    try:os.killpg(owner['pid'],signal.SIGTERM);owners.append(owner)
                    except ProcessLookupError:pass
    deadline=time.monotonic()+10
    while time.monotonic()<deadline and any(still_alive(o) for o in owners):time.sleep(.2)
    for owner in owners:
        if still_alive(owner):
            try:os.killpg(owner['pid'],signal.SIGKILL)
            except ProcessLookupError:pass


def physical_progress():
    rows=[]
    for seconds in (1,5,10,30,60):
        for method in METHODS:
            folder=(ROOT/'benchmark/physical_reference'/method if seconds==1 else
                    ROOT/'benchmark/physical_steps'/str(seconds)/method)
            manifest=folder/'manifest.json'
            if not manifest.exists():continue
            record=load(manifest)
            row=dict(step_seconds=seconds,method=method,status=record.get('status'),
                native_progress=native_progress(folder))
            rows.append(row)
    return dict(registered_jobs=20,completed_jobs=sum(r['status']=='complete' for r in rows),jobs=rows)


def run_child(name,command,reg,*,timeout=7*86400,lock_files=(),hold=True):
    check(reg,require_hold=hold)
    with (ROOT/(name+'.log')).open('ab') as log:
        environment={**os.environ,'RANR_CONTROLLER_OWNER':json.dumps(owner_token()),'RANR_STAGE':name}
        child=subprocess.Popen(command,cwd=SOURCE,env=environment,stdout=log,stderr=subprocess.STDOUT,
            start_new_session=True,pass_fds=tuple(f.fileno() for f in lock_files))
        durable_json(ROOT/'active_process.json',dict(owner=owner_token(child.pid),command=command,
            stage=name,started_at=time.time(),timeout_seconds=timeout))
        started=time.monotonic()
        try:
            while child.poll() is None:
                check(reg,require_hold=hold)
                require(time.monotonic()-started<timeout,'Technical stage timeout; artifacts preserved')
                fields=dict(status='running',active_child_pid=child.pid,active_stage_wall_seconds=time.monotonic()-started,
                    official_training='RUNNING' if not hold else 'BLOCKED',training_ready=not hold,
                    reason='Native computation; scientific progress comes from completed artifacts')
                if name=='accuracy':fields['physical_accuracy_progress']=physical_progress()
                for path,key in [(ROOT/'predictive/progress.json','predictive_progress'),(OUTPUT/'validation_progress.json','native_validation_progress')]:
                    if path.exists():
                        progress=load(path)
                        if progress.get('source')==reg['source']:fields[key]=progress
                status(name,**fields);time.sleep(15)
            # Read terminal manifests after child exit, including failed accuracy.
            # The last polling snapshot can still say 19/20 or running.
            terminal=dict(active_child_pid=None,active_stage_wall_seconds=time.monotonic()-started)
            if name=='accuracy':terminal['physical_accuracy_progress']=physical_progress()
            status(name,**terminal)
            require(child.returncode==0,name+' failed; inspect '+str(ROOT/(name+'.log')))
        finally:
            if child.poll() is None:
                try:os.killpg(child.pid,signal.SIGTERM)
                except ProcessLookupError:pass
                stop_owned_native()
                try:child.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    try:os.killpg(child.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    child.wait()


def verify_action_ownership(name):
    expected=json.loads(os.environ.get('RANR_CONTROLLER_OWNER','null'))
    require(expected is not None and still_alive(expected) and expected==load(ROOT/'state.json').get('owner')
            and os.environ.get('RANR_STAGE')==name,'Stage lacks live canonical controller ownership')
    group=unit_properties().get('ControlGroup')
    require(group and group in Path('/proc/self/cgroup').read_text(),'Stage is outside canonical service control group')


def action(name):
    reg=load(ROOT/'registration.json');check(reg)
    verify_action_ownership(name)
    if name=='python_tests':
        existing=ROOT/'engineering_tests/results/canonical_regression.json'
        if reg.get('recovery_profile')=='native_driving_integration' and existing.exists():
            proof=read_evidence(existing)
            require(proof.get('kind')=='canonical_engineering_regression' and proof.get('tests',0)>0
                and proof.get('native_gama_invoked') is False
                and not any(proof.get(k) for k in ('failures','errors','skipped','expected_failures')),
                'Complete current-source engineering regression required for reuse')
            return
        from .testing import execute
        execute()
        return
    if name=='native_validation':
        if reg.get('recovery_profile')=='native_driving_integration':
            from .adoption import publish_native_review
            publish_native_review();return
        from .validation import validate_suite
        validate_suite(True,2);return
    if name=='compatibility':
        from .adoption import verify_history,run_native_compatibility,certify
        verify_history(BASE,ROOT/'historical_verification.json')
        run_native_compatibility(BASE);certify(BASE);return
    config_path=ROOT/'benchmark/accuracy_config.json'
    config=RunConfig.load(config_path if config_path.exists() else ROOT/'base_config.json')
    if name=='accuracy':
        from .adoption import prepare_mc_cache
        from .benchmarking import benchmark
        prepare_mc_cache(BASE);benchmark(config,ROOT/'benchmark',[1,2],72,stage='accuracy')
    elif name=='predictive':
        from .predictive import execute
        execute(config,ROOT/'predictive',lambda name,**fields:print(json.dumps(dict(stage=name,**fields)),flush=True),lambda:check(reg),workers=2)
    elif name=='model':
        from .acceptance import model_acceptance
        model_acceptance(config)
    elif name=='smoke':
        from .optimizer_smoke import execute
        execute(config,ROOT/'native_smoke',ROOT/'model_acceptance.json',lambda name,**fields:print(json.dumps(dict(stage=name,**fields)),flush=True))
    elif name=='development':
        from .development import development,verify_development
        proof=development(config,ROOT/'development',workers=2);require(proof['passed'],'Development scientific failure')
        verify_development(OUTPUT/'development_validation.json',config)
    elif name=='design':
        from .design import validate_design
        validate_design(config,ROOT/'design',workers=2)
    elif name=='freeze':
        from .design import DEFAULT_DESIGN,freeze_design,validate_freeze
        from .contracts import OBJECTIVE_CONFIG_HASH
        decision=dict(selected_config=DEFAULT_DESIGN,objective_config_hash=OBJECTIVE_CONFIG_HASH,
            review_sha256=digest(ROOT/'design/review.json'),selection_rule='preregistered defaults; variants are sensitivity evidence; no post-hoc model selection')
        path=ROOT/'design_decision.json'
        if path.exists():require(load(path)==decision,'Scientific design decision changed')
        else:write_json(path,decision)
        freeze_design(ROOT/'design',path);validate_freeze(OUTPUT/'design_freeze.json',config)
    elif name=='performance':
        from .benchmarking import benchmark
        result=benchmark(config,ROOT/'benchmark',[1,2],72,stage='performance')
        require(result['passed'],'Representative complete native workload does not fit72h')
    else:raise ValueError('Unknown registered stage: '+name)


def stage_evidence(name):
    if name=='python_tests':
        raw=read_evidence(ROOT/'engineering_tests/results/canonical_regression.json')
        require(raw['native_gama_invoked'] is False and not raw['failures'] and not raw['errors'] and not raw['skipped'],
                'Engineering proof incomplete')
        write_json(ROOT/'engineering_acceptance.json',dict(passed=True,source=provenance(),native_acceptance=False,
            tests=raw['tests'],dependencies=[reference(ROOT/'engineering_tests/results/canonical_regression.json')]))
    paths={'python_tests':[ROOT/'engineering_acceptance.json'],
        'native_validation':[OUTPUT/'validation.json',ROOT/'energy_regression.json'],
        'compatibility':[ROOT/'certificate.json',ROOT/'compatibility_acceptance.json'],
        'accuracy':[ROOT/'benchmark/accuracy_gate.json',ROOT/'benchmark/accuracy_config.json',ROOT/'native_MC_review.json'],
        'predictive':[ROOT/'predictive/acceptance.json'],'model':[ROOT/'model_acceptance.json'],
        'smoke':[ROOT/'native_smoke/acceptance.json'],'development':[OUTPUT/'development_validation.json'],
        'design':[ROOT/'design/review.json'],'freeze':[OUTPUT/'design_freeze.json'],
        'performance':[ROOT/'benchmark/budget.json']}[name]
    for path in paths:
        row=load(path)
        if path.name!='accuracy_config.json':require(row.get('passed') is True and row.get('source')==provenance(),'Stage lacks current scientific acceptance: '+str(path))
    return [reference(path) for path in paths]


def initialize(authority):
    require(not (ROOT/'registration.json').exists(),'Canonical registration already exists; never reset a run/budget')
    require(not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip(),
            'Commit reviewed canonical source and tests before registering execution')
    old=BASE/'physical_fifo_recovery_20261102';require(load(old/'state.json')['status']=='failed','Prior failure boundary changed')
    require(not (BASE/'official_training/optimizer/checkpoint.pkl').exists(),'Existing official checkpoint requires compatible resume, never fresh registration')
    native_reg=load(old/'registration.json');hold=load(BASE/'TRAINING_LAUNCH_HOLD.json')
    require(hold['active'] is True and Path(hold['guard_path']).stat().st_ino==native_reg['hold_inode'],'Launch reservation changed')
    config=load(old/'base_config.json');config['calibration_import_certificate']=str(ROOT/'certificate.json')
    write_json(ROOT/'base_config.json',config)
    unit=ROOT/UNIT
    unit.write_text(service_text())
    write_json(ROOT/'authorization.json',dict(request=reference(Path(authority)),technical_repair_authorized=True,
        scientific_protocol_changes=False,held_out_720=False,official_hours=72))
    commit=subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()
    dependencies=[reference(ROOT/'base_config.json'),reference(ROOT/'authorization.json'),reference(unit),reference(old/'registration.json'),
        reference(BASE/'R01_R03_PREREGISTRATION.json'),reference(BASE/'R01_EXECUTION_DESIGN.json'),
        reference(BASE/'accepted_data_v5/calibration.json'),reference(BASE/'accepted_data_v5/acceptance.json'),
        *[reference(p) for p in sorted((SOURCE/'tests/native_reviews').glob('*.gaml'))]]
    reg=dict(kind='canonical_native_end_to_end',source=provenance(),source_commit=commit,created_at=time.time(),
        source_sha256=source_fingerprint(provenance()),service=UNIT,hours=72,worker_options=[1,2],held_out_720=False,hold_inode=native_reg['hold_inode'],
        inherited_marker=native_reg['inherited_marker'],dependencies=dependencies,
        resources=dict(heap_mib=8192,native_overhead_mib=1024,host_reserve_gib=2,memory_max_gib=24),
        stages=list(STAGES),automatic_scientific_retry=False)
    durable_json(ROOT/'registration.json',reg)
    status('initialized',status='initialized',completed={},official_training='BLOCKED',training_ready=False,
           reason='Canonical source registered; current-source native/scientific gates must run')


def initialize_driving(authority,repair):
    """Register one replacement canonical owner after bounded native repair review."""
    import shutil
    from .adoption import verify_driving_repair
    require(unit_properties(missing=True)['MainPID']=='0','Canonical service is still running')
    prior=BASE/'canonical_idm_20261108'
    old_state=load(prior/'state.json')
    require(old_state.get('status')=='scientific_blocked' and old_state.get('failed_stage')=='accuracy',
        'Only the preserved pre-training canonical accuracy failure is covered')
    require(not (BASE/'official_training/inputs_frozen.json').exists(),
        'Existing official training lineage needs compatible resume, never replacement')
    verified=verify_driving_repair(repair)
    require(verified['source']==provenance(),'Repair source changed')
    target=ROOT/'driving_repair.json'
    require(not target.exists(),'Driving repair registration already exists')
    shutil.copy2(repair,target)
    require(digest(target)==digest(Path(repair)),'Repair review copy changed')
    initialize(authority)
    reg=load(ROOT/'registration.json')
    reg.update(recovery_profile='native_driving_integration',driving_repair=reference(target),
        preserved_canonical_registration=reference(prior/'registration.json'),
        preserved_canonical_failure=reference(prior/'state.json'))
    reg['dependencies'].extend([reference(target),reference(prior/'registration.json'),reference(prior/'state.json')])
    durable_json(ROOT/'registration.json',reg)
    status('initialized',status='initialized',official_training='BLOCKED',training_ready=False,
        reason='Reviewed native driving repair registered; no scientific gate transferred; native suite is explicitly reviewed')


def verify_technical_revision(previous,state,diagnostic,review,current):
    """Only reviewed engineering/test repairs can reopen a technical failure.

    A scientific failure, official checkpoint or modified research inputs cannot
    be reclassified by this operation. All dependent gates rerun on new source.
    """
    require(state.get('status')=='failed' and diagnostic.get('classification')=='technical_root_cause_repair_required',
            'Only diagnosed technical failure can be revised; scientific failure requires protocol review')
    require(review.get('kind')=='canonical_technical_repair_review' and review.get('passed') is True
            and review.get('source')==current and bool(review.get('root_cause'))
            and review.get('scientific_protocol_changed') is False,'Reviewed current-source technical repair required')
    require(previous['source_sha256']==review.get('previous_source_sha256'), 'Repair does not identify failed source')
    for key,value in previous['source'].items():
        if key in ('gaml','orchestrator'):continue
        require(current.get(key)==value,'Technical revision changed research/runtime inputs: '+key)
    production=lambda source:{k:v for k,v in source['gaml'].items() if not k.startswith('models/tests/')}
    require(production(current)==production(previous['source']),'Physical implementation changed; scoped re-registration review required')


def snapshot_revision_receipts(archive):
    """Keep published receipts and their original-path/hash mapping intact."""
    import shutil
    snapshots=[]
    paths=[*ROOT.glob('*.json'),*[p for p in OUTPUT.glob('*.json') if p.is_file()]]
    status_file=ROOT/'STATUS_VI.md'
    if status_file.exists():paths.append(status_file)
    for path in paths:
        target=archive/path.relative_to(ROOT)
        target.parent.mkdir(parents=True,exist_ok=True)
        original=reference(path);shutil.copy2(path,target)
        require(digest(target)==original['sha256'],'Revision snapshot copy changed')
        snapshots.append(dict(original=original,snapshot=reference(target)))
    durable_json(archive/'receipt_snapshots.json',dict(kind='immutable_failed_attempt_receipts',
        scientific_acceptance=False,items=snapshots))


def revise(review_path):
    """Preserve the failed attempt and register a tested technical revision."""
    import shutil
    with (ROOT/'.worker.lock').open('a') as own,legacy_locks():
        fcntl.flock(own,fcntl.LOCK_EX|fcntl.LOCK_NB)
        require(unit_properties()['MainPID']=='0','Stop the canonical service before source revision')
        assert_no_surviving_stage()
        require(not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip(),
                'Commit tested technical repair before revision')
        require(not (BASE/'official_training/inputs_frozen.json').exists()
                and not (BASE/'official_training/optimizer/checkpoint.pkl').exists(),
                'Official training lineage cannot be reset by technical revision')
        previous=load(ROOT/'registration.json');state=load(ROOT/'state.json');diagnostic=load(ROOT/'diagnostic.json')
        review=read_evidence(review_path);current=provenance()
        verify_technical_revision(previous,state,diagnostic,review,current)
        require(review['failed_registration']['sha256']==digest(ROOT/'registration.json')
                and review['diagnostic']['sha256']==digest(ROOT/'diagnostic.json'),'Repair failure boundary changed')
        engineering=read_evidence(verify_reference(review['engineering']))
        require(engineering.get('kind')=='canonical_engineering_regression' and engineering.get('native_gama_invoked') is False
                and not any(engineering.get(k) for k in ('failures','errors','skipped','expected_failures')),
                'Complete current engineering regression required before revision')
        hold=load(BASE/'TRAINING_LAUNCH_HOLD.json')
        require(hold['active'] is True and Path(hold['guard_path']).stat().st_ino==previous['hold_inode'],
                'Training launch hold changed')
        verify_reference(previous['inherited_marker'])
        for ref in previous['dependencies']:verify_reference(ref)
        archive=ROOT/'history'/str(time.time_ns());archive.mkdir(parents=True)
        # Native raw data stays in its original immutable directory. Preserve
        # receipts/logs before replacing only current registration/state files.
        snapshot_revision_receipts(archive)
        for path in ROOT.glob('*.log'):path.rename(archive/path.name)
        reg={**previous,'source':current,'source_sha256':source_fingerprint(current),
            'source_commit':subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip(),
            'created_at':time.time(),'technical_revision':reference(Path(review_path)),
            'prior_attempt':reference(archive/'registration.json'),
            'dependencies':[*previous['dependencies'],reference(Path(review_path)),reference(archive/'registration.json')]}
        durable_json(ROOT/'registration.json',reg)
        durable_json(ROOT/'state.json',dict(stage='initialized',status='initialized',completed={},
            updated_at=time.time(),official_training='BLOCKED',training_ready=False,
            reason='Reviewed technical repair registered; all current-source gates must rerun',
            prior_attempt=str(archive)))
        render(load(ROOT/'state.json'))
        print(json.dumps(dict(revision_registered=True,source_commit=reg['source_commit'],prior_attempt=str(archive))))


def assert_no_surviving_stage():
    """A dead controller cannot authorize overlapping work after recovery."""
    active=ROOT/'active_process.json'
    if active.exists():
        require(not still_alive(load(active)['owner']),
                'Previous canonical stage is still alive; no duplicate recovery')
    for folder in (ROOT/'benchmark',ROOT/'predictive',ROOT/'native_smoke',ROOT/'development',
                   ROOT/'design',BASE/'official_training/optimizer'):
        for path in folder.rglob('owned_processes.json'):
            require(not any(still_alive(o) for o in load(path)),
                    'Previous native child still owns work; no duplicate recovery')


def run():
    with (ROOT/'.worker.lock').open('a') as own,legacy_locks() as streams:
        fcntl.flock(own,fcntl.LOCK_EX|fcntl.LOCK_NB)
        reg=load(ROOT/'registration.json');previous=load(ROOT/'state.json')
        require(previous['status'] not in ('failed','scientific_blocked','complete','budget_limited'),
                'Terminal/failure state requires root-cause review, not blind retry')
        if previous.get('owner') and still_alive(previous['owner']):
            require(previous['owner']==owner_token(),'A canonical controller is already active')
        assert_no_surviving_stage()
        done=previous.get('completed',{})
        status('starting',status='running',official_training='BLOCKED',training_ready=False,completed=done)
        assert_exclusive()
        try:
            if (BASE/'official_training/inputs_frozen.json').exists():
                from .acceptance import official
                official(reg,streams,resume=True);return
            for name in STAGES:
                check(reg)
                if name in done:
                    for ref in done[name]['evidence']:verify_reference(ref)
                    stage_evidence(name);continue
                wait_capacity(2)
                command=[sys.executable,'-B',str(SOURCE/'scripts/ranr_checked.py'),'pipeline','action',name]
                run_child(name,command,reg,lock_files=streams)
                evidence=stage_evidence(name)
                done[name]=dict(finished_at=time.time(),evidence=evidence)
                status(name,status='running',completed=done)
            from .acceptance import readiness,official
            capacity(2);readiness(reg)
            done['readiness']=dict(evidence=[reference(OUTPUT/'pre_training_acceptance.json')])
            status('training_ready',status='running',completed=done,training_ready=True,reason='All13gates verified; conditional official launch authorized')
            official(reg,streams)
        except BaseException as error:
            scientific=False
            for path in (ROOT/'benchmark/physical_steps.json',ROOT/'predictive/acceptance.json',ROOT/'benchmark/budget.json'):
                if not path.exists():continue
                row=load(path)
                if path.name=='physical_steps.json':scientific=scientific or row.get('60',{}).get('passed') is False
                else:scientific=scientific or row.get('passed') is False
            diagnostic=dict(error=str(error),traceback=traceback.format_exc(),at=time.time(),
                classification='scientific_review_required' if scientific else 'technical_root_cause_repair_required',automatic_retry=False)
            durable_json(ROOT/'diagnostic.json',diagnostic)
            failed_stage=load(ROOT/'state.json').get('stage')
            status('fail_stop',status='scientific_blocked' if scientific else 'failed',training_ready=False,
                official_training='BLOCKED',reason=str(error),automatic_retry=False,failed_stage=failed_stage)
            stop_owned_native()
            raise


def service_text():
    return ('[Unit]\nDescription=Canonical GAMA RANR native validation and conditional training\nAfter=default.target\n\n'
        '[Service]\nType=simple\nWorkingDirectory='+str(SOURCE)+'\n'
        'Environment=PYTHONDONTWRITEBYTECODE=1\nEnvironment=RANR_JAVA_HEAP_MIB=8192\n'
        'Environment=OPENBLAS_NUM_THREADS=1\nEnvironment=OMP_NUM_THREADS=1\n'
        'Environment=RANR_WORKSPACE='+str(SOURCE)+'\nEnvironment=PYTHONPATH='+str(SOURCE/'src')+'\n'
        'ExecStart="'+sys.executable+'" -B '+str(SOURCE/'scripts/ranr_checked.py')+' pipeline run\n'
        'StandardOutput=append:'+str(ROOT/'worker.log')+'\nStandardError=inherit\n'
        'KillMode=control-group\nTimeoutStopSec=45\nOOMPolicy=stop\nMemoryMax=24G\n'
        'CPUAffinity=4 5 6 7\nNice=10\nRestart=no\n\n[Install]\nWantedBy=default.target\n')


def install_service():
    reg=load(ROOT/'registration.json');check(reg)
    require(unit_properties('gama-ranr-physical-fifo-20261102.service')['MainPID']=='0',
            'Historical GAMA service still owns work')
    require(unit_properties(missing=True)['MainPID']=='0','Canonical service already running')
    for args in [('disable','gama-ranr-physical-fifo-20261102.service'),('link','--force',str(ROOT/UNIT)),
                 ('daemon-reload',),('enable','--force',UNIT),('start',UNIT)]:
        subprocess.run(['systemctl','--user',*args],check=True,text=True,capture_output=True,timeout=60)
    time.sleep(3)
    props=unit_properties()
    require(props['ActiveState']=='active' and int(props['MainPID'])>0,'Canonical service did not stay active')
    durable_json(ROOT/'service_receipt.json',dict(at=time.time(),properties=props,registration=reference(ROOT/'registration.json'),
        unit=reference(ROOT/UNIT),source=provenance(),scope='Durable controller active; scientific gates remain pending'))
    if reg.get('recovery_profile')=='native_driving_integration':
        durable_json(BASE/'ACTIVE_CANONICAL_PIPELINE.json',dict(root=str(ROOT),service=UNIT,
            state=str(ROOT/'state.json'),source_commit=reg['source_commit'],
            registration=reference(ROOT/'registration.json'),receipt=reference(ROOT/'service_receipt.json'),
            prior_canonical=str(BASE/'canonical'),scientific_acceptance_transferred=False))


def main(argv=None):
    clock_args=sys.argv[1:] if argv is None else list(argv)
    if clock_args and clock_args[0]=='scientific-recovery':return scientific_recovery_main(clock_args[1:])
    if clock_args and clock_args[0]=='clock-research':return clock_research_main(clock_args[1:])
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('initialize','initialize-driving','revise','install','run','resume','action','status'))
    parser.add_argument('stage',nargs='?',choices=STAGES)
    parser.add_argument('--authority',type=Path)
    parser.add_argument('--repair-review',type=Path)
    args=parser.parse_args(argv)
    if args.operation=='initialize':
        require(args.authority is not None,'Explicit user authority file required');initialize(args.authority)
    elif args.operation=='initialize-driving':
        require(args.authority is not None and args.repair_review is not None,
            'Explicit authority and verified native driving repair review required')
        initialize_driving(args.authority,args.repair_review)
    elif args.operation=='revise':
        require(args.repair_review is not None,'Hash-linked technical repair review required');revise(args.repair_review)
    elif args.operation=='status':print(json.dumps(load(ROOT/'state.json'),indent=2))
    elif args.operation=='install':install_service()
    elif args.operation=='action':
        require(args.stage is not None,'Registered stage required');action(args.stage)
    else:run()


# Bounded experimental continuation. This profile has no path to training or
# canonical installation. Complete jobs are sealed checkpoints; GAMA episodes
# themselves retain their existing no-checkpoint limitation.
def clock_tasks():
    return [(method,step) for step in (1,5,10,30,60) for method in METHODS]


def clock_job_folder(method,step):
    require((method,step) in clock_tasks(),'Unregistered physical accuracy job')
    if step==1:return ROOT/'benchmark/physical_reference'/method
    return ROOT/'benchmark/physical_steps'/str(step)/method


def clock_service_name(index):
    require(isinstance(index,int) and index>=0,'Nonnegative research batch index required')
    path=ROOT/'clock_research_registration.json'
    prefix=load(path).get('service_prefix','gama-ranr-clock-accuracy-20261119-') if path.exists() else 'gama-ranr-clock-accuracy-20261119-'
    require(prefix.startswith('gama-ranr-') and all(ch.isalnum() or ch=='-' for ch in prefix),'Invalid service namespace')
    return prefix+str(index).zfill(4)+'.service'


def clock_capacity():
    processes=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():continue
        try:
            if (p/'comm').read_text().strip()=='java':processes.append(int(p.name))
        except (FileNotFoundError,PermissionError,ProcessLookupError):continue
    workers=max(0,min(2,2-len(processes)))
    available=next(int(x.split()[1]) for x in Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:'))
    while workers and available<(workers*9+2)*1024*1024:workers-=1
    require(workers>0,'No safe registered JVM/RAM capacity available')
    return dict(workers=workers,external_java_pids=processes,MemAvailable_kib=available)


def clock_span_seconds(value):
    import re
    units={'d':86400.,'h':3600.,'min':60.,'s':1.,'ms':.001,'us':.000001}
    tokens=list(re.finditer(r'(\d+(?:\.\d+)?)\s*(min|ms|us|d|h|s)',value))
    require(tokens and not re.sub(r'(\d+(?:\.\d+)?)\s*(min|ms|us|d|h|s)','',value).strip(),
        'Unbounded/unrecognized service runtime')
    return sum(float(t.group(1))*units[t.group(2)] for t in tokens)


def clock_service_policy(unit):
    fields=('MainPID','ActiveState','MemoryMax','RuntimeMaxUSec','Restart','MemoryCurrent','CPUUsageNSec')
    result=subprocess.run(['systemctl','--user','show',unit,*['-p'+name for name in fields]],
        text=True,capture_output=True,timeout=15)
    require(result.returncode==0,'Cannot verify research service resource policy')
    values=dict(row.split('=',1) for row in result.stdout.splitlines() if '=' in row)
    require(int(values['MainPID'])==os.getpid() and values['ActiveState'] in ('active','activating'),
        'Research controller is not the actual service owner')
    require(values['Restart']=='no' and int(values['MemoryMax'])==24*1024**3
        and 0<clock_span_seconds(values['RuntimeMaxUSec'])<=14400,
        'Research service resource/timeout policy changed')
    require(os.sched_getaffinity(0)=={4,5,6,7},'Research CPU affinity must remain4–7')
    return values


def clock_schedule_batch(index,reg):
    budget=load(verify_reference(reg['task_budget']))
    remaining=budget['deadline_epoch']-time.time()
    require(remaining>180,'Insufficient remaining task budget for another bounded batch')
    unit=clock_service_name(index);folder=ROOT/'controller/batches'/str(index);folder.mkdir(parents=True,exist_ok=True)
    properties=unit_properties(unit,missing=True)
    require(properties['MainPID']=='0' and properties['ActiveState'] not in ('active','activating'),
        'Research batch already owns execution')
    # A one-shot handoff, armed only after the predecessor completed. Never
    # restart a failed service or reschedule a scientific failure.
    command=['systemd-run','--user','--unit='+unit.removesuffix('.service'),'--on-active=3s',
        '--property=Restart=no','--property=RuntimeMaxSec='+str(int(min(14400,remaining-30))),
        '--property=MemoryMax=24G','--property=CPUAffinity=4-7','--property=KillMode=control-group',
        '--property=WorkingDirectory='+str(SOURCE),'--property=StandardOutput=append:'+str(folder/'worker.log'),
        '--property=StandardError=inherit','--setenv=PYTHONDONTWRITEBYTECODE=1',
        '--setenv=RANR_JAVA_HEAP_MIB=8192','--setenv=OPENBLAS_NUM_THREADS=1','--setenv=OMP_NUM_THREADS=1',
        '--setenv=RANR_WORKSPACE='+str(SOURCE),'--setenv=PYTHONPATH='+str(SOURCE/'src'),'--setenv=RANR_CLOCK_UNIT='+unit,
        sys.executable,'-B',str(SOURCE/'scripts/ranr_checked.py'),'pipeline','clock-research','batch','--index',str(index)]
    result=subprocess.run(command,text=True,capture_output=True,timeout=30)
    require(result.returncode==0,'Could not schedule bounded research continuation: '+result.stdout+result.stderr)
    durable_json(folder/'launch.json',dict(unit=unit,command=command,at=time.time(),output=result.stdout,
        source=provenance(),kind='one_shot_success_handoff',automatic_scientific_retry=False))
    return unit


def clock_research_main(argv):
    from .adoption import clock_registration,review_clock_source,publish_clock_native_review,verify_history,run_native_compatibility,certify,prepare_mc_cache,energy_profile,pressure_profile
    from .benchmarking import estimator_accuracy,physical_comparison,THRESHOLDS,FITNESS_TOLERANCES
    from .headless import run as native_run,checked_result
    from .concurrency import ordered_map
    from dataclasses import replace
    import threading
    parser=argparse.ArgumentParser(description='Experimental clock research only; no canonical/training authority')
    parser.add_argument('operation',choices=('prepare','batch','status','resume-technical'))
    parser.add_argument('--index',type=int,default=0)
    parser.add_argument('--reason')
    args=parser.parse_args(argv)
    if args.operation=='status':print(json.dumps(load(ROOT/'clock_state.json'),indent=2));return
    reg=clock_registration();review_clock_source()
    frozen_clock_registration=reference(ROOT/'clock_research_registration.json')
    history=Path(reg['history_root']);task=Path(reg['task_root']);budget=load(verify_reference(reg['task_budget']))
    require(time.time()<budget['deadline_epoch'],'Original72h task budget exhausted')
    require(int(os.environ.get('RANR_JAVA_HEAP_MIB','0'))==8192,'Registered8GiB heap required')
    require(not any(os.environ.get(k) for k in ('JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVA_OPTIONS')),
        'Unregistered JVM options refused')
    require(subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()==reg['source_commit'],
        'Research source commit changed')
    require(not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip(),
        'Research source checkout is dirty')
    require(unit_properties(reg['execution_service'],missing=True)['MainPID']=='0',
        'Physics validation executor is still active')
    state_path=ROOT/'clock_state.json';previous=load(state_path) if state_path.exists() else {}
    technical_resume=args.operation=='resume-technical'
    if technical_resume:
        require(previous.get('status')=='FAILED' and args.reason and len(args.reason.strip())>=10,
            'Explicit technical diagnosis reason and a technical failure required')
        require((ROOT/'research_accuracy_config.json').exists(),'Compatibility/preparation must be repaired independently')
        args.operation='batch';args.index=previous.get('next_batch_index',previous.get('batch_index',0))
    else:
        require(previous.get('status') not in ('SCIENTIFIC_BLOCKED','FAILED','BUDGET_EXHAUSTED'),
            'Terminal research result requires root-cause review, not automatic retry')
    if previous.get('status')=='RESEARCH_ACCURACY_PASS':print(json.dumps(previous,indent=2));return
    if args.operation=='prepare' and (ROOT/'research_accuracy_config.json').exists():
        print(json.dumps(previous,indent=2));return
    mutex=threading.Lock();stop=threading.Event();started=time.monotonic();streams=[];published=False
    state=dict(kind='experimental_clock_research_controller',status='RUNNING',gate=args.operation,
        source=str(SOURCE),source_commit=reg['source_commit'],source_identity=source_fingerprint(provenance()),
        service=os.environ.get('RANR_CLOCK_UNIT',clock_service_name(args.index) if args.operation=='batch' else 'gama-ranr-clock-prior-review-20261119.service'),
        pid=os.getpid(),owner=owner_token(),started_at=time.time(),task_deadline=budget['deadline_epoch'],
        batch_index=args.index,completed_jobs=previous.get('completed_jobs',{}),
        physics_execution_root=reg['execution_root'],physics_execution_commit=reg['execution_commit'],
        validation_root=reg['validation_root'],
        canonical_adopted=False,official_training='BLOCKED',training_ready=False,automatic_retry=False)
    def publish(**kw):
        with mutex:
            state.update(kw,heartbeat_at=time.time());durable_json(state_path,state)
            durable_json(ROOT/'state.json',state);durable_json(task/'state.json',state)
            if energy_profile() or pressure_profile():
                master=load(ROOT/'MASTER_STATE.json')
                stage=('CALIBRATION' if state['gate'] in ('prepare','calibration_compatibility') else ('SCIENTIFIC_BLOCKED' if state['status']=='SCIENTIFIC_BLOCKED' else ('READINESS' if state['status']=='RESEARCH_ACCURACY_PASS' else 'ACCURACY')))
                master.update(state,stage=stage,scientific_accuracy=state.get('physical_accuracy','RUNNING' if stage=='ACCURACY' else 'PENDING'),
                    finished_at=state.get('finished_at'),error=state.get('error'),
                    original_task_budget=reg['task_budget'],official_training='NOT_AUTHORIZED',training_ready=False)
                durable_json(ROOT/'MASTER_STATE.json',master)
            durable_json(task/'active_attempt.json',dict(root=str(ROOT),source=str(SOURCE),
                source_commit=reg['source_commit'],service=state['service'],execution_root=reg['execution_root']))
            durable_json(Path(reg.get('research_pointer',str(task.parent/'ACTIVE_PHYSICAL_CLOCK_RESEARCH.json'))),dict(root=str(task),state=str(task/'state.json'),
                source_root=str(SOURCE),source_commit=reg['source_commit'],service=state['service'],
                report=str(task/'FINAL_REPORT_VI.md'),canonical_adopted=False))
            for name in ('microfixture_results.json','full_fleet_comparison.json','repeatability_results.json','F04_results.json',
                'calibration_status.json','physical_accuracy_status.json','resource_usage.json'):
                target=ROOT/name;link=task/name
                if link.is_symlink() and link.resolve()!=target.resolve():link.unlink();link.symlink_to(target)
            resource=dict(status='MEASURED_PARTIAL',observed_at=time.time(),service=state['service'],
                physics_execution_resource=(reference(Path(reg['validation_root'])/'resource_usage.json') if (Path(reg['validation_root'])/'resource_usage.json').exists() else None),
                completed_jobs=[{**{k:item.get(k) for k in ('method','step_seconds','strict_wall_seconds','native_reported_wall_seconds','recovered_sealed_job')},
                    'cpu_seconds':item.get('metrics',{}).get('cpu_seconds'),
                    'max_rss_kib':item.get('metrics',{}).get('max_rss_kib')}
                    for item in state.get('completed_jobs',{}).values()],
                scope='Actual sealed-job timings; not official training feasibility acceptance')
            durable_json(ROOT/'resource_usage.json',resource)
    def guard():
        require(time.time()<budget['deadline_epoch'],'Original72h task budget exhausted')
        require(provenance()==reg['source'],'Research executable changed')
        verify_reference(frozen_clock_registration);verify_reference(reg['task_budget'])
        for ref in reg.get('analysis_artifacts',[]):verify_reference(ref)
        for ref in reg['protected']:verify_reference(ref)
        require(load(state_path).get('owner')==owner_token(),'Research ownership changed')
    def heartbeat():
        while not stop.wait(30):publish()
    try:
        for path in (history/'.end_to_end.lock',history/'release/.worker.lock'):
            stream=path.open('a');streams.append(stream);until=time.monotonic()+30
            while True:
                try:fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB);break
                except BlockingIOError:
                    require(time.monotonic()<until,'Another execution owner retains historical lock');time.sleep(.2)
        fresh=load(state_path) if state_path.exists() else {}
        require(fresh.get('status') not in ('SCIENTIFIC_BLOCKED','BUDGET_EXHAUSTED')
            and (fresh.get('status')!='FAILED' or technical_resume),'Terminal research result must not retry')
        if technical_resume:
            require(fresh==previous,'Failure state changed during technical recovery handoff')
            archive=ROOT/'controller/recoveries'/str(time.time_ns());archive.mkdir(parents=True)
            (archive/'failed_state.json').write_bytes(state_path.read_bytes())
            durable_json(archive/'recovery.json',dict(reason=args.reason,at=time.time(),source=provenance(),
                failed_state=reference(archive/'failed_state.json'),scope='Sealed-job recovery only; unsealed partial jobs remain blocked'))
            state['technical_recovery']=reference(archive/'recovery.json')
        if args.operation=='batch':require(args.index==fresh.get('next_batch_index',0),'Stale or duplicate batch handoff rejected')
        state['completed_jobs']=fresh.get('completed_jobs',{})
        own_policy=clock_service_policy(state['service']);state['service_policy']=own_policy
        published=True;publish();threading.Thread(target=heartbeat,daemon=True).start();guard()
        if args.operation=='prepare':
            capacity=clock_capacity();publish(gate='calibration_compatibility',capacity=capacity)
            native_review=publish_clock_native_review()
            if Path(reg['validation_root']).resolve()!=ROOT.resolve() and not pressure_profile():
                for name in ('microfixture_results.json','full_fleet_comparison.json','repeatability_results.json','F04_results.json'):
                    target=ROOT/name
                    if not target.exists():target.symlink_to(Path(reg['validation_root'])/name)
            publish(completed=[dict(gate='native_regression',passed=True,fixtures=182,kind='scoped_clock_verifier_review',
                execution_commit=reg['execution_commit'],evidence=reference(ROOT/'native_validation_review.json') if energy_profile() else reference(SOURCE/'outputs/gama_ranr/validation.json'))])
            if not energy_profile():verify_history(history,ROOT/'historical_verification.json')
            run_native_compatibility(history,workers=capacity['workers'])
            proof=certify(history)
            prior_status=dict(status='SCOPED_PRIOR_IMPORT_PASS',source=provenance(),scope=proof['scope'],
                certificate=reference(ROOT/'certificate.json'),empirical_distribution_equivalence=False,
                predictive_validity='PENDING',canonical_adopted=False,official_training='BLOCKED')
            durable_json(ROOT/'calibration_status.json',prior_status)
            prepare_mc_cache(history)
            provisional=RunConfig(development=True,coupled_physics=True,physical_substep_seconds=1.,
                calibration=proof['calibration']['path'],calibration_import_certificate=str(ROOT/'certificate.json'),
                background_cars=3000,private_evs=1000,electric_taxis=700,initial_hour=6,
                warmup_minutes=10,measure_minutes=180,deadline_minutes=360,step_seconds=60,
                case='burst',seed=900101,timeout_seconds=13800,trace=False)
            accuracy=estimator_accuracy(provisional,ROOT/'benchmark')
            config=replace(provisional,samples=accuracy['selected_samples'])
            durable_json(ROOT/'research_accuracy_config.json',asdict(config))
            durable_json(ROOT/'benchmark/research_accuracy_registration.json',dict(kind='experimental_clock_physical_accuracy',
                source=provenance(),config=asdict(config),registered_jobs=[list(x) for x in clock_tasks()],
                estimator=accuracy,thresholds=THRESHOLDS,fitness_tolerances=FITNESS_TOLERANCES,
                certificate=reference(ROOT/'certificate.json'),task_budget=reg['task_budget'],
                no_held_out=True,no_training=True))
            publish(status='PREPARED',gate='physical_accuracy',calibration='SCOPED_PRIOR_IMPORT_PASS',estimator=accuracy,next_batch_index=0)
            next_unit=clock_schedule_batch(0,reg);publish(next_service=next_unit,finished_at=time.time());return
        config=RunConfig(**load(ROOT/'research_accuracy_config.json'))
        registration=load(ROOT/'benchmark/research_accuracy_registration.json')
        require(registration['source']==provenance() and registration['config']==asdict(config)
            and registration['registered_jobs']==[list(x) for x in clock_tasks()],
            'Physical accuracy registration/config changed')
        require(config.coupled_physics and config.development and config.initial_hour==6
            and config.warmup_minutes==10 and config.measure_minutes==180 and config.deadline_minutes==360
            and config.seed==900101 and config.case=='burst' and config.timeout_seconds==13800,
            'Experimental physical benchmark protocol changed')
        verify_reference(registration['certificate'])
        completed=dict(state['completed_jobs']);pending=[]
        task_order=[tuple(x) for x in reg.get('task_order',clock_tasks())]
        require(len(task_order)==20 and set(task_order)==set(clock_tasks()),'Registered physical task grid changed')
        for method,step in task_order:
            key=method+'/'+str(step)
            if key in completed:
                verify_reference(completed[key]['manifest'])
                checked_result(clock_job_folder(method,step),{'source':provenance()},validate_raw=True)
            else:
                folder=clock_job_folder(method,step)
                if folder.exists():
                    metrics=checked_result(folder,{'source':provenance()},validate_raw=True)
                    manifest=load(folder/'manifest.json');expected=replace(config,method=method,step_seconds=step)
                    require(manifest['config']==asdict(expected) and manifest['parameters']['parameters']==
                        [0.]*(4 if method=='Fixed-Weights' else 20),'Recovered sealed job inputs changed')
                    completed[key]=dict(method=method,step_seconds=step,manifest=reference(folder/'manifest.json'),
                        F04=reference(folder/'fitness_validation.json'),metrics=metrics,strict_wall_seconds=None,
                        recovered_sealed_job=True,native_reported_wall_seconds=metrics['wall_seconds'])
                else:pending.append((method,step))
        if pending:
            capacity=clock_capacity();selected=pending[:capacity['workers']]
            if pressure_profile():
                expected=max(reg['strict_wall_estimates'][m+'/'+str(dt)] for m,dt in selected)*1.20+120.
                if time.time()+expected>=budget['deadline_epoch']:
                    energy_accuracy_snapshot(completed,'BUDGET_EXHAUSTED')
                    publish(status='BUDGET_EXHAUSTED',gate='bounded_revalidation_budget',
                        completed_jobs=completed,active_jobs=[],remaining_jobs=[list(x) for x in pending],
                        reason='Next bounded pair does not fit original deadline with measured walltime margin',
                        expected_next_pair_seconds=expected,finished_at=time.time(),physical_accuracy='PENDING')
                    return
            publish(gate='physical_accuracy',capacity=capacity,active_jobs=[dict(method=m,step_seconds=dt) for m,dt in selected])
            def job(task_item):
                method,step=task_item;guard();folder=clock_job_folder(method,step)
                require(not folder.exists(),'Unsealed partial result needs explicit technical diagnosis: '+str(folder))
                allowance=min(13800.,14400.-180.-(time.monotonic()-started),budget['deadline_epoch']-time.time()-120.)
                require(allowance>120,'Insufficient remaining bounded service/task time')
                begin=time.monotonic();metrics=native_run(replace(config,method=method,step_seconds=step),
                    [0.]*(4 if method=='Fixed-Weights' else 20),folder,wall_limit=allowance)
                checked_result(folder,{'source':provenance()},validate_raw=True)
                result=dict(method=method,step_seconds=step,manifest=reference(folder/'manifest.json'),
                    F04=reference(folder/'fitness_validation.json'),strict_wall_seconds=time.monotonic()-begin,
                    metrics=metrics,finished_at=time.time(),native_exit_code=0,exit_code_observation='Checked native launch returned successfully and sealed its manifest')
                with mutex:completed[method+'/'+str(step)]=result
                publish(completed_jobs=dict(completed))
                return result
            ordered_map(job,selected,capacity['workers'])
        physical={}
        for step in (5,10,30,60):
            details={}
            for method in METHODS:
                candidate=completed.get(method+'/'+str(step));ref=completed.get(method+'/1')
                if candidate and ref:
                    details[method]={**physical_comparison(candidate['metrics'],ref['metrics']),
                        'metrics':candidate['metrics'],'candidate':candidate['manifest'],'reference':ref['manifest']}
            if details:physical[str(step)]=dict(passed=len(details)==4 and all(x['passed'] for x in details.values()),methods=details)
        durable_json(ROOT/'benchmark/physical_steps.json',physical)
        if energy_profile() or pressure_profile():energy_accuracy_snapshot(completed,'RUNNING' if len(completed)<20 else ('RESEARCH_ACCURACY_PASS' if physical['60']['passed'] else 'SCIENTIFIC_BLOCKED'))
        if len(completed)==20:
            passed=physical['60']['passed']
            result=dict(kind='experimental_clock_physical_accuracy',status='PASS' if passed else 'FAIL',
                passed=passed,source=provenance(),registered_jobs=20,completed_jobs=20,
                thresholds=THRESHOLDS,fitness_tolerances=FITNESS_TOLERANCES,
                locked_config=asdict(config),steps=physical,canonical_adopted=False,official_training='BLOCKED',
                scope='Research physical accuracy at registered production target60s; no MODEL or official training acceptance',
                dependencies=[reference(ROOT/'certificate.json'),reference(ROOT/'benchmark/physical_steps.json'),
                    *[x['manifest'] for x in completed.values()]])
            durable_json(ROOT/'physical_accuracy_status.json',result)
            publish(status='RESEARCH_ACCURACY_PASS' if passed else 'SCIENTIFIC_BLOCKED',gate='physical_accuracy_complete',
                physical_accuracy=result['status'],completed_jobs=completed,active_jobs=[],finished_at=time.time())
            return
        guard();publish(status='BATCH_COMPLETE',gate='physical_accuracy',completed_jobs=completed,active_jobs=[],next_batch_index=args.index+1)
        next_unit=clock_schedule_batch(args.index+1,reg);publish(next_service=next_unit,finished_at=time.time())
    except BaseException:
        exhausted=budget['deadline_epoch']-time.time()<=180
        if published:
            publish(status='BUDGET_EXHAUSTED' if exhausted else 'FAILED',gate='fail_stop',
                error=traceback.format_exc(),finished_at=time.time(),official_training='BLOCKED')
        else:
            durable_json(ROOT/'controller'/('startup_failure_'+str(os.getpid())+'.json'),dict(
                status='FAILED',error=traceback.format_exc(),at=time.time(),pid=os.getpid(),
                scope='Did not acquire/publish execution ownership; active owner state left intact'))
        raise
    finally:
        stop.set()
        for stream in reversed(streams):stream.close()


def recovery_fixture_contract(kind, data):
    """Diagnostic contract fixed before physical repair; never edits accuracy gates."""
    if kind=='energy_event':
        crossing=data['first_observed_cross_seconds']
        initial_low=data['initial_soc']<=data['threshold']
        observed_at=0.0 if initial_low else crossing
        expected=observed_at>=0 and observed_at<190.0*60.0
        intents=[x for x in data['intents'] if x['vehicle_id']==data['vehicle_id']]
        tolerance=load(SOURCE/'configs/gama/objective.json')['time_tol_min']
        actual=intents[0]['at'] if intents else None
        passed=(len(intents)==1 and abs(actual-observed_at/60.0)<=tolerance) if expected else not intents
        return dict(passed=passed,expected_need=expected,first_native_boundary_cross_seconds=observed_at,
            intent_count=len(intents),intent_at_min=actual,time_tolerance_min=tolerance,
            dispatch_times_min=[x['at'] for x in data['attempts']],
            scope='Physical energy-event timestamp; policy/dispatch schedule remains world tick')
    if kind=='spawn_observation':
        import csv,io,math
        events=list(csv.DictReader(io.StringIO('at,vehicle_id,kind,event,gateway,x,y,soc\n'+data['events'])))
        by_id={int(x['vehicle_id']):x for x in events if x['event']=='entered'}
        pairs=[]
        for plan in data['plans']:
            expected=math.ceil(float(plan['at'])*60.0/data['step_seconds'])*data['step_seconds']/60.0
            actual=float(by_id[plan['id']]['at'])
            pairs.append(dict(vehicle_id=plan['id'],plan_min=plan['at'],realized_min=actual,ceil_world_min=expected))
        return dict(passed=all(abs(x['realized_min']-x['ceil_world_min'])<1e-9 for x in pairs),
            status='REGISTERED_WORLD_TICK_RULE_REPRODUCED',rows=pairs,
            scope='Observation of existing schedule, not an invariance gate or bug classification')
    if kind=='driver_draws':
        def independent(seed,domain,entity):
            modulus=2147483647;v=1+abs(seed)%(modulus-1)
            for part in (domain,entity,0):
                v=(v*48271+part+1)%modulus;v=(v*16807+1)%modulus
            for _ in range(3):v=(v*v)%modulus;v=(v*16807+1)%modulus
            return max(1e-12,min(1.-1e-12,v/modulus))
        rows=[]
        for item in data['samples']:
            values={str(domain):independent(900101,domain,item['request_key']) for domain in (211,212)}
            errors={str(domain):abs(item['domain'+str(domain)]-values[str(domain)]) for domain in (211,212)}
            rows.append(dict(native=item,independent=values,absolute_errors=errors))
        return dict(passed=all(max(x['absolute_errors'].values())<1e-12 for x in rows),rows=rows,
            scope='Native keyed arithmetic; actual historical unexported policy observations are not reconstructed')
    if kind=='native_marker':
        return dict(passed=True,scope='Existing native marker/assertions only; no new scientific acceptance')
    raise ValueError('Unknown diagnostic fixture contract: '+kind)


def scientific_recovery_main(argv):
    """One bounded owner for registered native diagnostic batches in this checkout."""
    import inspect,threading
    from .native_kernel import build as build_kernel,registration as kernel_registration
    from .validation import run_model
    parser=argparse.ArgumentParser()
    parser.add_argument('operation',choices=('fixtures','status','finalize'))
    parser.add_argument('--registration',type=Path)
    args=parser.parse_args(argv)
    state_path=ROOT/'MASTER_STATE.json'
    if args.operation=='status':print(json.dumps(load(state_path),indent=2));return
    if args.operation=='finalize':
        require(args.registration is not None,'Frozen reporting recovery registration required')
        return finalize_accuracy_technical(args.registration)
    require(args.registration is not None,'Frozen diagnostic registration required')
    reg=load(args.registration)
    frozen_registration=reference(args.registration)
    require(reg['kind']=='bounded_native_recovery_fixtures','Wrong recovery registration')
    budget=load(verify_reference(reg['original_task_budget']))
    require(load(state_path)['original_task_budget']==reg['original_task_budget']
        and load(state_path)['task_deadline']==budget['deadline_epoch'],'Recovery budget lineage changed')
    require(budget['deadline_epoch']==reg['task_deadline'] and time.time()<budget['deadline_epoch'],
        'Original72hour task budget exhausted/changed; never reset')
    require(reg['source_commit']==subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip(),
        'Diagnostic source commit changed')
    require(not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip(),
        'Freeze diagnostic source before native execution')
    contract=hashlib.sha256(inspect.getsource(recovery_fixture_contract).encode()).hexdigest()
    require(contract==reg['fixture_contract_sha256'],'Diagnostic contract changed after registration')
    for record in reg['artifacts']+reg['protected']:verify_reference(record)
    for actions in reg.get('after_job_analysis',{}).values():
        for action in actions:verify_reference(action['script'])
    require(int(os.environ.get('RANR_JAVA_HEAP_MIB','0'))==8192,'Diagnostic heap must be registered8GiB')
    require(not any(os.environ.get(k) for k in ('JAVA_TOOL_OPTIONS','_JAVA_OPTIONS','JDK_JAVA_OPTIONS')),
        'Unregistered JVM options refused')
    service=os.environ.get('RANR_RECOVERY_UNIT','')
    props=clock_service_policy(service)
    require(service==reg['service'],'Recovery unit differs from registered identity')
    history=Path(reg['history_root']);streams=[];stop=threading.Event();mutex=threading.RLock()
    state=load(state_path);frozen_source=None;post_results=[];clock_handoff=False;pulse_thread=None
    def publish(**changes):
        with mutex:
            state.update(changes,heartbeat_at=time.time())
            durable_json(state_path,state)
    def guard(resources=False):
        require(time.time()<budget['deadline_epoch'],'Original task deadline exhausted')
        require(load(state_path).get('owner')==owner_token(),'Recovery owner changed')
        verify_reference(frozen_registration);verify_reference(reg['original_task_budget'])
        for record in reg['protected']+reg['artifacts']:verify_reference(record)
        for actions in reg.get('after_job_analysis',{}).values():
            for action in actions:verify_reference(action['script'])
        if frozen_source is not None:require(provenance()==frozen_source,'Native/source/runtime drift in diagnostic batch')
        for item in post_results:verify_reference(item['receipt'])
        if resources:
            try:clock_capacity()
            except ValueError:
                publish(status='WAITING_FOR_RESOURCES',reason='No free registered JVM/RAM slot',
                    active_jobs=[],automatic_retry=False)
                raise
    try:
        for path in (history/'.end_to_end.lock',history/'release/.worker.lock'):
            f=path.open('a');streams.append(f);fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        publish(status='RUNNING',stage='REPRODUCTION',owner=owner_token(),service=service,finished_at=None,error=None,
            source_commit=reg['source_commit'],registration=reference(args.registration),active_jobs=[],completed_fixture_jobs=[],service_policy=props,
            official_training='NOT_AUTHORIZED',canonical_adopted=False)
        def pulse():
            while not stop.wait(30):publish()
        pulse_thread=threading.Thread(target=pulse,daemon=True);pulse_thread.start()
        guard(resources=True)
        if not (ROOT/'kernel/build.json').exists():
            publish(stage='BUILD',build_status='RUNNING')
            kernel=build_kernel()
            durable_json(Path(reg['attempt_root'])/'native_build.json',dict(status='PASS',kernel=kernel))
        else:kernel=kernel_registration()
        source=provenance();frozen_source=source
        publish(stage='REPRODUCTION',source_identity=source,build_status='PASS')
        completed=[]
        for job in reg['jobs']:
            guard(resources=True)
            out=Path(reg['attempt_root'])/job['id']
            key=dict(job=job,source=source,contract_sha256=contract)
            result_path=out/'result.json'
            if result_path.exists():
                old=load(result_path);require(old['identity']==key,'Sealed diagnostic inputs changed')
                for record in old['artifacts']:verify_reference(record)
                completed.append(old);continue
            require(not out.exists(),'Partial diagnostic needs explicit diagnosis; blind retry refused: '+str(out))
            out.mkdir(parents=True)
            begin=time.time()
            if job.get('execution')=='native_validation_suite':
                from .validation import validate_suite
                publish(stage='REGRESSION',active_jobs=[dict(id=job['id'],model='registered_native_suite',output=str(out))])
                require(job['workers']==1 and job['compile_models'] is True,'Bounded compiled native suite required')
                validate_suite(compile_models=True,workers=1)
                native=verify_native(OUTPUT/'validation.json')
                progress=load(OUTPUT/'validation_progress.json')
                require(native['source']==source and native.get('compile_checked') is True,'Native suite identity/compile proof changed')
                require(progress['registered_fixtures']>0 and progress['registered_fixtures']==progress['completed_fixtures'],
                    'Native suite fixture progress incomplete')
                measured=[];consoles=[]
                for item in native['dependencies']:
                    fixture=load(verify_reference(item))
                    measured.extend(fixture['resources']);consoles.append(fixture['console'])
                durable_json(out/'observation.json',dict(kind='current_source_native_suite_receipt',
                    validation=reference(OUTPUT/'validation.json'),energy_regression=reference(ROOT/'energy_regression.json'),
                    registered_fixtures=progress['registered_fixtures'],completed_fixtures=progress['completed_fixtures'],
                    source=source,scope='Compiled native regression only; not MODEL/scientific accuracy'))
                durable_json(out/'resources.json',dict(resources=measured,
                    scope='Registered fixture launch phases; compiler and negative-guard extras retain their original separate evidence'))
                (out/'console.log').write_text('\n'.join(consoles))
                check_result=dict(passed=True,compile_checked=True,cases=progress['completed_fixtures'],
                    scope='Current-source full native suite; no MODEL/calibration/accuracy acceptance')
            else:
                parameters=dict(job.get('parameters',{}))
                parameters['fixture_output']=['STRING',str(out/'observation.json')]
                if job['contract']=='energy_event':parameters['fixture_trace']=['STRING',str(out/'physical_trace.csv')]
                for name,filename in job.get('output_parameters',{}).items():
                    require(Path(filename).name==filename,'Diagnostic output must be a direct child')
                    parameters[name]=['STRING',str(out/filename)]
                publish(stage=job.get('stage','REPRODUCTION'),active_jobs=[dict(id=job['id'],model=job['model'],output=str(out))])
                console=run_model(job['model'],job['experiment'],job['steps'],job['marker'],
                    parameters=parameters,seed=job['seed'],resource_output=out/'resources.json')
                (out/'console.log').write_text(console)
                data=load(out/'observation.json')
                check_result=recovery_fixture_contract(job['contract'],data)
            artifacts=[reference(out/name) for name in ('observation.json','resources.json','console.log')]
            if job['contract']=='energy_event':artifacts.append(reference(out/'physical_trace.csv'))
            artifacts.extend(reference(out/name) for name in job.get('extra_artifacts',[]))
            result=dict(identity=key,status='DIAGNOSTIC_PASS' if check_result['passed'] else 'REPRODUCED_FAIL',
                native_execution='PASS',contract=check_result,started_at=begin,finished_at=time.time(),
                artifacts=artifacts,scientific_acceptance=False)
            durable_json(result_path,result);completed.append(result)
            publish(completed_fixture_jobs=[dict(id=x['identity']['job']['id'],status=x['status'],
                result=reference(Path(reg['attempt_root'])/x['identity']['job']['id']/'result.json')) for x in completed],
                active_jobs=[])
            for action in reg.get('after_job_analysis',{}).get(job['id'],[]):
                guard();script=verify_reference(action['script'])
                publish(stage=action['stage'],active_jobs=[dict(kind='read_only_native_evidence_analysis',mode=action['mode'])])
                require(Path(action['mode']).name==action['mode'] and action['mode'] not in ('.','..'),'Analysis mode must be a name, not a path')
                destination=Path(reg['attempt_root'])/'analysis'/action['mode'];destination.mkdir(parents=True,exist_ok=False)
                measurement=destination/'resources.json'
                command=['/usr/bin/time','-q','-f','{"cpu_user_seconds":%U,"cpu_system_seconds":%S,"max_rss_kib":%M}',
                    '-o',str(measurement),'taskset','-c','4',sys.executable,'-B',str(script),action['mode']]
                began=time.time();process=subprocess.run(command,text=True,capture_output=True,timeout=1200)
                (destination/'console.log').write_text(process.stdout+process.stderr)
                require(process.returncode==0,'Native evidence analysis failed: '+action['mode'])
                receipt=load(action['receipt_path'])
                require(receipt['status']=='PASS' and receipt['source']==source,'Native comparison did not pass for frozen execution source')
                post_results.append(dict(mode=action['mode'],receipt=reference(action['receipt_path']),
                    resources=reference(measurement),console=reference(destination/'console.log'),started_at=began,finished_at=time.time()))
                publish(completed_evidence_analyses=post_results,active_jobs=[])
        guard()
        summary=dict(status='DIAGNOSIS_COMPLETE',source=source,registration=reference(args.registration),
            jobs=[dict(id=x['identity']['job']['id'],status=x['status'],contract=x['contract'],
                result=reference(Path(reg['attempt_root'])/x['identity']['job']['id']/'result.json')) for x in completed],
            implementation_changed=reg.get('physical_implementation_changed',False),
            diagnostic_predicates_all_passed=all(x['contract']['passed'] for x in completed),scientific_acceptance=False)
        durable_json(Path(reg['attempt_root'])/'summary.json',summary)
        publish(status='DIAGNOSIS_COMPLETE',stage='REPRODUCTION_REVIEW',native_fixture_summary=reference(Path(reg['attempt_root'])/'summary.json'),
            completed_fixture_jobs=[{k:x[k] for k in ('id','status','result')} for x in summary['jobs']],
            active_jobs=[],finished_at=time.time())
        if reg.get('clock_prepare_template'):
            require(all(x['contract']['passed'] for x in completed),'Diagnostic failure forbids scientific preparation')
            template=load(verify_reference(reg['clock_prepare_template']))
            require(template['source_commit']==reg['source_commit'] and template['source']==source
                and template['task_budget']==reg['original_task_budget'],'Scientific continuation source/budget changed')
            for key,filename in template.pop('prerequisite_paths').items():
                proof=load(filename)
                require(proof.get('status')=='PASS','Required continuation prerequisite failed: '+key)
                template[key]=reference(filename)
            template['prepared_from_native_batch']=reference(Path(reg['attempt_root'])/'summary.json')
            target=ROOT/'clock_research_registration.json'
            require(not target.exists(),'Scientific registration already exists; explicit checkpoint review required')
            durable_json(target,template);clock_handoff=True
            publish(status='NATIVE_GATES_COMPLETE',stage='CALIBRATION',clock_registration=reference(target),
                automatic_scientific_retry=False,active_jobs=[])
    except BaseException:
        publish(status='WAITING_FOR_RESOURCES' if state.get('status')=='WAITING_FOR_RESOURCES' else 'FAILED_DIAGNOSTIC',
            stage='REPRODUCTION',error=traceback.format_exc(),
            active_jobs=state.get('active_jobs',[]),automatic_retry=False,finished_at=time.time())
        raise
    finally:
        stop.set()
        if pulse_thread is not None:pulse_thread.join(timeout=5)
        for f in reversed(streams):f.close()
    if clock_handoff:
        # Same process and bounded systemd owner. Release/reacquire the legacy
        # locks once; the clock stage verifies MainPID and takes ownership.
        os.environ['RANR_CLOCK_UNIT']=service
        return clock_research_main(['prepare'])


def energy_accuracy_snapshot(completed,campaign_status,*,snapshot_root=None,run_source=None,run_commit=None):
    """Derived sealed-job inventory using the original scientific validator."""
    from .benchmarking import physical_comparison
    import csv,io
    root=Path(snapshot_root) if snapshot_root is not None else ROOT
    run_source=provenance() if run_source is None else run_source
    run_commit=load(root/'clock_research_registration.json')['source_commit'] if run_commit is None else run_commit
    rows=[];details=[]
    for method,step in clock_tasks():
        item=completed.get(method+'/'+str(step));baseline=completed.get(method+'/1')
        row=dict(method=method,step_seconds=step,role='REFERENCE' if step==1 else 'PAIRED',
            execution_status='SEALED' if item else 'NOT_RUN',paired_status='BLOCKED' if campaign_status in ('SCIENTIFIC_BLOCKED','FAILED','BUDGET_EXHAUSTED') else 'PENDING',
            source_commit=run_commit,
            mean_travel_delta_min=None,mean_wait_delta_min=None,p95_wait_delta_min=None,
            operational_delta_percent=None,reasons='',native_exit_code=None,manifest='')
        detail={**row}
        if item:
            verify_reference(item['manifest']);folder=Path(item['manifest']['path']).parent
            metrics=item['metrics'];row.update(native_exit_code=item.get('native_exit_code'),manifest=str(folder/'manifest.json'))
            intents=load(folder/'charging_intents.json');ids=sorted(x['intent_id'] for x in intents if x['measured'])
            detail.update(metrics=metrics,cohort_ids=ids,manifest=item['manifest'],F04=item['F04'])
            if step==1:row['paired_status']='REFERENCE'
            elif baseline:
                reference_metrics=baseline['metrics'];score=physical_comparison(metrics,reference_metrics)
                row['paired_status']='PASS' if score['passed'] else 'FAIL';row['reasons']='; '.join(score['reasons'])
                for metric,column in [('mean_travel_min','mean_travel_delta_min'),('mean_wait_min','mean_wait_delta_min'),('p95_wait_min','p95_wait_delta_min')]:
                    row[column]=metrics[metric]-reference_metrics[metric]
                row['operational_delta_percent']=100*(metrics['operational_objective']-reference_metrics['operational_objective'])/max(abs(reference_metrics['operational_objective']),1e-9)
                rf=Path(baseline['manifest']['path']).parent
                ref_ids={x['intent_id'] for x in load(rf/'charging_intents.json') if x['measured']}
                detail.update(validator=score,cohort_missing=sorted(ref_ids-set(ids)),cohort_added=sorted(set(ids)-ref_ids),
                    objective_components={
                        'time':0.5*(metrics['mean_completed_time_min']-reference_metrics['mean_completed_time_min'])/360,
                        'tail':0.3*(metrics['p95_wait_min']-reference_metrics['p95_wait_min'])/360,
                        'queue':0.2*(metrics['queue_pressure']-reference_metrics['queue_pressure'])})
        detail.update(row)
        if item:detail['manifest']=item['manifest']
        rows.append(row);details.append(detail)
    text=io.StringIO();writer=csv.DictWriter(text,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    durable_replace(root/'ACCURACY_RESULTS_20.csv',text.getvalue().encode())
    durable_json(root/'accuracy_current_details.json',dict(status=campaign_status,at=time.time(),source=run_source,
        completed_jobs=len(completed),registered_jobs=20,jobs=details,postprocessor=reference(Path(__file__)),original_validator=reference(SOURCE/'src/ranr/gama/benchmarking.py'),
        canonical_adopted=False,official_training='NOT_AUTHORIZED',MODEL='BLOCKED'))
    lines=['# Accuracy nhánh sửa SOC-event','',f'Campaign: {campaign_status}; {len(completed)}/20 SEALED. Reference1s không tính là paired PASS.',
        'Chấm bằng validator nguyên bản; không thay seed/methods/thresholds. Đây chưa phải MODEL hoặc quyền training.','',
        '|Method|Step(s)|State|Travel Δ(min)|Mean wait Δ(min)|P95 Δ(min)|J Δ(%)|Reasons|','|---|---|---|---|---|---|---|---|']
    def show(value):return '—' if value is None else f'{value:.9g}'
    for row in rows:
        lines.append('|'+row['method']+'|'+str(row['step_seconds'])+'|'+row['paired_status']+'|'+
            '|'.join(show(row[k]) for k in ('mean_travel_delta_min','mean_wait_delta_min','p95_wait_delta_min','operational_delta_percent'))+'|'+row['reasons']+'|')
    lines+=['','[Metrics, fitness, cohort IDs và decomposition](accuracy_current_details.json).',
        'Các thay đổi cohort và component là quan sát; không tự kết luận upstream root cause. Historical20 jobs và FAIL trước sửa giữ nguyên.']
    durable_replace(root/'ACCURACY_DIAGNOSIS_VI.md',('\n'.join(lines)+'\n').encode())

    if len(completed)==20:
        analysis_log=root/'controller'/('final_analysis.log' if snapshot_root is None else 'final_analysis_repaired.log')
        reg=load(root/'clock_research_registration.json')
        script=verify_reference(reg['accuracy_analysis_script'])
        result=subprocess.run(['taskset','-c','4',sys.executable,'-B',str(script)],text=True,capture_output=True,timeout=600)
        durable_replace(analysis_log,(result.stdout+result.stderr).encode())
        require(result.returncode==0,'Independent final accuracy analysis failed; native jobs remain sealed')
        durable_json(root/'INDEPENDENT_ACCURACY_REVIEW.json',dict(status='PASS',source=run_source,
            native_jobs=20,analysis_script=reference(script),log=reference(analysis_log),
            divergence=reference(root/'CURRENT_FIRST_DIVERGENCE.json'),
            figure_provenance=reference(root/'figures/ACCURACY_FIGURE_PROVENANCE.json'),
            scope='Independent raw sample/unchanged-validator replay; PASS here does not assert scientific accuracy PASS'))


# Draft additions to the existing official controller; not a standalone runner.
def sealed_accuracy_checkpoint(campaign, registration, checkpoint):
    """Validate native evidence from its immutable original source; no launches."""
    from .headless import checked_result
    campaign=Path(campaign).resolve()
    completed=checkpoint.get('completed_jobs',{})
    require(set(completed)=={m+'/'+str(dt) for m,dt in clock_tasks()},'Exactly20 sealed jobs required for postprocessing recovery')
    require(registration['registered_jobs']==[list(x) for x in clock_tasks()],'Registered accuracy grid changed')
    verify_reference(registration['certificate']);verify_reference(registration['task_budget'])
    checked={}
    for method,step in clock_tasks():
        key=method+'/'+str(step);item=completed[key]
        expected=campaign/('benchmark/physical_reference' if step==1 else 'benchmark/physical_steps/'+str(step))/method
        require(Path(item['manifest']['path']).resolve()==(expected/'manifest.json').resolve(),'Foreign accuracy artifact path')
        verify_reference(item['manifest']);verify_reference(item['F04'])
        config=dict(registration['config'],method=method,step_seconds=step)
        metrics=checked_result(expected,{'source':registration['source'],'config':config},validate_raw=True)
        require(metrics==item['metrics'],'Checkpoint metric differs from sealed native metric')
        manifest=load(expected/'manifest.json')
        require(manifest['parameters']['parameters']==[0.]*(4 if method=='Fixed-Weights' else 20),'Accuracy parameters changed')
        for record in manifest['python_execution'].values():verify_reference(record)
        checked[key]=dict(item,metrics=metrics)
    return checked


def finalize_accuracy_technical(registration_path):
    """Resume final reporting after the schema defect, then optional diagnostics.

    Original source, registration, calibration, validators and native jobs stay
    immutable. This operation has no native launcher or scientific retry path.
    """
    import threading
    reg=load(registration_path);frozen=reference(registration_path)
    require(reg['kind']=='sealed_accuracy_postprocessing_recovery','Wrong postprocessing registration')
    require(reg['source_commit']==subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip(),'Postprocessor checkout changed')
    require(not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip(),'Postprocessor checkout dirty')
    budget=load(verify_reference(reg['original_task_budget']))
    require(time.time()<budget['deadline_epoch'],'Original72h budget exhausted; no reset')
    service=os.environ.get('RANR_RECOVERY_UNIT','');require(service==reg['service'],'Wrong reporting recovery service')
    props=clock_service_policy(service)
    campaign=Path(reg['campaign_root']).resolve();native_source=Path(reg['native_source_checkout']).resolve()
    require(subprocess.check_output(['git','-C',str(native_source),'rev-parse','HEAD'],text=True).strip()==reg['native_source_commit'],'Native campaign checkout changed')
    require(not subprocess.check_output(['git','-C',str(native_source),'status','--porcelain'],text=True).strip(),'Native campaign checkout dirty')
    for record in reg['protected']:verify_reference(record)
    native_reg=load(verify_reference(reg['native_registration']))
    original_clock=load(verify_reference(reg['clock_registration']))
    prior=load(verify_reference(reg['checkpoint']))
    require(prior['status']=='FAILED' and 'Independent final accuracy analysis failed' in prior.get('error',''),'Only diagnosed reporting failure may resume here')
    require(prior['source_commit']==reg['native_source_commit'] and prior['task_deadline']==budget['deadline_epoch'],'Native source/budget lineage changed')
    require(not still_alive(prior.get('owner')) and unit_properties(prior['service'],missing=True)['MainPID']=='0','Original controller still owns execution')
    require(digest(campaign/'clock_state.json')==reg['checkpoint']['sha256'],'Campaign state changed since technical review')
    require(reg['original_task_budget']==original_clock['task_budget']==native_reg['task_budget'],'Postprocessing budget lineage changed')
    require(reference(native_source/'src/ranr/gama/benchmarking.py')['sha256']==reference(SOURCE/'src/ranr/gama/benchmarking.py')['sha256'],'Scientific validator changed')
    require(reference(native_source/'src/ranr/gama/contracts.py')['sha256']==reference(SOURCE/'src/ranr/gama/contracts.py')['sha256'],'Raw fitness validator changed')
    streams=[];stop=threading.Event();mutex=threading.Lock();pulse_thread=None;published=False
    state=dict(prior)
    processor=dict(source=str(SOURCE),source_commit=reg['source_commit'],module=reference(Path(__file__)),
                   registration=frozen,simulations_launched=0,native_source_commit=reg['native_source_commit'])
    def publish(**kw):
        nonlocal published
        with mutex:
            state.update(kw,heartbeat_at=time.time(),service=service,pid=os.getpid(),owner=owner_token(),postprocessing=processor)
            for path in (campaign/'clock_state.json',campaign/'state.json',Path(original_clock['task_root'])/'state.json'):
                durable_json(path,state)
            master=load(campaign/'MASTER_STATE.json')
            master.update(state,stage='SCIENTIFIC_BLOCKED' if state['status']=='SCIENTIFIC_BLOCKED' else ('READINESS' if state['status']=='RESEARCH_ACCURACY_PASS' else 'ACCURACY_REVIEW'),
                          scientific_accuracy=state.get('physical_accuracy','PENDING'),official_training='NOT_AUTHORIZED',training_ready=False)
            durable_json(campaign/'MASTER_STATE.json',master);published=True
    try:
        for name in ('.end_to_end.lock','release/.worker.lock'):
            f=(Path(original_clock['history_root'])/name).open('a');streams.append(f);fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        completed=sealed_accuracy_checkpoint(campaign,native_reg,prior)
        publish(status='RUNNING',gate='postprocessing_recovery',active_jobs=[],error=None,finished_at=None)
        def pulse():
            while not stop.wait(30):publish()
        pulse_thread=threading.Thread(target=pulse,daemon=True);pulse_thread.start()
        from .benchmarking import physical_comparison,THRESHOLDS,FITNESS_TOLERANCES
        physical={}
        for step in (5,10,30,60):
            details={}
            for method in METHODS:
                candidate=completed[method+'/'+str(step)];baseline=completed[method+'/1']
                details[method]={**physical_comparison(candidate['metrics'],baseline['metrics']),
                    'metrics':candidate['metrics'],'candidate':candidate['manifest'],'reference':baseline['manifest']}
            physical[str(step)]=dict(passed=all(x['passed'] for x in details.values()),methods=details)
        require(physical==load(campaign/'benchmark/physical_steps.json'),'Recovered comparisons differ from original controller output')
        passed=physical['60']['passed'];status='RESEARCH_ACCURACY_PASS' if passed else 'SCIENTIFIC_BLOCKED'
        energy_accuracy_snapshot(completed,status,snapshot_root=campaign,run_source=native_reg['source'],run_commit=reg['native_source_commit'])
        for record in reg['protected']:verify_reference(record)
        verify_reference(frozen);require(time.time()<budget['deadline_epoch'],'Original task deadline exhausted')
        result=dict(kind='experimental_clock_physical_accuracy',status='PASS' if passed else 'FAIL',passed=passed,
            source=native_reg['source'],registered_jobs=20,completed_jobs=20,thresholds=THRESHOLDS,fitness_tolerances=FITNESS_TOLERANCES,
            locked_config=native_reg['config'],steps=physical,canonical_adopted=False,official_training='BLOCKED',postprocessing=processor,
            scope='Original sealed research campaign target60; no MODEL/training acceptance',
            dependencies=[native_reg['certificate'],reference(campaign/'benchmark/physical_steps.json'),*[x['manifest'] for x in completed.values()]])
        durable_json(campaign/'physical_accuracy_status.json',result)
        durable_json(campaign/'POSTPROCESSING_REPAIR.json',dict(status='PASS',root_cause='detail.update(row) overwrote typed manifest reference with CSV path',
            native_jobs_reexecuted=0,source_inputs_unchanged=True,processor=processor,
            independent_review=reference(campaign/'INDEPENDENT_ACCURACY_REVIEW.json'),scientific_accuracy=result['status']))
        publish(status=status,gate='physical_accuracy_complete',physical_accuracy=result['status'],completed_jobs=completed,active_jobs=[],finished_at=time.time(),error=None)
    except BaseException:
        if published:publish(status='FAILED',gate='postprocessing_recovery',error=traceback.format_exc(),finished_at=time.time())
        raise
    finally:
        stop.set()
        if pulse_thread is not None:pulse_thread.join(timeout=5)
        for f in reversed(streams):f.close()
    if reg.get('next_fixture_registration'):
        # Same bounded service and process; release/reacquire the shared locks.
        # These are independent diagnostic fixtures, never a scientific retry.
        next_path=verify_reference(reg['next_fixture_registration'])
        return scientific_recovery_main(['fixtures','--registration',str(next_path)])

