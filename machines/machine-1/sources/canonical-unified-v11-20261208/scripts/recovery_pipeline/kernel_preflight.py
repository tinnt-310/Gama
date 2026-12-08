
if __name__ == '__main__':
    raise SystemExit('Historical recovery entry retired in this checkout. Use scripts/ranr_checked.py pipeline.')

"""Fail-stop native recovery preflight, then one registered continuation owner.

No Collect, optimizer or held-out command is issued here. The continuation keeps
the canonical model/smoke/readiness/72h training dependencies after preflight.
"""
import csv
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import traceback

SOURCE=Path(__file__).resolve().parents[2]
ROOT=SOURCE.parent
BASE=ROOT.parent
HERE=Path(__file__).resolve().parent
PYTHON='/home/tinnt/Gama_Workspace/Nha Trang CSs planning/.venv/bin/python'
os.environ.update(RANR_WORKSPACE=str(SOURCE),PYTHONPATH=str(SOURCE/'src'),
    RANR_JAVA_HEAP_MIB='2048',PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',
    TMPDIR=str(ROOT/'tmp'))
sys.path.insert(0,str(SOURCE/'src'))
from ranr.paths import write_json,digest
from ranr.gama.headless import provenance
from ranr.gama.evidence import reference,verify_reference,verify_native
from ranr.gama.native_kernel import registration as kernel_registration
from ranr.gama.kernel_transition import KIND,SCOPE,source_scope,verify_certificate,verify_timeout_boundary,require
from ranr.gama.training_time import owner_token,still_alive


def load(path):return json.loads(Path(path).read_text())


def status(stage,**fields):
    record=dict(stage=stage,status='running',updated_at=time.time(),owner=owner_token(),
                official_training='BLOCKED',physical_reference='NOT_RESTARTED',**fields)
    write_json(ROOT/'preflight_state.json',record)
    render(record)
    print(json.dumps(record),flush=True)


def render(record):
    stage=record['stage']
    lines=['# Physical timeout recovery — native preflight', '',
           'Source/runtime mới đang kiểm chứng; không cấp MODEL hoặc training PASS từ preflight.', '',
           f"Stage: `{stage}`; status `{record['status']}`; updated epoch `{record['updated_at']}`; owner PID{record['owner']['pid']}.",
           'DATA v5 và MC32768 giữ nguyên. Accuracy tổng thể PENDING sau execution timeout.',
           'Official training BLOCKED; consumed0/72h; không có optimizer checkpoint.', '',
           '[State](physical_fifo_recovery_20261102/preflight_state.json), '
           '[log](physical_fifo_recovery_20261102/preflight_worker.log).']
    if record.get('reason'):lines.extend(['',record['reason']])
    (BASE/'PHYSICAL_RECOVERY_STATUS_VI.md').write_text('\n'.join(lines)+'\n')


def check():
    reg=load(ROOT/'preflight_registration.json')
    require(provenance()==reg['source'],'Preflight execution source/runtime drift')
    for ref in reg['dependencies']:verify_reference(ref)
    verify_timeout_boundary(load(ROOT/'recovery_authorization.json'))
    require(not (BASE/'official_training/optimizer/checkpoint.pkl').exists(),'Unexpected official optimizer')
    return reg


def bounded(command,log,timeout=300,env=None):
    log.parent.mkdir(parents=True,exist_ok=True)
    started=time.monotonic()
    with log.open('x') as stream:
        child=subprocess.Popen(command,cwd=SOURCE,env=env or os.environ.copy(),stdout=stream,
                               stderr=subprocess.STDOUT,start_new_session=True)
        write_json(ROOT/'preflight_active.json',dict(owner=owner_token(child.pid),command=command,
                   timeout_seconds=timeout,started_at=time.time()))
        try:
            while child.poll() is None:
                check()
                write_json(ROOT/'preflight_heartbeat.json',dict(updated_at=time.time(),owner=owner_token(),
                    child=owner_token(child.pid),child_log=str(log),elapsed_seconds=time.monotonic()-started,
                    wall_limit_seconds=timeout,scientific_progress_fraction=None))
                if time.monotonic()-started>=timeout:
                    raise TimeoutError('Bounded native preflight limit reached: '+str(log))
                time.sleep(2)
        finally:
            if child.poll() is None:
                os.killpg(child.pid,signal.SIGTERM)
                try:child.wait(timeout=15)
                except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);child.wait()
    require(child.returncode==0,'Native/engineering preflight failed: '+str(log))


def native(record,name):
    folder=ROOT/'preflight'/name;folder.mkdir(parents=True,exist_ok=False)
    record={**record,'resources':str(folder/'resources.json')}
    write_json(folder/'request.json',record)
    bounded([PYTHON,'-B',str(Path(__file__)),'job',str(folder/'request.json')],folder/'launch.log')
    return folder/'resources.json'


def job(path):
    check();record=load(path)
    from ranr.gama.validation import run_model
    console=run_model(record['model'],record['experiment'],record['steps'],record['marker'],
        record.get('parameters'),seed=record.get('seed',42),resource_output=record['resources'])
    result=load(record['resources']);result.update(source=provenance(),console=console)
    write_json(Path(record['resources']),result);check()


def engineering():
    refs=[];total=0
    for suite,expected in [('regression',141),('test_optimizer',15),('test_statistics',19),
                           ('test_integration',15),('test_mc_supervisor',6),('test_physical_timeout',9)]:
        path=ROOT/'engineering_tests/results'/(suite+'.json');proof=load(path)
        require(proof['source']==provenance() and proof['all_unexpected_checks_pass'] is True
                and proof['tests']==expected and proof['native_gama_invoked'] is False,
                'Current-source engineering suite missing/stale: '+suite)
        total+=expected;refs.append(reference(path))
    record=dict(passed=True,source=provenance(),tests=total,native_acceptance=False,dependencies=refs)
    write_json(ROOT/'engineering_acceptance.json',record)
    supervisor=HERE/'mc_supervisor.py'
    write_json(ROOT/'supervisor_engineering.json',dict(passed=True,source=provenance(),native_acceptance=False,
        script_sha256=digest(supervisor),dependencies=[reference(supervisor),reference(ROOT/'engineering_tests/results/test_mc_supervisor.json')]))


def main():
    (ROOT/'tmp').mkdir(exist_ok=True);check()
    with (ROOT/'.preflight.lock').open('a') as own,(BASE/'.end_to_end.lock').open('a') as legacy,(BASE/'release/.worker.lock').open('a') as release:
        for stream in (own,legacy,release):fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            status('engineering');engineering()
            status('compile33')
            models=sorted((SOURCE/'models').rglob('*.gaml'))
            bounded([PYTHON,'-B',str(SOURCE/'scripts/gama.py'),'-check',*map(str,models)],ROOT/'compile.log')
            require(len(models)==33 and (ROOT/'compile.log').read_text().count('COMPILE_PASS')==33,'Compile coverage incomplete')
            original_source=BASE/'calibration_source'
            original=load(original_source/'outputs/gama_ranr/validation.json')
            resources=[];fleets=[]
            for index,ref in enumerate(original['dependencies']):
                prior=load(verify_reference(ref))
                parameters=prior.get('parameters')
                if parameters is not None:
                    parameters={k:[v[0],v[1].replace(str(original_source),str(SOURCE)) if isinstance(v[1],str) else v[1]]
                                for k,v in parameters.items()}
                status('native51',completed=index,total=51,model=prior['model'])
                record={k:prior[k] for k in ['model','experiment','steps','marker','seed']};record['parameters']=parameters
                path=native(record,'fixture_'+str(index));resources.append(reference(path))
                if prior['model']=='models/tests/RanrFleetTests.gaml':
                    folder=Path(parameters['ranr_output'][1]);fleets.append({name:digest(folder/name)
                        for name in ('initial_fleet.json','vehicle_traits.json','activity_plan.json','traffic_plan.json')})
            require(len(resources)==51 and len(fleets)==4 and all(row==fleets[0] for row in fleets),'Native fleet pairing changed')
            proof={**original,'source':provenance(),'dependencies':resources,'compile_checked':True,
                   'suite_reexecution':True,'suite_plan_origin':reference(original_source/'outputs/gama_ranr/validation.json'),
                   'compile_log':reference(ROOT/'compile.log')}
            validation=SOURCE/'outputs/gama_ranr/validation.json';write_json(validation,proof);verify_native(validation)
            # Re-execute additional L01/L02 positive cases because this scheduler is affected.
            status('chronology_zero_tiny')
            edges=[]
            for folder in sorted((BASE/'fix_execution_20261026/native_edges').iterdir()):
                request=folder/'resources.json'
                if not request.exists() or folder.name=='clock_guard':continue
                prior=load(request)
                if prior.get('model')!='models/tests/RanrChronologyZeroTests.gaml':continue
                parameters=prior['parameters'].copy()
                if 'fixture_output' in parameters:
                    parameters['fixture_output']=['STRING',str(ROOT/'edge_outputs'/folder.name/'observations.json')]
                record={k:prior[k] for k in ['model','experiment','steps','marker','seed']};record['parameters']=parameters
                edges.append(reference(native(record,'edge_'+folder.name)))
            require(len(edges)>=4,'Chronology/zero-energy regression coverage missing')
            write_json(ROOT/'edge_regression.json',dict(passed=True,source=provenance(),dependencies=edges))
            calibration=BASE/'accepted_data_v5/calibration.json';domain=[]
            for step in (1,60):
                status('calibration_domain',step=step)
                folder=ROOT/'domain'/str(step);folder.mkdir(parents=True,exist_ok=False)
                model=folder/'CalibrationDomain.gaml'
                model.write_text((BASE/'fix_execution_20261026/calibration_domain_template.gaml').read_text().replace('__MATH_IMPORT__',str(SOURCE/'models/ranr/Math.gaml')))
                output=folder/'observations.json'
                res=native(dict(model=str(model),experiment='calibration_domain_comparison',steps=1,marker='RANR_CALIBRATION_DOMAIN_COMPARISON_PASS',
                    parameters={'fixture_calibration':['STRING',str(calibration)],'fixture_output':['STRING',str(output)],'step':['FLOAT',step]}),'domain_'+str(step))
                original_path=BASE/f'fix_execution_20261026/calibration_domain/repair_{step}/observations.json'
                actual=load(output);require(actual==load(original_path) and len(actual)==7883,'Calibration physical applicability changed; stop for review')
                domain.append(dict(original=reference(original_path),current=reference(output),resources=reference(res)))
            write_json(ROOT/'domain_equivalence.json',dict(passed=True,source=provenance(),calibration=reference(calibration),
                steps=[1,60],cases_each_step=7883,results=domain,global_source_equivalence=False))
            status('MC32_equivalence')
            model=ROOT/'MC32.gaml'
            text=(BASE/'mc_accelerated_recovery_20261030/MC32.gaml').read_text()
            model.write_text(text.replace(str(BASE/'mc_accelerated_recovery_20261030/source'),str(SOURCE)))
            output=ROOT/'mc32.csv'
            res=native(dict(model=str(model),experiment='ranr_prediction_benchmark',steps=1,marker='RANR_PREDICTION_GROUPED_PASS',seed=900001,
                parameters={'probe_output':['STRING',str(output)],'ranr_calibration_file':['STRING',str(calibration)],'ranr_samples':['INT',32],
                            'partition_id':['INT',-1],'ranr_reuse_scenarios':['BOOL',False]}),'MC32')
            old=BASE/'heap8_revalidation_20261027/benchmark/probes_32.csv'
            require(output.read_bytes()==old.read_bytes(),'Full165 MC values changed')
            write_json(ROOT/'mc32_equivalence.json',dict(passed=True,source=provenance(),samples=32,seed=900001,
                original=reference(old),current=reference(output),dependencies=[reference(model),reference(res)]))
            status('current_runtime_differential')
            # The diagnostic runner obtains the same ownership locks; release the
            # two legacy locks while its registered child owns them exclusively.
            for stream in (legacy,release):fcntl.flock(stream,fcntl.LOCK_UN)
            env=os.environ.copy();env['RANR_JAVA_HEAP_MIB']='8192'
            for tag in ('scheduler_equivalence_final','future_equivalence_final','recommend_equivalence_final_512'):
                bounded([PYTHON,'-B',str(ROOT/'diagnose.py'),tag],ROOT/'preflight'/(tag+'.log'),timeout=330,env=env)
            scheduler=load(ROOT/'scheduler_equivalence_final.json')
            future=load(ROOT/'future_equivalence_final.json')
            recommend=load(ROOT/'recommend_equivalence_final_512.json.equivalence.json')
            require(len(scheduler)==96 and future['comparisons']==384 and future['exact_in_native_memory'] is True
                    and recommend['native_in_memory_exact'] is True,'Native differential result incomplete')
            diffdeps=[reference(ROOT/'scheduler_equivalence_final.json'),reference(ROOT/'future_equivalence_final.json'),
                      reference(ROOT/'recommend_equivalence_final_512.json.equivalence.json')]
            for tag in ('scheduler_equivalence_final','future_equivalence_final','recommend_equivalence_final_512'):
                diffdeps.append(reference(ROOT/'diagnostics'/tag/'review.json'))
            write_json(ROOT/'differential.json',dict(passed=True,source=provenance(),kernel=kernel_registration(),
                scheduler_cases=96,future_cases=384,recommendation_samples=512,native_in_memory_exact=True,dependencies=diffdeps))
            status('bounded_full_fleet_pilot',pilot_limit_seconds=1800)
            bounded([PYTHON,'-B',str(ROOT/'diagnose.py'),'full_fleet_pilot'],ROOT/'preflight/full_fleet_pilot.log',timeout=1830,env=env)
            bounded([PYTHON,'-B',str(ROOT/'estimate_pilot.py')],ROOT/'preflight/pilot_estimate.log',timeout=60,env=env)
            pilot=load(ROOT/'diagnostics/full_fleet_pilot/review.json')
            progress=load(ROOT/'full_fleet_pilot_output/native_progress.json')
            require(pilot['marker_present'] is True and progress['simulated_minutes']>=30.0
                    and pilot['elapsed_seconds']<1800,'Pilot does not support a safe physical reference launch')
            # Initial requests and subsequent dynamics are measured separately.
            # A short warmup-only pilot cannot establish full-reference feasibility.
            timing=load(ROOT/'pilot_runtime_estimate.json')
            require(timing['passed'] is True and timing['source']==provenance()
                    and timing['pilot']==reference(ROOT/'diagnostics/full_fleet_pilot/review.json')
                    and timing['estimate_upper_seconds']<=21600,
                    'Measured pilot does not support the unchanged6h allowance')
            write_json(ROOT/'feasibility.json',dict(passed=True,source=provenance(),kernel=kernel_registration(),
                scope='Bounded thirty-minute full-fleet pilot; not physical-accuracy or72h acceptance',
                pilot=reference(ROOT/'diagnostics/full_fleet_pilot/review.json'),runtime_estimate=reference(ROOT/'pilot_runtime_estimate.json'),progress=progress,
                total_reference_timeout_seconds=21600,reference_seed=900101,case='burst',step_seconds=1,samples=8192,
                estimate_uncertainty='Initial request batch dominates; later demand/counterfactuals may differ. Same hard6h cap retained.'))
            for stream in (legacy,release):fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
            status('scoped_certificate')
            parent_path=BASE/'mc_accelerated_recovery_20261030/certificate.json';parent=load(parent_path)
            certificate=dict(kind=KIND,passed=True,scope=SCOPE,source=provenance(),reviewer_parent_source=parent['source'],
                kernel=kernel_registration(),reviewed_changes=source_scope(parent['source'],provenance()),
                parent_certificate=reference(parent_path),recovery_authority=reference(ROOT/'recovery_authorization.json'),
                native_validation=reference(validation),engineering=reference(ROOT/'engineering_acceptance.json'),
                differential=reference(ROOT/'differential.json'),domain_equivalence=reference(ROOT/'domain_equivalence.json'),
                mc_equivalence=reference(ROOT/'mc32_equivalence.json'),parent_verifier=reference(HERE/'kernel_parent_verify.py'))
            for key in ('parent_source','execution_source','calibration','runs'):certificate[key]=parent[key]
            certificate['dependencies']=[certificate[k] for k in ('parent_certificate','recovery_authority','native_validation',
                'engineering','differential','domain_equivalence','mc_equivalence','parent_verifier')]+[reference(ROOT/'edge_regression.json')]
            verify_certificate(certificate);write_json(ROOT/'certificate.json',certificate)
            write_json(ROOT/'compatibility_acceptance.json',dict(passed=True,source=provenance(),kind='scoped_native_kernel_compatibility',
                dependencies=[reference(ROOT/'certificate.json')],global_source_equivalence=False))
            check()
            write_json(ROOT/'preflight_state.json',dict(status='complete',stage='complete',updated_at=time.time(),owner=owner_token(),
                source=provenance(),official_training='BLOCKED',physical_reference='READY_TO_RESTART_FROM_MINUTE0'))
        except BaseException as error:
            failure=dict(status='failed',stage='fail_stop',updated_at=time.time(),owner=owner_token(),
                reason=str(error),traceback=traceback.format_exc(),official_training='BLOCKED',automatic_retry=False)
            write_json(ROOT/'preflight_state.json',failure);render(failure)
            raise
    # Producer is already complete; register one continuation without rerunning MC.
    subprocess.run([PYTHON,'-B',str(HERE/'controller.py'),'register'],cwd=SOURCE,env={**os.environ,'RANR_JAVA_HEAP_MIB':'8192'},check=True)
    subprocess.run(['systemctl','--user','start','gama-ranr-physical-fifo-20261102.service'],check=True)
    print('PHYSICAL_RECOVERY_CONTROLLER_STARTED_AFTER_ALL_PREFLIGHT_CHECKS',flush=True)


if __name__=='__main__':
    if sys.argv[1:2]==['job']:job(sys.argv[2])
    else:main()
