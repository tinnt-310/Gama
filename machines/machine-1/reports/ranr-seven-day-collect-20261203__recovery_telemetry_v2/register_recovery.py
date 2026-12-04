"""Register one fresh robot run after verified telemetry repair; preserve the valid fixed run."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import xml.etree.ElementTree as ET
from ranr.gama.headless import provenance
from ranr.gama.native_kernel import registration
from verify_fixed_compatibility import verify

BASE = Path(__file__).resolve().parent
ORIGINAL = BASE.parent
SOURCE = BASE/'source'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    if path.exists():
        raise FileExistsError('Refuse to replace registered recovery input: '+str(path))
    path.write_text(json.dumps(value,indent=2)+'\n')


if (BASE/'COLLECT_PLAN.json').exists():
    raise FileExistsError('Recovery is already registered')
tests = ET.parse(BASE/'PYTEST_FULL.xml').getroot()
suites = list(tests.iter('testsuite'))
if (not suites or sum(int(x.get('failures','0'))+int(x.get('errors','0')) for x in suites)
        or sum(int(x.get('tests','0')) for x in suites) != 596):
    raise ValueError('Current root regression evidence required')
native = json.loads((BASE/'NATIVE_PREFLIGHT.json').read_text())
parity = json.loads((BASE/'ROBOT_CITY_SMOKE_PARITY.json').read_text())
if native['status'] != 'PASS' or not parity['physical_parity_passed']:
    raise ValueError('Current actual native verification required')
compatibility = verify()
if compatibility != json.loads((BASE/'FIXED_PHYSICAL_COMPATIBILITY_REPORT.json').read_text()):
    raise ValueError('Fixed compatibility evidence changed')
for mode in ('fixed_station','mobile_robot'):
    manifest = next((BASE/('smoke_'+mode)).rglob('manifest.json'))
    if json.loads(manifest.read_text())['status'] != 'complete':
        raise ValueError('Full-fleet native smoke incomplete')
if 'ACTUAL_NATIVE_HEAP8192_EXPORT_PASS' not in (BASE/'NATIVE_HEAP_8192.log').read_text():
    raise ValueError('Actual 8GiB native profile not verified')
configs = BASE/'registered_configs'
configs.mkdir(exist_ok=False)
jobs = {}
old_plan = json.loads((ORIGINAL/'COLLECT_PLAN.json').read_text())
for mode in ('fixed_station','mobile_robot'):
    target = configs/(mode+'.json')
    target.write_bytes((ORIGINAL/'registered_configs'/(mode+'.json')).read_bytes())
    output = (Path(old_plan['jobs'][mode]['output']) if mode == 'fixed_station' else
              SOURCE/'outputs/gama_ranr/collection/mobile_robot/seven_day_seed800001_telemetry_v2')
    if mode == 'mobile_robot' and output.exists():
        raise FileExistsError('Fresh robot output is already present')
    jobs[mode] = dict(configuration=str(target),configuration_sha256=digest(target),
        expected_configuration=old_plan['jobs'][mode]['expected_configuration'],output=str(output))
paths = [SOURCE/Path(p.decode()) for p in subprocess.check_output(
    ['git','-C',str(SOURCE),'ls-files','-z']).split(b'\0') if p]
kernel = registration()
paths += [Path(item['path']) for item in kernel['artifacts']]
paths += [BASE/'kernel/build.json']
files = []
for path in sorted(set(paths)):
    if path.is_symlink():
        files.append(dict(path=str(path),sha256=hashlib.sha256(os.readlink(path).encode()).hexdigest(),symlink=True))
    else:
        files.append(dict(path=str(path),sha256=digest(path)))
write(BASE/'SOURCE_FREEZE.json',dict(source_commit=subprocess.check_output(
    ['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip(),provenance=provenance(),files=files))
plan = dict(registration='seven-day-telemetry-recovery-v2',preflight_passed=True,
    source_commit=subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip(),
    source_freeze_sha256=digest(BASE/'SOURCE_FREEZE.json'),control_sha256=digest(BASE/'campaign.py'),
    java_heap_mib=8192,java_gc='serial',admission_min_available_kib=11*1024*1024,
    driver_wall_timeout_seconds=None,jobs=jobs,
    fixed_compatibility_sha256=digest(BASE/'FIXED_PHYSICAL_COMPATIBILITY_REPORT.json'),
    source_identity='Fixed retains its original frozen source; robot uses corrected frozen successor. Fixed-only noninterference is verified, not whole-source byte identity.',
    calibration_import_gate_granted=False,
    original_robot_failure_inventory=str(ORIGINAL/'ROBOT_FAILED_INVENTORY.json'),
    original_robot_failure_inventory_sha256=digest(ORIGINAL/'ROBOT_FAILED_INVENTORY.json'),
    no_calibration_training_heldout=True)
write(BASE/'COLLECT_PLAN.json',plan)
write(BASE/'CAMPAIGN_STATE.json',dict(status='RUNNING',jobs={
    'fixed_station':dict(status='COMPLETED',result=compatibility['original_fixed']),
    'mobile_robot':dict(status='PENDING')}))
for reference in files:
    path = Path(reference['path'])
    if not path.is_symlink():
        path.chmod(path.stat().st_mode & ~0o222)
(BASE/'campaign.py').chmod(0o444)
(BASE/'verify_fixed_compatibility.py').chmod(0o444)
print(json.dumps(dict(status='REGISTERED_VERIFIED_RECOVERY',files_frozen=len(files),
                     source_commit=plan['source_commit'],fresh_robot_output=jobs['mobile_robot']['output'])),flush=True)
