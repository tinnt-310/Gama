from pathlib import Path
import pytest
from ranr.gama.launcher import jvm_flags
from ranr.gama.headless import RunConfig,native_parameter_values


def test_default_launcher_profile_is_unchanged():
    assert jvm_flags({})==['-Xms128m','-Xmx2048m']


@pytest.mark.parametrize('collector,flag',[('serial','-XX:+UseSerialGC'),('g1','-XX:+UseG1GC'),('parallel','-XX:+UseParallelGC')])
def test_explicit_profiles_preserve_heap_and_select_one_collector(collector,flag):
    assert jvm_flags({'RANR_JAVA_GC':collector,'RANR_JAVA_HEAP_MIB':'4096','RANR_JAVA_INITIAL_HEAP_MIB':'512'})==['-Xms512m','-Xmx4096m',flag]


@pytest.mark.parametrize('env',[{'RANR_JAVA_GC':'g1 -Xmx999g'},{'RANR_JAVA_INITIAL_HEAP_MIB':'4096'},{'RANR_JAVA_HEAP_MIB':'NaN'},{'RANR_JAVA_HEAP_MIB':'0'}])
def test_invalid_resource_profiles_rejected(env):
    with pytest.raises(ValueError):jvm_flags(env)


def test_shared_xml_binding_preserves_collect_and_driver_contract():
    config=RunConfig(development=True,calibrating=True,collection_policy='shortest_path',agent_query_cache=True,compliance=.8,defer_probability=.05)
    value=native_parameter_values(config,Path('/tmp/benchmark'),'stable-identity')
    assert value['ranr_collection_policy']=='shortest_path' and value['ranr_road_direction_policy']=='osm_oneway'
    assert value['ranr_agent_query_cache'] is True and value['ranr_true_compliance']==.8 and value['ranr_true_defer']==.05
    assert value['ranr_output']==str(Path('/tmp/benchmark')) and value['ranr_run_id']=='stable-identity'


@pytest.mark.parametrize('bad',[0,1,'true',None])
def test_cache_profile_identity_is_boolean(bad):
    with pytest.raises(ValueError,match='agent_query_cache'):RunConfig(development=True,agent_query_cache=bad)
