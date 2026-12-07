"""Independent graph, recommendation and behavior oracles for Collect data.

No production routing, charging service or predictor is called here.
"""
from collections import defaultdict
import csv
import heapq
import json
import math
from pathlib import Path
import re

def finite_payload(value):
    if isinstance(value,float) and not math.isfinite(value):raise ValueError('Nonfinite collection data')
    if isinstance(value,dict):
        for child in value.values():finite_payload(child)
    if isinstance(value,list):
        for child in value:finite_payload(child)


def tags_direction(tags):
    tags=dict(re.findall(r'"([^"]+)"=>"([^"]*)"',tags))
    value=next((tags[k] for k in ('oneway:motorcar','oneway:motor_vehicle','oneway:vehicle','oneway') if k in tags),None)
    if value in ('yes','1','true'):return 1
    if value == '-1':return -1
    if value in ('no','0','false'):return 0
    if value is not None:raise ValueError('Unsupported direction tag: '+value)
    return 1 if tags.get('junction')=='roundabout' else 0


def motorcar_denied(raw_tags):
    values=dict(re.findall(r'"([^"]+)"=>"([^"]*)"',raw_tags))
    permission=next((values[k] for k in ('motorcar','motor_vehicle','vehicle','access') if k in values),None)
    return permission=='no'


def shortest_paths(adjacency,start):
    distance={start:0.};queue=[(0.,start)]
    while queue:
        cost,node=heapq.heappop(queue)
        if cost!=distance[node]:continue
        for target,weight in adjacency.get(node,()):
            if not math.isfinite(weight) or weight<0:raise ValueError('Invalid road cost')
            candidate=cost+weight
            if candidate<distance.get(target,math.inf):
                distance[target]=candidate;heapq.heappush(queue,(candidate,target))
    return distance


def shortest_offer(distances,feasible_travel):
    finite_payload([distances,feasible_travel])
    if len(distances)!=len(feasible_travel):raise ValueError('Station vectors differ')
    candidates=[(d,i) for i,(d,t) in enumerate(zip(distances,feasible_travel)) if d>=0 and t>=0]
    return min(candidates)[1] if candidates else -1


def keyed_uniform(seed,domain,entity,draw):
    # Independent integer modular arithmetic. The GAML implementation splits the
    # square into bounded double-exact terms instead of squaring a large integer.
    modulus=2147483647;value=1+abs(seed)%(modulus-1)
    for part in (domain,entity,draw):
        value=(value*48271+part+1)%modulus;value=(value*16807+1)%modulus
    for _ in range(3):value=((value*value)%modulus*16807+1)%modulus
    return max(1e-12,min(1-1e-12,value/modulus))


def audit_driver_response(row,seed):
    finite_payload(row)
    offered,chosen=row['recommended'],row['chosen'];key,leg=row['demand_key'],row['leg']
    outside=keyed_uniform(seed,211,key,leg)
    if abs(outside-row['outside_draw'])>5.1e-9:raise ValueError('Driver outside RNG mismatch')
    defer,decline=row['defer_probability'],row['decline_probability'];probability=row['compliance_probability']
    if not 0<=probability<=1 or not 0<=defer<=defer+decline<=1:raise ValueError('Invalid behavior probabilities')
    follows=outside>=defer+decline and offered>=0 and keyed_uniform(seed,212,key,leg)<probability
    status='voluntary_deferred' if outside<defer else ('declined' if outside<defer+decline else ('no_feasible_station' if chosen<0 else ('followed_offer' if follows else 'alternative_choice')))
    if row['followed_offer'] is not follows or row['response_status']!=status:raise ValueError('Driver branch status mismatch')
    if row['destination_matches_offer'] != (offered>=0 and chosen==offered):raise ValueError('Offer match label mismatch')
    if (follows and chosen!=offered) or (outside<defer+decline and chosen!=-1):raise ValueError('Driver choice violates recorded response')
    return status


def audit_graph(graph):
    finite_payload(graph)
    nodes={r['id']:r for r in graph['nodes']}
    if len(nodes)!=len(graph['nodes']) or len(graph['station_nodes'])!=11:raise ValueError('Road/station identity mismatch')
    adjacency=defaultdict(list);maximum_error=0.
    for arc in graph['arcs']:
        if arc['from'] not in nodes or arc['to'] not in nodes:raise ValueError('Arc endpoint missing')
        pts=arc['points'];length=sum(math.hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(pts,pts[1:]))
        error=abs(length-arc['metres']);maximum_error=max(maximum_error,error)
        # Bound serialization of projected coordinates at 8 decimal places.
        if len(pts)<2 or not math.isfinite(length) or length<=0 or error>max(1e-7,3e-8*len(pts)):raise ValueError('Native polyline length differs from independent geometry')
        for point,identity in ((pts[0],arc['from']),(pts[-1],arc['to'])):
            if math.hypot(point[0]-nodes[identity]['x'],point[1]-nodes[identity]['y'])>1e-7:raise ValueError('Road does not meet graph vertex')
        if not str(graph.get('routing_model','')).startswith('motorcar-road-profile-v') and graph['road_direction_policy']=='osm_oneway' and motorcar_denied(arc['tags']):raise ValueError('Explicitly forbidden car arc in native graph')
        if not str(graph.get('routing_model','')).startswith('motorcar-road-profile-v') and graph['road_direction_policy']=='osm_oneway' and arc['direction']!=tags_direction(arc['tags']):raise ValueError('Native direction differs from tags')
        adjacency[arc['from']].append((arc['to'],arc['metres']))
    return adjacency,dict(nodes=len(nodes),arcs=len(graph['arcs']),maximum_length_error_metres=maximum_error)


def audit_shapefile_directions(graph,shapefile_path):
    """Check actual arc orientation against original OSM polylines, not its flag."""
    import shapefile
    from pyproj import Transformer
    reader=shapefile.Reader(str(shapefile_path),encodingErrors='replace')
    records=defaultdict(list)
    zone=int((reader.bbox[0]+reader.bbox[2]+360)/12)+1
    epsg=32600+zone if reader.bbox[1]>=0 else 32700+zone
    transform=Transformer.from_crs(4326,epsg,always_xy=True)
    for item in reader.iterShapeRecords():
        identifier=str(item.record[0]);points=[transform.transform(*p[:2]) for p in item.shape.points]
        if not str(graph.get('routing_model','')).startswith('motorcar-road-profile-v') and graph['road_direction_policy']=='osm_oneway' and motorcar_denied(item.record[1]):continue
        records[identifier].append((points,tags_direction(item.record[1])))
    offset=None
    for arc in graph['arcs']:
        for points,direction in records[arc['osm_id']]:
            if len(points)!=2 or len(arc['points'])!=2 or direction==0:continue
            expected=points if direction==1 else points[::-1]
            if abs(expected[1][0]-expected[0][0])<1 or abs(expected[1][1]-expected[0][1])<1:continue
            for sign_y in (-1,1):
                ox=arc['points'][0][0]-expected[0][0];oy=arc['points'][0][1]-sign_y*expected[0][1]
                if math.hypot(expected[1][0]+ox-arc['points'][1][0],sign_y*expected[1][1]+oy-arc['points'][1][1])<1e-3:
                    offset=(ox,oy,sign_y);break
            if offset:break
        if offset:break
    if offset is None:raise ValueError('Cannot independently establish projected coordinate mapping')
    ox,oy,sign_y=offset;checked=0;coverage=set();required=set()
    for identifier,values in records.items():
        if len(values)!=1:raise ValueError('Ambiguous duplicate OSM identity')
        points,direction=values[0]
        for i in range(len(points)-1):
            if direction>=0:required.add((identifier,i,i+1))
            if direction<=0:required.add((identifier,i+1,i))
    for arc in graph['arcs']:
        actual=arc['points'];matched=False
        for points,direction in records.get(arc['osm_id'],[]):
            expected=[(x+ox,sign_y*y+oy) for x,y in points]
            options=[expected] if direction==1 else ([expected[::-1]] if direction==-1 else [expected,expected[::-1]])
            for option in options:
                for start in range(len(option)-len(actual)+1):
                    if all(math.hypot(a[0]-b[0],a[1]-b[1])<1e-3 for a,b in zip(actual,option[start:start+len(actual)])):
                        forward=option==expected
                        for k in range(len(actual)-1):
                            a=start+k if forward else len(points)-1-start-k
                            b=a+1 if forward else a-1
                            coverage.add((arc['osm_id'],a,b))
                        matched=True;break
                if matched:break
            if matched:break
        if not matched:raise ValueError('Native arc violates original geometry/direction: '+str(arc['id']))
        checked+=1
    if coverage!=required:raise ValueError('Native graph omits or invents directed source segments')
    return dict(arcs_checked=checked,directed_source_segments=len(required),projected_EPSG=epsg,offset_x=ox,offset_y=oy,native_y_sign=sign_y,geometry_tolerance_metres=1e-3)


def audit_collect_folder(folder,source,*,full=False):
    folder=Path(folder);source=Path(source);graph=json.loads((folder/'road_graph.json').read_text())
    adjacency,geometry=audit_graph(graph)
    motorcar=str(graph.get('routing_model','')).startswith('motorcar-road-profile-v')
    if motorcar:
        from .motorcar_audit import audit_compiled_geometry,station_distances
        directions=audit_compiled_geometry(graph,source)
    else:directions=audit_shapefile_directions(graph,source/'includes/line.shp')
    config=json.loads((folder/'configuration.json').read_text());cache={};contexts=0;max_distance_error=0.
    planner=None
    if graph.get('routing_model')=='motorcar-road-profile-v2-way-state':
        from .persistent_turns import PersistentTurns
        planner=PersistentTurns(graph)
    with (folder/'calibration_contexts.csv').open() as stream:
        for row in csv.DictReader(stream):
            c=json.loads(row['context']);finite_payload(c);origin=c['origin']
            if graph.get('routing_model')=='motorcar-road-profile-v2-way-state':
                from .persistent_turns import validate_recorded_context
                validate_recorded_context(c)
            if len(c['distances'])!=11 or len(c['travel'])!=11:raise ValueError('Context station vector shape')
            prefix=tuple(c['route_turn_prefix']) if motorcar else ()
            pending=tuple(c.get('route_via_relations',()))
            if graph.get('routing_model')=='motorcar-road-profile-v2-way-state' and 'route_via_relations' not in c:raise ValueError('Missing persistent via telemetry')
            key=(origin,prefix,pending)
            if key not in cache:
                # Retain 11 station distances, not a whole-city distance tree.
                if motorcar:cache[key]=station_distances(graph,origin,prefix,pending,planner)
                else:
                    tree=shortest_paths(adjacency,origin)
                    cache[key]=[tree.get(n,math.inf)for n in graph['station_nodes']]
            for sid,node in enumerate(graph['station_nodes']):
                distance=cache[key][sid]
                actual=c['distances'][sid]
                if math.isinf(distance):
                    if actual!=-1:raise ValueError('Unreachable station reported reachable')
                else:
                    error=abs(distance+c['connector_distance_m']-actual);max_distance_error=max(max_distance_error,error)
                    if error>1e-5:raise ValueError('GAMA route differs from independent Dijkstra')
            if c['participating'] and c['recommended']!=shortest_offer(c['distances'],c['travel']):raise ValueError('Offer is not shortest feasible road distance')
            contexts+=1
    responses=defaultdict(int);seen=set()
    with (folder/'driver_responses.csv').open() as stream:
        for row in csv.DictReader(stream):
            value=json.loads(row['response']);identity=(value['request_id'],value['leg'])
            if identity in seen:raise ValueError('Duplicate driver response')
            seen.add(identity);responses[audit_driver_response(value,int(config['seed']))]+=1
    if full and (contexts==0 or not seen):raise ValueError('Full collection lacks context/behavior records')
    return dict(geometry=geometry,directions=directions,contexts=contexts,driver_responses=dict(responses),
                distinct_origins=len(cache),maximum_Dijkstra_distance_error_metres=max_distance_error,
                scope='Independent projected-geometry/direction/Dijkstra/behavior checks. Native physical and full duration validators remain separate.')
