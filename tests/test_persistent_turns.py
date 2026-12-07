import pytest
from ranr.gama.persistent_turns import PersistentTurns
from ranr.gama.motorcar_audit import station_distances

def graph(only=False):
    data=[(0,1,'from'),(1,2,'via'),(2,1,'via'),(2,3,'to'),(1,4,'other')]
    return dict(routing_model='motorcar-road-profile-v2-way-state',turn_rules=[],station_nodes=list(range(5)),
        via_rules=[dict(id='7',from_ways=['from'],via_way='via',to_ways=['to'],entry_nodes=['1','2'],only=only)],
        arcs=[dict(routing_arc_id=i,**{'from':f,'to':t,'metres':1.,'osm_id':w,'osm_from':str(f),'osm_to':str(t)})for i,(f,t,w)in enumerate(data)])

@pytest.mark.parametrize('reversals',[0,1,2,10,100])
def test_reverse_loops_never_erase_no_turn(reversals):
    m=PersistentTurns(graph());state=((),())
    for aid in [0,1]+[2,1]*reversals:state=m.advance(*state,aid)
    assert state[1]==('7',)
    assert m.advance(*state,3) is None
    assert m.advance((),(),3)==((),())

def test_only_turn_and_early_exit():
    m=PersistentTurns(graph(True));state=m.advance((),(),0)
    assert m.advance(*state,4) is None
    state=m.advance(*state,1);state=m.advance(*state,2)
    assert m.advance(*state,4) is None
    state=m.advance(*state,1)
    assert m.advance(*state,3)==((),())

def test_recorded_pending_state_changes_distances():
    g=graph()
    assert station_distances(g,2)[3]==1.
    assert station_distances(g,2,(),('7',))[3]==float('inf')
    with pytest.raises(ValueError,match='via'):station_distances(g,2,(),('bogus',))

def test_exit_via_then_reenter_has_no_old_context():
    m=PersistentTurns(graph());s=m.advance((),(),0);s=m.advance(*s,1);s=m.advance(*s,2)
    assert m.advance(*s,4)==((),())


@pytest.mark.parametrize('bad',[{'origin_speed_mps':[2.5]},{'origin_path_active':[True]},{'route_turn_prefix':[True]}, {'route_via_relations':['7','7']},{'routing_context_schema':list('persistent-turn-context-v1')}])
def test_reject_actual_GAML_map_coercion_and_corrupt_history(bad):
    from ranr.gama.persistent_turns import validate_recorded_context
    record=dict(routing_context_schema='persistent-turn-context-v1',route_turn_prefix=[1],route_via_relations=['7'],origin_speed_mps=2.5,origin_path_active=True)
    validate_recorded_context(record)
    with pytest.raises(ValueError):validate_recorded_context({**record,**bad})
