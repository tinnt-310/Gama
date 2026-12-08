import copy
import math
import random
import pytest
from ranr.gama.collect_audit import audit_driver_response,audit_graph,audit_shapefile_directions,keyed_uniform,shortest_offer,shortest_paths,tags_direction


@pytest.mark.parametrize('seed',range(100))
def test_directed_Dijkstra_against_independent_Floyd_Warshall(seed):
    rng=random.Random(seed);n=8;matrix=[[0 if i==j else math.inf for j in range(n)] for i in range(n)];adj={i:[] for i in range(n)}
    for i in range(n):
        for j in range(n):
            if i!=j and rng.random()<.2:
                weight=rng.randrange(1,40);adj[i].append((j,weight));matrix[i][j]=weight
    for k in range(n):
        for i in range(n):
            for j in range(n):matrix[i][j]=min(matrix[i][j],matrix[i][k]+matrix[k][j])
    for start in range(n):
        actual=shortest_paths(adj,start)
        assert all(actual.get(end,math.inf)==matrix[start][end] for end in range(n))


def test_shortest_is_network_distance_with_feasibility_and_stable_ties():
    assert shortest_offer([100,200],[10,1])==0
    assert shortest_offer([100,100],[1,1])==0
    assert shortest_offer([100,200],[-1,1])==1
    assert shortest_offer([-1,200],[1,-1])==-1
    assert shortest_offer([],[])==-1
    with pytest.raises(ValueError):shortest_offer([math.nan],[1])


@pytest.mark.parametrize('tags,expected',[('"oneway"=>"yes"',1),('"oneway"=>"-1"',-1),('"junction"=>"roundabout"',1),('"oneway"=>"no","junction"=>"roundabout"',0),('',0),('"oneway"=>"no","oneway:motorcar"=>"yes"',1),('"oneway"=>"yes","oneway:motorcar"=>"no"',0)])
def test_direction_rules(tags,expected):assert tags_direction(tags)==expected


def test_geometry_direction_oracle_rejects_a_reverse_arc_even_with_matching_flag(tmp_path):
    import shapefile
    from pyproj import Transformer
    p=tmp_path/'road';writer=shapefile.Writer(str(p));writer.field('osm_id','C');writer.field('other_tags','C',size=254)
    points=[(109.18,12.23),(109.181,12.231)];writer.line([points]);writer.record('42','"oneway"=>"yes"');writer.close()
    project=Transformer.from_crs(4326,32649,always_xy=True);a,b=map(lambda p:project.transform(*p),points);coords=[[100.,100.],[100+b[0]-a[0],100-b[1]+a[1]]]
    edge=dict(id=0,osm_id='42',tags='"oneway"=>"yes"',direction=1,points=coords,metres=math.dist(*coords),**{'from':0,'to':1})
    graph=dict(nodes=[dict(id=i,x=p[0],y=p[1]) for i,p in enumerate(coords)],station_nodes=[0]*11,arcs=[edge],road_direction_policy='osm_oneway')
    audit_graph(graph);assert audit_shapefile_directions(graph,p.with_suffix('.shp'))['arcs_checked']==1
    reverse=dict(edge,id=1,points=coords[::-1],**{'from':1,'to':0});graph['arcs'].append(reverse)
    audit_graph(graph)  # A flag-only self-check would pass this incorrect graph.
    with pytest.raises(ValueError,match='violates'):audit_shapefile_directions(graph,p.with_suffix('.shp'))


def test_alternative_choice_can_match_offer_without_being_compliance():
    key=next(i for i in range(100) if keyed_uniform(810001,211,i,0)>.05 and keyed_uniform(810001,212,i,0)>.8)
    row=dict(recommended=2,chosen=2,demand_key=key,leg=0,outside_draw=keyed_uniform(810001,211,key,0),defer_probability=.05,decline_probability=0.,compliance_probability=.8,followed_offer=False,destination_matches_offer=True,response_status='alternative_choice')
    assert audit_driver_response(row,810001)=='alternative_choice'
    row['followed_offer']=True
    with pytest.raises(ValueError,match='branch'):audit_driver_response(row,810001)


def test_nonfinite_response_does_not_pass_comparisons():
    with pytest.raises(ValueError,match='Nonfinite'):audit_driver_response({'outside_draw':math.nan},810001)


def test_closed_oneway_normalization_cannot_reverse_source_segments(tmp_path):
    import shapefile
    from pyproj import Transformer
    path=tmp_path/'closed_road';writer=shapefile.Writer(str(path));writer.field('osm_id','C');writer.field('other_tags','C',size=254)
    anchor=[(109.18,12.23),(109.181,12.231)]
    ring=[(109.19,12.23),(109.191,12.23),(109.191,12.231),(109.19,12.231),(109.19,12.23)]
    for identity,points in [('anchor',anchor),('ring',ring)]:writer.line([points]);writer.record(identity,'"oneway"=>"yes"')
    writer.close();project=Transformer.from_crs(4326,32649,always_xy=True)
    xy=lambda p:[project.transform(*p)[0]-280000,-project.transform(*p)[1]+1380000]
    nodes=[];arcs=[]
    for identity,points in [('anchor',anchor),('ring',ring)]:
        vertices=[xy(p) for p in points]
        for a,b in zip(vertices,vertices[1:]):
            origin=len(nodes);nodes.extend([dict(id=origin,x=a[0],y=a[1]),dict(id=origin+1,x=b[0],y=b[1])])
            arcs.append(dict(id=len(arcs),osm_id=identity,tags='"oneway"=>"yes"',direction=1,points=[a,b],metres=math.dist(a,b),**{'from':origin,'to':origin+1}))
    graph=dict(nodes=nodes,arcs=arcs,station_nodes=[0]*11,road_direction_policy='osm_oneway')
    assert audit_shapefile_directions(graph,path.with_suffix('.shp'))['directed_source_segments']==5
    for arc in arcs[1:]:arc['points'].reverse();arc['from'],arc['to']=arc['to'],arc['from']
    audit_graph(graph)  # Geometry, lengths, endpoints and flag all remain consistent.
    with pytest.raises(ValueError,match='violates'):audit_shapefile_directions(graph,path.with_suffix('.shp'))


def test_raw_orientation_manifest_binds_every_original_way():
    import hashlib
    import json
    import shapefile
    from ranr.paths import ROOT
    data=json.loads((ROOT/'configs/gama/road_orientation.json').read_text())
    for name,expected in data['source_hashes'].items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected
    reader=shapefile.Reader(str(ROOT/'includes/line.shp'),encodingErrors='replace')
    assert len(data['ways'])==len(reader)
    for row in reader.iterShapeRecords():
        value=data['ways'][str(row.record[0])]
        assert value['direction']==tags_direction(row.record[1])
        assert value['tags']==row.record[1]
        if value['direction']:assert len(value['points'])==len(row.shape.points)


@pytest.mark.parametrize('tags,denied', [
    ('"access"=>"no"',True),
    ('"access"=>"no","motor_vehicle"=>"yes"',False),
    ('"motor_vehicle"=>"no","motorcar"=>"yes"',False),
    ('"access"=>"yes","motorcar"=>"no"',True),
    ('"motorcar"=>"destination"',False),
    ('"access"=>"private"',False),
    ('',False),
])
def test_explicit_motorcar_prohibition_precedence(tags,denied):
    from ranr.gama.collect_audit import motorcar_denied
    # False means not explicitly prohibited; it does NOT prove legal permission.
    assert motorcar_denied(tags)==denied
