"""One durable canonical native-GAMA pipeline, from verification to training."""
from contextlib import contextmanager,ExitStack
from dataclasses import asdict
from pathlib import Path
import argparse,fcntl,hashlib,json,os,signal,subprocess,sys,time,traceback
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
