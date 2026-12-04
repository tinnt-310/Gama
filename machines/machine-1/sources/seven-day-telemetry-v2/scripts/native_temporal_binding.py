"""Register/run four small native clock+calibration binding probes; no freeze.

Registration is the default. --execute is intended for the resource-controlled
mission dispatcher after protected A/B measurements, never during them.
"""
from dataclasses import asdict
from pathlib import Path
import argparse
import json
import shutil
import subprocess
import time

from ranr.paths import ROOT, digest, write_json
from ranr.gama.evidence import reference, verify_reference
from ranr.gama.headless import METHODS, RunConfig, provenance
from ranr.gama.fixed_step import temporal_profile, verify_temporal_binding


def reuse_kernel(parent):
    """Reuse identical Java bytes in an isolated bundle; preserve build origin."""
    parent = Path(parent).resolve()
    destination = ROOT.parent/'kernel'
    if destination.resolve() == parent:
        raise ValueError('Probe must use its own isolated kernel directory')
    build = json.loads((parent/'build.json').read_text())
    refs = []
    for ref in build['artifacts']:
        origin = verify_reference(ref)
        if 'scripts/java/' in str(origin):
            target = ROOT/'scripts/java'/origin.name
            if digest(target) != ref['sha256']:
                raise ValueError('Kernel source is not identical: '+str(target))
        else:
            relative = origin.relative_to(parent)
            target = destination/relative
            if target.exists() and digest(target) != ref['sha256']:
                raise ValueError('Existing isolated kernel bytes differ: '+str(target))
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copyfile(origin, target)
        refs.append(reference(target))
    receipt = dict(kind='hash_verified_unchanged_native_kernel_reuse',
                   original_build=reference(parent/'build.json'), artifacts=refs,
                   Java_compilation_performed=False)
    output = destination/'build.json'
    if output.exists() and json.loads(output.read_text()) != receipt:
        raise ValueError('Preserve existing isolated kernel registration')
    write_json(output, receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--calibration', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--reuse-kernel', type=Path)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--resume', action='store_true', help='Reuse hash-checked completed methods; preserve partial failures')
    args = parser.parse_args()
    if args.reuse_kernel:
        reuse_kernel(args.reuse_kernel)
    calibration = args.calibration.resolve()
    output = args.output.resolve()
    if output.exists() and not args.resume:
        raise ValueError('Preserve prior probe/registration; choose a fresh output directory')
    output.mkdir(parents=True, exist_ok=args.resume)
    config = RunConfig(development=True, coupled_physics=True, prediction_physical_clock=True,
        step_seconds=60, physical_substep_seconds=1, calibration=str(calibration),
        background_cars=10, private_evs=10, electric_taxis=10,
        warmup_minutes=0, measure_minutes=10, deadline_minutes=1, samples=32)
    source = provenance()
    calibration_data=json.loads(calibration.read_text())
    expected_counts={name:len(calibration_data[name]) for name in
                     ('energy_samples','arrival_prior','prior_snapshots','eta_factors')}
    jobs = []
    for method in METHODS:
        folder = output/method
        jobs.append(dict(method=method, output=str(folder), model='models/tests/RanrTemporalBindingTests.gaml',
            experiment='temporal_configuration_binding', steps=3, seed=900001,
            marker='RANR_TEMPORAL_BINDING_PASS', parameters={
                'ranr_method':['STRING', method], 'ranr_calibration_file':['STRING',str(calibration)],
                'ranr_output':['STRING',str(folder/'native')], 'ranr_run_id':['STRING','temporal_'+method],
                'step':['FLOAT',60], 'ranr_coupled_physics':['BOOL','true'],
                'ranr_physical_substep':['FLOAT',1.], 'ranr_prediction_physical_clock':['BOOL','true'],
                'ranr_incremental_externality':['BOOL','false'],
                'binding_expected_energy':['INT',expected_counts['energy_samples']],
                'binding_expected_arrivals':['INT',expected_counts['arrival_prior']],
                'binding_expected_snapshots':['INT',expected_counts['prior_snapshots']],
                'binding_expected_eta':['INT',expected_counts['eta_factors']],
                'binding_identity_output':['STRING',str(folder/'binding_identity.json')]}))
    registration = dict(kind='native_temporal_binding_registration', source=source,
        source_commit=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
        temporal_profile=temporal_profile(config), calibration=reference(calibration),
        config=asdict(config), jobs=jobs, resource_requirements=dict(native_JVMs=1, execution='serial'),
        official_training=False, MODEL=False, created_at=time.time())
    if (output/'registration.json').exists():
        previous=json.loads((output/'registration.json').read_text())
        for key in ('source','source_commit','temporal_profile','calibration','config','jobs'):
            if previous[key]!=registration[key]:
                raise ValueError('Registered temporal probe changed: '+key)
        registration=previous
    else:
        write_json(output/'registration.json',registration)
    if not args.execute:
        print(json.dumps(dict(status='REGISTERED_NOT_EXECUTED', registration=str(output/'registration.json'))))
        return
    from ranr.gama.validation import run_model
    rows = []
    for job in jobs:
        folder = Path(job['output'])
        receipt=folder/'completed_row.json'
        if receipt.exists():
            row=json.loads(receipt.read_text())
            if row.get('method')!=job['method']:
                raise ValueError('Completed temporal method changed')
            for key in ('configuration','native_fixture'):
                verify_reference(row[key])
            rows.append(row)
            continue
        if folder.exists():
            raise ValueError('Partial temporal native output preserved; diagnose before any retry: '+str(folder))
        folder.mkdir()
        fixture = folder/'native_fixture.json'
        console = run_model(job['model'],job['experiment'],job['steps'],job['marker'],
            parameters=job['parameters'],seed=job['seed'],resource_output=fixture)
        data=json.loads(fixture.read_text());data.update(console=console,source=provenance())
        write_json(fixture,data)
        if provenance()!=source:
            raise ValueError('Probe source changed during native execution')
        row=dict(method=job['method'],configuration=reference(folder/'native/configuration.json'),
                 native_fixture=reference(fixture))
        write_json(receipt,row)
        rows.append(row)
    proof=dict(kind='native_temporal_configuration_binding',passed=True,source=source,
        temporal_profile=temporal_profile(config),rows=rows,calibration=reference(calibration),
        scope='Actual native clock/configuration/calibration load binding only; not prediction accuracy, model acceptance, or canonical freeze',
        MODEL=False,official_training=False,dependencies=[reference(output/'registration.json'),
            reference(calibration),*[row[key] for row in rows for key in ('configuration','native_fixture')]])
    verify_temporal_binding(proof,temporal_profile(config))
    write_json(output/'temporal_binding.json',proof)
    print(json.dumps(dict(status='NATIVE_CONFIGURATION_BINDING_PASS',proof=str(output/'temporal_binding.json'),MODEL=False)))


if __name__ == '__main__':
    main()
