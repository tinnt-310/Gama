"""Durable elapsed training journal; interrupted work never resets the allowance."""
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import signal
import threading
import time

INTERVAL = 5.0


def durable_replace(path, data):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + '.durable.tmp')
    with temporary.open('wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    if hasattr(os, 'O_DIRECTORY'):
        descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def _windows_boot_id():
    import ctypes
    uptime_ms = ctypes.windll.kernel32.GetTickCount64()
    boot_epoch = int((time.time() - uptime_ms / 1000.0) // 60)
    return f"win-boot-{boot_epoch}"


def _windows_process_start_ticks(pid):
    import ctypes
    from ctypes import wintypes

    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        raise ProcessLookupError(f"Process {pid} not accessible")
    try:
        exit_code = wintypes.DWORD()
        if not ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)) or exit_code.value != STILL_ACTIVE:
            raise ProcessLookupError(f"Process {pid} is not active")
        creation, exit_t, kernel_t, user_t = FILETIME(), FILETIME(), FILETIME(), FILETIME()
        if not ctypes.windll.kernel32.GetProcessTimes(
            handle, ctypes.byref(creation), ctypes.byref(exit_t), ctypes.byref(kernel_t), ctypes.byref(user_t)
        ):
            raise OSError(f"GetProcessTimes failed for PID {pid}")
        ticks = (creation.dwHighDateTime << 32) | creation.dwLowDateTime
        return str(ticks)
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def owner_token(pid=None):
    pid = os.getpid() if pid is None else pid
    if os.name == 'nt':
        return dict(pid=pid, start_ticks=_windows_process_start_ticks(pid), boot_id=_windows_boot_id())
    fields = (Path('/proc') / str(pid) / 'stat').read_text().rsplit(')', 1)[1].split()
    return dict(pid=pid, start_ticks=fields[19],
                boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip())


def still_alive(owner):
    try:
        if os.name == 'nt':
            return owner_token(owner['pid']) == owner
        fields = (Path('/proc') / str(owner['pid']) / 'stat').read_text().rsplit(')', 1)[1].split()
        return fields[0] not in ('Z', 'X') and owner_token(owner['pid']) == owner
    except (OSError, KeyError):
        return False


class TrainingClock:
    def __init__(self, folder, identity, base_seconds, limit):
        self.path = Path(folder) / 'training_time.json'
        self.identity = json.loads(json.dumps(identity, allow_nan=False))
        self.owner = owner_token()
        self.initial = base_seconds
        self.recovery_reserve = 0.0
        if self.path.exists():
            previous = json.loads(self.path.read_text())
            if previous['identity'] != self.identity:
                raise ValueError('Training time registration changed')
            if previous['active']:
                if still_alive(previous['owner']):
                    raise ValueError('Training time journal has a live owner')
                # Death time is unknown after SIGKILL/power loss. Charge an upper
                # bound through recovery, recording uncertainty rather than refunding
                # real work. Across a reboot exhaust the remaining allowance.
                self.recovery_reserve = (max(0.0, time.monotonic() - previous['monotonic_at'])
                    if previous['owner']['boot_id'] == self.owner['boot_id'] else limit)
            self.initial = max(self.initial, previous['consumed_seconds'] + self.recovery_reserve)
        if not math.isfinite(self.initial) or self.initial < 0:
            raise ValueError('Invalid consumed training time')
        self.started = time.monotonic()

    def consumed(self):
        return self.initial + max(0.0, time.monotonic() - self.started)

    def pulse(self, active=True):
        value = dict(schema=1, identity=self.identity, owner=self.owner, active=active,
                     consumed_seconds=self.consumed(), monotonic_at=time.monotonic(),
                     updated_at=time.time(), recovery_reserve_seconds=self.recovery_reserve,
                     recovery_policy='unclean death: conservative upper bound through recovery; reboot: exhaust allowance')
        durable_replace(self.path, (json.dumps(value, allow_nan=False, indent=2) + '\n').encode())


@contextmanager
def elapsed_guard(clock):
    from .monitoring import TRAINING_CANCEL
    TRAINING_CANCEL.clear()
    stopped = threading.Event()
    previous = None
    previous_break = None
    if threading.current_thread() is threading.main_thread():
        previous = signal.getsignal(signal.SIGTERM)
        signal.signal(signal.SIGTERM, lambda *_: TRAINING_CANCEL.set())
        if hasattr(signal, 'SIGBREAK'):
            previous_break = signal.getsignal(signal.SIGBREAK)
            signal.signal(signal.SIGBREAK, lambda *_: TRAINING_CANCEL.set())
    clock.pulse()
    def heartbeat():
        while not stopped.wait(INTERVAL):
            try:
                clock.pulse()
            except OSError:
                # Keep the last active journal, which forces conservative recovery.
                TRAINING_CANCEL.set()
                return
    worker = threading.Thread(target=heartbeat, daemon=True)
    worker.start()
    try:
        yield clock
    finally:
        stopped.set()
        worker.join()
        try:
            clock.pulse(active=False)
        finally:
            if previous is not None:
                signal.signal(signal.SIGTERM, previous)
            if previous_break is not None and hasattr(signal, 'SIGBREAK'):
                signal.signal(signal.SIGBREAK, previous_break)
            TRAINING_CANCEL.clear()
