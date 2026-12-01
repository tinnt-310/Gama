#!/usr/bin/env python3
"""Independent estimator screening on an exactly solvable two-regime FIFO law."""
import argparse
import json
import math
from pathlib import Path
import platform
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
import scipy
from scipy.stats import qmc
from ranr.paths import digest, write_json, ROOT
from ranr.gama.quantile_reference import two_point_estimates, exact_linear_quantile_law, weighted_inverse_cdf


def execute(output, repetitions):
    output.mkdir(parents=True, exist_ok=False)
    sizes = [256, 512, 1024, 2048, 4096, 8192, 16384, 32768, 65536]
    probabilities = [.949, .95, .951]
    gap, master = 120., 20261201
    registration = {'kind': 'two_regime_queue_estimator_screening', 'gap_minutes': gap,
        'zero_wait_probabilities': probabilities, 'sizes': sizes, 'independent_repetitions': repetitions,
        'master_seed': master, 'seed_identity': '(master, design, probability_index, size, replicate)',
        'designs': ['iid_mc', 'scrambled_sobol', 'equal_probability_stratified_uniform'],
        'source': {name: digest(ROOT/name) for name in (
            'src/ranr/gama/quantile_reference.py', 'scripts/screen_quantile_boundary.py')},
        'versions': {'python': platform.python_version(), 'numpy': np.__version__, 'scipy': scipy.__version__},
        'reference': 'exact two-point CDF; tagged FIFO wait 0 or 120 minutes',
        'criteria': 'screen distribution preservation and tail behavior; no production promotion',
        'raw_data': 'zero count is sufficient to reconstruct the complete two-point empirical distribution',
        'sources': [
            'https://numpy.org/doc/stable/reference/generated/numpy.quantile.html',
            'https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.qmc.Sobol.html',
            'https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binom.html'],
        'scientific_acceptance': False}
    write_json(output/'registration.json', registration)
    rows, summary, exact = [], [], []
    for pi, p in enumerate(probabilities):
        target = weighted_inverse_cdf([0, gap], [p, 1-p])
        for size in sizes:
            exact.append({'zero_probability': p, 'size': size, **exact_linear_quantile_law(size, p, gap)})
            for design_index, design in enumerate(registration['designs']):
                selected = []
                started = time.perf_counter()
                for replicate in range(repetitions):
                    seed = np.random.SeedSequence([master, design_index, pi, size, replicate])
                    rng = np.random.default_rng(seed)
                    if design == 'iid_mc':
                        u = rng.random(size)
                    elif design == 'scrambled_sobol':
                        u = qmc.Sobol(1, scramble=True, rng=rng).random_base2(int(math.log2(size)))[:, 0]
                    else:
                        u = (np.arange(size)+rng.random(size))/size
                    count = int(np.count_nonzero(u < p))
                    row = {'design': design, 'zero_probability': p, 'size': size,
                           'replicate': replicate, 'zero_count': count,
                           **two_point_estimates(count, size, gap)}
                    selected.append(row)
                elapsed = time.perf_counter()-started
                rows.extend(selected)
                errors = np.array([r['linear_quantile']-target for r in selected])
                cdf_errors = np.array([r['zero_count']/size-p for r in selected])
                mean_errors = np.array([r['mean']-gap*(1-p) for r in selected])
                summary.append({'design': design, 'zero_probability': p, 'size': size,
                    'population_quantile': target, 'quantile_bias': float(errors.mean()),
                    'quantile_rmse': float(np.sqrt(np.mean(errors**2))),
                    'quantile_absolute_error_p95': float(np.quantile(abs(errors), .95)),
                    'cdf_rmse': float(np.sqrt(np.mean(cdf_errors**2))),
                    'mean_rmse': float(np.sqrt(np.mean(mean_errors**2))),
                    'wall_seconds': elapsed})
    with (output/'replicates.jsonl').open('w') as stream:
        for row in rows:
            stream.write(json.dumps(row)+'\n')
    write_json(output/'summary.json', summary)
    write_json(output/'exact_iid_laws.json', exact)
    write_json(output/'receipt.json', {
        'kind': 'synthetic_estimator_screening_execution', 'execution_completed': True,
        'scenario_cells': len(summary), 'independent_replicate_records': len(rows),
        'registration_sha256': digest(output/'registration.json'),
        'replicates_sha256': digest(output/'replicates.jsonl'),
        'scientific_acceptance': False, 'native_probe_root_cause_established': False,
        'limitations': ['One uncertain Bernoulli regime, not the full native scenario generator.',
                       'IID binomial laws do not describe RQMC or stratified sampling.',
                       'Separate randomizations are independent; prefixes are not treated as replications.',
                       'Timing includes generator initialization and overlaps other host work.',
                       'No H, U, calibration or operational decision claim is supported.',
                       'Production quantile convention and all thresholds remain unchanged.']})
    print(json.dumps({'execution_completed': True, 'cells': len(summary), 'records': len(rows)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repetitions', type=int, default=128)
    args = parser.parse_args()
    if args.repetitions < 2:
        parser.error('At least two independent randomizations are required')
    execute(args.output, args.repetitions)
