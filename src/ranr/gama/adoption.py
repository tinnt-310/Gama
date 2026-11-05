"""Scoped, hash-checked data/MC adoption; never imports a scientific gate."""
from pathlib import Path
import ast,csv,json,os,shutil,subprocess,sys
from ranr.paths import ROOT,digest,write_json
from .headless import provenance,checked_result
from .evidence import reference,verify_reference,read_evidence,verify_native

KIND='canonical_energy_contract_calibration_import'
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
    require(proof.get('kind')==KIND and proof.get('passed') is True
            and proof.get('source')==provenance() and proof.get('scope')==SCOPE,
            'Current-source scoped canonical calibration certificate required')
    for ref in proof['dependencies']:verify_reference(ref)
    calibration=verify_reference(proof['calibration'])
    if calibration_path is not None:
        require(calibration.resolve()==Path(calibration_path).resolve(),'Calibration path changed')
    parent=Path(proof['parent_checkout'])
    require(review_source(parent)==proof['source_review'],'Canonical reviewed source scope changed')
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
    proof=dict(kind=KIND,passed=True,source=provenance(),scope=SCOPE,
        parent_checkout=str(parent/'source'),parent_certificate=reference(parent/'certificate.json'),
        source_review=review_source(parent/'source'),calibration=prior['calibration'],runs=prior['runs'],
        historical_verification=reference(destination/'historical_verification.json'),
        native_validation=reference(ROOT/'outputs/gama_ranr/validation.json'),
        energy_regression=reference(destination/'energy_regression.json'),
        domain_equivalence=reference(destination/'domain_equivalence.json'),
        mc_equivalence=reference(destination/'mc32_equivalence.json'),binding=reference(destination/'calibration_binding.json'),
        energy_domain=reference(destination/'historical_energy_domain.json'))
    proof['dependencies']=[proof[key] for key in ['parent_certificate','calibration','historical_verification',
        'native_validation','energy_regression','domain_equivalence','mc_equivalence','binding','energy_domain']]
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
    review_source(parent/'source')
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
