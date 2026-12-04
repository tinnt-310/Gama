"""Optional adapters for existing fixed-step evidence; never transfer MODEL/MC.

Historical native execution sources remain immutable. A target-source proof is
created only after commit, and verification recomputes every exact dependency
projection and raw check. Later orchestration commits rebuild this adapter;
they do not rerun unchanged physics or rewrite historical source identities.
"""
import ast
import copy
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace

from ranr.paths import ROOT, digest, write_json
from .evidence import reference, verify_reference

KIND = 'scoped_fixed_step_evidence_compatibility_v1'
TRUSTED_COMMITS = {
    'binding': 'becea64b9ce99ae072c76d7f41b5ed4c25b790c6',
    'finite': '9d467f7aae8ff4dae19224c61d9a5c8534274fee',
    'full_native': 'ea40fd6a8f5b11e8aa05a01e06721626b8e6742b',
}
CALIBRATION_SHA256 = 'c7056b7177116b4a21203f6fb401d893187c85efeb64df31a2aabc121d82d878'
# These are the independently reviewed immutable evidence roots, not a whitelist
# of target source hashes. Each future target recomputes its dependency projection.
TRUSTED_EVIDENCE = {
    'binding': 'efffe199fc9191720a4e9b2b8c08fe278041a77ea1e782dd13c2181bd4b2b712',
    'finite_native': 'b6a86a3881fa9630a7e8ab54051e4850134cc51996e9e61a260adc101e2c479a',
    'finite_energy': '1cd04997e641fceb485ae0f18ef27fa786c37f6305e85aebbfd3a987a89469fc',
    'ab_registration': '5e49f61a040420fe06ad33168c52b9d45ce7ef2b5dfe1ef094e6a08507758a1c',
}
SCOPES = ('selected_step_finite_physics', 'native_temporal_configuration_binding', 'observed_full_native_F04')
INDEPENDENT_MC_FIXTURE = 'models/tests/RanrPredictionBenchmark.gaml'


def require(value, reason):
    if not value:
        raise ValueError(reason)


def load(path):
    return json.loads(Path(path).read_text())


def read(ref):
    return load(verify_reference(ref))


def git(checkout, *args):
    return subprocess.check_output(['git', '-C', str(checkout), *args], text=True).strip()


def origin_checkout(source):
    candidates=[Path(r['path']).parents[2] for r in source['native_kernel']['artifacts']
                if r['path'].endswith('/scripts/java/RanrKernel.java')]
    require(len(candidates)==1, 'Ambiguous native execution checkout')
    return candidates[0]


def verify_origin(source, role):
    checkout=origin_checkout(source)
    require(git(checkout,'rev-parse','HEAD')==TRUSTED_COMMITS[role], 'Foreign execution source: '+role)
    for category in ('gaml','orchestrator','configuration_fixtures','launcher','gis'):
        for name, sha in source[category].items():
            path=checkout/name
            require(digest(path)==sha, 'Historical execution dependency changed: '+name)
            # A claimed source hash must also be the immutable trusted commit's bytes.
            committed=subprocess.check_output(['git','-C',str(checkout),'show',TRUSTED_COMMITS[role]+':'+name])
            require(hashlib.sha256(committed).hexdigest()==sha, 'Uncommitted execution source: '+name)
    for item in source['native_kernel']['artifacts']:
        verify_reference(item)
    require(digest(Path(source['native_kernel']['jar']))==source['native_kernel']['sha256'], 'Historical native bundle changed')
    return checkout


def functions(path):
    return {n.name:n for n in ast.parse(Path(path).read_text()).body if isinstance(n,ast.FunctionDef)}


def ast_value(node):
    return ast.dump(node,include_attributes=False)


def projection(rows, old, relative, before=None, after=None, scope='exact file'):
    left,right=Path(old)/relative,ROOT/relative
    if before is None:
        before,after=left.read_bytes(),right.read_bytes()
    else:
        before,after=before.encode(),after.encode()
    require(before==after, 'Scientific dependency projection changed: '+relative+' '+scope)
    rows.append(dict(file=relative,scope=scope,execution=reference(left),target=reference(right),
        projected_sha256=hashlib.sha256(before).hexdigest()))


def block(path, prefix):
    text=Path(path).read_text();start=text.index(prefix);end=text.index('{',start)+1;depth=1
    while depth:
        depth+=(text[end]=='{')-(text[end]=='}');end+=1
    return text[start:end]


def without_trace(path):
    return '\n'.join(line.strip() for line in Path(path).read_text().splitlines()
        if line.strip() and 'if world.ranr_phase_trace { ask world { do ranr_phase_record(' not in line
        and 'if ranr_phase_trace { do ranr_phase_record(v,"spawn_after_configure"); }' not in line
        and line.strip() not in ('bool ranr_phase_trace <- false;', 'action ranr_phase_record(vehicle observed,string phase) {}'))


def java_methods(path):
    text=Path(path).read_text();result={}
    pattern=r'(?m)^\s*(?:(?:public|private|protected|static|final|synchronized)\s+)+(?:[\w<>\[\],?.]+\s+)+(\w+)\s*\([^;]*?\)\s*\{'
    for match in re.finditer(pattern,text):
        start=text.find('{',match.start());end=start+1;depth=1
        while depth:
            depth+=(text[end]=='{')-(text[end]=='}');end+=1
        result.setdefault(match.group(1),[]).append(text[match.start():end].strip())
    return result


def fixed_step_projection(rows, old):
    relative='src/ranr/gama/fixed_step.py';before,after=functions(old/relative),functions(ROOT/relative)
    for name, previous in before.items():
        if name=='verify_canonical_temporal_profile':
            # This official-only guard is not executed by a development fixture.
            continue
        current=copy.deepcopy(after[name])
        if name=='verify_fixed_step_physics':
            # Optional adapter dispatch precedes the unchanged native verifier.
            expected=ast.parse('if compatibility is not None:\n from .scoped_evidence import verify_compatibility\n return verify_compatibility(compatibility, config=config)["finite_physics"]\n').body[0]
            require(ast_value(current.body[1])==ast_value(expected), 'Unexpected fixed-step adapter delegation')
            del current.body[1]
            current.args=copy.deepcopy(previous.args)
        projection(rows,old,relative,ast_value(previous),ast_value(current),'unchanged fixed-step function '+name)


def import_closure(checkout, models):
    """Resolve only literal local GAML imports; ambiguous dependencies fail closed."""
    checkout=Path(checkout).resolve()
    pending=list(models);visited=set()
    while pending:
        path=(checkout/pending.pop()).resolve()
        require(path.is_relative_to(checkout), 'Native model import escapes checkout')
        relative=path.relative_to(checkout).as_posix()
        if relative in visited:
            continue
        require(path.is_file(), 'Missing native model import: '+relative)
        visited.add(relative)
        text=re.sub(r'/\*.*?\*/|//[^\n]*', '', path.read_text(), flags=re.S)
        for line in re.findall(r'^\s*import\b[^\n]*',text,flags=re.M):
            match=re.fullmatch(r'\s*import\s+"([^"]+)"\s*;?\s*',line)
            require(match is not None, 'Unsupported native model import: '+relative)
            imported=(path.parent/match.group(1)).resolve()
            require(imported.is_relative_to(checkout), 'Native model import escapes checkout')
            pending.append(imported.relative_to(checkout).as_posix())
    return sorted(visited)


def native_model_projection(rows, old, relative, executed_models):
    """Keep production/executed models exact; separate an unrelated MC fixture."""
    left,right=Path(old)/relative,ROOT/relative
    if relative!=INDEPENDENT_MC_FIXTURE or left.read_bytes()==right.read_bytes():
        return projection(rows,old,relative)
    require(bool(executed_models), 'Missing executed native model roots')
    before=import_closure(old,executed_models)
    after=import_closure(ROOT,executed_models)
    require(relative not in before and relative not in after,
            'Changed MC fixture is reachable by validated native execution')
    rows.append(dict(file=relative,
        scope='Independent unexecuted MC fixture; no fixture evidence transferred',
        execution=reference(left),target=reference(right),
        executed_models=sorted(executed_models),execution_import_closure=before,
        target_import_closure=after,fixture_evidence_transfer=False))


def scientific_projection(binding_source, finite_source, ab_source, current, executed_models):
    rows=[]
    binding_old=verify_origin(binding_source,'binding')
    finite_old=verify_origin(finite_source,'finite')
    ab_old=verify_origin(ab_source,'full_native')
    for category in ('python_version','dependencies','gama_config','gama_bundles','gis','configuration_fixtures','launcher'):
        require(current[category]==binding_source[category], 'Target scientific/runtime context changed: '+category)
    require(current['native_kernel']['sha256']==binding_source['native_kernel']['sha256']==ab_source['native_kernel']['sha256'], 'Target native bundle differs from validated execution')
    for relative in binding_source['gaml']:
        native_model_projection(rows,binding_old,relative,executed_models['binding'])
    for name in ('RanrKernel.java','RanrGamlAdditions.java','NativeRoadDriving.java','NativeMobil.java',
                 'GAMA_TRAFFIC_LICENSE.txt','GAMA_TRAFFIC_SOURCE.md'):
        projection(rows,binding_old,'scripts/java/'+name)
    for relative in binding_source['orchestrator']:
        if relative=='src/ranr/gama/fixed_step.py':
            fixed_step_projection(rows,binding_old)
    # The actually imported native execution boundary stays exact; optimizer,
    # campaign and receipt modules are not part of these native fixture runs.
    for relative in ('src/ranr/paths.py','src/ranr/gama/headless.py','src/ranr/gama/contracts.py',
                     'src/ranr/gama/evidence.py','src/ranr/gama/validation.py','src/ranr/gama/native_kernel.py',
                     'src/ranr/gama/execution.py','src/ranr/gama/monitoring.py'):
        projection(rows,binding_old,relative)
    for relative in ('models/Mobility.gaml','models/ChargingService.gaml','models/ranr/Fleet.gaml'):
        projection(rows,finite_old,relative,without_trace(finite_old/relative),without_trace(ROOT/relative),
                   'exact after removing named disabled phase trace hooks only')
    for name in ('ranr_advance_physics','ranr_register_attempt','ranr_collect_terminal_events'):
        relative='models/ranr/Runtime.gaml';prefix='action '+name
        projection(rows,finite_old,relative,block(finite_old/relative,prefix),block(ROOT/relative,prefix),'physical action '+name)
    for name in ('NativeRoadDriving.java','NativeMobil.java'):
        projection(rows,finite_old,'scripts/java/'+name)
    relative='models/ranr/Math.gaml';prefix='map<string,unknown> ranr_service_schedule_clock('
    projection(rows,finite_old,relative,block(finite_old/relative,prefix),block(ROOT/relative,prefix),'physical service scheduler')
    relative='scripts/java/RanrKernel.java';old_methods=java_methods(finite_old/relative);new_methods=java_methods(ROOT/relative)
    require({'schedule','scheduleRaw'}<=old_methods.keys(), 'Missing native physical scheduler source')
    for name, bodies in old_methods.items():
        if name not in ('estimate','shadow'):
            projection(rows,finite_old,relative,json.dumps(bodies),json.dumps(new_methods.get(name)),
                       'unchanged finite physical Java method '+name)
    for old, scope in ((finite_old,'finite'),(ab_old,'AB raw F04/objective')):
        relative='src/ranr/gama/contracts.py';a,b=functions(old/relative),functions(ROOT/relative)
        for name,node in a.items():
            if name!='validate_configuration':
                projection(rows,old,relative,ast_value(node),ast_value(b[name]),scope+' validator '+name)
    # All production physical/forecast GAML and Java are identical to full A/B;
    # main.gaml differs only by the explicitly exported P01 GUI parameter.
    for relative in ab_source['gaml']:
        if relative=='models/main.gaml':
            line='    parameter "Continuous time prediction (P01; restart required)" category:"Research clock" var:ranr_prediction_physical_clock;\n'
            text=(ROOT/relative).read_text();require(text.count(line)==1,'Expected explicit P01 GUI parameter')
            projection(rows,ab_old,relative,(ab_old/relative).read_text(),text.replace(line,''),'GUI parameter addition only')
        else:
            native_model_projection(rows,ab_old,relative,executed_models['full_native'])
    return rows


def verify_binding(inputs, projection_rows):
    proof=read(inputs['binding']);require(proof.get('passed') is True,'Native binding did not pass')
    old=verify_origin(proof['source'],'binding')
    registration=read(proof['dependencies'][0])
    require(registration['kind']=='native_temporal_binding_registration'
            and registration['source_commit']==TRUSTED_COMMITS['binding']
            and registration['source']==proof['source'], 'Binding registration execution source differs')
    require(proof['calibration']['sha256']==CALIBRATION_SHA256, 'Unreviewed calibration prior')
    for item in proof['dependencies']:
        verify_reference(item)
    # Execute the frozen historical verifier in its own import context, read-only.
    statement=('from pathlib import Path; import sys; from ranr.gama.evidence import read_evidence; '
        'from ranr.gama.fixed_step import verify_temporal_binding; '
        'p=read_evidence(Path(sys.argv[1])); verify_temporal_binding(p,p["temporal_profile"]); print("VERIFIED_HISTORICAL_NATIVE_BINDING")')
    result=subprocess.run([sys.executable,'-B','-c',statement,str(verify_reference(inputs['binding']))],
        env={**os.environ,'RANR_WORKSPACE':str(old),'PYTHONPATH':str(old/'src'),'PYTHONDONTWRITEBYTECODE':'1'},
        cwd=old,text=True,capture_output=True,check=True,timeout=60)
    require('VERIFIED_HISTORICAL_NATIVE_BINDING' in result.stdout,'Historical native binding verifier failed')
    for row in proof['rows']:
        fixture=read(row['native_fixture'])
        require(fixture['resources'] and all(r['exit_code']==0 for r in fixture['resources']), 'Native binding process failed')
        for item in fixture['python_execution'].values():
            path=Path(item['path']);relative=path.relative_to(old).as_posix()
            require(digest(path)==item['sha256']==proof['source']['orchestrator'][relative], 'Historical executed Python changed')
            if relative!='src/ranr/gama/fixed_step.py':
                projection(projection_rows,old,relative)
    return proof


def inspect(inputs):
    from .headless import provenance, validate_native_result
    from .contracts import validate_configuration, validate_fitness, rescore_components, TERMINAL
    from .fixed_step import verify_fixed_step_physics
    require(set(inputs)==set(TRUSTED_EVIDENCE), 'Missing reviewed evidence root')
    for name,item in inputs.items():
        require(item.get('sha256')==TRUSTED_EVIDENCE[name], 'Foreign/unreviewed evidence root: '+name)
        verify_reference(item)
    current=provenance()
    finite=read(inputs['finite_native']);energy=read(inputs['finite_energy']);binding=read(inputs['binding'])
    require(finite.get('passed') is True and energy.get('passed') is True
            and finite['source']==energy['source'], 'Finite native energy execution identity differs')
    finite_old=verify_origin(finite['source'],'finite')
    for item in energy['dependencies']:
        verify_reference(item)
    ab=read(inputs['ab_registration'])
    require(ab.get('source_commit')==TRUSTED_COMMITS['full_native'], 'Foreign full-native execution source')
    require(len(ab.get('jobs',[]))==2, 'Registered full-native AB pair missing')
    ab_source=load(Path(ab['jobs'][0]['output'])/'RESULT.json')['source']
    # Use actual immutable fixture receipts, not a caller-supplied exclusion list.
    # Each historical checkout only needs roots it actually executed; later
    # temporal fixtures need not exist in an earlier full-native checkout.
    executed_models=dict(binding={read(row['native_fixture'])['model'] for row in binding['rows']},
                         full_native={job['model'] for job in ab['jobs']})
    rows=scientific_projection(binding['source'],finite['source'],ab_source,current,executed_models)
    binding=verify_binding(inputs,rows)
    step=binding['temporal_profile']['step_seconds']
    physical=verify_fixed_step_physics(SimpleNamespace(step_seconds=step),finite,energy)
    selected=[]
    from .monitoring import classify_console
    for item in finite['dependencies']:
        fixture=read(item)
        if (fixture.get('parameters') or {}).get('step',[None,None])[1]!=step:
            continue
        require(fixture['source']==finite['source'] and fixture['marker'] in fixture['console']
                and not classify_console(fixture['console'])[0]
                and fixture['model_sha256']==digest(finite_old/fixture['model'])
                and fixture['resources'] and all(r['exit_code']==0 for r in fixture['resources']), 'Finite native fixture identity/assertion failed')
        for module in fixture['python_execution'].values():
            path=Path(module['path']);relative=path.relative_to(finite_old).as_posix()
            require(digest(path)==module['sha256']==finite['source']['orchestrator'][relative], 'Finite native Python execution drift')
        projection(rows,finite_old,fixture['model'])
        selected.append(item)
    require(len(selected)==23,'Expected reviewed selected-step native fixture coverage')
    full=[]
    for job in ab['jobs']:
        folder=Path(job['output']);manifest=load(folder/'manifest.json');result=load(folder/'RESULT.json')
        require(manifest.get('status')=='complete' and manifest['source_commit']==TRUSTED_COMMITS['full_native']
                and result['source']==ab_source, 'Full-native sealed execution identity differs')
        for name,sha in manifest['artifact_hashes'].items():
            require(digest(folder/name)==sha,'Full-native sealed artifact changed: '+name)
        require(job['parameters']['ranr_prediction_physical_clock']==['BOOL','true'], 'Registered P01 mode changed')
        config={**job['config'],'prediction_physical_clock':True};native=folder/'native'
        actual_config=load(native/'configuration.json')
        validate_configuration(actual_config,config)
        require(actual_config['incremental_externality'] is job['incremental'], 'Registered DES execution mode differs')
        actual=validate_native_result(native,config);record=load(folder/'F04.json')
        require(record['passed'] is True and record['before_fitness'] is True and actual==record['proof'],'Full-native raw F04 mismatch')
        verify_reference(record['validator'])
        metrics=load(native/'metrics.json');validate_fitness(metrics)
        require(abs(rescore_components(metrics['objective_components'])-metrics['operational_objective'])<=1e-6,'Full-native objective decomposition mismatch')
        queues={};starts=0
        for event in csv.DictReader((native/'events.csv').open()):
            key=(event['request_id'],event.get('token',''),event.get('leg',''));sid=int(event['station_sid'])
            queue=queues.setdefault(sid,[]);kind=event['terminal_record']
            if kind=='arrival':queue.append(key)
            elif kind=='service_started':
                require(queue and queue.pop(0)==key,'Observed full-native FIFO mismatch');starts+=1
            elif kind in TERMINAL or kind=='service_completed':
                if key in queue:queue.remove(key)
        require(starts>0 and not any(queues.values()), 'Unresolved observed FIFO queue')
        full.append(dict(manifest=reference(folder/'manifest.json'),execution_source=result['source'],
            configuration=reference(native/'configuration.json'),raw_F04=actual,FIFO_starts=starts,
            original_F04=reference(folder/'F04.json'),incremental_DES=job['incremental']))
    return dict(target_source=current,projection=rows,execution_sources=dict(binding=binding['source'],
        finite=finite['source'],full_native=ab_source),temporal_profile=binding['temporal_profile'],
        calibration=binding['calibration'],finite_physics=physical,finite_native_fixtures=selected,
        full_native=full,binding=inputs['binding'])


def build_compatibility(*, temporal_binding, finite_validation, energy_regression, ab_registration, output):
    """Build after committing; all origin evidence stays untouched."""
    require(not git(ROOT,'status','--porcelain'),'Commit target source before compatibility construction')
    inputs={name:reference(Path(path)) for name,path in dict(binding=temporal_binding,
        finite_native=finite_validation,finite_energy=energy_regression,ab_registration=ab_registration).items()}
    reviewed=inspect(inputs)
    proof=dict(kind=KIND,scopes=list(SCOPES),target_checkout=str(ROOT),target_commit=git(ROOT,'rev-parse','HEAD'),
        inputs=inputs,**reviewed,global_source_equivalence=False,scientific_gate_transfer=False,
        MODEL=False,MC_accuracy_transfer=False,predictive_acceptance_transfer=False,
        scope='Selected-step finite physics, native clock/v5 load binding and observed full-native raw F04/FIFO only. Historical execution sources preserved.')
    write_json(Path(output),proof)
    return verify_compatibility(output)


def verify_compatibility(path, *, config=None):
    """Recompute raw checks/projections; refuses foreign/stale/incomplete adapters."""
    from .headless import provenance
    from .fixed_step import temporal_profile
    proof=load(path)
    require(proof.get('kind')==KIND and proof.get('scopes')==list(SCOPES), 'Wrong/incomplete compatibility scope')
    require(proof.get('global_source_equivalence') is False and proof.get('scientific_gate_transfer') is False
            and proof.get('MODEL') is False and proof.get('MC_accuracy_transfer') is False
            and proof.get('predictive_acceptance_transfer') is False, 'Global scientific gate transfer forbidden')
    require(proof.get('target_checkout')==str(ROOT) and proof.get('target_commit')==git(ROOT,'rev-parse','HEAD')
            and proof.get('target_source')==provenance(), 'Foreign/stale compatibility target source')
    require(bool(proof.get('projection')), 'Missing scientific dependency projection')
    checked=inspect(proof['inputs'])
    for key,value in checked.items():
        require(proof.get(key)==value,'Evidence/projection changed: '+key)
    if config is not None:
        require(temporal_profile(config)==proof['temporal_profile'],'Compatibility temporal profile differs')
        require(config.calibration and digest(Path(config.calibration))==proof['calibration']['sha256'], 'Compatibility calibration differs')
    return proof
