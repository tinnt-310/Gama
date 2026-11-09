"""Scoped, hash-checked data/MC adoption; never imports a scientific gate."""
from pathlib import Path
import ast,csv,json,os,shutil,subprocess,sys
from ranr.paths import ROOT,digest,write_json
from .headless import provenance,checked_result
from .evidence import reference,verify_reference,read_evidence,verify_native

KIND='canonical_energy_contract_calibration_import'
DRIVING_KIND='scoped_native_driving_calibration_import'
DRIVING_COMMIT='366c130e5dcc4be94efedbcb392304a6c6e7dd50'
DRIVING_SCOPE=dict(calibration_values_unchanged=True,historical_bytes_unchanged=True,
    global_source_equivalence=False,scientific_gate_transfer=False,optimizer_checkpoint_transfer=False,
    requires_new_dependent_native_gates=True,reference_max_samples=32768,candidate_max_samples=8192,
    mobility_rng_clock='physical_seconds',native_road_integrator='IDM_reevaluated_at_most_1s',
    production_step_seconds=60,native_road_admission='positive_displacement_in_remaining_interval',
    empirical_distribution_equivalence_claimed=False)
SCOPE=dict(calibration_values_unchanged=True,historical_bytes_unchanged=True,
    global_source_equivalence=False,scientific_gate_transfer=False,optimizer_checkpoint_transfer=False,
    requires_new_dependent_native_gates=True,reference_max_samples=32768,candidate_max_samples=8192)


def require(value,reason):
    if not value:raise ValueError(reason)


def load(path):return json.loads(Path(path).read_text())


def function_ast(path,names):
    tree=ast.parse(Path(path).read_text())
    selected={n.name:ast.dump(n,include_attributes=False) for n in tree.body
            if isinstance(n,ast.FunctionDef) and n.name in names}
    require(set(selected)==names,'Required canonical algorithm functions missing')
    return selected


def review_source(parent):
    """Freeze algorithms and physical integration; metadata and explicit DI differ."""
    parent=Path(parent)
    unchanged=['models/Mobility.gaml','models/main.gaml','models/ranr/Fleet.gaml',
        'models/ranr/Math.gaml','models/ranr/Prediction.gaml','models/ranr/Policy.gaml',
        'configs/gama/environment.json','configs/gama/objective.json','configs/gama/research.json',
        'configs/gama/calibration.json','scripts/java/RanrKernel.java','scripts/java/RanrGamlAdditions.java',
        'src/ranr/gama/predictive_validation.py','src/ranr/gama/training_time.py']
    for relative in unchanged:
        require(digest(ROOT/relative)==digest(parent/relative),'Scientific/physical input changed: '+relative)
    protected={'benchmarking.py':{'_probes','probe_errors','estimator_accuracy','physical_comparison','concurrency_config'},
        'training.py':{'validation_improved','generation_fitness','training_limit'},
        'headless.py':{'parameter_record','load_model'},
        'pipeline.py':{'benchmark_budget'},
        'contracts.py':{'aggregate_fitness','rank_fitness_vectors','recompute_intent_metrics','validate_objective_identity'}}
    for filename,names in protected.items():
        relative='src/ranr/gama/'+filename
        require(function_ast(ROOT/relative,names)==function_ast(parent/relative,names),
                'Registered statistical/optimizer semantics changed: '+relative)
    # Physical integration, port allocation, arrival reconciliation and movement stay unchanged.
    def action(text,prefix):
        begin=text.index(prefix);start=text.index('{',begin);depth=1;end=start+1
        while depth:
            depth+=(text[end]=='{')-(text[end]=='}');end+=1
        return text[begin:end]
    current=(ROOT/'models/ChargingService.gaml').read_text()
    prior=(parent/'models/ChargingService.gaml').read_text()
    for prefix in ('action ranr_advance_service(', 'action process_queue {','action enqueue_arrival(',
                   'action cancel_session(', 'action start_charging {','action stop_charging {',
                   'reflex move when:'):
        require(action(current,prefix)==action(prior,prefix),'Physical integration/dispatch changed: '+prefix)
    # No optimizer dimensions, budgets, seeds, ask/tell or tie rules may change.
    def numerics(path,name):
        node=next(n for n in ast.parse(Path(path).read_text()).body if isinstance(n,ast.FunctionDef) and n.name==name)
        return [n.value for item in node.body for n in ast.walk(item)
                if isinstance(n,ast.Constant) and isinstance(n.value,(int,float)) and not isinstance(n.value,bool)]
    require(numerics(ROOT/'src/ranr/gama/training.py','train')==numerics(parent/'src/ranr/gama/training.py','train'),
            'Optimizer numerical protocol changed')
    return dict(unchanged=[reference(ROOT/p) for p in unchanged],algorithm_functions={k:sorted(v) for k,v in protected.items()},
        scope='Exact unchanged code/AST in named domains; not global source equivalence')


def verify_certificate(proof,calibration_path=None):
    driving=proof.get('kind')==DRIVING_KIND
    require(proof.get('kind') in (KIND,DRIVING_KIND) and proof.get('passed') is True
            and proof.get('source')==provenance() and proof.get('scope')==(DRIVING_SCOPE if driving else SCOPE),
            'Current-source scoped canonical calibration certificate required')
    for ref in proof['dependencies']:verify_reference(ref)
    calibration=verify_reference(proof['calibration'])
    if calibration_path is not None:
        require(calibration.resolve()==Path(calibration_path).resolve(),'Calibration path changed')
    parent=Path(proof['parent_checkout'])
    review=review_driving_source(parent) if driving else review_source(parent)
    require(review==proof['source_review'],'Canonical reviewed source scope changed')
    if driving:verify_driving_repair(verify_reference(proof['driving_repair']))
    historical=load(verify_reference(proof['historical_verification']))
    require(historical.get('passed') is True and historical['certificate']==proof['parent_certificate'],
            'Frozen parent certificate was not independently verified')
    for ref in historical['dependencies']:verify_reference(ref)
    native=verify_native(verify_reference(proof['native_validation']))
    require(native.get('compile_checked') is True,'Compiled native canonical suite required')
    energy=read_evidence(verify_reference(proof['energy_regression']))
    require(energy['registered_timesteps']==[1,5,10,30,60] and energy['cases']==25,
            'Complete finite native energy matrix required')
    domain=read_evidence(verify_reference(proof['domain_equivalence']))
    require(domain['steps']==[1,60] and domain['cases_each_step']==7883,'Finite calibration domain incomplete')
    for row in domain['results']:
        require(load(verify_reference(row['original']))==load(verify_reference(row['current'])),
                'Calibration domain changed; applicability needs scientific review')
    mc=read_evidence(verify_reference(proof['mc_equivalence']))
    with verify_reference(mc['original']).open() as a,verify_reference(mc['current']).open() as b:
        left,right=list(csv.DictReader(a)),list(csv.DictReader(b))
    require(mc['samples']==32 and mc['seed']==900001 and left==right and len(left)==165,
            'Native bounded Monte Carlo equivalence failed')
    binding=read_evidence(verify_reference(proof['binding']))
    require({r['method'] for r in binding['rows']}=={'RANR-AW','No-P2P','No-Prediction','Fixed-Weights'}
            and len(binding['rows'])==4,'Native original calibration binding incomplete')
    for row in binding['rows']:
        verify_native_calibration_binding(load(verify_reference(row['configuration'])),
            load(verify_reference(row['resources'])),calibration,row['method'])
    energy_domain=read_evidence(verify_reference(proof['energy_domain']))
    require(len(energy_domain['rows'])==3 and all(row['partial_replans']==0 for row in energy_domain['rows']),
            'Historical calibration exercises changed partial-replan physics')
    data=load(calibration)
    require(data['runs']==proof['runs'],'Historical calibration run inventory changed')
    for folder,expected in proof['runs'].items():
        require(digest(Path(folder)/'manifest.json')==expected,'Historical data manifest changed')
    return proof


def verify_history(history,target):
    """One read-only execution of the frozen verifier; never runs a historical controller."""
    parent=Path(history)/'physical_fifo_recovery_20261102'
    certificate=parent/'certificate.json'
    statement=('import json; from pathlib import Path; '
        'from ranr.gama.calibration_import import verify_calibration_import; '
        'p=Path('+repr(str(certificate))+'); r=verify_calibration_import(p); '
        'print(json.dumps(dict(passed=True,kind=r["kind"])))')
    environment={**os.environ,'RANR_WORKSPACE':str(parent/'source'),'PYTHONPATH':str(parent/'source/src'),
                 'PYTHONDONTWRITEBYTECODE':'1'}
    result=subprocess.run([sys.executable,'-B','-c',statement],env=environment,cwd=parent/'source',
                          text=True,capture_output=True,check=True,timeout=300)
    record=json.loads(result.stdout.splitlines()[-1]);require(record['passed'],'Historical verification did not pass')
    prior=load(certificate)
    refs=[reference(certificate),reference(parent/'source/src/ranr/gama/calibration_import.py'),
          reference(parent/'source/src/ranr/gama/kernel_transition.py'),*prior['dependencies']]
    for folder,expected in prior['runs'].items():
        manifest=Path(folder)/'manifest.json'
        require(digest(manifest)==expected,'Historical collection inventory changed')
        checked_result(Path(folder),{'source':load(manifest)['source']})
        refs.append(reference(manifest))
    write_json(target,dict(passed=True,certificate=reference(certificate),dependencies=refs,
        scope='Read-only validation of frozen parent/data; no scientific acceptance transfer'))


def certify(history):
    destination=ROOT.parent
    parent=Path(history)/'physical_fifo_recovery_20261102'
    prior=load(parent/'certificate.json')
    driving=driving_profile()
    proof=dict(kind=DRIVING_KIND if driving else KIND,passed=True,source=provenance(),scope=DRIVING_SCOPE if driving else SCOPE,
        parent_checkout=str(parent/'source'),parent_certificate=reference(parent/'certificate.json'),
        source_review=review_driving_source(parent/'source') if driving else review_source(parent/'source'),calibration=prior['calibration'],runs=prior['runs'],
        historical_verification=reference(destination/'historical_verification.json'),
        native_validation=reference(ROOT/'outputs/gama_ranr/validation.json'),
        energy_regression=reference(destination/'energy_regression.json'),
        domain_equivalence=reference(destination/'domain_equivalence.json'),
        mc_equivalence=reference(destination/'mc32_equivalence.json'),binding=reference(destination/'calibration_binding.json'),
        energy_domain=reference(destination/'historical_energy_domain.json'))
    proof['dependencies']=[proof[key] for key in ['parent_certificate','calibration','historical_verification',
        'native_validation','energy_regression','domain_equivalence','mc_equivalence','binding','energy_domain']]
    if driving:
        proof['driving_repair']=reference(ROOT.parent/'driving_repair.json')
        proof['dependencies'].append(proof['driving_repair'])
    verify_certificate(proof,Path(proof['calibration']['path']))
    write_json(destination/'certificate.json',proof)
    write_json(destination/'compatibility_acceptance.json',dict(kind='scoped_canonical_data_compatibility',
        passed=True,source=provenance(),global_source_equivalence=False,
        dependencies=[reference(destination/'certificate.json')]))
    return proof


def prepare_mc_cache(history):
    history=Path(history);destination=ROOT.parent
    proof=verify_certificate(load(destination/'certificate.json'))
    producer=history/'physical_fifo_recovery_20261102/native_producer'
    result=load(producer/'result_32768.json')
    require(result.get('passed') and result['samples']==32768 and result['rows']==165 and result['full_N_per_probe'],
            'Completed native full-N reference missing')
    for ref in result['dependencies']:verify_reference(ref)
    original=history/'heap8_revalidation_20261027/benchmark'
    sources=[*sorted(original.glob('probes_*.csv')),verify_reference(result['merged'])]
    require({int(p.stem.split('_')[-1]) for p in sources}=={32,64,128,256,512,1024,2048,4096,8192,16384,32768},
            'MC sample inventory differs from approved v2 protocol')
    folder=destination/'benchmark';folder.mkdir(exist_ok=True)
    dependencies=[];executions={}
    for path in sources:
        n=int(path.stem.split('_')[-1])
        with path.open() as stream:rows=list(csv.DictReader(stream))
        expected=[(m,str(s),str(p)) for m in ('RANR-AW','No-P2P','No-Prediction') for s in range(11) for p in range(5)]
        require([(r['method'],r['station'],r['probe']) for r in rows]==expected and int(rows[-1]['queue_calls'])==275*n,
                'Native MC keys or full sample count changed')
        target=folder/path.name
        if target.exists():require(digest(target)==digest(path),'Existing canonical MC cache differs')
        else:shutil.copyfile(path,target)
        dependencies.extend([reference(path),reference(target)])
        executions[str(n)]=result['source'] if n==32768 else load(original/'accuracy_registration.json')['source']
    record=dict(kind='approved_MC_v2_native_cache_review',passed=True,source=provenance(),
        scope='native_MC_cache_only_not_gate_transfer',old_gate_adopted=False,original_MC_failure_preserved=True,
        calibration=proof['calibration'],execution_sources_by_samples=executions,
        dependencies=[reference(destination/'certificate.json'),reference(producer/'result_32768.json'),
                      reference(original/'reference_stability.json'),*dependencies])
    write_json(destination/'native_MC_review.json',record)
    return record


def verify_native_calibration_binding(configuration,resources,calibration,method):
    """The path is an executed input; native configuration reports load status.

    configuration.json does not export calibration_file. The actual run_model
    receipt records that parameter and model hash; the immutable native fixture
    asserts successful loading and the original prior/station counts.
    """
    require(resources.get('model')=='tests/native_reviews/RanrCalibrationBinding.gaml'
            and resources.get('model_sha256')==digest(ROOT/'tests/native_reviews/RanrCalibrationBinding.gaml')
            and resources.get('experiment')=='calibration_binding'
            and resources.get('marker')=='RANR_ORIGINAL_CALIBRATION_BINDING_PASS',
            'Actual immutable native calibration-binding fixture required')
    value=resources.get('parameters',{}).get('ranr_calibration_file')
    require(isinstance(value,(tuple,list)) and len(value)==2 and value[0]=='STRING'
            and Path(value[1]).resolve()==Path(calibration).resolve(),'Native binding received different calibration input')
    require(configuration.get('calibration_source')=='GAMA_train'
            and configuration.get('method')==method and configuration.get('calibrating') is False,
            'Native binding did not load original train calibration for the expected method')


def run_native_compatibility(history):
    """New-source finite equivalence and native binding of unchanged calibration."""
    from .validation import run_model
    from .concurrency import ordered_map
    import time
    history=Path(history);destination=ROOT.parent
    parent=history/'physical_fifo_recovery_20261102'
    prior=load(parent/'certificate.json')
    calibration=verify_reference(prior['calibration'])
    if driving_profile():review_driving_source(parent/'source')
    else:review_source(parent/'source')
    verify_native(ROOT/'outputs/gama_ranr/validation.json')
    target=destination/'compatibility'/str(time.time_ns());target.mkdir(parents=True)
    def domain_job(step):
        folder=target/f'domain_{step}';folder.mkdir()
        console=run_model('tests/native_reviews/RanrCalibrationDomain.gaml','calibration_domain_comparison',1,
            'RANR_CALIBRATION_DOMAIN_COMPARISON_PASS',parameters={
                'fixture_calibration':('STRING',str(calibration)),
                'fixture_output':('STRING',str(folder/'observations.json')),'step':('FLOAT',step)},
            resource_output=folder/'resources.json')
        (folder/'console.log').write_text(console)
        original=parent/'domain'/str(step)/'observations.json'
        old,new=load(original),load(folder/'observations.json')
        require(old==new and len(new)==7883,'Calibration-domain numerical outputs changed')
        return dict(original=reference(original),current=reference(folder/'observations.json'),
            resources=reference(folder/'resources.json'),console=reference(folder/'console.log'))
    rows=ordered_map(domain_job,[1,60],2)
    write_json(destination/'domain_equivalence.json',dict(passed=True,source=provenance(),steps=[1,60],
        cases_each_step=7883,results=rows,global_source_equivalence=False,
        dependencies=[r[k] for r in rows for k in ('original','current','resources','console')]))
    mc=target/'mc32';mc.mkdir()
    console=run_model('models/tests/RanrPredictionBenchmark.gaml','ranr_prediction_benchmark',1,
        'RANR_PREDICTION_BENCHMARK_PASS',parameters={'probe_output':('STRING',str(mc/'probes_32.csv')),
            'ranr_calibration_file':('STRING',str(calibration)),'ranr_samples':('INT',32)},
        seed=900001,resource_output=mc/'resources.json')
    (mc/'console.log').write_text(console)
    original=history/'heap8_revalidation_20261027/benchmark/probes_32.csv'
    with original.open() as a,(mc/'probes_32.csv').open() as b:
        left,right=list(csv.DictReader(a)),list(csv.DictReader(b))
    require(left==right and len(left)==165,'Native32-probe differential failed')
    write_json(destination/'mc32_equivalence.json',dict(passed=True,source=provenance(),samples=32,seed=900001,
        original=reference(original),current=reference(mc/'probes_32.csv'),
        dependencies=[reference(p) for p in [original,mc/'probes_32.csv',mc/'resources.json',mc/'console.log']]))
    def binding_job(method):
        folder=target/('binding_'+method);folder.mkdir()
        records=folder/'records'
        console=run_model('tests/native_reviews/RanrCalibrationBinding.gaml','calibration_binding',4,
            'RANR_ORIGINAL_CALIBRATION_BINDING_PASS',parameters={
                'ranr_method':('STRING',method),'ranr_calibration_file':('STRING',str(calibration)),
                'ranr_output':('STRING',str(records))},resource_output=folder/'resources.json')
        (folder/'console.log').write_text(console)
        configuration=records/'configuration.json'
        verify_native_calibration_binding(load(configuration),load(folder/'resources.json'),calibration,method)
        return dict(method=method,configuration=reference(configuration),resources=reference(folder/'resources.json'),
                    console=reference(folder/'console.log'))
    bindings=ordered_map(binding_job,['RANR-AW','No-P2P','No-Prediction','Fixed-Weights'],2)
    write_json(destination/'calibration_binding.json',dict(passed=True,source=provenance(),rows=bindings,
        calibration=reference(calibration),dependencies=[reference(calibration),
            *[r[k] for r in bindings for k in ('configuration','resources','console')]]))
    counts=[]
    for folder in load(calibration)['runs']:
        filename=Path(folder)/'events.csv';partial_replans=0
        with filename.open() as stream:
            for row in csv.DictReader(stream):
                if row['terminal_record']=='replan' and float(row['energy_kwh'])>1e-6:partial_replans+=1
        require(partial_replans==0,'Historical calibration exercises repaired partial replan; applicability review required')
        counts.append(dict(events=reference(filename),partial_replans=partial_replans))
    write_json(destination/'historical_energy_domain.json',dict(passed=True,source=provenance(),rows=counts,
        scope='The repaired delivered-prefix case is absent from immutable historical calibration events',
        dependencies=[r['events'] for r in counts]))
    return target

# The driving repair keeps its native execution checkout immutable. These
# functions review that execution only for explicit orchestration changes;
# predictive, physical-accuracy, optimizer and performance gates never transfer.
DRIVING_REVIEW_FILES={f'src/ranr/gama/{name}.py' for name in
    ('adoption','controller')}


def driving_profile():
    path=ROOT.parent/'registration.json'
    return path.exists() and load(path).get('recovery_profile')=='native_driving_integration'


def driving_execution():
    return ROOT.parent.parent/'road_entry_recovery_20261109'


def review_native_orchestration(parent):
    """Exact simulation/inputs and native class bytes; named Python changes only."""
    import zipfile
    parent=Path(parent).resolve()
    registration=load(parent/'native_registration.json')
    require(registration['source_commit']==DRIVING_COMMIT,'Unexpected driving execution commit')
    for ref in registration['dependencies']:verify_reference(ref)
    old=registration['source'];current=provenance();changed=[]
    require(set(old)==set(current),'Native review source categories changed')
    for category in old:
        if category in ('orchestrator','native_kernel'):continue
        require(old[category]==current[category],'Native execution dependency changed: '+category)
    require(set(old['orchestrator'])==set(current['orchestrator']),'Python source inventory changed')
    for name in old['orchestrator']:
        if old['orchestrator'][name]!=current['orchestrator'][name]:
            require(name in DRIVING_REVIEW_FILES,'Native review exceeded orchestration scope: '+name)
            changed.append(name)
        require(digest(parent/'source'/name)==old['orchestrator'][name],
                'Frozen native Python execution changed: '+name)
    require(set(changed)==DRIVING_REVIEW_FILES,'Incomplete/unexpected driving integration source delta')
    limited={'acceptance.py':{'gui_scope'},'evidence.py':{'verify_native','validate_collection'},
        'calibration_import.py':{'verify_record'},'controller.py':{'check','action','initialize_driving','install_service','main'}}
    def functions(path):
        return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(path.read_text()).body
                if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    for name,allowed in limited.items():
        a=functions(parent/'source/src/ranr/gama'/name);b=functions(ROOT/'src/ranr/gama'/name)
        require(all(a.get(k)==b.get(k) or k in allowed for k in a.keys()|b.keys()),
            'Orchestration repair exceeded reviewed function scope: '+name)
    for ref in old['native_kernel']['artifacts']:verify_reference(ref)
    with zipfile.ZipFile(old['native_kernel']['jar']) as a,zipfile.ZipFile(current['native_kernel']['jar']) as b:
        left={n:a.read(n) for n in a.namelist() if not n.endswith('/')}
        right={n:b.read(n) for n in b.namelist() if not n.endswith('/')}
    require(left==right,'Native operator class contents changed after tested execution')
    for name in ('scripts/java/RanrKernel.java','scripts/java/RanrGamlAdditions.java',
                 'scripts/java/NativeRoadDriving.java','scripts/java/GAMA_TRAFFIC_LICENSE.txt',
                 'scripts/java/GAMA_TRAFFIC_SOURCE.md'):
        require(digest(ROOT/name)==digest(parent/'source'/name),'Native Java implementation changed')
    return dict(execution_registration=reference(parent/'native_registration.json'),
        source_commit=DRIVING_COMMIT,changed_python=sorted(changed),native_classes_equal=True,
        global_source_equivalence=False,scientific_gate_transfer=False)


def verify_frozen_native(parent):
    """Use the immutable execution checkout's own strict native verifier."""
    parent=Path(parent).resolve();source=parent/'source'
    environment={**os.environ,'RANR_WORKSPACE':str(source),'PYTHONPATH':str(source/'src'),
                 'PYTHONDONTWRITEBYTECODE':'1'}
    program=('import json; from pathlib import Path; from ranr.gama.evidence import verify_native; '
        'from ranr.gama.headless import provenance; '
        'p=Path('+repr(str(source/'outputs/gama_ranr/validation.json'))+'); '
        'r=verify_native(p); assert r["source"]==provenance(); '
        'assert r["compile_checked"] and len(r["dependencies"])==112; '
        'f=[json.loads(Path(x["path"]).read_text()) for x in r["dependencies"]]; '
        'q=[x for x in f if x["model"]=="models/tests/RanrFollowingTimeTests.gaml"]; '
        'assert len(q)==5 and {x["parameters"]["step"][1] for x in q}=={1,5,10,30,60}; '
        'assert all(x["marker"]=="RANR_FOLLOWING_TIME_CONSERVATION_PASS" for x in q); '
        'q=[x for x in f if x["model"]=="models/tests/RanrRoadEntryTests.gaml"]; '
        'assert len(q)==5 and {x["parameters"]["step"][1] for x in q}=={1,5,10,30,60}; '
        'assert all(x["marker"]=="RANR_ROAD_ENTRY_TIME_PASS" for x in q); '
        'print("FROZEN_NATIVE112_VERIFIED")')
    result=subprocess.run([sys.executable,'-B','-c',program],cwd=source,env=environment,
        text=True,capture_output=True,timeout=120)
    require(result.returncode==0 and 'FROZEN_NATIVE112_VERIFIED' in result.stdout,
            'Immutable native execution failed verification: '+result.stdout+result.stderr)
    return load(source/'outputs/gama_ranr/validation.json')


def publish_native_review():
    parent=driving_execution();review=review_native_orchestration(parent)
    original=verify_frozen_native(parent)
    proof=dict(kind='native_driving_orchestration_review',passed=True,source=provenance(),
        execution_source=original['source'],review=review,
        original_native_validation=reference(parent/'source/outputs/gama_ranr/validation.json'),
        original_energy_regression=reference(parent/'energy_regression.json'),
        dependencies=[reference(parent/'native_registration.json'),
            reference(parent/'source/outputs/gama_ranr/validation.json'),reference(parent/'energy_regression.json')])
    import hashlib
    identity=hashlib.sha256(json.dumps(provenance(),sort_keys=True,separators=(',',':')).encode()).hexdigest()
    archive=ROOT.parent/'native_reviews'/identity
    transition=archive/'source_review.json'
    if transition.exists():require(load(transition)==proof,'Immutable native source review changed')
    else:write_json(transition,proof)
    record={**original,'kind':'scoped_native_orchestration_review','source':provenance(),
        'execution_source':original['source'],'source_transition':reference(transition),
        'original_native_validation':proof['original_native_validation']}
    verify_native_orchestration_review(record)
    write_json(archive/'native_review.json',record)
    write_json(ROOT/'outputs/gama_ranr/validation.json',record)
    energy=load(parent/'energy_regression.json')
    reviewed_energy={**energy,'source':provenance(),
        'execution_source':energy['source'],'source_transition':reference(transition),
        'dependencies':[*energy['dependencies'],reference(transition)]}
    write_json(archive/'energy_review.json',reviewed_energy)
    write_json(ROOT.parent/'energy_regression.json',reviewed_energy)
    return record


def verify_native_orchestration_review(record):
    proof=load(verify_reference(record['source_transition']))
    require(proof.get('kind')=='native_driving_orchestration_review' and proof.get('passed') is True
        and proof.get('source')==provenance(),'Current native orchestration review required')
    for ref in proof['dependencies']:verify_reference(ref)
    parent=Path(proof['review']['execution_registration']['path']).parent
    require(review_native_orchestration(parent)==proof['review'],'Native orchestration review drift')
    original=verify_frozen_native(parent)
    expected={**original,'kind':'scoped_native_orchestration_review','source':provenance(),
        'execution_source':original['source'],'source_transition':record['source_transition'],
        'original_native_validation':proof['original_native_validation']}
    require(record==expected and record['execution_source']==proof['execution_source'],
        'Native review changed observed results, flags or execution identity')
    return record


def review_driving_source(parent):
    """Limited, authorized prior import; explicitly no distribution equivalence."""
    parent=Path(parent)
    execution=review_native_orchestration(driving_execution())
    protected=['models/main.gaml','models/ranr/Fleet.gaml','models/ranr/Math.gaml',
        'models/ranr/Prediction.gaml','models/ranr/Policy.gaml','models/ranr/Evaluation.gaml',
        'configs/gama/environment.json','configs/gama/objective.json','configs/gama/research.json',
        'configs/gama/calibration.json','src/ranr/gama/training.py',
        'src/ranr/gama/predictive_validation.py','src/ranr/gama/training_time.py',
        'src/ranr/gama/contracts.py']
    # Canonical energy-accounting source is the baseline for this import; older
    # FIFO sources predate the accepted energy ledger fix.
    canonical=ROOT.parent.parent/'canonical/source'
    gui_driving_scope(canonical)
    charging=(ROOT/'models/ChargingService.gaml').read_text()
    call='bool ranr_drive_completed <- ranr_kernel_drive(self);'
    require(charging.count(call)==1 and charging.replace(call,'do drive;')==
        (canonical/'models/ChargingService.gaml').read_text(),'Charging/queue/SOC semantics changed outside native driving call')
    prefix='    private static IMap<String,Object> record('
    current_java=(ROOT/'scripts/java/RanrKernel.java').read_text()
    old_java=(canonical/'scripts/java/RanrKernel.java').read_text()
    require(current_java[current_java.index(prefix):]==old_java[old_java.index(prefix):],
        'Native MC/scheduler implementation changed outside driving integrator')
    operator='''        _operator(S("ranr_kernel_drive"), evstation.ranrkernel.RanrKernel.class.getMethod("drive",SC,msi.gama.metamodel.agent.IAgent.class),
                  null,AI,Boolean.class,F,3,0,0,-13,
                  (scope,args)->evstation.ranrkernel.RanrKernel.drive(scope,(msi.gama.metamodel.agent.IAgent)args[0]),F);

'''
    additions=(ROOT/'scripts/java/RanrGamlAdditions.java').read_text()
    require(additions.count(operator)==1 and additions.replace(operator,'')==
        (canonical/'scripts/java/RanrGamlAdditions.java').read_text(),'Native operator registration changed beyond driving')
    for relative in protected:
        require(digest(ROOT/relative)==digest(canonical/relative),
                'Registered scientific/optimizer semantics changed: '+relative)
    for name,names in {'benchmarking.py':{'_probes','probe_errors','estimator_accuracy','physical_comparison','concurrency_config'},
                       'headless.py':{'parameter_record','load_model'},
                       'pipeline.py':{'benchmark_budget'}}.items():
        rel='src/ranr/gama/'+name
        require(function_ast(ROOT/rel,names)==function_ast(canonical/rel,names),
                'Scientific protocol algorithm changed: '+name)
    return dict(native_execution=execution,protected=[reference(ROOT/p) for p in protected],
        calibration_parent=reference(parent.parent/'certificate.json'),
        mobility_rng='physical_seconds',integrator='native_geometry_with_IDM_reevaluation_at_most_1s',
        empirical_distribution_equivalence=False,requires_new_accuracy_predictive_model_smoke=True)


def verify_driving_repair(path):
    """Supporting repair evidence never substitutes for an accuracy gate."""
    proof=load(path)
    require(proof.get('kind')=='bounded_native_driving_repair_review' and proof.get('source')==provenance()
        and proof.get('passed') is True,'Complete driving repair review required')
    for ref in proof['dependencies']:verify_reference(ref)
    execution=driving_execution();review_native_orchestration(execution)
    required={execution/'native_registration.json',execution/'checks_state.json',
        execution/'diagnostics/following_comparison.json',execution/'road_entry_comparison.json',
        execution/'runtime_traffic_receipt.json'}
    for dt in (10,60):
        folder=execution/f'diagnostics/fleet_{dt}_No-Prediction'
        required.update({folder/'completion.json',folder/'movement_analysis.json',folder/'resources.json',
                         folder/'metrics.json',folder/'registration.json'})
        required.update(p for p in folder.iterdir() if p.is_file())
    require(required<={Path(ref['path']) for ref in proof['dependencies']},
        'Driving repair dependency inventory incomplete')
    checked=load(execution/'checks_state.json')
    require(checked.get('status')=='completed' and checked.get('source_commit')==DRIVING_COMMIT,
        'Native/fleet repair verification is incomplete')
    require({r.get('step_seconds') for r in checked['completed'] if r['stage']=='full_fleet_diagnostic'}=={10,60},
        'Both registered full fleet diagnostic resolutions required')
    finite=load(execution/'diagnostics/following_comparison.json')
    require(finite.get('passed') is True and finite.get('original_1s_bytes_equal_current') is True
        and {r['step_seconds'] for r in finite['rows']}=={1,5,10,30,60}
        and all(r['minimum_gap_m']>0 and r['max_x_delta_to_original_1s']<1e-7
                and r['max_speed_delta_to_original_1s']<1e-7 for r in finite['rows']),
        'Native counterexample repair/equation comparison incomplete')
    for row in finite['rows']:
        verify_reference(row['observations']);verify_reference(row['resources'])
    for dt in (10,60):
        folder=execution/f'diagnostics/fleet_{dt}_No-Prediction'
        from .contracts import validate_configuration,validate_charging_files,validate_physical_records
        baseline=ROOT.parent.parent/f'canonical/benchmark/physical_steps/{dt}/No-Prediction'
        configuration=load(baseline/'manifest.json')['config']
        validate_configuration(load(folder/'configuration.json'),configuration)
        validate_charging_files(folder);validate_physical_records(folder,configuration)
        completion=load(folder/'completion.json')
        require(completion.get('status')=='complete' and completion['finished_min']>=550,
            'Native fleet diagnostic did not finish its physical horizon')
        analysis=load(folder/'movement_analysis.json')
        require(_stationary_motion_review(folder)==analysis['stationary_en_route_at_least_30min'],
            'Fleet motion analysis differs from native observations')
        require(analysis['completion_present'] and analysis['last_simulated_seconds']>=33000
            and not analysis['stationary_en_route_at_least_30min'],
            'Stationary full-fleet counterexample requires further technical investigation')
    expected_authority=ROOT.parent.parent/'timestep_recovery_20261105/authorization_20261106.json'
    require(proof['limited_authorization']==reference(expected_authority),'Calibration authority lineage changed')
    road=load(execution/'road_entry_comparison.json')
    require(road.get('kind')=='finite_native_road_entry_repair_comparison'
        and road.get('passed') is True and {x['step_seconds'] for x in road['rows']}=={1,5,10,30,60},
        'Complete native road-entry counterexample repair required')
    for row in road['rows']:
        observed=load(verify_reference(row['current']))
        verify_reference(row['resources'])
        require(observed['seconds']==60.0 and observed['index']==1
            and abs(observed['x']-527.85423875)<3.0 and 7.0<observed['speed']<9.0,
            'Road-entry physical counterexample persists')
    traffic=load(execution/'runtime_traffic_receipt.json')
    verify_reference(traffic['traffic_jar'])
    require(traffic['traffic_jar'] in proof['dependencies'],'Native traffic bundle identity missing')
    authorization=load(verify_reference(proof['limited_authorization']))
    require(authorization.get('kind')=='limited_calibration_rng_evaluation_authorization'
        and authorization.get('raw_data_change') is False and authorization.get('calibration_values_change') is False,
        'Limited calibration evaluation authority required')
    return proof


def gui_driving_scope(original):
    """Exact unchanged rendering/population text around the two reviewed deltas."""
    original=Path(original)
    current=(ROOT/'models/Mobility.gaml').read_text()
    old=(original/'models/Mobility.gaml').read_text()
    require(current.count('int(round(time))*31+draw')==3 and
        current.count('bool ranr_drive_completed <- ranr_kernel_drive(self);')==1,
        'Unexpected Mobility integration delta')
    restored=current.replace('int(round(time))*31+draw','cycle*31+draw').replace(
        'bool ranr_drive_completed <- ranr_kernel_drive(self);','do drive;')
    require(restored==old,'GUI/population scope changed outside reviewed RNG/driving calls')
    return [reference(ROOT/'models/Mobility.gaml'),reference(original/'models/Mobility.gaml')]


def _stationary_motion_review(folder):
    """Recompute the diagnostic screen; never trust a cleared blocker boolean."""
    import math
    folder=Path(folder);history={};maxima={}
    snapshots=sorted((p for p in folder.glob('movement_*.json') if p.stem.split('_')[-1].isdigit()),key=lambda p:int(p.stem.split('_')[-1]))
    require([int(p.stem.split('_')[-1]) for p in snapshots]==list(range(0,33001,600)),
        'Full native trajectory snapshot horizon/inventory required')
    for path in snapshots:
        snapshot=load(path);at=snapshot['time_seconds']
        require(at==int(path.stem.split('_')[-1]) and len(snapshot['rows'])==snapshot['ev_count'],
            'Native motion snapshot count/time mismatch')
        identities=[str(row['id']) for row in snapshot['rows']]
        require(len(identities)==len(set(identities)),'Duplicate vehicle identity in motion snapshot')
        for row in snapshot['rows']:
            require(all(math.isfinite(row[k]) for k in ('x','y','metres','soc')),'Nonfinite native vehicle state')
            key=str(row['id']);prior=history.get(key);start=at
            if prior and row['active'] and prior['row']['active'] and row['session']==prior['row']['session']=='en_route' and row['request']==prior['row']['request'] and math.hypot(row['x']-prior['row']['x'],row['y']-prior['row']['y'])<0.01 and abs(row['metres']-prior['row']['metres'])<0.01:
                start=prior['start']
            duration=at-start
            if duration>maxima.get(key,{}).get('seconds',0):
                maxima[key]=dict(seconds=duration,first_seconds=start,last_seconds=at,row=row)
            history[key]=dict(start=start,row=row)
    return sorted([v for v in maxima.values() if v['seconds']>=1800],key=lambda x:-x['seconds'])
