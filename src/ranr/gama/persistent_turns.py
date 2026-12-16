"""Consumer oracle with explicit active relations, independent of Java state IDs."""
from collections import defaultdict

class PersistentTurns:
    def __init__(self, graph):
        self.arcs={a['routing_arc_id']:a for a in graph['arcs']}
        self.rules=defaultdict(list)
        for rule in graph['turn_rules']:
            if len(rule['prefix'])!=1:raise ValueError('Persistent profile rejects edge-prefix via rules')
            self.rules[rule['prefix'][0]].append(rule)
        self.vias={str(v['id']):v for v in graph['via_rules']}
        self.entries=defaultdict(list)
        for aid,a in self.arcs.items():
            for ident,v in self.vias.items():
                if a['osm_id'] in v['from_ways'] and a['osm_to'] in v['entry_nodes']:
                    self.entries[aid].append(ident)
        self.relevant=set(self.rules)|set(self.entries)

    def validate_history(self,history,pending):
        if len(history)>1 or history and history[0] not in self.relevant:raise ValueError('Unrecognized recorded turn history')
        if len(set(pending))!=len(pending) or any(v not in self.vias for v in pending):raise ValueError('Unrecognized via relation history')
        if len({self.vias[v]['via_way'] for v in pending})>1:raise ValueError('Inconsistent via relation history')

    def advance(self,history,pending,aid):
        a=self.arcs[aid];incoming=history[0] if history else None
        for r in self.rules.get(incoming,()):
            if r['only']!=(aid in r['next']):return None
        retained=set()
        for ident in pending:
            v=self.vias[ident]
            if a['osm_id']==v['via_way']:retained.add(ident)
            elif v['only']!=(a['osm_id'] in v['to_ways']):return None
        for ident in self.entries.get(incoming,()):
            v=self.vias[ident]
            if v['only'] and a['osm_id']!=v['via_way']:return None
            if a['osm_id']==v['via_way']:retained.add(ident)
        return ((aid,) if aid in self.relevant else (),tuple(sorted(retained)))


def validate_recorded_context(context):
    import math
    if context.get('routing_context_schema')!='persistent-turn-context-v1':raise ValueError('Missing routing context schema')
    h=context.get('route_turn_prefix');v=context.get('route_via_relations')
    if not isinstance(h,list) or any(type(x)is not int or x<0 for x in h):raise ValueError('Invalid turn-prefix telemetry')
    if not isinstance(v,list) or any(not isinstance(x,str) for x in v) or len(set(v))!=len(v):raise ValueError('Invalid via-relation telemetry')
    speed=context.get('origin_speed_mps')
    if type(speed)not in(int,float) or not math.isfinite(speed) or speed<0:raise ValueError('Invalid scalar origin speed telemetry')
    if type(context.get('origin_path_active'))is not bool:raise ValueError('Invalid scalar path-active telemetry')
