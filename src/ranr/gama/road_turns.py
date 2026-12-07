"""Compile OSM node/via-way restrictions into edge-prefix routing rules.

Prefixes are directed graph arc identities, not an unsigned node-only route.
Only restrictions apply at every prefix, including intermediate via-way exits.
"""
from collections import defaultdict


def compile_turns(arcs, relations, original_ways, barriers=()):
    incoming, outgoing, by_way = defaultdict(list), defaultdict(list), defaultdict(list)
    for arc in arcs:
        incoming[arc['target']].append(arc)
        outgoing[arc['source']].append(arc)
        by_way[arc['way']].append(arc)
    rules, audit = [], []
    def add(prefix, next_ids, only, identity):
        ids=sorted(set(next_ids))
        if only or ids:rules.append(dict(prefix=prefix, next=ids, only=only, source=identity))
    for relation in relations:
        t=relation['tags'];identity=str(relation['id']);members=relation['members']
        except_modes=t.get('except','').replace(' ','').split(';')
        restriction=next((t[k] for k in ('restriction:motorcar','restriction:motor_vehicle','restriction:vehicle','restriction') if k in t),None)
        if 'motorcar' in except_modes or 'motor_vehicle' in except_modes or 'vehicle' in except_modes:
            audit.append(dict(relation=identity,status='NOT_APPLICABLE_EXPLICIT_CAR_EXCEPTION'));continue
        if any('conditional' in k for k in t):raise ValueError('Conditional turn restriction requires a registered temporal profile: '+identity)
        if not restriction or not restriction.startswith(('no_','only_')):raise ValueError('Unsupported restriction '+identity)
        only=restriction.startswith('only_');fr=[str(m['ref'])for m in members if m['role']=='from'];to=[str(m['ref'])for m in members if m['role']=='to'];via=[m for m in members if m['role']=='via']
        before=len(rules)
        if not via:
            # OSM relation18255797 omits roles and via. It still explicitly maps
            # a no-U-turn on its only member. Conservative inference: prohibit
            # reversing on every subdivision of that way, never ignore it.
            assert restriction=='no_u_turn' and len(members)==1,(identity,members)
            k=str(members[0]['ref'])
            for a in by_way[k]:
                add([a['id']],[z['id'] for z in outgoing[a['target']] if z['way']==k and z['target']==a['source']],False,identity)
            audit.append(dict(relation=identity,status='INFERRED_MALFORMED_NO_U_TURN',rules=len(rules)-before));continue
        if len(via)==1 and via[0]['type']=='node':
            v=str(via[0]['ref'])
            for a in incoming[v]:
                if a['way'] not in fr:continue
                targets=[z['id'] for z in outgoing[v] if z['way'] in to and (restriction!='no_u_turn' or fr!=to or z['target']==a['source'])]
                add([a['id']],targets,only,identity)
        else:
            assert all(m['type']=='way' for m in via),identity
            via_ids=[str(m['ref']) for m in via]
            # Current snapshot has one via way per relation. Fail on a future
            # multi-way schema until independently verified, never flatten it.
            assert len(via_ids)==1,identity
            k=via_ids[0]
            original=original_ways.get(k)
            if original is None:raise ValueError('Missing referenced via way '+k)
            via_nodes=set(map(str,original['nodes']))
            for start in [a for way in fr for a in by_way[way] if a['target'] in via_nodes]:
                completions=[];prefixes=defaultdict(set)
                def walk(node, path, visited):
                    exits=[z for z in outgoing[node] if z['way'] in to]
                    # A nonempty via traversal is required; entering and exiting
                    # at the same node is not this via-way maneuver.
                    if path:
                        if only:
                            prefixes[tuple([start['id']]+path)].update(z['id'] for z in exits)
                        completions.extend([start['id']]+path+[z['id']] for z in exits)
                    candidates=[] if only and path and exits else [z for z in outgoing[node] if z['way']==k and z['target'] not in visited]
                    for z in candidates:
                        if only:prefixes[tuple([start['id']]+path)].add(z['id'])
                        walk(z['target'],path+[z['id']],visited|{z['target']})
                walk(start['target'],[],{start['target']})
                if only:
                    # Empty continuations deliberately forbid traversing an
                    # unresolved/denied mandatory connection.
                    if not prefixes:prefixes[(start['id'],)]=set()
                    for prefix, ids in prefixes.items():add(list(prefix),ids,True,identity)
                else:
                    for pattern in completions:add(pattern[:-1],[pattern[-1]],False,identity)
        audit.append(dict(relation=identity,status='COMPILED' if len(rules)>before else 'INACTIVE_NO_ADMITTED_MANEUVER',rules=len(rules)-before))
    for b in barriers:
        if b['passable']:continue
        v=str(b['id'])
        for a in incoming[v]:add([a['id']],[z['id']for z in outgoing[v]],False,'barrier:'+v)
    assert all(r['prefix'] for r in rules)
    return rules,audit
