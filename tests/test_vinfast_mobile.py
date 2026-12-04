"""Independent analytical checks against the exact Java code loaded by GAMA."""
import json
import subprocess
from pathlib import Path
from collections import Counter
import math
import random
import pytest
from ranr.paths import ROOT
from ranr.gama.infrastructure import FLEET, allocation, station_config, validate_registry, validate_robot_state

import os

@pytest.fixture(scope='module')
def bridge(tmp_path_factory):
    classes=tmp_path_factory.mktemp('vinfast_java')
    gama_home=Path(os.environ.get('GAMA_HOME', 'C:/Program Files/Gama' if os.name == 'nt' else '/opt/gama-platform'))
    javac=str(gama_home/('jdk/bin/javac.exe' if os.name == 'nt' else 'jdk/bin/javac'))
    java=str(gama_home/('jdk/bin/java.exe' if os.name == 'nt' else 'jdk/bin/java'))
    subprocess.run([javac,'-encoding','UTF-8','-d',str(classes),
                    str(ROOT/'scripts/java/VinfastInfrastructure.java'),str(ROOT/'scripts/java/VinfastHarness.java')],check=True,capture_output=True)
    def run(commands, config=None, fleet=False):
        prefix=[]
        if config:
            prefix=['C,'+k+','+str(v) for k,v in config.items()]
        if fleet:
            prefix=['P,'+','.join(str(p[k]) for k in ('key','name','battery_capacity_kwh','consumption_kwh_km','max_kw','private_count','taxi_count')) for p in FLEET['profiles']]
        result=subprocess.run([java,'-cp',str(classes),'evstation.ranrkernel.VinfastHarness'],input='\n'.join(prefix+commands)+'\n',text=True,capture_output=True)
        if result.returncode:
            raise RuntimeError(result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines()]
    return run

def one_robot(**override):
    return {**station_config('cs_1'),'robots':1,'docks':1,'parking':4,**override}


def test_individual_robot_ledgers_and_motion_events_are_independently_consistent(bridge):
    config=one_robot(capacity_kwh=20)
    state,=bridge(['I','J,a,0.125,10,24,1e100','J,b,0.126,10,24,1e100','A,50000','S'],config)
    validate_robot_state(state)
    assert all(j['status']=='completed' for j in state['jobs'])
    robot=state['robots'][0]
    assert math.isclose(robot['ev_kwh'],20.,abs_tol=1e-8) and robot['grid_kwh']>0 and robot['movement_m']>0
    events=state['events'];checked=0
    assert all(float.fromhex(e['at_seconds_hex'])==e['at'] for e in events)
    for index,event in enumerate(events):
        if event['type']!='movement_started':continue
        arrival=next(e for e in events[index+1:] if e['robot']==event['robot'] and e['type'] in ('arrived_at_ev','arrived_at_dock'))
        assert abs(arrival['at']-event['at']-event['remaining_distance_m']/config['speed_mps'])<1e-8
        assert math.isclose(arrival['x_m'],event['target_x_m'],abs_tol=1e-8)
        assert math.isclose(arrival['y_m'],event['target_y_m'],abs_tol=1e-8)
        checked+=1
    assert checked>=3
    robot['grid_kwh']+=.1
    with pytest.raises(ValueError,match='telemetry'):validate_robot_state(state)


def test_dock_wait_is_recorded_per_robot_without_resource_overlap(bridge):
    config=one_robot(robots=3,docks=1,initial_soc=.11,parking=5)
    state,=bridge(['I','J,a,0.125,5,24,1e100','J,b,0.126,5,24,1e100','J,c,0.127,5,24,1e100','A,50000','S'],config)
    validate_robot_state(state)
    assert sum(r.get('dock_wait_seconds',0) for r in state['robots'])>0
    assert all(e['dock']<0 for e in state['events'] if e['robot_state']=='CHARGING_EV')

def test_registry():
    assert validate_registry()==dict(stations=11,robots=113,docks=93,parking=2008)

@pytest.mark.parametrize('category,count', [('private',1000),('taxi',700),('private',7),('taxi',11),('private',1),('taxi',0)])
def test_exact_seeded_allocation(bridge,category,count):
    a,b,c=bridge([f'F,{category},{count},42',f'F,{category},{count},42',f'F,{category},{count},43'],fleet=True)
    assert a==b
    observed=Counter(p['key'] for p in a)
    assert observed==Counter({k:v for k,v in allocation(count,category).items() if v})
    assert Counter(p['key'] for p in c)==observed
    if count>10:assert a!=c
    for p in a:
        assert p['vehicle_model']!='VF 5 / Herio Green'
        if p['key']=='vf5':assert p['vehicle_model']==('Herio Green' if category=='taxi' else 'VF 5')

@pytest.mark.parametrize('power',[24,50,80,100])
@pytest.mark.parametrize('energy',[.001,.1,5,35])
def test_single_service_closed_form(bridge,power,energy):
    c=one_robot()
    state,=bridge(['I',f'J,ev,0.125,{energy},{power},1e100','A,100000','S'],c)
    j=state['jobs'][0]
    # Independent exact Manhattan geometry + source-side energy integration.
    travel=(c['bay_origin_x_m']+c['bay_origin_y_m'])/c['speed_mps']
    start=.125+travel+c['connect_seconds']
    finish=start+3600*energy/(.9*min(66.67,power))+c['disconnect_seconds']
    assert j['start']==pytest.approx(start,abs=1e-8)
    assert j['finish']==pytest.approx(finish,abs=1e-8)
    assert j['status']=='completed'
    assert j['delivered']==pytest.approx(energy,abs=1e-9)
    validate_robot_state(state)

def test_fractional_events_and_partition_invariance(bridge):
    c=one_robot();commands=['I','J,a,0.123456789,2,24,1e100','J,b,0.123456789,3,50,1e100']
    direct,=bridge(commands+['A,3000','S'],c)
    cuts=[.1,.123456788,.123456789,40.123456789,70.123456789,71.25,365.7,1200,3000]
    divided,=bridge(commands+[f'A,{v}' for v in cuts]+['S'],c)
    for a,b in zip(direct['jobs'],divided['jobs']):
        assert a['start']==pytest.approx(b['start'],abs=1e-7)
        assert a['finish']==pytest.approx(b['finish'],abs=1e-7)
        assert a['delivered']==pytest.approx(b['delivered'],abs=1e-8)
    assert divided['jobs'][1]['start']>=divided['jobs'][0]['finish']
    validate_robot_state(divided)

def test_finite_battery_recharge_and_dock_queue(bridge):
    c=one_robot(robots=3,docks=1,parking=8,initial_soc=.11,grid_limit_kw=60)
    before,after=bridge(['I','J,a,0,20,100,1e100','J,b,0,20,100,1e100','J,c,0,20,100,1e100','A,100','S','A,50000','S'],c)
    assert sum(r['state']=='RECHARGING' for r in before['robots'])<=1
    assert any(r['state']=='WAITING_FOR_DOCK' for r in before['robots'])
    assert all(j['status']=='completed' for j in after['jobs'])
    assert after['grid_kwh']>0 and after['dock_loss_kwh']>0
    validate_robot_state(before);validate_robot_state(after)

def test_full_parking_cancellation_infeasible(bridge):
    c=one_robot(parking=1,capacity_kwh=20)
    full,finished=bridge(['I','J,a,0.5,10,24,100','J,b,0.5,18,24,1e100','J,c,0.5,1,24,1e100','A,1','S','A,10000','S'],c)
    assert sum(j['parking']>=0 for j in full['jobs'])==1
    assert full['jobs'][1]['status']=='pending'
    assert [j['status'] for j in finished['jobs']]==['cancelled','infeasible','completed']
    validate_robot_state(finished)

def test_outage_pauses_power_without_losing_energy(bridge):
    c=one_robot()
    paused,resumed=bridge(['I','J,a,0,10,100,1e100','A,100','O,0,0','A,1000','S','O,1,1','A,2000','S'],c)
    expected=.9*66.67*30/3600
    assert paused['jobs'][0]['delivered']==pytest.approx(expected)
    assert resumed['jobs'][0]['status']=='completed'
    validate_robot_state(paused);validate_robot_state(resumed)

def test_shadow_does_not_mutate_live_state(bridge):
    c=one_robot()
    before,forecast,after=bridge(['I','J,a,0,20,24,1e100','A,10','S','H,0,1,24','S'],c)
    assert before==after
    assert forecast['waits'][0]>0
    assert forecast['total']>=forecast['waits'][0]
    validate_robot_state(forecast['state'])

def test_randomized_conservation(bridge):
    rng=random.Random(55123);c=one_robot(robots=3,parking=10,docks=2,grid_limit_kw=120)
    commands=['I']+[f'J,v{i},{rng.random()*400:.12f},{rng.uniform(.001,45):.12f},{rng.choice([24,50,80,100])},1e100' for i in range(40)]
    states=bridge(commands+sum(([f'A,{v}','S'] for v in [100,500,2000,10000,50000]),[]),c)
    for s in states:validate_robot_state(s)
    assert all(j['status']=='completed' for j in states[-1]['jobs'])


def test_paired_externality_independent_closed_form(bridge):
    c=one_robot()
    baseline,inserted=bridge(['I','J,other,30,1,24,1e100','B','H,0,1,24'],c)
    expected_subject_wait=70/60
    expected_other_start=70+3600/(.9*24)+30+6+30
    expected_h=(expected_other_start-100)/60
    observed_h=inserted['total']-inserted['waits'][0]-baseline['total']
    assert inserted['waits'][0]==pytest.approx(expected_subject_wait)
    assert observed_h==pytest.approx(expected_h,abs=1e-8)
    validate_robot_state(baseline['state']);validate_robot_state(inserted['state'])


def test_externality_includes_battery_replenishment(bridge):
    c=one_robot(capacity_kwh=20)
    baseline,inserted=bridge(['I','J,other,30,5,24,1e100','B','H,0,12,24'],c)
    assert baseline['state']['grid_kwh']==0
    assert inserted['state']['grid_kwh']>0
    assert inserted['total']-inserted['waits'][0]-baseline['total']>30
    validate_robot_state(inserted['state'])


def test_zero_grid_permanent_infeasibility_terminates(bridge):
    state,=bridge(['I','J,a,0,10,24,1e100','A,10000','S'],one_robot(initial_soc=.1,grid_limit_kw=0))
    assert state['jobs'][0]['status']=='infeasible'
    validate_robot_state(state)


def test_malformed_energy_is_rejected(bridge):
    for energy in ['-1','NaN','101']:
        with pytest.raises(RuntimeError,match='invalid robot request|EV capacity/SOC'):
            bridge(['I',f'J,a,0,{energy},24,1e100'],one_robot())


def test_robot_intent_does_not_fabricate_grid_attribution():
    from gama_ledger_fixture import ledger_fixture
    from ranr.gama.contracts import validate_charging_ledger
    intents,attempts,outcomes,final=ledger_fixture()
    row=final[0]
    row.update(charging_system_mode='mobile_robot',energy_source='robot_battery',source_output_kwh=row.pop('grid_kwh'))
    validate_charging_ledger(intents,attempts,outcomes,final)
    row['grid_kwh']=row['source_output_kwh']
    with pytest.raises(ValueError,match='cannot be labelled grid'):
        validate_charging_ledger(intents,attempts,outcomes,final)
