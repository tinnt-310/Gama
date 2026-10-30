"""Typed, explicitly approved MC-cap amendment; immutable parent evidence.

No physics, calibration, predictor, RNG, optimizer or acceptance threshold change.
The current MC/physical/predictive/model/smoke/performance gates must run anew.
"""
import ast
import json
from pathlib import Path
import subprocess
import sys
import threading
from ranr.paths import ROOT,digest

KIND='bounded_mc_recovery_calibration_import'
SCOPE=dict(calibration_values_unchanged=True,physical_execution_unchanged=True,
    global_source_equivalence=False,optimizer_checkpoint_transfer=False,
    optimizer_model_transfer=False,native_smoke_transfer=False,
    pretraining_native_results_review_only=True,requires_new_native_optimizer_smoke=True,
    reference_max_samples=32768,candidate_max_samples=8192,thresholds_unchanged=True,
    original_MC_failure_preserved=True,requires_new_dependent_gates=True)
_CACHE=set()
_LOCK=threading.Lock()


def require(value,reason):
    if not value:raise ValueError(reason)


def checked_ref(ref):
    p=Path(ref['path'])
    require(p.is_file() and digest(p)==ref['sha256'],'MC v2 evidence changed: '+str(p))
    return p


def read_ref(ref):return json.loads(checked_ref(ref).read_text())


def validate_authority(authority):
    require(authority.get('kind')=='user_approved_bounded_MC_v2_amendment'
        and authority.get('approved') is True,'Explicit MC v2 approval required')
    require(authority.get('reference_max_samples')==32768
        and authority.get('candidate_max_samples')==8192 and authority.get('seed')==900001,
        'Unapproved MC cap/seed')
    require(all(authority.get(k) is True for k in ('thresholds_unchanged',
        'data_calibration_unchanged','no_automatic_further_extension',
        'official_training_conditional_only','existing_MC_v1_failure_preserved'))
        and authority.get('held_out_720') is False,'MC v2 approval scope changed')
    proposal=read_ref(authority['proposal'])
    require(proposal['reference_cap']=={'old':16384,'proposed':32768}
        and proposal['candidate_cap']=={'old':4096,'proposed':8192}
        and proposal['thresholds']=={'mean':1,'p95':5,'externality':5}
        and proposal['reference_factor']==.5 and proposal['minimum_pass_fraction']==.95,
        'Approved MC proposal changed')


def source_scope(parent,current,parent_root):
    require(set(parent)==set(current),'MC source categories changed')
    for category in parent:
        if category!='orchestrator':
            require(parent[category]==current[category],'MC amendment cannot change '+category)
    a,b=parent['orchestrator'],current['orchestrator']
    changed={p for p in set(a)|set(b) if a.get(p)!=b.get(p)}
    expected={'src/ranr/gama/'+name for name in ('benchmarking.py','calibration_import.py',
        'recovery_transition.py','evidence.py','mc_transition.py')}
    require(changed==expected,'Unreviewed MC source delta: '+str(changed^expected))
    for path,sha in a.items():require(digest(parent_root/path)==sha,'Frozen parent changed: '+path)
    relative='src/ranr/gama/benchmarking.py'
    old=(parent_root/relative).read_text()
    require(old.count('while reference_samples <= 8192:')==1,'Unexpected original reference loop')
    revised=old.replace('while reference_samples <= 8192:','while reference_samples <= 16384:',1)
    revised=revised.replace('(32,64,128,256,512,1024,2048,4096) if n < reference_samples',
        '(32,64,128,256,512,1024,2048,4096,8192) if n < reference_samples',1)
    require((ROOT/relative).read_text()==revised,
        'MC implementation exceeded two approved cap edits; thresholds/scoring must remain exact')
    for filename,function in [('calibration_import.py','verify_record'),
                              ('recovery_transition.py','verify_certificate')]:
        relative='src/ranr/gama/'+filename
        original=ast.parse((parent_root/relative).read_text())
        reviewed=ast.parse((ROOT/relative).read_text())
        fn=next(n for n in reviewed.body if isinstance(n,ast.FunctionDef) and n.name==function)
        require(isinstance(fn.body[0],ast.If) and KIND in ast.unparse(fn.body[0].test),
            'Expected exact typed MC delegation')
        del fn.body[0]
        require(ast.dump(original,include_attributes=False)==ast.dump(reviewed,include_attributes=False),
            'MC delegation changed existing canonical verifier: '+filename)
    relative='src/ranr/gama/evidence.py'
    original=ast.parse((parent_root/relative).read_text())
    reviewed=ast.parse((ROOT/relative).read_text())
    class RemoveMCType(ast.NodeTransformer):
        def visit_Set(self,node):
            node.elts=[n for n in node.elts if not (isinstance(n,ast.Constant) and n.value==KIND)]
            return self.generic_visit(node)
    reviewed=RemoveMCType().visit(reviewed)
    require(ast.dump(original,include_attributes=False)==ast.dump(reviewed,include_attributes=False),
        'Evidence protocol changed beyond typed MC calibration import')
    return sorted(changed)


def verify_certificate(proof,calibration_path=None):
    if proof.get('kind') == 'native_scheduler_acceleration_calibration_import':
        from .acceleration_transition import verify_certificate as verify_acceleration
        return verify_acceleration(proof,calibration_path)
    from .headless import provenance
    current=provenance()
    require(proof.get('kind')==KIND and proof.get('passed') is True
        and proof.get('source')==current and proof.get('scope')==SCOPE,
        'Current-source typed MC v2 certificate required')
    for item in proof['dependencies']:checked_ref(item)
    authority=read_ref(proof['authorization']);validate_authority(authority)
    parent=read_ref(proof['parent_certificate'])
    require(parent.get('kind')=='optimizer_recovery_calibration_import' and parent.get('passed') is True,
        'Accepted RNG/scorer integration parent required')
    parent_root=ROOT.parent.parent/'autonomous_integration_20261027/source'
    require(Path(proof['parent_checkout']).resolve()==parent_root.resolve()
        and proof['reviewer_parent_source']==parent['source'],'Wrong registered parent checkout/source')
    require(source_scope(parent['source'],current,parent_root)==proof['reviewed_changes'],
        'MC source delta inventory changed')
    require(proof['parent_source']==parent['parent_source']
        and proof['execution_source']==parent['execution_source']
        and proof['calibration']==parent['calibration'] and proof['runs']==parent['runs']
        and proof['native_validation']==parent['native_validation'],
        'MC amendment changed historical execution/calibration identity')
    path=checked_ref(proof['calibration'])
    if calibration_path is not None:
        require(Path(calibration_path).resolve()==path.resolve(),'Wrong calibration path')
    engineering=read_ref(proof['engineering'])
    require(engineering.get('kind')=='bounded_MC_v2_guard_tests' and engineering.get('passed') is True
        and engineering['source']==current and engineering.get('native_acceptance') is False,
        'Current-source MC amendment engineering guards missing')
    for item in engineering['dependencies']:checked_ref(item)
    require(engineering['parent_engineering']==parent['engineering'],
        'Original189 tests must remain tied to original source')
    previous_engineering=read_ref(parent['engineering'])
    require(previous_engineering['passed'] and previous_engineering['source']==parent['source'],
        'Parent integrated finding checks changed')
    for item in previous_engineering['dependencies']:checked_ref(item)
    verifier=checked_ref(proof['parent_verifier'])
    key=(digest(checked_ref(proof['parent_certificate'])),digest(verifier),json.dumps(current,sort_keys=True))
    with _LOCK:
        if key not in _CACHE:
            result=subprocess.run([sys.executable,'-B',str(verifier)],capture_output=True,text=True,timeout=180,check=True)
            receipt=json.loads(result.stdout.splitlines()[-1])
            require(receipt.get('passed') is True and receipt['source']==parent['source']
                and receipt['certificate_sha256']==proof['parent_certificate']['sha256'],
                'Real frozen parent certificate verifier did not match')
            _CACHE.add(key)
    return proof
