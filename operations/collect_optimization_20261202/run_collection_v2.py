"""One verified three-day Shortest Path train episode per infrastructure mode."""
import argparse
from dataclasses import asdict
import csv
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

H=Path(__file__).resolve().parent
P=json.loads((H/'BENCHMARK_PLAN.json').read_text());SOURCE=Path(P['source']['path']);sys.path.insert(0,str(SOURCE/'src'))
from ranr.paths import write_json,digest
from ranr.gama.headless import RunConfig,run,provenance
from ranr.gama.evidence import validate_collection
from ranr.gama.long_collection import validate_days
from ranr.gama.collect_audit import audit_collect_folder
from audit_feasibility import audit as audit_feasibility


def bound():
    assert provenance()==P['source_provenance']
    assert subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()==P['source']['commit']
    assert not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip()


def robot_event_audit(folder,mode):
    sequence={};last={};counts={};events=0
    if mode=='fixed_station' and not (folder/'robot_events.csv').exists():
        return dict(events=0,event_types={},scope='No mobile service in fixed mode')
    with (folder/'robot_events.csv').open() as stream:
        for row in csv.DictReader(stream):
            event=json.loads(row['event']);sid=event['sid'];index=event['sequence'];exact=float.fromhex(event['at_seconds_hex'])
            if index!=sequence.get(sid,0) or not math.isfinite(exact) or exact<last.get(sid,-1.):raise ValueError('Robot transition identity/order defect')
            if abs(exact-event['at'])>5.1e-9:raise ValueError('Robot timestamp representation mismatch')
            if mode!='mobile_robot':raise ValueError('Fixed infrastructure contains robot transitions')
            sequence[sid]=index+1;last[sid]=exact;counts[event['type']]=counts.get(event['type'],0)+1;events+=1
    if mode=='mobile_robot' and not events:raise ValueError('Missing robot event data')
    return dict(events=events,event_types=counts,timestamp_identity='exact IEEE-754 hexadecimal clock plus decimal display',rounding_applied=False)


def main(mode,selection_path):
    bound();selection=json.loads(selection_path.read_text())
    assert selection['status']=='COLLECT_EXECUTION_PROFILE_SELECTED' and selection['source']==P['source']
    assert selection['accuracy_verified'] and selection['drain_verified'] and selection['paired_execution_verified']
    for item in selection['evidence_refs']:assert digest(Path(item['path']))==item['sha256']
    profile=selection['selected'][mode];variant=P['variants'][profile]
    assert os.environ.get('RANR_JAVA_GC')==variant['gc'] and int(os.environ['RANR_JAVA_HEAP_MIB'])==variant['heap_mib']
    config=RunConfig(**{**P['config'],**variant['config'],'charging_system_mode':mode,'seed':800001})
    assert config.calibrating and config.development and config.trace and not config.render and config.timeout_seconds is None
    assert config.collection_policy=='shortest_path' and config.road_direction_policy=='osm_oneway'
    assert sum((config.warmup_minutes,config.measure_minutes,config.deadline_minutes))==4320
    assert config.coupled_physics and config.step_seconds==60 and config.physical_substep_seconds==1 and config.prediction_physical_clock
    assert (config.background_cars,config.private_evs,config.electric_taxis)==(3000,1000,700)
    # Admission follows measured artifacts and remaining paired workload, with a
    # conservative telemetry allowance; it is not an execution-duration cap.
    prior=json.loads((H/'OLD_RUN_COMPLETION_ADDENDUM.json').read_text());reserve=8*sum(prior[m]['native_bytes'] for m in ['fixed_station','mobile_robot'])
    if shutil.disk_usage(H).free<reserve:raise RuntimeError('Insufficient measured storage envelope')
    out=H/'data_collection_vinfast'/mode/'train/800001';out.mkdir(parents=True,exist_ok=False)
    write_json(out/'STATE.json',dict(status='RUNNING',at=time.time(),mode=mode,config=asdict(config),selection_sha256=digest(selection_path)))
    try:
        metrics=run(config,[0.]*20,out/'native');validate_collection(out/'native');days=validate_days(out/'native',3)
        audit=audit_collect_folder(out/'native',SOURCE,full=True);events=robot_event_audit(out/'native',mode);extended=audit_feasibility(out/'native',SOURCE)
        assert json.loads((out/'native/physical_validation.json').read_text())['passed']
        assert json.loads((out/'native/fitness_validation.json').read_text())['passed']
        assert metrics['scenario_generations']==0
        bound();counts={}
        for name in ['calibration_contexts.csv','calibration_snapshots.csv','calibration_fractions.csv','driver_responses.csv','robot_events.csv']:
            if name=='robot_events.csv' and mode=='fixed_station' and not (out/'native'/name).exists():
                counts[name]=0;continue
            with (out/'native'/name).open() as f:counts[name]=sum(1 for _ in csv.DictReader(f))
        report=dict(status='SHORTEST_COLLECT_DATA_VERIFIED',passed=True,at=time.time(),source=P['source'],config=asdict(config),selected_profile=profile,
                    seed=800001,charging_system_mode=mode,physical_minutes=4320,station_days=days,raw_counts=counts,independent_audit=audit,robot_events=events,feasibility_audit=extended,
                    wall_seconds=metrics['wall_seconds'],cpu_seconds=metrics['cpu_seconds'],max_rss_kib=metrics['max_rss_kib'],
                    native_manifest_sha256=digest(out/'native/manifest.json'),selection_sha256=digest(selection_path),
                    calibration_acceptance=False,predictive_validity=False,MODEL=False,official_training=False,heldout=False,
                    limitation='One train episode per mode. Data integrity verification does not establish independent multi-seed predictive or calibration acceptance.',
                    artifact_hashes={str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file()})
        write_json(out/'RECEIPT.json',report);write_json(out/'STATE.json',dict(status='SEALED',at=time.time()));print(json.dumps({k:report[k] for k in ['status','charging_system_mode','physical_minutes','wall_seconds']}))
    except BaseException as error:
        write_json(out/'STATE.json',dict(status='FAIL',at=time.time(),error_type=type(error).__name__,error=str(error)));raise


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--mode',required=True,choices=['fixed_station','mobile_robot']);parser.add_argument('--selection',required=True,type=Path);args=parser.parse_args();main(args.mode,args.selection.resolve())
