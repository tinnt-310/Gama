"""Production RANR-AW V12 Joint Mode-Biased Shared (T-C 24p) / Pure Shared (20p) / Separate CMA-ES Training Controller.

Features:
  - Single-instance exclusive file lock (prevents duplicate training runs on same output dir).
  - Real GAMA 1.9.3 headless evaluation via `ranr.gama.headless.run()` (with parallel workers).
  - Exact 24p -> Fixed/Robot 20p mode folding (`s_0 == 1.0` invariant verified) + direct 24p support.
  - Independent objective recomputation directly from raw `intent_outcomes.json` & `metrics.json`.
  - Exact 5-tier lexicographic ranking (`rank_fitness_vectors`) + frozen positive `J_F_ref, J_R_ref`.
  - Strict failed-episode rejection (never zero cost, never partial cohort CMA-ES tell).
  - Atomic checkpoint writes (`tmp -> fsync -> os.replace`) preserving FULL CMA-ES state & RNG + SHA-256 receipts.
  - Complete live telemetry: OFFICIAL_TRAINING_STATUS.json, TRAINING_PROGRESS.json, TRAINING_HISTORY.jsonl,
    CANDIDATE_EVALUATION_LEDGER.jsonl, VALIDATION_HISTORY.jsonl, OPTIMIZER_STATE.json,
    TRAINING_CHECKPOINT_MANIFEST.json, RESOURCE_USAGE.jsonl.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, replace
import fcntl
import hashlib
import json
import math
import os
import pickle
import shutil
import subprocess
import time
from pathlib import Path
import numpy as np

from ..paths import ROOT, digest, write_json
from .contracts import (
    OBJECTIVE_CONFIG_HASH,
    OBJECTIVE_VERSION,
    rank_fitness_vectors,
    recompute_intent_metrics,
    planned_ev_days as raw_planned_ev_days,
)
from .headless import (
    RunConfig,
    fold_mode_biased_parameters,
    parameter_record,
    provenance,
    run as gama_run,
)


def atomic_write_bytes(path: Path, data: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp"
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    return hashlib.sha256(data).hexdigest()


def atomic_write_json(path: Path, obj) -> str:
    return atomic_write_bytes(path, (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def append_jsonl(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")
        f.flush()


def independent_recompute_fitness(folder: Path, metrics: dict) -> dict:
    """Independently recompute 5-tier fitness from raw intent_outcomes.json + configuration.json (never circular)."""
    cfg = json.loads((folder / "configuration.json").read_text())
    native_vector = metrics.get("fitness_vector")
    if (metrics.get("fitness_valid") is not True or not isinstance(native_vector, list)
            or len(native_vector) != 5 or any(isinstance(x, bool) or not isinstance(x, (int, float))
                                            or not math.isfinite(x) or x < 0 for x in native_vector)):
        raise ValueError(f"Invalid native fitness cannot be recomputed as valid: {folder}")
    start = float(cfg["warmup_minutes"])
    end = start + float(cfg["measure_minutes"])
    intents = json.loads((folder / "intent_outcomes.json").read_text())
    read_raw = lambda name: json.loads((folder / name).read_text())
    history = read_raw("queue_history.json")
    if float(cfg["step_seconds"]) != 60.0 or not history:
        raise ValueError("Independent full-peak fitness requires registered 60s world observation history")
    pressures = [float(x) for row in history for x in row["pressure"]]
    if not pressures or any(not math.isfinite(x) or not 0 <= x <= 1 for x in pressures):
        raise ValueError("Invalid raw physical queue pressure history")
    pressure = max(pressures)
    planned_ev_days = raw_planned_ev_days(read_raw("initial_fleet.json"), read_raw("traffic_plan.json"), start, end)
    if (abs(pressure - float(metrics["queue_pressure"])) > 1e-7
            or not math.isclose(planned_ev_days, float(metrics["planned_ev_days"]), rel_tol=1e-8, abs_tol=1e-7)):
        raise ValueError("Fitness pressure/exposure differs from independent raw ledgers")
    if planned_ev_days <= 0.0:
        raise ValueError(f"Non-positive planned_ev_days in {folder}")

    recomp = recompute_intent_metrics(intents, start, end, pressure)
    cohort = [r for r in intents if start <= float(r["issued_min"]) < end]
    if not cohort:
        raise ValueError(f"Empty measurement intent cohort in {folder}")
    not_on_time = sum(1 for r in cohort if not r.get("on_time"))
    if len({r["intent_id"] for r in intents}) != len(intents):
        raise ValueError("Duplicate intent outcomes cannot enter fitness")
    unmet_kwh = sum(0.0 if r["energy_complete"] else max(0.0, float(r["requested_kwh"]) - float(r["delivered_kwh"])) for r in cohort)
    stranded_ids = read_raw("stranded_ev_ids.json")
    if len(set(stranded_ids)) != len(stranded_ids):
        raise ValueError("Duplicate stranded EV identity")
    stranded = len(stranded_ids)
    mobility = read_raw("mobility_outcomes.json")
    activities = read_raw("activity_plan.json")
    if len({r["activity_id"] for r in mobility}) != len(mobility) or {r["activity_id"] for r in mobility} != {r["activity_id"] for r in activities}:
        raise ValueError("Incomplete or duplicate raw mobility cohort")
    mob_unserved = sum(start <= float(r["at"]) < end and r["status"] != "completed" for r in mobility)
    if stranded != metrics["stranded_vehicle_count"] or mob_unserved != metrics["mobility_unserved_count"]:
        raise ValueError("Fitness stranded/mobility counts differ from raw ledgers")
    vec = [
        stranded / planned_ev_days,
        mob_unserved / planned_ev_days,
        not_on_time / planned_ev_days,
        unmet_kwh / planned_ev_days,
        float(recomp["operational_objective"]),
    ]
    if any(not math.isfinite(x) for x in vec):
        raise ValueError(f"Non-finite recomputed fitness vector in {folder}: {vec}")

    # Cross-check against GAMA native metrics when official 360m drain completed
    if metrics.get("fitness_valid") and metrics.get("fitness_vector") is not None:
        nat = [float(x) for x in metrics["fitness_vector"]]
        for idx, (a, b) in enumerate(zip(vec, nat)):
            if abs(a - b) > 1e-4:
                raise ValueError(f"Independent recomputation mismatch tier {idx}: recomputed={a} vs native={b} in {folder}")

    return {
        "fitness_vector": [round(x, 8) for x in vec],
        "operational_objective": round(float(recomp["operational_objective"]), 8),
        "components": recomp["objective_components"],
        "measurement_intent_count": recomp["measurement_intent_count"],
        "mean_completed_time_min": recomp["mean_completed_time_min"],
        "mean_wait_min": recomp["mean_wait_min"],
        "p95_wait_min": recomp["p95_wait_min"],
        "queue_pressure": pressure,
        "planned_ev_days": planned_ev_days,
        "stranded_vehicle_count": stranded,
        "mobility_unserved_count": mob_unserved,
        "not_on_time_count": not_on_time,
        "unmet_kwh": round(unmet_kwh, 6),
    }


def aggregate_mode_episodes(ep_records: list[dict]) -> dict:
    if not ep_records:
        raise ValueError("Cannot aggregate empty episode list")
    vecs = np.array([r["recomputed"]["fitness_vector"] for r in ep_records], dtype=float)
    mean_vec = vecs.mean(axis=0).tolist()
    # Match contracts.aggregate_fitness: pooled counts / pooled EV-days in
    # tiers 1-4, and equal-episode mean of J. Mean normalized rates is biased
    # when scenarios have unequal planned exposure.
    exposure = sum(float(r["recomputed"]["planned_ev_days"]) for r in ep_records)
    if exposure <= 0 or not math.isfinite(exposure):
        raise ValueError("Invalid pooled planned exposure")
    for tier, count in enumerate(["stranded_vehicle_count", "mobility_unserved_count", "not_on_time_count", "unmet_kwh"]):
        mean_vec[tier] = sum(float(r["recomputed"][count]) for r in ep_records) / exposure
    return {
        "fitness_vector": [round(x, 8) for x in mean_vec],
        "operational_objective": round(float(mean_vec[4]), 8),
        "n_episodes": len(ep_records),
        "mean_completed_time_min": round(float(np.mean([r["recomputed"]["mean_completed_time_min"] for r in ep_records])), 3),
        "mean_wait_min": round(float(np.mean([r["recomputed"]["mean_wait_min"] for r in ep_records])), 3),
        "p95_wait_min": round(float(np.mean([r["recomputed"]["p95_wait_min"] for r in ep_records])), 3),
        "queue_pressure": round(float(np.mean([r["recomputed"]["queue_pressure"] for r in ep_records])), 5),
        "stranded_total": sum(int(r["recomputed"]["stranded_vehicle_count"]) for r in ep_records),
        "unmet_kwh_total": round(sum(float(r["recomputed"]["unmet_kwh"]) for r in ep_records), 4),
    }


def aggregate_joint_fitness(fixed_agg: dict, robot_agg: dict, j_f_ref: float, j_r_ref: float) -> list[float]:
    if j_f_ref <= 0.0 or j_r_ref <= 0.0:
        raise ValueError(f"Reference objectives must be strictly positive: J_F_ref={j_f_ref}, J_R_ref={j_r_ref}")
    vf = fixed_agg["fitness_vector"]
    vr = robot_agg["fitness_vector"]
    if (not math.isfinite(j_f_ref) or not math.isfinite(j_r_ref) or len(vf) != 5 or len(vr) != 5
            or any(not math.isfinite(x) or x < 0 for x in vf + vr)):
        raise ValueError("Invalid joint fitness/reference values")
    j_joint = 0.5 * (vf[4] / j_f_ref + vr[4] / j_r_ref)
    return [
        round(vf[0] + vr[0], 8),
        round(vf[1] + vr[1], 8),
        round(vf[2] + vr[2], 8),
        round(vf[3] + vr[3], 8),
        round(j_joint, 8),
    ]


class JointCMAES:
    """Self-contained exact-reproducible rank-invariant CMA-ES with full serializable state (no hidden globals)."""

    def __init__(self, dim: int, seed: int, sigma0: float = 0.4, popsize: int = 8, box: float = 3.0):
        self.dim = dim
        self.seed = seed
        self.sigma0 = sigma0
        self.popsize = popsize
        self.box = box
        self.rng = np.random.default_rng(seed)
        self.mean = np.zeros(dim, dtype=float)
        self.sigma = float(sigma0)
        self.C = np.eye(dim, dtype=float)
        self.pc = np.zeros(dim, dtype=float)
        self.ps = np.zeros(dim, dtype=float)
        self.generation = 0
        self.mu = max(2, popsize // 2)
        rw = np.array([math.log(self.mu + 0.5) - math.log(i + 1) for i in range(self.mu)])
        self.weights = rw / rw.sum()
        self.mueff = 1.0 / float(np.sum(self.weights ** 2))
        self.cc = (4.0 + self.mueff / dim) / (dim + 4.0 + 2.0 * self.mueff / dim)
        self.cs = (self.mueff + 2.0) / (dim + self.mueff + 5.0)
        self.c1 = 2.0 / ((dim + 1.3) ** 2 + self.mueff)
        self.cmu = min(1.0 - self.c1, 2.0 * (self.mueff - 2.0 + 1.0 / self.mueff) / ((dim + 2.0) ** 2 + self.mueff))
        self.damps = 1.0 + 2.0 * max(0.0, math.sqrt((self.mueff - 1.0) / (dim + 1.0)) - 1.0) + self.cs
        self.chiN = math.sqrt(dim) * (1.0 - 1.0 / (4.0 * dim) + 1.0 / (21.0 * dim * dim))

    def ask(self, include_zero_in_gen0: bool = True) -> list[np.ndarray]:
        evals, evecs = np.linalg.eigh(self.C)
        evals = np.maximum(evals, 1e-10)
        BD = evecs @ np.diag(np.sqrt(evals))
        pop = []
        for i in range(self.popsize):
            if self.generation == 0 and i == 0 and include_zero_in_gen0:
                pop.append(np.zeros(self.dim, dtype=float))
            else:
                z = self.rng.standard_normal(self.dim)
                x = np.clip(self.mean + self.sigma * (BD @ z), -self.box, self.box)
                pop.append(x)
        return pop

    def tell(self, pop: list[np.ndarray], fitness_vectors: list[list[float]]) -> list[float]:
        if len(pop) != self.popsize or len(fitness_vectors) != self.popsize:
            raise ValueError("Partial cohort tell is forbidden: full population required")
        ranks = rank_fitness_vectors(fitness_vectors)
        order = sorted(range(self.popsize), key=lambda i: (ranks[i], i))
        old_mean = self.mean.copy()
        self.mean = sum(self.weights[i] * pop[order[i]] for i in range(self.mu))
        y_w = (self.mean - old_mean) / max(1e-12, self.sigma)

        evals, evecs = np.linalg.eigh(self.C)
        evals = np.maximum(evals, 1e-10)
        invsqrtC = evecs @ np.diag(1.0 / np.sqrt(evals)) @ evecs.T
        self.ps = (1.0 - self.cs) * self.ps + math.sqrt(self.cs * (2.0 - self.cs) * self.mueff) * (invsqrtC @ y_w)
        norm_ps = float(np.linalg.norm(self.ps))
        hsig = 1.0 if (norm_ps / math.sqrt(1.0 - (1.0 - self.cs) ** (2 * (self.generation + 1))) < (1.4 + 2.0 / (self.dim + 1.0)) * self.chiN) else 0.0
        self.pc = (1.0 - self.cc) * self.pc + hsig * math.sqrt(self.cc * (2.0 - self.cc) * self.mueff) * y_w

        rank_mu = sum(
            self.weights[i] * np.outer((pop[order[i]] - old_mean) / max(1e-12, self.sigma),
                                       (pop[order[i]] - old_mean) / max(1e-12, self.sigma))
            for i in range(self.mu)
        )
        c1a = self.c1 * (1.0 - (1.0 - hsig * hsig) * self.cc * (2.0 - self.cc))
        self.C = (1.0 - c1a - self.cmu) * self.C + self.c1 * np.outer(self.pc, self.pc) + self.cmu * rank_mu
        self.C = 0.5 * (self.C + self.C.T)
        self.sigma = float(np.clip(self.sigma * math.exp((self.cs / self.damps) * (norm_ps / self.chiN - 1.0)), 0.03, 2.0))
        self.generation += 1
        return ranks

    def state_dict(self) -> dict:
        return {
            "dim": self.dim, "seed": self.seed, "sigma0": self.sigma0, "popsize": self.popsize, "box": self.box,
            "rng_state": self.rng.bit_generator.state,
            "mean": self.mean.tolist(), "sigma": self.sigma, "C": self.C.tolist(),
            "pc": self.pc.tolist(), "ps": self.ps.tolist(), "generation": self.generation,
        }

    @classmethod
    def from_state_dict(cls, st: dict) -> "JointCMAES":
        obj = cls(st["dim"], st["seed"], st["sigma0"], st["popsize"], st["box"])
        obj.rng.bit_generator.state = st["rng_state"]
        obj.mean = np.array(st["mean"], dtype=float)
        obj.sigma = float(st["sigma"])
        obj.C = np.array(st["C"], dtype=float)
        obj.pc = np.array(st["pc"], dtype=float)
        obj.ps = np.array(st["ps"], dtype=float)
        obj.generation = int(st["generation"])
        return obj


def _read_rss_mib() -> float:
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024.0, 2)
    except Exception:
        pass
    return 0.0


def run_joint_cmaes_training(
    protocol: dict,
    out_dir: Path,
    *,
    resume: bool = False,
    native_runner=None,
    before_episode=None,
) -> dict:
    """Execute or resume a single locked Joint Mode-Biased Shared (or Pure Shared / Separate) CMA-ES training run."""
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    lock_path = out_dir / ".training.lock"
    runner = native_runner or gama_run

    with lock_path.open("a+") as lock_f:
        try:
            fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError(f"Duplicate training controller blocked by lock: {lock_path}") from exc

        t_start = time.monotonic()
        prov = provenance()
        dim = int(protocol["parameter_dim"])
        mode_scope = protocol.get("modes", ["fixed_station", "mobile_robot"])
        cal_paths = protocol["calibrations"]
        cal_hashes = {m: digest(Path(cal_paths[m])) for m in mode_scope}
        reg_meta = {
            "source_commit": subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
            "source_hashes": prov,
            "parameter_dim": dim,
            "architecture": protocol["architecture"],
            "modes": mode_scope,
            "calibration_hashes": cal_hashes,
            "v12_flags": protocol["v12_flags"],
            "state_transform": protocol["v12_flags"].get("state_mode", "repaired"),
            "state_features_v12": ["bias", "mean_load_scaled", "mean_arrival_rate_scaled", "spatial_load_std_scaled", "mean_age_scaled"]
                if protocol["v12_flags"].get("state_mode", "repaired") == "repaired" else None,
            "train_scenarios": protocol["train_scenarios"],
            "val_scenarios": protocol["val_scenarios"],
            "optimizer_seed": int(protocol["optimizer_seed"]),
            "popsize": int(protocol["popsize"]),
            "max_generations": int(protocol["max_generations"]),
            "sigma0": float(protocol["sigma0"]),
            "horizon_config": protocol["horizon_config"],
            # Bind the entire protocol, including validation clock, certificates,
            # positive references, stopping rules, guards and resource budgets.
            "protocol": protocol,
            "calibration_certificate_hashes": {m: digest(Path(p)) for m, p in protocol.get("calibration_import_certificates", {}).items()},
        }
        reg_hash = hashlib.sha256(json.dumps(reg_meta, sort_keys=True).encode()).hexdigest()

        ckpt_path = out_dir / "checkpoint.pkl"
        if resume and not ckpt_path.is_file():
            raise ValueError("Resume requested but checkpoint is missing; refusing to restart optimizer")
        receipt_dir = out_dir / "checkpoint_receipts"
        receipt_dir.mkdir(parents=True, exist_ok=True)

        if resume and ckpt_path.is_file():
            receipt = json.loads((out_dir / "TRAINING_CHECKPOINT_MANIFEST.json").read_text())
            if receipt.get("sha256") != digest(ckpt_path):
                raise ValueError("Checkpoint digest mismatch; do not deserialize")
            state = pickle.loads(ckpt_path.read_bytes())
            if state.get("registration_hash") != reg_hash:
                raise ValueError("Incompatible checkpoint: source, calibration, dimension, or protocol hash changed")
            opt = JointCMAES.from_state_dict(state["optimizer"])
            refs = state["references"]
            pending_pop = [np.array(x, dtype=float) for x in state["pending_pop"]] if state.get("pending_pop") is not None else None
            history = list(state["history"])
            val_history = list(state["val_history"])
            best_overall = state["best_overall"]
            total_episodes_done = int(state["total_episodes_done"])
            no_improve_vals = int(state["no_improve_vals"])
            committed_records = list(state.get("candidate_records", []))
            # JSONL files are materialized views of the checkpoint. Remove only
            # uncommitted replay rows, preserving an immutable recovery copy.
            for name, rows in [("CANDIDATE_EVALUATION_LEDGER.jsonl", committed_records),
                               ("TRAINING_HISTORY.jsonl", history), ("VALIDATION_HISTORY.jsonl", val_history)]:
                path = out_dir / name
                desired = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode()
                if path.exists() and path.read_bytes() != desired:
                    recovery = out_dir / "recovery_history" / f"{time.time_ns()}_{name}"
                    atomic_write_bytes(recovery, path.read_bytes())
                atomic_write_bytes(path, desired)
        else:
            if ckpt_path.is_file() and not resume:
                raise FileExistsError(f"Checkpoint exists at {ckpt_path}; pass resume=True to continue")
            opt = JointCMAES(dim=dim, seed=int(protocol["optimizer_seed"]), sigma0=float(protocol["sigma0"]), popsize=int(protocol["popsize"]))
            refs = dict(protocol.get("frozen_references") or {})
            pending_pop = None
            history = []
            val_history = []
            best_overall = None
            total_episodes_done = 0
            no_improve_vals = 0
            committed_records = []

        workers = int(protocol.get("workers", 2))
        max_gens = int(protocol["max_generations"])
        patience = int(protocol.get("early_stopping_patience", 3))
        total_budget_eps = (
            max_gens * int(protocol["popsize"]) * len(protocol["train_scenarios"]) * len(mode_scope)
            + max_gens * 2 * len(protocol["val_scenarios"]) * len(mode_scope)
        )

        def make_run_config(mode: str, sc: dict, stage: str = "train") -> RunConfig:
            hz = protocol.get("val_horizon_config", protocol["horizon_config"]) if stage == "val" else protocol["horizon_config"]
            fl = protocol["v12_flags"]
            coupled = bool(hz.get("coupled_physics", True))
            pred_clk = bool(hz.get("prediction_physical_clock", coupled))
            return RunConfig(
                method="RANR-AW",
                recommendation_method="RANR-AW",
                case=sc["case"],
                seed=int(sc["seed"]),
                initial_hour=float(hz.get("initial_hour", 0.0)),
                warmup_minutes=float(hz["warmup_minutes"]),
                measure_minutes=float(hz["measure_minutes"]),
                deadline_minutes=float(hz["deadline_minutes"]),
                coupled_physics=coupled,
                physical_substep_seconds=float(hz.get("physical_substep_seconds", 1.0)),
                prediction_physical_clock=pred_clk,
                step_seconds=float(hz.get("step_seconds", 60.0)),
                samples=int(fl.get("samples", 32)),
                render=False,
                trace=bool(hz.get("trace", False)),
                development=bool(hz.get("development", True)),
                calibrating=False,
                charging_system_mode=mode,
                calibration=str(Path(cal_paths[mode]).resolve()),
                calibration_import_certificate=str(Path(protocol["calibration_import_certificates"][mode]).resolve()) if protocol.get("calibration_import_certificates") else "",
                delay_minutes=float(sc.get("delay_minutes", 0.5)),
                packet_loss=float(sc.get("packet_loss", 0.0)),
                duplicate_probability=float(sc.get("duplicate_probability", 0.0)),
                compliance=float(sc.get("compliance", 0.8)),
                incremental_externality=bool(fl.get("incremental_externality", True)),
                p2p_protocol=str(fl.get("p2p_protocol", "delta_ttl")),
                p2p_keyframe_every=int(fl.get("p2p_keyframe_every", 6)),
                state_mode=str(fl.get("state_mode", "repaired")),
                cost_mode=str(fl.get("cost_mode", "k0_linear")),
                policy_mode=str(fl.get("policy_mode", "r2_exposure_argmin")),
                use_nominal_prior=bool(fl.get("use_nominal_prior", False)),
                margin_delta=float(fl.get("margin_delta", 0.015)),
            )

        def eval_one_episode(mode: str, sc: dict, theta_full: list[float], ep_dir: Path, cand_id: str, stage: str = "train") -> dict:
            if before_episode is not None:
                before_episode(cand_id, mode, sc)
            eff_theta = fold_mode_biased_parameters(theta_full, mode) if dim == 24 else list(theta_full)
            cfg = make_run_config(mode, sc, stage=stage)
            t0 = time.monotonic()
            metrics = runner(cfg, eff_theta, ep_dir, resume=ep_dir.exists())
            wall = time.monotonic() - t0
            if native_runner is None or getattr(runner, "is_native", False):
                manifest = json.loads((ep_dir / "manifest.json").read_text())
                if (manifest.get("source") != prov or manifest.get("calibration_sha256") != cal_hashes[mode]
                        or manifest.get("parameters", {}).get("parameters") != eff_theta):
                    raise ValueError(f"Episode provenance/candidate/calibration differs from registered cohort: {ep_dir}")
            if not (ep_dir / "completion.json").is_file():
                raise ValueError(f"Episode missing completion receipt: {ep_dir}")
            comp = json.loads((ep_dir / "completion.json").read_text())
            if comp.get("status") != "complete":
                raise ValueError(f"Episode incomplete status={comp.get('status')}: {ep_dir}")
            # Every official episode must supply effective runtime bindings.
            eff_cfg_path = ep_dir / "effective_runtime_config.json"
            if not eff_cfg_path.is_file():
                raise ValueError(f"Missing effective runtime config: {ep_dir}")
            if eff_cfg_path.is_file():
                ec = json.loads(eff_cfg_path.read_text())
                fl = protocol["v12_flags"]
                if (ec.get("cost_mode") != fl.get("cost_mode")
                        or ec.get("policy_mode") != fl.get("policy_mode")
                        or ec.get("state_mode") != fl.get("state_mode")
                        or ec.get("p2p_protocol") != fl.get("p2p_protocol")
                        or bool(ec.get("incremental_externality")) != bool(fl.get("incremental_externality"))
                        or ec.get("coupled_physics") is not cfg.coupled_physics
                        or ec.get("prediction_physical_clock") is not cfg.prediction_physical_clock
                        or ec.get("step_seconds") != cfg.step_seconds
                        or ec.get("physical_substep_seconds") != cfg.physical_substep_seconds
                        or ec.get("p2p_keyframe_every") != cfg.p2p_keyframe_every
                        or ec.get("use_nominal_prior") is not cfg.use_nominal_prior):
                    raise ValueError(f"Silent runtime config fallback detected in {ep_dir}: {ec}")
            recomp = independent_recompute_fitness(ep_dir, metrics)
            return {
                "candidate_id": cand_id,
                "mode": mode,
                "scenario_id": sc["scenario_id"],
                "case": sc["case"],
                "seed": int(sc["seed"]),
                "ep_dir": str(ep_dir),
                "wall_seconds": round(wall, 2),
                "recomputed": recomp,
                "native_metrics_summary": {
                    "fitness_valid": metrics.get("fitness_valid"),
                    "operational_objective": metrics.get("operational_objective"),
                    "messages": metrics.get("messages"),
                    "communication_bytes": metrics.get("communication_bytes"),
                    "prediction_ms": metrics.get("prediction_ms"),
                },
            }

        def eval_candidates_batch(stage: str, gen_idx: int, cands: list[tuple[str, np.ndarray]], scenarios: list[dict]) -> list[dict]:
            nonlocal total_episodes_done
            jobs = []
            for cid, th in cands:
                th_list = [round(float(x), 8) for x in th.tolist()]
                for mode in mode_scope:
                    for sc in scenarios:
                        ep_dir = out_dir / "episodes" / stage / f"gen_{gen_idx:03d}" / cid / mode / sc["scenario_id"]
                        jobs.append((cid, th_list, mode, sc, ep_dir))
            ep_results = {}
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futs = {ex.submit(eval_one_episode, m, sc, thl, epd, cid, stage): (cid, m, sc["scenario_id"]) for cid, thl, m, sc, epd in jobs}
                for fut in as_completed(futs):
                    key = futs[fut]
                    ep_results[key] = fut.result()
                    total_episodes_done += 1

            records = []
            for cid, th in cands:
                th_list = [round(float(x), 8) for x in th.tolist()]
                th_hash = hashlib.sha256(json.dumps(th_list).encode()).hexdigest()[:16]
                per_mode = {}
                for mode in mode_scope:
                    eps = [ep_results[(cid, mode, sc["scenario_id"])] for sc in scenarios]
                    per_mode[mode] = aggregate_mode_episodes(eps)
                if len(mode_scope) == 2:
                    if not refs:
                        refs["J_F_ref"] = per_mode["fixed_station"]["operational_objective"]
                        refs["J_R_ref"] = per_mode["mobile_robot"]["operational_objective"]
                    joint_vec = aggregate_joint_fitness(per_mode["fixed_station"], per_mode["mobile_robot"], refs["J_F_ref"], refs["J_R_ref"])
                else:
                    joint_vec = per_mode[mode_scope[0]]["fitness_vector"]
                rec = {
                    "candidate_id": cid,
                    "stage": stage,
                    "generation": gen_idx,
                    "optimizer_seed": int(protocol["optimizer_seed"]),
                    "parameter_dim": dim,
                    "parameter_hash": th_hash,
                    "theta_full": th_list,
                    "theta_fixed_eff": fold_mode_biased_parameters(th_list, "fixed_station") if dim == 24 else th_list,
                    "theta_robot_eff": fold_mode_biased_parameters(th_list, "mobile_robot") if dim == 24 else th_list,
                    "per_mode": per_mode,
                    "joint_fitness_vector": joint_vec,
                    "joint_J": joint_vec[4],
                    "references": dict(refs),
                    "completed_at": time.strftime("%Y-%m-%dT%H:%M:%S+07:00"),
                }
                append_jsonl(out_dir / "CANDIDATE_EVALUATION_LEDGER.jsonl", rec)
                committed_records.append(rec)
                records.append(rec)
            return records

        def save_checkpoint(p_pop):
            st = {
                "schema": "ranr-v12-joint-cmaes-checkpoint-v1",
                "registration_hash": reg_hash,
                "registration": reg_meta,
                "optimizer": opt.state_dict(),
                "references": refs,
                "pending_pop": [x.tolist() for x in p_pop] if p_pop is not None else None,
                "history": history,
                "val_history": val_history,
                "best_overall": best_overall,
                "total_episodes_done": total_episodes_done,
                "no_improve_vals": no_improve_vals,
                "candidate_records": committed_records,
                "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S+07:00"),
            }
            sha = atomic_write_bytes(ckpt_path, pickle.dumps(st, protocol=5))
            rec_file = receipt_dir / f"gen_{opt.generation:03d}_{'pending' if p_pop is not None else 'done'}.json"
            atomic_write_json(rec_file, {"generation": opt.generation, "checkpoint_sha256": sha, "saved_at": st["saved_at"], "total_episodes_done": total_episodes_done})
            atomic_write_json(out_dir / "TRAINING_CHECKPOINT_MANIFEST.json", {"latest_checkpoint": str(ckpt_path), "sha256": sha, "generation": opt.generation, "receipt": str(rec_file)})
            atomic_write_json(out_dir / "OPTIMIZER_STATE.json", {
                "generation": opt.generation, "sigma": round(opt.sigma, 6),
                "mean_norm": round(float(np.linalg.norm(opt.mean)), 6),
                "cov_cond": round(float(np.linalg.cond(opt.C)), 4),
                "mean": [round(float(x), 6) for x in opt.mean.tolist()],
            })
            append_jsonl(out_dir / "RESOURCE_USAGE.jsonl", {
                "ts": st["saved_at"], "generation": opt.generation, "rss_mib": _read_rss_mib(),
                "disk_free_gib": round(shutil.disk_usage(out_dir).free / (1024 ** 3), 2),
                "elapsed_s": round(time.monotonic() - t_start, 2),
            })

        status_label = "RUNNING"
        while opt.generation < max_gens:
            gen_idx = opt.generation
            if pending_pop is None:
                pending_pop = opt.ask(include_zero_in_gen0=True)
                save_checkpoint(pending_pop)

            cands = [(f"g{gen_idx:03d}_c{i:02d}", pending_pop[i]) for i in range(len(pending_pop))]
            train_recs = eval_candidates_batch("train", gen_idx, cands, protocol["train_scenarios"])
            fvecs = [r["joint_fitness_vector"] for r in train_recs]
            ranks = opt.tell(pending_pop, fvecs)
            best_i = min(range(len(train_recs)), key=lambda i: (ranks[i], i))
            gen_best = train_recs[best_i]

            # Validation on best_x and optimizer mean
            val_cands = [(f"g{gen_idx:03d}_val_best", np.array(gen_best["theta_full"], dtype=float)), (f"g{gen_idx:03d}_val_mean", opt.mean.copy())]
            val_recs = eval_candidates_batch("val", gen_idx, val_cands, protocol["val_scenarios"])
            val_ranks = rank_fitness_vectors([r["joint_fitness_vector"] for r in val_recs])
            v_best = val_recs[min(range(len(val_recs)), key=lambda i: val_ranks[i])]

            improved = False
            if best_overall is None or tuple(v_best["joint_fitness_vector"]) < tuple(best_overall["joint_fitness_vector"]):
                best_overall = v_best
                no_improve_vals = 0
                improved = True
            else:
                no_improve_vals += 1

            gen_summary = {
                "generation": gen_idx,
                "train_best_id": gen_best["candidate_id"],
                "train_best_joint_vec": gen_best["joint_fitness_vector"],
                "val_selected_id": v_best["candidate_id"],
                "val_best_joint_vec": v_best["joint_fitness_vector"],
                "val_per_mode": v_best["per_mode"],
                "improved": improved,
                "sigma": round(opt.sigma, 6),
                "total_episodes_done": total_episodes_done,
                "elapsed_s": round(time.monotonic() - t_start, 2),
            }
            history.append(gen_summary)
            val_history.append(v_best)
            append_jsonl(out_dir / "TRAINING_HISTORY.jsonl", gen_summary)
            append_jsonl(out_dir / "VALIDATION_HISTORY.jsonl", v_best)

            pending_pop = None
            save_checkpoint(None)

            elapsed = time.monotonic() - t_start
            ep_rate = elapsed / max(1, total_episodes_done)
            rem_eps = max(0, total_budget_eps - total_episodes_done)
            atomic_write_json(out_dir / "TRAINING_PROGRESS.json", {
                "generation": opt.generation, "max_generations": max_gens,
                "completed_episodes": total_episodes_done, "total_budget_episodes": total_budget_eps,
                "sigma": round(opt.sigma, 6), "best_val_joint_vec": best_overall["joint_fitness_vector"],
                "best_val_per_mode": best_overall["per_mode"],
                "elapsed_seconds": round(elapsed, 2),
                "est_remaining_seconds": round(rem_eps * ep_rate, 1),
            })
            atomic_write_json(out_dir / "OFFICIAL_TRAINING_STATUS.json", {
                "status": "RUNNING", "generation": opt.generation, "max_generations": max_gens,
                "completed_episodes": total_episodes_done, "total_budget_episodes": total_budget_eps,
                "best_candidate_id": best_overall["candidate_id"], "best_val_joint_J": best_overall["joint_J"],
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S+07:00"),
            })

            if opt.sigma < 0.04 or no_improve_vals >= patience:
                status_label = "TRAINING_CONVERGED_EARLY_STOP"
                break

        if status_label == "RUNNING":
            status_label = "TRAINING_COMPLETE"

        # Export official model artifacts (24p shared + Fixed 20p + Robot 20p + Manifest)
        sel = best_overall
        th_full = sel["theta_full"]
        th_f = sel["theta_fixed_eff"]
        th_r = sel["theta_robot_eff"]
        shared_art = out_dir / "SHARED_POLICY_PARAMETERS.json"
        fixed_art = out_dir / "FIXED_STATION_PARAMETERS.json"
        robot_art = out_dir / "MOBILE_ROBOT_PARAMETERS.json"
        meta = {
            "source_commit": reg_meta["source_commit"],
            "architecture": protocol["architecture"],
            "selected_candidate_id": sel["candidate_id"],
            "calibration_hashes": cal_hashes,
            "v12_flags": protocol["v12_flags"],
            "state_transform": protocol["v12_flags"].get("state_mode", "repaired"),
            "state_features_v12": ["bias", "mean_load_scaled", "mean_arrival_rate_scaled", "spatial_load_std_scaled", "mean_age_scaled"]
                if protocol["v12_flags"].get("state_mode", "repaired") == "repaired" else None,
            "validation_joint_vector": sel["joint_fitness_vector"],
            "validation_per_mode": sel["per_mode"],
        }
        sha_sh = atomic_write_json(shared_art, parameter_record("RANR-AW", th_full, trained=True, mode_scope="shared", **meta))
        sha_fx = atomic_write_json(fixed_art, parameter_record("RANR-AW", th_f, trained=True, mode_scope="fixed_station", **meta))
        sha_rb = atomic_write_json(robot_art, parameter_record("RANR-AW", th_r, trained=True, mode_scope="mobile_robot", **meta))
        manifest = {
            "schema": "ranr-v12-official-trained-model-manifest-v1",
            "status": status_label,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S+07:00"),
            "architecture": protocol["architecture"],
            "parameter_dim": dim,
            "selected_candidate_id": sel["candidate_id"],
            "validation_joint_vector": sel["joint_fitness_vector"],
            "validation_per_mode": sel["per_mode"],
            "references": refs,
            "artifacts": {
                "shared_24p": {"path": str(shared_art), "sha256": sha_sh},
                "fixed_effective_20p": {"path": str(fixed_art), "sha256": sha_fx},
                "robot_effective_20p": {"path": str(robot_art), "sha256": sha_rb},
            },
            "source_commit": reg_meta["source_commit"],
            "calibration_hashes": cal_hashes,
            "total_episodes_done": total_episodes_done,
            "total_wall_seconds": round(time.monotonic() - t_start, 2),
        }
        atomic_write_json(out_dir / "OFFICIAL_TRAINED_MODEL_MANIFEST.json", manifest)
        atomic_write_json(out_dir / "OFFICIAL_TRAINING_STATUS.json", {
            "status": status_label, "generation": opt.generation, "max_generations": max_gens,
            "completed_episodes": total_episodes_done, "total_budget_episodes": total_budget_eps,
            "best_candidate_id": sel["candidate_id"], "best_val_joint_J": sel["joint_J"],
            "manifest": str(out_dir / "OFFICIAL_TRAINED_MODEL_MANIFEST.json"),
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S+07:00"),
        })
        return manifest
