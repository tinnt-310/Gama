"""Strict raw-only import of the two sealed seven-day Collect episodes.

Historical producer identities remain unchanged. This gate grants neither a
calibration fit nor scientific/training acceptance; all ordinary raw validators
continue after this source-compatibility check.
"""
from pathlib import Path
import hashlib
import json
import subprocess
from ranr.paths import ROOT, digest, write_json

KIND = 'scoped_verified_collect_import_v1'
SCOPE = dict(raw_collection_import_only=True, historical_bytes_unchanged=True,
             global_source_equivalence=False, scientific_gate_transfer=False,
             calibration_acceptance=False, training_acceptance=False)
# Immutable evidence anchors are deliberately specific to these two episodes.
TRUSTED = {'fixed_manifest': '1fd594fbeb4ec0d7c27983da03378488b42c8436019b016a4a4608e77dfe2672', 'robot_manifest': '311e81bcf7b132caa8d7bb21a3380960af352dbacbf89a467c88680dd5673b5e', 'fixed_noninterference': '23055f821b325159fff6821597e8b6e2ee72c234e25b1fe59447a6d201b91934', 'smoke_plan': '3e251b4390aaeaedb8996414797dcfd8e5350c5d84dde3aabf66474b8b044cbc', 'native_preflight': 'fc0a6fa1622965bad67cbed650c314328d0e5434db6cd2f1e4ac98015dbaba32', 'stress': 'cc56f8d2636e6c7480d461959ecb8aa656e37df2ccee9af441b5ce063783dbc5'}
HOOK = '''        if proof.get('kind') == 'scoped_verified_collect_import_v1':
            from .collect_import import verify_certificate
            verify_certificate(compatibility, folder=folder)
        elif proof.get('kind') in '''
OLD_HOOK = "        if proof.get('kind') in "


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(ref):
    path = Path(ref['path'])
    require(digest(path) == ref['sha256'], 'Import evidence changed: ' + str(path))
    return json.loads(path.read_text())


def reference(path):
    path = Path(path).resolve()
    return dict(path=str(path), sha256=digest(path))


def kernel_identity(record):
    # Paths identify installation, while content hashes identify the same code.
    require(record['kind'] == 'native_GAMA_Java_operator', 'Wrong native backend')
    return record['sha256'], {Path(x['path']).name:x['sha256'] for x in record['artifacts']}


def verify_target(current, baseline):
    for category in baseline:
        if category in ('native_kernel', 'orchestrator'):
            continue
        require(current.get(category) == baseline[category], 'Target scientific/runtime dependency changed: ' + category)
    require(set(current) == set(baseline), 'Target source categories changed')
    require(kernel_identity(current['native_kernel']) == kernel_identity(baseline['native_kernel']),
            'Target kernel content changed')
    old, new = baseline['orchestrator'], current['orchestrator']
    changed = {p for p in old.keys() | new.keys() if old.get(p) != new.get(p)}
    require(changed == {'src/ranr/gama/evidence.py','src/ranr/gama/collect_import.py'},
            'Target orchestration delta exceeded optional raw gate')
    code = (ROOT/'src/ranr/gama/evidence.py').read_text()
    require(code.count(HOOK) == 1, 'Missing exact optional import hook')
    projected = code.replace(HOOK, OLD_HOOK)
    require(hashlib.sha256(projected.encode()).hexdigest() == old['src/ranr/gama/evidence.py'],
            'Ordinary validation/acceptance code changed')


def verify_inputs(inputs):
    require(set(inputs) == set(TRUSTED), 'Complete anchored import evidence required')
    values = {}
    for name, expected in TRUSTED.items():
        require(inputs[name]['sha256'] == expected, 'Unreviewed evidence root: ' + name)
        values[name] = read(inputs[name])
    fixed, robot = values['fixed_manifest'], values['robot_manifest']
    require(fixed['status'] == robot['status'] == 'complete'
            and fixed['dataset_verified'] and robot['dataset_verified'], 'Only verified raw episodes')
    report, plan = values['fixed_noninterference'], values['smoke_plan']
    require(report['status'] == 'SCOPED_FIXED_COLLECT_NONINTERFERENCE_VERIFIED'
            and report['calibration_import_gate_granted'] is False, 'Missing scoped noninterference review')
    for path, sha in report['dependencies'].items():
        require(digest(Path(path)) == sha, 'Historical dependency changed: ' + path)
    native, stress = values['native_preflight'], values['stress']
    require(native['status'] == 'PASS' and len(native['fixtures']) == 8
            and stress['physical_state_jobs_events_bitwise_equivalent'] is True
            and not stress['results']['new']['validation_failure'], 'Missing actual native evidence')
    job = plan['fixed_station']
    left = Path(job['old_reference'])
    manifests = list(Path(job['output']).rglob('manifest.json'))
    require(len(manifests) == 1, 'Ambiguous successor fixed smoke')
    right = manifests[0].parent
    require(digest(left/'manifest.json') == report['original_smoke_manifest_sha256']
            and digest(right/'manifest.json') == report['successor_smoke_manifest_sha256'], 'Smoke identity changed')
    a, b = json.loads((left/'manifest.json').read_text()), json.loads((right/'manifest.json').read_text())
    require(a['status'] == b['status'] == 'complete' and a['config'] == b['config']
            and a['config']['charging_system_mode'] == 'fixed_station', 'Smoke configuration/verification changed')
    for name, pair in report['fixed_smoke_artifacts'].items():
        require(digest(left/name) == pair['old'] == pair['new'] == digest(right/name), 'Fixed smoke parity changed: ' + name)
    return values


def verify_certificate(path, *, folder):
    from .headless import provenance
    proof = json.loads(Path(path).read_text())
    current = provenance()
    require(set(proof) == {'kind','passed','scope','source','target_commit','execution_source',
                           'charging_system_mode','runs','evidence'}, 'Unexpected certificate claims')
    require(proof.get('kind') == KIND and proof.get('passed') is True, 'Wrong raw import certificate')
    require(proof.get('scope') == SCOPE, 'Raw import scope/acceptance transfer changed')
    require(proof.get('source') == current, 'Current target source mismatch')
    require(proof.get('target_commit') == subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
            'Target commit changed')
    values = verify_inputs(proof['evidence'])
    verify_target(current, values['robot_manifest']['source'])
    folder = Path(folder).resolve()
    mode = proof.get('charging_system_mode')
    require(mode in ('fixed_station','mobile_robot'), 'Wrong import infrastructure mode')
    anchor = 'fixed_manifest' if mode == 'fixed_station' else 'robot_manifest'
    require(proof.get('runs') == {str(folder):TRUSTED[anchor]}, 'Episode not covered by mode-specific import')
    require(digest(folder/'manifest.json') == TRUSTED[anchor], 'Historical manifest changed')
    manifest = json.loads((folder/'manifest.json').read_text())
    require(manifest == values[anchor] and proof.get('execution_source') == manifest['source'],
            'Historical producer identity changed')
    cfg = manifest['config']
    require(cfg['charging_system_mode'] == mode and cfg['seed'] == 800001
            and cfg['collection_policy'] == 'shortest_path' and cfg['calibrating'] and cfg['trace']
            and cfg['warmup_minutes'] == cfg['deadline_minutes'] == 360 and cfg['measure_minutes'] == 10080
            and cfg['step_seconds'] == 60 and cfg['physical_substep_seconds'] == 1
            and cfg['coupled_physics'] and cfg['prediction_physical_clock']
            and not cfg['station_events'] and not cfg['calibration'], 'Registered Collect domain changed')
    return proof


def certify(*, evidence, folder, target):
    from .headless import provenance
    from .evidence import validate_collection
    target, folder = Path(target), Path(folder).resolve()
    require(not target.exists(), 'Refuse to overwrite an import certificate')
    require(not subprocess.check_output(['git','-C',str(ROOT),'status','--porcelain','--untracked-files=normal'],text=True),
            'Commit the complete target source before certification')
    manifest = json.loads((folder/'manifest.json').read_text())
    proof = dict(kind=KIND, passed=True, scope=SCOPE, source=provenance(),
                 target_commit=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
                 execution_source=manifest['source'], charging_system_mode=manifest['config']['charging_system_mode'],
                 runs={str(folder):digest(folder/'manifest.json')}, evidence=evidence)
    # A candidate is verified through the real consumer API before publication.
    import tempfile
    with tempfile.TemporaryDirectory(prefix='ranr-raw-import-') as tmp:
        candidate = Path(tmp)/'candidate.json'
        write_json(candidate, proof)
        validate_collection(folder, candidate)
    write_json(target, proof)
    return proof
