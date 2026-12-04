"""Limited calibration import after reviewed scheduler execution acceleration.

Historical simulation/calibration identities stay separate. All downstream
scientific gates are new; finite equality evidence is not global equivalence.
"""
import ast
import csv
import json
from pathlib import Path
import subprocess
import sys
import threading
from ranr.paths import ROOT,digest

KIND='native_scheduler_acceleration_calibration_import'
SCOPE=dict(calibration_values_unchanged=True,global_source_equivalence=False,
    historical_source_unchanged=True,optimizer_checkpoint_transfer=False,
    optimizer_model_transfer=False,native_smoke_transfer=False,
    downstream_gate_transfer=False,requires_new_dependent_gates=True,
    reference_max_samples=32768,candidate_max_samples=8192,thresholds_unchanged=True,
    scheduler_execution_revision_only=True)
PARENT=ROOT.parent.parent/'mc_v2_recovery_20261030/source'
_CACHE=set()
_LOCK=threading.Lock()


def require(value,reason):
    if not value:raise ValueError(reason)


def checked_ref(ref):
    p=Path(ref['path'])
    require(p.is_file() and digest(p)==ref['sha256'],'Acceleration evidence changed: '+str(p))
    return p


def read_ref(ref):return json.loads(checked_ref(ref).read_text())


def source_scope(parent,current):
    require(set(parent)==set(current),'Acceleration source categories changed')
    for category in parent:
        if category not in ('gaml','orchestrator'):
            require(parent[category]==current[category],'Acceleration cannot change '+category)
    changed={p for p in set(parent['gaml'])|set(current['gaml'])
             if parent['gaml'].get(p)!=current['gaml'].get(p)}
    require(changed=={'models/ranr/Math.gaml'},'Only the reviewed scheduler may change')
    expected=ROOT.parent.parent/'mc_acceleration_20261030/variants/arrays_sparse/models/ranr/Math.gaml'
    require(digest(ROOT/'models/ranr/Math.gaml')==digest(expected),'Scheduler differs from tested Math-only prototype')
    changed_python={p for p in set(parent['orchestrator'])|set(current['orchestrator'])
                    if parent['orchestrator'].get(p)!=current['orchestrator'].get(p)}
    names={'acceleration_transition.py','mc_transition.py','calibration_import.py','recovery_transition.py','evidence.py'}
    require(changed_python=={'src/ranr/gama/'+p for p in names},'Unreviewed acceleration orchestration delta')
    for name,fn_name in [('mc_transition.py','verify_certificate'),
                         ('recovery_transition.py','verify_certificate'),
                         ('calibration_import.py','verify_record')]:
        a=ast.parse((PARENT/'src/ranr/gama'/name).read_text())
        b=ast.parse((ROOT/'src/ranr/gama'/name).read_text())
        fn=next(n for n in b.body if isinstance(n,ast.FunctionDef) and n.name==fn_name)
        require(isinstance(fn.body[0],ast.If) and KIND in ast.unparse(fn.body[0].test),'Typed acceleration dispatch missing')
        del fn.body[0]
        require(ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False),'Parent verifier changed: '+name)
    a=ast.parse((PARENT/'src/ranr/gama/evidence.py').read_text())
    b=ast.parse((ROOT/'src/ranr/gama/evidence.py').read_text())
    class RemoveType(ast.NodeTransformer):
        def visit_Set(self,node):
            node.elts=[x for x in node.elts if not(isinstance(x,ast.Constant) and x.value==KIND)]
            return self.generic_visit(node)
    require(ast.dump(a,include_attributes=False)==ast.dump(RemoveType().visit(b),include_attributes=False),
            'Evidence code changed beyond typed calibration collection dispatch')
    for category in ('gaml','orchestrator'):
        for path,sha in parent[category].items():require(digest(PARENT/path)==sha,'Frozen parent changed: '+path)
    return sorted(changed|changed_python)


def verify_certificate(proof,calibration_path=None):
    from .headless import provenance
    current=provenance()
    require(proof.get('kind')==KIND and proof.get('passed') is True and proof.get('source')==current
            and proof.get('scope')==SCOPE,'Current-source limited acceleration certificate required')
    for ref in proof['dependencies']:checked_ref(ref)
    authority=read_ref(proof['migration_authorization'])
    require(authority.get('approved') is True and authority.get('before_stop_require_native_and_compatibility_pass') is True
            and authority.get('no_change_to_data_seed_caps_thresholds') is True,
            'Explicit conditional controlled migration approval required')
    proposal=read_ref(authority['proposal'])
    require(proposal['reference_max']==32768 and proposal['candidate_max']==8192 and proposal['seed']==900001,
            'Acceleration exceeds approved MC protocol')
    require(proof['patch']==proposal['patch'],'Patch identity differs from approved proposal')
    checked_ref(proof['patch'])
    parent=read_ref(proof['parent_certificate'])
    require(parent['kind']=='bounded_mc_recovery_calibration_import' and parent['passed']
            and proof['reviewer_parent_source']==parent['source'],'Wrong accepted MCv2 parent')
    require(proof['reviewed_changes']==source_scope(parent['source'],current),'Acceleration source scope changed')
    for field in ('parent_source','execution_source','calibration','runs'):
        require(proof[field]==parent[field],'Historical identity changed: '+field)
    path=checked_ref(proof['calibration'])
    if calibration_path is not None:require(path.resolve()==Path(calibration_path).resolve(),'Calibration path changed')
    native_path=checked_ref(proof['native_validation'])
    from .evidence import verify_native
    native=verify_native(native_path)
    require(native['source']==current and native.get('compile_checked') is True and len(native['dependencies'])==51,
            'New-source compiled complete51 native fixtures required')
    domain=read_ref(proof['domain_equivalence'])
    require(domain['source']==current and domain.get('passed') is True and domain['calibration']==proof['calibration']
            and domain['steps']==[1,60] and domain['cases_each_step']==7883,
            'Finite calibration-domain physical equivalence missing')
    for ref in domain['dependencies']:checked_ref(ref)
    for row in domain['results']:
        require(json.loads(checked_ref(row['original']).read_text())==json.loads(checked_ref(row['current']).read_text()),
                'Calibration-domain physics changed; stop for data applicability review')
    mc=read_ref(proof['mc32_equivalence'])
    require(mc['source']==current and mc.get('passed') is True and mc['samples']==32 and mc['seed']==900001
            and mc['calibration']==proof['calibration'],'Current-source native MC32 binding missing')
    with checked_ref(mc['original']).open() as a,checked_ref(mc['current']).open() as b:
        left,right=list(csv.DictReader(a)),list(csv.DictReader(b))
    require(left==right and len(left)==165,'New-source full165 MC32 changed numerical outputs')
    engineering=read_ref(proof['engineering'])
    require(engineering['passed'] is True and engineering['source']==current
            and engineering['native_acceptance'] is False,'New-source guard test evidence missing')
    for ref in engineering['dependencies']:checked_ref(ref)
    verifier=checked_ref(proof['parent_verifier'])
    key=(proof['parent_certificate']['sha256'],digest(verifier),json.dumps(current,sort_keys=True))
    with _LOCK:
        if key not in _CACHE:
            result=subprocess.run([sys.executable,'-B',str(verifier)],capture_output=True,text=True,timeout=180,check=True)
            receipt=json.loads(result.stdout.splitlines()[-1])
            require(receipt['passed'] and receipt['source']==parent['source']
                    and receipt['certificate_sha256']==proof['parent_certificate']['sha256'],
                    'Unmodified parent verifier did not accept its own historical certificate')
            _CACHE.add(key)
    return proof
