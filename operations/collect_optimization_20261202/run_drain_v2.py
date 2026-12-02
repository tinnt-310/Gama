"""Strict full-resident-population end-accounting check on a selected profile."""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys
import time
H=Path(__file__).resolve().parent;P=json.loads((H/'BENCHMARK_PLAN.json').read_text());sys.path.insert(0,str(Path(P['source']['path'])/'src'))
from ranr.gama.headless import RunConfig,run,provenance
from ranr.gama.collect_audit import audit_collect_folder
from ranr.paths import write_json,digest
from audit_feasibility import audit as audit_feasibility
from run_collection_v2 import robot_event_audit,bound


def main(mode,variant):
    bound();profile=P['variants'][variant];assert os.environ['RANR_JAVA_GC']==profile['gc']
    assert int(os.environ['RANR_JAVA_HEAP_MIB'])==profile['heap_mib']
    config=RunConfig(**{**P['config'],**profile['config'],'charging_system_mode':mode,'seed':810006,'warmup_minutes':0,'measure_minutes':1,'deadline_minutes':360})
    out=H/'drain_v1'/mode;out.mkdir(parents=True,exist_ok=False);metrics=run(config,[0.]*20,out/'native')
    assert json.loads((out/'native/completion.json').read_text())['finished_min']==361
    assert json.loads((out/'native/physical_validation.json').read_text())['passed']
    assert json.loads((out/'native/fitness_validation.json').read_text())['passed']
    assert metrics['scenario_generations']==0
    audit=audit_collect_folder(out/'native',Path(P['source']['path']),full=True);events=robot_event_audit(out/'native',mode);extended=audit_feasibility(out/'native',Path(P['source']['path']));bound()
    write_json(out/'RECEIPT.json',dict(status='SELECTED_PROFILE_DRAIN_VERIFIED',passed=True,at=time.time(),source=P['source'],config=asdict(config),variant=variant,mode=mode,
        physical_minutes=361,independent_audit=audit,robot_event_audit=events,feasibility_audit=extended,native_manifest_sha256=digest(out/'native/manifest.json'),
        MODEL=False,full_collection_complete=False,calibration_acceptance=False,official_training=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--mode',required=True);parser.add_argument('--variant',required=True);args=parser.parse_args();main(args.mode,args.variant)
