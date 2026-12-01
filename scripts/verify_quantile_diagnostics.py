#!/usr/bin/env python3
"""Export native waiting samples from a registered synthetic prior mixture."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import numpy as np
from ranr.gama.headless import provenance
from ranr.gama.validation import run_model
from ranr.paths import digest, write_json


def execute(output):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    source = provenance()
    write_json(output/'registration.json', {
        'kind': 'native_synthetic_waiting_distribution_diagnostics', 'source': source,
        'seeds': [900001, 900002, 900003], 'sizes': [256, 1024, 8192],
        'prior': '19 empty FIFO snapshots and one snapshot with a 43.2 kWh job on a 24 kW port',
        'exact_wait_support_minutes': [0., 120.], 'zero_wait_probability': .95,
        'criteria': ['diagnostic OFF/ON result maps identical',
                     'waiting samples match the exact two-point support',
                     'independent NumPy mean and type-7 P95 match native summaries'],
        'oracle_numeric_tolerance': 1e-7, 'scientific_thresholds_changed': False,
        'actual_unstable_probe_diagnosed': False, 'scientific_acceptance': False})
    console = run_model('models/tests/QuantileDistributionDiagnostics.gaml',
        'quantile_distribution_diagnostics', 2, 'QUANTILE_NATIVE_DIAGNOSTIC_PARITY_PASS',
        {'fixture_output': ('STRING', str(output/'samples.json'))},
        resource_output=output/'resources.json')
    (output/'console.log').write_text(console)
    rows = json.loads((output/'samples.json').read_text())
    assert len(rows) == 9
    cases = []
    for row in rows:
        waits = np.asarray(row['waits'], dtype=float)
        assert len(waits) == row['samples']
        assert (np.isclose(waits, 0., atol=1e-7, rtol=0) | np.isclose(waits, 120., atol=1e-7, rtol=0)).all()
        result = row['result']
        assert abs(float(np.quantile(waits, .95, method='linear'))-result['p95']) < 1e-7
        assert abs(float(waits.mean())-result['mean']) < 1e-7
        assert row['diagnostic_off_on_summary_identical'] is True
        cases.append({'seed': row['seed'], 'samples': row['samples'],
                      'zero_count': int(np.count_nonzero(abs(waits)<1e-7)),
                      'mean': result['mean'], 'p95': result['p95'],
                      'cdf_at_zero': float(np.mean(abs(waits)<1e-7)),
                      'positive_wait_min': float(waits[waits>1e-7].min())})
    unchanged = provenance() == source
    receipt = {'kind': 'native_synthetic_diagnostic_verification', 'passed': unchanged,
               'source_unchanged': unchanged, 'cases': cases,
               'samples_sha256': digest(output/'samples.json'),
               'registration_sha256': digest(output/'registration.json'),
               'actual_unstable_probe_diagnosed': False, 'scientific_acceptance': False}
    write_json(output/'receipt.json', receipt)
    print(json.dumps(receipt), flush=True)
    return unchanged


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    raise SystemExit(0 if execute(parser.parse_args().output) else 1)
