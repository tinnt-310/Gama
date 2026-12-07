"""Independent input/metadata contracts for the shared GUI/headless sessions."""
from dataclasses import asdict
import json
from pathlib import Path
from unittest.mock import patch
import pytest
from ranr.gama.headless import RunConfig
from ranr.gama.session import config_from_live, protocol_deviations, prepare, canonical_hash
from ranr.gama.infrastructure import allocation

@pytest.mark.parametrize('method',['Shortest Path','Original/Legacy'])
@pytest.mark.parametrize('mode',['fixed_station','mobile_robot'])
def test_baselines_need_no_training_or_calibration(method,mode):
    c=RunConfig(recommendation_method=method,charging_system_mode=mode,measure_minutes=7,deadline_minutes=13)
    assert c.effective_recommendation_method==method
    assert not c.calibration and not c.development

@pytest.mark.parametrize('method',['RANR-AW','No-P2P','No-Prediction','Fixed-Weights'])
def test_untrained_research_is_explicit_and_never_a_fallback(method):
    with pytest.raises(ValueError):RunConfig(method=method,recommendation_method=method,development=False,calibration='')
    assert RunConfig(method=method,recommendation_method=method,development=True).effective_recommendation_method==method
    with pytest.raises(ValueError):RunConfig(method=method,recommendation_method=method,development=True,calibrating=True)

@pytest.mark.parametrize('population',[(0,0),(1,1),(17,11),(83,47),(1000,700),(4999,5001)])
def test_population_allocation_preserves_exact_totals_and_support(population):
    for total,kind in zip(population,['private','taxi']):
        a=allocation(total,kind);assert sum(a.values())==total
        forbidden=['limo','minio'] if kind=='private' else ['vf3','vf6','vf8']
        assert all(a[k]==0 for k in forbidden)

@pytest.mark.parametrize('kw',[{'robot_speed_mps':0},{'robot_capacity_kwh':float('nan')},{'robot_reserve_soc':1},
    {'robot_initial_soc':0},{'robot_initial_soc':1.1},{'snapshot_interval_minutes':0},
    {'charging_trigger_soc':5},{'charging_trigger_soc':90},{'charging_target_soc':10},
    {'charging_trigger_soc':80,'charging_target_soc':70}])
def test_invalid_physical_overrides_rejected_before_agents(kw):
    with pytest.raises(ValueError):RunConfig(recommendation_method='Shortest Path',**kw)


def raw_configuration():
    c=asdict(RunConfig(recommendation_method='Shortest Path',private_evs=17,electric_taxis=11,background_cars=31,
        warmup_minutes=0,measure_minutes=10,deadline_minutes=10,coupled_physics=True,prediction_physical_clock=True))
    c['cars']=c.pop('background_cars');c['min_send_minutes']=.16666667;c['min_send_seconds']=10.;c['calibration_file']='';c['parameter_file']=''
    return c


def test_native_units_are_not_reconstructed_from_rounded_minutes():
    raw=raw_configuration();c=config_from_live(raw)
    assert c.min_send_seconds==10.
    assert c.private_evs==17 and c.electric_taxis==11 and c.background_cars==31
    raw['seed']=1.25
    with pytest.raises(ValueError,match='integer'):config_from_live(raw)


def test_short_collection_is_explicitly_experimental_and_cannot_overwrite(tmp_path):
    raw=raw_configuration();raw['calibrating']=True;raw['collection_policy']='shortest_path'
    (tmp_path/'session_request.json').write_text(json.dumps(dict(configuration=raw,experiment_kind='collection',experiment_name='ignored-user-label',data_split='train')))
    with patch('ranr.gama.session.provenance',return_value={'fixture':'metadata_only'}):
        r=prepare(tmp_path)
    assert r['experiment_name']=='Collect training data'
    assert r['protocol_eligible'] is False and r['dataset_verified'] is False
    assert set(r['protocol_deviations']) >= {'warmup_minutes','measure_minutes','deadline_minutes','private_evs','electric_taxis'}
    with pytest.raises(FileExistsError):prepare(tmp_path)


def test_hash_is_order_independent_but_semantics_are_bound():
    assert canonical_hash({'a':1,'b':2})==canonical_hash({'b':2,'a':1})
    assert canonical_hash({'a':1})!=canonical_hash({'a':2})


@pytest.mark.parametrize('value',[0,-1,float('nan')])
def test_invalid_world_clock_is_a_validation_error(value):
    with pytest.raises(ValueError):RunConfig(recommendation_method='Shortest Path',step_seconds=value)


def test_registry_override_preserves_station_ids_and_declared_totals(tmp_path):
    from ranr.gama.infrastructure import ROBOTS,validate_robot_registry_file
    import copy
    p=tmp_path/'registry.json';r=copy.deepcopy(ROBOTS);p.write_text(json.dumps(r))
    assert validate_robot_registry_file(p)=={'stations':11,'robots':113,'docks':93,'parking':2008}
    r['stations'].pop('cs_5');p.write_text(json.dumps(r))
    with pytest.raises(ValueError,match='IDs'):validate_robot_registry_file(p)
    r=copy.deepcopy(ROBOTS);r['expected_totals']['robots']+=1;p.write_text(json.dumps(r))
    with pytest.raises(ValueError,match='totals'):validate_robot_registry_file(p)


def test_prior_build_does_not_select_another_mode_or_short_collections(tmp_path):
    from ranr.gama.session import build_collection_prior
    current=tmp_path/'mobile_robot/run';current.mkdir(parents=True)
    current.joinpath('manifest.json').write_text(json.dumps({'config':{'charging_system_mode':'mobile_robot'}}))
    other=tmp_path/'fixed_station/full';other.mkdir(parents=True)
    other.joinpath('manifest.json').write_text(json.dumps({'status':'complete','protocol_eligible':True,'dataset_verified':True,'config':{'charging_system_mode':'fixed_station','seed':800001}}))
    with pytest.raises(ValueError,match='three verified full'):build_collection_prior(current)


@pytest.mark.parametrize('kind,overrides',[
    ('collection', {'calibrating':False}),
    ('scientific_evaluation', {'method':'RANR-AW','recommendation_method':'RANR-AW','development':True}),
    ('scientific_evaluation', {'recommendation_method':'Shortest Path'}),
])
def test_gui_bridge_and_headless_share_experiment_eligibility(tmp_path,kind,overrides):
    from ranr.gama.session import run_headless
    raw=raw_configuration();raw.update(overrides)
    (tmp_path/'session_request.json').write_text(json.dumps(dict(configuration=raw,experiment_kind=kind,data_split='train' if kind=='collection' else 'development')))
    with pytest.raises(ValueError,match='Collection requires|Scientific evaluation requires'):
        prepare(tmp_path)
    assert not (tmp_path/'manifest.json').exists()
    with patch('ranr.gama.validation.run_model',side_effect=AssertionError('Invalid request reached native execution')):
        with pytest.raises(ValueError,match='Collection requires|Scientific evaluation requires'):
            run_headless(config_from_live(raw),tmp_path/'headless',kind=kind)


def test_live_gui_has_no_invented_execution_timeout():
    raw=raw_configuration();raw.pop('timeout_seconds')
    assert config_from_live(raw).timeout_seconds is None
    raw['timeout_seconds']=123.
    assert config_from_live(raw).timeout_seconds==123.
