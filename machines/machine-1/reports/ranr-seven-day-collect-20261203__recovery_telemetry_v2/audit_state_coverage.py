"""Read-only state-coverage and telemetry identity checks for completed Collect data."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
csv.field_size_limit(2**31 - 1)


def queue_band(n):
    return '0' if n == 0 else ('1-4' if n <= 4 else ('5-19' if n <= 19 else '20+'))


def audit(folder):
    manifest = json.loads((folder / 'manifest.json').read_text())
    if manifest['status'] != 'complete' or not manifest['dataset_verified']:
        raise ValueError('Only sealed datasets may be audited')
    inventory = json.loads((folder / 'station_inventory.json').read_text())
    names = {str(row['sid']): row['name'] for row in inventory}
    queues = Counter()
    busy = Counter()
    stations = defaultdict(lambda: dict(samples=0, nonempty_queue_samples=0,
                                       maximum_queue=0, maximum_busy=0,
                                       fixed_idle_powered_port_with_queue_samples=0))
    robot_states = Counter()
    robot_soc = Counter()
    with (folder / 'calibration_snapshots.csv').open() as stream:
        for row in csv.DictReader(stream):
            value = json.loads(row['snapshot'])
            q, occupied = len(value['queue']), len(value['busy'])
            queues[queue_band(q)] += 1
            busy[str(occupied)] += 1
            sample = stations[names[str(value['sid'])]]
            sample['samples'] += 1
            sample['nonempty_queue_samples'] += q > 0
            sample['maximum_queue'] = max(sample['maximum_queue'], q)
            sample['maximum_busy'] = max(sample['maximum_busy'], occupied)
            if manifest['config']['charging_system_mode'] == 'fixed_station' and q:
                used = {job['port'] for job in value['busy']}
                sample['fixed_idle_powered_port_with_queue_samples'] += any(
                    power > 0 and index not in used for index, power in enumerate(value['powers']))
            state = value.get('robot_state')
            if state:
                capacity = state['config']['capacity_kwh']
                for robot in state['robots']:
                    robot_states[robot['state']] += 1
                    soc = 100 * robot['energy'] / capacity
                    if not -1e-6 <= soc <= 100 + 1e-6:
                        raise ValueError('Invalid observed robot SOC')
                    robot_soc[str(max(0, min(100, int((soc+1e-8)//10)*10)))] += 1
    seen_events = set()
    event_types = Counter()
    duplicate_events = 0
    with (folder / 'events.csv').open() as stream:
        for row in csv.DictReader(stream):
            key = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).digest()
            duplicate_events += key in seen_events
            seen_events.add(key)
            event_types[row['terminal_record']] += 1
    telemetry = dict(rows=0, duplicate_sid_sequence=0, duplicate_payload_without_sequence=0)
    path = folder / 'robot_events.csv'
    if path.exists():
        identities = set()
        payloads = set()
        with path.open() as stream:
            for row in csv.DictReader(stream):
                value = json.loads(row['event'])
                key = (value['sid'], value['sequence'])
                telemetry['duplicate_sid_sequence'] += key in identities
                identities.add(key)
                payload = {k:v for k,v in value.items() if k != 'sequence'}
                fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).digest()
                telemetry['duplicate_payload_without_sequence'] += fingerprint in payloads
                payloads.add(fingerprint)
                telemetry['rows'] += 1
    return dict(status=('NO_DUPLICATES_OBSERVED' if not duplicate_events and
                not telemetry['duplicate_sid_sequence'] and
                not telemetry['duplicate_payload_without_sequence'] else 'REQUIRES_DUPLICATE_REVIEW'),
        scientific_acceptance=False, queue_snapshot_bands=dict(queues),
        busy_count_snapshot_histogram=dict(busy), stations=dict(stations),
        robot_state_snapshot_appearances=dict(robot_states),
        robot_soc_snapshot_bands_percent=dict(robot_soc),
        event_type_counts=dict(event_types), exact_duplicate_event_rows=duplicate_events,
        robot_telemetry=telemetry,
        note='Snapshot appearances are correlated five-minute observations, not time utilization or independent samples. Duplicate flags require semantic review, not automatic raw-data deletion.')


if __name__ == '__main__':
    state = json.loads((BASE / 'CAMPAIGN_STATE.json').read_text())
    for mode in sys.argv[1:] or ['fixed_station', 'mobile_robot']:
        job = state['jobs'][mode]
        if job['status'] != 'COMPLETED':
            raise ValueError('Collection has not completed')
        result = audit(Path(job['result']['folder']))
        (BASE / ('STATE_COVERAGE_' + mode + '.json')).write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + '\n')
        print(json.dumps(dict(mode=mode, **result), ensure_ascii=False), flush=True)
