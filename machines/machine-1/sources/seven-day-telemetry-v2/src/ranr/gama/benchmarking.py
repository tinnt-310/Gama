"""Actual GAMA performance/accuracy gates; no surrogate candidate evaluation."""

from __future__ import annotations
from .concurrency import ordered_map
from dataclasses import replace
from pathlib import Path
import csv
import math
import json
import time
import numpy as np
from ..paths import ROOT, write_json, digest
from .headless import RunConfig, METHODS, CASES, provenance, run
from .pipeline import benchmark_budget


def _probes(config: RunConfig, folder: Path, samples: int) -> dict:
    from .mc_probes import execute_probe
    if not isinstance(config, RunConfig):
        raise ValueError('Explicit RunConfig temporal/predictor identity required for MC probes')
    legacy=folder/f'probes_{samples}.csv'
    if legacy.exists():
        raise ValueError('Historical unbound MC CSV preserved; choose fresh output or explicit reviewed compatibility projection')
    return execute_probe(config, folder/f'probes_{samples}', samples)



THRESHOLDS = {"mean": 1.0, "p95": 5.0, "externality": 5.0}
PROBE_KEYS = {(method, str(sid), str(probe)) for method in METHODS[:3] for sid in range(11) for probe in range(5)}
FITNESS_TOLERANCES = [0.0, 0.01, 0.01, 0.1]


def probe_errors(observed, reference, factor=1.0):
    if set(observed) != PROBE_KEYS or set(reference) != PROBE_KEYS:
        raise ValueError("Missing, duplicate or unexpected prediction probe")
    by_method = {}
    for method in METHODS[:3]:
        keys = sorted(k for k in reference if k[0] == method)
        errors = []
        failed = []
        for key in keys:
            values = [observed[key][name] for name in THRESHOLDS] + [reference[key][name] for name in THRESHOLDS]
            if not all(math.isfinite(value) for value in values):
                raise ValueError("Nonfinite prediction probe")
            error = [abs(observed[key][name] - reference[key][name]) for name in THRESHOLDS]
            errors.append(error)
            if not all(value <= factor * tolerance for value, tolerance in zip(error, THRESHOLDS.values())):
                failed.append({"key": list(key), "absolute_errors": error})
        by_method[method] = {"pass_fraction": (len(keys)-len(failed))/len(keys),
                             "mean_absolute_errors": np.mean(errors, axis=0).tolist(),
                             "max_absolute_errors": np.max(errors, axis=0).tolist(),
                             "failed_probes": failed}
    return by_method


def estimator_accuracy(config, folder, *, before_probe=lambda:None):
    from .mc_probes import profile as probe_profile, reference as probe_reference
    def probes(samples):
        before_probe()
        return _probes(config,folder,samples)
    reference_samples = 1024
    while reference_samples <= 16384:
        low = probes(reference_samples)
        high = probes(reference_samples * 2)
        stability = probe_errors(low, high, 0.5)
        stable = all(row["pass_fraction"] >= .95 for row in stability.values())
        write_json(folder / "reference_stability.json", {"samples": reference_samples,
            "check_samples": reference_samples*2, "passed": stable, "methods": stability,
            "thresholds": {k:v/2 for k,v in THRESHOLDS.items()},
            "source":provenance(),"temporal_profile":probe_profile(config),
            "calibration_sha256":digest(Path(config.calibration)),
            "dependencies":[probe_reference(folder/f'probes_{n}'/'receipt.json') for n in (reference_samples,reference_samples*2)]})
        if stable: break
        reference_samples *= 2
    else:
        raise ValueError("GAMA Monte Carlo reference remains unstable")
    reference_samples *= 2
    reference_data = high
    accuracy = []
    for samples in [n for n in (32,64,128,256,512,1024,2048,4096,8192) if n < reference_samples]:
        by_method = probe_errors(probes(samples), reference_data)
        accuracy.append({"samples": samples, "methods": by_method})
        write_json(folder / "accuracy.json", accuracy)
        if all(row["pass_fraction"] >= .95 for row in by_method.values()):
            return {"selected_samples": samples, "reference_samples": reference_samples}
    raise ValueError("GAMA estimator accuracy gate failed; extend samples/reference")


def physical_comparison(result, ref):
    reasons = []
    for name, tolerance in (("mean_travel_min",1), ("mean_wait_min",1), ("p95_wait_min",5)):
        a, b = result.get(name), ref.get(name)
        if a is None or b is None:
            reasons.append(name + ": insufficient observations")
        elif not math.isfinite(a) or not math.isfinite(b) or abs(a-b) > tolerance:
            reasons.append(name + ": accuracy tolerance exceeded")
    for name in ("waiting_sample_count", "measurement_intent_count"):
        if min(result.get(name,0),ref.get(name,0)) <= 0:
            reasons.append(name + ": insufficient observations")
    if min(result.get("measurement_intent_count",0),ref.get("measurement_intent_count",0)) > 0:
        a = result["objective_components"]["conditional_success_rate"]
        b = ref["objective_components"]["conditional_success_rate"]
        if a is None or b is None or abs(a-b) > .01: reasons.append("intent success fraction")
    for i, tolerance in enumerate(FITNESS_TOLERANCES):
        if abs(result["fitness_vector"][i]-ref["fitness_vector"][i]) > tolerance:
            reasons.append("fitness priority " + str(i+1))
    if abs(result["operational_objective"]-ref["operational_objective"]) > .01*max(abs(ref["operational_objective"]),1e-9):
        reasons.append("operational objective")
    return {"passed": not reasons, "reasons": reasons}


def physical_accuracy(config, folder, workers=2, check=lambda:None):
    from .concurrency import ordered_map
    probe=replace(config,development=True,initial_hour=6.0,warmup_minutes=10,measure_minutes=180,trace=False)
    def evaluate(task):
        method,step=task
        target=(folder/'physical_reference'/method if step==1 else folder/'physical_steps'/str(step)/method)
        check()
        return run(replace(probe,method=method,seed=900101,case='burst',step_seconds=step),
            [0.]*(4 if method=='Fixed-Weights' else 20),target,resume=target.exists())
    refs=dict(zip(METHODS,ordered_map(evaluate,[(m,1) for m in METHODS],workers,check)))
    physical={}
    for step in (5,10,30,60):
        values=ordered_map(evaluate,[(m,step) for m in METHODS],workers,check)
        details={m:{**physical_comparison(v,refs[m]),'metrics':v} for m,v in zip(METHODS,values)}
        physical[str(step)]={'passed':all(x['passed'] for x in details.values()),'methods':details}
        write_json(folder/'physical_steps.json',physical)
    if not physical['60']['passed']:
        raise ValueError('Registered 60-second physical step failed or probe lacks observations')


def concurrency_config(locked, index):
    """Same complete calibrated workload, with all methods and scenarios covered."""
    return replace(locked, seed=900301+index//len(METHODS),
        method=METHODS[index%len(METHODS)], case=CASES[(index//len(METHODS))%len(CASES)])


def timed_run(config, parameters, target, folder, source):
    """Measure the complete production result boundary, including strict F04.

    Cached results retain their original measured duration. Per-job records
    remain outside sealed results and are also collected for throughput jobs.
    """
    from .evidence import reference
    timing=folder.parent/'performance_timings'/target.relative_to(folder)/'timing.json'
    previous=json.loads(timing.read_text()) if timing.exists() else None
    if target.exists() and previous is None:
        raise ValueError('Sealed benchmark result lacks original full native/F04 timing')
    start=time.perf_counter()
    metrics=run(config,parameters,target,resume=target.exists())
    elapsed=time.perf_counter()-start
    identity=dict(source=source,manifest=reference(target/'manifest.json'),
        boundary=reference(ROOT/'src/ranr/gama/headless.py'),
        reviewer=reference(target/'fitness_validation.json'))
    if previous is not None:
        if previous['identity']!=identity or previous.get('fresh_native_timing') is not True:
            raise ValueError('Benchmark timing identity changed')
        elapsed=previous['strict_total_wall_seconds']
    else:
        write_json(timing,dict(kind='strict_native_performance_timing',identity=identity,
            fresh_native_timing=True,strict_total_wall_seconds=elapsed,
            native_reported_wall_seconds=metrics['wall_seconds']))
    if not math.isfinite(elapsed) or elapsed<=0:raise ValueError('Nonpositive native timing')
    return {**metrics,'wall_seconds':elapsed}


def benchmark(config: RunConfig, folder: Path, worker_options: list[int], hours: float, stage="all", *,
              standing_authority=None, fixed_step_energy=None, before_launch=lambda:None,
              research_accuracy=False, fixed_step_compatibility=None):
    from .evidence import read_evidence, reference
    if stage not in {"all","accuracy","performance"}: raise ValueError("Unknown benchmark stage")
    authority=None
    if standing_authority is not None:
        from .standing_authority import bind_authority
        authority=bind_authority(standing_authority)
    if not worker_options or any(type(w) is not int or w < 1 for w in worker_options) or not math.isfinite(hours) or hours <= 0 or (authority is None and hours > 72):
        raise ValueError("Positive workers and a training allowance of at most 72 hours required")
    if type(research_accuracy) is not bool:
        raise ValueError('Explicit boolean research accuracy mode required')
    if research_accuracy:
        if stage != 'accuracy' or not config.development or config.calibrating or authority is None:
            raise ValueError('Research accuracy requires accuracy-only development mode and active standing authority')
        from .research_accuracy import verify_matched_train_calibration
        matched_calibration=verify_matched_train_calibration(config)
    elif config.development or config.calibrating:
        raise ValueError("Official benchmark needs GAMA train calibration")
    if fixed_step_compatibility is not None and not research_accuracy:
        raise ValueError('Pre-freeze physical compatibility is research accuracy only')
    from .evidence import verify_native
    native_path=ROOT / 'outputs/gama_ranr/validation.json'
    if fixed_step_compatibility is None:
        validation = verify_native(native_path)
    else:
        from .scoped_evidence import verify_compatibility
        from .fixed_step import temporal_profile
        compatibility=verify_compatibility(fixed_step_compatibility)
        if compatibility['temporal_profile'] != temporal_profile(config):
            raise ValueError('Research physical compatibility temporal profile differs')
        # The adapter already recomputes immutable raw evidence/projections.
        # Its v5 load binding is not transferred to the new calibration: the
        # candidate's three matched collections were independently checked.
        from .evidence import verify_reference
        native_path=verify_reference(compatibility['inputs']['finite_native'])
        validation=json.loads(native_path.read_text())
    if not validation.get("compile_checked") or not validation.get("unified_fleet_checked"):
        raise ValueError("Validate frozen GAMA source before benchmark")
    source = provenance()
    folder.mkdir(parents=True, exist_ok=True)
    registration = {"source": source, "calibration_sha256": digest(Path(config.calibration)),
                    "config": config.__dict__, "hours": hours, "worker_options": worker_options}
    if authority is not None:
        from .fixed_step import verify_fixed_step_physics, CROSS_TIMESTEP_EQUIVALENCE
        if fixed_step_compatibility is None:
            if fixed_step_energy is None:raise ValueError('Selected-step native energy/physics evidence required with standing authority')
            energy=read_evidence(fixed_step_energy)
            within_step=verify_fixed_step_physics(config,validation,energy)
            physical_dependencies=[reference(native_path),reference(fixed_step_energy)]
            registration.update(fixed_step_energy=reference(fixed_step_energy))
        else:
            within_step=compatibility['finite_physics']
            physical_dependencies=[reference(fixed_step_compatibility)]
            registration.update(fixed_step_compatibility=reference(fixed_step_compatibility))
        registration.update(standing_authority=authority,
            within_step_physics=within_step,cross_timestep_equivalence=CROSS_TIMESTEP_EQUIVALENCE)
    if research_accuracy:
        registration.update(research_accuracy=True,matched_train_calibration=matched_calibration,
                            MODEL=False,official_training=False)
    # Each stage has its own immutable registration: accuracy chooses samples;
    # performance accepts exactly that locked configuration after design freeze.
    reg_path = folder / ("accuracy_registration.json" if stage != "performance" else "performance_registration.json")
    if reg_path.exists():
        previous = json.loads(reg_path.read_text())
        if any(previous.get(k) != v for k,v in registration.items()): raise ValueError("Existing benchmark registration changed")
    write_json(reg_path, {**registration, "status": "running"})
    if stage in {"all","accuracy"}:
        def admit_probe():
            if authority is not None:
                from .standing_authority import verify_authority
                verify_authority(authority)
            before_launch()
        accuracy = estimator_accuracy(config, folder, before_probe=admit_probe)
        locked = replace(config,samples=accuracy["selected_samples"])
        physical_dependencies=[] if authority is None else physical_dependencies
        if authority is None:
            physical_accuracy(locked,folder)
            physical_dependencies=[reference(folder/'physical_steps.json')]+[reference(path) for directory in ('physical_reference','physical_steps') for path in sorted((folder/directory).rglob('manifest.json'))]
        # With standing authority, source-bound selected-step evidence was
        # verified before dispatch instead of the retired cross-step comparison.
        from .mc_probes import profile as probe_profile
        gate = {"passed":True,"source":source,"temporal_profile":probe_profile(locked),**accuracy,"locked_config":locked.__dict__,
                "calibration_sha256":digest(Path(config.calibration)), "thresholds":THRESHOLDS,
                "fitness_tolerances":FITNESS_TOLERANCES,
                "dependencies":[reference(folder/name) for name in ("accuracy.json","reference_stability.json")]
                    + [reference(path) for path in sorted(folder.glob("probes_*/receipt.json"))]
                    + physical_dependencies}
        if research_accuracy:
            gate.update(kind='research_mc_accuracy_prerequisite',research_accuracy=True,
                        matched_train_calibration=matched_calibration,standing_authority=authority,
                        MODEL=False,official_training=False)
            gate['dependencies'].extend([authority,*matched_calibration['dependencies']])
        if provenance()!=source: raise ValueError("Source changed during accuracy benchmark")
        write_json(reg_path,{**registration,"status":"complete","passed":True})
        if research_accuracy:
            gate['dependencies'].append(reference(reg_path))
        write_json(folder/"accuracy_gate.json",gate)
        write_json(folder/"accuracy_config.json",locked.__dict__)
        if stage=="accuracy": return gate
    else:
        accuracy = read_evidence(folder/"accuracy_gate.json")
        if accuracy["locked_config"]!=config.__dict__ or accuracy["calibration_sha256"]!=digest(Path(config.calibration)):
            raise ValueError("Performance differs from accuracy-locked configuration")
        from .mc_probes import verify_accuracy_cache
        verify_accuracy_cache(config,folder)
        locked = config
    from .design import validate_freeze
    validate_freeze(ROOT / "outputs/gama_ranr/design_freeze.json", locked)
    candidate = {}
    long = {}
    performance = []
    for method in METHODS:
        theta = [0.0] * (4 if method == "Fixed-Weights" else 20)
        for horizon in ["registered"]:
            timings = []
            for case in CASES:
                repetitions = []
                for replicate in range(3):
                    c = replace(
                        locked, method=method, case=case, seed=900201 + replicate
                    )
                    if horizon == "long":
                        c = replace(c, warmup_minutes=360, measure_minutes=3600)
                    target = (
                        folder
                        / "performance"
                        / horizon
                        / method
                        / case
                        / str(replicate)
                    )
                    before_launch()
                    metrics = timed_run(c, theta, target, folder, source)
                    repetitions.append(metrics["wall_seconds"])
                    performance.append(
                        {
                            "method": method,
                            "horizon": horizon,
                            "case": case,
                            "replicate": replicate,
                            **metrics,
                        }
                    )
                    write_json(folder / "performance.json", performance)
                timings.append(float(np.percentile(repetitions, 95)))
            # Sum observed scenario P95 values, including JVM launches and settlement.
            candidate[method] = long[method] = sum(timings)
    available_kib = next(
        int(line.split()[1])
        for line in Path("/proc/meminfo").read_text().splitlines()
        if line.startswith("MemAvailable:")
    )
    peak = max(r["max_rss_kib"] for r in performance)
    concurrency = []
    grid_size = len(METHODS)*len(CASES)
    # Two complete method/scenario grids satisfy the registered >=24-job
    # representativeness guard; neither scientific fidelity nor gates change.
    batch_size = grid_size*math.ceil(max(24,grid_size,max(worker_options))/grid_size)
    for workers in sorted(set([1, *worker_options])):
        if workers < 1 or workers * peak > available_kib * 0.7:
            continue
        measurement = folder / "concurrency" / str(workers) / "measurement.json"
        if measurement.exists():
            concurrency.append(json.loads(measurement.read_text()))
            continue
        # An interrupted batch without a timing record starts a fresh attempt.
        # Cached results must never count as fresh GAMA throughput.
        attempt = folder / "concurrency" / str(workers) / str(time.time_ns())
        start = time.perf_counter()

        def work(i):
            c = concurrency_config(locked,i)
            return timed_run(c, [0.0] * (4 if c.method == "Fixed-Weights" else 20),
                attempt / str(i), folder, source)

        rows = ordered_map(work,range(batch_size),workers,before_launch,standing_authority=authority)
        elapsed = time.perf_counter() - start
        record = {
            "workers": workers,
            "jobs": batch_size,
            "wall_seconds": elapsed,
            "throughput": batch_size / elapsed,
            "max_rss_kib": workers * max(r["max_rss_kib"] for r in rows),
            "attempt": str(attempt.resolve()),
            "profile": "complete_registered_training_workload",
            "configs": [concurrency_config(locked,i).__dict__ for i in range(batch_size)],
            "manifests": [reference(attempt/str(i)/'manifest.json') for i in range(batch_size)],
        }
        write_json(measurement, record)
        concurrency.append(record)
    if not concurrency or not any(r["workers"] == 1 for r in concurrency):
        raise ValueError("No feasible GAMA worker configuration")
    best = max(concurrency, key=lambda x: x["throughput"])
    workers = best["workers"]
    baseline = next(r["throughput"] for r in concurrency if r["workers"] == 1)
    speedup = min(workers, best["throughput"] / baseline)
    budget = benchmark_budget(candidate, long, workers, hours, parallel_speedup=speedup,standing_authority=authority)
    budget.update(
        source=source,
        accuracy_passed=True,
        validation_passed=True,
        scenarios=locked.samples,
        step_seconds=locked.step_seconds,
        concurrency=concurrency,
        reference_samples=accuracy["reference_samples"],
        locked_config=locked.__dict__,
    )
    if provenance() != source:
        raise ValueError("GAMA source changed during benchmark")
    write_json(reg_path, {**registration, "status": "complete", "passed": budget["passed"]})
    budget.update(training_only=True, accuracy_evidence=reference(folder / "accuracy_gate.json"), budget_schema=2,
        dependencies=[reference(reg_path), reference(folder/"accuracy_gate.json"),
                      reference(ROOT/"outputs/gama_ranr/design_freeze.json"),
                      *[reference(p) for p in sorted((folder/"performance").rglob("manifest.json"))],
                      *[reference(folder/"concurrency"/str(row["workers"])/"measurement.json") for row in concurrency]])
    write_json(folder / "budget.json", budget)
    write_json(
        folder / "registration.json",
        {**registration, "status": "complete", "passed": budget["passed"]},
    )
    write_json(folder / "locked_config.json", locked.__dict__)
    return budget
