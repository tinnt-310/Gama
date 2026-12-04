"""Selected VinFast experimental profiles and independent physical ledger audits.

No service simulator lives here. Native GAMA owns all physical execution.
"""
from collections import Counter
from fractions import Fraction
import json
import math
from ranr.paths import ROOT

FLEET = json.loads((ROOT/'configs/gama/vinfast_fleet.json').read_text())
ROBOTS = json.loads((ROOT/'configs/gama/mobile_robots.json').read_text())


def allocation(count, category):
    """Hamilton allocation; exact rational quotas, ties in declared profile order."""
    if type(count) is not int or count < 0 or category not in ('private', 'taxi'):
        raise ValueError('Invalid fleet allocation')
    weights = [p[category+'_count'] for p in FLEET['profiles']]
    quotas = [Fraction(count*w, sum(weights)) for w in weights]
    counts = [int(q) for q in quotas]
    order = sorted(range(len(counts)), key=lambda i: (-(quotas[i]-counts[i]), i))
    for i in order[:count-sum(counts)]:
        counts[i] += 1
    return {p['key']: n for p, n in zip(FLEET['profiles'], counts)}


def station_config(name):
    assigned = ROBOTS['stations'][name]
    return {**ROBOTS['defaults'], **ROBOTS['profiles'][assigned['profile']],
            'grid_limit_kw': assigned['grid_limit_kw']}


def validate_registry():
    totals = {'stations': len(ROBOTS['stations'])}
    totals.update({key: sum(station_config(s)[key] for s in ROBOTS['stations'])
                   for key in ('robots', 'docks', 'parking')})
    if totals != ROBOTS['expected_totals']:
        raise ValueError('Mobile station totals differ')
    return totals


def validate_fleet_traits(traits, private_count, taxi_count):
    profiles = {p['name']: p for p in FLEET['profiles']}
    profiles.update({'VF 5': FLEET['profiles'][1], 'Herio Green': FLEET['profiles'][1]})
    for row in traits:
        profile = profiles.get(row.get('vehicle_model'))
        if profile is None or any(not math.isclose(row[k], profile[k], abs_tol=1e-10)
                                   for k in ('battery_capacity_kwh', 'consumption_kwh_km', 'max_kw')):
            raise ValueError('Vehicle does not match mandatory VinFast profile')
        if row.get('charging_efficiency') != .9:
            raise ValueError('EV charging efficiency changed')
    for category, count in [('private', private_count), ('taxi', taxi_count)]:
        base = 10000 if category == 'private' else 20000
        observed = Counter(profiles[r['vehicle_model']]['key'] for r in traits
                           if r['kind'] == category and base <= int(r['id']) < base+count)
        if observed != Counter({k: v for k, v in allocation(count, category).items() if v}):
            raise ValueError('VinFast category/model allocation differs')


TELEMETRY_TOTALS = ('movement_kwh', 'movement_m', 'ev_kwh', 'transfer_loss_kwh',
                    'grid_kwh', 'dock_loss_kwh', 'travel_seconds', 'service_seconds',
                    'recharge_seconds', 'dock_wait_seconds', 'other_seconds')


def _canonical_robot_telemetry(state):
    """Decode producer binary64 values without loosening physical tolerances.

    GAMA's JSON numeric display rounds to eight decimal places. Hex companions
    preserve the original doubles; every displayed value must still match its
    companion within that serialization bound. Legacy ledgers keep their original
    strict checks and cannot acquire this encoding through a validator override.
    """
    encoding = state.get('telemetry_encoding')
    if encoding is None:
        return state
    if encoding != 'binary64-hex-v1':
        raise ValueError('Unsupported exact robot telemetry encoding')

    def decode(row, fields):
        exact = row.get('telemetry_binary64')
        if not isinstance(exact, dict) or set(exact) != set(fields):
            raise ValueError('Incomplete exact robot telemetry')
        result = dict(row)
        for key in fields:
            text = exact[key]
            if not isinstance(text, str) or not text.lstrip('-').startswith('0x'):
                raise ValueError('Invalid robot telemetry hexadecimal value')
            try:
                value = float.fromhex(text)
            except (ValueError, OverflowError) as error:
                raise ValueError('Invalid robot telemetry hexadecimal value') from error
            displayed = row.get(key, 0.)
            if (type(displayed) not in (int, float) or not math.isfinite(displayed)
                    or not math.isfinite(value)
                    or abs(displayed-value) > 5e-9 + max(math.ulp(value), math.ulp(float(displayed)))):
                raise ValueError('Displayed robot telemetry differs from exact producer value: '+key)
            result[key] = value
        return result

    result = decode(state, TELEMETRY_TOTALS)
    result['robots'] = [decode(row, (*TELEMETRY_TOTALS, 'energy')) for row in state['robots']]
    return result


def validate_robot_state(state, *, tol=1e-7):
    state = _canonical_robot_telemetry(state)
    c = state['config']; robots = state['robots']; jobs = state['jobs']
    stored = sum(r['energy'] for r in robots)
    losses = state['movement_kwh']+state['transfer_loss_kwh']+state['dock_loss_kwh']
    station_residual = state['initial_kwh']+state['grid_kwh']-stored-state['ev_kwh']-losses
    if not math.isfinite(station_residual) or abs(station_residual) > tol:
        raise ValueError(f'Robot energy conservation residual: {station_residual}')
    if len(robots) != c['robots'] or len({r['id'] for r in robots}) != len(robots):
        raise ValueError('Duplicate/missing robots')
    if any(not 0 <= r['energy'] <= c['capacity_kwh']+tol for r in robots):
        raise ValueError('Robot battery bounds')
    occupied = [j['parking'] for j in jobs if j['parking'] >= 0]
    docks = [r['dock'] for r in robots if r['dock'] >= 0]
    assignments = [r['job'] for r in robots if r['job']]
    if len(occupied) > c['parking'] or len(occupied) != len(set(occupied)):
        raise ValueError('Parking capacity/identity violation')
    if len(docks) > c['docks'] or len(docks) != len(set(docks)):
        raise ValueError('Dock occupancy violation')
    if len(assignments) != len(set(assignments)):
        raise ValueError('Duplicate robot assignment')
    if any(not -tol <= j['delivered'] <= j['energy']+tol or
           not math.isclose(j['remaining']+j['delivered'], j['energy'], abs_tol=tol) for j in jobs):
        raise ValueError('EV demand/energy ledger mismatch')
    if not math.isclose(sum(j['delivered'] for j in jobs), state['ev_kwh'], abs_tol=tol):
        raise ValueError('Robot output differs from EV receipts')
    if state.get('telemetry_schema') == 'robot-telemetry-v1':
        for key in ('movement_kwh','movement_m','ev_kwh','transfer_loss_kwh','grid_kwh','dock_loss_kwh'):
            if abs(sum(r.get(key,0.) for r in robots)-state.get(key,0.)) > tol:
                raise ValueError('Per-robot telemetry differs from station ledger: '+key)
        for r in robots:
            initial=c['capacity_kwh']*c['initial_soc']
            residual=initial+r.get('grid_kwh',0.)-r.get('ev_kwh',0.)-r.get('movement_kwh',0.)-r.get('transfer_loss_kwh',0.)-r.get('dock_loss_kwh',0.)-r['energy']
            if abs(residual)>tol:
                raise ValueError('Individual robot energy conservation')
        for key in ('travel_seconds','service_seconds','recharge_seconds','dock_wait_seconds','other_seconds'):
            if abs(sum(r.get(key,0.) for r in robots)-state.get(key,0.)) > 1e-6:
                raise ValueError('Per-robot time telemetry differs: '+key)
    return {'energy_residual_kwh': station_residual, 'robot_count': len(robots),
            'jobs': len(jobs), 'grid_kwh': state['grid_kwh'], 'stored_kwh': stored,
            'movement_m': state['movement_m'], 'losses_kwh': losses}


def validate_robot_registry_file(path):
    if not path.is_absolute(): raise ValueError('Robot registry override needs an absolute path')
    value=json.loads(path.read_text())
    if set(value['stations'])!=set(ROBOTS['stations']): raise ValueError('Robot registry must preserve the eleven station IDs')
    totals={'stations':11,'robots':0,'docks':0,'parking':0}
    for name,assignment in value['stations'].items():
        c={**value['defaults'],**value['profiles'][assignment['profile']], 'grid_limit_kw':assignment['grid_limit_kw']}
        for key in ('robots','docks','parking','layout_columns'):
            if type(c[key]) is not int or c[key]<=0: raise ValueError('Invalid registry count: '+key)
        for key in ('capacity_kwh','ev_power_kw','dock_power_kw','speed_mps','bay_spacing_m','dock_spacing_m'):
            if not math.isfinite(c[key]) or c[key]<=0: raise ValueError('Invalid registry physical value: '+key)
        if not math.isfinite(c['grid_limit_kw']) or c['grid_limit_kw']<0: raise ValueError('Invalid grid capacity')
        for key in ('robots','docks','parking'): totals[key]+=c[key]
    if value.get('expected_totals')!=totals: raise ValueError('Registry totals differ from station resources')
    return totals
