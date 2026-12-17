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


def main() -> int:
    parser = argparse.ArgumentParser(description="IEEE-style benchmark comparison figure generator.")
    parser.add_argument("--csv", required=True, help="Path to results/processed/<exp>_summary.csv")
    parser.add_argument("--stem", required=True, help="Output filename stem inside figures/")
    parser.add_argument("--out-dir", default=str(ROOT / "figures"))
    args = parser.parse_args()
    paths = plot_comparison(Path(args.csv), Path(args.out_dir), args.stem)
    for p in paths:
        print(f"WROTE {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
