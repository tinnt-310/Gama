from ranr.gama.road_access import motorcar_profile
from ranr.gama.road_turns import compile_turns
import pytest

@pytest.mark.parametrize('tags,admitted,direction',[
 ({'highway':'residential'},True,0),
 ({'highway':'footway','access':'yes'},False,0),
 ({'highway':'steps','motorcar':'yes'},False,0),
 ({'highway':'residential','access':'no','motorcar':'yes'},True,0),
 ({'highway':'residential','motorcar':'no','access':'yes'},False,0),
 ({'highway':'primary','oneway':'no','oneway:motorcar':'yes'},True,1),
 ({'highway':'primary','oneway':'-1'},True,-1),
 ({'highway':'service','access':'destination'},False,0),
 ({'highway':'service','access':'customers'},False,0),
 ({'highway':'service','access':'private'},False,0),
 ({'highway':'service','vehicle:conditional':'no @ (Mo)'},False,0),
 ({'highway':'service','maxwidth':'1.5'},False,0),
 ({'highway':'primary','oneway':'reversible'},False,0),
 ({'highway':'motorway'},True,1),
])
def test_profile(tags,admitted,direction):
 r=motorcar_profile(tags);assert r['admitted']==admitted;assert r['direction']==direction

def arc(i,way,u,v):return dict(id=i,way=str(way),source=str(u),target=str(v))
def relation(kind,via=2):return dict(id=5,tags=dict(restriction=kind),members=[dict(role='from',type='way',ref=1),dict(role='via',type='way',ref=via),dict(role='to',type='way',ref=3)])
def test_no_via_way_preserves_intermediate_exits():
 arcs=[arc(0,1,0,1),arc(1,2,1,2),arc(2,2,2,3),arc(3,3,3,4),arc(4,4,2,5)]
 rules,audit=compile_turns(arcs,[relation('no_left_turn')],{'2':dict(nodes=[1,2,3])})
 assert rules==[dict(prefix=[0,1,2],next=[3],only=False,source='5')]
 assert audit[0]['status']=='COMPILED'
def test_only_via_blocks_wrong_intermediate_exit():
 arcs=[arc(0,1,0,1),arc(1,2,1,2),arc(2,2,2,3),arc(3,3,3,4),arc(4,4,2,5)]
 rules,_=compile_turns(arcs,[relation('only_right_turn')],{'2':dict(nodes=[1,2,3])})
 assert {tuple(r['prefix']):r['next']for r in rules}=={(0,):[1],(0,1):[2],(0,1,2):[3]}
def test_only_missing_connection_never_ignored():
 rules,_=compile_turns([arc(0,1,0,1)],[relation('only_right_turn')],{'2':dict(nodes=[1,2,3])})
 assert rules==[dict(prefix=[0],next=[],only=True,source='5')]
def test_no_u_turn_does_not_prohibit_straight_same_way():
 r=dict(id=1,tags=dict(restriction='no_u_turn'),members=[dict(role='from',type='way',ref=1),dict(role='via',type='node',ref=1),dict(role='to',type='way',ref=1)])
 rules,_=compile_turns([arc(0,1,0,1),arc(1,1,1,0),arc(2,1,1,2)],[r],{})
 assert rules[0]['next']==[1]
def test_barrier_no_crossing():
 rules,_=compile_turns([arc(0,1,0,1),arc(1,2,1,2)],[],{},[dict(id=1,passable=False)])
 assert rules==[dict(prefix=[0],next=[1],only=False,source='barrier:1')]


def test_only_way_must_take_mandatory_exit_before_via_continues():
 arcs=[arc(0,1,0,1),arc(1,2,1,2),arc(2,2,2,3),arc(3,3,2,4)]
 rules,_=compile_turns(arcs,[relation('only_right_turn')],{'2':dict(nodes=[1,2,3])})
 assert {tuple(r['prefix']):r['next']for r in rules}=={(0,):[1],(0,1):[3]}
