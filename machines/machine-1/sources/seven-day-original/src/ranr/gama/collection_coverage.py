"""Checks for finite counters and complete measurement snapshots in Collect outputs."""
import csv
import json
import math


def validate_communication_counter(metrics):
    value = metrics.get('communication_bytes')
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < 0 or value > 2**53
            or value != int(value)):
        raise ValueError('Invalid or overflowing communication byte counter')
    return True


def validate_measurement_coverage(folder, config):
    start = config['warmup_minutes']
    duration = config['measure_minutes']
    interval = config.get('snapshot_interval_minutes', 5.)
    count = math.ceil(duration / interval)
    seen = set()
    with (folder / 'calibration_snapshots.csv').open() as stream:
        for row in csv.DictReader(stream):
            snapshot = json.loads(row['snapshot'])
            at = snapshot['issued']
            offset = (at - start) / interval
            index = round(offset)
            sid = snapshot['sid']
            if (not math.isfinite(at) or type(sid) is not int or not 0 <= sid < 11
                    or abs(offset - index) > 1e-7 or not 0 <= index < count):
                raise ValueError('Snapshot outside the registered measurement schedule')
            identity = (sid, index)
            if identity in seen:
                raise ValueError('Duplicate measurement snapshot')
            seen.add(identity)
    expected = 11 * count
    if len(seen) != expected:
        raise ValueError(f'Missing measurement snapshots: {len(seen)} of {expected}')
    return dict(measurement_minutes=duration, snapshot_interval_minutes=interval,
                station_snapshots=len(seen), measurement_days=duration/1440)
