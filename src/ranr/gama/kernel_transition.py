"""Scoped empirical-calibration import for the verified native GAMA Java kernel.

Historical source/runtime identities are retained. Finite differential evidence
does not establish global source equivalence or transfer any scientific gate.
"""
import ast
import csv
import json
import subprocess
import sys
import threading
from pathlib import Path
from ranr.paths import ROOT, digest

KIND = 'compiled_native_execution_calibration_import'
SCOPE = dict(calibration_values_unchanged=True, historical_bytes_unchanged=True,
             global_source_equivalence=False, scientific_gate_transfer=False,
             optimizer_checkpoint_transfer=False, reference_max_samples=32768,
             candidate_max_samples=8192, thresholds_unchanged=True,
             physical_resolution_unchanged=True, bounded_timeout_seconds=21600,
             requires_new_dependent_native_gates=True, backend='GAMA')
PARENT = ROOT.parent.parent / 'mc_accelerated_recovery_20261030'
_PARENT_CACHE = set()
_PARENT_LOCK = threading.Lock()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def checked(ref):
    path = Path(ref['path'])
    require(path.is_file() and digest(path) == ref['sha256'], 'Kernel evidence drift: '+str(path))
    return path


def read(ref):
    return json.loads(checked(ref).read_text())


def source_scope(parent, current):
    require(set(current) == set(parent) | {'native_kernel'}, 'Unexpected native source category change')
    for category in parent:
        if category not in ('gaml','orchestrator'):
            require(parent[category] == current[category], 'Kernel transition cannot change '+category)
    allowed_gaml = {'models/ranr/Math.gaml','models/ranr/Prediction.gaml','models/ranr/Runtime.gaml'}
    changed_gaml = {p for p in parent['gaml'].keys() | current['gaml'].keys()
                    if parent['gaml'].get(p) != current['gaml'].get(p)}
    require(changed_gaml == allowed_gaml, 'Unexpected GAML kernel/telemetry scope')
    allowed_python = {'src/ranr/gama/'+p for p in (
        'headless.py','monitoring.py','launcher.py','native_kernel.py','kernel_transition.py',
        'calibration_import.py','evidence.py')}
    changed_python = {p for p in parent['orchestrator'].keys() | current['orchestrator'].keys()
                      if parent['orchestrator'].get(p) != current['orchestrator'].get(p)}
    require(changed_python == allowed_python, 'Unexpected kernel Python scope')
    def remove_block(text, prefix):
        lines=text.splitlines(keepends=True)
        found=False;result=[];depth=0
        for line in lines:
            if not found and line.strip().startswith(prefix):
                found=True;depth=line.count('{')-line.count('}')
                continue
            if found and depth:
                depth+=line.count('{')-line.count('}')
                continue
            result.append(line)
        require(found and depth==0,'Expected reviewed GAML block missing: '+prefix)
        return ''.join(result)
    def original(relative):return (PARENT/'source'/relative).read_text()
    math=(ROOT/'models/ranr/Math.gaml').read_text()
    math=remove_block(math,'if ranr_compiled_scheduler {')
    for line in (
        '    // Experimental only; requires an explicitly registered local GAMA plugin.\n',
        '    bool ranr_compiled_scheduler <- true;\n',
        '    bool ranr_compiled_future <- true;\n',
        '    bool ranr_compiled_estimate <- true;\n'):
        require(math.count(line)==1,'Expected frozen compiled mode declaration missing')
        math=math.replace(line,'',1)
    require(math==original('models/ranr/Math.gaml'),'GAML scheduler fallback changed')
    prediction=(ROOT/'models/ranr/Prediction.gaml').read_text()
    for prefix in ('if ranr_compiled_future {','if ranr_compiled_estimate {'):
        prediction=remove_block(prediction,prefix)
    require(prediction==original('models/ranr/Prediction.gaml'),'GAML predictor fallback changed')
    runtime=(ROOT/'models/ranr/Runtime.gaml').read_text()
    runtime=remove_block(runtime,'action ranr_report_progress(')
    for line in (
        '    int ranr_progress_requests <- 0;\n',
        '    string ranr_progress_request_id <- "";\n',
        '        do ranr_report_progress("initializing");\n',
        '        do ranr_report_progress("initialized");\n',
        '        if cycle=0 or at>=ranr_next_flush { do ranr_report_progress("tick_begin"); }\n'):
        require(runtime.count(line)==1,'Expected telemetry declaration missing')
        runtime=runtime.replace(line,'',1)
    replacement='''        loop ev over: ev_population where (each.session_state="requested") sort_by each.ranr_demand_key {
            ranr_progress_request_id <- ev.request_id;
            do ranr_report_progress("request_begin");
            do ranr_process_request(ev);
            ranr_progress_requests <- ranr_progress_requests+1;
            do ranr_report_progress("request_complete");
        }
'''
    require(runtime.count(replacement)==1,'Native request order/telemetry changed')
    runtime=runtime.replace(replacement,'        loop ev over: ev_population where (each.session_state="requested") sort_by each.ranr_demand_key { do ranr_process_request(ev); }\n',1)
    runtime=runtime.replace('do ranr_flush; do ranr_report_progress("tick_complete");','do ranr_flush;')
    require(runtime==original('models/ranr/Runtime.gaml'),'Physical runtime changed beyond telemetry')
    old_ast=ast.parse(original('src/ranr/gama/headless.py'))
    new_ast=ast.parse((ROOT/'src/ranr/gama/headless.py').read_text())
    old_functions={node.name:node for node in old_ast.body if isinstance(node,ast.FunctionDef)}
    new_functions={node.name:node for node in new_ast.body if isinstance(node,ast.FunctionDef)}
    for name,node in old_functions.items():
        if name not in ('provenance','last_simulation_minute'):
            require(ast.dump(node,include_attributes=False)==ast.dump(new_functions[name],include_attributes=False),
                    'Headless simulation/fitness behavior changed: '+name)
    # The statistical selection, objective and optimizer are byte-identical.
    for name in ('benchmarking.py','training.py','contracts.py','predictive_validation.py','design.py','development.py','training_time.py'):
        relative = 'src/ranr/gama/'+name
        require(parent['orchestrator'][relative] == current['orchestrator'][relative],
                'Scientific/optimizer algorithm changed: '+name)
    for category in ('gaml','orchestrator'):
        for relative, expected in parent[category].items():
            require(digest(PARENT/'source'/relative) == expected, 'Frozen parent source drift: '+relative)
    return sorted(changed_gaml | changed_python)


def verify_timeout_boundary(authority):
    require(authority.get('authorized') is True and authority.get('scientific_threshold_changes') is False
            and authority.get('recollect_data') is False, 'Explicit bounded recovery authority missing')
    checked(authority['request'])
    state = read(authority['predecessor_state'])
    require(state['status'] == 'failed' and state['stage'] == 'fail_stop'
            and state['reason'] == 'accuracy failed; see '+str(PARENT/'accuracy.log'),
            'Predecessor is not the reviewed execution failure')
    manifest = read(authority['timeout_manifest'])
    config = manifest['config']
    require(manifest['status'] == 'failed' and 'exceeded 21600 seconds' in manifest.get('error','')
            and config['seed']==900101 and config['case']=='burst' and config['samples']==8192
            and config['step_seconds']==1 and config['timeout_seconds']==21600,
            'Recovery does not cover this predecessor failure')
    require(not (PARENT/'benchmark/accuracy_gate.json').exists(), 'Predecessor accuracy state changed')
    for path in (PARENT/'predictive/acceptance.json', PARENT/'model_acceptance.json'):
        require(not path.exists() or json.loads(path.read_text()).get('passed') is True,
                'Scientific failure must not be retried: '+str(path))


def verify_certificate(proof, calibration_path=None):
    from .headless import provenance
    from .native_kernel import registration
    current = provenance()
    require(proof.get('kind')==KIND and proof.get('passed') is True and proof.get('source')==current
            and proof.get('scope')==SCOPE, 'Current-source typed native-kernel certificate required')
    for ref in proof['dependencies']:
        checked(ref)
    verify_timeout_boundary(read(proof['recovery_authority']))
    parent = read(proof['parent_certificate'])
    require(parent['kind']=='native_scheduler_acceleration_calibration_import' and parent['passed'] is True
            and proof['reviewer_parent_source']==parent['source'], 'Wrong native kernel parent')
    for field in ('parent_source','execution_source','calibration','runs'):
        require(proof[field]==parent[field], 'Historical calibration identity changed: '+field)
    require(proof['reviewed_changes']==source_scope(parent['source'],current), 'Reviewed kernel delta changed')
    calibration = checked(proof['calibration'])
    if calibration_path is not None:
        require(calibration.resolve()==Path(calibration_path).resolve(), 'Calibration path changed')
    require(proof['kernel']==registration(), 'Native GAMA bundle identity changed')
    from .evidence import verify_native
    native = verify_native(checked(proof['native_validation']))
    require(native['source']==current and native.get('compile_checked') is True
            and len(native['dependencies'])==51, 'New-source complete51 native fixtures required')
    engineering=read(proof['engineering'])
    require(engineering['passed'] is True and engineering['source']==current
            and engineering['native_acceptance'] is False, 'Kernel guard/telemetry tests missing')
    for ref in engineering['dependencies']:
        checked(ref)
    differential=read(proof['differential'])
    require(differential['passed'] is True and differential['source']==current
            and differential['kernel']==proof['kernel']
            and differential['scheduler_cases']==96 and differential['future_cases']==384
            and differential['recommendation_samples']==512 and differential['native_in_memory_exact'] is True,
            'Current-kernel native differential proof missing')
    for ref in differential['dependencies']:
        checked(ref)
    domain=read(proof['domain_equivalence'])
    require(domain['passed'] is True and domain['source']==current and domain['steps']==[1,60]
            and domain['cases_each_step']==7883 and domain['calibration']==proof['calibration'],
            'Finite calibration-domain equivalence required')
    for row in domain['results']:
        require(json.loads(checked(row['original']).read_text())==json.loads(checked(row['current']).read_text()),
                'Physical outputs changed; review calibration applicability')
    mc=read(proof['mc_equivalence'])
    require(mc['passed'] is True and mc['source']==current and mc['samples']==32 and mc['seed']==900001,
            'Full165-key native MC equivalence required')
    with checked(mc['original']).open() as a,checked(mc['current']).open() as b:
        left,right=list(csv.DictReader(a)),list(csv.DictReader(b))
    require(left==right and len(left)==165, 'MC numerical values changed')
    verifier=checked(proof['parent_verifier'])
    cache_key=(proof['parent_certificate']['sha256'],digest(verifier),json.dumps(current,sort_keys=True))
    with _PARENT_LOCK:
        if cache_key not in _PARENT_CACHE:
            result=subprocess.run([sys.executable,'-B',str(verifier)],capture_output=True,text=True,timeout=180,check=True)
            receipt=json.loads(result.stdout.splitlines()[-1])
            require(receipt['passed'] is True and receipt['source']==parent['source']
                    and receipt['certificate_sha256']==proof['parent_certificate']['sha256'],
                    'Unmodified parent verifier did not validate its own historical certificate')
            _PARENT_CACHE.add(cache_key)
    return proof
