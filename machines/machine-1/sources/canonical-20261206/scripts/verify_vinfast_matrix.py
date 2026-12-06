#!/usr/bin/env python3
"""Generate bounded battery/resource cases against the production Java engine.

This is an independent ledger/invariant audit, not native GAMA acceptance.
"""
import argparse
import itertools
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from ranr.paths import ROOT, digest, write_json
from ranr.gama.headless import provenance
from ranr.gama.infrastructure import FLEET, station_config, validate_robot_state


def execute(output):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    source = provenance()
    cases = [dict(model=p['name'], capacity=p['battery_capacity_kwh'], max_kw=p['max_kw'],
                  initial_soc=soc, grid=grid, robots=count)
             for p, soc, grid, count in itertools.product(
                 FLEET['profiles'], [.1, .2, .5, 1.], [0., 60., 120.], [1, 3])]
    write_json(output / 'registration.json', {
        'source': source, 'cases': cases, 'jobs_per_case': 4,
        'arrival_seconds': [0., .125, .25, .375], 'demand_fraction_of_capacity': .3,
        'horizon_seconds': 50000., 'scope': 'production Java engine with independent energy/resource audit',
        'criteria': ['energy conservation and resource identities',
                     'positive grid completes all jobs',
                     'permanent zero grid leaves no indefinitely waiting job'],
        'scientific_acceptance': False})
    classes = output / 'classes'
    classes.mkdir()
    subprocess.run(['/opt/gama-platform/jdk/bin/javac', '-d', str(classes),
                    str(ROOT / 'scripts/java/VinfastInfrastructure.java'),
                    str(ROOT / 'scripts/java/VinfastHarness.java')], check=True, capture_output=True)
    results = []
    with (output / 'raw.jsonl').open('w') as raw:
        for case in cases:
            config = {**station_config('cs_1'), 'parking': 2, 'docks': 1,
                      'robots': case['robots'], 'initial_soc': case['initial_soc'],
                      'grid_limit_kw': case['grid']}
            commands = [f'C,{key},{value}' for key, value in config.items()] + ['I']
            commands += [f"J,e{i},{i*.125},{case['capacity']*.3},{case['max_kw']},1e100,{case['capacity']}"
                         for i in range(4)]
            commands += ['A,50000', 'S']
            completed = subprocess.run(['/opt/gama-platform/jdk/bin/java', '-cp', str(classes),
                                        'evstation.ranrkernel.VinfastHarness'],
                                       input='\n'.join(commands)+'\n', text=True, capture_output=True)
            row = {'case': case, 'passed': False}
            try:
                if completed.returncode:
                    raise RuntimeError(completed.stderr)
                state = json.loads(completed.stdout)
                raw.write(json.dumps(state)+'\n')
                raw.flush()
                audit = validate_robot_state(state)
                statuses = [j['status'] for j in state['jobs']]
                if case['grid'] > 0 and statuses != ['completed']*4:
                    raise ValueError('Positive grid did not complete four feasible jobs')
                if any(s not in ('completed', 'infeasible') for s in statuses):
                    raise ValueError('Permanent resource shortage left an unresolved job')
                row.update(passed=True, audit=audit, statuses=statuses)
            except Exception as error:
                row['error'] = str(error)
            results.append(row)
    write_json(output / 'cases.json', results)
    unchanged = provenance() == source
    receipt = {'kind': 'generated_engine_invariants', 'cases': len(cases),
               'source_unchanged': unchanged, 'passed': unchanged and all(r['passed'] for r in results),
               'failed_cases': sum(not r['passed'] for r in results),
               'max_energy_residual_kwh': max((abs(r['audit']['energy_residual_kwh'])
                                              for r in results if r['passed']), default=None),
               'registration_sha256': digest(output / 'registration.json'),
               'raw_sha256': digest(output / 'raw.jsonl'), 'scientific_acceptance': False}
    write_json(output / 'receipt.json', receipt)
    print(json.dumps(receipt), flush=True)
    return receipt['passed']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    raise SystemExit(0 if execute(parser.parse_args().output) else 1)
