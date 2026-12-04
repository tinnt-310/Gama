#!/usr/bin/env python3
"""Persistent, self-contained 7-day Collect Training Data Supervisor for Windows.

Runs independently of Antigravity via Windows Task Scheduler (\\GamaCollect7D) with:
  - In-repo portable Native Java Kernel (extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar)
  - OSGi-isolated launcher (src/ranr/gama/launcher.py)
  - Official 7-day Collect protocol (configs/gama/calibration_7day.json: 360/10080/360 = 10800 min)
  - Sequential execution: fixed_station -> strict verify/seal -> publish -> mobile_robot -> verify/seal -> publish
  - Continuous state files: MISSION_STATE.json, PROGRESS.json, HEALTH.json, ERRORS.json, VALIDATION.json
  - Bounded retry & non-fatal classification of GAMA 1.9.3 known MemoryUtils display warning
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
from dataclasses import asdict, replace
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any
import xml.etree.ElementTree as ET

if os.name == "nt":
    import msvcrt

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

MISSION_DIR = ROOT / "outputs" / "gama_ranr" / "mission_windows"
COLLECT_ROOT = ROOT / "outputs" / "gama_ranr" / "collection_7d"
CALIBRATION_7D_CONFIG = ROOT / "configs" / "gama" / "calibration_7day.json"
SYNC_SCRIPT = ROOT / "scripts" / "gama_github_sync.py"
MAX_ATTEMPTS_PER_MODE = 2
POLL_INTERVAL_SECONDS = 30.0
STALL_TIMEOUT_SECONDS = 1800.0  # 30 minutes without progress advance


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def local_now_str() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class SingleInstanceLock:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._fh: Any = None

    def __enter__(self) -> "SingleInstanceLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = self.path.open("a+b")
        fh.seek(0, os.SEEK_END)
        if fh.tell() == 0:
            fh.write(b" ")
            fh.flush()
        fh.seek(0)
        try:
            if os.name == "nt":
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            fh.close()
            raise RuntimeError(f"Another Collect 7D supervisor already holds {self.path}") from exc
        fh.seek(0)
        fh.truncate()
        fh.write(json.dumps({"pid": os.getpid(), "started_at": utc_now_iso()}).encode("utf-8"))
        fh.flush()
        self._fh = fh
        return self

    def __exit__(self, *_: Any) -> None:
        if self._fh is None:
            return
        try:
            self._fh.seek(0)
            if os.name == "nt":
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        try:
            self._fh.close()
        finally:
            self._fh = None


def query_process_stats(pid: int) -> dict[str, Any]:
    """Read live CPU seconds and RAM working set MB for a child process on Windows."""
    if os.name != "nt" or pid <= 0:
        return {}
    try:
        class FILETIME(ctypes.Structure):
            _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

        class PMC(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        handle = ctypes.windll.kernel32.OpenProcess(0x1000 | 0x0400, False, int(pid))
        if not handle:
            return {}
        try:
            c, e, k, u = FILETIME(), FILETIME(), FILETIME(), FILETIME()
            cpu_s = 0.0
            if ctypes.windll.kernel32.GetProcessTimes(handle, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
                cpu_s = round((((u.dwHighDateTime << 32) | u.dwLowDateTime) + ((k.dwHighDateTime << 32) | k.dwLowDateTime)) / 1e7, 2)
            pmc = PMC()
            pmc.cb = ctypes.sizeof(PMC)
            ws_mb = 0.0
            peak_mb = 0.0
            if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                ws_mb = round(pmc.WorkingSetSize / (1024 * 1024), 1)
                peak_mb = round(pmc.PeakWorkingSetSize / (1024 * 1024), 1)
            return {"cpu_seconds": cpu_s, "ram_ws_mb": ws_mb, "ram_peak_mb": peak_mb}
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    except Exception:
        return {}


def log_line(msg: str) -> None:
    MISSION_DIR.mkdir(parents=True, exist_ok=True)
    line = f"[{local_now_str()}] {msg}\n"
    with (MISSION_DIR / "supervisor.log").open("a", encoding="utf-8") as fh:
        fh.write(line)
    print(line, end="", flush=True)


def run_single_mode(
    mode: str,
    *,
    seed: int,
    heap_mib: int,
    mission_state: dict[str, Any],
    errors_log: list[dict[str, Any]],
) -> dict[str, Any]:
    from ranr.gama.headless import RunConfig, provenance
    from ranr.gama.monitoring import classify_console
    from ranr.gama.native_kernel import registration as kernel_reg
    from ranr.gama.session import complete as session_complete, prepare as session_prepare

    base_cfg = RunConfig.load(CALIBRATION_7D_CONFIG)
    cfg = replace(
        base_cfg,
        charging_system_mode=mode,
        seed=seed,
        recommendation_method="Shortest Path",
        development=False,
        calibrating=True,
        render=False,
        trace=True,
    )
    total_minutes = int(cfg.warmup_minutes + cfg.measure_minutes + cfg.deadline_minutes)

    ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_id = f"collect7d_{mode}_{seed}_{ts}"
    run_dir = COLLECT_ROOT / mode / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    # Save session_request.json compatible with official session.prepare/complete
    k_info = kernel_reg()
    src_prov = provenance()
    req_payload = {
        "schema": 1,
        "experiment_kind": "collection",
        "run_id": run_id,
        "config": asdict(cfg),
        "native_kernel": k_info,
        "source": src_prov,
    }
    atomic_write_json(run_dir / "session_request.json", req_payload)

    # Build headless XML plan via OSGi-isolated scripts/gama.py
    xml_path = run_dir / "plan.xml"
    headless_out = run_dir / "headless_out"
    env = os.environ.copy()
    venv_scripts = str(ROOT / ".venv" / "Scripts")
    env["PATH"] = venv_scripts + os.pathsep + env.get("PATH", "")
    env["PYTHONPATH"] = str(SRC)
    env["RANR_WORKSPACE"] = str(ROOT)
    env["RANR_JAVA_HEAP_MIB"] = str(heap_mib)
    env["RANR_JAVA_INITIAL_HEAP_MIB"] = "512"
    env["RANR_JAVA_GC"] = "g1"
    env["GAMA_HOME"] = env.get("GAMA_HOME", r"C:\Program Files\Gama")

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    log_line(f"[{mode}] Generating headless XML plan -> {xml_path}")
    xml_res = subprocess.run(
        [sys.executable, str(ROOT / "scripts/gama.py"), "-xml", "Collect training data", str(ROOT / "models/main.gaml"), str(xml_path)],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )
    if xml_res.returncode != 0 or not xml_path.is_file():
        raise RuntimeError(f"XML generation failed ({xml_res.returncode}): {xml_res.stdout[-500:]} {xml_res.stderr[-500:]}")

    # Inject exact official 7-day Collect parameters into XML
    tree = ET.parse(xml_path)
    params = {
        "ranr_method": ("STRING", cfg.method),
        "ranr_recommendation_method": ("STRING", cfg.recommendation_method),
        "charging_system_mode": ("STRING", cfg.charging_system_mode),
        "ranr_case": ("STRING", cfg.case),
        "ranr_run_id": ("STRING", run_id),
        "ranr_output": ("STRING", run_dir.as_posix()),
        "ranr_warmup": ("FLOAT", str(float(cfg.warmup_minutes))),
        "ranr_measure": ("FLOAT", str(float(cfg.measure_minutes))),
        "ranr_deadline": ("FLOAT", str(float(cfg.deadline_minutes))),
        "ranr_scenarios": ("INT", str(int(cfg.samples))),
        "ranr_development": ("BOOLEAN", "false"),
        "ranr_calibrating": ("BOOLEAN", "true"),
        "ranr_trace": ("BOOLEAN", "true"),
        "ranr_collection_seed": ("INT", str(int(cfg.seed))),
        "ranr_coupled_physics": ("BOOLEAN", "true"),
        "ranr_physical_substep": ("FLOAT", str(float(cfg.physical_substep_seconds))),
        "ranr_agent_query_cache": ("BOOLEAN", "true"),
        "initial_private_cars": ("INT", str(int(cfg.background_cars))),
        "initial_private_evs": ("INT", str(int(cfg.private_evs))),
        "initial_electric_taxis": ("INT", str(int(cfg.electric_taxis))),
    }
    for sim in tree.findall("Simulation"):
        sim.set("finalStep", str(total_minutes + 1))
        sim.set("seed", str(int(cfg.seed)))
        outs = sim.find("Outputs")
        if outs is not None:
            outs.clear()
        pnode = sim.find("Parameters")
        if pnode is None:
            pnode = ET.SubElement(sim, "Parameters")
        pnode.clear()
        for pname, (ptype, pval) in params.items():
            ET.SubElement(pnode, "Parameter", name=pname, var=pname, type=ptype, value=pval)
    tree.write(xml_path, encoding="utf-8", xml_declaration=True)

    # Prepare official session manifest before launch
    try:
        session_prepare(run_dir)
    except Exception as exc:
        log_line(f"[{mode}] session_prepare note: {exc}")

    # Launch headless simulation via OSGi-isolated scripts/gama.py (hidden window -> immune to console close 0xC000013A)
    launch_log = run_dir / "launch.log"
    started = time.monotonic()
    last_cycle = -1
    last_advance = time.monotonic()
    log_line(f"[{mode}] Launching GAMA 1.9.3 Native Headless ({total_minutes} min, heap={heap_mib} MiB) -> {run_dir}")

    with launch_log.open("w", encoding="utf-8") as log_fh:
        proc = subprocess.Popen(
            [sys.executable, str(ROOT / "scripts/gama.py"), str(xml_path), str(headless_out)],
            cwd=str(ROOT),
            env=env,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            creationflags=creationflags,
        )

        while proc.poll() is None:
            elapsed = time.monotonic() - started
            prog_path = run_dir / "native_progress.json"
            progress: dict[str, Any] = {}
            if prog_path.is_file():
                try:
                    progress = json.loads(prog_path.read_text(encoding="utf-8"))
                except Exception:
                    pass
            cycle = int(progress.get("cycle", 0) or 0)
            if cycle > last_cycle:
                last_cycle = cycle
                last_advance = time.monotonic()
            since_adv = time.monotonic() - last_advance
            pct = round(100.0 * cycle / max(1, total_minutes), 2)
            eta_h = round(((elapsed / cycle) * (total_minutes - cycle)) / 3600.0, 2) if cycle > 10 else None
            stats = query_process_stats(proc.pid)
            disk_gb = round(shutil.disk_usage(ROOT).free / (1024 ** 3), 2)

            atomic_write_json(MISSION_DIR / "PROGRESS.json", {
                "updated_at": utc_now_iso(),
                "mode": mode,
                "run_id": run_id,
                "run_dir": str(run_dir),
                "status": "RUNNING",
                "pid": proc.pid,
                "cycle": cycle,
                "total_minutes": total_minutes,
                "progress_percent": pct,
                "elapsed_seconds": round(elapsed, 1),
                "eta_hours": eta_h,
                "seconds_since_last_advance": round(since_adv, 1),
                "completed_requests": progress.get("completed_requests", 0),
                "native_progress": progress,
            })
            atomic_write_json(MISSION_DIR / "HEALTH.json", {
                "updated_at": utc_now_iso(),
                "supervisor_pid": os.getpid(),
                "child_pid": proc.pid,
                "mode": mode,
                "heap_mib_configured": heap_mib,
                "disk_free_gb_D": disk_gb,
                "process_stats": stats,
                "stall_seconds": round(since_adv, 1),
            })

            if since_adv > STALL_TIMEOUT_SECONDS:
                log_line(f"[{mode}] STALL detected ({since_adv:.0f}s without progress); terminating PID {proc.pid}")
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise TimeoutError(f"{mode} stalled at cycle {cycle} for {since_adv:.0f}s")

            time.sleep(POLL_INTERVAL_SECONDS)

        exit_code = proc.returncode

    elapsed = round(time.monotonic() - started, 1)
    console_text = launch_log.read_text(encoding="utf-8", errors="replace")
    failures, warning_meta = classify_console(console_text)
    log_line(
        f"[{mode}] Process exited code={exit_code} elapsed={elapsed}s "
        f"known_mem_warnings={warning_meta['known_background_memory_warning_count']} fatal_markers={len(failures)}"
    )

    if exit_code != 0 or failures:
        err = {
            "timestamp": utc_now_iso(),
            "mode": mode,
            "run_id": run_id,
            "exit_code": exit_code,
            "fatal_markers": failures[:10],
            "warning_meta": warning_meta,
        }
        errors_log.append(err)
        atomic_write_json(MISSION_DIR / "ERRORS.json", {"errors": errors_log})
        raise RuntimeError(f"{mode} process failed (exit={exit_code}, fatal={len(failures)})")

    # Strict official dataset verification & sealing (never trust exit code 0 alone!)
    log_line(f"[{mode}] Running strict official verification (session.complete) -> {run_dir}")
    verified_record = session_complete(run_dir)
    if verified_record.get("dataset_verified") is not True:
        raise RuntimeError(f"{mode} finished but dataset_verified is not True")

    # Trigger GitHub Release auto-publish immediately for this verified dataset
    pub_res = subprocess.run(
        [sys.executable, "-u", str(SYNC_SCRIPT), "auto-publish", "--json"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=creationflags,
    )
    log_line(f"[{mode}] auto-publish exited {pub_res.returncode}")

    return {
        "mode": mode,
        "status": "SEALED",
        "run_id": run_id,
        "run_dir": str(run_dir),
        "elapsed_seconds": elapsed,
        "warning_meta": warning_meta,
        "dataset_verified": True,
        "publish_exit_code": pub_res.returncode,
        "completed_at": utc_now_iso(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="GAMA Windows 7-Day Collect Persistent Supervisor")
    parser.add_argument("--seed", type=int, default=800001)
    parser.add_argument("--heap-mib", type=int, default=6144)
    parser.add_argument("--modes", nargs="+", default=["fixed_station", "mobile_robot"])
    args = parser.parse_args()

    MISSION_DIR.mkdir(parents=True, exist_ok=True)
    with SingleInstanceLock(MISSION_DIR / "supervisor.lock"):
        state_path = MISSION_DIR / "MISSION_STATE.json"
        state: dict[str, Any] = {
            "schema": 1,
            "machine_id": "windows",
            "state": "READY",
            "supervisor_pid": os.getpid(),
            "started_at": utc_now_iso(),
            "seed": args.seed,
            "heap_mib": args.heap_mib,
            "modes": args.modes,
            "results": {},
        }
        errors_log: list[dict[str, Any]] = []
        atomic_write_json(state_path, state)
        log_line(f"Supervisor started PID={os.getpid()} modes={args.modes} seed={args.seed} heap={args.heap_mib}MiB")

        for mode in args.modes:
            state["state"] = f"COLLECT_{mode.upper()}"
            state["updated_at"] = utc_now_iso()
            atomic_write_json(state_path, state)

            succeeded = False
            for attempt in range(1, MAX_ATTEMPTS_PER_MODE + 1):
                try:
                    res = run_single_mode(mode, seed=args.seed, heap_mib=args.heap_mib, mission_state=state, errors_log=errors_log)
                    state["results"][mode] = res
                    succeeded = True
                    break
                except Exception as exc:
                    log_line(f"[{mode}] Attempt {attempt}/{MAX_ATTEMPTS_PER_MODE} failed: {exc}")
                    errors_log.append({"timestamp": utc_now_iso(), "mode": mode, "attempt": attempt, "error": str(exc)})
                    atomic_write_json(MISSION_DIR / "ERRORS.json", {"errors": errors_log})
                    if attempt < MAX_ATTEMPTS_PER_MODE:
                        time.sleep(30)
            if not succeeded:
                state["state"] = "FAILED"
                state["failed_mode"] = mode
                state["updated_at"] = utc_now_iso()
                atomic_write_json(state_path, state)
                return 1

        state["state"] = "COMPLETE"
        state["completed_at"] = utc_now_iso()
        atomic_write_json(state_path, state)
        log_line("All 7-day Collect modes SEALED and published.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
