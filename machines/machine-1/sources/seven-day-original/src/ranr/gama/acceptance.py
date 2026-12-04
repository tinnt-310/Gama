"""Canonical scientific acceptance and the only conditional official launch guard."""
from pathlib import Path
from dataclasses import asdict
import json,math,os,pickle,sys,time
from ranr.paths import ROOT as SOURCE,write_json,digest
from .headless import OUTPUT,RunConfig,provenance,METHODS,CASES
from .evidence import reference,verify_reference,read_evidence,verify_native,verify_training_acceptance,PRE_TRAINING_GATES
from .calibration_import import verify_calibration_import
from .contracts import OBJECTIVE_VERSION,OBJECTIVE_CONFIG_HASH
ROOT=SOURCE.parent
BASE=ROOT.parent
HERE=Path(__file__).resolve().parent


def load(path):return json.loads(Path(path).read_text())


def require(value,reason):
    if not value:raise ValueError(reason)


def check(reg,require_hold=True):
    from .controller import check as check_registration
    return check_registration(reg,require_hold=require_hold)


def verify_model_proof(path):
    proof=read_evidence(path)
    require(proof.get('kind')=='model_validation_acceptance' and proof.get('dependencies'),
            'Current complete model acceptance required before native optimizer smoke')
    return proof


def verify_blocker_acceptance():
    proof=read_evidence(OUTPUT/'blocker_acceptance.json')
    require(proof.get('kind')=='integrated_training_blocker_acceptance'
            and proof.get('resolved_findings')==['PR01','PR02','PR03','PR04','PR05'],
            'Unresolved registered training findings')
    compatibility=verify_reference(proof['compatibility'])
    verify_calibration_import(compatibility)
    rng=read_evidence(verify_reference(proof['native_rng']))
    require(rng.get('kind')=='native_fitness_continuous_resume_comparison'
            and rng.get('native_fitness_only') is True and rng.get('methods')==list(METHODS),
            'Actual native continuous/resumed CMA trajectory acceptance required')
    return proof


def gui_scope():
    """Reuse GUI rendering/reload scope only; new physics is native evidence."""
    path = BASE / 'evidence/gui_final_validation.json'
    gui = load(path)
    require(gui.get('passed') is True, 'GUI acceptance missing')
    paths = [path]
    for item in [*gui['dependencies'],*gui['screenshots']]:
        paths.append(verify_reference(item))
    totals = set()
    for row in gui['runs']:
        require(row['configured'] == row['instantiated'] and sum(row['instantiated'].values()) == row['total'],
                'Historical GUI configured/instantiated mismatch')
        totals.add(row['total'])
        paths.extend(verify_reference(row[k]) for k in ('configuration','initial_fleet'))
    require(totals == {4700,2523}, 'GUI default/reload coverage incomplete')
    from .adoption import driving_profile,gui_driving_scope
    driving=driving_profile()
    unchanged = ['models/main.gaml','models/ranr/Fleet.gaml'] if driving else ['models/main.gaml','models/Mobility.gaml','models/ranr/Fleet.gaml']
    if driving:paths.extend(verify_reference(ref) for ref in gui_driving_scope(BASE/'source'))
    for name in unchanged:
        require(digest(SOURCE/name) == digest(BASE/'source'/name), 'GUI/fleet implementation changed: '+name)
        paths.extend([SOURCE/name,BASE/'source'/name])
    native = verify_native(OUTPUT/'validation.json')
    require(all(native.get(k) is True for k in ('unified_fleet_checked','compile_checked',
                'energy_safety_checked','soc_activity_demand_checked')), 'New native backend/fleet evidence missing')
    record = dict(kind='scoped_gui_headless_acceptance', passed=True, source=provenance(),
        scope='Reuse exact unchanged GUI rendering/population/reload; repaired physics independently revalidated natively',
        fresh_desktop_replay=False, global_source_equivalence=False,
        dependencies=[reference(p) for p in [*paths,OUTPUT/'validation.json',ROOT/'certificate.json']])
    write_json(ROOT/'gui_scope.json',record)
    return record



def verify_accuracy(config):
    folder = ROOT/'benchmark'
    proof = read_evidence(folder/'accuracy_gate.json')
    require(proof['locked_config'] == asdict(config) and proof['calibration_sha256'] == digest(Path(config.calibration)),
            'Accuracy config/calibration changed')
    require(proof['thresholds'] == {'mean':1.,'p95':5.,'externality':5.}, 'MC thresholds changed')
    stability = load(folder/'reference_stability.json')
    require(stability['passed'] and all(r['pass_fraction'] >= .95 for r in stability['methods'].values()),
            'MC reference unstable')
    chosen = [r for r in load(folder/'accuracy.json') if r['samples'] == config.samples]
    require(len(chosen) == 1 and all(r['pass_fraction'] >= .95 for r in chosen[0]['methods'].values()),
            'Selected MC candidate did not pass')
    # Cross-step equivalence was retired by the 2026-11-25 research decision.
    # MC accuracy remains source/config/calibration-bound. Within-step physics
    # is checked independently in model_acceptance, using actual native fixtures.
    review=read_evidence(ROOT/'native_MC_review.json')
    require(review['source']==provenance() and review['scope']=='native_MC_cache_only_not_gate_transfer',
        'Explicit native execution/review identity required for reused MC CSVs')
    for item in review['dependencies']:verify_reference(item)
    return proof



def model_acceptance(config, *, physical_compatibility=None, protocol_path=None, execution_design_path=None):
    native = verify_native(OUTPUT/'validation.json')
    energy=read_evidence(ROOT/'energy_regression.json') if physical_compatibility is None else None
    from .fixed_step import verify_fixed_step_physics
    physical = verify_fixed_step_physics(config, native, energy, compatibility=physical_compatibility)
    physical_dependency = Path(physical_compatibility) if physical_compatibility is not None else ROOT/'energy_regression.json'
    for flag in ('compile_checked','unified_fleet_checked','distributed_information_checked','objective_checked',
                 'energy_safety_checked','soc_activity_demand_checked','paired_exogenous_traits_checked'):
        require(native.get(flag) is True,'Native gate missing: '+flag)
    verify_calibration_import(ROOT/'certificate.json',Path(config.calibration))
    verify_accuracy(config)
    predictive = read_evidence(ROOT/'predictive/acceptance.json')
    from .predictive import protocol_inputs
    protocol_path,design_path,_=protocol_inputs(protocol_path,execution_design_path)
    require(predictive['protocol'] == reference(protocol_path)
            and predictive['execution_design'] == reference(design_path), 'Scientific protocol changed')
    require(predictive['normal_status'] == 'PASS' and predictive['ood_status'] == {'high':'PASS','burst':'PASS'},
            'Predictive normal/OOD needs scientific review')
    registration = load(verify_reference(predictive['registration']))
    expected = {(c,s,m) for c in ('normal','high','burst') for s in range(920001,920007)
                for m in ('RANR-AW','No-Prediction')}
    require(len(registration['configs']) == 36 and
        {(r['case'],r['seed'],r['method']) for r in registration['configs']} == expected,
        'Predictive registered split/grid changed')
    gui_scope()
    record = dict(kind='model_validation_acceptance', passed=True, source=provenance(),
        fixed_step_physical_scope=physical,
        protocol=reference(protocol_path),execution_design=reference(design_path),
        registered_native_energy_regressions_passed=True, normal_and_OOD='PASS',
        No_P2P_identifiability_limitation='Retain registered20 dimensions; age/bias redundant in this ablation',
        dependencies=[reference(p) for p in (OUTPUT/'validation.json',physical_dependency,ROOT/'compatibility_acceptance.json',
            ROOT/'certificate.json',ROOT/'benchmark/accuracy_gate.json',ROOT/'predictive/acceptance.json',ROOT/'gui_scope.json',
            protocol_path,design_path)])
    write_json(ROOT/'model_acceptance.json',record)
    return record



def verify_smoke():
    verify_model_proof(ROOT/'model_acceptance.json')
    smoke = read_evidence(ROOT/'native_smoke/acceptance.json')
    rng=read_evidence(verify_reference(smoke['native_rng_comparison']))
    require(rng['kind']=='native_fitness_continuous_resume_comparison' and rng['native_fitness_only'] and rng['combined_smoke_active_seconds']<=6*3600, 'Native RNG reference incomplete')
    require(smoke['kind'] == 'native_optimizer_smoke' and smoke['native_rollouts'] == 408
            and smoke['strict_F04_before_fitness'] and smoke['strict_F04_native_results'] == 408,
            'Complete strict native optimizer smoke required')
    require(smoke['identity']['model_proof_sha256'] == digest(ROOT/'model_acceptance.json'), 'Smoke model proof changed')
    require(smoke['completed_results_preserved'] and smoke['RNG_pending_preserved'], 'Smoke duplicate/RNG evidence missing')
    require({s['method'] for s in smoke['slots']} == set(METHODS) and
            all(s['generation'] == 1 and s['evaluations'] == 16 and s['optimizer_iterations'] == 1
                and len(s['fitness_vector']) == 5 and all(math.isfinite(v) for v in s['fitness_vector']) for s in smoke['slots']),
            'Smoke ask/evaluate/tell incomplete')
    interrupted = load(verify_reference(smoke['interruption_proof']))
    verify_reference(interrupted['interrupted_checkpoint'])
    require(interrupted['passed'] and interrupted['graceful_signal'] == 'SIGTERM', 'SIGTERM recovery missing')
    final = pickle.loads(verify_reference(smoke['checkpoint']).read_bytes())
    require(final['status'] == 'complete' and
        0 < interrupted['active_seconds'] <= final['active_seconds'] <= smoke['clock_consumed_seconds'] <= 6*3600,
        'Smoke checkpoint/durable clock invalid')
    for ref in interrupted['sealed_completed_manifests']:verify_reference(ref)
    return smoke



def checkpoint_cost(budget):
    """Measure canonical save/load and durable I/O using actual smoke state."""
    from ranr.gama.training_time import durable_replace
    from ranr.gama.training import _save
    path = ROOT/'checkpoint_io_estimate.json'
    if path.exists():
        proof = load(path)
        require(proof['budget'] == reference(ROOT/'benchmark/budget.json'), 'Checkpoint estimate budget changed')
        verify_reference(proof['smoke_checkpoint'])
        return proof
    native_checkpoint = ROOT/'native_smoke/optimizer/checkpoint.pkl'
    raw = native_checkpoint.read_bytes()
    state = pickle.loads(raw)
    require(state['status'] == 'complete','Real completed smoke checkpoint required for I/O estimate')
    maximum = budget['budget']['max_evaluations']
    generations = math.ceil(maximum/16)
    # Three optimizer seeds instead of one, history up to every generation.
    # Replicated bytes are I/O payload only, never unpickled as a new result.
    scale = 3*(generations+2)
    payload = raw*scale
    trial = ROOT/'checkpoint_io_probe.bin'
    timings = []
    for _ in range(5):
        start = time.perf_counter();durable_replace(trial,payload);timings.append(time.perf_counter()-start)
    # Run the actual canonical serializer/fsync/rename and load the result.
    # The unchanged smoke object is never presented as a new optimizer result.
    canonical_save=[];canonical_load=[];serialization=[]
    probe=ROOT/'actual_smoke_save_load_probe.pkl'
    for _ in range(5):
        start=time.perf_counter();pickle.dumps(state,pickle.HIGHEST_PROTOCOL);serialization.append(time.perf_counter()-start)
        start=time.perf_counter();_save(probe,state);canonical_save.append(time.perf_counter()-start)
        start=time.perf_counter();loaded=pickle.loads(probe.read_bytes());canonical_load.append(time.perf_counter()-start)
        require(loaded['registration'] == state['registration'] and loaded['status'] == 'complete',
                'Canonical smoke checkpoint save/load changed identity')
    save_count = 12*(2*generations+math.ceil(maximum/budget['budget']['validation_every'])+2)+2
    heartbeat_count = math.ceil(72*3600/5)
    journal = (ROOT/'native_smoke/optimizer/training_time.json').read_bytes()
    journal_timings=[]
    for _ in range(5):
        start=time.perf_counter();durable_replace(ROOT/'journal_io_probe.bin',journal);journal_timings.append(time.perf_counter()-start)
    # Sum separate serialization and I/O estimates, retaining full canonical
    # save time as an additional floor. Reserve15% remains unchanged.
    save_estimate=max(max(timings)+scale*max(serialization),scale*max(canonical_save))
    load_estimate=scale*max(canonical_load)
    estimate = save_count*save_estimate+load_estimate+heartbeat_count*max(journal_timings)
    proof = dict(kind='checkpoint_journal_io_cost_estimate',budget=reference(ROOT/'benchmark/budget.json'),
        smoke_checkpoint=reference(native_checkpoint),measured_payload_bytes=len(payload),
        payload_scope='Conservative replication of actual smoke bytes for durable I/O; not a training checkpoint or scientific result',
        sample_seconds=timings,journal_sample_seconds=journal_timings,save_count=save_count,
        canonical_save_seconds=canonical_save,canonical_load_seconds=canonical_load,
        serialization_seconds=serialization,structural_scale=scale,
        estimated_save_seconds=save_estimate,estimated_load_seconds=load_estimate,
        heartbeat_count=heartbeat_count,estimated_seconds=estimate)
    write_json(path,proof)
    return proof



def readiness(reg):
    check(reg)
    config = RunConfig.load(ROOT/'benchmark/locked_config.json')
    require(not config.development and not config.calibrating
            and (config.background_cars,config.private_evs,config.electric_taxis) == (3000,1000,700), 'Official profile changed')
    verify_calibration_import(ROOT/'certificate.json',Path(config.calibration))
    model_acceptance(config)
    smoke = verify_smoke()
    from ranr.gama.development import verify_development
    from ranr.gama.design import validate_freeze
    verify_development(OUTPUT/'development_validation.json',config)
    freeze = validate_freeze(OUTPUT/'design_freeze.json',config)
    require(all(freeze.get(k) is True for k in ('passed','calibration_passed','information_passed','exposure_passed',
        'objective_sensitivity_passed','design_validation_passed')), 'Scientific design freeze incomplete')
    budget = read_evidence(ROOT/'benchmark/budget.json')
    require(budget['hours'] == 72 and budget['population'] == 16 and budget['optimizer_seeds'] == [41001,41002,41003]
        and budget['locked_config'] == asdict(config) and budget['training_only'] and budget['budget_schema'] == 2,
        'Official training protocol changed')
    from ranr.gama.pipeline import benchmark_budget
    recomputed = benchmark_budget(budget['candidate_seconds'],budget['long_validation_seconds'],budget['workers'],72,budget['parallel_speedup'])
    require(recomputed['passed'] and recomputed['budget'] == budget['budget'], 'Canonical measured budget no longer fits')
    timing_files = sorted((ROOT/'performance_timings').rglob('timing.json'))
    require(len(timing_files) >= 72,'Strict full-workload performance timing missing')
    for path in timing_files:
        timing = load(path)
        require(timing['fresh_native_timing'] and timing['identity']['source'] == reg['source'], 'Wrong-source strict benchmark')
        for key in ('manifest','boundary','reviewer'):verify_reference(timing['identity'][key])
    require(all(row.get('profile') == 'complete_registered_training_workload' and row['jobs'] >= 24
                for row in budget['concurrency']), 'Unrepresentative concurrency workload')
    overhead = checkpoint_cost(budget)
    require(budget['budget']['estimated_seconds']+overhead['estimated_seconds'] <= 72*3600*.85,
        'Strict native/F04 plus durable checkpoint estimate does not fit72h with15% reserve')
    paths = {
        'scientific_formulation':[SOURCE/'configs/gama/objective.json',BASE/'R01_R03_PREREGISTRATION.json',
            BASE/'R01_EXECUTION_DESIGN.json',ROOT/'model_acceptance.json',ROOT/'authorization.json'],
        'gui_headless':[ROOT/'gui_scope.json',OUTPUT/'validation.json'],
        'configuration':[ROOT/'benchmark/locked_config.json',ROOT/'benchmark/accuracy_gate.json',ROOT/'gui_scope.json'],
        'data_complete':[BASE/'accepted_data_v5/acceptance.json',ROOT/'certificate.json'],
        'calibration':[ROOT/'certificate.json',Path(config.calibration),ROOT/'compatibility_acceptance.json'],
        'predictive_validity':[ROOT/'model_acceptance.json',ROOT/'predictive/acceptance.json'],
        'accuracy_mc':[ROOT/'benchmark/accuracy_gate.json'],
        'development':[OUTPUT/'development_validation.json'],
        'design_freeze':[OUTPUT/'design_freeze.json',ROOT/'design_decision.json'],
        'performance_budget':[ROOT/'benchmark/budget.json',ROOT/'checkpoint_io_estimate.json',*timing_files],
        'optimizer_smoke':[ROOT/'native_smoke/acceptance.json'],
        'checkpoint_resume':[ROOT/'native_smoke/acceptance.json',Path(smoke['interruption_proof']['path']),Path(smoke['checkpoint']['path'])]}
    gates = {'model_native':reference(OUTPUT/'validation.json')}
    for name,items in paths.items():
        path = ROOT/'gates'/(name+'.json')
        write_json(path,dict(kind=name,passed=True,source=reg['source'],objective_version=OBJECTIVE_VERSION,
            objective_config_hash=OBJECTIVE_CONFIG_HASH,dependencies=[reference(ROOT/'registration.json'),
                reference(ROOT/'engineering_acceptance.json'),*[reference(p) for p in items]]))
        gates[name]=reference(path)
    require(set(gates) == PRE_TRAINING_GATES,'Incomplete canonical gates')
    proof = dict(kind='pre_training_acceptance',passed=True,source=reg['source'],gates=gates,
                 held_out_720=False,dependencies=[reference(ROOT/'registration.json'),reference(ROOT/'checkpoint_io_estimate.json')])
    path = OUTPUT/'pre_training_acceptance.json'
    require(not path.exists(),'Existing official proof needs compatible resume; never overwrite')
    write_json(path,proof)
    rng=ROOT/'native_smoke/native_rng_comparison.json'
    write_json(OUTPUT/'blocker_acceptance.json',dict(kind='integrated_training_blocker_acceptance',passed=True,source=reg['source'],resolved_findings=['PR01','PR02','PR03','PR04','PR05'],compatibility=reference(ROOT/'certificate.json'),native_rng=reference(rng),dependencies=[reference(ROOT/'engineering_acceptance.json'),reference(ROOT/'certificate.json'),reference(rng),reference(path),reference(ROOT/'model_acceptance.json')]))
    verify_training_acceptance(path)
    return proof



def release_hold(reg):
    from .controller import capacity,assert_exclusive
    check(reg)
    proof = verify_training_acceptance(OUTPUT/'pre_training_acceptance.json')
    require(proof['source'] == reg['source'],'Wrong source readiness')
    assert_exclusive()
    capacity(load(ROOT/'benchmark/budget.json')['workers'])
    hold = load(BASE/'TRAINING_LAUNCH_HOLD.json')
    guard = Path(hold['guard_path'])
    marker=guard/'PR01_PR05_INTEGRATION_PENDING.json'
    require(guard.stat().st_ino == reg['hold_inode'] and marker.exists() and set(guard.iterdir())=={marker},'Foreign/pending reservation data; cannot release')
    owned=load(marker)
    require(owned['owner']==str(BASE/'autonomous_integration_20261027')
        and reference(marker)==reg['inherited_marker'],'Inherited integration blocker ownership/hash mismatch')
    verify_blocker_acceptance()
    marker.rename(ROOT/'integration_blocker_released.json')
    require(not list(guard.iterdir()),'Reservation not empty after scoped blocker release')
    require(not (BASE/'official_training/inputs_frozen.json').exists(), 'Official inputs already exist; resume required')
    write_json(ROOT/'hold_release_acceptance.json',dict(kind='official_launch_release',passed=True,source=reg['source'],
        dependencies=[reference(OUTPUT/'pre_training_acceptance.json'),reference(ROOT/'registration.json')]))
    archive = BASE/'official_training'/'administrative_reservation_20261027'
    require(not archive.exists(),'Launch reservation archive already exists')
    # Rename the EMPTY reservation under exclusive inherited legacy locks.
    guard.rename(archive)
    hold.update(active=False,released_at=time.time(),release_acceptance=reference(ROOT/'hold_release_acceptance.json'),
                archived_reservation=str(archive))
    write_json(BASE/'TRAINING_LAUNCH_HOLD.json',hold)



def official(reg, locks, resume=False):
    from ranr.gama.training_time import still_alive
    from .controller import run_child,status,assert_exclusive
    optimizer = BASE/'official_training/optimizer'
    frozen = BASE/'official_training/inputs_frozen.json'
    if resume:
        require(frozen.exists() and optimizer.exists(),'No official checkpoint to resume')
        entry=load(frozen)
        require(entry['source'] == reg['source'],'Official frozen source changed')
        for ref in entry['dependencies']:verify_reference(ref)
        checkpoint=pickle.loads((optimizer/'checkpoint.pkl').read_bytes())
        journal=load(optimizer/'training_time.json');marker=load(optimizer/'registration.json')
        require(checkpoint['registration']['source'] == reg['source'] and
            checkpoint['registration']['budget_sha256'] == digest(ROOT/'benchmark/budget.json') and
            checkpoint['registration']['config'] == asdict(RunConfig.load(ROOT/'benchmark/locked_config.json')),
            'Resume checkpoint identity changed')
        require(checkpoint['status'] in ('running','interrupted') and marker['status'] in ('running','interrupted')
            and not still_alive(journal['owner']) and 0 <= journal['consumed_seconds'] < 72*3600
            and 0 <= checkpoint['active_seconds'] < 72*3600, 'Resume owner/status/budget invalid')
        if marker['status'] == 'interrupted':
            require('Training termination requested' in load(optimizer/'diagnostic.json').get('error',''),
                    'Unknown official error requires review; no automatic retry')
        for path in optimizer.rglob('owned_processes.json'):
            require(not any(still_alive(owner) for owner in load(path)),'Native child survives; no duplicate resume')
        for path in optimizer.rglob('manifest.json'):
            record=load(path)
            require(record.get('status') != 'failed' or 'Training termination requested' in record.get('failure_reason',''),
                    'Invalid native result needs review before resume')
        verify_training_acceptance(OUTPUT/'pre_training_acceptance.json')
    else:
        require(not frozen.exists(),'Existing official input freeze; fresh budget forbidden')
        release_hold(reg)
        write_json(frozen,dict(source=reg['source'],hours=72,methods=list(METHODS),population=16,
            optimizer_seeds=[41001,41002,41003],held_out_720=False,reset_budget=False,
            candidate_design=[[case,11001+i] for i,case in enumerate(CASES)],
            validation_design=[[case,21001+i] for i,case in enumerate(CASES)],
            dependencies=[reference(ROOT/'registration.json'),reference(OUTPUT/'pre_training_acceptance.json'),
                reference(ROOT/'benchmark/locked_config.json'),reference(ROOT/'benchmark/budget.json'),
                reference(ROOT/'certificate.json'),reference(Path(load(ROOT/'benchmark/locked_config.json')['calibration'])),
                reference(HERE/'training.py'),reference(HERE/'headless.py')]))
    assert_exclusive()
    command=[sys.executable,'-B',str(SOURCE/'scripts/ranr_checked.py'),
        '--config',str(ROOT/'benchmark/locked_config.json'),'train','--budget',str(ROOT/'benchmark/budget.json'),
        '--output',str(optimizer)]+(['--resume'] if resume else [])
    write_json(ROOT/'official_command.json',dict(command=command,resume=resume,held_out_720=False,
        cumulative_hours=72,legacy_locks_inherited=True))
    run_child('official_training',command,reg,timeout=72*3600+180,lock_files=locks,hold=False)
    marker=load(optimizer/'registration.json')
    require(marker['status'] in ('complete','budget_limited'),'Official training did not finish cleanly')
    write_json(BASE/'official_training/lineage.json',dict(source=reg['source'],status=marker['status'],
        completed_model=marker['status']=='complete',held_out_720=False,
        dependencies=[reference(frozen),reference(optimizer/'registration.json'),
            reference(optimizer/'checkpoint.pkl'),reference(optimizer/'training_time.json')]))
    status('official_training',status=marker['status'],official_training=marker['status'].upper(),training_ready=True)
