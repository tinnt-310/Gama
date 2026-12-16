"""Independent consumer: geometry/source identity and history-sensitive Dijkstra.

This never calls the Java planner, production graph compiler or predictor.
"""
from collections import defaultdict
import heapq
import math
import json
import hashlib
from pathlib import Path


def station_distances(graph, origin, history=(), pending=(), model=None):
    if graph.get("routing_model")=="motorcar-road-profile-v2-way-state":
        return persistent_station_distances(graph,origin,history,pending,model)
    rules=defaultdict(list);prefixes=set();out=defaultdict(list)
    for r in graph['turn_rules']:
        prefix=tuple(r['prefix']);rules[prefix].append(r)
        prefixes.update(prefix[:i]for i in range(1,len(prefix)+1))
    history=tuple(history)
    if history and history not in prefixes:raise ValueError('Unrecognized recorded turn history')
    for a in graph['arcs']:out[a['from']].append(a)
    def transition(h,edge):
        for i in range(len(h)):
            for r in rules.get(h[i:],()):
                if r['only']!=(edge in r['next']):return None
        suffix=h+(edge,)
        return next((suffix[i:]for i in range(len(suffix))if suffix[i:] in prefixes),())
    root=(origin,history);distance={root:0.};queue=[(0.,origin,history)];result={};targets=set(graph['station_nodes'])
    while queue:
        cost,node,h=heapq.heappop(queue)
        if cost!=distance[node,h]:continue
        if node in targets:result.setdefault(node,cost)
        if len(result)==len(targets):break
        for a in out[node]:
            after=transition(h,a['routing_arc_id'])
            if after is None:continue
            key=(a['to'],after);candidate=cost+a['metres']
            if candidate<distance.get(key,math.inf):distance[key]=candidate;heapq.heappush(queue,(candidate,a['to'],after))
    return [result.get(n,math.inf)for n in graph['station_nodes']]


def audit_compiled_geometry(graph, source):
    """Validate current native arcs against portable directed GIS inputs.

Independent raw-OSM chain coverage remains a separate pre-Collect gate. A match
    to a generated SHP is scoped engineering evidence, not its own GIS oracle.
    """
    import shapefile
    from pyproj import Transformer
    source=Path(source);policy_path=source/'configs/gama/motorcar_network.json';policy=json.loads(policy_path.read_text())
    if graph.get('metadata_snapshot_sha256')!=policy['raw_sha256']:raise ValueError('OSM snapshot binding mismatch')
    if graph.get('routing_model')!=policy['schema']:raise ValueError('Routing model binding mismatch')
    if graph['turn_rules']!=policy['turn_rules']:raise ValueError('Turn-rule telemetry binding mismatch')
    if policy['schema'].endswith('v2-way-state') and graph.get('via_rules')!=policy['via_rules']:raise ValueError('Via-rule telemetry binding mismatch')
    transform=Transformer.from_crs(4326,32649,always_xy=True)
    records={int(r.record[1]):(str(r.record[0]),[transform.transform(*p[:2])for p in r.shape.points])for r in shapefile.Reader(str(source/'includes/roads_motorcar_20261205.shp')).iterShapeRecords()}
    seen=set();offset=None;maximum=0.
    for arc in graph['arcs']:
        i=arc['routing_arc_id']
        if i in seen or i not in records:raise ValueError('Duplicate/foreign motorcar arc')
        seen.add(i);way,points=records[i]
        if policy['schema'].endswith('v2-way-state'):
            expected=policy['arcs'][i]
            if arc.get('osm_from')!=expected['source'] or arc.get('osm_to')!=expected['target']:raise ValueError('OSM turn endpoint binding mismatch')
        if arc['osm_id']!=way or len(points)!=len(arc['points']):raise ValueError('Road geometry identity mismatch')
        if offset is None:offset=(arc['points'][0][0]-points[0][0],arc['points'][0][1]+points[0][1])
        for (x,y),(px,py) in zip(arc['points'],points):
            error=math.hypot(x-px-offset[0],y+py-offset[1]);maximum=max(maximum,error)
            if error>1e-3:raise ValueError('Native motorcar arc differs from directed GIS input')
    if seen!=set(records):raise ValueError('Native graph omits directed GIS inputs')
    return dict(scope='Native versus generated directed GIS input; independent raw OSM coverage is separate',arcs_checked=len(seen),maximum_geometry_error_m=maximum,policy_sha256=hashlib.sha256(policy_path.read_bytes()).hexdigest())


def persistent_station_distances(graph,origin,history=(),pending=(),model=None):
    from .persistent_turns import PersistentTurns
    model=model or PersistentTurns(graph);history=tuple(history);pending=tuple(sorted(pending))
    model.validate_history(history,pending)
    outgoing=defaultdict(list)
    for a in graph['arcs']:outgoing[a['from']].append(a)
    root=(origin,history,pending);distance={root:0.};queue=[(0.,*root)];result={};targets=set(graph['station_nodes'])
    while queue:
        cost,node,h,v=heapq.heappop(queue)
        if cost!=distance[node,h,v]:continue
        if node in targets:result.setdefault(node,cost)
        if len(result)==len(targets):break
        for a in outgoing[node]:
            after=model.advance(h,v,a['routing_arc_id'])
            if after is None:continue
            key=(a['to'],*after);candidate=cost+a['metres']
            if candidate<distance.get(key,math.inf):distance[key]=candidate;heapq.heappush(queue,(candidate,*key))
    return [result.get(n,math.inf) for n in graph['station_nodes']]
