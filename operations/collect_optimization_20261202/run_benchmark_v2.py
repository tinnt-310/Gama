"""Registered full-population prefixes; never masquerade as full episodes."""
import argparse
from dataclasses import asdict
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

H=Path(os.environ.get('RANR_COLLECT_WORKFLOW_ROOT',Path(__file__).resolve().parent)).resolve()
PLAN=json.loads((H/'BENCHMARK_PLAN.json').read_text())
SOURCE=Path(PLAN['source']['path']);sys.path.insert(0,str(SOURCE/'src'))
from ranr.paths import digest,write_json
from ranr.gama.headless import RunConfig,native_parameter_values,parameter_record,provenance
from ranr.gama.launcher import jvm_flags
from ranr.gama.validation import run_model
from ranr.gama.contracts import validate_configuration,OBJECTIVE_SPEC
from ranr.gama.infrastructure import validate_fleet_traits,validate_robot_state
from ranr.gama.collect_audit import audit_collect_folder


def bound():
    assert subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()==PLAN['source']['commit']
    assert not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip()
    assert provenance()==PLAN['source_provenance']


def verify_energy(folder,checkpoint):
    traits={r['id']:r for r in json.loads((folder/'vehicle_traits.json').read_text())}
    maximum=0.
    for v in checkpoint['vehicles']:
        if v['id'] not in traits:continue
        t=traits[v['id']]
        expected=t['initial_soc']*t['battery_capacity_kwh']/100+v['delivered_kwh']-v['distance_m']*t['consumption_kwh_km']/1000
        actual=v['soc']*t['battery_capacity_kwh']/100
        maximum=max(maximum,abs(actual-expected))
        if not 0<=v['soc']<=100 or abs(actual-expected)>OBJECTIVE_SPEC['energy_abs_tol_kwh']:
            raise ValueError('Independent checkpoint EV energy mismatch: '+str(v['id']))
    return maximum


def execute(args):
    bound();started=time.monotonic();started_at=time.time();variant=PLAN['variants'][args.variant]
    assert os.environ.get('RANR_JAVA_GC','default')==variant['gc']
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=False)
    config=RunConfig(**{**PLAN['config'],**variant['config'], 'charging_system_mode':args.mode,'seed':args.seed,'initial_hour':args.initial_hour})
    write_json(out/'candidate.json',parameter_record(config.method,[0.]*20))
    values=native_parameter_values(config,out,f'collect_bench_{args.mode}_{args.seed}')
    values['benchmark_end_minutes']=float(args.minutes)
    parameters={}
    for key,value in values.items():
        kind='BOOLEAN' if type(value) is bool else ('INT' if type(value) is int else ('FLOAT' if type(value) is float else 'STRING'))
        parameters[key]=(kind,str(value).lower() if type(value) is bool else value)
    console=run_model('models/tests/CollectBenchmark.gaml','collect_benchmark',math.ceil(args.minutes*60/config.step_seconds)+1,
                      'COLLECT_BENCHMARK_PREFIX_PASS',parameters=parameters,seed=args.seed,resource_output=out/'resources.json')
    (out/'console.log').write_text(console)
    completion=json.loads((out/'benchmark_completion.json').read_text())
    assert completion['physical_minutes']==args.minutes and completion['full_collection_complete'] is False
    validate_configuration(json.loads((out/'configuration.json').read_text()),asdict(config))
    initial=json.loads((out/'initial_fleet.json').read_text());assert len(initial)==4700
    validate_fleet_traits(json.loads((out/'vehicle_traits.json').read_text()),1000,700)
    snapshots={};energy_max=0.;robot_max=0.
    for minute in PLAN['checkpoints']:
        if minute>args.minutes:continue
        p=out/f'checkpoint_{minute}.json';snapshot=json.loads(p.read_text());assert snapshot['physical_minutes']==minute
        energy_max=max(energy_max,verify_energy(out,snapshot));snapshots[str(minute)]=digest(p)
        assert json.loads((out/f'timing_{minute}.json').read_text())['scenario_generations']==0
        if args.mode=='mobile_robot':
            for row in snapshot['stations']:
                result=validate_robot_state(row['robot_state']);robot_max=max(robot_max,abs(result['energy_residual_kwh']))
    audit=audit_collect_folder(out,SOURCE)
    assert (audit['contexts']>0 if args.minutes>config.warmup_minutes else audit['contexts']==0)
    resources=json.loads((out/'resources.json').read_text())['resources']
    bound()
    report=dict(status='COLLECT_BENCHMARK_COMPLETE',passed=True,source=PLAN['source_provenance'],source_commit=PLAN['source']['commit'],
                mode=args.mode,variant=args.variant,seed=args.seed,initial_hour=args.initial_hour,physical_minutes=args.minutes,started_at=started_at,finished_at=time.time(),
                config=asdict(config),native_wall_seconds=sum(r['wall_seconds'] for r in resources),
                native_simulation_wall_seconds=sum(r['wall_seconds'] for r in resources if r['phase']=='simulation'),
                end_to_end_wall_seconds=time.monotonic()-started,CPU_seconds=sum(r['cpu_user_seconds']+r['cpu_system_seconds'] for r in resources),
                max_RSS_kib=max(r['max_rss_kib'] for r in resources),JVM_flags=jvm_flags(os.environ),CPU_affinity=sorted(os.sched_getaffinity(0)),
                checkpoints=snapshots,independent_audit=audit,maximum_EV_energy_error_kwh=energy_max,maximum_robot_energy_error_kwh=robot_max,
                full_episode=False,full_collection_complete=False,calibration_acceptance=False,MODEL=False,official_training=False,
                artifact_hashes={str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file()})
    write_json(out/'RECEIPT.json',report);print(json.dumps({k:report[k] for k in ('status','mode','variant','physical_minutes','native_wall_seconds','max_RSS_kib')}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--mode',required=True,choices=['fixed_station','mobile_robot'])
    p.add_argument('--variant',required=True);p.add_argument('--seed',type=int,required=True);p.add_argument('--minutes',type=int,choices=[10,30,60,180,720],required=True)
    p.add_argument('--initial-hour',type=float,default=0.);args=p.parse_args()
    try:execute(args)
    except Exception as error:
        import traceback
        traceback.print_exc()
        out=Path(args.output).resolve()
        if not out.exists():raise
        report=dict(status='COLLECT_BENCHMARK_REJECTED',passed=False,requires_AI=True,failure_type=type(error).__name__,failure_reason=str(error),
                    mode=args.mode,variant=args.variant,seed=args.seed,physical_minutes=args.minutes,source_commit=PLAN['source']['commit'],
                    full_collection_complete=False,MODEL=False,calibration_acceptance=False,official_training=False,
                    artifact_hashes={str(f.relative_to(out)):digest(f) for f in out.rglob('*') if f.is_file() and f.name!='RECEIPT.json'})
        write_json(out/'RECEIPT.json',report);print(json.dumps({'status':report['status'],'failure_reason':str(error)}))
