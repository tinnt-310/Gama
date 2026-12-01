"""Source-bound train collections; deterministic execution without AI inference."""
import argparse
import csv
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE/'PLAN.json').read_text())
SOURCE = Path(PLAN['source']['path'])
sys.path.insert(0, str(SOURCE/'src'))
from ranr.paths import digest, write_json
from ranr.gama.headless import RunConfig, provenance, run
from ranr.gama.evidence import validate_collection
from ranr.gama.infrastructure import validate_fleet_traits
from ranr.gama.long_collection import validate_days
from ranr.gama.pipeline import collect_calibration


def bound_source():
    assert provenance() == PLAN['source_provenance']
    assert subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip() == PLAN['source']['commit']
    assert not subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True).strip()
    for ref in PLAN['input_refs']:
        assert digest(Path(ref['path'])) == ref['sha256']


def execute(mode, seed):
    bound_source()
    config = RunConfig(**PLAN['configs'][mode][str(seed)])
    assert config.calibrating and config.development and config.trace
    assert config.timeout_seconds is None and not config.calibration
    assert config.warmup_minutes + config.measure_minutes + config.deadline_minutes == 4320
    assert config.coupled_physics and config.physical_substep_seconds == 1 and config.prediction_physical_clock
    assert config.private_evs == 1000 and config.electric_taxis == 700 and config.background_cars == 3000
    if shutil.disk_usage(HERE).free < 40*1024**3:
        raise RuntimeError('Insufficient free storage for full native traces')
    target = HERE/mode/str(seed)
    target.mkdir(parents=True, exist_ok=False)
    write_json(target/'STATE.json',dict(status='NATIVE_RUNNING',at=time.time(),mode=mode,seed=seed))
    try:
        metrics = run(config, [0.]*20, target/'native')
        validate_collection(target/'native')
        days = validate_days(target/'native',3)
        traits = json.loads((target/'native/vehicle_traits.json').read_text())
        validate_fleet_traits(traits,1000,700)
        counts = {}
        for name in ('calibration_contexts.csv','calibration_snapshots.csv','calibration_fractions.csv'):
            with (target/'native'/name).open() as stream:
                counts[name] = sum(1 for _ in csv.DictReader(stream))
        bound_source()
        write_json(target/'RECEIPT.json', dict(
            status='VINFAST_MODE_COLLECTION_VALID',passed=True,at=time.time(),source_commit=PLAN['source']['commit'],
            charging_system_mode=mode,fleet_identity=config.fleet_identity,seed=seed,
            physical_minutes=4320,source_unchanged=True,station_days=days,raw_counts=counts,
            native_manifest_sha256=digest(target/'native/manifest.json'),
            wall_seconds=metrics['wall_seconds'],cpu_seconds=metrics['cpu_seconds'],max_rss_kib=metrics['max_rss_kib'],
            fitness_vector=metrics['fitness_vector'],calibration_acceptance=False,predictive_validity=False,
            MODEL=False,official_training=False))
        write_json(target/'STATE.json',dict(status='COMPLETED',at=time.time()))
    except BaseException as error:
        write_json(target/'STATE.json',dict(status='FAIL',at=time.time(),error_type=type(error).__name__,error=str(error)))
        raise


def build(mode):
    bound_source()
    folder = HERE/mode/'build'
    folder.mkdir(parents=True,exist_ok=False)
    runs = []
    for seed in PLAN['seeds']:
        p = HERE/mode/str(seed)
        receipt = json.loads((p/'RECEIPT.json').read_text())
        assert receipt['passed'] and receipt['charging_system_mode'] == mode and receipt['seed'] == seed
        assert digest(p/'native/manifest.json') == receipt['native_manifest_sha256']
        runs.append(p/'native')
    calibration = collect_calibration(runs,folder/'calibration.json')
    assert calibration['charging_system_mode'] == mode and calibration['fleet_identity'] == PLAN['fleet_identity']
    assert len(calibration['runs']) == 3 and calibration['split'] == 'train'
    bound_source()
    write_json(folder/'RECEIPT.json',dict(status='VINFAST_MODE_TRAIN_DATA_BUILT',passed=True,at=time.time(),
        charging_system_mode=mode,fleet_identity=PLAN['fleet_identity'],source_commit=PLAN['source']['commit'],
        seeds=PLAN['seeds'],physical_minutes=12960,calibration_sha256=digest(folder/'calibration.json'),
        counts={k:len(calibration[k]) for k in ('energy_samples','prior_snapshots','arrival_prior','eta_factors')},
        calibration_acceptance=False,predictive_validity=False,MODEL=False,official_training=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode',required=True,choices=('fixed_station','mobile_robot'))
    parser.add_argument('--seed',type=int,choices=(800101,800102,800103))
    parser.add_argument('--build',action='store_true')
    args = parser.parse_args()
    if args.build == (args.seed is not None):
        parser.error('Select exactly one collection seed or --build')
    build(args.mode) if args.build else execute(args.mode,args.seed)
