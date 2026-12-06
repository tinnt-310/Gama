"""Validate complete raw collection tables before sealing their artifacts."""
import csv
import json
import math
from .contracts import finite_tree


JSON_COLUMNS = {
    'calibration_contexts.csv': 'context',
    'calibration_snapshots.csv': 'snapshot',
    'driver_responses.csv': 'response',
    'robot_events.csv': 'event',
}


def validate_collection_payloads(folder):
    from .collection_coverage import validate_communication_counter

    metrics = json.loads((folder / 'metrics.json').read_text())
    validate_communication_counter(metrics)
    json_files = 0
    csv_rows = {}
    logged_bytes = 0
    for path in sorted(folder.glob('*.json')):
        if not finite_tree(json.loads(path.read_text())):
            raise ValueError('Nonfinite JSON data in ' + path.name)
        json_files += 1
    for path in sorted(folder.glob('*.csv')):
        count = 0
        with path.open(newline='') as stream:
            reader = csv.DictReader(stream)
            names = reader.fieldnames
            if not names or len(names) != len(set(names)):
                raise ValueError('Missing or duplicate CSV header in ' + path.name)
            for row in reader:
                if None in row or None in row.values():
                    raise ValueError('Malformed CSV row in ' + path.name)
                for text in row.values():
                    try:
                        value = float(text)
                    except ValueError:
                        continue
                    if not math.isfinite(value):
                        raise ValueError('Nonfinite CSV value in ' + path.name)
                column = JSON_COLUMNS.get(path.name)
                if column and not finite_tree(json.loads(row[column])):
                    raise ValueError('Nonfinite nested CSV payload in ' + path.name)
                if path.name == 'messages.csv':
                    value = int(row['bytes'])
                    if value < 0:
                        raise ValueError('Negative packet byte count')
                    logged_bytes += value
                count += 1
        csv_rows[path.name] = count
    if metrics['communication_bytes'] < logged_bytes:
        raise ValueError('Communication counter is below logged packet bytes')
    if metrics['messages'] < csv_rows.get('messages.csv', 0):
        raise ValueError('Message counter is below logged packets')
    return dict(json_files=json_files, csv_rows=csv_rows,
                logged_packet_bytes=logged_bytes,
                sent_payload_bytes=metrics['communication_bytes'],
                byte_unit='UTF-8 serialized JSON payload, excluding network framing')
