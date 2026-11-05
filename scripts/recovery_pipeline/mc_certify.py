
if __name__ == '__main__':
    raise SystemExit('Historical recovery entry retired in this checkout. Use scripts/ranr_checked.py pipeline.')

"""Issue only the scoped compatibility certificate after real guard checks."""
from pathlib import Path
import json
import os
import sys
SOURCE=Path(__file__).resolve().parents[2]
ROOT=SOURCE.parent
BASE=ROOT.parent
os.environ.update(RANR_WORKSPACE=str(SOURCE),PYTHONDONTWRITEBYTECODE='1')
sys.path.insert(0,str(SOURCE/'src'))
from ranr.paths import write_json,digest
from ranr.gama.headless import provenance
from ranr.gama.evidence import reference,verify_native
from ranr.gama.mc_transition import KIND,SCOPE,source_scope,verify_certificate,require


def execute():
    current=provenance()
    parent_path=BASE/'autonomous_integration_20261027/certificate.json'
    parent=json.loads(parent_path.read_text())
    tests=[]
    for name in ('test_mc_v2','test_integration'):
        path=ROOT/'engineering_tests/results'/(name+'.json');record=json.loads(path.read_text())
        require(record['source']==current and record['all_unexpected_checks_pass']
            and not record['failures'] and not record['errors'] and not record['expected_failures'],
            'MC v2 affected guard batch did not pass: '+name)
        require(record['runner_sha256']==digest(SOURCE/'scripts/recovery_pipeline/run_tests.py'),
            'MC guard test harness changed')
        require(record['controller_sha256']==digest(SOURCE/'scripts/recovery_pipeline/controller.py'),
            'Controller differs from tested MC v2 implementation')
        tests.append(reference(path))
    engineering=dict(kind='bounded_MC_v2_guard_tests',passed=True,source=current,
        native_acceptance=False,parent_engineering=parent['engineering'],
        optimizer_and_scorer_bytes_unchanged=True,
        dependencies=[*tests,parent['engineering'],reference(SOURCE/'tests/recovery_integration/test_mc_v2.py'),
            reference(SOURCE/'scripts/recovery_pipeline/run_tests.py')])
    require(not (ROOT/'engineering_acceptance.json').exists(),'Do not overwrite accepted MC guards')
    write_json(ROOT/'engineering_acceptance.json',engineering)
    native=BASE/'calibration_source/outputs/gama_ranr/validation.json'
    paths=dict(authorization=ROOT/'authorization.json',engineering=ROOT/'engineering_acceptance.json',
        parent_certificate=parent_path,parent_verifier=Path(__file__).with_name('mc_parent_verify.py'))
    proof=dict(kind=KIND,passed=True,source=current,scope=SCOPE,
        reviewer_parent_source=parent['source'],parent_source=parent['parent_source'],
        execution_source=parent['execution_source'],parent_checkout=str(BASE/'autonomous_integration_20261027/source'),
        calibration=parent['calibration'],runs=parent['runs'],native_validation=parent['native_validation'],
        reviewed_changes=source_scope(parent['source'],current,BASE/'autonomous_integration_20261027/source'),
        **{k:reference(p) for k,p in paths.items()},
        dependencies=[*[reference(p) for p in paths.values()],
            *[reference(p) for p in sorted(Path(__file__).parent.glob('*.py'))]])
    verify_certificate(proof,BASE/'accepted_data_v5/calibration.json')
    require(not (ROOT/'certificate.json').exists(),'Do not overwrite accepted certificate')
    write_json(ROOT/'certificate.json',proof)
    original=json.loads(native.read_text())
    review={**original,'kind':'scoped_recovery_native_review','source':current,
        'execution_source':parent['parent_source'],'source_transition':reference(ROOT/'certificate.json'),
        'original_native_validation':reference(native)}
    path=SOURCE/'outputs/gama_ranr/validation.json';write_json(path,review);verify_native(path)
    config=json.loads((BASE/'autonomous_integration_20261027/base_config.json').read_text())
    config['calibration_import_certificate']=str(ROOT/'certificate.json')
    write_json(ROOT/'base_config.json',config)
    write_json(ROOT/'compatibility_acceptance.json',dict(kind='scoped_approved_MC_v2_compatibility',
        passed=True,source=current,certificate=reference(ROOT/'certificate.json'),
        native_review=reference(path),global_source_equivalence=False,
        original_native_suite_rerun=False,MC_accuracy_passed=False,native_optimizer_accepted=False,
        dependencies=[reference(ROOT/'certificate.json'),reference(path),reference(ROOT/'engineering_acceptance.json')]))
    print(json.dumps(dict(scoped_compatibility='PASS',native_physics='EXPLICIT_SCOPED_REVIEW',
        MC_accuracy='PENDING',native_optimizer='PENDING')))


if __name__=='__main__':execute()
