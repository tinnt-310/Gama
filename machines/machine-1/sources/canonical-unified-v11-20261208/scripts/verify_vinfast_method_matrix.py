#!/usr/bin/env python3
"""Run the remaining method bindings after the same-source native smoke pair passes.

Use a frozen execution checkout; sealed RANR-AW runs are reused, never rerun.
"""
import argparse
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import sys
import time


def execute(source, smoke, output):
    sys.path.insert(0, str(source.resolve() / 'src'))
    from ranr.paths import ROOT, digest, write_json
    from ranr.gama.headless import RunConfig, provenance
    from ranr.gama.native_dispatch import NativeDispatcher
    if ROOT.resolve() != source.resolve():
        raise ValueError('Execution checkout differs from requested source')
    output.mkdir(parents=True, exist_ok=False)
    identity = provenance()
    jobs = []
    for method in ['No-P2P', 'No-Prediction', 'Fixed-Weights']:
        for mode in ['fixed_station', 'mobile_robot']:
            config = replace(RunConfig.load(ROOT/'configs/gama/S01_smoke.json'),
                             method=method, charging_system_mode=mode)
            jobs.append((config, [0.]*(4 if method == 'Fixed-Weights' else 20),
                         output/(method+'_'+mode)))
    write_json(output/'registration.json', {
        'source': identity, 'controller_sha256': digest(Path(__file__)),
        'prerequisites': [str(smoke/k/'receipt.json') for k in ('S01_v1', 'S02_v1')],
        'jobs': [{'config': asdict(c), 'parameters': theta, 'output': str(p)} for c, theta, p in jobs],
        'scope': 'development method integration only; four MC scenarios and small population',
        'criteria': 'unchanged strict native physical and fitness validation for every run',
        'reuse': 'RANR-AW smoke runs are prerequisite evidence, not duplicate executions',
        'workers': 2, 'scientific_acceptance': False})
    write_json(output/'state.json', {'phase': 'WAITING_FOR_NATIVE_SMOKE', 'pid': os.getpid()})
    while True:
        receipts = [smoke/k/'receipt.json' for k in ('S01_v1', 'S02_v1')]
        if all(p.exists() for p in receipts):
            records = [json.loads(p.read_text()) for p in receipts]
            if not all(r.get('passed') is True and r.get('source_unchanged') is True for r in records):
                write_json(output/'state.json', {'phase': 'BLOCKED_BY_FAILED_NATIVE_SMOKE'})
                return False
            # The external driver must not use a prerequisite from a different source.
            for mode, key in [('fixed_station', 'S01_v1'), ('mobile_robot', 'S02_v1')]:
                manifest = json.loads((smoke/key/(mode+'_episode')/'manifest.json').read_text())
                if manifest['source'] != identity:
                    raise ValueError('Native prerequisite source changed')
            break
        if provenance() != identity:
            raise ValueError('Frozen source changed while waiting')
        time.sleep(10)

    def admit():
        while True:
            mem = {line.split(':')[0]: int(line.split()[1])*1024
                   for line in Path('/proc/meminfo').read_text().splitlines()}
            pressure = Path('/proc/pressure/memory').read_text()
            avg10 = float(pressure.split('avg10=')[1].split()[0])
            # Prior native RSS was <=1.2 GiB. Reserve 4 GiB for the host and 2 GiB for the next JVM.
            frame = {'mem_available_bytes': mem['MemAvailable'], 'memory_psi': pressure,
                     'affinity': sorted(os.sched_getaffinity(0)), 'pid': os.getpid()}
            with (output/'resource_admission.jsonl').open('a') as stream:
                stream.write(json.dumps({'time': time.time(), **frame})+'\n')
            if mem['MemAvailable'] >= 6*1024**3 and avg10 < 1.0:
                return
            write_json(output/'state.json', {'phase': 'RESOURCE_WAIT', **frame})
            time.sleep(10)

    write_json(output/'state.json', {'phase': 'RUNNING', 'pid': os.getpid()})
    dispatcher = NativeDispatcher(source=identity, before_launch=admit)
    try:
        results = dispatcher.map(jobs, workers=2)
        write_json(output/'results.json', results)
        receipt = {'kind': 'native_development_method_matrix', 'passed': provenance() == identity,
                   'completed_jobs': len(results), 'scientific_acceptance': False,
                   'registration_sha256': digest(output/'registration.json')}
        write_json(output/'receipt.json', receipt)
        write_json(output/'state.json', {'phase': 'COMPLETED' if receipt['passed'] else 'SOURCE_CHANGED'})
        return receipt['passed']
    except Exception as error:
        write_json(output/'state.json', {'phase': 'FAIL', 'error': str(error)})
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--smoke-root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    raise SystemExit(0 if execute(args.source, args.smoke_root, args.output) else 1)
