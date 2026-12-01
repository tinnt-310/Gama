from dataclasses import asdict
import pytest
from ranr.gama.headless import RunConfig
from ranr.gama.contracts import validate_configuration


def test_shortest_policy_is_explicit_and_only_for_collection():
    assert RunConfig(development=True).collection_policy == 'legacy_randomized'
    assert RunConfig(development=True).road_direction_policy == 'osm_oneway'
    assert asdict(RunConfig(development=True,calibrating=True,collection_policy='shortest_path'))['collection_policy']=='shortest_path'
    with pytest.raises(ValueError,match='calibrating'):RunConfig(collection_policy='shortest_path')


@pytest.mark.parametrize('field,value',[('collection_policy','euclidean'),('collection_policy','minimum_wait'),('road_direction_policy','ignore_tags')])
def test_unsupported_semantics_rejected(field,value):
    with pytest.raises(ValueError):RunConfig(**{field:value})


def test_legacy_bidirectional_only_development_diagnostic():
    with pytest.raises(ValueError,match='development'):RunConfig(road_direction_policy='legacy_bidirectional')
    assert RunConfig(development=True,road_direction_policy='legacy_bidirectional').road_direction_policy=='legacy_bidirectional'


def test_configuration_rejects_silent_policy_or_topology_substitution():
    for name,a,b in [('collection_policy','shortest_path','legacy_randomized'),('road_direction_policy','osm_oneway','legacy_bidirectional')]:
        with pytest.raises(ValueError,match=name):validate_configuration({name:a},{name:b})
