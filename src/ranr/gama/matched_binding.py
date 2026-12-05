"""Post-BUILD four-method native calibration binding; diagnostic scope only."""
from collections import Counter
from dataclasses import asdict
from pathlib import Path
import json
import math
import os
import subprocess
import sys

from ..paths import ROOT, digest
from .headless import METHODS, RunConfig, provenance
from .evidence import reference, verify_reference
from .fixed_step import temporal_profile, verify_temporal_binding
from .native_dispatch import immutable_json
from .standing_authority import bind_authority, verify_authority
from .concurrency import output_lock

MODEL='models/tests/RanrTemporalBindingTests.gaml'
MARKER='RANR_TEMPORAL_BINDING_PASS'
EXPERIMENT='temporal_configuration_binding'
SEED=900001
SAMPLES=32
TRAIN_SEEDS={800001,800002,800003}
COUNT_KEYS=('energy_samples','arrival_prior','prior_snapshots','eta_factors')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def load(path):
    return json.loads(Path(path).read_text())


def source_commit():
    require(not subprocess.check_output(['git','-C',str(ROOT),'status','--porcelain'],text=True).strip(),
            'Commit binding source before registration/execution')
    return subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip()


def calibration_identity(path):
    """Bind values to a built calibration and actual sealed collection configs.

    This is provenance/loader validation, not a calibration scientific gate.
    Original full raw ledger acceptance stays the responsibility of BUILD and
    its original strict collector; this function does not reinterpret old data.
    """
    path=Path(path).resolve();data=load(path)
    from .contracts import finite_tree
    require(finite_tree(data),'Nonfinite matched calibration field')
    require(data.get('backend')=='GAMA' and data.get('split')=='train',
            'Built native train-only calibration required')
    counts={name:len(data.get(name,[])) for name in COUNT_KEYS}
    require(all(counts.values()), 'Missing matched calibration prior population')
    require(all(type(x) in (int,float) and math.isfinite(x) and x>0
                for name in ('energy_samples','eta_factors') for x in data[name]),
            'Nonfinite/nonpositive calibration energy or ETA')
    from .pipeline import arrival_context
    for context in data['arrival_prior']:
        # The persisted public prior intentionally omits observed destination.
        # Reuse shape checks with the existing outside/unknown sentinel, without
        # adding realized future choices to the stored or native predictor data.
        arrival_context({**context,'chosen':-1})
    station_counts=Counter()
    for snapshot in data['prior_snapshots']:
        require(type(snapshot.get('sid')) is int and 0<=snapshot['sid']<11,
                'Invalid calibration station prior identity')
        station_counts[snapshot['sid']]+=1
    require(set(station_counts)==set(range(11)), 'Matched calibration station coverage incomplete')
    runs=data.get('runs',{});require(len(runs)==3,'Three sealed train collections required')
    require(set(data.get('input_sources',{}))==set(runs),'Calibration input source set changed')
    seeds=set();dependencies=[reference(path)]
    for name,sha in runs.items():
        folder=Path(name).resolve();manifest_path=folder/'manifest.json'
        require(digest(manifest_path)==sha,'Collection manifest changed after BUILD')
        manifest=load(manifest_path);config=manifest.get('config',{})
        require(manifest.get('status')=='complete' and config.get('calibrating') is True
                and config.get('case')=='normal' and config.get('seed') in TRAIN_SEEDS
                and manifest.get('source')==data['input_sources'][name]==data.get('source'),
                'Calibration collection provenance/train split changed')
        require(tuple(config.get(k) for k in ('warmup_minutes','measure_minutes','deadline_minutes'))
                ==(360,3600,360) and tuple(config.get(k) for k in
                ('background_cars','private_evs','electric_taxis'))==(3000,1000,700),
                'Matched collection registered horizon/fleet differs')
        for file in ('configuration.json','completion.json','fitness_validation.json','physical_validation.json'):
            actual=folder/file
            require(manifest.get('artifact_hashes',{}).get(file)==digest(actual),
                    'Required sealed collection artifact changed: '+file)
            dependencies.append(reference(actual))
        actual=load(folder/'configuration.json')
        require(actual.get('prediction_physical_clock') is True
                and actual.get('coupled_physics') is True
                and actual.get('physical_substep_seconds')==1
                and actual.get('step_seconds')==60
                and actual.get('incremental_externality') is False,
                'Collection actual P01/coupled/DES mode differs')
        fitness=load(folder/'fitness_validation.json')
        require(fitness.get('passed') is True and fitness.get('before_fitness') is True
                and fitness.get('source')==manifest['source'], 'Collection lacks original strict F04 receipt')
        completion=load(folder/'completion.json')
        require(completion.get('status')=='complete' and completion.get('finished_min',0)>=
                sum(config.get(k,0) for k in ('warmup_minutes','measure_minutes','deadline_minutes')),
                'Incomplete matched calibration collection')
        seeds.add(config['seed']);dependencies.append(reference(manifest_path))
    require(seeds==TRAIN_SEEDS, 'Calibration train seeds duplicated or changed')
    return dict(calibration=reference(path),counts=counts,
                station_snapshot_counts=[station_counts[i] for i in range(11)],
                loaded_summaries=dict(energy_sum=sum(data['energy_samples']),eta_sum=sum(data['eta_factors']),
                    arrival_energy_sum=sum(context['energy'] for context in data['arrival_prior'])),
                dependencies=dependencies,calibration_acceptance=False)


def plan(build_job, output, authority, protocol, execution_design, plan_path):
    """Publish a dispatchable plan before BUILD; resolve data identity afterward."""
    build_job=Path(build_job).resolve();build=load(build_job)
    require(build.get('kind')=='TRAIN_ONLY_BUILD' and len(build.get('folders',[]))==3,
            'Original three-collection BUILD job required')
    protocol=Path(protocol).resolve();execution_design=Path(execution_design).resolve()
    policy=load(protocol)
    require(policy.get('validation_seeds')==list(range(920001,920007))
            and policy.get('cases')==['normal','high','burst']
            and policy.get('methods')==['RANR-AW','No-Prediction'], 'Registered predictive protocol changed')
    load(execution_design)
    output=Path(output).resolve();plan_path=Path(plan_path).resolve()
    record=dict(kind='matched_temporal_binding_plan',schema=1,
        source=provenance(),source_commit=source_commit(),python=reference(sys.executable),
        build_job=reference(build_job),calibration_path=str(Path(build['output']).resolve()),
        build_source=str(Path(build['source']).resolve()),build_source_commit=build['source_commit'],
        collection_paths=[str(Path(p).resolve()) for p in build['folders']],
        protocol=reference(protocol),execution_design=reference(execution_design),
        standing_authority=bind_authority(authority),output=str(output),
        dependencies=[build['id']],methods=list(METHODS),seed=SEED,samples=SAMPLES,
        resources=dict(cpu_cores=2,ram_bytes=4*1024**3,jvm_count=1),
        environment=dict(RANR_WORKSPACE=str(ROOT),PYTHONPATH=str(ROOT/'src'),
            RANR_JAVA_HEAP_MIB='2048',PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1'),
        command=[sys.executable,'-B','-m','ranr.gama.matched_binding','execute','--plan',str(plan_path)],
        expected_artifacts=[str(output/'temporal_binding.json'),str(output/'receipt.json')],
        expected_data_identity='Resolved from hash-sealed train calibration after BUILD, never guessed before data exist',
        scope='Four-method actual native calibration/mode/loader binding only; no scientific gate transfer',
        MODEL=False,official_training=False,calibration_acceptance=False,heldout=False)
    immutable_json(plan_path,record)
    return record


def verify_plan(path):
    record=load(path)
    require(record.get('kind')=='matched_temporal_binding_plan'
            and record.get('source')==provenance() and record.get('source_commit')==source_commit(),
            'Matched binding plan source changed')
    require(record.get('methods')==list(METHODS) and record.get('seed')==SEED
            and record.get('samples')==SAMPLES and record.get('MODEL') is False
            and record.get('official_training') is False and record.get('heldout') is False,
            'Matched binding plan scope/design changed')
    require(record['python']==reference(sys.executable),'Binding Python executable changed')
    for name in ('build_job','protocol','execution_design'):
        verify_reference(record[name])
    verify_authority(record['standing_authority'])
    build=load(record['build_job']['path'])
    require(record['calibration_path']==str(Path(build['output']).resolve())
            and record['collection_paths']==[str(Path(p).resolve()) for p in build['folders']],
            'Binding BUILD output/collection paths changed')
    require(record['build_source']==str(Path(build['source']).resolve())
            and record['build_source_commit']==build['source_commit'], 'Binding BUILD source changed')
    require(subprocess.check_output(['git','-C',record['build_source'],'rev-parse','HEAD'],text=True).strip()
            ==record['build_source_commit'], 'Original BUILD execution checkout changed')
    for item in build.get('references',[]):verify_reference(item)
    return record


def registration(plan_path):
    record=verify_plan(plan_path);identity=calibration_identity(record['calibration_path'])
    calibration=load(record['calibration_path'])
    require(set(calibration['runs'])==set(record['collection_paths']), 'Binding calibration differs from declared BUILD collections')
    require(calibration['source']['native_kernel']['sha256']==record['source']['native_kernel']['sha256'],
            'Matched calibration/native binding kernel differs')
    config=RunConfig(development=True,coupled_physics=True,prediction_physical_clock=True,
        calibration=record['calibration_path'],step_seconds=60,physical_substep_seconds=1,
        background_cars=10,private_evs=10,electric_taxis=10,warmup_minutes=0,
        measure_minutes=10,deadline_minutes=1,samples=SAMPLES)
    jobs=[]
    for method in METHODS:
        folder=Path(record['output'])/method
        parameters=dict(ranr_method=['STRING',method],ranr_calibration_file=['STRING',config.calibration],
            ranr_output=['STRING',str(folder/'native')],ranr_run_id=['STRING','matched_temporal_'+method],
            step=['FLOAT',60],ranr_coupled_physics=['BOOL','true'],ranr_physical_substep=['FLOAT',1.],
            ranr_prediction_physical_clock=['BOOL','true'],ranr_incremental_externality=['BOOL','false'],
            ranr_samples=['INT',SAMPLES],binding_identity_output=['STRING',str(folder/'binding_identity.json')])
        for name,key in (('energy','energy_samples'),('arrivals','arrival_prior'),
                         ('snapshots','prior_snapshots'),('eta','eta_factors')):
            parameters['binding_expected_'+name]=['INT',identity['counts'][key]]
        jobs.append(dict(method=method,output=str(folder),model=MODEL,experiment=EXPERIMENT,
                         steps=3,marker=MARKER,seed=SEED,parameters=parameters))
    result=dict(kind='matched_temporal_binding_registration',source=record['source'],
        source_commit=record['source_commit'],plan=reference(plan_path),config=asdict(config),
        temporal_profile=temporal_profile(config),calibration=identity['calibration'],
        calibration_identity=identity,jobs=jobs,MODEL=False,official_training=False)
    immutable_json(Path(record['output'])/'registration.json',result)
    return result


def verify_row(row,job,registered,*,allow_engineering=False):
    for name in ('configuration','native_fixture','binding_identity','original_native_fixture'):
        verify_reference(row[name])
    fixture=load(row['native_fixture']['path']);actual=load(row['configuration']['path'])
    expected=registered['calibration_identity'];identity=load(row['binding_identity']['path'])
    require(row.get('method')==job['method'] and fixture.get('source')==registered['source']
            and fixture.get('parameters')==job['parameters'] and fixture.get('seed')==SEED
            and fixture.get('steps')==3 and fixture.get('experiment')==EXPERIMENT,
            'Binding fixture registration identity changed')
    require(allow_engineering or fixture.get('engineering_fixture') is not True,
            'Engineering fixture cannot satisfy native binding')
    resources=fixture.get('resources',[])
    require(len(resources)==2 and {r.get('phase') for r in resources}=={'xml','simulation'}
            and all(r.get('exit_code')==0 for r in resources), 'Native binding execution failed/unmeasured')
    cal_path = Path(registered['calibration']['path']).resolve()
    require(bool(actual.get('calibration_file')) and Path(actual['calibration_file']).resolve()==cal_path
            and actual.get('calibration_source')=='GAMA_train'
            and actual.get('seed')==SEED and actual.get('scenarios')==SAMPLES
            and actual.get('incremental_externality') is False, 'Actual native calibration/scheduler differs')
    require(identity.get('method')==job['method']
            and bool(identity.get('calibration_file')) and Path(identity['calibration_file']).resolve()==cal_path
            and identity.get('calibration_source')=='GAMA_train'
            and identity.get('samples')==SAMPLES and identity.get('incremental_externality') is False
            and all(type(identity.get(k)) in (int,float) and identity[k]==value
                    for k,value in expected['counts'].items())
            and all(type(value) in (int,float) for value in identity.get('station_snapshot_counts',[]))
            and identity.get('station_snapshot_counts')==expected['station_snapshot_counts'],
            'Loaded matched calibration population differs from immutable registration')
    require(all(type(identity.get(key)) in (int,float) and math.isfinite(identity[key])
                and math.isclose(identity[key],value,rel_tol=1e-9,abs_tol=1e-7)
                for key,value in expected['loaded_summaries'].items()),
            'Loaded matched calibration numerical summary differs')
    return row


def execute(plan_path,*,native_runner=None,before_launch=lambda:None):
    plan_path=Path(plan_path).resolve();record=verify_plan(plan_path);out=Path(record['output'])
    engineering=native_runner is not None
    require(engineering or os.environ.get('RANR_JAVA_HEAP_MIB')==record['environment']['RANR_JAVA_HEAP_MIB'],
            'Use registered native heap/resource environment')
    from .validation import run_model
    runner=native_runner or run_model
    with output_lock(out/'owner'):
        registered=registration(plan_path);rows=[]
        for job in registered['jobs']:
            verify_plan(plan_path);verify_reference(registered['calibration'])
            folder=Path(job['output']);completed=folder/'completed_row.json'
            if completed.exists():
                rows.append(verify_row(load(completed),job,registered,allow_engineering=engineering));continue
            require(not folder.exists(),'Partial binding output preserved; diagnose before a new attempt')
            before_launch();folder.mkdir(parents=True)
            original=folder/'native_execution.json'
            console=runner(MODEL,EXPERIMENT,3,MARKER,parameters=job['parameters'],seed=SEED,resource_output=original)
            verify_plan(plan_path);data=load(original)
            data.update(console=console,source=provenance(),engineering_fixture=engineering)
            immutable_json(folder/'native_fixture.json',data)
            row=dict(method=job['method'],configuration=reference(folder/'native/configuration.json'),
                native_fixture=reference(folder/'native_fixture.json'),
                binding_identity=reference(folder/'binding_identity.json'),original_native_fixture=reference(original))
            verify_row(row,job,registered,allow_engineering=engineering)
            immutable_json(completed,row);rows.append(row)
        proof=dict(kind='native_temporal_configuration_binding',passed=not engineering,
            source=registered['source'],temporal_profile=registered['temporal_profile'],rows=rows,
            calibration=registered['calibration'],calibration_identity=registered['calibration_identity'],
            MODEL=False,official_training=False,calibration_acceptance=False,
            engineering_fixture=engineering,scope=record['scope'],
            dependencies=[reference(plan_path),reference(out/'registration.json'),
                *registered['calibration_identity']['dependencies'],
                *[row[name] for row in rows for name in ('configuration','native_fixture','binding_identity','original_native_fixture')]])
        verify_temporal_binding(proof,registered['temporal_profile'])
        immutable_json(out/'temporal_binding.json',proof)
        receipt=dict(kind='matched_temporal_binding_receipt',passed=not engineering,
            engineering_fixture=engineering,source=registered['source'],plan=reference(plan_path),
            binding=reference(out/'temporal_binding.json'),registration=reference(out/'registration.json'),
            calibration=registered['calibration'],status='complete',
            methods=list(METHODS),MODEL=False,official_training=False,calibration_acceptance=False)
        inventory={}
        for artifact in sorted(out.rglob('*')):
            if not artifact.is_file() or artifact in (out/'receipt.json', out/'.owner.lock'):continue
            require(artifact.resolve().is_relative_to(out.resolve()),'Binding artifact escapes output directory')
            inventory[str(artifact.relative_to(out))]=digest(artifact)
        require(bool(inventory),'Empty native binding inventory')
        receipt['artifact_hashes']=inventory
        immutable_json(out/'receipt.json',receipt)
        return verify_receipt(out/'receipt.json',allow_engineering=engineering)


def verify_receipt(path,*,allow_engineering=False):
    receipt=load(path)
    require(receipt.get('kind')=='matched_temporal_binding_receipt'
            and receipt.get('source')==provenance() and receipt.get('methods')==list(METHODS)
            and receipt.get('MODEL') is False and receipt.get('official_training') is False
            and receipt.get('calibration_acceptance') is False,'Wrong matched binding receipt scope/source')
    require((receipt.get('passed') is True and receipt.get('engineering_fixture') is False)
            or (allow_engineering and receipt.get('engineering_fixture') is True and receipt.get('passed') is False),
            'Engineering/incomplete binding cannot satisfy native prerequisite')
    inventory=receipt.get('artifact_hashes',{})
    require(bool(inventory),'Native binding lacks sealed inventory')
    for name,sha in inventory.items():
        artifact=Path(path).parent/name
        require(artifact.resolve().is_relative_to(Path(path).parent.resolve())
                and digest(artifact)==sha,'Native binding sealed artifact changed: '+name)
    plan_path=verify_reference(receipt['plan']);record=verify_plan(plan_path)
    registered=registration(plan_path)
    require(receipt['registration']==reference(Path(record['output'])/'registration.json'), 'Binding registration changed')
    proof=load(verify_reference(receipt['binding']))
    require(proof.get('source')==registered['source'] and proof.get('calibration')==registered['calibration']
            and len(proof.get('rows',[]))==len(METHODS)
            and proof.get('passed') is receipt.get('passed')
            and proof.get('engineering_fixture') is receipt.get('engineering_fixture')
            and proof.get('MODEL') is False and proof.get('official_training') is False
            and proof.get('calibration_acceptance') is False, 'Incomplete/foreign calibration binding')
    for item in proof['dependencies']:verify_reference(item)
    for row,job in zip(proof['rows'],registered['jobs']):
        verify_row(row,job,registered,allow_engineering=allow_engineering)
    verify_temporal_binding(proof,registered['temporal_profile'])
    return receipt


def main(argv=None):
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='action',required=True)
    prepare=sub.add_parser('plan')
    for flag in ('build-job','output','authority','protocol','execution-design','plan'):
        prepare.add_argument('--'+flag,required=True,type=Path)
    for name in ('execute','register'):
        command=sub.add_parser(name);command.add_argument('--plan',required=True,type=Path)
    verify=sub.add_parser('verify');verify.add_argument('--receipt',required=True,type=Path)
    args=parser.parse_args(argv)
    from .execution import assert_checkout_modules
    assert_checkout_modules()
    if args.action=='plan':
        result=plan(args.build_job,args.output,args.authority,args.protocol,args.execution_design,args.plan)
    elif args.action=='register':result=registration(args.plan)
    elif args.action=='execute':result=execute(args.plan)
    else:result=verify_receipt(args.receipt)
    print(json.dumps(dict(kind=result['kind'],passed=result.get('passed'),MODEL=False,official_training=False)))


if __name__=='__main__':main()
