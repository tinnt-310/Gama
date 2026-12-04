#!/usr/bin/env python3
"""Run GAMA fixtures, checking console assertions (launcher exit code alone is insufficient)."""
import argparse
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import json
import time

from ranr.paths import ROOT,digest


def check_models():
    """Compile every GAML root in one JVM; CheckModel reports each root independently."""
    from .execution import assert_checkout_modules
    assert_checkout_modules()
    models = sorted((ROOT / "models").rglob("*.gaml"))
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/gama.py"), "-check", *map(str, models)],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if result.returncode or result.stdout.count("COMPILE_PASS") != len(models):
        raise RuntimeError("GAML compilation failed:\n" + result.stdout)
    for model in models:
        print(f"{model.relative_to(ROOT)}: COMPILE_PASS", flush=True)


def run_model(model, experiment, steps, marker=None, parameters=None, seed=42, resource_output=None):
    from .execution import assert_checkout_modules
    actual_python = assert_checkout_modules()
    with tempfile.TemporaryDirectory(prefix="evstation-test-") as tmp:
        base = Path(tmp)
        xml = base / "plan.xml"
        out = base / "results"

        resources = []
        def launch(args):
            from ._compat import write_windows_resource_measurement
            measurement = base / f"resources_{len(resources)}.json"
            started = time.perf_counter()
            if os.name == "nt":
                command = [sys.executable, str(ROOT / "scripts/gama.py"), *map(str, args)]
            else:
                command = ["/usr/bin/time", "-q", "-f", '{"cpu_user_seconds":%U,"cpu_system_seconds":%S,"max_rss_kib":%M}', "-o", str(measurement), sys.executable, str(ROOT / "scripts/gama.py"), *map(str, args)]
            wall_started=time.time()
            process=subprocess.Popen(command,cwd=ROOT,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            stdout=process.communicate()[0]
            if os.name == "nt":
                write_windows_resource_measurement(process, measurement)
            result=subprocess.CompletedProcess(command,process.returncode,stdout)
            resources.append({**json.loads(measurement.read_text().splitlines()[-1]), "wall_seconds":time.perf_counter()-started,"phase":"xml" if args[0]=="-xml" else "simulation","pid":process.pid,"exit_code":process.returncode,"started_at":wall_started,"finished_at":time.time(),"command":command})
            if result.returncode:
                raise RuntimeError(result.stdout)
            return result.stdout

        compilation = launch(["-xml", experiment, ROOT / model, xml])
        if not xml.exists():
            raise RuntimeError(compilation)
        tree = ET.parse(xml)
        for sim in tree.findall("Simulation"):
            sim.set("finalStep", str(steps))
            sim.set("seed", str(seed))
            sim.find("Outputs").clear()
            sim.find("Parameters").clear()
            for name, (type_, value) in (parameters or {}).items():
                ET.SubElement(
                    sim.find("Parameters"),
                    "Parameter",
                    name=name,
                    var=name,
                    type="BOOLEAN" if type_=="BOOL" else type_,
                    value=str(value),
                )
        tree.write(xml)
        log = launch([xml, out])
        console = "\n".join(p.read_text() for p in out.glob("console*.txt"))
        console += "\n" + log
        from .monitoring import MEMORY_WARNING
        checked_console = "\n".join(line for line in console.splitlines() if line.strip() != MEMORY_WARNING)
        failures = [
            "Runtime error",
            "Assert failed",
            "Error in",
            "Exception",
            "OutOfMemoryError",
            "GC overhead limit exceeded",
            "A fatal error has been detected",
            "NOT_IMPLEMENTED",
            "No parameter named",
        ]
        if any(word in checked_console for word in failures) or (
            marker and marker not in console
        ):
            raise RuntimeError(console + "\n" + log)
        if resource_output:
            resource_output = Path(resource_output)
            resource_output.parent.mkdir(parents=True,exist_ok=True)
            resource_output.write_text(json.dumps({"model":model,"experiment":experiment,"steps":steps,"marker":marker,"parameters":parameters,"seed":seed,"resources":resources,"python_execution":actual_python,"model_sha256":digest(ROOT/model)},indent=2))
        print(f'{model}: {marker or "RUN_PASS"}', flush=True)
        return console


def validate_clock_rejection(record,console):
    """A native clock guard must throw at the expected action and retain state."""
    from .monitoring import classify_console
    lines={line.strip() for line in console.splitlines()}
    if (record!={'caught':True,'returned':False,'service_clock':1.0}
            or record.get('caught') is not True or record.get('returned') is not False
            or 'RANR_STATION_SERVICE_CLOCK_REVERSED' not in lines
            or 'RANR_CLOCK_GUARD_REJECTION_PASS' not in lines
            or 'CLOCK_GUARD_DID_NOT_REJECT' in console or classify_console(console)[0]):
        raise ValueError('Native clock rejection lacks exact caught/state/console evidence')


def validate_suite(compile_models=True,workers=2):
    from .headless import OUTPUT,provenance,METHODS
    from .contracts import OBJECTIVE_VERSION,OBJECTIVE_CONFIG_HASH
    from ranr.paths import write_json,digest
    from .validation import check_models, run_model as native_run_model
    from .evidence import reference
    evidence = OUTPUT / "validation_runs" / str(time.time_ns())
    evidence.mkdir(parents=True)
    from .concurrency import ordered_map
    from .contracts import validate_charging_ledger
    import math,threading
    requests=[];fleet_outputs=[];energy_cases=[];progress_lock=threading.Lock();finished=[0]
    def run_model(*arguments,**kwargs):
        requests.append((arguments,kwargs))
    def execute_fixture(item):
        index,(arguments,kwargs)=item
        path=evidence/f'fixture_{index}.json'
        kwargs={**kwargs,'resource_output':path}
        console=native_run_model(*arguments,**kwargs)
        content=json.loads(path.read_text())
        content.update(console=console,source=provenance())
        if arguments[0]=='models/tests/RanrAttemptEnergyTests.gaml':
            raw=Path(kwargs['parameters']['fixture_output'][1])
            filenames=('charging_intents.json','request_attempts.json','outcomes.json','intent_outcomes.json')
            validate_charging_ledger(*[json.loads((raw/name).read_text()) for name in filenames])
            content['raw_energy_ledgers']=[reference(raw/name) for name in filenames]
        write_json(path,content)
        with progress_lock:
            finished[0]+=1
            write_json(OUTPUT/'validation_progress.json',dict(source=provenance(),completed_fixtures=finished[0],registered_fixtures=len(requests),
                current_model=arguments[0],updated_at=time.time()))
        return reference(path)

    frozen = provenance()
    write_json(OUTPUT/'validation_progress.json',dict(source=frozen,completed_fixtures=0,registered_fixtures=0,
        phase='compiling' if compile_models else 'registering',updated_at=time.time()))
    if compile_models:
        check_models()
    run_model(
        "models/tests/RanrLookupTests.gaml", "ranr_lookup", 1,
        "RANR_HISTORY_LOOKUP_PASS",
    )
    run_model(
        "models/tests/RanrScientificTests.gaml",
        "ranr_scientific",
        1,
        "RANR_SCIENTIFIC_PASS",
    )
    run_model(
        "models/tests/RanrProtocolTests.gaml",
        "ranr_protocol",
        1,
        "RANR_PROTOCOL_PASS",
    )
    run_model(
        "models/tests/RanrPhysicalTests.gaml",
        "ranr_physical",
        16,
        "RANR_PHYSICAL_PASS",
    )
    run_model(
        "models/tests/RanrParameterTests.gaml",
        "ranr_parameters",
        1,
        "RANR_PARAMETER_PASS",
    )
    run_model(
        "models/tests/RanrScenarioCacheTests.gaml",
        "ranr_scenario_cache",
        1,
        "RANR_SCENARIO_CACHE_PASS",
    )
    for model, experiment, marker in [
        ("RanrBehaviorTests.gaml", "ranr_behavior", "RANR_BEHAVIOR_PASS"),
        ("RanrPortOutageTests.gaml", "ranr_port_outage", "RANR_PORT_OUTAGE_PASS"),
        ("RanrDecisionTests.gaml", "ranr_decision", "RANR_DECISION_PASS"),
        ("RanrObjectiveTests.gaml", "ranr_objective", "RANR_OBJECTIVE_PASS"),
        ("RanrNetworkTests.gaml", "ranr_network", "RANR_NETWORK_PASS"),
    ]:
        run_model("models/tests/" + model, experiment, 8 if experiment=="ranr_port_outage" else 1, marker)
    run_model(
        "models/tests/RanrStartupFailureTests.gaml", "ranr_startup_failure", 2,
        "RANR_STARTUP_FAILURE_PASS",
        {"ranr_output": ("STRING", str(OUTPUT / "validation_runs" / f"{time.time_ns()}_startup_failure"))},
    )
    for branch in ("morning", "lunch", "return"):
        run_model(
            "models/tests/RanrMobilityTests.gaml", "ranr_mobility", 8,
            "RANR_MOBILITY_RETARGET_PASS",
            {"fixture_branch": ("STRING", branch),
             "ranr_output": ("STRING", str(OUTPUT / "validation_runs" / f"{time.time_ns()}_mobility_{branch}"))},
        )
    for change in ("none", "case", "compliance", "defer", "trace", "parameters", "retry", "collection", "enabled", "display"):
        marker = "RANR_LAST_DAY_PASS" if change == "none" else ("RANR_DISPLAY_CHANGE_PASS" if change == "display" else "RANR_CONFIGURATION_GUARD_PASS")
        run_model(
            "models/tests/RanrLifecycleTests.gaml", "ranr_lifecycle", 4321 if change == "none" else 4,
            marker,
            {"fixture_change": ("STRING", change),
             "ranr_output": ("STRING", str(OUTPUT / "validation_runs" / f"{time.time_ns()}_lifecycle_{change}"))},
        )
    for method in METHODS:
        fleet_output = OUTPUT / "validation_runs" / f"{time.time_ns()}_{method}"
        run_model(
            "models/tests/RanrFleetTests.gaml",
            "unified_fleet_test",
            4,
            "RANR_UNIFIED_FLEET_PASS",
            {
                "ranr_method": ("STRING", method),
                "ranr_output": (
                    "STRING",
                    str(fleet_output),
                ),
            },
        )
        fleet_outputs.append(fleet_output)
    for mode in ("low", "target", "long_insufficient", "long_feasible", "activity", "passenger", "shift", "retry", "unavailable", "drain", "replan", "cancel"):
        run_model(
            "models/tests/RanrEnergyTests.gaml", "ranr_energy", 240, "RANR_SOC_ACTIVITY_PASS",
            {"fixture_mode": ("STRING", mode),
             "ranr_measure": ("FLOAT", 1.0 if mode == "drain" else 240.0),
             "fixture_consumption_kwh_km": ("FLOAT", 1.0 if mode.startswith("long_") else -1.0),
             "ranr_true_defer": ("FLOAT", 1.0 if mode == "retry" else 0.0),
             "ranr_output": ("STRING", str(OUTPUT / "validation_runs" / f"{time.time_ns()}_energy_{mode}"))},
        )
    run_model(
        "models/tests/RanrEnergyTests.gaml", "ranr_energy", 4321, "RANR_SOC_ACTIVITY_THREE_DAYS_PASS",
        {"fixture_mode": ("STRING", "drive"), "ranr_warmup": ("FLOAT", 360.0), "ranr_measure": ("FLOAT", 3600.0),
         "ranr_output": ("STRING", str(OUTPUT / "validation_runs" / f"{time.time_ns()}_energy_drive"))},
    )
    run_model(
        "models/tests/RanrEnergyTests.gaml", "ranr_energy", 1001, "RANR_DEADLINE_DRAIN_PASS",
        {"fixture_mode": ("STRING", "deadline"), "ranr_measure": ("FLOAT", 720.0),
         "ranr_output": ("STRING", str(OUTPUT / "validation_runs" / f"{time.time_ns()}_deadline_drain"))},
    )
    run_model(
        "models/tests/RanrActivityTests.gaml", "ranr_activity", 2, "RANR_ACTIVITY_DISTRIBUTIONS_PASS",
        {"ranr_output": ("STRING", str(OUTPUT / "validation_runs" / f"{time.time_ns()}_activity_distributions"))},
    )
    run_model(
        "models/tests/RanrEpisodeTests.gaml", "ranr_episode", 241, "RANR_EPISODE_PASS",
        {"ranr_output": ("STRING", str(OUTPUT / "validation_runs" / f"{time.time_ns()}_charging_episode"))},
    )
    run_model("models/tests/RanrPortCapacityTests.gaml", "ranr_port_capacity", 61, "RANR_PORT_CAPACITY_PASS")
    for mode in ('sharing', 'caps', 'taper', 'outage', 'heterogeneous'):
        run_model('models/tests/RanrBusyStateTests.gaml', 'ranr_busy_state', 201, 'RANR_BUSY_STATE_PASS',
                  {'fixture_mode': ('STRING', mode)})
    # Regression matrix is part of this same canonical suite, not a recovery overlay.
    for mode in ('censored','normal','partial','retry','transfer'):
        for seconds in (1,5,10,30,60):
            output=evidence/f'energy_{mode}_{seconds}'
            stop=4 if mode in ('censored','partial') else 40
            parameters={'fixture_mode':('STRING',mode),'fixture_output':('STRING',str(output)),
                        'step':('FLOAT',seconds)}
            energy_cases.append(len(requests))
            run_model('models/tests/RanrAttemptEnergyTests.gaml','ranr_attempt_energy',math.ceil(stop*60/seconds)+2,
                'RANR_ATTEMPT_ENERGY_PASS',parameters=parameters)
    modes=('outage_sorted','outage_unsorted','tied_restore','tied_shutdown','zero_front','zero_middle',
           'all_zero','tiny_front','tiny_last','tiny_middle','tiny_chain','tiny_unpowered','tiny_partial','zero_busy')
    for mode in modes:
        folder=evidence/('chronology_'+mode);folder.mkdir()
        parameters={'fixture_mode':('STRING',mode),'fixture_output':('STRING',str(folder/'observations.json'))}
        if mode in modes[:4]:parameters['fixture_events']=('STRING',str(ROOT/'tests/fixtures'/('chronology_'+mode+'.json')))
        run_model('models/tests/RanrChronologyZeroTests.gaml','ranr_chronology_zero',6,'RANR_CHRONOLOGY_ZERO_PASS',parameters=parameters)
    # Equal physical route, with and without an internal polyline vertex.
    # The 25s case crosses the road boundary and exposed discarded segment time.
    for dt in (1,5,10,25,30,60):
        for split in (False,True):
            run_model('models/tests/RanrDrivingTimeTests.gaml','polyline_time_audit',2,
                'RANR_DRIVING_TIME_CONSERVATION_PASS',parameters={
                    'step':('FLOAT',dt),'split_road':('BOOL',str(split).lower())})
    # One-lane stationary leader: prevent overlap/tunnelling at coarse steps.
    for dt in (1,5,10,30,60):
        run_model('models/tests/RanrFollowingTimeTests.gaml','following_single_lane_audit',
            int(240/dt)+2,'RANR_FOLLOWING_TIME_CONSERVATION_PASS',parameters={'step':('FLOAT',dt)})
    # Road speed-limit transition must not discard the rest of a coarse tick.
    for dt in (1,5,10,30,60):
        run_model('models/tests/RanrRoadEntryTests.gaml','road_entry_audit',
            int(60/dt)+1,'RANR_ROAD_ENTRY_TIME_PASS',parameters={'step':('FLOAT',dt)})
    # Movement uses [time,time+step]; activity completion may not be timestamped
    # at its beginning. Keep a full hold duration after the observed arrival.
    for dt in (1,5,10,30,60):
        run_model('models/tests/RanrActivityChronologyTests.gaml','activity_chronology',
            int(120/dt)+1,'RANR_ACTIVITY_CHRONOLOGY_PASS',parameters={
                'step':('FLOAT',dt),'fixture_output':('STRING',str(evidence/f'activity_chronology_{dt}.json'))})
    for case,horizon in [("Following",240),("Activity",120),("Service",60),("Intersection",60),("Stranding",60),("Stationary",240),("Multilane",240)]:
        for dt in (1,5,10,30,60):
            run_model(f"models/tests/RanrPhysicalClock{case}Tests.gaml",f"physical_clock_{case.lower()}",
                int(horizon/dt)+1,f"RANR_PHYSICAL_CLOCK_{case.upper()}_PASS",parameters={
                    "step":("FLOAT",dt),"fixture_output":("STRING",str(evidence/f"physical_clock_{case}_{dt}.json"))},seed=900101)
    for dt in (1,5,10,30,60):
        for case in ("Elapsed","Reset"):
            run_model(f"models/tests/RanrMobilClock{case}Tests.gaml",f"mobil_clock_{case.lower()}",int(240/dt)+1,
                f"RANR_MOBIL_CLOCK_{case.upper()}_PASS",parameters={"step":("FLOAT",dt),
                "fixture_output":("STRING",str(evidence/f"mobil_clock_{case}_{dt}.json"))},seed=900101)
        run_model("models/tests/RanrMobilShortIntervalTests.gaml","mobil_short_intervals",1,
            "RANR_MOBIL_SHORT_INTERVAL_PASS",parameters={"step":("FLOAT",dt),
            "fixture_output":("STRING",str(evidence/f"mobil_short_{dt}.json"))},seed=900101)
    for dt in (1,5,10,30,60):
        run_model('models/tests/RanrLaneContactTests.gaml','lane_contact_audit',1,
            'RANR_LANE_CONTACT_AUDIT_PASS',parameters={'step':('FLOAT',dt),
            'fixture_output':('STRING',str(evidence/f'lane_contact_{dt}.json')),
            'fixture_expect_safe':('BOOL',True)},seed=900101)
        run_model('models/tests/RanrRejectedLaneChoiceTests.gaml','rejected_lane_choice',1,
            'RANR_REJECTED_LANE_CHOICE_PASS',parameters={'step':('FLOAT',dt),
            'fixture_output':('STRING',str(evidence/f'rejected_lane_{dt}.json')),
            'fixture_expect_safe':('BOOL',True)},seed=900101)
    for dt in (1,5,10,30,60):
        run_model('models/tests/RanrPhysicalClockNewActivityTests.gaml','physical_clock_new_activity',int(180/dt)+1,
            'RANR_PHYSICAL_CLOCK_NEW_ACTIVITY_PASS',parameters={'step':('FLOAT',dt),
            'fixture_output':('STRING',str(evidence/f'new_activity_{dt}.json'))},seed=900101)
    write_json(OUTPUT/'validation_progress.json',dict(source=frozen,completed_fixtures=0,
        registered_fixtures=len(requests),phase='native_fixtures',updated_at=time.time()))
    resources=ordered_map(execute_fixture,list(enumerate(requests)),workers)
    paired_hashes=None
    for fleet_output in fleet_outputs:
        current_hashes={name:digest(fleet_output/name) for name in ('initial_fleet.json','vehicle_traits.json','activity_plan.json','traffic_plan.json')}
        if paired_hashes is None:paired_hashes=current_hashes
        elif current_hashes!=paired_hashes:raise ValueError('Paired fleet/traits/activities changed across methods')
    # Explicit native catch proves the guard threw, did not return and retained
    # its previous physical clock. Launcher exit status is not a negative proof.
    negative=evidence/'negative_clock_guard.json'
    negative_resources=evidence/'negative_clock_guard.resources.json'
    negative_raw=evidence/'negative_clock_guard.native.json'
    console=native_run_model('models/tests/RanrChronologyZeroTests.gaml','ranr_chronology_zero',1,
        'RANR_CLOCK_GUARD_REJECTION_PASS',parameters={'fixture_mode':('STRING','clock_guard'),
            'fixture_output':('STRING',str(negative_raw))},resource_output=negative_resources)
    validate_clock_rejection(json.loads(negative_raw.read_text()),console)
    write_json(negative,dict(passed=True,source=provenance(),kind='expected_native_guard_rejection',
        expected_marker='RANR_STATION_SERVICE_CLOCK_REVERSED',console=console,
        dependencies=[reference(negative_resources),reference(negative_raw)]))
    write_json(ROOT.parent/'energy_regression.json',dict(passed=True,source=provenance(),
        kind='finite_native_energy_regression',registered_timesteps=[1,5,10,30,60],cases=25,
        scope='Finite native conservation/censoring/retry/transfer and chronology tests; not accuracy/model acceptance',
        dependencies=[*[resources[index] for index in energy_cases],reference(negative)],
        chronology_modes=list(modes),negative_clock_guard=reference(negative)))
    if provenance() != frozen:
        raise ValueError("GAMA source changed during validation; rerun validation")
    write_json(
        OUTPUT / "validation.json",
        {
            "passed": True,
            "objective_version": OBJECTIVE_VERSION,
            "objective_config_hash": OBJECTIVE_CONFIG_HASH,
            "source": frozen,
            "dependencies": resources,
            "port_capacity_checked": True,
            "reference_fixtures_checked": True,
            "compile_checked": compile_models,
            "unified_fleet_checked": True,
            "distributed_information_checked": True,
            "objective_checked": True,
            "energy_safety_checked": True,
            "mobility_retarget_checked": True,
            "soc_activity_demand_checked": True,
            "personal_distributions_checked": True,
            "paired_exogenous_traits_checked": True,
            "development_validation_passed": False,
        },
    )
    return


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Compatibility entry point for unified GAMA validation"
    )
    parser.add_argument("--suite", action="store_true")
    parser.add_argument("--skip-compile", action="store_true")
    parser.add_argument("--compile", action="store_true")
    parser.add_argument(
        "--gis", action="store_true", help="GIS is covered by the unified fleet fixture"
    )
    args = parser.parse_args()
    sys.argv = ["ranr", "validate"] + (["--compile"] if not args.skip_compile else [])
    from ranr.gama.cli import main

    main()
