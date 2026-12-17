#!/usr/bin/env python3
"""Compare sealed validation and station queue ledgers; no simulation or edits."""
import argparse
import ast
from collections import defaultdict
from datetime import datetime
import csv
import json
import math
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

from ranr_resume_audit import digest, load, require


def references(folder, names):
    manifest = load(folder / 'manifest.json')
    require(manifest['status'] == 'complete', 'Unsealed input')
    refs = [dict(path=str(folder / 'manifest.json'), sha256=digest(folder / 'manifest.json'))]
    for name in names:
        actual = digest(folder / name)
        require(actual == manifest['artifact_hashes'][name], 'Input hash mismatch: ' + name)
        refs.append(dict(path=str(folder / name), sha256=actual))
    return refs


def cohort(folder):
    config = load(folder / 'configuration.json')
    start = config['warmup_minutes']
    end = start + config['measure_minutes']
    return {r['intent_id']: r for r in load(folder / 'intent_outcomes.json') if start <= r['issued_min'] < end}


def validation_comparison(root):
    from ranr.gama.contracts import recompute_intent_metrics
    base = root / 'execution/optimizer/RANR-AW/41001/validation'
    folders = [base / str(n) / 'burst' for n in (4, 8)]
    inputs = [references(p, ['metrics.json', 'intent_outcomes.json', 'configuration.json', 'fitness_validation.json']) for p in folders]
    metrics = [load(p / 'metrics.json') for p in folders]
    a, b = metrics
    require(a['seed'] == b['seed'] == 21003 and a['case'] == b['case'] == 'burst', 'Different validation design')
    require(a['exogenous_hash'] == b['exogenous_hash'] and a['planned_ev_days'] == b['planned_ev_days'], 'Invalid pairing')
    cohorts = [cohort(p) for p in folders]
    raw = []
    for p, m in zip(folders, metrics):
        c = load(p / 'configuration.json')
        r = recompute_intent_metrics(load(p / 'intent_outcomes.json'), c['warmup_minutes'],
                                    c['warmup_minutes'] + c['measure_minutes'], m['queue_pressure'])
        require(abs(r['operational_objective'] - m['operational_objective']) < 2e-8, 'Raw objective disagreement')
        raw.append(r)
    shared = set(cohorts[0]) & set(cohorts[1])
    delta = b['operational_objective'] - a['operational_objective']
    components = {k: b['objective_components'][k] - a['objective_components'][k]
                  for k in ('time_component', 'tail_component', 'queue_component')}
    return dict(status='OBSERVED_VALIDATION_COMPARISON', input_references=inputs, seed=21003,
        before_fitness=a['fitness_vector'], after_fitness=b['fitness_vector'],
        delta_J=delta, relative_J_percent=100 * delta / a['operational_objective'],
        component_deltas=components, queue_fraction_of_signed_delta=components['queue_component'] / delta,
        cohort_counts=[len(c) for c in cohorts], shared_count=len(shared),
        only_generation1=sorted(set(cohorts[0])-shared), only_generation2=sorted(set(cohorts[1])-shared),
        shared_diagnostic={field: [mean(c[i][field] for i in shared) for c in cohorts]
                           for field in ('waiting_min', 'completion_time_min', 'travel_min')},
        raw_arithmetic=raw, pressure_scope='Native pressure input; not an independent reconstruction of P_eff',
        interpretation='Same fixed seed and exogenous plan; realized cohorts checked separately. One seed, no held-out generalization proof; no zero-vector paired baseline.')


def station_replays(root):
    native = root.parent / 'pressure_revalidation_20261121'
    historical = root.parent / 'physical_clock_repair_20261118_1530/pipeline_review_20261119/diagnosis_20261119_1701/analyze_accuracy.py'
    tree = ast.parse(historical.read_text())
    names = {'native_jobs', 'fifo_arithmetic', 'replay_native'}
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    require(len(functions) == 3, 'Missing historical ledger helpers')
    namespace = dict(load=load, SOURCE=native / 'source')
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(historical), 'exec'), namespace)
    outputs = []
    for method in ('RANR-AW', 'No-P2P'):
        for step in (1, 5, 60):
            folder = (native / 'benchmark/physical_reference' / method if step == 1
                      else native / 'benchmark/physical_steps' / str(step) / method)
            refs = references(folder, ['metrics.json', 'intent_outcomes.json', 'events.csv', 'station_inventory.json'])
            events = list(csv.DictReader((folder / 'events.csv').open()))
            selected = cohort(folder)
            data = dict(path=folder, events=events, inventory=load(folder / 'station_inventory.json'))
            replay, jobs, values = namespace['replay_native'](data)
            station_waits = defaultdict(float)
            station_counts = defaultdict(int)
            contributions = defaultdict(lambda: defaultdict(float))
            # These datasets have one arrival per charging intent. Refuse a
            # changed schema rather than silently overwrite multi-leg jobs.
            require(len({j['intent_id'] for j in jobs}) == len(jobs), 'Multi-leg ledger requires explicit aggregation')
            for job in jobs:
                if job['intent_id'] not in selected:
                    continue
                wait = values[job['intent_id']]['wait']
                station_waits[job['sid']] += wait
                station_counts[job['sid']] += 1
                contributions[job['intent_id']][job['sid']] += wait
            residual = max(abs(sum(contributions[i].values())-r['waiting_min']) for i, r in selected.items())
            require(residual <= 1e-7, 'Service-event and cohort waits differ')
            wait_rows = sorted((r['waiting_min'], i) for i, r in selected.items() if r['queue_eligible'])
            pos = .95 * (len(wait_rows)-1)
            low, high = math.floor(pos), math.ceil(pos)
            ids = [wait_rows[low][1], wait_rows[high][1]]
            inventory = {x['sid']: x['name'] for x in data['inventory']}
            witnesses = []
            for i in ids:
                job = next(j for j in jobs if j['intent_id'] == i)
                witnesses.append(dict(intent_id=i, wait=selected[i]['waiting_min'],
                    sid=job['sid'], name=inventory[job['sid']], request_id=job['request_id'],
                    arrival_min=job['at'], service_start_min=job['native_start'], port=job['native_port']))
            p95 = wait_rows[low][0] + (pos-low)*(wait_rows[high][0]-wait_rows[low][0])
            metrics = load(folder / 'metrics.json')
            require(abs(p95-metrics['p95_wait_min']) <= 1e-7, 'P95 arithmetic differs')
            outputs.append(dict(method=method, step=step, cohort_count=len(selected),
                references=refs, replay=replay, wait_ledger_max_error=residual, p95=p95,
                p95_witnesses=witnesses, mean_wait=metrics['mean_wait_min'],
                station_wait_contributions=[dict(sid=sid, name=inventory[sid], arrivals=station_counts[sid],
                    sum_wait_min=station_waits[sid], contribution_to_cohort_mean=station_waits[sid]/len(selected))
                    for sid in sorted(station_counts)]))
    return dict(status='PASS_OBSERVED_LEDGER_ONLY', runs=outputs,
        reused_arithmetic_source=dict(path=str(historical), sha256=digest(historical)),
        scope='Flat taper/no outages/no station aggregate cap, checked by historical helper. Native arrivals, energy and ports held fixed; not a traffic/policy intervention or new scientific evaluation. No upstream unique root cause established.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    out = args.output.resolve()
    require(not out.is_relative_to(root / 'execution'), 'Do not write sealed evidence')
    result = dict(at=datetime.now(ZoneInfo('Asia/Bangkok')).isoformat(), native_runs_started=0,
                  validation=validation_comparison(root), stations=station_replays(root),
                  accuracy_target60='FAIL', official_training=False, MODEL=False)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'OFFLINE_FINDINGS.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(validation=result['validation']['relative_J_percent'],
        cohort_shared=result['validation']['shared_count'], replays=len(result['stations']['runs']))))


if __name__ == '__main__':
    main()
