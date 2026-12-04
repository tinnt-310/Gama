"""Cross-platform POSIX/Windows primitives for file locking, process trees, and timing.

Preserves exact POSIX behavior on Linux while enabling full compatibility on Windows.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from typing import Any

if os.name == "nt":
    import msvcrt
else:
    import fcntl


def flock_exclusive_nb(stream: Any) -> None:
    """Acquire a non-blocking exclusive advisory lock on an open file stream.

    Raises BlockingIOError if another process already holds the lock.
    """
    if os.name != "nt":
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return
    try:
        pos = stream.tell()
        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            stream.write(" " if hasattr(stream, "encoding") else b" ")
            stream.flush()
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        stream.seek(pos)
    except OSError as exc:
        raise BlockingIOError(str(exc)) from exc


def flock_unlock(stream: Any) -> None:
    """Release an advisory lock acquired by flock_exclusive_nb."""
    if os.name != "nt":
        fcntl.flock(stream, fcntl.LOCK_UN)
        return
    try:
        pos = stream.tell()
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        stream.seek(pos)
    except OSError:
        pass


def fsync_dir(path: Path) -> None:
    """Best-effort directory fsync (POSIX O_DIRECTORY; safe no-op on Windows)."""
    if hasattr(os, "O_DIRECTORY"):
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def subprocess_session_kwargs() -> dict[str, Any]:
    """Return Popen kwargs to isolate child process group on POSIX or Windows."""
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def kill_process_tree(pid: int) -> None:
    """Force-terminate a process and its children on POSIX or Windows."""
    if pid <= 0:
        return
    if os.name != "nt":
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        return
    subprocess.run(
        ["taskkill", "/F", "/T", "/PID", str(pid)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def _windows_process_metrics(handle: int) -> dict[str, float | int]:
    """Query user/kernel CPU seconds and peak RSS KiB from a Windows process handle."""
    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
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

    creation, exit_t, kernel_t, user_t = FILETIME(), FILETIME(), FILETIME(), FILETIME()
    cpu_user = 0.0
    cpu_sys = 0.0
    if ctypes.windll.kernel32.GetProcessTimes(
        wintypes.HANDLE(handle),
        ctypes.byref(creation),
        ctypes.byref(exit_t),
        ctypes.byref(kernel_t),
        ctypes.byref(user_t),
    ):
        u_ticks = (user_t.dwHighDateTime << 32) | user_t.dwLowDateTime
        k_ticks = (kernel_t.dwHighDateTime << 32) | kernel_t.dwLowDateTime
        cpu_user = round(u_ticks / 1e7, 6)
        cpu_sys = round(k_ticks / 1e7, 6)

    pmc = PROCESS_MEMORY_COUNTERS()
    pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
    max_rss_kib = 0
    if ctypes.windll.psapi.GetProcessMemoryInfo(
        wintypes.HANDLE(handle),
        ctypes.byref(pmc),
        pmc.cb,
    ):
        max_rss_kib = int(pmc.PeakWorkingSetSize // 1024)

    return {
        "cpu_user_seconds": cpu_user,
        "cpu_system_seconds": cpu_sys,
        "max_rss_kib": max_rss_kib,
    }


def write_windows_resource_measurement(process: subprocess.Popen[Any], measurement_path: Path) -> dict[str, float | int]:
    """Write a /usr/bin/time-compatible resource JSON file for a finished Windows Popen."""
    handle = getattr(process, "_handle", None)
    if os.name == "nt" and handle:
        metrics = _windows_process_metrics(int(handle))
    else:
        metrics = {"cpu_user_seconds": 0.0, "cpu_system_seconds": 0.0, "max_rss_kib": 0}
    measurement_path.parent.mkdir(parents=True, exist_ok=True)
    measurement_path.write_text(json.dumps(metrics) + "\n", encoding="utf-8")
    return metrics
