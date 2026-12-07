"""Shared session metadata and validation; native GAMA remains the sole simulator."""
from dataclasses import asdict, fields
from pathlib import Path
import hashlib
import json
import time
import os
from ranr.paths import ROOT, digest, write_json
from .headless import RunConfig, provenance, validate_calibration_binding
from .contracts import validate_configuration, validate_physical_records

BASELINES = ('Shortest Path', 'Original/Legacy')
METHODS = (*BASELINES, 'RANR-AW', 'No-P2P', 'No-Prediction', 'Fixed-Weights')
EXTRA_DEFAULTS = dict(robot_registry_file='', recommendation_method='', robot_capacity_kwh=200., robot_ev_power_kw=66.67,
    robot_dock_power_kw=120., robot_speed_mps=.5, robot_initial_soc=1., robot_reserve_soc=.1,
    robot_recharge_target_soc=1., charging_trigger_soc=-1., charging_target_soc=-1., snapshot_interval_minutes=5.)


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def config_from_live(raw):
    aliases = {'cars':'background_cars', 'parameter_file':'parameter_file'}
    allowed = {f.name for f in fields(RunConfig)}
    values = {aliases.get(k,k):v for k,v in raw.items() if aliases.get(k,k) in allowed}
    if raw['seed'] != int(raw['seed']): raise ValueError('Simulation seed must be an integer')
    values['seed'] = int(raw['seed'])
    values['min_send_seconds'] = float(raw['min_send_seconds']) if 'min_send_seconds' in raw else float(raw['min_send_minutes'])*60
    values['calibration'] = raw['calibration_file']
    # GUI owns no external wall-time watchdog; do not invent a six-hour limit
    # in its live manifest. An explicitly supplied execution limit is retained.
    values.setdefault('timeout_seconds',None)
    return RunConfig(**values)


def protocol_deviations(config, kind):
    profile = 'calibration_7day.json' if config.measure_minutes == 10080 else 'calibration.json'
    baseline = RunConfig.load(ROOT / 'configs/gama' / profile)
    keys = ('warmup_minutes','measure_minutes','deadline_minutes','step_seconds','coupled_physics',
        'physical_substep_seconds','prediction_physical_clock','background_cars','private_evs',
        'electric_taxis','compliance','defer_probability','decline_probability','behavior_case',
        'road_direction_policy','trace','charging_system_mode','calibrating')
    expected = asdict(baseline); expected['charging_system_mode'] = config.charging_system_mode
    changes = {k:{'expected':expected[k], 'actual':getattr(config,k)} for k in keys if getattr(config,k)!=expected[k]}
    if config.recommendation_method != 'Shortest Path': changes['recommendation_method']={'expected':'Shortest Path','actual':config.recommendation_method}
    if config.seed not in (800001,800002,800003): changes['seed']={'expected':[800001,800002,800003],'actual':config.seed}
    for k,v in EXTRA_DEFAULTS.items():
        if k!='recommendation_method' and getattr(config,k)!=v: changes[k]={'expected':v,'actual':getattr(config,k)}
    if kind!='collection': changes['experiment_kind']={'expected':'collection','actual':kind}
    return changes


def validate_session_kind(config, kind):
    """Apply the same experiment eligibility rules before either frontend runs."""
    if kind not in ('manual', 'preview', 'collection', 'scientific_evaluation'):
        raise ValueError('Unknown session kind')
    if kind == 'collection' and not config.calibrating:
        raise ValueError('Collection requires calibrating=True')
    if kind == 'scientific_evaluation' and (config.development or config.effective_recommendation_method in BASELINES):
        raise ValueError('Scientific evaluation requires trained research artifacts; use Run me for development or baselines')
    if kind == 'collection' and not protocol_deviations(config, kind):
        from .precollect import require_collect_readiness
        require_collect_readiness()


def prepare(folder):
    folder = Path(folder).resolve()
    if (folder/'manifest.json').exists(): raise FileExistsError('Output identity already exists; choose a new run')
    request = json.loads((folder/'session_request.json').read_text())
    config = config_from_live(request['configuration'])
    kind = request['experiment_kind']
    validate_session_kind(config, kind)
    if request['data_split'] not in ('train','development'): raise ValueError('Held-out execution is not enabled in this task')
    if kind=='collection' and request['data_split']!='train': raise ValueError('Collection must be train-only')
    validate_calibration_binding(config)
    if config.recommendation_method not in BASELINES and not config.development:
        if not request['configuration']['parameter_file']: raise ValueError('Trained parameters required for '+config.recommendation_method+'; select a baseline or explicitly enable development')
    deviations = protocol_deviations(config,kind)
    source = provenance()
    if config.robot_registry_file: source['robot_registry_override']={'path':config.robot_registry_file,'sha256':digest(Path(config.robot_registry_file))}
    names={'manual':'Run me','preview':'Quick Preview','collection':'Collect training data','scientific_evaluation':'Scientific Evaluation'}
    record = dict(status='running',backend='GAMA',origin='GAMA_'+os.environ.get('RANR_EXECUTION_FRONTEND','UNSPECIFIED'),schema_version='ranr-session-v1',
        run_id=folder.name,experiment_kind=kind,experiment_name=names[kind],
        data_split=request['data_split'],config=asdict(config),configuration_sha256=canonical_hash(asdict(config)),
        source=source,source_sha256=canonical_hash(source),started_at=time.time(),
        collection_protocol=(None if deviations else
            ('collect-7day-measurement-v1' if config.measure_minutes == 10080 else 'collect-3day-total-v1')),
        protocol_deviations=deviations,protocol_eligible=(kind=='collection' and not deviations),
        dataset_verified=False,calibration_acceptance=False,MODEL=False,official_training=False)
    write_json(folder/'manifest.json',record)
    return record



def verify_configuration(folder):
    folder=Path(folder).resolve();record=json.loads((folder/'manifest.json').read_text())
    validate_configuration(json.loads((folder/'configuration.json').read_text()),record['config'])
    return record


def complete(folder):
    folder=Path(folder).resolve();record=json.loads((folder/'manifest.json').read_text())
    current_source=provenance()
    custom=record['config'].get('robot_registry_file')
    if custom: current_source['robot_registry_override']={'path':custom,'sha256':digest(Path(custom))}
    if record['source']!=current_source: raise ValueError('Source changed during session; preserve output and start a fresh run')
    actual=json.loads((folder/'configuration.json').read_text());validate_configuration(actual,record['config'])
    end=json.loads((folder/'completion.json').read_text())
    if end['status']!='complete' or end['run_id']!=record['run_id']: raise ValueError('Missing matching native completion')
    expected=sum(record['config'][k] for k in ('warmup_minutes','measure_minutes','deadline_minutes'))
    if abs(end['finished_min']-expected)>record['config']['step_seconds']/60+1e-8: raise ValueError('Session duration mismatch')
    physical=validate_physical_records(folder,record['config'])
    write_json(folder/'physical_validation.json',physical)
    dataset_verified=False
    if record['experiment_kind']=='collection' and not record['protocol_eligible']:
        from .collection_payloads import validate_collection_payloads
        write_json(folder/'payload_validation.json',validate_collection_payloads(folder))
    if record['protocol_eligible']:
        from .gui_collection import complete as complete_full_collection
        from .collect_audit import audit_collect_folder
        from .long_collection import validate_days
        record=complete_full_collection(folder)
        write_json(folder/'collection_audit.json',audit_collect_folder(folder,ROOT,full=True))
        write_json(folder/'day_validation.json',validate_days(folder, int(expected // 1440)))
        from .collection_coverage import validate_measurement_coverage
        write_json(folder/'measurement_validation.json',validate_measurement_coverage(folder,record['config']))
        dataset_verified=True

    write_json(folder/'verification_receipt.json',dict(status='NATIVE_SESSION_VERIFIED',source_sha256=record['source_sha256'],configuration_sha256=record['configuration_sha256'],experiment_name=record['experiment_name'],recommendation_method=record['config']['recommendation_method'],finished_min=end['finished_min'],physical_validation=physical,dataset_verified=dataset_verified,scientific_acceptance=False))
    record.update(status='complete',finished_at=time.time(),native_verification=True,
        dataset_verified=dataset_verified,scientific_acceptance=False,
        artifact_hashes={p.relative_to(folder).as_posix():digest(p) for p in folder.rglob('*') if p.is_file() and p.name not in ('manifest.json','bridge_status.json')})
    write_json(folder/'manifest.json',record)
    return record


def build_collection_prior(folder):
    folder=Path(folder).resolve(); parent=folder.parent
    mode=json.loads((folder/'manifest.json').read_text())['config']['charging_system_mode']
    candidates={}
    for manifest in parent.glob('*/manifest.json'):
        r=json.loads(manifest.read_text());seed=r.get('config',{}).get('seed')
        if r.get('status')!='complete' or not r.get('dataset_verified') or not r.get('protocol_eligible') or r['config']['charging_system_mode']!=mode: continue
        if seed in (800001,800002,800003) and (seed not in candidates or r['finished_at']>candidates[seed][0]): candidates[seed]=(r['finished_at'],manifest.parent)
    if set(candidates)!={800001,800002,800003}: raise ValueError('Need three verified full train collections of the same mode: 800001, 800002, 800003')
    from .gui_collection import build
    result=build(parent,runs=[candidates[s][1] for s in sorted(candidates)])
    result.update(scientific_acceptance=False,calibration_acceptance=False,MODEL=False)
    return result


def main(operation,path):
    folder=Path(path)
    try:
        result=prepare(folder) if operation=='session_prepare' else (verify_configuration(folder) if operation=='session_configure' else (build_collection_prior(folder) if operation=='session_build' else complete(folder)))
        message={'session_prepare':'SESSION REGISTERED','session_configure':'SESSION CONFIGURATION VERIFIED','session_complete':'SESSION COMPLETE','session_build':'PRIOR BUILT (scientific acceptance pending)'}[operation]
        write_json(folder/'bridge_status.json',{'status':'ok','message':message})
    except Exception as error:
        message='SESSION REJECTED: '+str(error)
        if operation=='session_complete' and (folder/'manifest.json').exists():
            record=json.loads((folder/'manifest.json').read_text()); record.update(status='verification_failed', failure_reason=str(error),dataset_verified=False)
            write_json(folder/'manifest.json',record)
        write_json(folder/'bridge_status.json',{'status':'error','message':message})
    print(message,flush=True)


def run_headless(config, output, *, kind='manual', parameters_file=None):
    """Run the same managed session as the GUI; no alternate traffic/service code."""
    from .validation import run_model
    from .headless import native_parameter_values
    import math
    validate_session_kind(config, kind)
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
    names={'manual':'Run me','preview':'Quick Preview','collection':'Collect training data','scientific_evaluation':'Scientific Evaluation'}
    if kind not in names: raise ValueError('Unknown session kind')
    values=native_parameter_values(config,output,'managed_headless')
    values.update(ranr_managed_session=True,ranr_output_root=str(output),
        ranr_data_split='train' if kind=='collection' else 'development')
    # This is a baseline/development session, not a fabricated trained candidate.
    values['ranr_parameter_file']=str(Path(parameters_file).resolve()) if parameters_file else ''
    values['ranr_calibration_file']=str(Path(config.calibration).resolve()) if config.calibration else ''
    values['ranr_station_events_file']=str(Path(config.station_events).resolve()) if config.station_events else ''
    parameters={k:('BOOLEAN' if type(v) is bool else ('INT' if type(v) is int else ('FLOAT' if type(v) is float else 'STRING')),str(v).lower() if type(v) is bool else v) for k,v in values.items()}
    before=provenance()
    console=run_model('models/main.gaml',names[kind],math.ceil((config.warmup_minutes+config.measure_minutes+config.deadline_minutes)*60/config.step_seconds)+1,
        'SESSION COMPLETE',parameters=parameters,seed=config.seed,resource_output=output/'resources.json')
    (output/'console.log').write_text(console)
    manifests=list((output/kind/config.charging_system_mode).glob('*/manifest.json'))
    if len(manifests)!=1: raise ValueError('Expected exactly one managed native output')
    record=json.loads(manifests[0].read_text())
    if record.get('status')!='complete' or provenance()!=before: raise ValueError('Session failed or execution source changed')
    return dict(output=str(manifests[0].parent),manifest=record,resources=str(output/'resources.json'))
