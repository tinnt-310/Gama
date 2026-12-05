#!/usr/bin/env python3
"""Persistent, self-contained 7-day Collect Training Data Supervisor for Windows.

Runs independently of Antigravity via Windows Task Scheduler (\\GamaCollect7D) using
the EXACT canonical session entrypoint (scripts/run_session.py --kind collection)
matching Linux campaign.py:
  - In-repo portable Native Java Kernel (extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar)
  - OSGi-isolated launcher (src/ranr/gama/launcher.py)
  - Official 7-day Collect protocol (configs/gama/calibration_7day.json: 360/10080/360 = 10800 min)
  - Official session_prepare -> session_configure -> session_complete -> verification_receipt.json
  - Sequential execution: fixed_station -> verify/seal -> publish -> mobile_robot -> verify/seal -> publish
  - Continuous state files: MISSION_STATE.json, PROGRESS.json, HEALTH.json, ERRORS.json
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
from dataclasses import asdict, replace
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any

if os.name == "nt":
    import msvcrt

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

MISSION_DIR = ROOT / "outputs" / "gama_ranr" / "mission_windows"
COLLECT_ROOT = ROOT / "outputs" / "gama_ranr" / "collection_7d"
CALIBRATION_7D_CONFIG = ROOT / "configs" / "gama" / "calibration_7day.json"
RUN_SESSION_SCRIPT = ROOT / "scripts" / "run_session.py"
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


class PreventSystemSleep:
    """Prevent Windows idle sleep/hibernate while Collect runs without blocking manual user shutdown."""

    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001
    ES_AWAYMODE_REQUIRED = 0x00000040

    def __init__(self) -> None:
        self.active = False

    def __enter__(self) -> "PreventSystemSleep":
        if os.name == "nt":
            try:
                res = ctypes.windll.kernel32.SetThreadExecutionState(
                    self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED | self.ES_AWAYMODE_REQUIRED
                )
                if not res:
                    res = ctypes.windll.kernel32.SetThreadExecutionState(
                        self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED
                    )
                self.active = bool(res)
            except Exception:
                self.active = False
        return self

    def __exit__(self, *_: Any) -> None:
        if os.name == "nt" and self.active:
            try:
                ctypes.windll.kernel32.SetThreadExecutionState(self.ES_CONTINUOUS)
            except Exception:
                pass
            self.active = False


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


def _find_latest_progress(session_root: Path) -> tuple[Path | None, dict[str, Any]]:
    matches = sorted(session_root.rglob("native_progress.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not matches:
        return None, {}
    try:
        return matches[0].parent, json.loads(matches[0].read_text(encoding="utf-8"))
    except Exception:
        return matches[0].parent, {}


def run_single_mode(
    mode: str,
    *,
    seed: int,
    heap_mib: int,
    errors_log: list[dict[str, Any]],
) -> dict[str, Any]:
    from ranr.gama.headless import RunConfig

    base_cfg = RunConfig.load(CALIBRATION_7D_CONFIG)
    cfg = replace(
        base_cfg,
        charging_system_mode=mode,
        seed=seed,
        recommendation_method="Shortest Path",
        collection_policy="shortest_path",
        development=False,
        calibrating=True,
        render=False,
        trace=True,
    )
    total_minutes = int(cfg.warmup_minutes + cfg.measure_minutes + cfg.deadline_minutes)

    ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    session_root = COLLECT_ROOT / mode / f"session_7d_{mode}_{seed}_{ts}"
    cfg_file = MISSION_DIR / f"config_7d_{mode}_{seed}_{ts}.json"
    atomic_write_json(cfg_file, asdict(cfg))

    venv_py = ROOT / ".venv" / "Scripts" / "python.exe"
    py_exe = str(venv_py if venv_py.is_file() else Path(sys.executable))

    env = os.environ.copy()
    venv_scripts = str(ROOT / ".venv" / "Scripts")
    env["PATH"] = venv_scripts + os.pathsep + env.get("PATH", "")
    env["PYTHONPATH"] = str(SRC)
    env["RANR_WORKSPACE"] = str(ROOT)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env["RANR_JAVA_HEAP_MIB"] = str(heap_mib)
    env["RANR_JAVA_INITIAL_HEAP_MIB"] = str(min(2048, heap_mib)) if heap_mib >= 2048 else "512"
    env["RANR_JAVA_GC"] = "g1"
    env["GAMA_HOME"] = env.get("GAMA_HOME", r"C:\Program Files\Gama")

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    cmd = [
        py_exe,
        "-B",
        str(RUN_SESSION_SCRIPT),
        "--config",
        str(cfg_file),
        "--kind",
        "collection",
        "--output",
        str(session_root),
    ]
    run_log = MISSION_DIR / f"collect_{mode}_{ts}.log"
    started = time.monotonic()
    last_cycle = -1
    last_advance = time.monotonic()
    log_line(f"[{mode}] Launching canonical run_session.py ({total_minutes} min, heap={heap_mib} MiB) -> {session_root}")

    with run_log.open("w", encoding="utf-8") as log_fh:
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            env=env,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            creationflags=creationflags,
        )

        while proc.poll() is None:
            elapsed = time.monotonic() - started
            run_dir, progress = _find_latest_progress(session_root) if session_root.exists() else (None, {})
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
                "session_root": str(session_root),
                "run_dir": str(run_dir) if run_dir else None,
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
                "sleep_prevented": True,
            })

            if since_adv > STALL_TIMEOUT_SECONDS:
                log_line(f"[{mode}] STALL detected ({since_adv:.0f}s without progress); terminating PID {proc.pid}")
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                raise TimeoutError(f"{mode} stalled at cycle {cycle} for {since_adv:.0f}s")

            time.sleep(POLL_INTERVAL_SECONDS)

        exit_code = proc.returncode

    elapsed = round(time.monotonic() - started, 1)
    log_tail = run_log.read_text(encoding="utf-8", errors="replace")[-2000:]
    log_line(f"[{mode}] run_session.py exited code={exit_code} elapsed={elapsed}s")

    if exit_code != 0:
        err = {
            "timestamp": utc_now_iso(),
            "mode": mode,
            "session_root": str(session_root),
            "exit_code": exit_code,
            "log_tail": log_tail,
        }
        errors_log.append(err)
        atomic_write_json(MISSION_DIR / "ERRORS.json", {"errors": errors_log})
        raise RuntimeError(f"{mode} run_session.py failed (exit={exit_code}): {log_tail[-400:]}")

    manifests = list((session_root / "collection" / mode).glob("*/manifest.json"))
    if len(manifests) != 1:
        raise RuntimeError(f"{mode} expected 1 sealed manifest under {session_root}, found {len(manifests)}")
    manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
    if manifest.get("status") != "complete" or manifest.get("dataset_verified") is not True:
        raise RuntimeError(f"{mode} manifest not complete/verified: status={manifest.get('status')} verified={manifest.get('dataset_verified')}")

    # Immediately publish this verified dataset to GitHub Releases
    pub_res = subprocess.run(
        [py_exe, "-u", str(SYNC_SCRIPT), "auto-publish", "--json"],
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
        "run_dir": str(manifests[0].parent),
        "elapsed_seconds": elapsed,
        "dataset_verified": True,
        "collection_protocol": manifest.get("collection_protocol"),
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
    with SingleInstanceLock(MISSION_DIR / "supervisor.lock"), PreventSystemSleep() as sleep_guard:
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
            "sleep_prevented": sleep_guard.active,
            "results": {},
        }
        errors_log: list[dict[str, Any]] = []
        atomic_write_json(state_path, state)
        log_line(
            f"Supervisor started PID={os.getpid()} modes={args.modes} seed={args.seed} "
            f"heap={args.heap_mib}MiB sleep_prevented={sleep_guard.active}"
        )

        for mode in args.modes:
            state["state"] = f"COLLECT_{mode.upper()}"
            state["updated_at"] = utc_now_iso()
            atomic_write_json(state_path, state)

            succeeded = False
            for attempt in range(1, MAX_ATTEMPTS_PER_MODE + 1):
                try:
                    res = run_single_mode(mode, seed=args.seed, heap_mib=args.heap_mib, errors_log=errors_log)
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
