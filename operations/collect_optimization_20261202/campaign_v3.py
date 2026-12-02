"""Matched native benchmark stages. Receipts are observations, not acceptance gates."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time

H=Path(__file__).resolve().parent
P=json.loads((H/'BENCHMARK_PLAN.json').read_text())
PYTHON='/home/tinnt/Gama_Workspace/Nha Trang CSs planning/.venv/bin/python'
EXOGENOUS=['initial_fleet.json','activity_plan.json','traffic_plan.json','vehicle_traits.json']
SEMANTIC=EXOGENOUS+['calibration_contexts.csv','calibration_snapshots.csv','calibration_fractions.csv','driver_responses.csv','robot_events.csv']


def write(path,value):
    temporary=path.with_suffix(path.suffix+'.tmp');temporary.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n');temporary.replace(path)


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def descendants(pid):
    result=set();todo=[pid]
    while todo:
        parent=todo.pop()
        try:children=[int(x) for x in Path(f'/proc/{parent}/task/{parent}/children').read_text().split()]
        except (OSError,ValueError):continue
        for child in children:
            if child not in result:result.add(child);todo.append(child)
    return result


def monitor(pid,states):
    for child in descendants(pid):
        path=Path('/proc')/str(child)
        try:
            command=(path/'cmdline').read_bytes().replace(b'\0',b' ').decode()
            if not command.startswith('/opt/gama-platform/jdk/bin/java '):continue
            stat=(path/'stat').read_text().rsplit(')',1)[1].split();identity=str(child)+':'+stat[19]
            status={r.split(':')[0]:r.split(':',1)[1].strip() for r in (path/'status').read_text().splitlines()}
            io={k:int(v) for k,v in (r.split(':') for r in (path/'io').read_text().splitlines())}
            state=states.setdefault(identity,dict(pid=child,start_ticks=stat[19],command=command,samples=[],GC=[]))
            state['samples'].append(dict(at=time.time(),CPU_ticks=int(stat[11])+int(stat[12]),RSS_kib=int(status['VmRSS'].split()[0]),swap_kib=int(status['VmSwap'].split()[0]),io=io))
            if not state['GC'] or time.time()-state['GC'][-1]['at']>=30:
                query=subprocess.run(['/opt/gama-platform/jdk/bin/jstat','-gc',str(child)],text=True,capture_output=True,timeout=10)
                state['GC'].append(dict(at=time.time(),exit_code=query.returncode,stdout=query.stdout,stderr=query.stderr))
        except (OSError,ValueError,subprocess.TimeoutExpired):continue


def execute(spec):
    variant=P['variants'][spec['variant']];out=Path(spec['output']);out.parent.mkdir(parents=True,exist_ok=True)
    env={**os.environ,'RANR_JAVA_GC':variant['gc'],'RANR_JAVA_HEAP_MIB':str(variant['heap_mib']),
         'RANR_WORKSPACE':P['source']['path'],'PYTHONPATH':P['source']['path']+'/src','PYTHONDONTWRITEBYTECODE':'1','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
    cpus=[28,29][:variant['cpus']]
    command=['taskset','-c',','.join(map(str,cpus)),PYTHON,'-B',str(H/'run_benchmark_v2.py'),'--output',str(out),'--mode',spec['mode'],'--variant',spec['variant'],'--seed',str(spec['seed']),'--minutes',str(spec['minutes']),'--initial-hour',str(spec['initial_hour'])]
    states={};log=out.with_suffix('.driver.log')
    with log.open('w') as stream:
        process=subprocess.Popen(command,env=env,stdout=stream,stderr=subprocess.STDOUT)
        while process.poll() is None:
            monitor(process.pid,states);time.sleep(2)
    write(out.with_suffix('.observed_resources.json'),dict(command=command,exit_code=process.returncode,JVMs=states))
    receipt=out/'RECEIPT.json'
    if not receipt.exists():return dict(**spec,valid=False,reason='No native benchmark receipt',exit_code=process.returncode)
    value=json.loads(receipt.read_text())
    return dict(**spec,valid=process.returncode==0 and value.get('passed') is True,reason=value.get('failure_reason'),receipt_sha256=sha(receipt),
                native_simulation_wall_seconds=value.get('native_simulation_wall_seconds'),max_RSS_kib=value.get('max_RSS_kib'))


def parity(reference,candidate):
    a,b=Path(reference),Path(candidate);mismatch=[]
    for name in SEMANTIC+[f'checkpoint_{m}.json' for m in P['checkpoints'] if (a/f'checkpoint_{m}.json').exists()]:
        x,y=a/name,b/name
        if x.exists()!=y.exists() or (x.exists() and sha(x)!=sha(y)):mismatch.append(name)
    return mismatch


def screen():
    plan=json.loads((H/'SCREEN_PLAN_V3.json').read_text());out=H/'screen_v3';out.mkdir(exist_ok=False);results=[]
    for i,spec in enumerate(plan['runs']):
        write(out/'PROGRESS.json',dict(state='RUNNING',index=i,total=len(plan['runs']),current=spec,completed=results,updated_at=time.time()))
        results.append(execute(spec));write(out/'RESULTS.json',results)
    baseline={(r['mode'],r['seed'],r['initial_hour']):r for r in results if r['variant']=='baseline_serial_4g'}
    for r in results:
        base=baseline[(r['mode'],r['seed'],r['initial_hour'])]
        r['parity_mismatches']=parity(base['output'],r['output']) if base['valid'] and r['valid'] else ['missing valid paired native run']
        r['valid']=r['valid'] and not r['parity_mismatches']
    report=dict(status='BENCHMARK_SCREEN_ANALYZED',results=results,selection_rule=P['selection_rule'],source=P['source'],
                stage_complete=True,all_profiles_valid=all(r['valid'] for r in results),MODEL=False,full_collection_complete=False,calibration_acceptance=False,official_training=False)
    report['artifact_hashes']={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file() and p!=out/'RECEIPT.json' and p.name!='PROGRESS.json'}
    write(out/'RECEIPT.json',report);write(out/'PROGRESS.json',dict(state='SEALED',completed=len(results),updated_at=time.time()))
    print(json.dumps(dict(status=report['status'],runs=len(results),valid=sum(r['valid'] for r in results))))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['screen']);args=parser.parse_args();screen()
