"""Paired serial/concurrent study, strict drain, then registered data collection."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
import time
from campaign_v3 import H,P,PYTHON,monitor,parity,sha,write
sys.path.insert(0,str(Path(P['source']['path'])/'src'))
from ranr.gama.headless import RunConfig,parameter_record

MODES=['fixed_station','mobile_robot']
CORES={'fixed_station':[28,29],'mobile_robot':[30,31]}


def run_placed(spec):
    variant=P['variants'][spec['variant']];out=Path(spec['output']);out.parent.mkdir(parents=True,exist_ok=True)
    env={**os.environ,'RANR_JAVA_GC':variant['gc'],'RANR_JAVA_HEAP_MIB':str(variant['heap_mib']),'RANR_WORKSPACE':P['source']['path'],
         'PYTHONPATH':P['source']['path']+'/src','PYTHONDONTWRITEBYTECODE':'1','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
    command=['taskset','-c',','.join(map(str,CORES[spec['mode']][:variant['cpus']])),PYTHON,'-B',str(H/'run_benchmark_v2.py'),'--output',str(out),
             '--mode',spec['mode'],'--variant',spec['variant'],'--seed',str(spec['seed']),'--minutes','720','--initial-hour','5.5']
    states={}
    with out.with_suffix('.driver.log').open('w') as stream:
        process=subprocess.Popen(command,env=env,stdout=stream,stderr=subprocess.STDOUT)
        while process.poll() is None:monitor(process.pid,states);time.sleep(2)
    write(out.with_suffix('.observed_resources.json'),dict(command=command,exit_code=process.returncode,JVMs=states))
    receipt=out/'RECEIPT.json';assert process.returncode==0 and receipt.is_file()
    result=json.loads(receipt.read_text());assert result.get('passed') is True
    return dict(**spec,receipt_sha256=sha(receipt),wall_seconds=result['native_simulation_wall_seconds'])


def select_profiles(screen,long):
    selected={};comparison={}
    for mode in MODES:
        scores={}
        for variant in long['eligible'][mode]:
            ratios=[]
            for dataset in [screen['results'],long['results']]:
                rows=[r for r in dataset if r['mode']==mode and r['variant']==variant]
                for row in rows:
                    assert row['valid']
                    baseline=next(r for r in dataset if r['mode']==mode and r['variant']=='baseline_serial_4g' and r['seed']==row['seed'] and r['initial_hour']==row['initial_hour'])
                    assert baseline['valid'];ratios.append(row['native_simulation_wall_seconds']/baseline['native_simulation_wall_seconds'])
            assert len(ratios)==4
            scores[variant]=dict(paired_ratios=ratios,geometric_mean_ratio=math.exp(statistics.mean(math.log(x) for x in ratios)),worst_observed_ratio=max(ratios))
        candidates=[v for v in scores if v!='baseline_serial_4g' and scores[v]['worst_observed_ratio']<1.]
        selected[mode]=min(candidates,key=lambda v:(scores[v]['geometric_mean_ratio'],scores[v]['worst_observed_ratio'],v)) if candidates else 'baseline_serial_4g'
        comparison[mode]=scores
    return selected,comparison


def main():
    screen=json.loads((H/'screen_v3/RECEIPT.json').read_text());long=json.loads((H/'long_v3/RECEIPT.json').read_text());assert screen['stage_complete'] and long['stage_complete']
    selected,comparison=select_profiles(screen,long);out=H/'paired_v3';out.mkdir(exist_ok=False)
    write(out/'REGISTRATION.json',dict(source=P['source'],selected=selected,comparison=comparison,
        rule='A candidate must beat its paired baseline in all four screen/long observations. Choose lowest geometric mean ratio; otherwise baseline. No confidence interval or global optimum claimed.',
        execution_rule='Two720minute serial pairs and two concurrent pairs with disjoint mode-specific CPUs, randomized within repetition. Select concurrent only if its worst observed makespan is below the best serial makespan; otherwise serial.'))
    groups=[]
    for repetition,seed in enumerate([810004,810005]):
        order=['serial','concurrent'];random.Random(20261204+repetition).shuffle(order)
        for style in order:
            specs=[dict(mode=m,variant=selected[m],seed=seed,minutes=720,initial_hour=5.5,output=str(out/f'r{repetition}_{style}_{m}')) for m in MODES]
            write(out/'PROGRESS.json',dict(state='RUNNING',phase='paired',current=specs,completed=groups,updated_at=time.time()));start=time.monotonic()
            if style=='serial':results=[run_placed(s) for s in specs]
            else:
                with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(run_placed,specs))
            groups.append(dict(repetition=repetition,seed=seed,style=style,makespan_seconds=time.monotonic()-start,runs=results));write(out/'RESULTS.json',groups)
    for repetition in range(2):
        pair=[r for r in groups if r['repetition']==repetition]
        for mode in MODES:
            paths=[next(r['output'] for r in g['runs'] if r['mode']==mode) for g in pair]
            mismatch=parity(*paths)
            if mismatch:raise ValueError('Serial/concurrent output parity failed: '+mode+':'+str(mismatch))
    serial=[r['makespan_seconds'] for r in groups if r['style']=='serial'];parallel=[r['makespan_seconds'] for r in groups if r['style']=='concurrent']
    execution='concurrent' if max(parallel)<min(serial) else 'serial'
    write(out/'RECEIPT.json',dict(status='PAIRED_EXECUTION_VERIFIED',passed=True,source=P['source'],selected=selected,groups=groups,execution=execution,
                                 MODEL=False,calibration_acceptance=False,official_training=False))
    # Strict full-population accounting runs precede every full-day data launch.
    for mode in MODES:
        variant=P['variants'][selected[mode]];env={**os.environ,'RANR_JAVA_GC':variant['gc'],'RANR_JAVA_HEAP_MIB':str(variant['heap_mib'])}
        write(out/'PROGRESS.json',dict(state='RUNNING',phase='drain',mode=mode,updated_at=time.time()))
        with (out/(mode+'_drain.log')).open('w') as log:
            subprocess.run(['taskset','-c',','.join(map(str,CORES[mode][:variant['cpus']])),PYTHON,'-B',str(H/'run_drain_v2.py'),'--mode',mode,'--variant',selected[mode]],env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    references=[H/'screen_v3/RECEIPT.json',H/'long_v3/RECEIPT.json',out/'RECEIPT.json',*[H/'drain_v1'/m/'RECEIPT.json' for m in MODES],H/'FINAL_SELECTION_RULE.json']
    selection=dict(status='COLLECT_EXECUTION_PROFILE_SELECTED',source=P['source'],selected=selected,execution=execution,
                   accuracy_verified=True,drain_verified=True,paired_execution_verified=True,comparison=comparison,
                   evidence_refs=[dict(path=str(p),sha256=sha(p)) for p in references],
                   scope='Execution equivalence and dataset correctness prerequisites in registered native cases. Not global predictive accuracy or calibration acceptance.',
                   MODEL=False,calibration_acceptance=False,official_training=False)
    write(H/'EXECUTION_SELECTION.json',selection)
    template=next(t for t in json.loads((H/'ALL_CURRENT_TASKS.json').read_text())['tasks'] if 'COLLECT_SMOKE' in t['id']);tasks=[]
    for mode in MODES:
        variant=P['variants'][selected[mode]];config=RunConfig(**{**P['config'],**variant['config'],'charging_system_mode':mode,'seed':800001})
        target=H/'data_collection_vinfast'/mode/'train/800001';identity='W03_SHORTEST_COLLECT_'+mode.upper()+'_800001_ROUTE9B0_20261202'
        task={**template,'id':identity,'execution_type':'NATIVE','dependencies':[],
            'command':[PYTHON,'-B',str(H/'run_collection_v2.py'),'--mode',mode,'--selection',str(H/'EXECUTION_SELECTION.json')],
            'environment':{**template['environment'],'RANR_JAVA_GC':variant['gc'],'RANR_JAVA_HEAP_MIB':str(variant['heap_mib'])},
            'resources':dict(RAM_bytes=(variant['heap_mib']+1536)*1024**2,JVMs=1,CPU_affinity=CORES[mode][:variant['cpus']]),
            'checkpoint_writes':[str(target)],'progress_path':str(target/'native/native_progress.json'),
            'input_refs':[dict(path=str(p),sha256=sha(p)) for p in [H/'BENCHMARK_PLAN.json',H/'EXECUTION_SELECTION.json',H/'run_collection_v2.py',H/'OLD_RUN_COMPLETION_ADDENDUM.json',H/'audit_feasibility.py']],
            'outputs':[dict(path=str(target/'native/manifest.json'),kind='SEALED_NATIVE_MANIFEST',accepted_states=['complete'],expected_identity=dict(source=P['source_provenance'],config=asdict(config),parameters=parameter_record(config.method,[0.]*20),calibration_sha256=None)),
                       dict(path=str(target/'RECEIPT.json'),kind='JSON_STATUS',accepted_states=['SHORTEST_COLLECT_DATA_VERIFIED'],expected_identity=dict(passed=True,charging_system_mode=mode,seed=800001,physical_minutes=4320,MODEL=False,calibration_acceptance=False))],
            'claim_scope':'One4320minute train-only Shortest Path data episode; original driver response retained, separate infrastructure. No scientific calibration, predictive, model or training acceptance.'}
        if execution=='serial' and tasks:task['dependencies']=[tasks[0]['id']]
        tasks.append(task)
    write(H/'FULL_COLLECTION_TASKS.json',dict(mission='gama-ranr-exploratory-20261121',tasks=tasks));write(out/'PROGRESS.json',dict(state='SEALED',phase='full_collection_tasks_generated',updated_at=time.time()))
    write(out/'SELECTION_SNAPSHOT.json',selection)
    write(out/'PRODUCED_TASKS.json',dict(mission='gama-ranr-exploratory-20261121',tasks=tasks))
    write(out/'COMPLETION.json',dict(artifact_hashes={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file() and p.name not in ['COMPLETION.json','PROGRESS.json']},status='EXECUTION_PROFILES_AND_DATA_TASKS_PREPARED',passed=True,source=P['source'],MODEL=False,official_training=False))


if __name__=='__main__':main()
