#!/usr/bin/env python3
"""Migration/regression pilot: Fixed Station and Mobile Robot, Nearest and RANR-AW.

Runs the registered Phase-11 fast-fidelity cells (seed 930002, 360 + 720 + 360 min)
from a given source checkout, issues the source-bound calibration import
certificates that checkout requires, and compares every fitness component with
the recorded reference results.  The data root holds the historical V12 evidence
(default: <repo>/results/raw) so nothing depends on the original workspace.

  python experiments/pilot_equivalence.py --out DIR [--source CHECKOUT] [--cells mode:variant ...]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
V12 = "ranr-v12-unified-20261209"
MODES = ("fixed_station", "mobile_robot")
VARIANTS = {"V12_R2_Final": "RANR-AW", "Shortest_Path": "Nearest"}
SEED, CASE = 930002, "normal"


def sha(path):
    from ranr.paths import digest
    return digest(Path(path))


def issue_certificates(data: Path, out: Path, commit: str) -> dict:
    """Source-bound import certificates over the sealed V11 C0 calibrations (bytes verified, never altered)."""
    from ranr.gama.headless import provenance
    prov = provenance()
    cal_dir = data / V12 / "official_calibration"
    certs = out / "certs"
    certs.mkdir(parents=True, exist_ok=True)
    result = {}
    for mode in MODES:
        old_path = cal_dir / f"v12_import_cert_{mode}_413b7a2224ff.json"
        old = json.loads(old_path.read_text())
        cal_path = cal_dir / f"official_c0_calibration_{mode}_v12.json"
        require(sha(cal_path) == old["calibration_sha256"], f"calibration bytes changed: {mode}")
        cal = json.loads(cal_path.read_text())
        drift = sum(1 for k, v in cal["source"].get("gis", {}).items() if prov["gis"].get(k) != v)
        drift += len(set(prov["gis"]) ^ set(cal["source"].get("gis", {})))
        path = certs / f"import_cert_{mode}.json"
        if path.is_file():
            existing = json.loads(path.read_text())
            if existing.get("passed") is True and existing.get("source") == prov and existing.get("calibration_sha256") == sha(cal_path):
                result[mode] = (str(cal_path), str(path))
                continue
        compat = certs / f"physical_compat_{mode}.json"
        compat.write_text(json.dumps(dict(
            schema="ranr-gama-physical-compat-v1", status="PASS" if drift == 0 else "FAIL", commit=commit,
            physical_and_gis_drift_count=drift,
            scope="GIS file hashes compared with the sealed V11 calibration source; other changes are governed by the V12 receipts."),
            indent=1))
        audit = data / V12 / "PRETRAIN_DATASET_AUDIT.json"
        cert = dict(kind="v12_verified_v11_calibration_import_v1", passed=drift == 0, issued_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                    charging_system_mode=mode, v12_commit=commit, source=prov, v11_source=cal["source"],
                    calibration_path=str(cal_path), calibration_sha256=sha(cal_path),
                    physical_invariant_verification=dict(path=str(compat), sha256=sha(compat)),
                    pretrain_dataset_audit=dict(path=str(audit), sha256=sha(audit)),
                    historical_certificate=dict(path=str(old_path), sha256=sha(old_path)),
                    reason="Migration pilot; sealed calibration bytes unchanged.")
        path.write_text(json.dumps(cert, indent=1))
        result[mode] = (str(cal_path), str(path))
    return result


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def config(mode, variant, cal, cert):
    from ranr.gama.headless import RunConfig
    base = dict(case=CASE, seed=SEED, initial_hour=0.0, warmup_minutes=360.0, measure_minutes=720.0,
                deadline_minutes=360.0, coupled_physics=False, physical_substep_seconds=1.0,
                prediction_physical_clock=False, step_seconds=60.0, samples=32, render=False, trace=False,
                development=True, calibrating=False, charging_system_mode=mode, calibration=cal,
                calibration_import_certificate=cert, delay_minutes=0.5, packet_loss=0.0,
                duplicate_probability=0.0, compliance=0.8)
    if variant == "V12_R2_Final":
        return RunConfig(method="RANR-AW", recommendation_method="RANR-AW", incremental_externality=True,
                         p2p_protocol="delta_ttl", p2p_keyframe_every=6, state_mode="repaired", cost_mode="k0_linear",
                         policy_mode="r2_exposure_argmin", use_nominal_prior=False, margin_delta=0.015, **base)
    return RunConfig(method="RANR-AW", recommendation_method="Shortest Path", incremental_externality=False, **base)


def run_cell(job):
    from ranr.gama.headless import run
    from ranr.gama.v12_joint_training import independent_recompute_fitness
    mode, variant, certs, out = job
    folder = out / "raw" / f"{variant}__{mode}__{CASE}__s{SEED}"
    started = time.monotonic()
    metrics = run(config(mode, variant, *certs[mode]), [0.0] * 20, folder, resume=folder.exists())
    recomputed = independent_recompute_fitness(folder, metrics)
    return dict(mode=mode, variant=variant, method=VARIANTS[variant], seed=SEED, case=CASE,
                wall_seconds=round(time.monotonic() - started, 1), valid=bool(metrics.get("fitness_valid")),
                fitness_vector=recomputed["fitness_vector"], J=recomputed["operational_objective"],
                mean_wait_min=recomputed["mean_wait_min"], p95_wait_min=recomputed["p95_wait_min"],
                mean_completed_min=recomputed["mean_completed_time_min"], queue_pressure=recomputed["queue_pressure"],
                stranded=recomputed["stranded_vehicle_count"], messages=metrics.get("messages"))


def reference(data: Path) -> dict:
    document = json.loads((data / V12 / "results/phase11_gama_closed_loop_results.json").read_text())
    return {(e["mode"], e["variant"]): e for e in document["episodes"]
            if e["case"] == CASE and e["seed"] == SEED and e["variant"] in VARIANTS}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=str(HERE))
    parser.add_argument("--out", required=True)
    parser.add_argument("--data", default=str(HERE / "results/raw"))
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--cells", nargs="*", default=[f"{m}:{v}" for m in MODES for v in VARIANTS])
    args = parser.parse_args()
    source, out, data = Path(args.source).resolve(), Path(args.out).resolve(), Path(args.data).resolve()
    sys.path.insert(0, str(source / "src"))
    os.environ.setdefault("RANR_JAVA_HEAP_MIB", "2048")
    os.environ.setdefault("RANR_JAVA_GC", "serial")
    commit = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    certs = issue_certificates(data, out, commit)
    jobs = [(*cell.split(":"), certs, out) for cell in args.cells]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(run_cell, jobs))
    ref = reference(data)
    report = []
    for row in rows:
        expected = ref.get((row["mode"], row["variant"]))
        identical = bool(expected) and [round(x, 8) for x in row["fitness_vector"]] == [round(x, 8) for x in expected["fitness_vector"]]
        report.append(dict(row, reference_fitness_vector=expected and expected["fitness_vector"], identical_fitness=identical))
    (out / "pilot_equivalence.json").write_text(json.dumps(dict(source=str(source), commit=commit, rows=report), indent=1))
    print(json.dumps(report, indent=1))
    return 0 if all(r["valid"] and r["stranded"] == 0 for r in report) else 1


if __name__ == "__main__":
    sys.exit(main())
