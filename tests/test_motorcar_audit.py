from ranr.gama.motorcar_audit import station_distances
import math,pytest

def graph(rules=()):
 return dict(station_nodes=[0,1,2,3,4,5,6,7,8,9,10],turn_rules=list(rules),arcs=[dict(routing_arc_id=i,**x)for i,x in enumerate([{'from':0,'to':1,'metres':10.},{'from':1,'to':2,'metres':10.},{'from':2,'to':3,'metres':10.},{'from':1,'to':4,'metres':5.},{'from':4,'to':3,'metres':30.}])])
def test_via_way_restriction_has_history():
 g=graph([dict(prefix=[0,1],next=[2],only=False)])
 assert station_distances(g,0)[3]==45.
 assert station_distances(g,1)[3]==20.
 assert station_distances(g,2,(0,1))[3]==math.inf
 assert station_distances(g,2)[3]==10.
def test_only_via_prevents_wrong_exit_after_resume():
 g=graph([dict(prefix=[0],next=[1],only=True),dict(prefix=[0,1],next=[2],only=True)])
 assert station_distances(g,0)[4]==math.inf
 assert station_distances(g,1)[4]==5.
 assert station_distances(g,1,(0,))[4]==math.inf
def test_bad_recorded_history_rejected():
 with pytest.raises(ValueError,match='history'):station_distances(graph(),1,(4,))
