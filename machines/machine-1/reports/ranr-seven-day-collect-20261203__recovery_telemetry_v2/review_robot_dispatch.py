"""Independent read-only dispatch screening on sealed robot snapshot observations.

This neither runs the service engine nor grants/changes dataset acceptance.
Any flags need event-clock review; five-minute snapshots cannot prove all-time
work conservation. Required energy follows the explicitly registered reserve
and Manhattan layout, rather than substituting an instantaneous power test.
"""
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def audit(folder):
    manifest = json.loads((folder / 'manifest.json').read_text())
    if (manifest.get('status') != 'complete' or not manifest.get('dataset_verified')
            or manifest['config']['charging_system_mode'] != 'mobile_robot'):
        raise ValueError('Requires the fresh sealed verified mobile dataset')
    inventory = json.loads((folder / 'station_inventory.json').read_text())
    names = {str(row['sid']): row['name'] for row in inventory}
    stations = defaultdict(Counter)
    offsets = Counter()
    examples = []
    flags = Counter()
    csv.field_size_limit(2**31 - 1)
    with (folder / 'calibration_snapshots.csv').open(newline='') as stream:
        for row in csv.DictReader(stream):
            snap = json.loads(row['snapshot'])
            state = snap['robot_state']
            cfg, now = state['config'], state['clock']
            stat = stations[names[str(snap['sid'])]]
            stat['samples'] += 1
            offsets[str(round(now - 60 * snap['issued'], 7))] += 1
            # Python's stable sort preserves exported event identity on ties.
            arrived = [j for j in state['jobs'] if j['at'] <= now]
            waiting = sorted((j for j in arrived if j['status'] == 'waiting'),
                             key=lambda j: j['at'])
            idle = [r for r in state['robots'] if r['state'] == 'IDLE']
            stat['queue_nonempty'] += bool(snap['queue'])
            stat['waiting_and_idle'] += bool(waiting and idle)
            if not waiting or not idle:
                continue
            head = waiting[0]
            slot = int(head['parking'])
            x = cfg['bay_origin_x_m'] + slot % int(cfg['layout_columns']) * cfg['bay_spacing_m']
            y = cfg['bay_origin_y_m'] + slot // int(cfg['layout_columns']) * cfg['bay_spacing_m']
            nearest = min(abs(x - d * cfg['dock_spacing_m']) + abs(y)
                          for d in range(int(cfg['docks'])))
            return_kwh = (nearest + (cfg['docks'] - 1) * cfg['dock_spacing_m']) * cfg['movement_kwh_per_m']
            common = head['remaining'] / cfg['transfer_efficiency'] + return_kwh + cfg['capacity_kwh'] * cfg['reserve_soc']
            feasible = []
            for robot in idle:
                required = common + (abs(robot['x'] - x) + abs(robot['y'] - y)) * cfg['movement_kwh_per_m']
                # Exclude serialization-scale borderline comparisons from flags.
                if robot['energy'] - required > 1e-6:
                    feasible.append(robot['id'])
            if feasible:
                flags['idle_energy_feasible_for_FIFO_head'] += 1
                stat['idle_energy_feasible_for_FIFO_head'] += 1
                if len(examples) < 24:
                    examples.append(dict(sid=snap['sid'], issued_min=snap['issued'],
                                         native_clock_seconds=now, head=head,
                                         feasible_idle_robot_ids=feasible))
            else:
                stat['idle_not_energy_feasible_for_FIFO_head'] += 1
    return dict(status='SNAPSHOT_FLAGS_REQUIRE_EVENT_REVIEW' if flags else 'NO_FLAG_IN_OBSERVED_SNAPSHOTS',
                dataset=str(folder), snapshot_sha256=digest(folder / 'calibration_snapshots.csv'),
                stations={k: dict(v) for k, v in stations.items()},
                native_minus_issued_seconds_histogram=dict(offsets), flags=dict(flags), examples=examples,
                source_changed=False, dataset_changed=False, scientific_acceptance=False,
                scope='Correlated five-minute snapshots only. Independent arithmetic screen, not replay or a native all-time acceptance oracle. No new simulation/calibration/training.')


if __name__ == '__main__':
    state = json.loads((BASE / 'CAMPAIGN_STATE.json').read_text())
    job = state['jobs']['mobile_robot']
    if job['status'] != 'COMPLETED':
        raise ValueError('Wait for strict producer sealing before this read-only audit')
    result = audit(Path(job['result']['folder']))
    target = BASE / 'INDEPENDENT_ROBOT_DISPATCH_REVIEW.json'
    if target.exists() and json.loads(target.read_text()) != result:
        raise ValueError('Refuse to overwrite different audit evidence')
    target.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print(result['status'])
