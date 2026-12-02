import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import time
H=Path(__file__).resolve().parent;P=json.loads((H/'BENCHMARK_PLAN.json').read_text());sys.path.insert(0,P['source']['path']+'/src')
from ranr.gama.headless import RunConfig,run
from ranr.gama.collect_audit import audit_collect_folder,shortest_paths
from ranr.paths import digest,write_json
from run_collection_v2 import bound,robot_event_audit
from audit_feasibility import audit as audit_feasibility


def main(mode):
    bound();config=RunConfig(**{**P['config'],'charging_system_mode':mode,'seed':810001,'warmup_minutes':0,'measure_minutes':1,'deadline_minutes':360})
    out=H/'physical_v1'/mode;out.mkdir(parents=True,exist_ok=False);metrics=run(config,[0.]*20,out/'native')
    assert json.loads((out/'native/completion.json').read_text())['finished_min']==361
    assert json.loads((out/'native/physical_validation.json').read_text())['passed'] and json.loads((out/'native/fitness_validation.json').read_text())['passed']
    assert metrics['scenario_generations']==0
    audit=audit_collect_folder(out/'native',Path(P['source']['path']),full=True);extended=audit_feasibility(out/'native',Path(P['source']['path']));events=robot_event_audit(out/'native',mode)
    graph=json.loads((out/'native/road_graph.json').read_text());adj={}
    for arc in graph['arcs']:adj.setdefault(arc['from'],[]).append((arc['to'],arc['metres']))
    routes=json.loads((out/'native/station_reachability.json').read_text());assert len(routes)==121;distances={i:shortest_paths(adj,node) for i,node in enumerate(graph['station_nodes'])}
    unreachable=0
    for route in routes:
        expected=distances[route['from_sid']].get(graph['station_nodes'][route['to_sid']],-1.)
        assert abs(expected-route['metres'])<1e-5 and route['reachable']==(expected>=0);unreachable+=expected<0
    bound();write_json(out/'RECEIPT.json',dict(status='DIRECTED_PHYSICAL_DRAIN_VERIFIED',passed=True,at=time.time(),source=P['source'],config=asdict(config),charging_system_mode=mode,
        physical_minutes=361,independent_audit=audit,feasibility_audit=extended,robot_event_audit=events,unreachable_station_pairs=unreachable,
        MODEL=False,full_collection_complete=False,calibration_acceptance=False,official_training=False,
        artifact_hashes={str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file()}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--mode',required=True);main(p.parse_args().mode)
