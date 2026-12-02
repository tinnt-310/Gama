"""Build separate one-episode train priors and a reproducible data summary."""
import argparse
import csv
import json
from pathlib import Path
import sys
import time
H=Path(__file__).resolve().parent;P=json.loads((H/'BENCHMARK_PLAN.json').read_text());sys.path.insert(0,P['source']['path']+'/src')
from ranr.paths import digest,write_json
from ranr.gama.pipeline import collect_calibration
from run_collection_v2 import bound


def build(mode):
    bound();run=H/'data_collection_vinfast'/mode/'train/800001';receipt=json.loads((run/'RECEIPT.json').read_text())
    assert receipt['passed'] and receipt['physical_minutes']==4320 and receipt['seed']==800001 and receipt['charging_system_mode']==mode
    assert digest(run/'native/manifest.json')==receipt['native_manifest_sha256']
    out=H/'train_prior_v1'/mode;out.mkdir(parents=True,exist_ok=False)
    calibration=collect_calibration([run/'native'],out/'calibration.json');assert calibration['charging_system_mode']==mode and calibration['split']=='train'
    assert calibration['collection_policy']=='shortest_path' and calibration['road_direction_policy']=='osm_oneway'
    bound();write_json(out/'RECEIPT.json',dict(status='SINGLE_EPISODE_TRAIN_PRIOR_BUILT',passed=True,at=time.time(),source=P['source'],mode=mode,
        seeds=[800001],independent_episodes=1,physical_minutes=4320,calibration_sha256=digest(out/'calibration.json'),collection_receipt_sha256=digest(run/'RECEIPT.json'),
        counts={k:len(calibration[k]) for k in ['energy_samples','prior_snapshots','arrival_prior','eta_factors']},
        limitation='Experimental train-only prior from one episode. No independent multi-seed calibration or predictive acceptance.',
        MODEL=False,calibration_acceptance=False,predictive_validity=False,official_training=False,heldout=False,
        artifact_hashes={str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file()}))


def summary():
    bound();out=H/'data_summary_v1';out.mkdir(exist_ok=False);modes={}
    for mode in ['fixed_station','mobile_robot']:
        run=H/'data_collection_vinfast'/mode/'train/800001';r=json.loads((run/'RECEIPT.json').read_text());assert r['passed'] and r['physical_minutes']==4320
        prior=json.loads((H/'train_prior_v1'/mode/'RECEIPT.json').read_text());assert prior['passed']
        modes[mode]=dict(collection_receipt_sha256=digest(run/'RECEIPT.json'),prior_receipt_sha256=digest(H/'train_prior_v1'/mode/'RECEIPT.json'),
            wall_seconds=r['wall_seconds'],cpu_seconds=r['cpu_seconds'],max_rss_kib=r['max_rss_kib'],physical_minutes=4320,raw_counts=r['raw_counts'],prior_counts=prior['counts'],
            exogenous_hashes={name:digest(run/'native'/name) for name in ['initial_fleet.json','activity_plan.json','traffic_plan.json','vehicle_traits.json']})
    assert modes['fixed_station']['exogenous_hashes']==modes['mobile_robot']['exogenous_hashes']
    write_json(out/'DATA.json',modes);bound();write_json(out/'RECEIPT.json',dict(status='PAIRED_SHORTEST_TRAIN_DATA_VERIFIED',passed=True,source=P['source'],at=time.time(),
        modes=modes,initial_episodes_per_mode=1,seed=800001,physical_minutes_total=8640,exogenous_inputs_matched=True,
        limitation='Data integrity and experimental prior build only. One seed and infrastructure differences do not establish predictive validity, decision superiority or global scientific acceptance.',
        MODEL=False,calibration_acceptance=False,predictive_validity=False,official_training=False,heldout=False,
        artifact_hashes={'DATA.json':digest(out/'DATA.json')}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['fixed_station','mobile_robot']);p.add_argument('--summary',action='store_true');args=p.parse_args();summary() if args.summary else build(args.mode)
