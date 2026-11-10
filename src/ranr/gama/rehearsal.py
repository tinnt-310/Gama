"""Isolated engineering rehearsal; never a scientific smoke or training gate.

Uses the unchanged production native result/F04 boundary and CMA implementation.
The deliberately small fixture and optimizer budget are engineering inputs only.
"""
from dataclasses import asdict, replace
from pathlib import Path
import argparse
import fcntl
import hashlib
import json
import os
import pickle
import shutil
import signal
import subprocess
import sys
import time
import numpy as np
import cma
from ranr.paths import ROOT, digest, write_json
from .headless import RunConfig, METHODS, provenance, run, checked_result
from .training import _save, generation_fitness
from .training_time import TrainingClock, elapsed_guard, owner_token, still_alive
from .monitoring import check_training_cancelled
from .evidence import reference, verify_reference

FOLDER = ROOT.parent / 'engineering_rehearsal'
LIMIT = 3600.0


def fingerprint(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()


def population_fingerprint(values):
    """Hash numeric population content, independent of pickle alias layout."""
    array=np.ascontiguousarray(values,dtype='<f8')
    if array.ndim!=2 or not np.isfinite(array).all():
        raise ValueError('Finite two-dimensional population required')
    return hashlib.sha256(json.dumps(list(array.shape)).encode()+array.tobytes()).hexdigest()


def status(phase, **fields):
    write_json(FOLDER / 'state.json', dict(kind='isolated_engineering_rehearsal',
        phase=phase, owner=owner_token(), updated_at=time.time(),
        scientific_acceptance=False, official_training=False, **fields))


def inputs():
    # A small integration fixture, not a production performance experiment.
    return RunConfig(development=True, background_cars=0, private_evs=2,
        electric_taxis=2, initial_hour=6., warmup_minutes=0,
        measure_minutes=180, deadline_minutes=360, samples=1,
        step_seconds=60, rush_enabled=False, trace=True, timeout_seconds=300)


def registration():
    return dict(kind='isolated_engineering_rehearsal', source=provenance(),
        config=asdict(inputs()), methods=list(METHODS), population=4, generations=1,
        optimizer_seed=49011, candidate_design=[['burst', 49033]],
        validation_design=[['burst', 49042]], allowance_seconds=LIMIT,
        native_result_boundary=reference(ROOT/'src/ranr/gama/headless.py'),
        F04=reference(ROOT/'src/ranr/gama/contracts.py'),
        official_training=False, official_budget_debit=False,
        scientific_acceptance=False, checkpoint_export_allowed=False)


def restore(state):
    for slot in state['slots']:
        # Restore the same registered global sampler, as production train().
        slot['optimizer'].opts['randn'] = np.random.randn
        slot['optimizer'].sm.randn = np.random.randn


def worker(resume):
    reg = json.loads((FOLDER/'registration.json').read_text())
    if reg != registration():
        raise ValueError('Rehearsal source/config identity changed')
    path = FOLDER/'checkpoint.pkl'
    with (FOLDER/'.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        if path.exists():
            if not resume:
                raise ValueError('Existing rehearsal checkpoint requires resume')
            state = pickle.loads(path.read_bytes())
            if state['registration'] != reg:
                raise ValueError('Incompatible rehearsal checkpoint')
            restore(state)
        else:
            if resume:
                raise ValueError('Missing rehearsal checkpoint')
            slots = []
            for method in METHODS:
                opt = cma.CMAEvolutionStrategy(np.zeros(4 if method=='Fixed-Weights' else 20), 1.,
                    dict(seed=reg['optimizer_seed'], popsize=4, verbose=-9, CMA_elitist=False))
                slots.append(dict(method=method, optimizer=opt, rng=np.random.get_state(),
                    pending=None, results=[], generation=0, evaluations=0, history=[], done=False))
            state = dict(registration=reg, slots=slots, active_seconds=0., status='running')
            _save(path, state)
        clock = TrainingClock(FOLDER, reg, state['active_seconds'], LIMIT)
        with elapsed_guard(clock):
            def save(label='running'):
                state.update(status=label, active_seconds=clock.consumed())
                _save(path, state)
            def evaluate(slot, theta, target, seed):
                check_training_cancelled()
                if clock.consumed() >= LIMIT:
                    raise TimeoutError('Bounded engineering allowance exhausted')
                row = run(replace(inputs(), method=slot['method'], case='burst', seed=seed),
                    list(theta), target, resume=target.exists(),
                    wall_limit=min(300., LIMIT-clock.consumed()))
                if row['measurement_intent_count']<=0 or row['delivered_kwh']<=0:
                    raise ValueError('Rehearsal fixture must exercise real charging, not empty fitness')
                # Native run already validates raw physical output before return.
                # Verify the sealed result again before aggregation/tell.
                checked_result(target, {'source':reg['source']}, validate_raw=True)
                proof = json.loads((target/'fitness_validation.json').read_text())
                if not (proof['passed'] and proof['before_fitness']):
                    raise ValueError('F04 did not accept this native evaluation')
                return row
            try:
                save()
                for slot in state['slots']:
                    if slot['done']:
                        continue
                    if slot['pending'] is None and slot['generation']==0:
                        np.random.set_state(slot['rng'])
                        slot['pending'] = slot['optimizer'].ask()
                        slot['rng'] = np.random.get_state()
                        save()  # Pending population and RNG precede native evaluation.
                    if slot['generation']==0:
                        for i, theta in enumerate(slot['pending']):
                            if i < len(slot['results']):
                                target = FOLDER/'native'/slot['method']/'candidates'/str(i)
                                checked_result(target, {'source':reg['source']}, validate_raw=True)
                                continue
                            status('candidate_native', method=slot['method'], candidate=i,
                                   completed_native=sum(len(s['results'])+len(s['history']) for s in state['slots']))
                            target = FOLDER/'native'/slot['method']/'candidates'/str(i)
                            row = evaluate(slot, theta, target, 49033)
                            slot['results'].append(row)
                            save()
                            # A bounded observation window for the SIGTERM rehearsal.
                            # It is outside physics and only before the first tell.
                            if slot is state['slots'][0] and i==0 and not resume:
                                time.sleep(3)
                                check_training_cancelled()
                        vectors, ranks = generation_fitness([[r] for r in slot['results']], [('burst',49033)])
                        winner = min(range(4), key=lambda i:tuple(vectors[i]))
                        slot['selected'] = list(slot['pending'][winner])
                        slot['vectors'] = vectors
                        slot['pending_identity'] = population_fingerprint(slot['pending'])
                        np.random.set_state(slot['rng'])
                        slot['optimizer'].tell(slot['pending'], ranks)
                        slot['rng'] = np.random.get_state()
                        slot.update(pending=None, generation=1, evaluations=4)
                        save()
                    target = FOLDER/'native'/slot['method']/'validation'
                    status('validation_native', method=slot['method'])
                    row = evaluate(slot, slot['selected'], target, 49042)
                    slot['history'] = [dict(parameters=slot['selected'], fitness=row['fitness_vector'],
                                           manifest=reference(target/'manifest.json'))]
                    slot['done'] = True
                    save()
                save('complete')
                status('worker_complete', status='ENGINEERING REHEARSAL PASS')
            except BaseException as error:
                save('interrupted' if isinstance(error,InterruptedError) else 'failed')
                status(state['status'], error=str(error))
                raise


def execute():
    FOLDER.mkdir(exist_ok=True)
    # The rehearsal may not overlap the official controller or legacy workers.
    locks = []
    for path in (ROOT.parent.parent/'.end_to_end.lock', ROOT.parent.parent/'release/.worker.lock'):
        stream = path.open('a')
        fcntl.flock(stream, fcntl.LOCK_EX|fcntl.LOCK_NB)
        locks.append(stream)
    reg = registration()
    setting = FOLDER/'registration.json'
    if setting.exists():
        raise ValueError('Rehearsal already registered; inspect existing evidence instead of repeating')
    write_json(setting, reg)
    path = FOLDER/'checkpoint.pkl'
    command = [sys.executable, '-B', '-m', 'ranr.gama.rehearsal', 'worker']
    def spawn(resume):
        log = (FOLDER/('resume.log' if resume else 'initial.log')).open('xb')
        child = subprocess.Popen(command+(['--resume'] if resume else []), cwd=ROOT,
            env=os.environ.copy(), stdout=log, stderr=subprocess.STDOUT)
        write_json(FOLDER/'owned_worker.json', owner_token(child.pid))
        return child, log
    child, log = spawn(False)
    try:
        start = time.monotonic()
        while True:
            if child.poll() is not None:
                raise RuntimeError('Worker exited before controlled interruption; inspect initial.log')
            if path.exists():
                before = pickle.loads(path.read_bytes())
                if before['slots'][0]['results']:
                    break
            if time.monotonic()-start > 600:
                raise TimeoutError('No real native candidate completed within 600s')
            time.sleep(.25)
        slot = before['slots'][0]
        assert slot['generation']==0 and slot['evaluations']==0 and slot['pending'] is not None
        sealed = reference(FOLDER/'native'/METHODS[0]/'candidates/0/manifest.json')
        pending, rng = fingerprint(slot['pending']), fingerprint(slot['rng'])
        with (FOLDER/'.lock').open() as test:
            try:
                fcntl.flock(test,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                raise ValueError('Worker does not exclusively own checkpoint')
        child.send_signal(signal.SIGTERM)
        child.wait(timeout=45)
        stopped = pickle.loads(path.read_bytes())
        assert stopped['status']=='interrupted'
        assert fingerprint(stopped['slots'][0]['pending'])==pending
        assert fingerprint(stopped['slots'][0]['rng'])==rng
        assert stopped['slots'][0]['generation']==0 and stopped['slots'][0]['evaluations']==0
        assert not json.loads((FOLDER/'training_time.json').read_text())['active']
        shutil.copy2(path,FOLDER/'interrupted_checkpoint.pkl')
        write_json(FOLDER/'interruption.json',dict(pending=pending,rng=rng,completed_manifest=sealed,
            active_seconds=stopped['active_seconds'],controlled_signal='SIGTERM',passed=True))
    finally:
        log.close()
        if child.poll() is None:
            child.send_signal(signal.SIGTERM)
            child.wait(timeout=45)
    child, log = spawn(True)
    try:
        while child.poll() is None:
            heartbeat = json.loads((FOLDER/'state.json').read_text())
            write_json(FOLDER/'service_heartbeat.json',dict(updated_at=time.time(),
                service_owner=owner_token(),worker_owner=owner_token(child.pid),progress=heartbeat))
            time.sleep(2)
        if child.returncode:
            raise RuntimeError('Resumed native rehearsal failed; inspect resume.log')
    finally:
        log.close()
        if child.poll() is None:
            child.send_signal(signal.SIGTERM)
            child.wait(timeout=45)
    final = pickle.loads(path.read_bytes())
    verify_reference(sealed)
    assert final['status']=='complete' and final['active_seconds']>=stopped['active_seconds']
    assert not json.loads((FOLDER/'training_time.json').read_text())['active']
    # Compare resumed ask/tell and next ask against an independent deterministic
    # CMA calculation. These inputs are actual native fitness vectors, not mocks.
    rng_checks=[]
    for slot in final['slots']:
        assert slot['done'] and slot['generation']==1 and slot['evaluations']==4
        assert slot['optimizer'].countiter==1 and len(slot['history'])==1
        original=cma.CMAEvolutionStrategy(np.zeros(4 if slot['method']=='Fixed-Weights' else 20),1.,
            dict(seed=49011,popsize=4,verbose=-9,CMA_elitist=False))
        population=original.ask()
        assert population_fingerprint(population)==slot['pending_identity']
        from .contracts import rank_fitness_vectors
        original.tell(population,rank_fitness_vectors(slot['vectors']))
        expected_rng=np.random.get_state()
        expected=original.ask()
        restored=pickle.loads(pickle.dumps(slot['optimizer']))
        restored.opts['randn']=np.random.randn;restored.sm.randn=np.random.randn
        np.random.set_state(slot['rng']);actual=restored.ask()
        assert np.array_equal(np.array(expected),np.array(actual))
        rng_checks.append(dict(method=slot['method'],next_population_bytes_equal=True,
            optimizer_mean_changed=not np.array_equal(slot['optimizer'].mean,np.zeros(len(slot['optimizer'].mean)))))
    manifests=sorted((FOLDER/'native').glob('*/*/*/manifest.json'))+sorted((FOLDER/'native').glob('*/validation/manifest.json'))
    assert len(manifests)==20 and len(set(manifests))==20
    for p in manifests:
        checked_result(p.parent, {'source':reg['source']}, validate_raw=True)
    result=dict(kind='isolated_engineering_rehearsal',status='ENGINEERING REHEARSAL PASS',
        passed=True,source=provenance(),native_evaluations=20,methods=list(METHODS),
        candidate_evaluations=16,fixed_validation_evaluations=4,CMA_generations_each_method=1,
        F04_before_fitness=True,pending_rng_preserved=True,completed_results_reused=True,
        resumed_next_population_checks=rng_checks,active_seconds=final['active_seconds'],
        checkpoint=reference(path),interruption=reference(FOLDER/'interruption.json'),
        scientific_acceptance=False,official_training=False,official_budget_debit=False,
        dependencies=[reference(setting),*[reference(p) for p in manifests],
            *[reference(p.parent/'fitness_validation.json') for p in manifests]])
    write_json(FOLDER/'acceptance.json',result)
    status('complete',status=result['status'],native_evaluations=20)
    print(json.dumps({k:v for k,v in result.items() if k not in ['source','dependencies']}),flush=True)


def verify_execution(execution):
    """Review completed native work after the pickle-layout verifier defect.

    Frozen execution source remains immutable. Compare real numeric candidates,
    actual native fitness, optimizer state and the next population independently.
    No simulation, optimizer evaluation or scientific acceptance is transferred.
    """
    import ast
    execution=Path(execution).resolve()
    folder=execution/'engineering_rehearsal'
    reg=json.loads((folder/'registration.json').read_text())
    old=execution/'source'
    # Only the rehearsal verifier differs; every native/scientific dependency
    # used by the result boundary must remain exactly the frozen implementation.
    for directory in ('models','configs','scripts/java','src/ranr'):
        left={str(p.relative_to(old)):p for p in (old/directory).rglob('*')
              if p.is_file() and '__pycache__' not in p.parts}
        right={str(p.relative_to(ROOT)):p for p in (ROOT/directory).rglob('*')
               if p.is_file() and '__pycache__' not in p.parts}
        assert left.keys()==right.keys()
        for relative,path in left.items():
            if relative!='src/ranr/gama/rehearsal.py':
                assert digest(path)==digest(right[relative]),relative
    def function(source,name):
        return ast.dump(next(x for x in ast.parse(source).body
                            if isinstance(x,ast.FunctionDef) and x.name==name),include_attributes=False)
    before=(old/'src/ranr/gama/rehearsal.py').read_text()
    after=Path(__file__).read_text().replace('population_fingerprint','fingerprint')
    for name in ('worker','inputs','registration','restore'):
        assert function(before,name)==function(after,name),name
    env={**os.environ,'RANR_WORKSPACE':str(old),'PYTHONPATH':str(old/'src')}
    code=('import json;from pathlib import Path;from ranr.gama.headless import provenance;'
          'r=json.loads(Path('+repr(str(folder/'registration.json'))+').read_text());'
          'assert r["source"]==provenance();print("FROZEN_REHEARSAL_SOURCE_VERIFIED")')
    p=subprocess.run([sys.executable,'-B','-c',code],env=env,capture_output=True,text=True,check=True)
    assert 'FROZEN_REHEARSAL_SOURCE_VERIFIED' in p.stdout
    final=pickle.loads((folder/'checkpoint.pkl').read_bytes())
    interrupted=pickle.loads((folder/'interrupted_checkpoint.pkl').read_bytes())
    interruption=json.loads((folder/'interruption.json').read_text())
    assert final['registration']==reg and final['status']=='complete'
    assert 0<interrupted['active_seconds']<=final['active_seconds']<=LIMIT
    journal=json.loads((folder/'training_time.json').read_text())
    assert not journal['active'] and journal['consumed_seconds']>=final['active_seconds']
    verify_reference(interruption['completed_manifest'])
    assert fingerprint(interrupted['slots'][0]['pending'])==interruption['pending']
    assert fingerprint(interrupted['slots'][0]['rng'])==interruption['rng']
    assert interrupted['slots'][0]['generation']==0 and interrupted['slots'][0]['evaluations']==0
    rows=[];dependencies=[]
    for slot in final['slots']:
        assert slot['generation']==1 and slot['evaluations']==4 and slot['optimizer'].countiter==1
        assert slot['pending'] is None and slot['done'] and len(slot['history'])==1
        population=[];metrics=[]
        for i in range(4):
            target=folder/'native'/slot['method']/'candidates'/str(i)
            manifest=json.loads((target/'manifest.json').read_text())
            theta=json.loads((target/'candidate.json').read_text())['parameters']
            population.append(theta)
            row=checked_result(target,{'source':reg['source'],'parameters':manifest['parameters']},validate_raw=True)
            assert row['measurement_intent_count']>0 and row['delivered_kwh']>0
            metrics.append(row)
            dependencies.extend([reference(target/'manifest.json'),reference(target/'fitness_validation.json')])
        vectors,ranks=generation_fitness([[row] for row in metrics],[('burst',49033)])
        assert vectors==slot['vectors']
        original=cma.CMAEvolutionStrategy(np.zeros(4 if slot['method']=='Fixed-Weights' else 20),1.,
            dict(seed=49011,popsize=4,verbose=-9,CMA_elitist=False))
        initial=original.ask()
        assert np.array_equal(np.array(initial),np.array(population))
        if slot['method']==METHODS[0]:
            assert np.array_equal(np.array(population),np.array(interrupted['slots'][0]['pending']))
        original.tell(initial,ranks)
        assert np.array_equal(original.mean,slot['optimizer'].mean)
        expected=original.ask()
        restored=pickle.loads(pickle.dumps(slot['optimizer']))
        restored.opts['randn']=np.random.randn;restored.sm.randn=np.random.randn
        np.random.set_state(slot['rng']);actual=restored.ask()
        assert np.array_equal(np.array(expected),np.array(actual))
        target=folder/'native'/slot['method']/'validation'
        row=checked_result(target,{'source':reg['source']},validate_raw=True)
        assert row['measurement_intent_count']>0 and row['delivered_kwh']>0
        assert row['fitness_vector']==slot['history'][0]['fitness']
        dependencies.extend([reference(target/'manifest.json'),reference(target/'fitness_validation.json')])
        rows.append(dict(method=slot['method'],candidate_evaluations=4,fixed_validation=1,
            optimizer_iterations=1,numeric_population_identity=True,next_population_exactly_equal=True,
            optimizer_mean_changed=not np.array_equal(slot['optimizer'].mean,np.zeros(len(slot['optimizer'].mean))),
            candidate_objectives=[v['operational_objective'] for v in metrics],
            validation_fitness=row['fitness_vector']))
    assert len(rows)==4 and len(dependencies)==40
    # Numeric identity ignores only object/storage layout. Any changed value or
    # candidate order remains a rejection; no statistical tolerance is relaxed.
    first=np.array(interrupted['slots'][0]['pending'])
    copied=pickle.loads(pickle.dumps(first))
    assert population_fingerprint(first)==population_fingerprint(copied)
    changed=first.copy();changed[0,0]=np.nextafter(changed[0,0],np.inf)
    assert population_fingerprint(first)!=population_fingerprint(changed)
    assert population_fingerprint(first)!=population_fingerprint(first[::-1])
    result=dict(kind='scoped_engineering_rehearsal_verifier_repair',
        status='ENGINEERING REHEARSAL PASS',passed=True,execution_source=reg['source'],
        execution_commit=subprocess.check_output(['git','-C',str(old),'rev-parse','HEAD'],text=True).strip(),
        reviewer=reference(Path(__file__)),rows=rows,native_evaluations=20,
        active_seconds=final['active_seconds'],F04_before_fitness=True,
        pending_rng_preserved=True,completed_results_reused=True,
        original_verifier_failure='Pickle object/storage alias layout differed; numeric population was identical',
        fix='Content hash of finite float64 population with shape; exact array equality independently verified',
        scientific_acceptance=False,official_training=False,official_budget_debit=False,
        dependencies=[reference(folder/'registration.json'),reference(folder/'checkpoint.pkl'),
            reference(folder/'interrupted_checkpoint.pkl'),reference(folder/'interruption.json'),
            reference(folder/'training_time.json'),reference(old/'src/ranr/gama/rehearsal.py'),*dependencies])
    write_json(folder/'acceptance.json',result)
    print(json.dumps({k:v for k,v in result.items() if k not in ('execution_source','dependencies')},indent=2))
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('operation',choices=['execute','worker','verify-execution'])
    p.add_argument('--resume',action='store_true')
    p.add_argument('--execution',type=Path)
    args=p.parse_args()
    if args.operation=='verify-execution':
        assert args.execution is not None
        verify_execution(args.execution)
    elif args.operation=='worker':
        worker(args.resume)
    else:
        try:
            execute()
        except BaseException as error:
            FOLDER.mkdir(exist_ok=True)
            status('failed',status='ENGINEERING REHEARSAL FAIL',error=str(error))
            raise
