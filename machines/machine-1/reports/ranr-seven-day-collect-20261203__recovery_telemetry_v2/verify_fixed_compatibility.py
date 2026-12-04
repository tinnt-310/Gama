"""Verify narrow fixed-Collect noninterference; never grants a calibration import gate."""
import hashlib
import json
from pathlib import Path
import subprocess

BASE = Path(__file__).resolve().parent
ORIGINAL = BASE.parent
OLD = ORIGINAL / 'source'
NEW = BASE / 'source'


def read(path):
    return json.loads(path.read_text())


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            value.update(block)
    return value.hexdigest()


def verify():
    expected = {'extensions/ranrkernel/build.json','extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar',
        'models/ranr/Runtime.gaml','scripts/java/VinfastHarness.java','scripts/java/VinfastInfrastructure.java',
        'src/ranr/gama/infrastructure.py','tests/test_robot_telemetry_precision.py'}
    changed = set(subprocess.check_output(['git','-C',str(NEW),'diff','--name-only','e2f31f9','HEAD'],text=True).splitlines())
    if changed != expected or subprocess.check_output(['git','-C',str(NEW),'status','--porcelain','--untracked-files=no'],text=True):
        raise ValueError('Source delta is not the reviewed telemetry-only change')
    before = (OLD/'models/ranr/Runtime.gaml').read_text()
    after = (NEW/'models/ranr/Runtime.gaml').read_text()
    old_line = '            save (ranr_stations collect ["sid"::each.ranr_sid,"name"::each.name,"state"::each.robot_state]) to:ranr_output+"/robot_ledger.json" format:"json";'
    new_line = '            save (ranr_stations collect ["sid"::each.ranr_sid,"name"::each.name,"state"::ranr_kernel_robot(["action"::"export_telemetry","state"::each.robot_state])]) to:ranr_output+"/robot_ledger.json" format:"json";'
    if (before.count(old_line) != 1 or after.count(new_line) != 1
            or after.replace(new_line,old_line) != before
            or 'if charging_system_mode="mobile_robot" {\n'+old_line not in before):
        raise ValueError('Runtime change is not exclusively the mobile final export guard')
    java_old = (OLD/'scripts/java/VinfastInfrastructure.java').read_text()
    java_new = (NEW/'scripts/java/VinfastInfrastructure.java').read_text()
    def fleet(text):
        return text[text.index('    public static Map<String,Object> fleet('):text.index('    static final class Engine')]
    if fleet(java_old) != fleet(java_new):
        raise ValueError('Fleet execution changed')
    for name in ('RanrKernel.java','NativeRoadDriving.java','NativeMobil.java','RanrGamlAdditions.java'):
        if digest(OLD/'scripts/java'/name) != digest(NEW/'scripts/java'/name):
            raise ValueError('Shared execution changed: '+name)
    python_old = (OLD/'src/ranr/gama/infrastructure.py').read_text()
    python_new = (NEW/'src/ranr/gama/infrastructure.py').read_text()
    if python_old.split('def validate_robot_state')[0].rstrip() != python_new.split('TELEMETRY_TOTALS =')[0].rstrip():
        raise ValueError('Fixed fleet validation or configuration changed')
    plan = read(BASE/'SMOKE_PLAN.json')['fixed_station']
    old_folder = Path(plan['old_reference'])
    smoke = list(Path(plan['output']).rglob('manifest.json'))
    if len(smoke) != 1:
        raise ValueError('Need exactly one actual successor fixed smoke')
    new_folder = smoke[0].parent
    old_manifest, new_manifest = read(old_folder/'manifest.json'), read(smoke[0])
    if (new_manifest['status'] != 'complete' or old_manifest['config'] != new_manifest['config']
            or new_manifest['config']['charging_system_mode'] != 'fixed_station'
            or new_manifest['config']['collection_policy'] != 'shortest_path'
            or not read(new_folder/'physical_validation.json')['passed']):
        raise ValueError('Fixed native parity execution/configuration missing')
    names = read(ORIGINAL/'REPRODUCIBILITY.json')['fixed_station']['artifact_comparison'].keys()
    comparisons = {name:dict(old=digest(old_folder/name),new=digest(new_folder/name)) for name in names}
    if any(v['old'] != v['new'] for v in comparisons.values()):
        raise ValueError('Fixed physical/input/native artifact parity failed')
    completed = read(ORIGINAL/'CAMPAIGN_STATE.json')['jobs']['fixed_station']['result']
    full = Path(completed['folder'])
    manifest = read(full/'manifest.json')
    if (manifest['status'] != 'complete' or not manifest['dataset_verified']
            or manifest['config']['charging_system_mode'] != 'fixed_station'
            or digest(full/'manifest.json') != completed['manifest_sha256']):
        raise ValueError('Original full fixed dataset is not its sealed verified identity')
    for name,expected_hash in manifest['artifact_hashes'].items():
        if digest(full/name) != expected_hash:
            raise ValueError('Original fixed artifact changed: '+name)
    stress = read(BASE/'NUMERICAL_STRESS_REPORT.json')
    native = read(BASE/'NATIVE_PREFLIGHT.json')
    if (not stress['physical_state_jobs_events_bitwise_equivalent']
            or stress['results']['new']['validation_failure'] or native['status'] != 'PASS'):
        raise ValueError('Actual successor native numerical/physical verification missing')
    return dict(status='SCOPED_FIXED_COLLECT_NONINTERFERENCE_VERIFIED',
        original_source_commit='e2f31f9e14d096de84c6064a4f91941cf3df936f',
        target_source_commit=subprocess.check_output(['git','-C',str(NEW),'rev-parse','HEAD'],text=True).strip(),
        original_fixed=completed,source_delta=sorted(changed),fixed_smoke_artifacts=comparisons,
        original_smoke_manifest_sha256=digest(old_folder/'manifest.json'),
        successor_smoke_manifest_sha256=digest(smoke[0]),
        scope='Fixed-station Shortest Path Collect at unchanged physical/driver/fleet/road configuration. Static guarded delta plus actual native artifact parity; not whole-source byte identity.',
        calibration_import_gate_granted=False,calibration_acceptance=False,scientific_acceptance=False,
        original_robot_failure_preserved=True,
        dependencies={str(p):digest(p) for p in [Path(__file__),BASE/'SMOKE_PLAN.json',BASE/'NUMERICAL_STRESS_REPORT.json',BASE/'NATIVE_PREFLIGHT.json',BASE/'PYTEST_FULL.xml']})


if __name__ == '__main__':
    result = verify()
    target = BASE/'FIXED_PHYSICAL_COMPATIBILITY_REPORT.json'
    if target.exists() and read(target) != result:
        raise ValueError('Refuse to overwrite a different compatibility report')
    target.write_text(json.dumps(result,indent=2)+'\n')
    print(result['status'],flush=True)
