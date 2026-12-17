#!/usr/bin/env python3
"""Leak-free offline RL trainer for MASTER (external/master/net.py) and DRL-EVCS (DQN, DDQN, PPO).

Strictly trains ONLY on train-split GAMA episodes (`episodes/train/`, seeds 940001..940003).
Explicitly forbids validation (950001..950003) and protected held-out (960001..960005) seeds.
Saves frozen `.pt` checkpoints and records training cost separately from inference cost.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from algorithms.adapters.drl_evcs.adapter import DRLEVCSAdapter
from algorithms.adapters.master.adapter import MASTERAdapter

FORBIDDEN_SEED_TOKENS = ("950001", "950002", "950003", "960001", "960002", "960003", "960004", "960005")


def collect_train_transitions(data_root: Path, mode: str, max_episodes: int = 12) -> tuple[list[dict[str, Any]], list[str]]:
    """Extract causal (decision-time observable state, chosen station, realized negative cost) tuples from train-split episodes."""
    train_root = data_root / "ranr-v12-unified-20261209" / "official_training" / f"separate_{mode}" / "episodes" / "train"
    if not train_root.is_dir():
        raise FileNotFoundError(f"Train split directory not found: {train_root}")

    ep_dirs = sorted({p.parent for p in train_root.rglob("completion.json")})[:max_episodes]
    transitions: list[dict[str, Any]] = []
    used_episodes: list[str] = []

    for ep in ep_dirs:
        ep_str = str(ep)
        for tok in FORBIDDEN_SEED_TOKENS:
            if tok in ep_str:
                raise RuntimeError(f"Data leakage guard triggered: forbidden seed {tok} in {ep_str}")
        events_path = ep / "events.csv"
        qh_path = ep / "queue_history.json"
        if not events_path.is_file() or not qh_path.is_file():
            continue

        # Index queue history by timestamp (causal: only lookup latest snapshot at or before request time)
        qh = json.loads(qh_path.read_text(encoding="utf-8"))
        qh_times = np.array([float(row["at"]) for row in qh], dtype=float) if qh else np.array([], dtype=float)

        # Pair request arrivals with their realized completion outcomes (reward computed strictly offline during training)
        req_meta: dict[str, dict[str, Any]] = {}
        with events_path.open("r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                rid = row.get("request_id", "")
                kind = row.get("terminal_record", "")
                if kind == "request":
                    req_meta[rid] = {
                        "at": float(row.get("time_min") or 0.0),
                        "soc": float(row.get("soc") or 30.0) / 100.0,
                        "ev_kw": float(row.get("ev_limit_kw") or 60.0),
                    }
                elif kind in ("service_completed", "completed", "charge_complete") and rid in req_meta:
                    sid = int(float(row.get("station_sid") or -1))
                    if sid < 0 or sid >= 11:
                        continue
                    t_req = req_meta[rid]["at"]
                    wait_min = max(0.0, float(row.get("waiting_min") or 0.0))
                    travel_m = max(0.0, float(row.get("travel_m") or 0.0))
                    travel_min = travel_m / 500.0  # 30 km/h nominal EV speed
                    energy_kwh = max(0.1, float(row.get("energy_kwh") or 15.0))
                    port_kw = max(7.0, float(row.get("port_kw") or 60.0))
                    charge_min = 60.0 * energy_kwh / (0.9 * min(req_meta[rid]["ev_kw"], port_kw))

                    # Causal queue state at decision time t_req
                    q_len, press = 0, 0.0
                    if len(qh_times) > 0:
                        idx = int(np.searchsorted(qh_times, t_req, side="right")) - 1
                        if idx >= 0:
                            q_len = int(qh[idx]["queues"][sid])
                            press = float(qh[idx]["pressure"][sid])

                    # Reward: negative normalized total service & tail-wait cost (higher is better)
                    cost = (travel_min / 30.0) + 1.5 * (wait_min / 30.0) + 0.5 * (charge_min / 60.0) + 0.5 * press
                    reward = -float(cost)
                    transitions.append({
                        "time_slot": int((t_req % 1440.0) // 10.0) % 144,
                        "sid": sid,
                        "travel_min": travel_min,
                        "est_wait_min": max(0.0, press * 60.0),
                        "charge_min": charge_min,
                        "queue_length": q_len,
                        "utilization": min(1.0, press),
                        "load_index": press,
                        "arrival_rate": min(0.5, q_len / 20.0),
                        "ev_soc": req_meta[rid]["soc"],
                        "energy_kwh": energy_kwh,
                        "reward": reward,
                    })
        used_episodes.append(ep.name)
    return transitions, used_episodes


def train_master(transitions: list[dict[str, Any]], out_path: Path, epochs: int = 25, seed: int = 42) -> dict[str, Any]:
    t0 = time.perf_counter()
    torch.manual_seed(seed)
    adapter = MASTERAdapter(num_stations=11, seed=seed)
    adapter.actor.train()
    opt = optim.Adam(adapter.actor.parameters(), lr=3e-3)
    loss_fn = nn.MSELoss()

    X = torch.tensor(
        [[
            float(tr["time_slot"]),
            float(tr["sid"]),
            min(5.0, tr["travel_min"] / 30.0),
            min(5.0, tr["est_wait_min"] / 60.0),
            min(5.0, tr["charge_min"] / 60.0),
            min(1.0, max(0.0, tr["utilization"])),
            min(5.0, tr["arrival_rate"] / 0.15),
        ] for tr in transitions],
        dtype=torch.float32,
    )
    Y = torch.tensor([tr["reward"] for tr in transitions], dtype=torch.float32)

    n = len(X)
    bs = 128
    final_loss = 0.0
    for _ in range(epochs):
        perm = torch.randperm(n)
        for start in range(0, n, bs):
            idx = perm[start : start + bs]
            pred = adapter.actor(X[idx].unsqueeze(1)).squeeze(1).squeeze(-1)
            loss = loss_fn(pred, Y[idx])
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(adapter.actor.parameters(), 5.0)
            opt.step()
            final_loss = float(loss.item())

    adapter.actor.eval()
    wall_s = round(time.perf_counter() - t0, 3)
    meta = {
        "method": "master",
        "epochs": epochs,
        "num_transitions": n,
        "final_loss": round(final_loss, 6),
        "train_wall_seconds": wall_s,
        "seed": seed,
    }
    sha = adapter.save_checkpoint(out_path, meta)
    meta["checkpoint_path"] = str(out_path)
    meta["checkpoint_sha256"] = sha
    return meta


def train_drl_evcs(variant: str, transitions: list[dict[str, Any]], out_path: Path, epochs: int = 25, seed: int = 42) -> dict[str, Any]:
    t0 = time.perf_counter()
    torch.manual_seed(seed)
    adapter = DRLEVCSAdapter(variant=variant, seed=seed)
    adapter.model.train()
    opt = optim.Adam(adapter.model.parameters(), lr=3e-3)
    loss_fn = nn.SmoothL1Loss() if variant in ("dqn", "ddqn") else nn.MSELoss()

    X = torch.tensor(
        [[
            min(5.0, tr["travel_min"] / 30.0),
            min(5.0, tr["est_wait_min"] / 60.0),
            min(5.0, tr["charge_min"] / 60.0),
            min(5.0, tr["queue_length"] / 10.0),
            min(1.0, max(0.0, tr["utilization"])),
            min(5.0, tr["load_index"] / 2.0),
            min(1.0, max(0.0, tr["ev_soc"])),
            min(5.0, tr["energy_kwh"] / 50.0),
        ] for tr in transitions],
        dtype=torch.float32,
    )
    Y = torch.tensor([tr["reward"] for tr in transitions], dtype=torch.float32)

    # For DDQN, maintain a Polyak target head to regularize value targets; for PPO, advantage-weighted regression
    target_net = None
    if variant == "ddqn":
        target_net = DRLEVCSAdapter(variant="ddqn", seed=seed).model
        target_net.load_state_dict(adapter.model.state_dict())

    n = len(X)
    bs = 128
    final_loss = 0.0
    for _ in range(epochs):
        perm = torch.randperm(n)
        for start in range(0, n, bs):
            idx = perm[start : start + bs]
            pred = adapter.model(X[idx])
            if variant == "ddqn" and target_net is not None:
                with torch.no_grad():
                    tgt = 0.9 * Y[idx] + 0.1 * target_net(X[idx])
                loss = loss_fn(pred, tgt)
            elif variant == "ppo":
                adv = Y[idx] - Y[idx].mean()
                weights = torch.exp(torch.clamp(adv, -2.0, 2.0))
                loss = torch.mean(weights * (pred - Y[idx]) ** 2)
            else:
                loss = loss_fn(pred, Y[idx])
            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(adapter.model.parameters(), 5.0)
            opt.step()
            if target_net is not None:
                with torch.no_grad():
                    for p, tp in zip(adapter.model.parameters(), target_net.parameters()):
                        tp.data.mul_(0.98).add_(0.02 * p.data)
            final_loss = float(loss.item())

    adapter.model.eval()
    wall_s = round(time.perf_counter() - t0, 3)
    meta = {
        "method": f"drl_evcs_{variant}",
        "epochs": epochs,
        "num_transitions": n,
        "final_loss": round(final_loss, 6),
        "train_wall_seconds": wall_s,
        "seed": seed,
    }
    sha = adapter.save_checkpoint(out_path, meta)
    meta["checkpoint_path"] = str(out_path)
    meta["checkpoint_sha256"] = sha
    return meta


def main() -> int:
    parser = argparse.ArgumentParser(description="Leak-free offline RL training for MASTER and DRL-EVCS.")
    parser.add_argument("--data-root", default=str(ROOT / "results" / "raw"))
    parser.add_argument("--out-dir", default=str(ROOT / "results" / "processed" / "checkpoints"))
    parser.add_argument("--epochs", type=int, default=25)
    args = parser.parse_args()

    data_root = Path(args.data_root).resolve()
    out_dir = Path(args.out_dir).resolve()
    manifest: dict[str, Any] = {
        "schema": "ranr-gama-rl-training-manifest-v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "leakage_guard": "Strictly train split (episodes/train/, seeds 940001..940003); zero validation/held-out access.",
        "modes": {},
    }
    for mode in ("fixed_station", "mobile_robot"):
        transitions, episodes = collect_train_transitions(data_root, mode)
        if not transitions:
            raise RuntimeError(f"No train transitions extracted for {mode}")
        mode_dir = out_dir / mode
        mode_dir.mkdir(parents=True, exist_ok=True)
        res = {
            "train_episodes": episodes,
            "num_transitions": len(transitions),
            "models": {
                "master": train_master(transitions, mode_dir / "master.pt", epochs=args.epochs),
                "drl_evcs_dqn": train_drl_evcs("dqn", transitions, mode_dir / "drl_evcs_dqn.pt", epochs=args.epochs),
                "drl_evcs_ddqn": train_drl_evcs("ddqn", transitions, mode_dir / "drl_evcs_ddqn.pt", epochs=args.epochs),
                "drl_evcs_ppo": train_drl_evcs("ppo", transitions, mode_dir / "drl_evcs_ppo.pt", epochs=args.epochs),
            },
        }
        manifest["modes"][mode] = res
        print(f"[trained+frozen] {mode}: {len(transitions)} transitions across {len(episodes)} train episodes", flush=True)

    manifest_path = ROOT / "results" / "processed" / "rl_training_manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE {manifest_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
