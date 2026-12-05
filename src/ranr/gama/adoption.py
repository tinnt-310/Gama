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
    if proof.get('kind')==CLOCK_KIND:return verify_clock_certificate(proof,calibration_path)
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
    if clock_profile():return certify_clock(history)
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


def run_native_compatibility(history,workers=2):
    """New-source finite equivalence and native binding of unchanged calibration."""
    if pressure_profile():return pressure_compatibility(history,workers)
    if energy_profile():return run_energy_compatibility(history,workers)
    from .validation import run_model
    from .concurrency import ordered_map
    import time
    history=Path(history);destination=ROOT.parent
    parent=history/'physical_fifo_recovery_20261102'
    prior=load(parent/'certificate.json')
    calibration=verify_reference(prior['calibration'])
    if clock_profile():review_clock_source()
    elif driving_profile():review_driving_source(parent/'source')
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
    rows=ordered_map(domain_job,[1,60],workers)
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
                'ranr_output':('STRING',str(records)),**({'ranr_coupled_physics':('BOOL',True),'ranr_physical_substep':('FLOAT',1.0)} if clock_profile() else {})},resource_output=folder/'resources.json')
        (folder/'console.log').write_text(console)
        configuration=records/'configuration.json'
        verify_native_calibration_binding(load(configuration),load(folder/'resources.json'),calibration,method)
        return dict(method=method,configuration=reference(configuration),resources=reference(folder/'resources.json'),
                    console=reference(folder/'console.log'))
    bindings=ordered_map(binding_job,['RANR-AW','No-P2P','No-Prediction','Fixed-Weights'],workers)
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

# Controlled research profile. This imports immutable priors only, never a MODEL,
# optimizer checkpoint, training permission, or empirical distribution claim.
CLOCK_KIND='scoped_coupled_clock_prior_import'
CLOCK_NATIVE_KIND='scoped_clock_verifier_review'
CLOCK_SCOPE=dict(calibration_import_only=True,calibration_values_unchanged=True,
    historical_bytes_unchanged=True,global_source_equivalence=False,
    scientific_gate_transfer=False,optimizer_checkpoint_transfer=False,
    empirical_distribution_equivalence_claimed=False,
    requires_new_native_accuracy_predictive_model_smoke=True,
    physical_substep_max_seconds=1,production_target_seconds=60,
    policy_clock='world_tick',p2p_clock='world_tick_epoch',RNG_mapping_unchanged=True,
    reference_max_samples=32768,candidate_max_samples=8192,
    canonical_integration_authorized=False,official_training_authorized=False)
CLOCK_REVIEW_FILES={f'src/ranr/gama/{name}.py' for name in
    ('adoption','calibration_import','evidence','controller')}


def clock_profile():
    p=ROOT.parent/'clock_research_registration.json'
    return p.exists() and load(p).get('kind')=='registered_coupled_clock_research_review'


def clock_registration():
    reg=load(ROOT.parent/'clock_research_registration.json')
    require(reg.get('kind')=='registered_coupled_clock_research_review'
        and reg.get('frozen') is True and reg.get('source')==provenance()
        and Path(reg['source_checkout']).resolve()==ROOT.resolve(),
        'Frozen current-source clock research registration required')
    require(subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip()==reg['source_commit']
        and not subprocess.check_output(['git','-C',str(ROOT),'status','--porcelain'],text=True).strip(),
        'Registered clock reviewer checkout/commit changed')
    require(reg['resource_policy']==dict(task_hours=72,service_seconds=14400,
        max_total_JVMs=2,heap_MiB=8192,MemoryMax_GiB=24,CPU_affinity=[4,5,6,7],Restart='no'),
        'Clock research resource policy changed')
    authorization=load(verify_reference(reg['authorization']))
    require(authorization.get('kind')=='user_conditional_experimental_physical_clock_authorization'
        and authorization.get('world_steps')==[1,5,10,30,60]
        and authorization.get('physical_substep_max_seconds')==1
        and authorization.get('production_target_seconds')==60
        and authorization.get('canonical_adopted') is False
        and authorization.get('official_training_authorized') is False,
        'Conditional experimental authorization required; canonical/training forbidden')
    verify_reference(reg['user_task']);verify_reference(reg['task_budget'])
    for ref in authorization['protected']:verify_reference(ref)
    for ref in reg['protected']:verify_reference(ref)
    budget=load(verify_reference(reg['task_budget']))
    require(budget['deadline_epoch']-budget['started_at']==72*3600,'Original total task budget required')
    return reg


def review_clock_source():
    """Only verifier/orchestration changes after the frozen physics execution."""
    if pressure_profile():return pressure_source_review()
    if energy_profile():return review_energy_source()
    reg=clock_registration();execution=Path(reg['execution_root']);before=execution/'source'
    original=load(verify_reference(reg['execution_registration']));old=original['source'];now=provenance()
    for ref in original['protected']+original['artifacts']:verify_reference(ref)
    require(original['source_commit']==reg['execution_commit'],'Physics execution commit changed')
    require(set(old)==set(now),'Clock source category inventory changed')
    for category in old:
        if category not in ('orchestrator','native_kernel'):
            require(old[category]==now[category],'Physics/input/runtime changed: '+category)
    require(set(old['orchestrator'])==set(now['orchestrator']),'Python module inventory changed')
    changed=[]
    for name,value in old['orchestrator'].items():
        require(digest(before/name)==value,'Frozen physics execution changed: '+name)
        if value!=now['orchestrator'][name]:
            require(name in CLOCK_REVIEW_FILES,'Clock metadata review exceeded scope: '+name)
            changed.append(name)
    require(set(changed)==CLOCK_REVIEW_FILES,'Incomplete/unexpected clock verifier transition')
    allowed={'adoption.py':{'verify_certificate','certify','run_native_compatibility'},
        'calibration_import.py':{'verify_record'},'evidence.py':{'verify_native','validate_collection'},
        'controller.py':{'main'}}
    def functions(path):
        return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(path.read_text()).body
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    for name,names in allowed.items():
        a,b=functions(before/'src/ranr/gama'/name),functions(ROOT/'src/ranr/gama'/name)
        require(all(a[k]==b.get(k) or k in names for k in a),
            'Existing function changed outside clock review: '+name)
        def module_state(path):
            tree=ast.parse(path.read_text());nodes=[]
            for node in tree.body:
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):continue
                if isinstance(node,ast.Assign) and all(isinstance(t,ast.Name) and t.id.startswith('CLOCK_') for t in node.targets):continue
                nodes.append(node)
            return ast.dump(ast.Module(body=nodes,type_ignores=[]),include_attributes=False)
        require(module_state(before/'src/ranr/gama'/name)==module_state(ROOT/'src/ranr/gama'/name),
            'Existing module constants/imports changed outside clock profile: '+name)
    require(old['native_kernel']['sha256']==now['native_kernel']['sha256'],
        'Compiled native bundle changed after physics execution')
    require(Path(old['native_kernel']['jar']).read_bytes()==Path(now['native_kernel']['jar']).read_bytes(),
        'Native bundle bytes changed')
    for ref in old['native_kernel']['artifacts']:verify_reference(ref)
    for name in ('RanrKernel.java','RanrGamlAdditions.java','NativeRoadDriving.java','NativeMobil.java'):
        require(digest(ROOT/'scripts/java'/name)==digest(before/'scripts/java'/name),
            'Native Java changed: '+name)
    # Original MC/FIFO bodies are separate from physical driving. Require exact
    # unchanged conditional algorithms before adopting any native MC cache.
    canonical=Path(reg['history_root'])/'canonical/source'
    prefix='    private static IMap<String,Object> record('
    a=(ROOT/'scripts/java/RanrKernel.java').read_text();b=(canonical/'scripts/java/RanrKernel.java').read_text()
    require(a[a.index(prefix):]==b[b.index(prefix):],'Native MC/FIFO implementation changed')
    for path in ('models/ranr/Math.gaml','models/ranr/Policy.gaml','models/ranr/Prediction.gaml',
        'configs/gama/environment.json','configs/gama/objective.json','configs/gama/research.json',
        'configs/gama/calibration.json','src/ranr/gama/training.py'):
        require(digest(ROOT/path)==digest(canonical/path),'Scientific/optimizer definition changed: '+path)
    # The pre-existing experimental contract adds strict clock identity checks.
    # Require every scientific contract body and the remainder of configuration
    # validation to stay identical to the historical canonical implementation.
    a=ast.parse((ROOT/'src/ranr/gama/contracts.py').read_text())
    b=ast.parse((canonical/'src/ranr/gama/contracts.py').read_text())
    expected=ast.parse('''if config.get("coupled_physics", False):
        expected_clock = {"coupled_physics": True, "physical_substep_seconds": config["physical_substep_seconds"], "decision_clock": "world_tick", "p2p_clock": "world_tick_epoch", "event_clock": "physical_boundary"}
        if any(actual.get(k) != v for k, v in expected_clock.items()):
            raise ValueError("Physical clock identity mismatch")''').body[0]
    current_fn=next(n for n in a.body if isinstance(n,ast.FunctionDef) and n.name=='validate_configuration')
    old_fn=next(n for n in b.body if isinstance(n,ast.FunctionDef) and n.name=='validate_configuration')
    require(ast.dump(current_fn.body[1],include_attributes=False)==ast.dump(expected,include_attributes=False),
        'Experimental clock identity guard changed')
    current_fn.body=current_fn.body[2:];old_fn.body=old_fn.body[1:]
    require(ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False),
        'Scientific contracts changed beyond strict experimental clock identity guard')
    return dict(kind='exact_clock_verifier_source_review',execution_registration=reg['execution_registration'],
        changed_python=sorted(changed),physics_GAML_equal=True,native_bundle_bytes_equal=True,
        MC_FIFO_body_equal=True,global_source_equivalence=False,scientific_gate_transfer=False,
        files=[dict(current=reference(ROOT/p),executed=reference(before/p)) for p in sorted(changed)])


def clock_frozen_statement(statement,source_root=None):
    reg=clock_registration();before=Path(reg['execution_root'])/'source'
    if source_root is not None:
        execution=load(verify_reference(reg['execution_registration']))
        c3=Path(execution['controlled_motion_execution_source']['native_kernel']['artifacts'][0]['path']).parents[2]
        require(Path(source_root).resolve()==c3.resolve(),'Unregistered historical execution checkout')
        before=c3
    env={**os.environ,'RANR_WORKSPACE':str(before),'PYTHONPATH':str(before/'src'),
        'PYTHONDONTWRITEBYTECODE':'1'}
    result=subprocess.run([sys.executable,'-B','-c',statement],cwd=before,env=env,
        text=True,capture_output=True,timeout=300)
    require(result.returncode==0,'Frozen native/F04 verifier rejected evidence: '+result.stdout+result.stderr)
    return result.stdout


def verify_clock_execution():
    if energy_profile():return energy_execution()
    """Verify immutable physics gates with their actual execution checkout."""
    reg=clock_registration();a=Path(reg['validation_root']);execution=Path(reg['execution_root'])
    proof=load(execution/'source/outputs/gama_ranr/validation.json')
    require(proof.get('passed') is True and proof['source']==load(verify_reference(reg['execution_registration']))['source'],
        'Completed original physical source validation required')
    statement=('from pathlib import Path; from ranr.gama.evidence import verify_native; '
        'from ranr.gama.headless import checked_result,provenance; '
        'p=Path('+repr(str(execution/'source/outputs/gama_ranr/validation.json'))+'); '
        'v=verify_native(p); assert v["compile_checked"] and len(v["dependencies"])==182; '
        'a=Path('+repr(str(a))+'); import json; '
        'f=json.loads((a/"F04_results.json").read_text()); assert f["status"]=="PASS" and len(f["runs"])==8; '
        '[(checked_result(Path(x["manifest"]["path"]).parent,{"source":provenance()},validate_raw=True)) for x in f["runs"]]; '
        'print("FROZEN_CLOCK_NATIVE_AND_F04_VERIFIED")')
    require('FROZEN_CLOCK_NATIVE_AND_F04_VERIFIED' in clock_frozen_statement(statement),
        'Original compiled physics/F04 verification incomplete')
    f04=load(a/'F04_results.json')
    require({(row['method'],row['step_seconds']) for row in f04['runs']}==
        {(method,step) for method in ('RANR-AW','No-P2P','No-Prediction','Fixed-Weights') for step in (1,60)},
        'Eight distinct registered F04 method/step cases required')
    for row in f04['runs']:
        manifest=load(verify_reference(row['manifest']));verify_reference(row['F04'])
        config=manifest['config'];metrics=load(Path(row['manifest']['path']).parent/'metrics.json')
        require(config['method']==row['method'] and config['step_seconds']==row['step_seconds']
            and config['seed']==49033 and config['warmup_minutes']==0
            and config['measure_minutes']==180 and config['deadline_minutes']==360
            and config['private_evs']==2 and config['electric_taxis']==2 and config['background_cars']==0
            and config['samples']==1 and config['coupled_physics'] is True,
            'F04 fixture input scope changed')
        require(metrics['measurement_intent_count']>0 and metrics['delivered_kwh']>0,
            'F04 fixture lacks actual demand/delivery')
    micro=load(a/'microfixture_results.json');require(micro['status']=='PASS' and len(micro['groups'])==13,'65 native micro cases required')
    for group in micro['groups']:
        require(group['passed'] is True and group['max_error']<=1e-7 and len(group['rows'])==5,
            'Micro fixture equivalence incomplete')
        for row in group['rows']:verify_reference(row['raw'])
    full=load(a/'full_fleet_comparison.json');require(full['status']=='PASS'
        and full['registered_steps']==[1,5,10,30,60] and len(full['rows'])==5
        and {x['step_seconds'] for x in full['rows']}=={1,5,10,30,60},
        'Complete controlled motion grid required')
    review=load(verify_reference(full['scope_review']))
    require(review['kind']=='unchanged_controlled_motion_context_review'
        and review['historical_execution_preserved'] is True and review['global_source_equivalence'] is False,
        'Explicit unchanged-context motion review required')
    registration=load(execution/'attempts/02/test_manifest.json');parent=Path(registration['controlled_motion_dependencies'][0]['path']).parent
    for ref in registration['controlled_motion_dependencies']:verify_reference(ref)
    arm=registration['activity_arm_block'];source=execution/'source'
    # Derive the old source from the sealed execution registration, not a guessed
    # neighboring path. The first dependency is its immutable attempt manifest.
    original=Path(registration['controlled_motion_execution_source']['native_kernel']['artifacts'][0]['path']).parents[2]
    old_native=original/'outputs/gama_ranr/validation.json'
    historical_statement=('from pathlib import Path; from ranr.gama.evidence import verify_native; '
        'from ranr.gama.headless import provenance; p=Path('+repr(str(old_native))+'); '
        'v=verify_native(p); assert v["source"]==provenance() and v["compile_checked"] and len(v["dependencies"])==177; '
        'print("FROZEN_C3_NATIVE177_VERIFIED")')
    require('FROZEN_C3_NATIVE177_VERIFIED' in clock_frozen_statement(historical_statement,original),
        'Original controlled-motion source native suite no longer verifies')
    current=(source/'models/ChargingService.gaml').read_text()
    require(current.count(arm)==1 and current.replace(arm,'')==(original/'models/ChargingService.gaml').read_text(),
        'Historical motion review changed beyond disabled activity arming')
    require((source/'models/tests/RanrPhysicalClockFullFleetProbe.gaml').read_bytes()==
        (original/'models/tests/RanrPhysicalClockFullFleetProbe.gaml').read_bytes(),
        'Controlled native fixture changed')
    require('if is_ev { elecar(self).activity_schedule <- []; }' in
        (source/'models/tests/RanrPhysicalClockFullFleetProbe.gaml').read_text(),
        'Controlled fixture no longer disables changed activity opportunity')
    for row in full['rows']:
        comp=load(verify_reference(row['comparison']));receipt=load(verify_reference(row['native_resources']))
        require(comp['passed'] and comp['frames_compared']==121 and comp['matched_vehicle_samples']==568700
            and not comp['missing_or_unmatched'] and comp['collisions']['candidate_pair_samples']==0,
            'Controlled motion grid lost vehicles or has physical divergence/overlap')
        require(receipt['seed']==900101 and all(x['exit_code']==0 for x in receipt['resources']),
            'Controlled native execution was not successful')
        require(receipt['model']=='models/tests/RanrPhysicalClockFullFleetProbe.gaml'
            and receipt['experiment']=='physical_clock_full_fleet'
            and receipt['model_sha256']==digest(source/'models/tests/RanrPhysicalClockFullFleetProbe.gaml')
            and receipt['parameters']['step'][1]==row['step_seconds']
            and receipt['steps']==int(120/row['step_seconds'])+1,
            'Controlled native fixture/grid identity changed')
        require(digest(Path(receipt['parameters']['fixture_trajectory'][1]))==comp['candidate_sha256'],
            'Historical controlled trajectory changed')
    fresh=load(verify_reference(review['comparison']));require(fresh['passed'] and review['trajectory_exact']
        and review['rng_usage_exact'],'New-source60s did not reproduce proven unchanged motion context')
    fresh_receipt=load(verify_reference(review['current_native_60']))
    fresh_trace=Path(fresh_receipt['parameters']['fixture_trajectory'][1])
    first_receipt=load(verify_reference(full['rows'][0]['native_resources']))
    first_trace=Path(first_receipt['parameters']['fixture_trajectory'][1])
    last_receipt=load(verify_reference(full['rows'][-1]['native_resources']))
    last_trace=Path(last_receipt['parameters']['fixture_trajectory'][1])
    require(digest(fresh_trace)==fresh['candidate_sha256'] and digest(first_trace)==fresh['reference_sha256']
        and fresh_trace.read_bytes()==last_trace.read_bytes()
        and Path(str(fresh_trace)+'.rng.csv').read_bytes()==Path(str(last_trace)+'.rng.csv').read_bytes(),
        'Scoped fresh60 trace/RNG evidence changed')
    repeat=load(a/'repeatability_results.json');require(repeat['status']=='PASS' and repeat['trajectory_exact']
        and repeat['rng_usage_exact'],'New-source repeat60s is incomplete')
    repeat_comparison=load(verify_reference(repeat['comparison']))
    repeated=a/'full_fleet/repeat_60/trajectory.csv'
    require(repeat_comparison['passed'] and digest(fresh_trace)==repeat_comparison['reference_sha256']
        and digest(repeated)==repeat_comparison['candidate_sha256'] and fresh_trace.read_bytes()==repeated.read_bytes()
        and Path(str(fresh_trace)+'.rng.csv').read_bytes()==Path(str(repeated)+'.rng.csv').read_bytes(),
        'New-source exact repeat trajectory/RNG check failed')
    deps=[reference(execution/'source/outputs/gama_ranr/validation.json'),
        reference(a/'microfixture_results.json'),reference(a/'full_fleet_comparison.json'),
        reference(a/'controlled_motion_scope_review.json'),reference(a/'repeatability_results.json'),
        reference(a/'F04_results.json'),*registration['controlled_motion_dependencies']]
    return dict(native=proof,dependencies=deps,execution_source=proof['source'])


def publish_clock_native_review():
    if pressure_profile():return pressure_publish_native_review()
    if energy_profile():return publish_energy_native_review()
    review=review_clock_source();executed=verify_clock_execution();destination=ROOT.parent
    transition=dict(kind='clock_verifier_orchestration_review',passed=True,source=provenance(),
        source_review=review,execution_source=executed['execution_source'],dependencies=executed['dependencies'])
    write_json(destination/'clock_source_review.json',transition)
    original=executed['native']
    record={**original,'kind':CLOCK_NATIVE_KIND,'source':provenance(),
        'execution_source':original['source'],'source_transition':reference(destination/'clock_source_review.json'),
        'original_native_validation':executed['dependencies'][0]}
    verify_clock_native_review(record);write_json(ROOT/'outputs/gama_ranr/validation.json',record)
    return record


def verify_clock_native_review(record):
    if record.get('repair_profile')==PRESSURE_PROFILE:return pressure_verify_native_review(record)
    if record.get('repair_profile')==ENERGY_PROFILE:return verify_energy_native_review(record)
    require(record.get('kind')==CLOCK_NATIVE_KIND and record.get('source')==provenance(),
        'Current-source clock native review required')
    transition=load(verify_reference(record['source_transition']))
    require(transition.get('kind')=='clock_verifier_orchestration_review' and transition.get('passed') is True
        and transition.get('source')==provenance() and transition['source_review']==review_clock_source(),
        'Clock source review drift')
    for ref in transition['dependencies']:verify_reference(ref)
    executed=verify_clock_execution();original=executed['native']
    expected={**original,'kind':CLOCK_NATIVE_KIND,'source':provenance(),
        'execution_source':original['source'],'source_transition':record['source_transition'],
        'original_native_validation':executed['dependencies'][0]}
    require(record==expected,'Native review changed execution results/flags/identity')
    return record


def certify_clock(history):
    if pressure_profile():return pressure_certify(history)
    if energy_profile():return certify_energy_clock(history)
    destination=ROOT.parent;parent=Path(history)/'physical_fifo_recovery_20261102'
    prior=load(parent/'certificate.json');executed=verify_clock_execution()
    proof=dict(kind=CLOCK_KIND,passed=True,source=provenance(),scope=CLOCK_SCOPE,
        source_review=review_clock_source(),parent_checkout=str(parent/'source'),
        parent_certificate=reference(parent/'certificate.json'),calibration=prior['calibration'],runs=prior['runs'],
        historical_verification=reference(destination/'historical_verification.json'),
        native_validation=reference(ROOT/'outputs/gama_ranr/validation.json'),
        physics_execution_dependencies=executed['dependencies'],
        energy_regression=reference(Path(clock_registration()['execution_root'])/'energy_regression.json'),
        domain_equivalence=reference(destination/'domain_equivalence.json'),
        mc_equivalence=reference(destination/'mc32_equivalence.json'),binding=reference(destination/'calibration_binding.json'),
        energy_domain=reference(destination/'historical_energy_domain.json'))
    proof['dependencies']=[proof[k] for k in ('parent_certificate','calibration','historical_verification',
        'native_validation','energy_regression','domain_equivalence','mc_equivalence','binding','energy_domain')]
    proof['dependencies']+=executed['dependencies']
    verify_clock_certificate(proof,Path(proof['calibration']['path']))
    write_json(destination/'certificate.json',proof)
    write_json(destination/'compatibility_acceptance.json',dict(kind='scoped_clock_prior_compatibility',
        passed=True,source=provenance(),scope=CLOCK_SCOPE,dependencies=[reference(destination/'certificate.json')]))
    return proof


def verify_clock_certificate(proof,calibration_path=None):
    if proof.get('repair_profile')==PRESSURE_PROFILE:return pressure_verify_certificate(proof,calibration_path)
    if proof.get('repair_profile')==ENERGY_PROFILE:return verify_energy_certificate(proof,calibration_path)
    require(proof.get('kind')==CLOCK_KIND and proof.get('passed') is True
        and proof.get('source')==provenance() and proof.get('scope')==CLOCK_SCOPE,
        'Current-source limited clock prior certificate required')
    require(proof['source_review']==review_clock_source(),'Clock certificate source scope changed')
    for ref in proof['dependencies']:verify_reference(ref)
    calibration=verify_reference(proof['calibration'])
    if calibration_path is not None:require(Path(calibration_path).resolve()==calibration.resolve(),'Calibration path changed')
    require(digest(calibration)=='c7056b7177116b4a21203f6fb401d893187c85efeb64df31a2aabc121d82d878',
        'Immutable calibration v5 required')
    historical=load(verify_reference(proof['historical_verification']))
    require(historical.get('passed') is True and historical['certificate']==proof['parent_certificate'],
        'Frozen historical certificate verification missing')
    for ref in historical['dependencies']:verify_reference(ref)
    verify_clock_native_review(load(verify_reference(proof['native_validation'])))
    domain=read_evidence(verify_reference(proof['domain_equivalence']))
    require(domain['steps']==[1,60] and domain['cases_each_step']==7883,'Finite calibration domain incomplete')
    for row in domain['results']:
        require(load(verify_reference(row['original']))==load(verify_reference(row['current'])),
            'Conditional calibration-domain outputs changed')
    mc=read_evidence(verify_reference(proof['mc_equivalence']))
    with verify_reference(mc['original']).open() as a,verify_reference(mc['current']).open() as b:
        left,right=list(csv.DictReader(a)),list(csv.DictReader(b))
    require(mc['samples']==32 and mc['seed']==900001 and len(left)==165 and left==right,
        'Current-source native MC differential failed')
    binding=read_evidence(verify_reference(proof['binding']))
    require(len(binding['rows'])==4 and {x['method'] for x in binding['rows']}==
        {'RANR-AW','No-P2P','No-Prediction','Fixed-Weights'},'Four native calibration bindings required')
    for row in binding['rows']:
        actual=load(verify_reference(row['configuration']));resources=load(verify_reference(row['resources']))
        verify_native_calibration_binding(actual,resources,calibration,row['method'])
        require(actual.get('coupled_physics') is True and actual.get('physical_substep_seconds')==1
            and actual.get('decision_clock')=='world_tick' and actual.get('p2p_clock')=='world_tick_epoch',
            'Binding did not exercise registered coupled clock')
    energy=load(verify_reference(proof['energy_regression']))
    require(energy.get('passed') is True and energy['registered_timesteps']==[1,5,10,30,60]
        and energy['cases']==25,'Complete native energy matrix required')
    require(energy['source']==load(verify_reference(proof['native_validation']))['execution_source'],
        'Energy evidence changed physical execution identity')
    for ref in energy.get('dependencies',[]):verify_reference(ref)
    old_energy=read_evidence(verify_reference(proof['energy_domain']))
    require(len(old_energy['rows'])==3 and all(x['partial_replans']==0 for x in old_energy['rows']),
        'Historical delivered-prefix domain changed')
    require(load(calibration)['runs']==proof['runs'],'Historical calibration inventory changed')
    for folder,sha in proof['runs'].items():require(digest(Path(folder)/'manifest.json')==sha,'Historical manifest changed')
    return proof


# Scoped experimental SOC-event repair. No canonical, MODEL, training or
# empirical distribution-equivalence authority is supplied by this profile.
ENERGY_PROFILE='physical_soc_need_event_v1'
ENERGY_REVIEW_FILES={f'src/ranr/gama/{n}.py' for n in ('adoption','evidence','controller')}
ENERGY_PHYSICAL_COMMIT='7f487d78a34861abc531b1bd751a735850a22e41'
ENERGY_NATIVE_COMMIT='6f6cc873317cc6d28b3ecbba7621e0104f91ae94'


def energy_profile():
    path=ROOT.parent/'clock_research_registration.json'
    return path.exists() and load(path).get('repair_profile')==ENERGY_PROFILE


def review_energy_source():
    reg=clock_registration();current=provenance();native=load(verify_reference(reg['energy_native_validation']))
    require(reg.get('repair_profile')==ENERGY_PROFILE,'Wrong SOC-event experimental profile')
    require(native.get('passed') is True and native.get('compile_checked') is True
        and len(native['dependencies'])==182,'Full compiled native execution required')
    executed=native['source']
    require(set(executed)==set(current),'Native source category inventory changed')
    changes={}
    for category in executed:
        if category!='orchestrator':
            require(executed[category]==current[category],'Compiled physical/runtime dependency changed: '+category)
            continue
        require(set(executed[category])==set(current[category]),'Orchestrator module inventory changed')
        for path,old in executed[category].items():
            if old!=current[category][path]:
                require(path in ENERGY_REVIEW_FILES,'Native metadata scope exceeded: '+path)
                changes[path]=dict(old=old,new=current[category][path])
    require(set(changes)==ENERGY_REVIEW_FILES,'Incomplete SOC-event metadata review')
    # Current physical implementation is exactly the already tested repair;
    # this metadata profile cannot authorize additional source changes.
    for path in ('models/ranr/Fleet.gaml','models/ranr/Runtime.gaml'):
        expected=subprocess.check_output(['git','-C',str(ROOT),'show',ENERGY_PHYSICAL_COMMIT+':'+path])
        require((ROOT/path).read_bytes()==expected,'Physical repair differs from reviewed native implementation: '+path)
    parent=Path(reg['energy_parent_checkout']);prior=load(verify_reference(reg['energy_parent_certificate']))
    require(prior['scope']==CLOCK_SCOPE and prior['calibration']['sha256']==
        'c7056b7177116b4a21203f6fb401d893187c85efeb64df31a2aabc121d82d878','Original clock prior scope changed')
    old=prior['source'];physical_deltas=[]
    for category in old:
        if category in ('native_kernel','orchestrator','gaml'):continue
        require(old[category]==current[category],'Scientific/runtime/data input changed: '+category)
    for path,value in old['gaml'].items():
        require(digest(parent/path)==value,'Historical GAML changed: '+path)
        if value!=current['gaml'].get(path) and not path.startswith('models/tests/'):
            physical_deltas.append(path)
    require(set(physical_deltas)=={'models/ranr/Fleet.gaml','models/ranr/Runtime.gaml'},'Unexpected production GAML delta')
    for path,value in old['orchestrator'].items():
        if path not in ENERGY_REVIEW_FILES:
            require(value==current['orchestrator'][path],'Algorithm/validator/launcher changed: '+path)
    bundle_review=energy_kernel_content_review(old['native_kernel'])
    for path in ('RanrKernel.java','RanrGamlAdditions.java','NativeRoadDriving.java','NativeMobil.java'):
        require((ROOT/'scripts/java'/path).read_bytes()==(parent/'scripts/java'/path).read_bytes(),'Native Java changed: '+path)
    for item in reg['energy_repair_evidence']:verify_reference(item)
    repair=load(verify_reference(reg['energy_event_summary']))
    require(len(repair['jobs'])==55 and all(x['status']=='DIAGNOSTIC_PASS' and x['contract']['passed']
        for x in repair['jobs']),'Physical energy-event repair diagnostics incomplete')
    for job in repair['jobs']:
        result=load(verify_reference(job['result']))
        for item in result['artifacts']:verify_reference(item)
    audit=load(verify_reference(reg['energy_independent_audit']))
    require(audit['status']=='PASS' and audit['checked_native_energy_cases']==49 and audit['no_interpolation'] is True,
        'Independent native SOC/intent audit missing')
    return dict(kind='exact_SOC_event_repair_and_metadata_review',native_execution_source=executed,
        metadata_changes=changes,physical_commit=ENERGY_PHYSICAL_COMMIT,production_changes=sorted(physical_deltas),
        calibration_values_unchanged=True,RNG_mapping_unchanged=True,policy_clock='world_tick',p2p_clock='world_tick_epoch',
        global_source_equivalence=False,native_bundle_payload_review=bundle_review)


def energy_execution():
    reg=clock_registration();review=review_energy_source()
    original=load(verify_reference(reg['energy_native_validation']))
    from .evidence import verify_native_fixtures
    verify_native_fixtures(original,original['source'],energy_python_review(original['source']))
    require(original['source']==review['native_execution_source'],'Native execution identity changed')
    for key in ('energy_regression','controlled_fleet','repeatability','microfixtures'):
        record=load(verify_reference(reg[key]))
        require(record.get('status')=='PASS' or record.get('passed') is True,'Required native prerequisite failed: '+key)
        recorded=record['source'];current=provenance()
        require(all(recorded[k]==current[k] for k in current if k!='orchestrator') and
            all(recorded['orchestrator'][k]==current['orchestrator'][k] for k in current['orchestrator'] if k not in ENERGY_REVIEW_FILES),
            'Physical prerequisite dependency changed: '+key)
    fleet=load(verify_reference(reg['controlled_fleet']))
    require(fleet['registered_steps']==[1,5,10,30,60] and fleet['vehicle_count']==4700
        and fleet['horizon_seconds']==120 and len(fleet['rows'])==5,'Complete controlled fleet matrix required')
    for row in fleet['rows']:
        require(row['passed'] is True,'Controlled full fleet did not pass')
        for name in ('comparison','resources','native_result','independent_clock'):verify_reference(row[name])
        comp=load(verify_reference(row['comparison']));audit=load(verify_reference(row['independent_clock']))
        require(comp['passed'] and audit['passed'],'Controlled fleet numeric/clock acceptance changed')
    energy=load(verify_reference(reg['energy_regression']))
    require(energy['cases']==25 and energy['registered_timesteps']==[1,5,10,30,60],
        'Complete native energy regression matrix required')
    for item in energy['dependencies']:verify_reference(item)
    micro=load(verify_reference(reg['microfixtures']))
    require(micro['tolerance']==1e-7 and len(micro['groups'])==13 and all(
        x['passed'] is True and x['max_error']<=1e-7 and [v['step_seconds'] for v in x['rows']]==[1,5,10,30,60]
        for x in micro['groups']),'Complete unchanged controlled microfixture comparisons required')
    for group in micro['groups']:
        for row in group['rows']:verify_reference(row['raw'])
    repeat=load(verify_reference(reg['repeatability']))
    require(repeat['trajectory_exact'] and repeat['rng_usage_exact'],'Controlled native repeat drifted')
    verify_reference(repeat['comparison']);verify_reference(repeat['native_result'])
    return dict(native=original,execution_source=original['source'],dependencies=[reg['energy_native_validation'],
        reg['energy_regression'],reg['controlled_fleet'],reg['repeatability'],reg['microfixtures'],*reg['energy_repair_evidence']])


def publish_energy_native_review():
    executed=energy_execution();original=executed['native'];reg=clock_registration()
    record={**original,'kind':CLOCK_NATIVE_KIND,'source':provenance(),'repair_profile':ENERGY_PROFILE,
        'execution_source':original['source'],'original_native_validation':reg['energy_native_validation'],
        'energy_source_review':review_energy_source(),'execution_dependencies':executed['dependencies']}
    verify_energy_native_review(record);write_json(ROOT.parent/'native_validation_review.json',record)
    return record


def verify_energy_native_review(record):
    executed=energy_execution();reg=clock_registration();original=executed['native']
    expected={**original,'kind':CLOCK_NATIVE_KIND,'source':provenance(),'repair_profile':ENERGY_PROFILE,
        'execution_source':original['source'],'original_native_validation':reg['energy_native_validation'],
        'energy_source_review':review_energy_source(),'execution_dependencies':executed['dependencies']}
    require(record==expected,'SOC-event metadata review changed native results/flags/source')
    return record


def energy_leaf_context(parent,model):
    """Exact transitive GAML imports, Java kernel and scientific configs."""
    import re
    parent=Path(parent);seen=set();pending=[Path(model)]
    while pending:
        relative=pending.pop();relative=Path(os.path.relpath(ROOT/relative,ROOT))
        if str(relative) in seen:continue
        seen.add(str(relative));a,b=ROOT/relative,parent/relative
        require(a.read_bytes()==b.read_bytes(),'Conditional calibration/MC GAML dependency changed: '+str(relative))
        pending.extend(relative.parent/name for name in re.findall(r'^import\s+"([^"]+)"',a.read_text(),re.M))
    require(not {'models/ranr/Fleet.gaml','models/ranr/Runtime.gaml'}&seen,'Physical event repair is reachable in imported conditional probe')
    return [reference(ROOT/name) for name in sorted(seen)]


def run_energy_compatibility(history,workers=1):
    from .validation import run_model
    from .concurrency import ordered_map
    reg=clock_registration();review_energy_source();verify_native(ROOT.parent/'native_validation_review.json')
    destination=ROOT.parent;parent=Path(reg['energy_parent_checkout']).parent
    # Validate the frozen parent in its own unmodified checkout. No controller,
    # model or historical simulation is launched by this read-only operation.
    statement='from ranr.gama.calibration_import import verify_calibration_import; verify_calibration_import('+repr(str(parent/'certificate.json'))+'); print("HISTORICAL_PRIOR_VERIFIED")'
    env={**os.environ,'RANR_WORKSPACE':str(parent/'source'),'PYTHONPATH':str(parent/'source/src'),'PYTHONDONTWRITEBYTECODE':'1'}
    checked=subprocess.run([sys.executable,'-B','-c',statement],cwd=parent/'source',env=env,text=True,capture_output=True,timeout=600,check=True)
    require(checked.stdout.strip().endswith('HISTORICAL_PRIOR_VERIFIED'),'Frozen parent prior verifier failed')
    write_json(destination/'historical_verification.json',dict(passed=True,certificate=reg['energy_parent_certificate'],
        stdout=checked.stdout,dependencies=[reg['energy_parent_certificate']],scope='Read-only historical verifier, no gate transfer'))
    leafs={'domain_equivalence.json':'tests/native_reviews/RanrCalibrationDomain.gaml',
        'mc32_equivalence.json':'models/tests/RanrPredictionBenchmark.gaml'}
    for name,model in leafs.items():
        old=load(parent/name);require(old['passed'] is True,'Historical conditional probe failed')
        for item in old['dependencies']:verify_reference(item)
        context=energy_leaf_context(parent/'source',model)
        record={**old,'source':provenance(),'execution_source':old['source'],'unchanged_dependency_context':context,
            'scope':'Exact unchanged conditional calibration/MC operator context only; no empirical outcome-equivalence claim',
            'original_evidence':reference(parent/name)}
        write_json(destination/name,record)
    calibration=verify_reference(load(parent/'certificate.json')['calibration'])
    target=destination/'compatibility/energy_event_native_binding';target.mkdir(parents=True)
    def bind(method):
        out=target/method;require(not out.exists(),'Partial binding needs diagnosis; blind retry refused');out.mkdir()
        console=run_model('tests/native_reviews/RanrCalibrationBinding.gaml','calibration_binding',4,
            'RANR_ORIGINAL_CALIBRATION_BINDING_PASS',parameters={'ranr_method':('STRING',method),
            'ranr_calibration_file':('STRING',str(calibration)),'ranr_output':('STRING',str(out/'records')),
            'ranr_coupled_physics':('BOOL',True),'ranr_physical_substep':('FLOAT',1.0)},resource_output=out/'resources.json')
        (out/'console.log').write_text(console);configuration=out/'records/configuration.json'
        verify_native_calibration_binding(load(configuration),load(out/'resources.json'),calibration,method)
        return dict(method=method,configuration=reference(configuration),resources=reference(out/'resources.json'),console=reference(out/'console.log'))
    rows=ordered_map(bind,['RANR-AW','No-P2P','No-Prediction','Fixed-Weights'],workers)
    write_json(destination/'calibration_binding.json',dict(passed=True,source=provenance(),rows=rows,
        calibration=reference(calibration),dependencies=[reference(calibration),*[row[k] for row in rows for k in ('configuration','resources','console')]]))
    return target


def certify_energy_clock(history):
    reg=clock_registration();parent=load(verify_reference(reg['energy_parent_certificate']));executed=energy_execution()
    destination=ROOT.parent
    proof=dict(kind=CLOCK_KIND,passed=True,source=provenance(),scope=CLOCK_SCOPE,repair_profile=ENERGY_PROFILE,
        source_review=review_energy_source(),parent_certificate=reg['energy_parent_certificate'],
        calibration=parent['calibration'],runs=parent['runs'],
        historical_verification=reference(destination/'historical_verification.json'),
        native_validation=reference(destination/'native_validation_review.json'),
        energy_regression=reg['energy_regression'],controlled_fleet=reg['controlled_fleet'],repeatability=reg['repeatability'],
        domain_equivalence=reference(destination/'domain_equivalence.json'),mc_equivalence=reference(destination/'mc32_equivalence.json'),
        binding=reference(destination/'calibration_binding.json'),repair_evidence=reg['energy_repair_evidence'])
    proof['dependencies']=[proof[k] for k in ('parent_certificate','calibration','historical_verification','native_validation',
        'energy_regression','controlled_fleet','repeatability','domain_equivalence','mc_equivalence','binding')]+executed['dependencies']
    verify_energy_certificate(proof)
    guard_checks=energy_certificate_guard_checks(proof)
    write_json(destination/'certificate_guard_rejections.json',guard_checks)
    proof['guard_rejections']=reference(destination/'certificate_guard_rejections.json')
    proof['dependencies'].append(proof['guard_rejections'])
    write_json(destination/'certificate.json',proof)
    write_json(destination/'compatibility_acceptance.json',dict(kind='scoped_clock_prior_compatibility',
        passed=True,source=provenance(),scope=CLOCK_SCOPE,dependencies=[reference(destination/'certificate.json')]))
    return proof


def verify_energy_certificate(proof,calibration_path=None):
    require(proof.get('kind')==CLOCK_KIND and proof.get('passed') is True and proof.get('repair_profile')==ENERGY_PROFILE
        and proof.get('source')==provenance() and proof.get('scope')==CLOCK_SCOPE,'Current experimental energy-event scoped prior certificate required')
    require(proof['source_review']==review_energy_source(),'Scoped source review changed')
    for item in proof['dependencies']:verify_reference(item)
    calibration=verify_reference(proof['calibration'])
    if calibration_path is not None:require(calibration.resolve()==Path(calibration_path).resolve(),'Different calibration requested')
    require(digest(calibration)=='c7056b7177116b4a21203f6fb401d893187c85efeb64df31a2aabc121d82d878','Immutable calibration v5 required')
    historical=load(verify_reference(proof['historical_verification']))
    require(historical['passed'] is True and historical['certificate']==proof['parent_certificate'],'Frozen parent verification missing')
    verify_native(verify_reference(proof['native_validation']))
    energy_execution()
    parent=Path(clock_registration()['energy_parent_checkout'])
    for name,model in [('domain_equivalence','tests/native_reviews/RanrCalibrationDomain.gaml'),('mc_equivalence','models/tests/RanrPredictionBenchmark.gaml')]:
        item=read_evidence(verify_reference(proof[name]))
        require(item['unchanged_dependency_context']==energy_leaf_context(parent,model),'Conditional operator dependency drift')
        original=load(verify_reference(item['original_evidence']))
        require(item['execution_source']==original['source'],'Conditional execution identity changed')
        require({k:v for k,v in item.items() if k not in ('source','execution_source','unchanged_dependency_context','scope','original_evidence')}==
            {k:v for k,v in original.items() if k not in ('source','scope')},'Conditional probe outputs were relabelled/changed')
    domain=read_evidence(verify_reference(proof['domain_equivalence']))
    require(domain['steps']==[1,60] and domain['cases_each_step']==7883,'Incomplete conditional calibration domain')
    for row in domain['results']:require(load(verify_reference(row['original']))==load(verify_reference(row['current'])),'Conditional domain changed')
    mc=read_evidence(verify_reference(proof['mc_equivalence']))
    with verify_reference(mc['original']).open() as a,verify_reference(mc['current']).open() as b:
        left,right=list(csv.DictReader(a)),list(csv.DictReader(b))
    require(mc['samples']==32 and mc['seed']==900001 and len(left)==165 and left==right,'Conditional MC differential failed')
    binding=read_evidence(verify_reference(proof['binding']))
    require(len(binding['rows'])==4 and {x['method'] for x in binding['rows']}=={'RANR-AW','No-P2P','No-Prediction','Fixed-Weights'},'Four fresh native bindings required')
    for row in binding['rows']:
        actual=load(verify_reference(row['configuration']));resources=load(verify_reference(row['resources']));verify_reference(row['console'])
        verify_native_calibration_binding(actual,resources,calibration,row['method'])
        from .execution import verify_recorded_python
        verify_recorded_python(resources['python_execution'],provenance())
        require(actual['coupled_physics'] is True and actual['physical_substep_seconds']==1
            and actual['decision_clock']=='world_tick' and actual['p2p_clock']=='world_tick_epoch','Binding clock changed')
    require(load(calibration)['runs']==proof['runs'],'Historical calibration inventory changed')
    for folder,sha in proof['runs'].items():require(digest(Path(folder)/'manifest.json')==sha,'Historical collection changed')
    return proof


def energy_certificate_guard_checks(proof):
    """Negative metadata/scope tests; never mutate historical/native artifacts."""
    import copy
    rows=[]
    def rejected(name,call):
        try:call()
        except ValueError as error:rows.append(dict(case=name,rejected=True,reason=str(error)))
        else:raise ValueError('Acceptance guard failed to reject '+name)
    bad=copy.deepcopy(proof);bad['scope']['empirical_distribution_equivalence_claimed']=True
    rejected('unapproved_empirical_equivalence',lambda:verify_energy_certificate(bad))
    bad_source=copy.deepcopy(proof);bad_source['source']={}
    rejected('different_source',lambda:verify_energy_certificate(bad_source))
    bad_hash=copy.deepcopy(proof);bad_hash['calibration']['sha256']='0'*64
    rejected('altered_calibration_hash',lambda:verify_energy_certificate(bad_hash))
    rejected('different_calibration_path',lambda:verify_energy_certificate(proof,ROOT.parent/'not_the_registered_calibration.json'))
    bad_native=load(verify_reference(proof['native_validation']));bad_native['compile_checked']=False
    rejected('altered_native_compile_flag',lambda:verify_energy_native_review(bad_native))
    return dict(kind='experimental_certificate_guard_rejection_tests',passed=True,source=provenance(),
        rejected_cases=rows,scope='Negative proof-integrity checks only; not scientific accuracy or MODEL acceptance')


def energy_python_review(executed):
    """Explicit hash scope for metadata files changed after native execution."""
    current=provenance()
    require(set(executed)==set(current),'Native execution source inventory changed')
    for key in current:
        if key!='orchestrator':require(executed[key]==current[key],'Native execution semantic dependency changed: '+key)
    require(set(executed['orchestrator'])==set(current['orchestrator']),'Native execution module inventory changed')
    changed={k for k in current['orchestrator'] if executed['orchestrator'][k]!=current['orchestrator'][k]}
    require(changed==ENERGY_REVIEW_FILES,'Unexpected native metadata changes')
    import hashlib
    for name in sorted(changed):
        blob=subprocess.check_output(['git','-C',str(ROOT),'show',ENERGY_NATIVE_COMMIT+':'+name])
        require(hashlib.sha256(blob).hexdigest()==executed['orchestrator'][name],'Recorded native metadata not from frozen execution commit: '+name)
    return dict(kind='exact_scoped_native_python_metadata_review',execution_commit=ENERGY_NATIVE_COMMIT,
        execution_source=executed,current_source=current,reviewed_files=sorted(changed))


def validate_energy_python_review(review,executed):
    require(review==energy_python_review(executed),'Native Python metadata review drift')


def verify_energy_recorded_python(loaded,executed,review):
    # The enclosing native verifier validates the complete context once. Each
    # fixture still proves its actual path and original module hashes. Changed
    # metadata is tied to immutable git blobs; every other module stays strict.
    require(review['kind']=='exact_scoped_native_python_metadata_review'
        and review['execution_commit']==ENERGY_NATIVE_COMMIT and review['execution_source']==executed,
        'Exact native execution Python scope required')
    require('ranr.gama.validation' in loaded,'Native fixture lacks actual Python execution identity')
    for origin in loaded.values():
        actual=Path(origin['path']).resolve()
        try:relative=actual.relative_to(ROOT).as_posix()
        except ValueError:raise ValueError('Native fixture used Python outside original execution checkout')
        require(origin['sha256']==executed['orchestrator'].get(relative),'Recorded Python module hash changed: '+relative)
        if relative in review['reviewed_files']:
            require(relative in ENERGY_REVIEW_FILES and digest(actual)==review['current_source']['orchestrator'][relative],
                'Reviewed metadata module drift: '+relative)
        else:require(digest(actual)==origin['sha256'],'Unreviewed native Python module changed: '+relative)


def energy_kernel_content_review(original):
    """Keep both archive identities; prove exact bytecode/resource payloads."""
    import hashlib,zipfile
    current=provenance()['native_kernel'];a=Path(original['jar']);b=Path(current['jar'])
    require(digest(a)==original['sha256'] and digest(b)==current['sha256'],'Native archive identity drift')
    entries=[]
    with zipfile.ZipFile(a) as left,zipfile.ZipFile(b) as right:
        require(len(left.namelist())==len(set(left.namelist())) and len(right.namelist())==len(set(right.namelist())),
            'Duplicate native bundle entries refused')
        require(sorted(left.namelist())==sorted(right.namelist()),'Native bundle entry inventory changed')
        for name in sorted(left.namelist()):
            x,y=left.read(name),right.read(name)
            require(x==y,'Native bytecode/manifest/resource changed: '+name)
            entries.append(dict(name=name,sha256=hashlib.sha256(x).hexdigest()))
    return dict(kind='exact_native_bundle_entry_payload_review',original_archive=reference(a),current_archive=reference(b),
        archive_bytes_equal=original['sha256']==current['sha256'],entries=entries,
        scope='Every ZIP entry payload identical; archive timestamp/container bytes retain their distinct original SHA identities')


# Draft appended to the existing adoption implementation only after native
# regression/conditional-dependency/observational-prefix proofs are complete.
# It adds a strict experimental certificate type; legacy verifier bodies remain
# unchanged apart from leading dispatch to this explicit profile.
PRESSURE_PROFILE='physical_pressure_measurement_v1'
PRESSURE_METADATA_FILES={'src/ranr/gama/adoption.py','src/ranr/gama/controller.py'}
PRESSURE_BUDGET_CHECK="""            if pressure_profile():
                expected=max(reg['strict_wall_estimates'][m+'/'+str(dt)] for m,dt in selected)*1.20+120.
                if time.time()+expected>=budget['deadline_epoch']:
                    energy_accuracy_snapshot(completed,'BUDGET_EXHAUSTED')
                    publish(status='BUDGET_EXHAUSTED',gate='bounded_revalidation_budget',
                        completed_jobs=completed,active_jobs=[],remaining_jobs=[list(x) for x in pending],
                        reason='Next bounded pair does not fit original deadline with measured walltime margin',
                        expected_next_pair_seconds=expected,finished_at=time.time(),physical_accuracy='PENDING')
                    return
"""


def pressure_profile():
    path=ROOT.parent/'clock_research_registration.json'
    return path.exists() and load(path).get('repair_profile')==PRESSURE_PROFILE


def pressure_frozen_native_verification():
    """Use the exact retained execution checkout, never a foreign-module alias."""
    reg=clock_registration();execution=Path(reg['execution_root']);native_path=verify_reference(reg['pressure_native_validation'])
    statement=('import json; from pathlib import Path; from ranr.gama.evidence import verify_native; '
        'r=verify_native(Path('+repr(str(native_path))+')); '
        'print(json.dumps(dict(passed=r["passed"],compile_checked=r["compile_checked"],fixtures=len(r["dependencies"]))))')
    environment={**os.environ,'RANR_WORKSPACE':str(execution/'source'),
        'PYTHONPATH':str(execution/'source/src'),'PYTHONDONTWRITEBYTECODE':'1'}
    result=subprocess.run([sys.executable,'-B','-c',statement],env=environment,cwd=execution/'source',
        text=True,capture_output=True,check=True,timeout=300)
    checked=json.loads(result.stdout.splitlines()[-1])
    require(checked==dict(passed=True,compile_checked=True,fixtures=182),'Frozen native regression verification failed')
    return load(native_path)


def pressure_source_review():
    reg=clock_registration();now=provenance();native=pressure_frozen_native_verification();old=native['source']
    before=Path(reg['execution_root'])/'source'
    require(reg.get('repair_profile')==PRESSURE_PROFILE,'Wrong physical-pressure profile')
    extension=verify_reference(reg['pressure_profile_extension'])
    require((ROOT/'src/ranr/gama/adoption.py').read_text().endswith(extension.read_text()),
        'Pressure verifier differs from the frozen, explicit profile extension')
    require(subprocess.check_output(['git','-C',str(before),'rev-parse','HEAD'],text=True).strip()==reg['execution_commit']
        and not subprocess.check_output(['git','-C',str(before),'status','--porcelain'],text=True).strip(),
        'Retained native execution checkout changed')
    require(set(now)==set(old),'Source/runtime categories changed')
    for category in old:
        if category not in ('native_kernel','orchestrator'):
            require(old[category]==now[category],'Native scientific dependency changed: '+category)
    require(set(old['orchestrator'])==set(now['orchestrator']),'Python module inventory changed')
    changes={}
    for path,value in old['orchestrator'].items():
        require(digest(before/path)==value,'Retained native Python module changed: '+path)
        if value!=now['orchestrator'][path]:changes[path]=dict(old=value,new=now['orchestrator'][path])
    require(set(changes)==PRESSURE_METADATA_FILES,'Metadata changes exceeded explicit pressure review')
    # Original verifier algorithms are preserved. Each existing adoption
    # function may gain ONLY one leading dispatch for this explicit profile.
    allowed={'review_clock_source','publish_clock_native_review','verify_clock_native_review',
        'run_native_compatibility','certify_clock','verify_clock_certificate'}
    a=ast.parse((before/'src/ranr/gama/adoption.py').read_text())
    b=ast.parse((ROOT/'src/ranr/gama/adoption.py').read_text())
    af={x.name:x for x in a.body if isinstance(x,(ast.FunctionDef,ast.ClassDef))}
    bf={x.name:x for x in b.body if isinstance(x,(ast.FunctionDef,ast.ClassDef))}
    for name,node in af.items():
        current=bf[name]
        if name in allowed:
            position=1 if isinstance(current.body[0],ast.Expr) and isinstance(current.body[0].value,ast.Constant) and isinstance(current.body[0].value.value,str) else 0
            dispatch=current.body[position]
            require(isinstance(dispatch,ast.If) and len(dispatch.body)==1
                and isinstance(dispatch.body[0],ast.Return) and isinstance(dispatch.body[0].value,ast.Call)
                and isinstance(dispatch.body[0].value.func,ast.Name)
                and dispatch.body[0].value.func.id.startswith('pressure_'),'Only explicit profile dispatch is permitted')
            del current.body[position]
        require(ast.dump(node,include_attributes=False)==ast.dump(current,include_attributes=False),
            'Legacy adoption function changed: '+name)
    require(all(name.startswith('pressure_') for name in bf.keys()-af.keys()),'Unexpected new adoption API')
    def module_state(tree):
        nodes=[]
        for node in tree.body:
            if isinstance(node,(ast.FunctionDef,ast.ClassDef)):continue
            if isinstance(node,ast.Assign) and all(isinstance(x,ast.Name) and x.id.startswith('PRESSURE_') for x in node.targets):continue
            nodes.append(node)
        return ast.dump(ast.Module(body=nodes,type_ignores=[]),include_attributes=False)
    require(module_state(a)==module_state(b),'Legacy adoption imports/constants changed')
    # Exact controller projection removes the declared metadata-only additions.
    controller=(ROOT/'src/ranr/gama/controller.py').read_text()
    controller=controller.replace(',energy_profile,pressure_profile',',energy_profile')
    controller=controller.replace('if energy_profile() or pressure_profile():','if energy_profile():')
    controller=controller.replace("if Path(reg['validation_root']).resolve()!=ROOT.resolve() and not pressure_profile():", "if Path(reg['validation_root']).resolve()!=ROOT.resolve():")
    controller=controller.replace("        task_order=[tuple(x) for x in reg.get('task_order',clock_tasks())]\n        require(len(task_order)==20 and set(task_order)==set(clock_tasks()),'Registered physical task grid changed')\n",'')
    controller=controller.replace('for method,step in task_order:','for method,step in clock_tasks():')
    controller=controller.replace(PRESSURE_BUDGET_CHECK,'')
    controller=controller.replace("Path(reg.get('research_pointer',str(task.parent/'ACTIVE_PHYSICAL_CLOCK_RESEARCH.json')))","task.parent/'ACTIVE_PHYSICAL_CLOCK_RESEARCH.json'")
    controller=controller.replace("    for actions in reg.get('after_job_analysis',{}).values():\n        for action in actions:verify_reference(action['script'])\n",'')
    controller=controller.replace("        for actions in reg.get('after_job_analysis',{}).values():\n            for action in actions:verify_reference(action['script'])\n",'')
    controller=controller.replace("            completed_fixture_jobs=[{k:x[k] for k in ('id','status','result')} for x in summary['jobs']],\n",'')
    require(controller==(before/'src/ranr/gama/controller.py').read_text(),'Controller changed outside reviewed metadata additions')
    # Reuse an identical compiled bundle, with an honest producer reference.
    require(old['native_kernel']['sha256']==now['native_kernel']['sha256'] and
        Path(old['native_kernel']['jar']).read_bytes()==Path(now['native_kernel']['jar']).read_bytes(),
        'Compiled native code changed after native execution')
    previous={Path(x['path']).name:x['sha256'] for x in old['native_kernel']['artifacts']}
    require(previous=={Path(x['path']).name:x['sha256'] for x in now['native_kernel']['artifacts']},
        'Native Java/build dependency changed')
    reuse=load(ROOT.parent/'kernel/build.json')
    require(reuse['kind']=='exact_compiled_native_bundle_reuse' and reuse['producer']==reg['pressure_kernel_producer'],
        'Retained compiled bundle producer missing')
    verify_reference(reuse['producer'])
    dependency=load(verify_reference(reg['pressure_dependencies']))
    require(dependency['status']=='PASS' and dependency['source']==old and dependency['native_fixtures']==182
        and dependency['controlled_microfixture_cases']==65 and dependency['certificate_issued'] is False,
        'Fresh affected native/conditional dependencies required')
    require(len(dependency['native_bindings'])==4 and all(x['passed'] for x in dependency['native_bindings'])
        and {x['method'] for x in dependency['native_bindings']}=={'RANR-AW','No-P2P','No-Prediction','Fixed-Weights'},
        'Four current native calibration bindings required')
    require(len(dependency['finite_default_forecast_domains'])==2 and
        {x['step_seconds'] for x in dependency['finite_default_forecast_domains']}=={1,60} and
        all(x['cases']==7883 and x['exact'] for x in dependency['finite_default_forecast_domains']) and
        dependency['mc32']['contexts']==165 and dependency['mc32']['exact'] and dependency['mc32']['seed']==900001,
        'Finite calibration/MC32 controls incomplete')
    # Verify every linked raw artifact, not just the summary booleans.
    def refs(value):
        if isinstance(value,dict):
            if set(value)=={'path','sha256'}:
                path=Path(value['path'])
                if path.is_absolute():verify_reference(value)
                else:
                    resolved=(before/path).resolve()
                    require(resolved.is_relative_to(before.resolve()),'Relative native dependency escaped execution source')
                    verify_reference(dict(path=str(resolved),sha256=value['sha256']))
            else:
                for item in value.values():refs(item)
        elif isinstance(value,list):
            for item in value:refs(item)
    refs(dependency)
    regression=load(verify_reference(reg['pressure_regression']));refs(regression)
    require(regression['passed'] and regression['source']==old and len(regression['rows'])==32
        and regression['default_forecast_controls_exact']==14 and regression['physical_service_events_all_exact']
        and regression['compiled_and_GAML_physical_pressure_match'],'Physical pressure regression incomplete')
    projection=load(verify_reference(reg['pressure_projection']));refs(projection)
    require(projection['status']=='PASS' and projection['Java_default_path_projection_equals_parent']
        and projection['GAML_default_path_projection_equals_parent'] and projection['global_source_equivalence'] is False,
        'Exact default forecast path review required')
    cutoff=load(verify_reference(reg['pressure_cutoff']));refs(cutoff)
    require(cutoff['status']=='PASS' and cutoff['source']==old and cutoff['horizon_minutes']==200
        and cutoff['first_below_after_cutoff'] and not cutoff['need_records'],
        'Native full-fleet observational prefix review incomplete')
    require(Path(reg['research_pointer']).resolve()==Path(reg['history_root'])/'event_recovery_20261110/ACTIVE_PHYSICAL_CLOCK_RESEARCH.json',
        'Research pointer cannot target canonical or unrelated state')
    require([tuple(x) for x in reg['task_order']]==[(m,dt) for dt in (1,60,5,10,30)
        for m in ('RANR-AW','No-P2P','No-Prediction','Fixed-Weights')], 'Bounded validation priority grid changed')
    timing=load(verify_reference(reg['wall_estimate_source']))
    expected={k:x['strict_wall_seconds'] for k,x in timing['completed_jobs'].items()}
    require(reg['strict_wall_estimates']==expected and len(expected)==20 and all(x>0 for x in expected.values()),
        'Measured walltime estimates changed or incomplete')
    return dict(kind='exact_physical_pressure_execution_metadata_review',native_execution_source=old,
        metadata_changes=changes,native_validation=reg['pressure_native_validation'],
        default_forecast_projection=reg['pressure_projection'],dependency_review=reg['pressure_dependencies'],
        pressure_regression=reg['pressure_regression'],full_fleet_prefix=reg['pressure_cutoff'],
        source_equivalence_scope='Native GAML/Java unchanged from verified pressure execution; only two metadata modules differ',
        global_source_equivalence=False,empirical_distribution_equivalence=False)


def pressure_publish_native_review():
    review=pressure_source_review();reg=clock_registration()
    write_json(ROOT.parent/'clock_source_review.json',dict(passed=True,source=provenance(),review=review))
    original=load(verify_reference(reg['pressure_native_validation']))
    record={**original,'kind':CLOCK_NATIVE_KIND,'source':provenance(),'repair_profile':PRESSURE_PROFILE,
        'execution_source':original['source'],'original_native_validation':reg['pressure_native_validation'],
        'source_transition':reference(ROOT.parent/'clock_source_review.json')}
    pressure_verify_native_review(record)
    write_json(ROOT/'outputs/gama_ranr/validation.json',record)
    return record


def pressure_verify_native_review(record):
    review=pressure_source_review();reg=clock_registration();original=load(verify_reference(reg['pressure_native_validation']))
    transition=load(verify_reference(record['source_transition']))
    require(transition==dict(passed=True,source=provenance(),review=review),'Pressure source-transition proof changed')
    expected={**original,'kind':CLOCK_NATIVE_KIND,'source':provenance(),'repair_profile':PRESSURE_PROFILE,
        'execution_source':original['source'],'original_native_validation':reg['pressure_native_validation'],
        'source_transition':record['source_transition']}
    require(record==expected,'Native pressure review changed execution results or identity')
    return record


def pressure_compatibility(history,workers=2):
    review=pressure_source_review()
    return dict(passed=True,source=provenance(),fresh_native_dependency_review=review['dependency_review'],
        scope='Existing fresh native dependencies verified; no Collect/duplicate simulations or scientific gate adoption')


def pressure_certify(history):
    reg=clock_registration();parent=Path(history)/'physical_fifo_recovery_20261102/certificate.json';prior=load(parent)
    proof=dict(kind=CLOCK_KIND,passed=True,repair_profile=PRESSURE_PROFILE,source=provenance(),scope=CLOCK_SCOPE,
        source_review=pressure_source_review(),parent_certificate=reference(parent),calibration=prior['calibration'],runs=prior['runs'],
        authorization=reg['authorization'],user_task=reg['user_task'],task_budget=reg['task_budget'],
        historical_verification=reference(ROOT.parent/'historical_verification.json'),
        native_validation=reference(ROOT/'outputs/gama_ranr/validation.json'),
        pressure_dependencies=reg['pressure_dependencies'],pressure_regression=reg['pressure_regression'],
        pressure_projection=reg['pressure_projection'],pressure_cutoff=reg['pressure_cutoff'])
    proof['dependencies']=[proof[k] for k in ['parent_certificate','calibration','authorization','user_task','task_budget',
        'historical_verification','native_validation','pressure_dependencies','pressure_regression','pressure_projection','pressure_cutoff']]
    pressure_verify_certificate(proof,Path(proof['calibration']['path']))
    write_json(ROOT.parent/'certificate.json',proof)
    write_json(ROOT.parent/'compatibility_acceptance.json',dict(kind='scoped_pressure_prior_compatibility',passed=True,
        source=provenance(),scope=CLOCK_SCOPE,dependencies=[reference(ROOT.parent/'certificate.json')]))
    return proof


def pressure_verify_certificate(proof,calibration_path=None):
    reg=clock_registration()
    require(proof.get('kind')==CLOCK_KIND and proof.get('passed') is True and proof.get('repair_profile')==PRESSURE_PROFILE
        and proof.get('source')==provenance() and proof.get('scope')==CLOCK_SCOPE,'Current-source scoped pressure certificate required')
    require(proof['source_review']==pressure_source_review(),'Pressure certificate source review changed')
    for record in proof['dependencies']:verify_reference(record)
    calibration=verify_reference(proof['calibration'])
    require(digest(calibration)=='c7056b7177116b4a21203f6fb401d893187c85efeb64df31a2aabc121d82d878','Original unchanged v5 required')
    if calibration_path is not None:require(Path(calibration_path).resolve()==calibration.resolve(),'Calibration path changed')
    parent=load(verify_reference(proof['parent_certificate']))
    require(Path(proof['parent_certificate']['path']).resolve()==Path(reg['history_root'])/'physical_fifo_recovery_20261102/certificate.json',
        'Frozen historical parent certificate substituted')
    expected_keys=['parent_certificate','calibration','authorization','user_task','task_budget','historical_verification',
        'native_validation','pressure_dependencies','pressure_regression','pressure_projection','pressure_cutoff']
    require(proof['dependencies']==[proof[k] for k in expected_keys],'Certificate dependency inventory changed')
    require(proof['runs']==parent['runs'] and proof['calibration']==parent['calibration'],'Historical inputs/calibration changed')
    historical=load(verify_reference(proof['historical_verification']))
    require(historical['passed'] and historical['certificate']==proof['parent_certificate'],'Frozen parent verification missing')
    for record in historical['dependencies']:verify_reference(record)
    for path,expected in proof['runs'].items():require(digest(Path(path)/'manifest.json')==expected,'Historical Collect manifest changed')
    require(proof['authorization']==reg['authorization'] and proof['user_task']==reg['user_task']
        and proof['task_budget']==reg['task_budget'],'Certificate authorization/budget lineage changed')
    for field in ['pressure_dependencies','pressure_regression','pressure_projection','pressure_cutoff']:
        require(proof[field]==reg[field],'Pressure certificate dependency substitution: '+field)
    pressure_verify_native_review(load(verify_reference(proof['native_validation'])))
    return proof
