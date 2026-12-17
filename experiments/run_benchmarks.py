#!/usr/bin/env python3
"""Unified benchmark experiment runner for RANR-AW, Nearest, and all verified external algorithms.

Hierarchical output layout:
  results/raw/<experiment_id>/<scenario>/<method>/<seed>/
Aggregated tables and paired statistical analyses:
  results/processed/<experiment_id>_summary.csv
  results/processed/<experiment_id>_stats.json
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from algorithms.adapters.registry import create_adapter
from algorithms.adapters.server import BenchmarkBridgeServer
from ranr.gama.headless import RunConfig, provenance, run as gama_run
from ranr.gama.v12_joint_training import independent_recompute_fitness
from ranr.paths import digest


def available_ram_gib() -> float:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / (1024.0 * 1024.0)
    except Exception:
        pass
    return 16.0


def wait_for_ram(min_gib: float, poll_s: int = 30) -> None:
    while available_ram_gib() < min_gib:
        print(f"[resource_guard] waiting: avail={available_ram_gib():.2f} GiB < {min_gib:.2f} GiB", flush=True)
        time.sleep(poll_s)


def ensure_certificates(data_root: Path, cert_dir: Path) -> dict[str, tuple[str, str]]:
    """Idempotently issue source-bound calibration import certificates over sealed V11 C0 calibrations."""
    prov = provenance()
    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    cal_dir = data_root / "ranr-v12-unified-20261209" / "official_calibration"
    cert_dir.mkdir(parents=True, exist_ok=True)
    out: dict[str, tuple[str, str]] = {}
    for mode in ("fixed_station", "mobile_robot"):
        old_cert = json.loads((cal_dir / f"v12_import_cert_{mode}_413b7a2224ff.json").read_text(encoding="utf-8"))
        cal_path = cal_dir / f"official_c0_calibration_{mode}_v12.json"
        if digest(cal_path) != old_cert["calibration_sha256"]:
            raise RuntimeError(f"Sealed calibration bytes changed for {mode}")
        cert_path = cert_dir / f"import_cert_{mode}.json"
        if cert_path.is_file():
            existing = json.loads(cert_path.read_text(encoding="utf-8"))
            if existing.get("passed") is True and existing.get("source") == prov and existing.get("calibration_sha256") == digest(cal_path):
                out[mode] = (str(cal_path), str(cert_path))
                continue
        cal = json.loads(cal_path.read_text(encoding="utf-8"))
        drift = sum(1 for k, v in cal["source"].get("gis", {}).items() if prov["gis"].get(k) != v)
        drift += len(set(prov["gis"]) ^ set(cal["source"].get("gis", {})))
        compat_path = cert_dir / f"physical_compat_{mode}.json"
        compat_path.write_text(json.dumps({
            "schema": "ranr-gama-physical-compat-v1",
            "status": "PASS" if drift == 0 else "FAIL",
            "commit": commit,
            "physical_and_gis_drift_count": drift,
            "scope": "Zero GIS/physical drift; opt-in external benchmark bridge does not modify RANR-AW, Nearest, or physics.",
        }, indent=2) + "\n", encoding="utf-8")
        audit_path = data_root / "ranr-v12-unified-20261209" / "PRETRAIN_DATASET_AUDIT.json"
        old_path = cal_dir / f"v12_import_cert_{mode}_413b7a2224ff.json"
        cert = {
            "kind": "v12_verified_v11_calibration_import_v1",
            "passed": drift == 0,
            "issued_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "charging_system_mode": mode,
            "v12_commit": commit,
            "source": prov,
            "v11_source": cal["source"],
            "calibration_path": str(cal_path),
            "calibration_sha256": digest(cal_path),
            "physical_invariant_verification": {"path": str(compat_path), "sha256": digest(compat_path)},
            "pretrain_dataset_audit": {"path": str(audit_path), "sha256": digest(audit_path)},
            "historical_certificate": {"path": str(old_path), "sha256": digest(old_path)},
            "reason": "Unified benchmark campaign over immutable sealed V11 C0 calibration.",
        }
        cert_path.write_text(json.dumps(cert, indent=2) + "\n", encoding="utf-8")
        out[mode] = (str(cal_path), str(cert_path))
    return out


def load_trained_ranr_theta(data_root: Path, mode: str) -> list[float]:
    """Load frozen V12 Separate-20p weights if available, else zero-init (uniform weights)."""
    fname = "FIXED_STATION_PARAMETERS.json" if mode == "fixed_station" else "MOBILE_ROBOT_PARAMETERS.json"
    path = data_root / "ranr-v12-unified-20261209" / "official_training" / f"separate_{mode}" / fname
    if path.is_file():
        doc = json.loads(path.read_text(encoding="utf-8"))
        params = doc.get("parameters")
        if isinstance(params, list) and len(params) == 20:
            return [float(x) for x in params]
    return [0.0] * 20


def extract_extra_raw_metrics(run_dir: Path, metrics: dict[str, Any]) -> dict[str, Any]:
    """Extract travel distance, travel time, peak queue length, and utilization directly from raw files."""
    mean_travel_min = float(metrics.get("mean_travel_min", 0.0))
    peak_queue_length = int(metrics.get("maximum_physical_queue_length", metrics.get("peak_queue", 0)))
    utilization = float(metrics.get("utilization", 0.0))
    # Mean travel distance (m) from raw events.csv across service_completed records
    ev_path = run_dir / "events.csv"
    dists: list[float] = []
    if ev_path.is_file():
        with ev_path.open("r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row.get("terminal_record") == "service_completed":
                    val = row.get("travel_m")
                    if val not in (None, ""):
                        dists.append(float(val))
    mean_travel_distance_m = float(np.mean(dists)) if dists else 0.0
    return {
        "mean_travel_min": round(mean_travel_min, 4),
        "mean_travel_distance_m": round(mean_travel_distance_m, 2),
        "peak_queue_length": peak_queue_length,
        "resource_utilization": round(utilization, 6),
    }


def run_single(
    exp_id: str,
    preset: dict[str, Any],
    scenario: str,
    case: str,
    method: str,
    method_spec: dict[str, Any],
    seed: int,
    certs: dict[str, tuple[str, str]],
    data_root: Path,
    checkpoint: str | None = None,
    use_trained_theta: bool = False,
) -> dict[str, Any]:
    if scenario not in method_spec["supported_modes"]:
        return {
            "experiment_id": exp_id, "scenario": scenario, "case": case, "method": method, "seed": seed,
            "status": "INCOMPATIBLE", "classification": method_spec["classification"],
            "note": f"{method} is scientifically incompatible with {scenario}",
        }

    run_dir = ROOT / "results" / "raw" / exp_id / scenario / method / f"seed_{seed}"
    rec_path = run_dir / "experiment_record.json"
    if rec_path.is_file():
        existing = json.loads(rec_path.read_text(encoding="utf-8"))
        if existing.get("status") == "COMPLETE" and existing.get("fitness_valid") is True:
            if "mean_travel_distance_m" not in existing and (run_dir / "metrics.json").is_file():
                raw_m = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
                existing.update(extract_extra_raw_metrics(run_dir, raw_m))
                rec_path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
            print(f"[reuse] {exp_id} | {scenario} | {method} | s{seed} J={existing['J']:.5f}", flush=True)
            return existing

    run_dir.parent.mkdir(parents=True, exist_ok=True)
    cal, cert = certs[scenario]
    base_kw: dict[str, Any] = dict(
        case=case,
        seed=seed,
        initial_hour=0.0,
        warmup_minutes=float(preset["warmup_minutes"]),
        measure_minutes=float(preset["measure_minutes"]),
        deadline_minutes=float(preset["deadline_minutes"]),
        coupled_physics=bool(preset["coupled_physics"]),
        physical_substep_seconds=float(preset["physical_substep_seconds"]),
        prediction_physical_clock=bool(preset["prediction_physical_clock"]),
        step_seconds=float(preset["step_seconds"]),
        samples=int(preset["samples"]),
        render=False,
        trace=False,
        development=True,
        calibrating=False,
        charging_system_mode=scenario,
        calibration=cal,
        calibration_import_certificate=cert,
        delay_minutes=5.0 if case in ("delayed", "combined") else 0.5,
        packet_loss=0.10 if case in ("delayed", "combined") else 0.0,
        duplicate_probability=0.05 if case in ("delayed", "combined") else 0.0,
        compliance=0.2 if case in ("low_compliance", "combined") else 0.8,
    )

    bridge: BenchmarkBridgeServer | None = None
    source_commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    classification = method_spec["classification"]
    theta = [0.0] * 20

    if method == "ranr_aw":
        theta = load_trained_ranr_theta(data_root, scenario) if use_trained_theta else [0.0] * 20
        cfg = RunConfig(
            method="RANR-AW", recommendation_method="RANR-AW", incremental_externality=True,
            p2p_protocol="delta_ttl", p2p_keyframe_every=6, state_mode="repaired",
            cost_mode="k0_linear", policy_mode="r2_exposure_argmin", use_nominal_prior=False,
            margin_delta=0.015, **base_kw,
        )
    elif method == "nearest":
        cfg = RunConfig(method="RANR-AW", recommendation_method="Shortest Path", incremental_externality=False, **base_kw)
    elif method_spec["kind"] == "external":
        akw = dict(method_spec.get("adapter_kwargs", {}))
        if checkpoint:
            akw["checkpoint_path"] = checkpoint
        elif method in ("master", "drl_evcs_dqn", "drl_evcs_ddqn", "drl_evcs_ppo"):
            default_ckpt = ROOT / "results" / "processed" / "checkpoints" / scenario / f"{method}.pt"
            if default_ckpt.is_file():
                akw["checkpoint_path"] = str(default_ckpt)
        if method in ("master", "semi_bandit", "drl_evcs_dqn", "drl_evcs_ddqn", "drl_evcs_ppo"):
            akw["seed"] = seed
        adapter = create_adapter(method, **akw)
        source_commit = adapter.source_commit
        classification = adapter.classification
        bridge = BenchmarkBridgeServer(adapter)
        url = bridge.start()
        cfg = RunConfig(
            method="RANR-AW", recommendation_method="RANR-AW", incremental_externality=False,
            eval_policy="external", external_endpoint=url, **base_kw,
        )
    else:
        raise ValueError(f"Unsupported method {method}")

    t0 = time.monotonic()
    try:
        metrics = gama_run(cfg, theta, run_dir, resume=(run_dir / "manifest.json").is_file())
        recomp = independent_recompute_fitness(run_dir, metrics)
        wall_s = round(time.monotonic() - t0, 2)
        decision_ms = (bridge.total_runtime_ms / max(1, bridge.decision_count)) if bridge else float(metrics.get("recommendation_latency_mean_ms", 0.0))
        extra = extract_extra_raw_metrics(run_dir, metrics)
        record = {
            "schema": "ranr-gama-benchmark-record-v1",
            "experiment_id": exp_id,
            "scenario": scenario,
            "case": case,
            "method": method,
            "classification": classification,
            "source_commit": source_commit,
            "seed": seed,
            "status": "COMPLETE",
            "fitness_valid": bool(metrics.get("fitness_valid")),
            "measurement_window_min": {
                "warmup": preset["warmup_minutes"],
                "measure": preset["measure_minutes"],
                "post": preset["deadline_minutes"],
                "total": preset["total_minutes"],
            },
            "wall_seconds": wall_s,
            "decision_mean_ms": round(decision_ms, 3),
            "decision_count": bridge.decision_count if bridge else int(metrics.get("recommendations", 0)),
            "J": round(float(recomp["operational_objective"]), 6),
            "fitness_vector": recomp["fitness_vector"],
            "mean_wait_min": round(float(recomp["mean_wait_min"]), 4),
            "p95_wait_min": round(float(recomp["p95_wait_min"]), 4),
            "mean_travel_min": extra["mean_travel_min"],
            "mean_travel_distance_m": extra["mean_travel_distance_m"],
            "mean_service_min": round(float(recomp["mean_completed_time_min"]), 4),
            "peak_queue_length": extra["peak_queue_length"],
            "peak_queue_pressure": round(float(recomp["queue_pressure"]), 6),
            "stranded_evs": int(recomp["stranded_vehicle_count"]),
            "resource_utilization": extra["resource_utilization"],
            "mobility_unserved": int(recomp["mobility_unserved_count"]),
            "not_on_time": int(recomp["not_on_time_count"]),
            "unmet_kwh": round(float(recomp["unmet_kwh"]), 6),
            "messages": int(metrics.get("messages", 0)),
            "raw_dir": str(run_dir),
        }
        rec_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        print(
            f"[done] {exp_id} | {scenario:13s} | {method:12s} | s{seed} "
            f"J={record['J']:.5f} wait={record['mean_wait_min']:.2f}m p95={record['p95_wait_min']:.2f}m "
            f"qp={record['peak_queue_pressure']:.4f} stranded={record['stranded_evs']} ({wall_s}s)",
            flush=True,
        )
        return record
    finally:
        if bridge is not None:
            bridge.stop()


def aggregate_and_stats(exp_id: str, records: list[dict[str, Any]]) -> None:
    proc = ROOT / "results" / "processed"
    proc.mkdir(parents=True, exist_ok=True)
    csv_path = proc / f"{exp_id}_summary.csv"
    fields = [
        "experiment_id", "scenario", "case", "method", "classification", "source_commit",
        "seed", "status", "fitness_valid", "J", "mean_wait_min", "p95_wait_min",
        "mean_travel_min", "mean_travel_distance_m", "mean_service_min",
        "peak_queue_length", "peak_queue_pressure", "stranded_evs",
        "resource_utilization", "messages", "decision_mean_ms", "wall_seconds",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for r in records:
            writer.writerow(r)

    # Paired statistical summary vs ranr_aw whenever >= 2 paired seeds exist
    valid = [r for r in records if r.get("status") == "COMPLETE" and r.get("fitness_valid")]
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in valid:
        grouped.setdefault((r["scenario"], r["method"]), []).append(r)

    summary: dict[str, Any] = {"experiment_id": exp_id, "groups": {}, "paired_vs_ranr_aw": []}
    for (sc, m), rows in sorted(grouped.items()):
        j_vals = np.array([r["J"] for r in rows], dtype=float)
        w_vals = np.array([r["mean_wait_min"] for r in rows], dtype=float)
        p95_vals = np.array([r["p95_wait_min"] for r in rows], dtype=float)
        n = len(rows)
        ci95 = float(stats.t.ppf(0.975, n - 1) * np.std(j_vals, ddof=1) / math.sqrt(n)) if n >= 2 else None
        summary["groups"][f"{sc}__{m}"] = {
            "n_seeds": n,
            "J_mean": float(np.mean(j_vals)),
            "J_std": float(np.std(j_vals, ddof=1)) if n >= 2 else 0.0,
            "J_ci95_halfwidth": ci95,
            "mean_wait_min": float(np.mean(w_vals)),
            "p95_wait_min": float(np.mean(p95_vals)),
            "classification": rows[0]["classification"],
        }

    for sc in sorted({r["scenario"] for r in valid}):
        ref_by_seed = {r["seed"]: r["J"] for r in valid if r["scenario"] == sc and r["method"] == "ranr_aw"}
        for m in sorted({r["method"] for r in valid if r["scenario"] == sc and r["method"] != "ranr_aw"}):
            cand_by_seed = {r["seed"]: r["J"] for r in valid if r["scenario"] == sc and r["method"] == m}
            common = sorted(set(ref_by_seed) & set(cand_by_seed))
            if len(common) >= 2:
                a = np.array([ref_by_seed[s] for s in common])
                b = np.array([cand_by_seed[s] for s in common])
                diff = b - a  # positive means ranr_aw has lower (better) J
                t_stat, p_val = stats.ttest_rel(b, a)
                sd = float(np.std(diff, ddof=1))
                cohen_dz = float(np.mean(diff) / sd) if sd > 1e-12 else 0.0
                summary["paired_vs_ranr_aw"].append({
                    "scenario": sc, "baseline": m, "n_paired": len(common),
                    "mean_J_ranr_aw": float(np.mean(a)), "mean_J_baseline": float(np.mean(b)),
                    "mean_improvement_J": float(np.mean(diff)),
                    "paired_t_p": float(p_val), "cohen_dz": cohen_dz,
                })
    (proc / f"{exp_id}_stats.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    cfg_doc = json.loads((ROOT / "configs" / "benchmarks.json").read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description="Shared GAMA benchmark experiment runner.")
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--preset", default="pilot_24h_fast", choices=list(cfg_doc["protocol"].keys()))
    parser.add_argument("--scenarios", nargs="+", default=["fixed_station"])
    parser.add_argument("--methods", nargs="+", default=["ranr_aw", "nearest", "cohda", "mgm"])
    parser.add_argument("--seeds", nargs="+", type=int, default=[930002])
    parser.add_argument("--case", default="normal")
    parser.add_argument("--data-root", default=os.environ.get("RANR_DATA_ROOT", str(ROOT / "results" / "raw")))
    parser.add_argument("--use-trained-theta", action="store_true")
    parser.add_argument("--min-ram-gib", type=float, default=cfg_doc["resource_guard"]["min_available_ram_gib"])
    parser.add_argument("--allow-heldout", action="store_true", help="Explicitly unlock protected held-out seeds.")
    args = parser.parse_args()

    protected = set(cfg_doc["seed_splits"]["heldout_protected"])
    if (set(args.seeds) & protected) and not args.allow_heldout:
        raise SystemExit(f"Protected held-out seeds {sorted(set(args.seeds) & protected)} require --allow-heldout after policy freeze.")

    os.environ.setdefault("RANR_JAVA_HEAP_MIB", str(cfg_doc["resource_guard"]["java_heap_mib"]))
    os.environ.setdefault("RANR_JAVA_GC", str(cfg_doc["resource_guard"]["java_gc"]))

    data_root = Path(args.data_root).resolve()
    certs = ensure_certificates(data_root, ROOT / "results" / "raw" / args.experiment_id / "_certs")
    preset = cfg_doc["protocol"][args.preset]

    records: list[dict[str, Any]] = []
    for scenario in args.scenarios:
        for seed in args.seeds:
            for method in args.methods:
                spec = cfg_doc["methods"][method]
                wait_for_ram(args.min_ram_gib, cfg_doc["resource_guard"]["poll_interval_seconds"])
                rec = run_single(
                    exp_id=args.experiment_id,
                    preset=preset,
                    scenario=scenario,
                    case=args.case,
                    method=method,
                    method_spec=spec,
                    seed=seed,
                    certs=certs,
                    data_root=data_root,
                    use_trained_theta=args.use_trained_theta,
                )
                records.append(rec)
                aggregate_and_stats(args.experiment_id, records)
    return 0


if __name__ == "__main__":
    sys.exit(main())
