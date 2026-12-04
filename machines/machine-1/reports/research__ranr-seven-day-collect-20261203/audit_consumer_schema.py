"""Read sealed inputs against the calibration consumer schema, without building priors."""
import csv
import json
import math
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / 'source/src'))
from ranr.gama.evidence import validate_collection
from ranr.gama.pipeline import arrival_context


def audit(folder):
    validate_collection(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    snapshots = 0
    busy_rows = 0
    with (folder / 'calibration_snapshots.csv').open() as stream:
        for row in csv.DictReader(stream):
            value = json.loads(row['snapshot'])
            powers, lo, hi = (value[key] for key in ('powers', 'release_lo', 'release_hi'))
            if (not 0 <= value['sid'] < 11 or not powers or len(powers) != len(lo)
                    or len(powers) != len(hi) or not isinstance(value.get('busy'), list)):
                raise ValueError('Invalid consumer snapshot dimensions/state')
            if any(not math.isfinite(v) or v < 0 for v in powers):
                raise ValueError('Invalid consumer snapshot power')
            if any(not math.isfinite(a) or not math.isfinite(b) or a < 0 or b < a
                   for a, b in zip(lo, hi)):
                raise ValueError('Invalid consumer release interval')
            occupied = set()
            for job in value['busy']:
                port = job.get('port')
                if (type(port) is not int or not 0 <= port < len(powers) or port in occupied
                        or type(job.get('physical_port')) is not int or job['physical_port'] < 0
                        or any(type(job.get(k)) not in (int, float) or not math.isfinite(job[k])
                               for k in ('energy', 'max_kw', 'soc'))
                        or job['energy'] < 0 or job['max_kw'] <= 0 or not 0 <= job['soc'] <= 100):
                    raise ValueError('Invalid consumer busy-job state')
                occupied.add(port)
                busy_rows += 1
            snapshots += 1
    arrivals = {}
    with (folder / 'events.csv').open() as stream:
        for row in csv.DictReader(stream):
            if row['terminal_record'] != 'arrival':
                continue
            key = (row['request_id'], int(row['leg']))
            if key in arrivals:
                raise ValueError('Duplicate arrival for request leg')
            arrivals[key] = float(row['time_min'])
    contexts = 0
    tokens = set()
    eta = []
    absent = 0
    with (folder / 'calibration_contexts.csv').open() as stream:
        for row in csv.DictReader(stream):
            value = json.loads(row['context'])
            arrival_context(value)
            token = value.get('token', value.get('request_id'))
            if token in tokens:
                raise ValueError('Duplicate consumer context token')
            tokens.add(token)
            contexts += 1
            chosen = value['chosen']
            if chosen < 0 or value['travel'][chosen] <= 1e-9:
                continue
            key = (value['request_id'], int(value.get('leg', 0)))
            if key not in arrivals:
                absent += 1
                continue
            elapsed = arrivals[key] - value['at']
            if elapsed < -1e-7:
                raise ValueError('Arrival precedes context issuance')
            eta.append(max(1e-9, elapsed) / value['travel'][chosen])
    fractions = {'release_fraction': 0, 'energy_fraction': 0}
    with (folder / 'calibration_fractions.csv').open() as stream:
        for row in csv.DictReader(stream):
            for key in fractions:
                if not row.get(key):
                    continue
                value = float(row[key])
                if not math.isfinite(value):
                    raise ValueError('Nonfinite consumer fraction')
                if value >= 0:
                    if value > 1:
                        raise ValueError('Consumer fraction exceeds one')
                    fractions[key] += 1
    if not snapshots or not contexts or not eta or not all(fractions.values()):
        raise ValueError('Required consumer input category is empty')
    return dict(status='SEALED_CONSUMER_SCHEMA_PASS', source_sha256=manifest['source_sha256'],
        snapshots=snapshots, busy_rows_checked=busy_rows, contexts=contexts,
        unique_context_tokens=len(tokens), fractions=fractions,
        eta_labels=dict(observed=len(eta), unobserved_nonzero_route=absent,
                        mean=sum(eta)/len(eta), minimum=min(eta), maximum=max(eta),
                        below_one=sum(v < 1 for v in eta)),
        independent_seeds=1, required_seeds=[800001, 800002, 800003],
        missing_seeds=[800002, 800003], calibration_built=False, training_started=False,
        scientific_acceptance=False,
        scope='Read-only schema, identity and label audit. No prior fitting, calibration BUILD or training.')


if __name__ == '__main__':
    state = json.loads((BASE / 'CAMPAIGN_STATE.json').read_text())
    modes = sys.argv[1:] or ['fixed_station', 'mobile_robot']
    for mode in modes:
        job = state['jobs'][mode]
        if job['status'] != 'COMPLETED':
            raise ValueError('Only sealed completed collections may be audited')
        result = audit(Path(job['result']['folder']))
        (BASE / ('CONSUMER_SCHEMA_' + mode + '.json')).write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + '\n')
        print(json.dumps(dict(mode=mode, **result), ensure_ascii=False), flush=True)
