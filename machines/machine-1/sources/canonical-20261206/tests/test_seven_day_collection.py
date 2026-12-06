import csv
from dataclasses import replace
import json

import pytest
from ranr.gama.headless import RunConfig
from ranr.gama.session import protocol_deviations
from ranr.gama.collection_coverage import (
    validate_communication_counter, validate_measurement_coverage,
)
from ranr.paths import ROOT


def test_seven_day_registration_keeps_the_full_fleet_and_clocks():
    config = RunConfig.load(ROOT/'configs/gama/calibration_7day.json')
    assert config.warmup_minutes+config.measure_minutes+config.deadline_minutes == 10800
    for mode in ('fixed_station','mobile_robot'):
        current = replace(config, charging_system_mode=mode)
        assert protocol_deviations(current,'collection') == {}
    assert 'warmup_minutes' in protocol_deviations(replace(config,warmup_minutes=0),'collection')
    assert 'physical_substep_seconds' in protocol_deviations(replace(config,physical_substep_seconds=.5),'collection')
    assert 'measure_minutes' in protocol_deviations(replace(config,measure_minutes=10079),'collection')


@pytest.mark.parametrize('value',[-723699906, -1, float('nan'), float('inf'), 1.5, True, 2**53+2])
def test_bad_communication_counter_rejected(value):
    with pytest.raises(ValueError):
        validate_communication_counter({'communication_bytes':value})


def test_large_exact_counter_retained():
    assert validate_communication_counter({'communication_bytes':3571267390.})


def test_measurement_coverage_excludes_warmup_and_drain(tmp_path):
    config = dict(warmup_minutes=360, measure_minutes=10080, snapshot_interval_minutes=5)
    rows = [dict(snapshot=json.dumps(dict(sid=sid,issued=360+5*index)))
            for index in range(2016) for sid in range(11)]
    def write(values):
        with (tmp_path/'calibration_snapshots.csv').open('w') as stream:
            writer=csv.DictWriter(stream,fieldnames=['snapshot'])
            writer.writeheader();writer.writerows(values)
    write(rows)
    assert validate_measurement_coverage(tmp_path,config)['station_snapshots']==22176
    for values in (rows[:-1],rows+[rows[0]],rows+[dict(snapshot=json.dumps(dict(sid=0,issued=0)))]):
        write(values)
        with pytest.raises(ValueError):
            validate_measurement_coverage(tmp_path,config)


def test_payload_validation_rejects_nonfinite_values_and_underreported_bytes(tmp_path):
    from ranr.gama.collection_payloads import validate_collection_payloads
    def metrics(value):
        (tmp_path/'metrics.json').write_text(json.dumps(dict(communication_bytes=value,messages=1)))
    (tmp_path/'messages.csv').write_text('bytes\n17\n')
    metrics(17)
    assert validate_collection_payloads(tmp_path)['logged_packet_bytes']==17
    metrics(16)
    with pytest.raises(ValueError,match='below logged'):
        validate_collection_payloads(tmp_path)
    metrics(17)
    (tmp_path/'other.csv').write_text('soc\nNaN\n')
    with pytest.raises(ValueError,match='Nonfinite CSV'):
        validate_collection_payloads(tmp_path)
    (tmp_path/'other.csv').unlink()
    (tmp_path/'bad.json').write_text('{"nested": [NaN]}')
    with pytest.raises(ValueError,match='Nonfinite JSON'):
        validate_collection_payloads(tmp_path)
