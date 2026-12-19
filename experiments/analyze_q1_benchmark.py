#!/usr/bin/env python3
"""Unified 8-category raw metric extractor, fidelity auditor, statistical analyzer, and Table A-E generator.

Strictly extracts all metrics from raw completed simulation outputs (metrics.json, intent_outcomes.json,
events.csv, queue_history.json, robot_ledger.json, launch.resources.json, effective_runtime_config.json)
without re-running completed episodes and without mixing Fast Screening vs. Reference Fidelity.
"""
from __future__ import annotations

import csv
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from scipy import stats

GAMA_ROOT = Path("/home/tinnt/Gama")
V12_GAMA = GAMA_ROOT / "results/raw/ranr-v12-unified-20261209"
V12_VINUNI = Path("/home/tinnt/Vinuni/research/ranr-v12-unified-20261209")
OUT_PROC = GAMA_ROOT / "results/processed"


def _f(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        x = float(val)
        return x if math.isfinite(x) else None
    except Exception:
        return None


def _r(val: float | None, nd: int = 4) -> float | None:
    return None if val is None else round(float(val), nd)


def holm_bonferroni(p_values: list[float]) -> list[float]:
    """Step-down Holm-Bonferroni family-wise error rate adjustment."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda t: t[1])
    adjusted = [1.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        val = min(1.0, p * (m - rank))
        running_max = max(running_max, val)
        adjusted[orig_idx] = running_max
    return adjusted


def required_paired_n(effect_dz: float, alpha: float = 0.05, power: float = 0.80) -> int | None:
    """Two-sided paired t-test sample size approximation for desired power."""
    dz = abs(float(effect_dz))
    if dz < 1e-6:
        return None
    z_a = stats.norm.ppf(1.0 - alpha / 2.0)
    z_b = stats.norm.ppf(power)
    # Standard paired t-test iterative refinement
    n = max(3, int(math.ceil(((z_a + z_b) / dz) ** 2 + (z_a**2) / 2.0)))
    for _ in range(5):
        t_crit = stats.t.ppf(1.0 - alpha / 2.0, df=max(1, n - 1))
        t_pow = stats.t.ppf(power, df=max(1, n - 1))
        n = max(3, int(math.ceil(((t_crit + t_pow) / dz) ** 2)))
    return n


def extract_episode_8cat(
    ep_dir: Path,
    campaign: str,
    label: str,
    classification: str = "",
) -> dict[str, Any] | None:
    """Extract all 8 metric categories (A-H) strictly from raw files in `ep_dir`."""
    m_path = ep_dir / "metrics.json"
    c_path = ep_dir / "completion.json"
    if not m_path.is_file() or not c_path.is_file():
        return None

    m = json.loads(m_path.read_text(encoding="utf-8"))
    if not m.get("fitness_valid", False):
        return None

    cfg = json.loads((ep_dir / "configuration.json").read_text(encoding="utf-8")) if (ep_dir / "configuration.json").is_file() else {}
    eff = json.loads((ep_dir / "effective_runtime_config.json").read_text(encoding="utf-8")) if (ep_dir / "effective_runtime_config.json").is_file() else {}
    rec = json.loads((ep_dir / "experiment_record.json").read_text(encoding="utf-8")) if (ep_dir / "experiment_record.json").is_file() else {}
    res = json.loads((ep_dir / "launch.resources.json").read_text(encoding="utf-8")) if (ep_dir / "launch.resources.json").is_file() else {}

    mode = str(cfg.get("charging_system_mode") or rec.get("scenario") or ("mobile_robot" if (ep_dir / "robot_ledger.json").is_file() else "fixed_station"))
    case = str(m.get("case") or cfg.get("case") or rec.get("case") or "normal")
    seed = int(round(float(m.get("seed") or cfg.get("seed") or rec.get("seed") or 0)))
    coupled = bool(eff.get("coupled_physics", cfg.get("coupled_physics", False)))
    substep_s = float(eff.get("physical_substep_seconds", cfg.get("physical_substep_seconds", 1.0)))
    pred_clock = bool(eff.get("prediction_physical_clock", cfg.get("prediction_physical_clock", False)))
    step_s = float(eff.get("step_seconds", cfg.get("step_seconds", 60.0)))
    fidelity_class = "reference_coupled_1s" if (coupled and pred_clock) else "fast_uncoupled_60s"
    warmup_m = float(cfg.get("warmup_minutes", 360.0))
    measure_m = float(cfg.get("measure_minutes", 720.0))
    deadline_m = float(cfg.get("deadline_minutes", 360.0))

    # Category A & B & C & D from intent_outcomes.json
    io_path = ep_dir / "intent_outcomes.json"
    waits, travels, charges, comps = [], [], [], []
    ev_delivered_kwh, ev_requested_kwh, ev_grid_kwh, ev_loss_kwh = 0.0, 0.0, 0.0, 0.0
    measured_n, completed_n = 0, 0
    if io_path.is_file():
        io = json.loads(io_path.read_text(encoding="utf-8"))
        for x in io:
            if not x.get("measured"):
                continue
            measured_n += 1
            ev_requested_kwh += float(x.get("requested_kwh") or 0.0)
            ev_delivered_kwh += float(x.get("delivered_kwh") or 0.0)
            ev_grid_kwh += float(x.get("grid_kwh") or 0.0)
            ev_loss_kwh += float(x.get("charging_loss_kwh") or 0.0)
            if x.get("energy_complete"):
                completed_n += 1
                waits.append(float(x.get("waiting_min") or 0.0))
                travels.append(float(x.get("travel_min") or 0.0))
                charges.append(float(x.get("charging_min") or 0.0))
                comps.append(float(x.get("completion_time_min") or x.get("service_time_min") or 0.0))

    # Category B: exact EV travel distance (km) from events.csv
    ev_path = ep_dir / "events.csv"
    ev_dists_m: list[float] = []
    if ev_path.is_file():
        with ev_path.open("r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row.get("terminal_record") == "service_completed":
                    dval = _f(row.get("travel_m"))
                    if dval is not None:
                        ev_dists_m.append(dval)
    total_ev_dist_km = sum(ev_dists_m) / 1000.0 if ev_dists_m else None
    mean_ev_dist_km = (float(np.mean(ev_dists_m)) / 1000.0) if ev_dists_m else None

    # Category B, C, E (Mobile Robot specifics from robot_ledger.json; strictly N/A for fixed_station)
    robot_dist_km = None
    robot_move_kwh = None
    robot_dock_grid_kwh = None
    robot_batt_delta_kwh = None
    robot_util = None
    dock_util = None
    rl_path = ep_dir / "robot_ledger.json"
    if mode == "mobile_robot" and rl_path.is_file():
        rl = json.loads(rl_path.read_text(encoding="utf-8"))
        tot_move_m, tot_move_kwh, tot_dock_grid, tot_init_kwh, tot_final_kwh = 0.0, 0.0, 0.0, 0.0, 0.0
        tot_busy_s, tot_rob_s, tot_rech_s, tot_dock_cap_s = 0.0, 0.0, 0.0, 0.0
        for st in rl:
            st_obj = st.get("state", {})
            st_cfg = st_obj.get("config", {})
            clock_s = float(st_obj.get("clock") or ((warmup_m + measure_m + deadline_m) * 60.0))
            tot_move_m += float(st_obj.get("movement_m") or 0.0)
            tot_move_kwh += float(st_obj.get("movement_kwh") or 0.0)
            tot_dock_grid += float(st_obj.get("grid_kwh") or 0.0)
            tot_init_kwh += float(st_obj.get("initial_kwh") or 0.0)
            robots = st_obj.get("robots", [])
            for rb in robots:
                tot_final_kwh += float(rb.get("energy") or 0.0)
                tot_busy_s += float(rb.get("lifetime_service_seconds") or rb.get("service_seconds") or 0.0)
                tot_busy_s += float(rb.get("lifetime_travel_seconds") or rb.get("travel_seconds") or 0.0)
                rech = float(rb.get("lifetime_recharge_seconds") or rb.get("recharge_seconds") or 0.0)
                tot_busy_s += rech
                tot_rech_s += rech
                tot_rob_s += clock_s
            tot_dock_cap_s += float(st_cfg.get("docks", 0)) * clock_s
        robot_dist_km = tot_move_m / 1000.0
        robot_move_kwh = tot_move_kwh
        robot_dock_grid_kwh = tot_dock_grid
        robot_batt_delta_kwh = tot_final_kwh - tot_init_kwh  # negative = net battery depletion
        robot_util = (tot_busy_s / tot_rob_s) if tot_rob_s > 0 else None
        dock_util = (tot_rech_s / tot_dock_cap_s) if tot_dock_cap_s > 0 else None

    # Category E: physical congestion duration (minutes with max queue > 0 in measurement window)
    qh_path = ep_dir / "queue_history.json"
    cong_dur_min = None
    if qh_path.is_file():
        qh = json.loads(qh_path.read_text(encoding="utf-8"))
        if qh:
            cong_dur_min = float(sum(1 for row in qh if int(row.get("peak", 0)) > 0)) * (step_s / 60.0)

    # Category F: Prediction quality (N/A if no predictions performed)
    pred_cnt = int(m.get("prediction_completed_count") or 0)
    has_pred = pred_cnt > 0 and float(m.get("prediction_ms") or 0.0) > 0.0
    pred_mae = _f(m.get("prediction_completed_mae_min")) if has_pred else None
    pred_bias = _f(m.get("prediction_completed_bias_min")) if has_pred else None
    pred_p95_cov = _f(m.get("prediction_p95_coverage")) if has_pred else None

    # Category G: Computational efficiency
    wall_s = _f(rec.get("wall_seconds")) or _f(m.get("wall_seconds"))
    cpu_s = _f(m.get("cpu_seconds"))
    if cpu_s is None and res:
        cpu_s = float(res.get("user_seconds", 0.0)) + float(res.get("system_seconds", 0.0))
    peak_ram_mib = None
    rss_kib = _f(res.get("max_rss_kib")) or _f(m.get("max_rss_kib"))
    if rss_kib is not None:
        peak_ram_mib = rss_kib / 1024.0
    dec_lat_mean_ms = _f(rec.get("decision_mean_ms")) if rec.get("decision_mean_ms") not in (None, 0, 0.0) else _f(m.get("recommendation_latency_mean_ms"))
    dec_lat_p95_ms = _f(m.get("recommendation_latency_p95_ms"))
    dec_lat_p99_ms = _f(m.get("recommendation_latency_p99_ms"))
    pred_ms = _f(m.get("prediction_ms"))
    des_ms = _f(m.get("paired_schedule_ms"))
    rec_cnt = int(rec.get("decision_count") or m.get("recommended_count") or len(waits))
    throughput_rps = (1000.0 / dec_lat_mean_ms) if (dec_lat_mean_ms and dec_lat_mean_ms > 0) else None

    # Category H: Communication efficiency (N/A if method uses zero P2P messages, e.g. Nearest/Random)
    msgs = int(m.get("messages") or 0)
    comm_bytes = float(m.get("communication_bytes") or 0.0)
    uses_comm = msgs > 0 and label not in ("nearest", "nearest_v12_1", "Nearest", "Shortest_Path", "random_feasible")
    comm_mb = (comm_bytes / 1e6) if uses_comm else None
    bytes_per_msg = (comm_bytes / msgs) if uses_comm else None
    bytes_per_rec = (comm_bytes / max(1, rec_cnt)) if uses_comm else None
    info_age_min = _f(m.get("received_information_age_min")) if uses_comm else None
    p2p_recov = int(m.get("p2p_recovery_broadcasts") or 0) if uses_comm else None
    p2p_gaps = int(m.get("p2p_gap_count") or 0) if uses_comm else None

    # Energy efficiency: delivered / (grid_energy - net_robot_battery_delta) when mobile_robot
    total_delivered = float(m.get("intent_delivered_kwh") or m.get("delivered_kwh") or ev_delivered_kwh)
    if mode == "mobile_robot" and robot_dock_grid_kwh is not None and robot_batt_delta_kwh is not None:
        net_system_input_kwh = robot_dock_grid_kwh - robot_batt_delta_kwh  # energy drawn from grid + battery drawdown
        sys_energy_eff = (total_delivered / net_system_input_kwh) if net_system_input_kwh > 1e-6 else None
    elif ev_grid_kwh > 1e-6:
        sys_energy_eff = total_delivered / ev_grid_kwh
    else:
        sys_energy_eff = None

    return {
        "campaign": campaign,
        "fidelity_class": fidelity_class,
        "coupled_physics": coupled,
        "substep_s": substep_s,
        "prediction_physical_clock": pred_clock,
        "mode": mode,
        "case": case,
        "seed": seed,
        "measure_min": measure_m,
        "label": label,
        "classification": classification or rec.get("classification") or "Native",
        # A. Time Efficiency
        "mean_wait_min": _r(_f(m.get("mean_wait_min")) if m.get("mean_wait_min") is not None else (float(np.mean(waits)) if waits else None)),
        "median_wait_min": _r(float(np.median(waits)) if waits else None),
        "p95_wait_min": _r(_f(m.get("p95_wait_min")) if m.get("p95_wait_min") is not None else (float(np.percentile(waits, 95)) if waits else None)),
        "p99_wait_min": _r(float(np.percentile(waits, 99)) if waits else None),
        "mean_travel_min": _r(_f(m.get("mean_travel_min")) if m.get("mean_travel_min") is not None else (float(np.mean(travels)) if travels else None)),
        "mean_charge_min": _r(_f(m.get("mean_charging_min")) if m.get("mean_charging_min") is not None else (float(np.mean(charges)) if charges else None)),
        "mean_completion_min": _r(_f(m.get("mean_completed_time_min")) if m.get("mean_completed_time_min") is not None else (float(np.mean(comps)) if comps else None)),
        # B. Distance Efficiency
        "total_ev_dist_km": _r(total_ev_dist_km, 2),
        "mean_ev_dist_km": _r(mean_ev_dist_km, 4),
        "robot_dist_km": _r(robot_dist_km, 4),
        # C. Energy Efficiency
        "delivered_kwh": _r(total_delivered, 2),
        "grid_kwh": _r(robot_dock_grid_kwh if mode == "mobile_robot" else (ev_grid_kwh if ev_grid_kwh > 0 else None), 2),
        "charging_loss_kwh": _r(ev_loss_kwh if ev_loss_kwh > 0 else None, 2),
        "robot_move_kwh": _r(robot_move_kwh, 4),
        "robot_batt_delta_kwh": _r(robot_batt_delta_kwh, 2),
        "unmet_kwh": _r(_f(m.get("unmet_kwh")), 4),
        "system_energy_efficiency": _r(sys_energy_eff, 4),
        # D. Service Quality
        "measured_intents": measured_n or int(m.get("measurement_intent_count") or 0),
        "completed_intents": completed_n or int(m.get("completed_intent_count") or 0),
        "success_rate_pct": _r(100.0 * completed_n / measured_n, 2) if measured_n > 0 else _r(_f(m.get("conditional_success_rate")), 2),
        "stranded_evs": int(m.get("stranded_vehicle_count") or 0),
        "mobility_unserved": int(m.get("mobility_unserved_count") or 0),
        "not_on_time": int(m.get("not_on_time_count") or 0),
        # E. System Efficiency
        "J": _r(_f(m.get("operational_objective")), 6),
        "queue_pressure": _r(_f(m.get("queue_pressure")), 6),
        "load_balance_cv": _r(_f(m.get("load_balance_cv")), 4),
        "peak_queue_len": int(m.get("maximum_physical_queue_length") or m.get("peak_queue") or 0),
        "congestion_dur_min": _r(cong_dur_min, 1),
        "station_utilization": _r(_f(m.get("utilization")), 4),
        "robot_utilization": _r(robot_util, 4),
        "dock_utilization": _r(dock_util, 4),
        # F. Prediction Quality
        "pred_mae_min": _r(pred_mae, 4),
        "pred_bias_min": _r(pred_bias, 4),
        "pred_p95_cov": _r(pred_p95_cov, 4),
        # G. Computational Efficiency
        "decision_mean_ms": _r(dec_lat_mean_ms, 3),
        "decision_p95_ms": _r(dec_lat_p95_ms, 3),
        "decision_p99_ms": _r(dec_lat_p99_ms, 3),
        "prediction_ms": _r(pred_ms, 1),
        "des_core_ms": _r(des_ms, 1),
        "throughput_rps": _r(throughput_rps, 1),
        "wall_seconds": _r(wall_s, 1),
        "cpu_seconds": _r(cpu_s, 1),
        "peak_ram_mib": _r(peak_ram_mib, 1),
        # H. Communication Efficiency
        "messages": msgs if uses_comm else None,
        "comm_mb": _r(comm_mb, 3),
        "bytes_per_msg": _r(bytes_per_msg, 1),
        "bytes_per_rec": _r(bytes_per_rec, 1),
        "info_age_min": _r(info_age_min, 3),
        "p2p_recovery_msgs": p2p_recov,
        "p2p_gaps": p2p_gaps,
        "ep_dir": str(ep_dir),
    }


def discover_all_episodes() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(ep: Path, campaign: str, label: str, classification: str = "") -> None:
        key = str(ep.resolve())
        if key in seen:
            return
        seen.add(key)
        row = extract_episode_8cat(ep, campaign, label, classification)
        if row is not None:
            rows.append(row)

    # 1. Gama Reference-Fidelity External Benchmarks (Normal & Combined Stress) + Screening Multi-Seed Validation & Pilot
    for camp in ("ref_ext_benchmarks_20261217", "ref_ext_combined_20261218", "val_multiseed_20261217", "pilot_ext_20261217"):
        base = GAMA_ROOT / "results/raw" / camp
        if base.is_dir():
            for rec_p in sorted(base.rglob("experiment_record.json")):
                rec = json.loads(rec_p.read_text(encoding="utf-8"))
                add(rec_p.parent, camp, rec.get("method", rec_p.parent.parent.name), rec.get("classification", ""))

    # 2. Gama Reference-Fidelity 3-Day Continuous (72h)
    d3 = V12_GAMA / "inconvenience_3day_comparison_20261215/episodes"
    if d3.is_dir():
        for ep in sorted(d3.iterdir()):
            if ep.is_dir():
                lbl = "nearest" if "nearest" in ep.name else "ranr_aw"
                add(ep, "inconvenience_3day_72h", lbl, "Native Baseline" if lbl == "nearest" else "Proposed Method")

    # 3. Gama Reference-Fidelity P2P Ablation
    ab = V12_GAMA / "ablation_nop2p_vs_p2p_20261215/episodes"
    if ab.is_dir():
        for comp in sorted(ab.rglob("completion.json")):
            ep = comp.parent
            lbl = "no_p2p" if "no_p2p" in ep.name else "ranr_delta_ttl_p2p"
            add(ep, "ablation_nop2p_ref", lbl, "Ablation" if lbl == "no_p2p" else "Proposed Method")

    # 4. Gama Screening Phase 11 (Stress Cases + Ablations)
    p11 = V12_GAMA / "audit/phase11_gama_closed_loop"
    if p11.is_dir():
        for ep in sorted(p11.iterdir()):
            if ep.is_dir() and (ep / "completion.json").is_file():
                lbl = ep.name.split("__")[0]
                add(ep, "phase11_screening", lbl, "Screening")

    # 5. Vinuni v12_1_campaign (read-only Reference-Fidelity wave0 & wave1)
    v121_state = V12_VINUNI / "v12_1_campaign/CAMPAIGN_STATE.json"
    if v121_state.is_file():
        st = json.loads(v121_state.read_text(encoding="utf-8"))
        for _, info in sorted(st.get("completed_jobs", {}).items()):
            ep = Path(info["folder"])
            if ep.is_dir():
                add(ep, f"v12_1_{info['wave']}", info["label"], "Reference-Fidelity V12.1")

    return rows


def run_paired_stats(rows: list[dict[str, Any]], campaign: str, ref_label: str) -> dict[str, Any]:
    """Compute exact paired t-test, exact Wilcoxon, Cohen's d_z, 95% CI, Holm-Bonferroni, and power N."""
    sub = [r for r in rows if r["campaign"] == campaign]
    out: dict[str, Any] = {"campaign": campaign, "reference": ref_label, "by_mode": {}}
    for mode in sorted({r["mode"] for r in sub}):
        m_rows = [r for r in sub if r["mode"] == mode]
        ref_map = {(r["case"], r["seed"]): r for r in m_rows if r["label"] == ref_label}
        baselines = sorted({r["label"] for r in m_rows if r["label"] != ref_label})
        comparisons = []
        raw_ps_t = []
        raw_ps_w = []
        for b in baselines:
            b_map = {(r["case"], r["seed"]): r for r in m_rows if r["label"] == b}
            keys = sorted(set(ref_map) & set(b_map))
            if len(keys) < 2:
                continue
            j_ref = np.array([ref_map[k]["J"] for k in keys], dtype=float)
            j_base = np.array([b_map[k]["J"] for k in keys], dtype=float)
            diff = j_base - j_ref  # positive = ref (RANR-AW) better
            n = len(keys)
            mean_d = float(np.mean(diff))
            sd_d = float(np.std(diff, ddof=1))
            dz = (mean_d / sd_d) if sd_d > 1e-12 else 0.0
            ci_hw = float(stats.t.ppf(0.975, n - 1) * sd_d / math.sqrt(n))
            _, p_t = stats.ttest_rel(j_base, j_ref)
            try:
                _, p_w = stats.wilcoxon(diff, alternative="two-sided", method="exact")
            except Exception:
                p_w = 1.0
            pct_imp = 100.0 * mean_d / max(1e-12, float(np.mean(j_base)))
            raw_ps_t.append(float(p_t))
            raw_ps_w.append(float(p_w))
            comparisons.append({
                "baseline": b,
                "classification": b_map[keys[0]]["classification"],
                "n_paired_episodes": n,
                "ref_mean_J": round(float(np.mean(j_ref)), 6),
                "ref_sd_J": round(float(np.std(j_ref, ddof=1)), 6),
                "ref_median_J": round(float(np.median(j_ref)), 6),
                "ref_iqr_J": round(float(np.percentile(j_ref, 75) - np.percentile(j_ref, 25)), 6),
                "base_mean_J": round(float(np.mean(j_base)), 6),
                "base_sd_J": round(float(np.std(j_base, ddof=1)), 6),
                "base_median_J": round(float(np.median(j_base)), 6),
                "base_iqr_J": round(float(np.percentile(j_base, 75) - np.percentile(j_base, 25)), 6),
                "mean_diff_base_minus_ref": round(mean_d, 6),
                "improvement_pct": round(pct_imp, 2),
                "ci95_diff": [round(mean_d - ci_hw, 6), round(mean_d + ci_hw, 6)],
                "cohen_dz": round(dz, 3),
                "paired_t_p": round(float(p_t), 6),
                "wilcoxon_exact_p": round(float(p_w), 6),
                "n_required_80pct_power": required_paired_n(dz, alpha=0.05, power=0.80),
                "n_required_holm_7comp": required_paired_n(dz, alpha=0.05 / max(1, len(baselines)), power=0.80),
            })
        holm_t = holm_bonferroni(raw_ps_t)
        holm_w = holm_bonferroni(raw_ps_w)
        for comp, ht, hw in zip(comparisons, holm_t, holm_w):
            comp["paired_t_p_holm"] = round(ht, 6)
            comp["wilcoxon_p_holm"] = round(hw, 6)
        out["by_mode"][mode] = comparisons
    return out


def build_fidelity_audit(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ab = json.loads((V12_GAMA / "PHYSICAL_CLOCK_AB_RESULTS.json").read_text(encoding="utf-8"))
    # Direct matched seed 950001 comparison between val_multiseed (Fast) and v12_1_wave0_accept (Reference)
    fast_idx = {(r["mode"], r["label"], r["seed"]): r for r in rows if r["campaign"] == "val_multiseed_20261217"}
    ref_idx = {(r["mode"], r["label"], r["seed"]): r for r in rows if r["campaign"] == "v12_1_wave0_accept" and r["case"] == "normal"}
    matched = []
    for mode in ("fixed_station", "mobile_robot"):
        for f_lbl, r_lbl in (("ranr_aw", "ranr_separate_20p"), ("nearest", "nearest_v12_1")):
            fr = fast_idx.get((mode, f_lbl, 950001))
            rr = ref_idx.get((mode, r_lbl, 950001))
            if fr and rr:
                j_bias = 100.0 * (fr["J"] - rr["J"]) / max(1e-9, rr["J"])
                speedup = (rr["wall_seconds"] / fr["wall_seconds"]) if (rr["wall_seconds"] and fr["wall_seconds"]) else None
                matched.append({
                    "mode": mode, "method": f_lbl, "seed": 950001,
                    "ref_J": rr["J"], "fast_J": fr["J"], "rel_J_bias_pct": round(j_bias, 2),
                    "ref_wait_min": rr["mean_wait_min"], "fast_wait_min": fr["mean_wait_min"],
                    "ref_p95_min": rr["p95_wait_min"], "fast_p95_min": fr["p95_wait_min"],
                    "ref_mobility_unserved": rr["mobility_unserved"], "fast_mobility_unserved": fr["mobility_unserved"],
                    "ref_wall_s": rr["wall_seconds"], "fast_wall_s": fr["wall_seconds"],
                    "speedup_x": round(speedup, 2) if speedup else None,
                })
    return {
        "schema": "ranr-gama-fidelity-audit-v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "root_cause_runtime_drop": {
            "fast_screening_runtime_min": "12-15 min / 24h episode",
            "reference_fidelity_runtime_hr": "2.5-4.9 hr / 24h episode (up to 20.7x slower)",
            "exact_mechanism": "coupled_physics=False and prediction_physical_clock=False skip 1-second physical substeps (1,440 coarse 60s ticks vs 86,400 coupled 1s physical substeps per 24h episode).",
            "unchanged_components": ["GIS motorcar graph", "4,700-vehicle fleet & SoC schedules", "Java RanrKernel", "Paired random seeds", "Energy conservation ledger", "5-tier measurement & fitness formulas"],
            "changed_components": ["Traffic integration timestep (60s uncoupled vs 1s coupled)", "Prediction simulation clock (world_tick vs physical_clock)", "Mobility unserved count & tail waiting dynamics"],
        },
        "preregistered_ab_verdict": ab.get("selected_case") or ab.get("decision"),
        "preregistered_decision_summary": ab.get("decision_summary"),
        "preregistered_pooled_spearman_rho": ab.get("pooled_spearman_rho"),
        "preregistered_fixed_rho": ab["mode_analysis"]["fixed_station"]["spearman_rho"],
        "preregistered_mobile_rho": ab["mode_analysis"]["mobile_robot"]["spearman_rho"],
        "matched_seed_950001_deltas": matched,
        "scientific_classification_rule": "All fast_uncoupled_60s runs (pilot_ext_20261217, val_multiseed_20261217, phase11_screening) are strictly classified as SCREENING / EXPLORATORY and MUST NOT replace Reference-Fidelity (coupled_physics=True, dt=1s) results for final Q1 claims.",
    }


def _fmt(v: Any, nd: int = 3) -> str:
    if v is None or v == "":
        return "N/A"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        return f"{float(v):.{nd}f}"
    return str(v)


def generate_tables_md(rows: list[dict[str, Any]], stats_doc: dict[str, Any], fidelity_doc: dict[str, Any]) -> str:
    lines = [
        "# Publication-Ready Benchmark Tables (Tables A–E)",
        "",
        f"> Generated directly from raw GAMA 1.9.3 simulation outputs on `{time.strftime('%Y-%m-%d %H:%M %z')}`. "
        "Reference Fidelity (`coupled_physics=True, dt=1s`) and Screening Fidelity (`fast_uncoupled_60s`) are strictly separated.",
        "",
    ]

    # Table A & B & C from val_multiseed_20261217 (Screening Multi-Seed) AND Reference-Fidelity 3-Day 72h
    for mode in ("fixed_station", "mobile_robot"):
        sub = [r for r in rows if r["campaign"] == "val_multiseed_20261217" and r["mode"] == mode]
        if not sub:
            continue
        by_lbl: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in sub:
            by_lbl[r["label"]].append(r)
        lines.append(f"## Table A — Operational Performance ({mode.replace('_', ' ').title()}, Screening Fidelity `fast_uncoupled_60s`, Validation Seeds `950001..950003`)")
        lines.append("")
        lines.append("| Method | Fidelity Class | Seeds | Mean Wait (min) | P95 Wait (min) | Travel (min) | Completion (min) | EV Dist (km) | Delivered (kWh) | Success (%) | $J$ (Mean ± SD) |")
        lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for lbl, grp in sorted(by_lbl.items(), key=lambda kv: np.mean([x["J"] for x in kv[1]])):
            n = len(grp)
            j_m = float(np.mean([x["J"] for x in grp]))
            j_s = float(np.std([x["J"] for x in grp], ddof=1)) if n >= 2 else 0.0
            lines.append(
                f"| `{lbl}` | {grp[0]['classification']} | {n} | {_fmt(np.mean([x['mean_wait_min'] for x in grp]), 3)} | "
                f"{_fmt(np.mean([x['p95_wait_min'] for x in grp]), 2)} | {_fmt(np.mean([x['mean_travel_min'] for x in grp]), 2)} | "
                f"{_fmt(np.mean([x['mean_completion_min'] for x in grp]), 2)} | {_fmt(np.mean([x['mean_ev_dist_km'] for x in grp if x['mean_ev_dist_km'] is not None]), 2)} | "
                f"{_fmt(np.mean([x['delivered_kwh'] for x in grp]), 1)} | {_fmt(np.mean([x['success_rate_pct'] for x in grp]), 2)} | `{j_m:.5f} ± {j_s:.5f}` |"
            )
        if mode == "mobile_robot":
            lines.append("| `evquarium` | Adapted Static Equilibrium | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | **N/A (Incompatible: M/D/c)** |")
        lines.append("")

        lines.append(f"## Table B — System Performance ({mode.replace('_', ' ').title()}, Screening Fidelity `fast_uncoupled_60s`)")
        lines.append("")
        lines.append("| Method | Seeds | Queue Pressure | Load Imbalance (CV) | Peak Queue (EVs) | Congestion Dur. (min) | Station Util. | Robot Util. | Dock Util. | Robot ΔE (kWh) |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for lbl, grp in sorted(by_lbl.items(), key=lambda kv: np.mean([x["J"] for x in kv[1]])):
            def _m(k: str) -> float | None:
                vals = [x[k] for x in grp if x[k] is not None]
                return float(np.mean(vals)) if vals else None
            lines.append(
                f"| `{lbl}` | {len(grp)} | {_fmt(_m('queue_pressure'), 4)} | {_fmt(_m('load_balance_cv'), 4)} | "
                f"{_fmt(_m('peak_queue_len'), 1)} | {_fmt(_m('congestion_dur_min'), 1)} | {_fmt(_m('station_utilization'), 4)} | "
                f"{_fmt(_m('robot_utilization'), 4)} | {_fmt(_m('dock_utilization'), 4)} | {_fmt(_m('robot_batt_delta_kwh'), 1)} |"
            )
        lines.append("")

        lines.append(f"## Table C — Computational & Communication Performance ({mode.replace('_', ' ').title()}, Screening Fidelity `fast_uncoupled_60s`)")
        lines.append("")
        lines.append("| Method | Mean Latency (ms) | P95 Latency (ms) | Peak RAM (MiB) | Wall Time (s) | Messages | Comm Volume (MB) | Info Age (min) | Training Cost |")
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
        rl_man = json.loads((OUT_PROC / "rl_training_manifest.json").read_text()) if (OUT_PROC / "rl_training_manifest.json").is_file() else {}
        for lbl, grp in sorted(by_lbl.items(), key=lambda kv: np.mean([x["J"] for x in kv[1]])):
            def _m(k: str) -> float | None:
                vals = [x[k] for x in grp if x[k] is not None]
                return float(np.mean(vals)) if vals else None
            tcost = "None (Zero-shot)"
            if lbl == "ranr_aw":
                tcost = "Offline CMA-ES (Separate 20p)"
            elif lbl == "master":
                tr_s = rl_man.get("modes", {}).get(mode, {}).get("models", {}).get("master", {}).get("train_wall_seconds")
                tcost = f"Offline PyTorch ({tr_s:.2f}s, 9,288 trans.)" if tr_s else "Offline PyTorch"
            lines.append(
                f"| `{lbl}` | {_fmt(_m('decision_mean_ms'), 3)} | {_fmt(_m('decision_p95_ms'), 2)} | {_fmt(_m('peak_ram_mib'), 1)} | "
                f"{_fmt(_m('wall_seconds'), 1)} | {_fmt(_m('messages'), 0)} | {_fmt(_m('comm_mb'), 2)} | {_fmt(_m('info_age_min'), 2)} | {tcost} |"
            )
        lines.append("")

    # Table A-Ref24h: True Reference Fidelity Head-to-Head (coupled_physics=True, dt=1s, 24h, Seed 950001, Normal)
    ref24_rows = [
        r for r in rows
        if r["fidelity_class"] == "reference_coupled_1s"
        and r["case"] == "normal"
        and int(r["seed"]) == 950001
        and float(r["measure_min"]) == 720.0
        and (r["campaign"] == "ref_ext_benchmarks_20261217" or r["campaign"].startswith("v12_1_"))
    ]
    if ref24_rows:
        for mode in ("fixed_station", "mobile_robot"):
            m_sub = [r for r in ref24_rows if r["mode"] == mode]
            if not m_sub:
                continue
            lines.append(f"## Table A-Ref24h — TRUE Reference Fidelity Head-to-Head ({mode.replace('_', ' ').title()}, `coupled_physics=True, dt=1s`, Seed `950001`, `normal`)")
            lines.append("")
            lines.append("| Method | Fidelity Class | Mean Wait (min) | P95 Wait (min) | Travel (min) | Completion (min) | EV Dist (km) | Peak Q | Queue Pressure | Robot Dist (km) | Latency (ms) | $J$ ↓ |")
            lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
            for r in sorted(m_sub, key=lambda x: x["J"]):
                lines.append(
                    f"| `{r['label']}` | {r['classification']} | {_fmt(r['mean_wait_min'], 3)} | {_fmt(r['p95_wait_min'], 2)} | "
                    f"{_fmt(r['mean_travel_min'], 2)} | {_fmt(r['mean_completion_min'], 2)} | {_fmt(r['mean_ev_dist_km'], 2)} | "
                    f"{_fmt(r['peak_queue_len'], 0)} | {_fmt(r['queue_pressure'], 4)} | {_fmt(r['robot_dist_km'], 2)} | "
                    f"{_fmt(r['decision_mean_ms'], 2)} | `{r['J']:.5f}` |"
                )
            if mode == "mobile_robot":
                lines.append("| `evquarium` | Adapted Static Equilibrium Baseline | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | **N/A (Incompatible)** |")
            lines.append("")

    # Table A-Ref: 72-Hour Continuous Reference Fidelity (5040 min)
    d3_rows = [r for r in rows if r["campaign"] == "inconvenience_3day_72h"]
    if d3_rows:
        lines.append("## Table A-Ref — 72-Hour Continuous Reference Fidelity (`coupled_physics=True, dt=1s`, 360w + 4320m + 360d = 5040 min, Seed `950001`)")
        lines.append("")
        lines.append("| Infrastructure | Method | Mean Wait (min) | P95 Wait (min) | P99 Wait (min) | Travel (min) | EV Dist (km) | Delivered (kWh) | Robot Dist (km) | Robot ΔE (kWh) | Sys Energy Eff. | Peak Q | Not-On-Time | $J$ ↓ |")
        lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for r in sorted(d3_rows, key=lambda x: (x["mode"], x["J"])):
            lines.append(
                f"| {r['mode']} | `{r['label']}` | {_fmt(r['mean_wait_min'], 3)} | {_fmt(r['p95_wait_min'], 2)} | {_fmt(r['p99_wait_min'], 2)} | "
                f"{_fmt(r['mean_travel_min'], 2)} | {_fmt(r['mean_ev_dist_km'], 2)} | {_fmt(r['delivered_kwh'], 1)} | {_fmt(r['robot_dist_km'], 2)} | "
                f"{_fmt(r['robot_batt_delta_kwh'], 1)} | {_fmt(r['system_energy_efficiency'], 4)} | {_fmt(r['peak_queue_len'], 0)} | {r['not_on_time']} | `{r['J']:.5f}` |"
            )
        lines.append("")

    # Table D: Robustness (Phase 11 Screening 6 stress cases + Reference Fidelity V12.1 Normal vs Combined)
    lines.append("## Table D — Robustness Across Stress Scenarios (Screening Phase-11 `V12_R2_Final` + Reference-Fidelity V12.1 `normal` vs `combined`)")
    lines.append("")
    lines.append("### D1. Reference Fidelity (`coupled_physics=True, dt=1s`, V12.1 + External SOTA, Normal `s950001` vs Combined Stress `s950002`)")
    lines.append("| Infrastructure | Method | Normal $J$ (`s950001`) | Normal Wait (min) | Combined $J$ (`s950002`) | Combined Wait (min) | Combined P95 (min) |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    ref_d1 = [
        r for r in rows
        if r["fidelity_class"] == "reference_coupled_1s"
        and float(r["measure_min"]) == 720.0
        and (
            r["campaign"] in ("v12_1_wave0_accept", "v12_1_wave1_screen")
            or (r["campaign"] == "ref_ext_benchmarks_20261217" and int(r["seed"]) == 950001)
            or (r["campaign"] == "ref_ext_combined_20261218" and int(r["seed"]) == 950002)
        )
    ]
    by_mk: dict[tuple[str, str], dict[str, dict[str, Any]]] = defaultdict(dict)
    for r in ref_d1:
        by_mk[(r["mode"], r["label"])][r["case"]] = r
    for (mode, lbl), cmap in sorted(
        by_mk.items(),
        key=lambda kv: (kv[0][0], kv[1].get("combined", {}).get("J", 99.0), kv[1].get("normal", {}).get("J", 99.0)),
    ):
        rn, rc = cmap.get("normal"), cmap.get("combined")
        lines.append(
            f"| {mode} | `{lbl}` | {_fmt(rn['J'] if rn else None, 5)} | {_fmt(rn['mean_wait_min'] if rn else None, 2)} | "
            f"{_fmt(rc['J'] if rc else None, 5)} | {_fmt(rc['mean_wait_min'] if rc else None, 2)} | {_fmt(rc['p95_wait_min'] if rc else None, 2)} |"
        )
    lines.append("")

    # Table E: Ablation (Reference Fidelity P2P Ablation + Screening Phase-11 Component Ablations)
    lines.append("## Table E — Ablation Study")
    lines.append("")
    lines.append("### E1. Reference-Fidelity P2P Ablation (`ablation_nop2p_vs_p2p_20261215`, `coupled_physics=True, dt=1s`)")
    lines.append("| Infrastructure | Variant | Paired $n$ | Mean $J$ ± SD | Mean Wait (min) | P95 Wait (min) | Pred. MAE (min) | Peak Q | Stranded | Improvement in $J$ vs No-P2P | Exact Wilcoxon $p$ |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    ab_stats = stats_doc.get("ablation_nop2p_ref", {}).get("by_mode", {})
    for mode in ("fixed_station", "mobile_robot"):
        ab_sub = [r for r in rows if r["campaign"] == "ablation_nop2p_ref" and r["mode"] == mode]
        for lbl in ("ranr_delta_ttl_p2p", "no_p2p"):
            grp = [r for r in ab_sub if r["label"] == lbl]
            if not grp:
                continue
            jm, js = float(np.mean([x["J"] for x in grp])), float(np.std([x["J"] for x in grp], ddof=1))
            imp_str, wp_str = "—", "—"
            if lbl == "ranr_delta_ttl_p2p" and ab_stats.get(mode):
                c0 = ab_stats[mode][0]
                imp_str = f"**-{c0['improvement_pct']:.2f}%** (`-{c0['mean_diff_base_minus_ref']:.5f}`)"
                wp_str = f"`{c0['wilcoxon_exact_p']:.5f}`"
            lines.append(
                f"| {mode} | `{lbl}` | {len(grp)} | `{jm:.5f} ± {js:.5f}` | {_fmt(np.mean([x['mean_wait_min'] for x in grp]), 3)} | "
                f"{_fmt(np.mean([x['p95_wait_min'] for x in grp]), 2)} | {_fmt(np.mean([x['pred_mae_min'] for x in grp if x['pred_mae_min'] is not None]), 3)} | "
                f"{_fmt(np.mean([x['peak_queue_len'] for x in grp]), 1)} | {sum(x['stranded_evs'] for x in grp)} | {imp_str} | {wp_str} |"
            )
    lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    OUT_PROC.mkdir(parents=True, exist_ok=True)
    rows = discover_all_episodes()
    print(f"Extracted {len(rows)} verified raw episodes across all campaigns.", flush=True)

    # Save unified 8-category episode table
    csv_path = OUT_PROC / "q1_unified_episodes.csv"
    if rows:
        fields = list(rows[0].keys())
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            for r in rows:
                w.writerow({k: ("N/A" if v is None else v) for k, v in r.items()})

    # Exact paired statistical comparisons + Holm + power
    stats_doc = {
        "schema": "ranr-gama-q1-stats-v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "ref_ext_benchmarks_20261217": run_paired_stats(rows, "ref_ext_benchmarks_20261217", "ranr_aw"),
        "val_multiseed_20261217": run_paired_stats(rows, "val_multiseed_20261217", "ranr_aw"),
        "ablation_nop2p_ref": run_paired_stats(rows, "ablation_nop2p_ref", "ranr_delta_ttl_p2p"),
    }
    (OUT_PROC / "q1_statistical_comparisons.json").write_text(json.dumps(stats_doc, indent=2) + "\n", encoding="utf-8")

    # Fidelity audit
    fidelity_doc = build_fidelity_audit(rows)
    (OUT_PROC / "q1_fidelity_audit.json").write_text(json.dumps(fidelity_doc, indent=2) + "\n", encoding="utf-8")

    # Publication tables A-E
    tables_md = generate_tables_md(rows, stats_doc, fidelity_doc)
    (OUT_PROC / "q1_tables_A_to_E.md").write_text(tables_md, encoding="utf-8")

    print("WROTE:", csv_path, flush=True)
    print("WROTE:", OUT_PROC / "q1_statistical_comparisons.json", flush=True)
    print("WROTE:", OUT_PROC / "q1_fidelity_audit.json", flush=True)
    print("WROTE:", OUT_PROC / "q1_tables_A_to_E.md", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
