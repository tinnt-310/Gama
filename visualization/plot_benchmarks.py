#!/usr/bin/env python3
"""Reusable IEEE-style scientific plotting pipeline for RANR-AW benchmark comparisons.

Reads aggregated CSV from results/processed/<experiment_id>_summary.csv and produces
vector PDF + 600-DPI PNG figures under figures/<experiment_id>_*.{pdf,png}.
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]

# Colorblind-safe IEEE palette (Okabe-Ito inspired)
PALETTE = {
    "ranr_aw": "#0072B2",
    "nearest": "#7F7F7F",
    "cohda": "#D55E00",
    "decharge": "#009E73",
    "mgm": "#CC79A7",
    "master": "#E69F00",
    "semi_bandit": "#56B4E9",
    "evquarium": "#F0E442",
    "drl_evcs_dqn": "#8C564B",
    "drl_evcs_ddqn": "#9467BD",
    "drl_evcs_ppo": "#17BECF",
}

LABELS = {
    "ranr_aw": "RANR-AW",
    "nearest": "Nearest",
    "cohda": "COHDA",
    "decharge": "DECharge",
    "mgm": "MGM",
    "master": "MASTER",
    "semi_bandit": "Semi-Bandit",
    "evquarium": "EVQUARIUM",
    "drl_evcs_dqn": "DQN",
    "drl_evcs_ddqn": "DDQN",
    "drl_evcs_ppo": "PPO",
}


def apply_ieee_style() -> None:
    plt.rcParams.update({
        "font.family": "serif",
        "font.size": 8.5,
        "axes.titlesize": 9.5,
        "axes.labelsize": 8.5,
        "xtick.labelsize": 8.0,
        "ytick.labelsize": 8.0,
        "legend.fontsize": 7.5,
        "axes.linewidth": 0.8,
        "grid.linewidth": 0.4,
        "grid.alpha": 0.35,
        "savefig.bbox": "tight",
    })


def load_rows(csv_path: Path) -> list[dict[str, Any]]:
    rows = []
    with csv_path.open("r", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("status") == "COMPLETE" and str(r.get("fitness_valid")).lower() == "true":
                rows.append(r)
    return rows


def plot_comparison(csv_path: Path, out_dir: Path, stem: str) -> list[Path]:
    apply_ieee_style()
    rows = load_rows(csv_path)
    if not rows:
        raise ValueError(f"No valid COMPLETE rows in {csv_path}")

    scenarios = sorted({r["scenario"] for r in rows})
    methods = sorted({r["method"] for r in rows}, key=lambda m: (0 if m == "ranr_aw" else 1 if m == "nearest" else 2, m))
    metrics = [
        ("J", "Objective $J$ (lower is better)"),
        ("mean_wait_min", "Mean Wait Time (min)"),
        ("p95_wait_min", "P95 Wait Time (min)"),
        ("peak_queue_pressure", "Peak Queue Pressure"),
    ]

    fig, axes = plt.subplots(len(scenarios), len(metrics), figsize=(11.5, 2.8 * len(scenarios)), squeeze=False, sharey="col")
    for r_idx, sc in enumerate(scenarios):
        sc_rows = [r for r in rows if r["scenario"] == sc]
        by_m: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in sc_rows:
            by_m[r["method"]].append(r)

        for c_idx, (mkey, mlabel) in enumerate(metrics):
            ax = axes[r_idx][c_idx]
            xs, ys, errs, colors, xticks = [], [], [], [], []
            for pos, m in enumerate(methods):
                mrows = by_m.get(m, [])
                if not mrows:
                    continue
                vals = np.array([float(x[mkey]) for x in mrows], dtype=float)
                xs.append(pos)
                ys.append(float(np.mean(vals)))
                errs.append(float(np.std(vals, ddof=1)) if len(vals) >= 2 else 0.0)
                colors.append(PALETTE.get(m, "#444444"))
                xticks.append(LABELS.get(m, m))
            ax.bar(xs, ys, yerr=errs if any(e > 0 for e in errs) else None, color=colors, capsize=3, edgecolor="black", linewidth=0.5)
            ax.set_xticks(xs)
            ax.set_xticklabels(xticks, rotation=30, ha="right")
            if r_idx == 0:
                ax.set_title(mlabel)
            if c_idx == 0:
                ax.set_ylabel(sc.replace("_", " ").title())
            ax.grid(axis="y", linestyle="--")
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)

    fig.tight_layout()
    out_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = out_dir / f"{stem}.pdf"
    png_path = out_dir / f"{stem}.png"
    fig.savefig(pdf_path)
    fig.savefig(png_path, dpi=600)
    plt.close(fig)
    return [pdf_path, png_path]


def generate_q1_suite(out_dir: Path) -> list[Path]:
    """Generate the full 6-figure IEEE Q1 publication suite directly from raw and processed artifacts."""
    import json
    apply_ieee_style()
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    def _save(fig: plt.Figure, stem: str) -> None:
        p_pdf = out_dir / f"{stem}.pdf"
        p_png = out_dir / f"{stem}.png"
        fig.savefig(p_pdf)
        fig.savefig(p_png, dpi=600)
        plt.close(fig)
        written.extend([p_pdf, p_png])

    unified_csv = ROOT / "results/processed/q1_unified_episodes.csv"
    all_rows = list(csv.DictReader(unified_csv.open("r", encoding="utf-8")))

    # Fig 1: Multi-seed Screening Benchmark (val_multiseed_20261217)
    val_rows = [r for r in all_rows if r["campaign"] == "val_multiseed_20261217"]
    if val_rows:
        fig, axes = plt.subplots(2, 3, figsize=(10.8, 5.4), sharey="col")
        metrics = [("J", "Objective $J$ (↓)"), ("mean_wait_min", "Mean Wait (min)"), ("queue_pressure", "Peak Queue Pressure")]
        for r_i, mode in enumerate(("fixed_station", "mobile_robot")):
            mrows = [r for r in val_rows if r["mode"] == mode]
            by_m = defaultdict(list)
            for r in mrows:
                by_m[r["label"]].append(r)
            order = sorted(by_m.keys(), key=lambda k: np.mean([float(x["J"]) for x in by_m[k]]))
            for c_i, (mk, ml) in enumerate(metrics):
                ax = axes[r_i][c_i]
                xs = np.arange(len(order))
                means = [float(np.mean([float(x[mk]) for x in by_m[m]])) for m in order]
                sds = [float(np.std([float(x[mk]) for x in by_m[m]], ddof=1)) if len(by_m[m]) >= 2 else 0.0 for m in order]
                cols = [PALETTE.get(m, "#444444") for m in order]
                ax.bar(xs, means, yerr=sds if any(s > 0 for s in sds) else None, color=cols, capsize=2.5, edgecolor="black", linewidth=0.5)
                ax.set_xticks(xs)
                ax.set_xticklabels([LABELS.get(m, m) for m in order], rotation=32, ha="right")
                if r_i == 0:
                    ax.set_title(ml)
                if c_i == 0:
                    ax.set_ylabel(mode.replace("_", " ").title())
                ax.grid(axis="y", linestyle="--")
                ax.spines["top"].set_visible(False)
                ax.spines["right"].set_visible(False)
        fig.suptitle("Screening Validation (Fast Uncoupled 60s, Seeds 950001–950003)", fontsize=10, y=1.01)
        fig.tight_layout()
        _save(fig, "q1_fig1_screening_multiseed")

    # Fig 2: Wait-Time CCDF (P(W > w), log-y) from raw intent_outcomes.json (seed 950001)
    fig, axes = plt.subplots(1, 2, figsize=(10.2, 3.6), sharey=True)
    for idx, mode in enumerate(("fixed_station", "mobile_robot")):
        ax = axes[idx]
        s95 = [r for r in val_rows if r["mode"] == mode and int(r["seed"]) == 950001]
        for r in sorted(s95, key=lambda x: float(x["J"])):
            io_p = Path(r["ep_dir"]) / "intent_outcomes.json"
            if not io_p.is_file():
                continue
            io = json.loads(io_p.read_text(encoding="utf-8"))
            w = np.sort(np.array([float(x.get("waiting_min") or 0.0) for x in io if x.get("measured") and x.get("energy_complete")], dtype=float))
            if len(w) == 0:
                continue
            ccdf = 1.0 - np.arange(1, len(w) + 1) / (len(w) + 1.0)
            m = r["label"]
            lw = 2.0 if m == "ranr_aw" else (1.5 if m == "nearest" else 1.1)
            ls = "-" if m in ("ranr_aw", "nearest") else "--"
            ax.step(w, ccdf, where="post", label=LABELS.get(m, m), color=PALETTE.get(m, "#333333"), linewidth=lw, linestyle=ls)
        ax.set_yscale("log")
        ax.set_ylim(1e-3, 1.05)
        ax.set_xlabel("Waiting Time $w$ (min)")
        if idx == 0:
            ax.set_ylabel("Tail Probability $P(W > w)$")
        ax.set_title(f"{mode.replace('_', ' ').title()} (Seed 950001, Screening)")
        ax.grid(True, which="both", linestyle=":")
        ax.legend(frameon=True, loc="upper right", ncol=2, fontsize=6.8)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
    fig.tight_layout()
    _save(fig, "q1_fig2_wait_ccdf")

    # Fig 3: Reference-Fidelity P2P Ablation (n=9 Fixed, n=6 Mobile)
    ab_rows = [r for r in all_rows if r["campaign"] == "ablation_nop2p_ref"]
    if ab_rows:
        fig, axes = plt.subplots(1, 2, figsize=(8.2, 3.4), sharey=True)
        for idx, (mode, wp_txt) in enumerate((("fixed_station", "Wilcoxon p = 0.0039 (n=9)"), ("mobile_robot", "Wilcoxon p = 0.0313 (n=6)"))):
            ax = axes[idx]
            sub = [r for r in ab_rows if r["mode"] == mode]
            p2p = [float(r["J"]) for r in sub if r["label"] == "ranr_delta_ttl_p2p"]
            nop = [float(r["J"]) for r in sub if r["label"] == "no_p2p"]
            bp = ax.boxplot([p2p, nop], tick_labels=["RANR-AW\n(Delta-TTL P2P)", "No-P2P\nAblation"], patch_artist=True, widths=0.45)
            bp["boxes"][0].set_facecolor("#0072B2")
            bp["boxes"][0].set_alpha(0.65)
            bp["boxes"][1].set_facecolor("#D55E00")
            bp["boxes"][1].set_alpha(0.65)
            ax.scatter(np.full(len(p2p), 1.0), p2p, color="#003f66", s=18, zorder=3)
            ax.scatter(np.full(len(nop), 2.0), nop, color="#7a3300", s=18, zorder=3)
            ax.set_title(f"{mode.replace('_', ' ').title()}\n{wp_txt}")
            if idx == 0:
                ax.set_ylabel("Operational Objective $J$ (↓)")
            ax.grid(axis="y", linestyle="--")
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
        fig.suptitle("Reference-Fidelity P2P Ablation (coupled_physics=True, dt=1s)", fontsize=9.5, y=1.02)
        fig.tight_layout()
        _save(fig, "q1_fig3_p2p_ablation_reference")

    # Fig 4: 72-Hour Continuous Reference-Fidelity Temporal Queue Dynamics
    d3_rows = [r for r in all_rows if r["campaign"] == "inconvenience_3day_72h"]
    if d3_rows:
        fig, axes = plt.subplots(2, 1, figsize=(9.5, 4.8), sharex=True, sharey=True)
        for idx, mode in enumerate(("fixed_station", "mobile_robot")):
            ax = axes[idx]
            for lbl, col, name in (("nearest", "#7F7F7F", "Nearest"), ("ranr_aw", "#0072B2", "RANR-AW")):
                cand = [r for r in d3_rows if r["mode"] == mode and r["label"] == lbl]
                if not cand:
                    continue
                qh_p = Path(cand[0]["ep_dir"]) / "queue_history.json"
                if not qh_p.is_file():
                    continue
                qh = json.loads(qh_p.read_text(encoding="utf-8"))
                t_hr = np.array([float(x["at"]) / 60.0 for x in qh], dtype=float)
                tot_q = np.array([sum(x["queues"]) for x in qh], dtype=float)
                ax.plot(t_hr, tot_q, label=f"{name} (peak={int(np.max(tot_q))})", color=col, linewidth=1.2, alpha=0.9)
            ax.axvspan(6.0, 78.0, color="#EEEEEE", alpha=0.5, zorder=0, label="72h Measurement Window" if idx == 0 else None)
            ax.set_ylabel(f"{mode.replace('_', ' ').title()}\nTotal Queue (EVs)")
            ax.grid(True, linestyle=":")
            ax.legend(loc="upper right", fontsize=7.5)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
        axes[1].set_xlabel("Simulation Time (hours, continuous 84h run = 6h warmup + 72h measure + 6h drain)")
        fig.suptitle("72-Hour Continuous Reference-Fidelity Queue Dynamics (Seed 950001)", fontsize=9.8, y=1.01)
        fig.tight_layout()
        _save(fig, "q1_fig4_temporal_3day_continuous")

    # Fig 5: Fidelity Audit (Fast Uncoupled 60s vs Reference Coupled 1s)
    fid_p = ROOT / "results/processed/q1_fidelity_audit.json"
    ab_p = ROOT / "results/raw/ranr-v12-unified-20261209/PHYSICAL_CLOCK_AB_RESULTS.json"
    if fid_p.is_file() and ab_p.is_file():
        fid = json.loads(fid_p.read_text(encoding="utf-8"))
        ab = json.loads(ab_p.read_text(encoding="utf-8"))
        fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.6))
        ax = axes[0]
        for mode, marker, col in (("fixed_station", "o", "#0072B2"), ("mobile_robot", "s", "#D55E00")):
            pairs = ab["mode_analysis"][mode]["pairs"]
            x = [p["J_A_ref"] for p in pairs]
            y = [p["J_B_fast"] for p in pairs]
            rho = ab["mode_analysis"][mode]["spearman_rho"]
            ax.scatter(x, y, marker=marker, color=col, s=42, label=f"{mode.replace('_', ' ').title()} ($\\rho={rho:.2f}$)")
        for m in fid.get("matched_seed_950001_deltas", []):
            ax.scatter([m["ref_J"]], [m["fast_J"]], marker="^", color="#009E73", s=45)
        ax.scatter([], [], marker="^", color="#009E73", s=45, label="Seed 950001 Matched (24h)")
        lim = [0.07, 0.27]
        ax.plot(lim, lim, "k--", linewidth=0.8, label="Identity $J_{\\mathrm{fast}} = J_{\\mathrm{ref}}$")
        ax.set_xlim(lim); ax.set_ylim(lim)
        ax.set_xlabel("Reference Fidelity $J_{\\mathrm{ref}}$ (`coupled=True, dt=1s`)")
        ax.set_ylabel("Fast Screening $J_{\\mathrm{fast}}$ (`coupled=False, dt=60s`)")
        ax.set_title("Objective Fidelity Parity & Rank Distortion")
        ax.legend(fontsize=7.0, loc="upper left")
        ax.grid(True, linestyle=":")
        ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)

        ax2 = axes[1]
        md = fid.get("matched_seed_950001_deltas", [])
        if md:
            lbls = [f"{m['mode'][:5]}\n{m['method']}" for m in md]
            xs = np.arange(len(md))
            ref_min = [m["ref_wall_s"] / 60.0 for m in md]
            fast_min = [m["fast_wall_s"] / 60.0 for m in md]
            w = 0.36
            ax2.bar(xs - w / 2, ref_min, width=w, color="#0072B2", label="Reference 1s (min)", edgecolor="black", linewidth=0.5)
            ax2.bar(xs + w / 2, fast_min, width=w, color="#E69F00", label="Fast 60s (min)", edgecolor="black", linewidth=0.5)
            ax2.set_xticks(xs); ax2.set_xticklabels(lbls)
            ax2.set_ylabel("Wall-Clock Runtime per 24h Episode (min)")
            ax2.set_title("Runtime Speedup (~19–21×) vs. Fidelity Cost")
            ax2.legend(fontsize=7.5)
            ax2.grid(axis="y", linestyle="--")
            ax2.spines["top"].set_visible(False); ax2.spines["right"].set_visible(False)
        fig.tight_layout()
        _save(fig, "q1_fig5_fidelity_audit_ab")

    # Fig 6: Computational Latency vs Operational Performance Pareto (Screening Pilot 21 cells)
    pil_rows = [r for r in all_rows if r["campaign"] == "pilot_ext_20261217"]
    if pil_rows:
        fig, axes = plt.subplots(1, 2, figsize=(10.0, 3.6), sharey=True)
        for idx, mode in enumerate(("fixed_station", "mobile_robot")):
            ax = axes[idx]
            sub = [r for r in pil_rows if r["mode"] == mode]
            for r in sub:
                m = r["label"]
                lat = max(0.01, float(r["decision_mean_ms"]) if r["decision_mean_ms"] not in ("N/A", "", None) else 0.01)
                jv = float(r["J"])
                ax.scatter([lat], [jv], color=PALETTE.get(m, "#444"), s=60, edgecolor="black", linewidth=0.5, zorder=3)
                ax.annotate(LABELS.get(m, m), (lat, jv), textcoords="offset points", xytext=(4, 3), fontsize=6.8)
            ax.set_xscale("log")
            ax.set_xlabel("Mean Decision Latency (ms, log scale)")
            if idx == 0:
                ax.set_ylabel("Operational Objective $J$ (↓)")
            ax.set_title(f"{mode.replace('_', ' ').title()} (Seed 930002)")
            ax.axvline(1000.0, color="red", linestyle=":", linewidth=0.8, label="1 s real-time budget")
            ax.grid(True, which="both", linestyle=":")
            ax.spines["top"].set_visible(False); ax.spines["right"].set_visible(False)
        fig.tight_layout()
        _save(fig, "q1_fig6_compute_pareto")

    # Fig 7: TRUE Reference Fidelity Head-to-Head (coupled_physics=True, dt=1s, Seed 950001, Normal)
    ref24 = [
        r for r in all_rows
        if r["fidelity_class"] == "reference_coupled_1s"
        and r["case"] == "normal"
        and int(r["seed"]) == 950001
        and float(r["measure_min"]) == 720.0
        and (r["campaign"] == "ref_ext_benchmarks_20261217" or r["campaign"].startswith("v12_1_"))
    ]
    if ref24:
        ref_labels_map = {
            "ranr_separate_20p": "RANR-AW (20p)",
            "w0_mean_learned": "RANR-AW (OptFix)",
            "w0_uniform": "RANR-AW (Unif)",
            "online_comp_beta": "RANR-AW (Beta)",
            "online_comp_ema": "RANR-AW (EMA)",
            "nearest_v12_1": "Nearest",
            "random_feasible": "Random",
            "queue_aware": "Queue-Aware",
            "mect": "MECT",
            "intention_aware": "Intention-Aware",
            **LABELS,
        }
        fig, axes = plt.subplots(2, 3, figsize=(11.4, 5.6), sharey="col")
        metrics = [("J", "Objective $J$ (↓)"), ("mean_wait_min", "Mean Wait (min)"), ("queue_pressure", "Peak Queue Pressure")]
        for r_i, mode in enumerate(("fixed_station", "mobile_robot")):
            sub = sorted([r for r in ref24 if r["mode"] == mode], key=lambda x: float(x["J"]))
            xs = np.arange(len(sub))
            cols = [
                "#0072B2" if r["label"].startswith(("ranr", "w0_", "online_comp_beta"))
                else PALETTE.get(r["label"], "#7F7F7F" if "nearest" in r["label"] else "#999999")
                for r in sub
            ]
            for c_i, (mk, ml) in enumerate(metrics):
                ax = axes[r_i][c_i]
                vals = [float(r[mk]) for r in sub]
                ax.bar(xs, vals, color=cols, edgecolor="black", linewidth=0.5)
                ax.set_xticks(xs)
                ax.set_xticklabels([ref_labels_map.get(r["label"], r["label"]) for r in sub], rotation=35, ha="right", fontsize=7.0)
                if r_i == 0:
                    ax.set_title(ml)
                if c_i == 0:
                    ax.set_ylabel(mode.replace("_", " ").title())
                ax.grid(axis="y", linestyle="--")
                ax.spines["top"].set_visible(False)
                ax.spines["right"].set_visible(False)
        fig.suptitle("TRUE Reference Fidelity Head-to-Head (coupled_physics=True, dt=1s, Seed 950001, Normal)", fontsize=9.8, y=1.01)
        fig.tight_layout()
        _save(fig, "q1_fig7_reference_sota_head2head")

    # Fig 8: TRUE Reference Fidelity Combined Stress Head-to-Head (coupled_physics=True, dt=1s, Seed 950002, Combined)
    ref_comb = [
        r for r in all_rows
        if r.get("fidelity_class") == "reference_coupled_1s"
        and r.get("case") == "combined"
        and int(float(r.get("seed", 0))) == 950002
        and float(r.get("measure_min", 0)) == 720.0
        and (r.get("campaign") == "ref_ext_combined_20261218" or r.get("campaign") in ("v12_1_wave0_accept", "v12_1_wave1_screen"))
    ]
    if ref_comb:
        ref_labels_map = {
            "ranr_separate_20p": "RANR-AW (20p)",
            "w0_mean_learned": "RANR-AW (OptFix)",
            "w0_uniform": "RANR-AW (Unif)",
            "online_comp_beta": "RANR-AW (Beta)",
            "online_comp_ema": "RANR-AW (EMA)",
            "nearest_v12_1": "Nearest",
            "random_feasible": "Random",
            "queue_aware": "Queue-Aware",
            "mect": "MECT",
            "intention_aware": "Intention-Aware",
            **LABELS,
        }
        fig, axes = plt.subplots(2, 3, figsize=(11.4, 5.6), sharey="col")
        metrics = [("J", "Objective $J$ (↓)"), ("mean_wait_min", "Mean Wait (min)"), ("p95_wait_min", "P95 Wait (min)")]
        for r_i, mode in enumerate(("fixed_station", "mobile_robot")):
            sub = sorted([r for r in ref_comb if r["mode"] == mode], key=lambda x: float(x["J"]))
            xs = np.arange(len(sub))
            cols = [
                "#0072B2" if r["label"].startswith(("ranr", "w0_", "online_comp_beta"))
                else PALETTE.get(r["label"], "#7F7F7F" if "nearest" in r["label"] else "#999999")
                for r in sub
            ]
            for c_i, (mk, ml) in enumerate(metrics):
                ax = axes[r_i][c_i]
                vals = [float(r[mk]) for r in sub]
                ax.bar(xs, vals, color=cols, edgecolor="black", linewidth=0.5)
                ax.set_xticks(xs)
                ax.set_xticklabels([ref_labels_map.get(r["label"], r["label"]) for r in sub], rotation=35, ha="right", fontsize=7.0)
                if r_i == 0:
                    ax.set_title(ml)
                if c_i == 0:
                    ax.set_ylabel(mode.replace("_", " ").title())
                ax.grid(axis="y", linestyle="--")
                ax.spines["top"].set_visible(False)
                ax.spines["right"].set_visible(False)
        fig.suptitle("TRUE Reference Fidelity Combined Stress Head-to-Head (coupled_physics=True, dt=1s, Seed 950002)", fontsize=9.8, y=1.01)
        fig.tight_layout()
        _save(fig, "q1_fig8_reference_combined_stress")

    return written


def main() -> int:
    parser = argparse.ArgumentParser(description="IEEE-style benchmark comparison figure generator.")
    parser.add_argument("--csv", help="Path to results/processed/<exp>_summary.csv")
    parser.add_argument("--stem", help="Output filename stem inside figures/")
    parser.add_argument("--q1-suite", action="store_true", help="Generate full 6-figure Q1 publication suite.")
    parser.add_argument("--out-dir", default=str(ROOT / "figures"))
    args = parser.parse_args()
    if args.q1_suite:
        paths = generate_q1_suite(Path(args.out_dir))
    elif args.csv and args.stem:
        paths = plot_comparison(Path(args.csv), Path(args.out_dir), args.stem)
    else:
        raise SystemExit("Pass --q1-suite or both --csv and --stem")
    for p in paths:
        print(f"WROTE {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
