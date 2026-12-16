"""Strict physical tolerances and exact transport over long counter streams."""
import copy
from decimal import Decimal
import math
import pytest
from test_vinfast_mobile import bridge, one_robot
from ranr.gama.infrastructure import TELEMETRY_TOTALS, validate_robot_state


def round_display(value):
    if isinstance(value, float):
        return round(value, 8)
    if isinstance(value, list):
        return [round_display(v) for v in value]
    if isinstance(value, dict):
        return {k:round_display(v) for k,v in value.items()}
    return value


def test_native_station_reduction_matches_independent_decimal_sum(bridge):
    config = one_robot(robots=3, docks=3, grid_limit_kw=360)
    commands = ['I'] + [f'J,v{i},{i*613+.125},24,50,1e100' for i in range(60)]
    state, = bridge(commands + ['T,64800,1', 'S'], config)
    validate_robot_state(state)
    for key in TELEMETRY_TOTALS:
        reference = sum((Decimal.from_float(float(r.get(key, 0))) for r in state['robots']), Decimal(0))
        assert abs(Decimal.from_float(state[key])-reference) <= Decimal.from_float(2*math.ulp(state[key]))


def test_exact_export_preserves_live_state_and_strict_energy_check(bridge):
    config = one_robot(robots=3, docks=1, initial_soc=.11, grid_limit_kw=120)
    original, exported, unchanged = bridge(
        ['I','J,a,0.125,10,24,1e100','J,b,0.126,10,50,1e100',
         'A,50000','S','E','S'], config)
    assert original == unchanged
    validate_robot_state(round_display(exported))
    assert exported['telemetry_encoding'] == 'binary64-hex-v1'
    forged = round_display(exported)
    forged['robots'][0]['grid_kwh'] += .001
    with pytest.raises(ValueError, match='exact producer'):
        validate_robot_state(forged)


def test_legacy_ledgers_do_not_gain_a_tolerance_exemption(bridge):
    state, = bridge(['I','A,10','S'], one_robot())
    state['grid_kwh'] = 2e-7
    with pytest.raises(ValueError, match='energy conservation'):
        validate_robot_state(state)


def test_exact_encoding_is_complete_and_cannot_override_physics(bridge):
    exported, = bridge(['I','A,10','E'], one_robot())
    absent = copy.deepcopy(exported)
    del absent['telemetry_binary64']['grid_kwh']
    with pytest.raises(ValueError, match='Incomplete exact'):
        validate_robot_state(absent)
    forged = copy.deepcopy(exported)
    forged['robots'][0]['telemetry_binary64']['energy'] = (199.).hex()
    forged['robots'][0]['energy'] = 199.
    with pytest.raises(ValueError, match='energy conservation'):
        validate_robot_state(forged)
