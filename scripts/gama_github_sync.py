#!/usr/bin/env python3
"""GAMA GitHub Synchronization Engine for Windows (pushgama / pullgama / statusgama / auto-publish).

Designed for D:/DATA/code/Gama -> https://github.com/tinnt-310/Gama (branch: windows).
Never pushes to main or linux, never force-pushes, never resets hard, never stores tokens,
and never interrupts active GAMA simulations or Task Scheduler Collect jobs.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request
import zipfile

if os.name == "nt":
    import msvcrt
else:
    import fcntl


MACHINE_ID = "windows"
DEFAULT_PROJECT_DIR = Path("D:/DATA/code/Gama")
DEFAULT_REPO_SLUG = "tinnt-310/Gama"
DEFAULT_TARGET_BRANCH = "windows"
DEFAULT_KERNEL_JAR = Path("D:/DATA/code/kernel/ranrkernel.jar")
DEFAULT_SUPERVISOR_STATE = Path("D:/DATA/code/Gama/outputs/gama_ranr/collection_7d/supervisor_state.json")
COLLECT_TASK_NAME = "GamaCollect7D"
AUTOSYNC_TASK_NAME = "GamaAutoSyncWindows"

FORBIDDEN_BRANCHES = frozenset({
    "main",
    "master",
    "linux",
    "machine-1",
    "machine-2",
    "standalone-windows",
})

MAX_GIT_FILE_BYTES = 50 * 1024 * 1024  # 50 MiB safety threshold for Git history
DEFAULT_MAX_ASSET_BYTES = int(1.9 * 1024 * 1024 * 1024)  # 1.9 GiB (< 2 GiB GitHub Releases limit)
DEFAULT_QUIET_SECONDS = 120
DEFAULT_RETRY_ATTEMPTS = 3
DEFAULT_RETRY_BACKOFF_SECONDS = 5.0

REQUIRED_DATASET_ARTIFACTS = (
    "configuration.json",
    "manifest.json",
    "metrics.json",
    "completion.json",
    "outcomes.json",
    "charging_intents.json",
    "request_attempts.json",
    "intent_outcomes.json",
    "vehicles.csv",
    "events.csv",
    "demand.csv",
)

REQUIRED_VERIFICATION_RECEIPTS = (
    "verification_receipt.json",
    "physical_validation.json",
    "measurement_validation.json",
    "payload_validation.json",
    "collection_audit.json",
    "day_validation.json",
    "gateway_validation.json",
)

TRANSIENT_DATASET_PATTERNS = (
    "gc.log",
    "gc.log.",
    "launch.log",
    "stdout.log",
    "stderr.log",
    "console.log",
    "native_progress.json",
    ".tmp",
    ".lock",
)

GAMA_KNOWN_MEMORY_WARNING = (
    "Runtime error: Memory is low (0 megabytes). You should close the experiment, "
    "exit GAMA and give it more memory"
)

FAILURE_LOG_MARKERS = (
    "OutOfMemoryError",
    "GC overhead limit exceeded",
    "A fatal error has been detected",
    "Assert failed",
    "RANR_ERROR",
)

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("GitHub Classic PAT", re.compile(r"\bghp_[A-Za-z0-9]{20,}\b")),
    ("GitHub Fine-Grained PAT", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("GitHub OAuth/App Token", re.compile(r"\bgh[ousr]_[A-Za-z0-9]{20,}\b")),
    ("Private Key Block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Bearer Token Literal", re.compile(r"Authorization\s*:\s*Bearer\s+[A-Za-z0-9._\-]{24,}")),
)

SENSITIVE_FILENAME_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(^|/)\.env(\..+)?$", re.IGNORECASE),
    re.compile(r"\.(pem|key|pfx|p12|p8|jks|keystore)$", re.IGNORECASE),
    re.compile(r"(^|/)(id_rsa|id_ed25519|id_ecdsa|id_dsa)$", re.IGNORECASE),
)

SECRET_SCAN_EXCLUDE_PATHS = frozenset({
    "scripts/gama_github_sync.py",
    "tests/test_gama_github_sync.py",
})


def utc_now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def local_now_str() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def normalize_repo_slug(url: str) -> str:
    raw = url.strip()
    if raw.endswith(".git"):
        raw = raw[:-4]
    m = re.search(r"github\.com[:/]([^/\s]+/[^/\s]+)$", raw, re.IGNORECASE)
    if m:
        return m.group(1).strip("/")
    return raw


def sanitize_tag_component(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value).strip())
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-.")
    return cleaned or "unknown"


@dataclass
class SyncConfig:
    machine_id: str = MACHINE_ID
    project_dir: Path = DEFAULT_PROJECT_DIR
    repo_slug: str = DEFAULT_REPO_SLUG
    target_branch: str = DEFAULT_TARGET_BRANCH
    kernel_jar: Path = DEFAULT_KERNEL_JAR
    state_dir: Path | None = None
    publications_dir: Path | None = None
    dataset_roots: list[Path] | None = None
    supervisor_state: Path = DEFAULT_SUPERVISOR_STATE
    max_asset_bytes: int = DEFAULT_MAX_ASSET_BYTES
    quiet_seconds: int = DEFAULT_QUIET_SECONDS
    retry_attempts: int = DEFAULT_RETRY_ATTEMPTS
    retry_backoff_seconds: float = DEFAULT_RETRY_BACKOFF_SECONDS
    offline_mode: bool = False
    skip_contract_import: bool = False

    def __post_init__(self) -> None:
        self.project_dir = Path(self.project_dir).resolve()
        self.kernel_jar = Path(self.kernel_jar)
        if self.state_dir is None:
            self.state_dir = self.project_dir / "outputs" / "gama_ranr" / "github_sync"
        else:
            self.state_dir = Path(self.state_dir).resolve()
        if self.publications_dir is None:
            self.publications_dir = self.project_dir / "docs" / "publications" / self.machine_id
        else:
            self.publications_dir = Path(self.publications_dir).resolve()
        if self.dataset_roots is None:
            self.dataset_roots = [
                self.project_dir / "outputs" / "gama_ranr" / "collection_7d",
                self.project_dir / "outputs" / "gama_ranr" / "collection",
            ]
        else:
            self.dataset_roots = [Path(p).resolve() for p in self.dataset_roots]

    @property
    def lock_path(self) -> Path:
        return self.state_dir / "gama_sync.lock"

    @property
    def state_path(self) -> Path:
        return self.state_dir / "sync_state.json"

    @property
    def log_path(self) -> Path:
        return self.state_dir / "sync.log"


class SyncError(RuntimeError):
    """Structured sync error with machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class SyncProcessLock:
    """Cross-process non-blocking file lock preventing concurrent pushgama/auto-publish."""

    def __init__(self, lock_path: Path, owner_label: str) -> None:
        self.lock_path = lock_path
        self.owner_label = owner_label
        self._fh: Any = None

    def acquire(self) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fh = self.lock_path.open("a+b")
        try:
            fh.seek(0)
            if os.name == "nt":
                # Ensure at least 1 byte exists for msvcrt.locking
                if fh.seek(0, os.SEEK_END) == 0:
                    fh.write(b" ")
                    fh.flush()
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            holder = ""
            try:
                fh.seek(0)
                holder = fh.read(256).decode("utf-8", errors="replace").strip()
            except OSError:
                pass
            fh.close()
            raise SyncError(
                "LOCK_CONTENTION",
                f"Another GAMA sync process holds lock {self.lock_path} ({holder or 'active process'}).",
            ) from exc
        self._fh = fh
        try:
            fh.seek(0)
            fh.truncate()
            payload = json.dumps({
                "pid": os.getpid(),
                "owner": self.owner_label,
                "acquired_at": utc_now_iso(),
            }).encode("utf-8")
            fh.write(payload)
            fh.flush()
        except OSError:
            pass

    def release(self) -> None:
        if self._fh is None:
            return
        try:
            self._fh.seek(0)
            if os.name == "nt":
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            self._fh.close()
        finally:
            self._fh = None

    def __enter__(self) -> "SyncProcessLock":
        self.acquire()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.release()


def append_log(cfg: SyncConfig, level: str, message: str) -> None:
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    line = f"[{local_now_str()}] [{level}] {message}\n"
    with cfg.log_path.open("a", encoding="utf-8") as fh:
        fh.write(line)


def load_state(cfg: SyncConfig) -> dict[str, Any]:
    if cfg.state_path.is_file():
        try:
            data = json.loads(cfg.state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("uploaded_datasets", {})
                data.setdefault("history", [])
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {
        "schema": 1,
        "machine_id": cfg.machine_id,
        "repository": cfg.repo_slug,
        "target_branch": cfg.target_branch,
        "last_successful_sync": None,
        "last_sync_attempt": None,
        "last_error": None,
        "uploaded_datasets": {},
        "history": [],
    }


def save_state(cfg: SyncConfig, state: dict[str, Any]) -> None:
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    tmp = cfg.state_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(cfg.state_path)


def run_cmd(
    args: list[str],
    *,
    cwd: Path | None = None,
    input_text: str | None = None,
    timeout: int = 120,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    merged_env.setdefault("GIT_TERMINAL_PROMPT", "0")
    if env:
        merged_env.update(env)
    return subprocess.run(
        args,
        cwd=str(cwd) if cwd else None,
        input=input_text,
        text=True,
        capture_output=True,
        timeout=timeout,
        env=merged_env,
        encoding="utf-8",
        errors="replace",
    )


def find_gh_executable() -> str | None:
    found = shutil.which("gh")
    if found:
        return found
    for candidate in (
        Path(r"C:\Program Files\GitHub CLI\gh.exe"),
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "GitHub CLI" / "gh.exe",
    ):
        if candidate.is_file():
            return str(candidate)
    return None


@dataclass
class AuthInfo:
    ok: bool
    source: str
    login: str | None = None
    has_push: bool = False
    repo_visibility: str | None = None
    gh_path: str | None = None
    error: str | None = None
    _token: str | None = field(default=None, repr=False)

    def public_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "source": self.source,
            "login": self.login,
            "has_push": self.has_push,
            "repo_visibility": self.repo_visibility,
            "gh_available": bool(self.gh_path),
            "error": self.error,
        }


def _github_api_json(url: str, token: str | None = None, method: str = "GET", body: dict[str, Any] | None = None) -> tuple[int, Any]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "gama-windows-github-sync/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {"message": raw[:300]}
        return exc.code, parsed
    except urllib.error.URLError as exc:
        raise SyncError("NETWORK_ERROR", f"Cannot reach GitHub API ({url}): {exc.reason}") from exc


def _resolve_gcm_token() -> tuple[str | None, str | None]:
    try:
        res = run_cmd(
            ["git", "credential", "fill"],
            input_text="protocol=https\nhost=github.com\n\n",
            timeout=15,
        )
    except Exception:
        return None, None
    if res.returncode != 0:
        return None, None
    kv: dict[str, str] = {}
    for line in res.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            kv[k.strip()] = v.strip()
    return kv.get("username"), kv.get("password") or None


def check_github_auth(cfg: SyncConfig, *, require_write: bool = True) -> AuthInfo:
    if cfg.offline_mode:
        return AuthInfo(ok=False, source="offline", error="Offline mode enabled; network access disabled.")

    gh_path = find_gh_executable()
    candidates: list[tuple[str, str]] = []

    if gh_path:
        try:
            tok_res = run_cmd([gh_path, "auth", "token"], timeout=10)
            if tok_res.returncode == 0 and tok_res.stdout.strip():
                candidates.append(("gh_cli", tok_res.stdout.strip()))
        except Exception:
            pass

    _, gcm_tok = _resolve_gcm_token()
    if gcm_tok and all(tok != gcm_tok for _, tok in candidates):
        candidates.append(("git_credential_manager", gcm_tok))

    if not candidates:
        return AuthInfo(
            ok=False,
            source="none",
            gh_path=gh_path,
            error=(
                "No GitHub authentication found (GitHub CLI not logged in and Git Credential Manager returned no token). "
                "Run 'gh auth login' and 'gh auth setup-git'."
            ),
        )

    last_info: AuthInfo | None = None
    for source, token in candidates:
        status_user, user_data = _github_api_json("https://api.github.com/user", token)
        if status_user != 200:
            last_info = AuthInfo(
                ok=False,
                source=source,
                gh_path=gh_path,
                error=f"GitHub auth via {source} failed (HTTP {status_user}: {user_data.get('message', 'unknown')}).",
            )
            continue
        login = user_data.get("login")
        status_repo, repo_data = _github_api_json(f"https://api.github.com/repos/{cfg.repo_slug}", token)
        if status_repo != 200:
            last_info = AuthInfo(
                ok=False,
                source=source,
                login=login,
                gh_path=gh_path,
                error=f"Repository '{cfg.repo_slug}' not accessible as '{login}' (HTTP {status_repo}).",
            )
            continue
        perms = repo_data.get("permissions") or {}
        has_push = bool(perms.get("push") or perms.get("admin") or perms.get("maintain"))
        visibility = repo_data.get("visibility") or ("private" if repo_data.get("private") else "public")
        info = AuthInfo(
            ok=has_push if require_write else True,
            source=source,
            login=login,
            has_push=has_push,
            repo_visibility=visibility,
            gh_path=gh_path,
            _token=token,
            error=(
                None
                if (has_push or not require_write)
                else (
                    f"Authenticated via {source} as '{login}', which lacks push permission to '{cfg.repo_slug}'. "
                    "Sign in as an account with write access using PowerShell: gh auth login --hostname github.com --git-protocol https --web; gh auth setup-git"
                )
            ),
        )
        if info.ok:
            return info
        last_info = info

    return last_info or AuthInfo(ok=False, source="none", gh_path=gh_path, error="GitHub authentication failed.")


def list_live_processes() -> list[dict[str, Any]]:
    """Return active java/python/gama processes with PID and command line (Windows-safe)."""
    if os.name != "nt":
        res = run_cmd(["ps", "-eo", "pid=,comm=,args="], timeout=10)
        procs: list[dict[str, Any]] = []
        for line in res.stdout.splitlines():
            parts = line.strip().split(None, 2)
            if len(parts) >= 2 and parts[0].isdigit():
                procs.append({"pid": int(parts[0]), "name": parts[1], "cmdline": parts[2] if len(parts) > 2 else ""})
        return procs

    ps_script = (
        "$p = Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'java|python|gama' } | "
        "Select-Object ProcessId, Name, CommandLine; "
        "if ($p) { $p | ConvertTo-Json -Compress } else { '[]' }"
    )
    try:
        res = run_cmd(["powershell", "-NoProfile", "-Command", ps_script], timeout=15)
        if res.returncode != 0 or not res.stdout.strip():
            return []
        parsed = json.loads(res.stdout)
        if isinstance(parsed, dict):
            parsed = [parsed]
        return [
            {
                "pid": int(item.get("ProcessId", 0)),
                "name": str(item.get("Name", "")),
                "cmdline": str(item.get("CommandLine") or ""),
            }
            for item in parsed
        ]
    except Exception:
        return []


def is_pid_alive(pid: int | None, live_procs: list[dict[str, Any]] | None = None) -> bool:
    if not pid or pid <= 0:
        return False
    if live_procs is not None:
        return any(p["pid"] == pid for p in live_procs)
    if os.name == "nt":
        res = run_cmd(["tasklist", "/FI", f"PID eq {pid}", "/NH"], timeout=10)
        return str(pid) in res.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def detect_active_simulation_in_tree(project_dir: Path, live_procs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return live simulation processes actively referencing project_dir's source tree."""
    norm_proj = str(project_dir.resolve()).lower().replace("\\", "/")
    hits: list[dict[str, Any]] = []
    ignore_pids = {os.getpid(), os.getppid()}
    for proc in live_procs:
        if proc["pid"] in ignore_pids:
            continue
        cmd = (proc.get("cmdline") or "").lower().replace("\\", "/")
        if not cmd:
            continue
        # Never treat the sync engine itself (including uv python trampoline) as a running GAMA simulation
        if "gama_github_sync.py" in cmd:
            continue
        # Match actual simulation/gama/headless invocations pointing inside project_dir (not separate worktrees like Gama_native_work)
        is_sim = any(k in cmd for k in ("main.gaml", "headless", "ranrkernel", "gama-headless", "collect_7d", "ranr.gama", "gama.jar"))
        if not is_sim:
            continue
        # Ensure exact boundary so D:/DATA/code/Gama does not falsely match D:/DATA/code/Gama_native_work
        if re.search(re.escape(norm_proj) + r"(/|\"|\s|$)", cmd):
            hits.append(proc)
    return hits


def query_scheduled_task(task_name: str) -> dict[str, Any]:
    if os.name != "nt":
        return {"exists": False, "status": "unsupported_os"}
    res = run_cmd(["schtasks", "/Query", "/TN", task_name, "/FO", "LIST", "/V"], timeout=15)
    if res.returncode != 0:
        return {"exists": False, "status": "not_registered", "detail": res.stderr.strip() or res.stdout.strip()}
    info: dict[str, Any] = {"exists": True, "task_name": task_name}
    for line in res.stdout.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            key = k.strip()
            val = v.strip()
            if key in ("Status", "Next Run Time", "Last Run Time", "Last Result", "Schedule Type", "Task To Run"):
                info[key.lower().replace(" ", "_")] = val
    return info


def inspect_collect_status(cfg: SyncConfig, live_procs: list[dict[str, Any]]) -> dict[str, Any]:
    task = query_scheduled_task(COLLECT_TASK_NAME)
    sup_data: dict[str, Any] | None = None
    sup_pid_alive = False
    active_run_pids: dict[str, bool] = {}

    if cfg.supervisor_state.is_file():
        try:
            sup_data = json.loads(cfg.supervisor_state.read_text(encoding="utf-8"))
            sup_pid_alive = is_pid_alive(sup_data.get("supervisor_pid"), live_procs)
            for mode, run_info in (sup_data.get("runs") or {}).items():
                if isinstance(run_info, dict) and run_info.get("pid"):
                    active_run_pids[mode] = is_pid_alive(run_info.get("pid"), live_procs)
        except (OSError, json.JSONDecodeError):
            sup_data = None

    effective_state = "idle"
    if sup_pid_alive or any(active_run_pids.values()) or task.get("status") == "Running":
        effective_state = "running"
    elif sup_data:
        runs = sup_data.get("runs") or {}
        if any(isinstance(r, dict) and r.get("status") == "running" for r in runs.values()) and not sup_pid_alive:
            effective_state = "stopped_unexpectedly"
        else:
            effective_state = str(sup_data.get("status") or "unknown")

    return {
        "task_scheduler": task,
        "effective_state": effective_state,
        "supervisor_state_path": str(cfg.supervisor_state),
        "supervisor_pid_alive": sup_pid_alive,
        "active_run_pids": active_run_pids,
        "supervisor_snapshot": sup_data,
    }


def verify_git_repo_identity(cfg: SyncConfig) -> dict[str, Any]:
    if cfg.machine_id != "windows":
        raise SyncError("INVALID_MACHINE_ID", f"Machine ID must be 'windows', got '{cfg.machine_id}'.")
    if not (cfg.project_dir / ".git").exists():
        raise SyncError("NOT_A_GIT_REPO", f"Project directory is not a Git repository: {cfg.project_dir}")

    remote_res = run_cmd(["git", "remote", "get-url", "origin"], cwd=cfg.project_dir)
    if remote_res.returncode != 0:
        raise SyncError("MISSING_REMOTE", f"Git remote 'origin' not found: {remote_res.stderr.strip()}")
    remote_url = remote_res.stdout.strip()
    remote_slug = normalize_repo_slug(remote_url)
    # Allow local bare-repo path remotes in isolated unit tests when repo_slug matches or is explicitly configured
    if "github.com" in remote_url.lower() and remote_slug.lower() != cfg.repo_slug.lower():
        raise SyncError(
            "WRONG_REPOSITORY",
            f"Remote origin '{remote_slug}' does not match required repository '{cfg.repo_slug}'.",
        )

    branch_res = run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cfg.project_dir)
    if branch_res.returncode != 0:
        raise SyncError("GIT_ERROR", f"Cannot determine current Git branch: {branch_res.stderr.strip()}")
    current_branch = branch_res.stdout.strip()
    if current_branch != cfg.target_branch or current_branch in FORBIDDEN_BRANCHES:
        raise SyncError(
            "WRONG_BRANCH",
            f"Refusing operation on branch '{current_branch}'. Windows sync ONLY operates on branch '{cfg.target_branch}'.",
        )

    head_res = run_cmd(["git", "rev-parse", "HEAD"], cwd=cfg.project_dir)
    local_sha = head_res.stdout.strip() if head_res.returncode == 0 else None
    return {
        "remote_url": remote_url,
        "remote_slug": remote_slug,
        "current_branch": current_branch,
        "local_sha": local_sha,
    }


def scan_staged_files_for_safety(project_dir: Path, max_file_bytes: int = MAX_GIT_FILE_BYTES) -> list[str]:
    """Inspect all staged files for oversized payloads, sensitive filenames, or leaked secrets."""
    res = run_cmd(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"], cwd=project_dir)
    if res.returncode != 0:
        raise SyncError("GIT_ERROR", f"Failed to list staged files: {res.stderr.strip()}")
    staged = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    violations: list[str] = []

    for rel in staged:
        rel_posix = rel.replace("\\", "/")
        full = project_dir / rel
        if not full.is_file():
            continue
        size = full.stat().st_size
        if size > max_file_bytes:
            violations.append(f"OVERSIZED_FILE: {rel_posix} ({size / (1024 * 1024):.2f} MiB > {max_file_bytes / (1024 * 1024):.0f} MiB)")
        for pat in SENSITIVE_FILENAME_PATTERNS:
            if pat.search(rel_posix):
                violations.append(f"SENSITIVE_FILENAME: {rel_posix}")
                break
        if rel_posix in SECRET_SCAN_EXCLUDE_PATHS:
            continue
        # Read up to 2 MiB of text files to scan for leaked tokens/keys
        if size <= 2 * 1024 * 1024:
            raw = full.read_bytes()
            if b"\x00" not in raw[:4096]:
                text = raw.decode("utf-8", errors="ignore")
                for label, rx in SECRET_PATTERNS:
                    if rx.search(text):
                        violations.append(f"SECRET_DETECTED ({label}): {rel_posix}")
                        break
    return violations


def compute_dataset_bundle_hash(run_dir: Path) -> tuple[str, list[dict[str, Any]]]:
    """Deterministic SHA-256 over all canonical (non-transient) files inside a dataset directory."""
    entries: list[dict[str, Any]] = []
    for path in sorted(run_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(run_dir).as_posix()
        name = path.name
        if any(name == p or name.startswith(p) or name.endswith(p) for p in TRANSIENT_DATASET_PATTERNS):
            continue
        digest = sha256_file(path)
        entries.append({"path": rel, "size": path.stat().st_size, "sha256": digest})
    canonical = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest(), entries


def _is_dataset_active(run_dir: Path, live_procs: list[dict[str, Any]], quiet_seconds: int) -> tuple[bool, str | None]:
    norm_dir = str(run_dir.resolve()).lower().replace("\\", "/")
    run_name = run_dir.name.lower()
    my_pid = os.getpid()
    for proc in live_procs:
        if proc["pid"] == my_pid:
            continue
        cmd = (proc.get("cmdline") or "").lower().replace("\\", "/")
        if norm_dir in cmd or (len(run_name) >= 12 and run_name in cmd):
            return True, f"Active process PID {proc['pid']} ({proc['name']}) references dataset."
    now = time.time()
    newest_age: float | None = None
    for path in run_dir.rglob("*"):
        if path.is_file():
            age = max(0.0, now - path.stat().st_mtime)
            if newest_age is None or age < newest_age:
                newest_age = age
    if newest_age is not None and newest_age < quiet_seconds:
        return True, f"Dataset modified {newest_age:.1f}s ago (< quiet window {quiet_seconds}s)."
    return False, None


def _run_project_contract_verifier(cfg: SyncConfig, run_dir: Path, config_data: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    """Run the project's actual F04/contracts verification on raw dataset files."""
    if cfg.skip_contract_import:
        # Used ONLY in isolated synthetic unit tests that verify packaging/dedup/splitting logic
        return True, {"mode": "synthetic_test_mode", "passed": True}

    src_dir = str(cfg.project_dir / "src")
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)
    try:
        from ranr.gama.contracts import validate_fitness  # type: ignore
        from ranr.gama.headless import validate_native_result  # type: ignore

        metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
        validate_fitness(metrics)
        physical = validate_native_result(run_dir, config_data)
        contracts_sha = sha256_file(cfg.project_dir / "src" / "ranr" / "gama" / "contracts.py")
        return True, {
            "mode": "ranr_native_contracts",
            "passed": True,
            "validator_sha256": contracts_sha,
            "physical_summary": physical if isinstance(physical, dict) else {"result": str(physical)},
            "verified_at": utc_now_iso(),
        }
    except Exception as exc:
        return False, {
            "mode": "ranr_native_contracts",
            "passed": False,
            "error": f"{type(exc).__name__}: {exc}",
            "verified_at": utc_now_iso(),
        }


def evaluate_dataset_candidate(
    cfg: SyncConfig,
    run_dir: Path,
    live_procs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Strictly inspect and verify a single dataset directory without trusting status flags alone."""
    info: dict[str, Any] = {
        "run_dir": str(run_dir),
        "run_name": run_dir.name,
        "status": "incomplete",
        "eligible": False,
        "reasons": [],
        "charging_system": "unknown",
        "seed": "unknown",
        "run_id": run_dir.name,
        "release_tag": None,
        "bundle_sha256": None,
        "source_commit_sha": None,
        "schema_version": None,
        "verification_report": None,
    }

    active, active_reason = _is_dataset_active(run_dir, live_procs, cfg.quiet_seconds)
    if active:
        info["status"] = "running"
        info["reasons"].append(active_reason)
        return info

    # Parse configuration.json / manifest.json metadata if available
    config_data: dict[str, Any] = {}
    manifest_data: dict[str, Any] = {}
    if (run_dir / "configuration.json").is_file():
        try:
            config_data = json.loads((run_dir / "configuration.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            info["reasons"].append(f"Invalid configuration.json: {exc}")
    if (run_dir / "manifest.json").is_file():
        try:
            manifest_data = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            info["reasons"].append(f"Invalid manifest.json: {exc}")

    cfg_block = manifest_data.get("config") if isinstance(manifest_data.get("config"), dict) else config_data
    charging_system = (
        config_data.get("charging_system_mode")
        or cfg_block.get("charging_system_mode")
        or ("mobile_robot" if "mobile_robot" in run_dir.as_posix().lower() else "fixed_station" if "fixed_station" in run_dir.as_posix().lower() else "unknown")
    )
    seed = config_data.get("seed") or cfg_block.get("seed") or "unknown"
    info["charging_system"] = sanitize_tag_component(str(charging_system))
    info["seed"] = sanitize_tag_component(str(seed))

    # Extract concise run_id suffix for clean release tag: windows-<charging_system>-<seed>-<run_id>
    m_ts = re.search(r"(\d{8}[_-]\d{6})$", run_dir.name)
    short_run_id = m_ts.group(1).replace("_", "-") if m_ts else sanitize_tag_component(run_dir.name)
    info["run_id"] = short_run_id
    info["release_tag"] = f"{cfg.machine_id}-{info['charging_system']}-{info['seed']}-{short_run_id}"
    info["schema_version"] = (
        manifest_data.get("schema")
        or config_data.get("schema")
        or config_data.get("objective_version")
        or "unknown"
    )

    # Check source commit recorded in manifest/configuration
    src_obj = manifest_data.get("source")
    if isinstance(src_obj, dict):
        info["source_commit_sha"] = src_obj.get("commit") or src_obj.get("git_commit") or src_obj.get("sha")
    elif isinstance(src_obj, str) and re.fullmatch(r"[0-9a-f]{7,40}", src_obj):
        info["source_commit_sha"] = src_obj

    # 1. Check required artifacts exist and are non-empty
    required_list = list(REQUIRED_DATASET_ARTIFACTS)
    if not cfg.skip_contract_import:
        required_list.extend(REQUIRED_VERIFICATION_RECEIPTS)
    missing = [name for name in required_list if not (run_dir / name).is_file() or (run_dir / name).stat().st_size == 0]
    if missing:
        info["reasons"].append(f"Missing or empty required artifacts: {', '.join(missing)}")

    # 2. Check launch/console logs for fatal OOM / runtime errors (exempting GAMA 1.9.3 known MemoryUtils display warning per monitoring.py)
    memory_warning_count = 0
    for log_name in ("launch.log", "stderr.log", "console.log"):
        lp = run_dir / log_name
        if lp.is_file():
            tail_text = lp.read_text(encoding="utf-8", errors="ignore")[-65536:]
            for line in tail_text.splitlines():
                clean = line.strip()
                if clean == GAMA_KNOWN_MEMORY_WARNING:
                    memory_warning_count += 1
                    continue
                for marker in FAILURE_LOG_MARKERS:
                    if marker in clean:
                        info["status"] = "failed"
                        info["reasons"].append(f"Fatal failure marker in {log_name}: {marker}")
                        break
                if info["status"] == "failed":
                    break
    info["known_memory_warning_count"] = memory_warning_count

    # 3. Validate completion.json duration/horizon (reading finished_min first, matching Linux gama_sync.py)
    if (run_dir / "completion.json").is_file():
        try:
            comp = json.loads((run_dir / "completion.json").read_text(encoding="utf-8"))
            expected_min = sum(
                float(config_data.get(k, cfg_block.get(k, 0)) or 0)
                for k in ("warmup_minutes", "measure_minutes", "deadline_minutes")
            )
            actual_min = float(
                comp.get("finished_min")
                if comp.get("finished_min") is not None
                else (
                    comp.get("simulated_minutes")
                    or comp.get("final_minute")
                    or comp.get("cycle")
                    or comp.get("completed_minutes")
                    or 0
                )
            )
            step_min = float(config_data.get("step_seconds", cfg_block.get("step_seconds", 60)) or 60) / 60.0
            if expected_min > 0 and actual_min + step_min + 1e-6 < expected_min:
                info["reasons"].append(f"Incomplete horizon: finished {actual_min} min < expected {expected_min} min.")
            if comp.get("status") not in (None, "complete", "VERIFIED", "SEALED"):
                info["reasons"].append(f"completion.json status is not complete: {comp.get('status')}")
            if comp.get("error") or comp.get("failed") is True:
                info["status"] = "failed"
                info["reasons"].append(f"completion.json reports error: {comp.get('error')}")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            info["reasons"].append(f"Invalid completion.json: {exc}")

    # 3b. Validate verification_receipt.json & non-negative communication_bytes (int32 overflow guard)
    if not cfg.skip_contract_import:
        if manifest_data.get("status") not in {"complete", "VERIFIED", "SEALED"} or manifest_data.get("dataset_verified") is not True:
            info["reasons"].append("manifest.json is not complete and dataset_verified=True")
        receipt_path = run_dir / "verification_receipt.json"
        if receipt_path.is_file():
            try:
                rec = json.loads(receipt_path.read_text(encoding="utf-8"))
                if rec.get("status") != "NATIVE_SESSION_VERIFIED" or rec.get("dataset_verified") is not True:
                    info["reasons"].append(f"verification_receipt.json not NATIVE_SESSION_VERIFIED: {rec.get('status')}")
            except (OSError, json.JSONDecodeError) as exc:
                info["reasons"].append(f"Invalid verification_receipt.json: {exc}")
    metrics_path = run_dir / "metrics.json"
    if metrics_path.is_file():
        try:
            mdata = json.loads(metrics_path.read_text(encoding="utf-8"))
            if float(mdata.get("communication_bytes", 0) or 0) < 0:
                info["status"] = "failed"
                info["reasons"].append("Invalid negative communication_bytes (int32 overflow)")
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    # 4. Validate manifest artifact_hashes if present
    artifact_hashes = manifest_data.get("artifact_hashes")
    if isinstance(artifact_hashes, dict) and artifact_hashes:
        mismatches: list[str] = []
        for rel_name, expected_sha in artifact_hashes.items():
            fp = run_dir / rel_name
            if not fp.is_file():
                mismatches.append(f"{rel_name} (missing)")
            elif sha256_file(fp).lower() != str(expected_sha).lower():
                mismatches.append(f"{rel_name} (sha256 mismatch)")
        if mismatches:
            info["reasons"].append(f"Manifest checksum failure: {', '.join(mismatches[:5])}")

    if info["reasons"]:
        if info["status"] != "failed":
            info["status"] = "incomplete"
        return info

    # 5. Execute independent project contract verification (F04 / charging ledger / fitness)
    passed, report = _run_project_contract_verifier(cfg, run_dir, config_data or cfg_block)
    info["verification_report"] = report
    if not passed:
        info["status"] = "failed_verification"
        info["reasons"].append(f"Contract verification failed: {report.get('error', 'unknown')}")
        return info

    # 6. Compute deterministic bundle SHA-256
    bundle_sha, file_entries = compute_dataset_bundle_hash(run_dir)
    info["bundle_sha256"] = bundle_sha
    info["file_count"] = len(file_entries)
    info["total_bytes"] = sum(e["size"] for e in file_entries)
    info["status"] = "verified"
    info["eligible"] = True
    return info


def discover_datasets(cfg: SyncConfig, live_procs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[Path] = []
    seen: set[Path] = set()
    for root in cfg.dataset_roots or []:
        if not root.is_dir():
            continue
        for marker in ("configuration.json", "manifest.json"):
            for fp in sorted(root.rglob(marker)):
                run_dir = fp.parent.resolve()
                # Skip sync staging or hidden/metadata directories
                if "github_sync" in run_dir.parts or "staging" in run_dir.parts:
                    continue
                if run_dir not in seen:
                    seen.add(run_dir)
                    candidates.append(run_dir)
    return [evaluate_dataset_candidate(cfg, d, live_procs) for d in candidates]


def package_dataset_for_release(
    cfg: SyncConfig,
    dataset: dict[str, Any],
    staging_root: Path,
) -> dict[str, Any]:
    """Compress dataset, split if > max_asset_bytes (<2 GiB), write metadata & SHA256SUMS.txt."""
    run_dir = Path(dataset["run_dir"])
    tag = dataset["release_tag"]
    stage_dir = staging_root / tag
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)

    archive_path = stage_dir / f"{tag}.zip"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(run_dir.rglob("*")):
            if not path.is_file():
                continue
            name = path.name
            if any(name == p or name.startswith(p) or name.endswith(p) for p in TRANSIENT_DATASET_PATTERNS):
                continue
            zf.write(path, arcname=path.relative_to(run_dir).as_posix())

    assets: list[Path] = []
    split_parts: list[str] = []
    archive_sha = sha256_file(archive_path)
    archive_size = archive_path.stat().st_size

    if archive_size > cfg.max_asset_bytes:
        part_idx = 1
        with archive_path.open("rb") as src_fh:
            while True:
                remaining = cfg.max_asset_bytes
                part_path = stage_dir / f"{tag}.zip.part{part_idx:03d}"
                written = 0
                with part_path.open("wb") as dst_fh:
                    while remaining > 0:
                        chunk = src_fh.read(min(4 * 1024 * 1024, remaining))
                        if not chunk:
                            break
                        dst_fh.write(chunk)
                        written += len(chunk)
                        remaining -= len(chunk)
                if written == 0:
                    part_path.unlink(missing_ok=True)
                    break
                assets.append(part_path)
                split_parts.append(part_path.name)
                part_idx += 1
        archive_path.unlink()
        instructions = stage_dir / "EXTRACT_INSTRUCTIONS.md"
        instructions.write_text(
            "\n".join([
                f"# Reassemble & Verify Split Archive: `{tag}`",
                "",
                f"- Full archive SHA-256: `{archive_sha}`",
                f"- Full archive size (bytes): `{archive_size}`",
                f"- Parts: {len(split_parts)}",
                "",
                "## Windows PowerShell 5.1",
                "```powershell",
                f"$out = [IO.File]::Create('{tag}.zip')",
                f"Get-ChildItem '{tag}.zip.part*' | Sort-Object Name | ForEach-Object {{ $b = [IO.File]::ReadAllBytes($_.FullName); $out.Write($b, 0, $b.Length) }}",
                "$out.Close()",
                f"(Get-FileHash '{tag}.zip' -Algorithm SHA256).Hash",
                f"Expand-Archive -Path '{tag}.zip' -DestinationPath '{tag}' -Force",
                "```",
                "",
                "## Linux / macOS",
                "```bash",
                f"cat {tag}.zip.part* > {tag}.zip",
                f"sha256sum {tag}.zip",
                f"unzip {tag}.zip -d {tag}",
                "```",
                "",
            ]),
            encoding="utf-8",
        )
        assets.append(instructions)
    else:
        assets.append(archive_path)

    # Copy required sidecar files for direct inspection on GitHub Releases
    for sidecar in ("manifest.json", "configuration.json", "metrics.json", "completion.json"):
        src_fp = run_dir / sidecar
        if src_fp.is_file():
            dst_fp = stage_dir / sidecar
            shutil.copy2(src_fp, dst_fp)
            assets.append(dst_fp)

    # Write verification report
    ver_report_path = stage_dir / "verification_report.json"
    ver_report_path.write_text(
        json.dumps(dataset.get("verification_report") or {}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    assets.append(ver_report_path)

    # Compute Native Kernel hash if available
    kernel_sha = sha256_file(cfg.kernel_jar) if cfg.kernel_jar.is_file() else None

    # Verify whether source_commit_sha exists in local Git history
    verified_source_commit: str | None = None
    cand_sha = dataset.get("source_commit_sha")
    if cand_sha:
        chk = run_cmd(["git", "cat-file", "-e", f"{cand_sha}^{{commit}}"], cwd=cfg.project_dir)
        if chk.returncode == 0:
            full_sha = run_cmd(["git", "rev-parse", cand_sha], cwd=cfg.project_dir)
            if full_sha.returncode == 0:
                verified_source_commit = full_sha.stdout.strip()

    release_metadata = {
        "schema": 1,
        "machine_id": cfg.machine_id,
        "repository": cfg.repo_slug,
        "target_branch": cfg.target_branch,
        "release_tag": tag,
        "charging_system": dataset["charging_system"],
        "seed": dataset["seed"],
        "run_id": dataset["run_id"],
        "dataset_bundle_sha256": dataset["bundle_sha256"],
        "archive_sha256": archive_sha,
        "archive_size_bytes": archive_size,
        "split_parts": split_parts,
        "source_commit_sha": verified_source_commit,
        "recorded_source_commit_sha": cand_sha,
        "native_kernel_path": str(cfg.kernel_jar),
        "native_kernel_sha256": kernel_sha,
        "dataset_schema_version": dataset.get("schema_version"),
        "file_count": dataset.get("file_count"),
        "total_uncompressed_bytes": dataset.get("total_bytes"),
        "packaged_at": utc_now_iso(),
    }
    meta_path = stage_dir / "release_metadata.json"
    meta_path.write_text(json.dumps(release_metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    assets.append(meta_path)

    # Generate SHA256SUMS.txt covering every asset
    checksum_lines: list[str] = []
    asset_digests: dict[str, dict[str, Any]] = {}
    for asset in sorted(assets, key=lambda p: p.name):
        digest = sha256_file(asset)
        size = asset.stat().st_size
        checksum_lines.append(f"{digest}  {asset.name}")
        asset_digests[asset.name] = {"sha256": digest, "size": size}
    sums_path = stage_dir / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    assets.append(sums_path)

    return {
        "stage_dir": stage_dir,
        "assets": assets,
        "asset_digests": asset_digests,
        "metadata": release_metadata,
        "sums_path": sums_path,
        "meta_path": meta_path,
    }


def list_remote_releases(cfg: SyncConfig, auth: AuthInfo) -> list[dict[str, Any]]:
    status, data = _github_api_json(f"https://api.github.com/repos/{cfg.repo_slug}/releases?per_page=100", auth._token)
    if status != 200 or not isinstance(data, list):
        raise SyncError("GITHUB_API_ERROR", f"Failed to list releases (HTTP {status}).")
    return data


def _is_already_published_remote(
    tag: str,
    bundle_sha: str,
    remote_releases: list[dict[str, Any]],
    state: dict[str, Any],
) -> tuple[bool, str | None]:
    # Check local publication state by checksum first
    for prev_tag, rec in (state.get("uploaded_datasets") or {}).items():
        if rec.get("bundle_sha256") == bundle_sha and rec.get("verified_remote"):
            return True, rec.get("release_url") or prev_tag
    # Check remote releases by exact tag or embedded bundle_sha256 in release body
    for rel in remote_releases:
        rtag = str(rel.get("tag_name") or "")
        body = str(rel.get("body") or "")
        if rtag == tag or (bundle_sha and bundle_sha in body):
            return True, rel.get("html_url") or rtag
    return False, None


def publish_release_to_github(
    cfg: SyncConfig,
    auth: AuthInfo,
    dataset: dict[str, Any],
    packaged: dict[str, Any],
) -> dict[str, Any]:
    tag = dataset["release_tag"]
    if tag.lower().startswith("linux-"):
        raise SyncError("FORBIDDEN_TAG", f"Refusing to publish Linux-prefixed tag: {tag}")

    meta = packaged["metadata"]
    title = f"[windows] {meta['charging_system']} seed={meta['seed']} ({meta['run_id']})"
    notes = "\n".join([
        f"# GAMA Windows Verified Dataset: `{tag}`",
        "",
        f"- **Machine ID**: `{cfg.machine_id}`",
        f"- **Charging System**: `{meta['charging_system']}`",
        f"- **Seed**: `{meta['seed']}`",
        f"- **Run ID**: `{meta['run_id']}`",
        f"- **Dataset Bundle SHA-256**: `{meta['dataset_bundle_sha256']}`",
        f"- **Archive SHA-256**: `{meta['archive_sha256']}`",
        f"- **Source Commit SHA**: `{meta['source_commit_sha'] or 'unverified-local'}`",
        f"- **Native Kernel SHA-256**: `{meta['native_kernel_sha256'] or 'unavailable'}`",
        f"- **Dataset Schema Version**: `{meta['dataset_schema_version']}`",
        f"- **Split Archive Parts**: `{len(meta['split_parts'])}`",
    ])
    notes_file = packaged["stage_dir"] / "RELEASE_NOTES.md"
    notes_file.write_text(notes + "\n", encoding="utf-8")

    # Attach tag to verified source commit if available (Section 5); never attach an old dataset to an unrelated commit
    target_commit = meta.get("source_commit_sha")

    last_err: Exception | None = None
    for attempt in range(1, cfg.retry_attempts + 1):
        try:
            if auth.gh_path and auth.source == "gh_cli":
                cmd = [
                    auth.gh_path,
                    "release",
                    "create",
                    tag,
                    "--repo",
                    cfg.repo_slug,
                    "--title",
                    title,
                    "--notes-file",
                    str(notes_file),
                ]
                if target_commit:
                    cmd.extend(["--target", target_commit])
                cmd.extend(str(a) for a in packaged["assets"])
                res = run_cmd(cmd, cwd=cfg.project_dir, timeout=600)
                if res.returncode != 0:
                    raise SyncError("RELEASE_UPLOAD_FAILED", res.stderr.strip() or res.stdout.strip())
            else:
                # Authenticated GitHub Releases REST API fallback
                payload: dict[str, Any] = {
                    "tag_name": tag,
                    "name": title,
                    "body": notes,
                    "draft": False,
                    "prerelease": False,
                }
                if target_commit:
                    payload["target_commitish"] = target_commit
                st, rel = _github_api_json(
                    f"https://api.github.com/repos/{cfg.repo_slug}/releases",
                    auth._token,
                    method="POST",
                    body=payload,
                )
                if st not in (200, 201):
                    raise SyncError("RELEASE_CREATE_FAILED", f"HTTP {st}: {rel.get('message', rel)}")
                upload_base = str(rel.get("upload_url", "")).split("{")[0]
                for asset in packaged["assets"]:
                    qname = urllib.parse.quote(asset.name)
                    req = urllib.request.Request(
                        f"{upload_base}?name={qname}",
                        data=asset.read_bytes(),
                        headers={
                            "Authorization": f"Bearer {auth._token}",
                            "Content-Type": "application/octet-stream",
                            "Accept": "application/vnd.github+json",
                            "User-Agent": "gama-windows-github-sync/1.0",
                        },
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=300) as resp:
                        if resp.status not in (200, 201):
                            raise SyncError("ASSET_UPLOAD_FAILED", f"Failed uploading {asset.name} (HTTP {resp.status})")

            # Verify release & every asset on GitHub
            st_v, rel_v = _github_api_json(
                f"https://api.github.com/repos/{cfg.repo_slug}/releases/tags/{urllib.parse.quote(tag)}",
                auth._token,
            )
            if st_v != 200:
                raise SyncError("RELEASE_VERIFY_FAILED", f"Release tag {tag} not visible after upload (HTTP {st_v}).")
            remote_assets = {a["name"]: int(a["size"]) for a in (rel_v.get("assets") or [])}
            for asset in packaged["assets"]:
                if remote_assets.get(asset.name) != asset.stat().st_size:
                    raise SyncError(
                        "ASSET_VERIFY_FAILED",
                        f"Asset size mismatch on GitHub for {asset.name}: remote={remote_assets.get(asset.name)} local={asset.stat().st_size}",
                    )
            return {
                "tag": tag,
                "release_url": rel_v.get("html_url"),
                "bundle_sha256": meta["dataset_bundle_sha256"],
                "archive_sha256": meta["archive_sha256"],
                "assets": remote_assets,
                "verified_remote": True,
                "uploaded_at": utc_now_iso(),
            }
        except Exception as exc:
            last_err = exc
            if attempt < cfg.retry_attempts:
                time.sleep(cfg.retry_backoff_seconds * attempt)
    raise SyncError("RELEASE_UPLOAD_FAILED", f"Failed publishing {tag} after {cfg.retry_attempts} attempts: {last_err}")


def _save_lightweight_publication_receipt(cfg: SyncConfig, packaged: dict[str, Any], release_rec: dict[str, Any]) -> None:
    """Persist lightweight metadata & SHA256SUMS under docs/publications/windows/<tag>/."""
    dest = cfg.publications_dir / release_rec["tag"]
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(packaged["sums_path"], dest / "SHA256SUMS.txt")
    meta = dict(packaged["metadata"])
    meta["release_url"] = release_rec.get("release_url")
    meta["verified_remote"] = True
    (dest / "release_metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def sync_datasets(
    cfg: SyncConfig,
    auth: AuthInfo,
    state: dict[str, Any],
    live_procs: list[dict[str, Any]],
) -> dict[str, Any]:
    datasets = discover_datasets(cfg, live_procs)
    remote_releases = list_remote_releases(cfg, auth)
    staging_root = cfg.state_dir / "staging"
    uploaded: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for ds in datasets:
        if not ds["eligible"]:
            skipped.append({
                "run_name": ds["run_name"],
                "status": ds["status"],
                "reasons": ds["reasons"],
            })
            continue
        already, existing_url = _is_already_published_remote(ds["release_tag"], ds["bundle_sha256"], remote_releases, state)
        if already:
            skipped.append({
                "run_name": ds["run_name"],
                "status": "already_uploaded",
                "release_tag": ds["release_tag"],
                "release_url": existing_url,
                "bundle_sha256": ds["bundle_sha256"],
            })
            continue
        try:
            packaged = package_dataset_for_release(cfg, ds, staging_root)
            rec = publish_release_to_github(cfg, auth, ds, packaged)
            _save_lightweight_publication_receipt(cfg, packaged, rec)
            state["uploaded_datasets"][rec["tag"]] = rec
            uploaded.append(rec)
            append_log(cfg, "INFO", f"Published verified dataset release {rec['tag']} -> {rec['release_url']}")
            shutil.rmtree(packaged["stage_dir"], ignore_errors=True)
        except Exception as exc:
            err_msg = str(exc)
            errors.append({"run_name": ds["run_name"], "release_tag": ds["release_tag"], "error": err_msg})
            append_log(cfg, "ERROR", f"Dataset upload failed for {ds['run_name']}: {err_msg}")

    return {"discovered": len(datasets), "uploaded": uploaded, "skipped": skipped, "errors": errors}


def cmd_push(cfg: SyncConfig, *, datasets_only: bool = False, as_json: bool = False) -> int:
    state = load_state(cfg)
    state["last_sync_attempt"] = utc_now_iso()
    report: dict[str, Any] = {
        "command": "auto-publish" if datasets_only else "pushgama",
        "machine_id": cfg.machine_id,
        "project_dir": str(cfg.project_dir),
        "repository": cfg.repo_slug,
        "target_branch": cfg.target_branch,
        "ok": False,
        "git": {},
        "datasets": {},
        "errors": [],
    }

    try:
        with SyncProcessLock(cfg.lock_path, report["command"]):
            repo_info = verify_git_repo_identity(cfg)
            report["git"]["branch"] = repo_info["current_branch"]
            report["git"]["local_sha_before"] = repo_info["local_sha"]

            auth = check_github_auth(cfg, require_write=True)
            report["auth"] = auth.public_dict()
            if not auth.ok:
                raise SyncError("AUTH_ERROR", auth.error or "GitHub authentication failed.")
            if auth.repo_visibility and auth.repo_visibility != "public":
                raise SyncError("VISIBILITY_MISMATCH", f"Repository visibility is '{auth.repo_visibility}', expected 'public'.")

            live_procs = list_live_processes()

            if not datasets_only:
                # Fetch only target branch windows
                fetch_res = run_cmd(["git", "fetch", "origin", cfg.target_branch], cwd=cfg.project_dir, timeout=60)
                remote_exists = fetch_res.returncode == 0
                if not remote_exists:
                    stderr_low = fetch_res.stderr.lower()
                    if "couldn't find remote ref" not in stderr_low and "could not find remote ref" not in stderr_low:
                        raise SyncError("NETWORK_OR_FETCH_ERROR", f"git fetch origin {cfg.target_branch} failed: {fetch_res.stderr.strip()}")

                # Check divergence before committing/pushing
                if remote_exists:
                    lr = run_cmd(
                        ["git", "rev-list", "--left-right", "--count", f"HEAD...origin/{cfg.target_branch}"],
                        cwd=cfg.project_dir,
                    )
                    if lr.returncode == 0:
                        parts = lr.stdout.strip().split()
                        ahead, behind = int(parts[0]), int(parts[1])
                        report["git"]["ahead_before"] = ahead
                        report["git"]["behind_before"] = behind
                        if behind > 0:
                            raise SyncError(
                                "GIT_CONFLICT_BEHIND",
                                f"Remote origin/{cfg.target_branch} has {behind} commit(s) not present locally (ahead={ahead}, behind={behind}). "
                                "Stopped safely without force push. Run 'pullgama' or resolve manually.",
                            )

                # Stage valid changes (respecting .gitignore)
                add_res = run_cmd(["git", "add", "-A"], cwd=cfg.project_dir)
                if add_res.returncode != 0:
                    raise SyncError("GIT_ADD_FAILED", add_res.stderr.strip())

                violations = scan_staged_files_for_safety(cfg.project_dir)
                if violations:
                    run_cmd(["git", "reset", "HEAD"], cwd=cfg.project_dir)
                    raise SyncError("SAFETY_SCAN_FAILED", "Blocked commit due to safety violations: " + "; ".join(violations))

                diff_cached = run_cmd(["git", "diff", "--cached", "--name-only"], cwd=cfg.project_dir)
                staged_files = [f.strip() for f in diff_cached.stdout.splitlines() if f.strip()]
                report["git"]["staged_files"] = staged_files

                if staged_files:
                    commit_msg = f"[{cfg.machine_id}] GAMA update - {local_now_str()}"
                    c_res = run_cmd(["git", "commit", "-m", commit_msg], cwd=cfg.project_dir)
                    if c_res.returncode != 0:
                        raise SyncError("GIT_COMMIT_FAILED", c_res.stderr.strip() or c_res.stdout.strip())
                    report["git"]["committed"] = True
                    report["git"]["commit_message"] = commit_msg
                else:
                    report["git"]["committed"] = False
                    report["git"]["commit_message"] = None

                local_sha = run_cmd(["git", "rev-parse", "HEAD"], cwd=cfg.project_dir).stdout.strip()
                report["git"]["local_sha"] = local_sha

                # Push strictly to refs/heads/windows (NEVER force)
                push_cmd = ["git"]
                if auth.source == "gh_cli" and auth.gh_path:
                    gh_posix = auth.gh_path.replace("\\", "/")
                    push_cmd.extend([
                        "-c", "credential.helper=",
                        "-c", f'credential.helper=!"{gh_posix}" auth git-credential',
                    ])
                push_cmd.extend(["push", "-u", "origin", f"HEAD:refs/heads/{cfg.target_branch}"])
                push_res = run_cmd(
                    push_cmd,
                    cwd=cfg.project_dir,
                    timeout=180,
                )
                if push_res.returncode != 0:
                    err_txt = (push_res.stderr or push_res.stdout).strip()
                    if "non-fast-forward" in err_txt.lower() or "rejected" in err_txt.lower():
                        raise SyncError("GIT_PUSH_CONFLICT", f"Push rejected (non-fast-forward / conflict): {err_txt}")
                    raise SyncError("GIT_PUSH_FAILED", f"git push failed: {err_txt}")

                # Verify remote commit SHA
                ls_rem = run_cmd(["git", "ls-remote", "origin", f"refs/heads/{cfg.target_branch}"], cwd=cfg.project_dir, timeout=30)
                remote_sha = ls_rem.stdout.split()[0] if ls_rem.returncode == 0 and ls_rem.stdout.strip() else None
                report["git"]["remote_sha"] = remote_sha
                report["git"]["branch_url"] = f"https://github.com/{cfg.repo_slug}/tree/{cfg.target_branch}"
                if remote_sha != local_sha:
                    raise SyncError("REMOTE_VERIFY_FAILED", f"Remote SHA {remote_sha} != Local SHA {local_sha}")

            # Scan & upload verified datasets to GitHub Releases
            ds_result = sync_datasets(cfg, auth, state, live_procs)
            report["datasets"] = ds_result
            if ds_result["errors"]:
                report["errors"].extend(e["error"] for e in ds_result["errors"])

            report["ok"] = len(report["errors"]) == 0
            if report["ok"]:
                state["last_successful_sync"] = utc_now_iso()
                state["last_error"] = None
            else:
                state["last_error"] = "; ".join(report["errors"])
            state["history"] = (state.get("history") or [])[-19:] + [{
                "timestamp": utc_now_iso(),
                "command": report["command"],
                "ok": report["ok"],
                "local_sha": report["git"].get("local_sha"),
                "uploaded_count": len(ds_result.get("uploaded", [])),
                "error": state["last_error"],
            }]
            save_state(cfg, state)
            append_log(cfg, "INFO" if report["ok"] else "WARN", f"{report['command']} finished ok={report['ok']} sha={report['git'].get('local_sha')}")
    except SyncError as exc:
        report["ok"] = False
        report["errors"].append(f"[{exc.code}] {exc.message}")
        state["last_error"] = f"[{exc.code}] {exc.message}"
        save_state(cfg, state)
        append_log(cfg, "ERROR", f"{report['command']} failed: [{exc.code}] {exc.message}")
    except Exception as exc:
        report["ok"] = False
        report["errors"].append(f"[UNEXPECTED] {type(exc).__name__}: {exc}")
        state["last_error"] = f"[UNEXPECTED] {type(exc).__name__}: {exc}"
        save_state(cfg, state)
        append_log(cfg, "ERROR", f"{report['command']} unexpected error: {exc}")

    if as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        _print_push_summary(report)
    return 0 if report["ok"] else 1


def cmd_pull(cfg: SyncConfig, *, as_json: bool = False) -> int:
    report: dict[str, Any] = {
        "command": "pullgama",
        "machine_id": cfg.machine_id,
        "project_dir": str(cfg.project_dir),
        "repository": cfg.repo_slug,
        "target_branch": cfg.target_branch,
        "ok": False,
        "errors": [],
    }
    try:
        with SyncProcessLock(cfg.lock_path, "pullgama"):
            repo_info = verify_git_repo_identity(cfg)
            report["local_sha_before"] = repo_info["local_sha"]

            # Refuse if working tree has uncommitted changes
            st_res = run_cmd(["git", "status", "--porcelain"], cwd=cfg.project_dir)
            dirty = [l for l in st_res.stdout.splitlines() if l.strip()]
            if dirty:
                raise SyncError(
                    "DIRTY_WORKTREE",
                    f"Refusing pullgama: {len(dirty)} uncommitted change(s) detected. Commit/push or stash first.",
                )

            # Refuse if active simulation is executing directly inside this project directory
            live_procs = list_live_processes()
            active_in_tree = detect_active_simulation_in_tree(cfg.project_dir, live_procs)
            if active_in_tree:
                pids = ", ".join(str(p["pid"]) for p in active_in_tree)
                raise SyncError(
                    "SIMULATION_ACTIVE",
                    f"Refusing pullgama: active simulation process(es) ({pids}) are using {cfg.project_dir}.",
                )

            # Fetch and fast-forward ONLY from origin/windows (never main/linux, never reset --hard)
            f_res = run_cmd(["git", "fetch", "origin", cfg.target_branch], cwd=cfg.project_dir, timeout=60)
            if f_res.returncode != 0:
                raise SyncError("FETCH_FAILED", f"git fetch origin {cfg.target_branch} failed: {f_res.stderr.strip()}")

            p_res = run_cmd(["git", "pull", "--ff-only", "origin", cfg.target_branch], cwd=cfg.project_dir, timeout=60)
            if p_res.returncode != 0:
                raise SyncError(
                    "PULL_CONFLICT",
                    f"Safe fast-forward pull from origin/{cfg.target_branch} refused (no hard reset performed): {p_res.stderr.strip() or p_res.stdout.strip()}",
                )

            after_sha = run_cmd(["git", "rev-parse", "HEAD"], cwd=cfg.project_dir).stdout.strip()
            report["local_sha_after"] = after_sha
            report["updated"] = after_sha != repo_info["local_sha"]
            report["output"] = p_res.stdout.strip()
            report["ok"] = True
            append_log(cfg, "INFO", f"pullgama succeeded: {repo_info['local_sha']} -> {after_sha}")
    except SyncError as exc:
        report["ok"] = False
        report["errors"].append(f"[{exc.code}] {exc.message}")
        append_log(cfg, "ERROR", f"pullgama failed: [{exc.code}] {exc.message}")

    if as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        if report["ok"]:
            print(f"[pullgama] OK | branch={cfg.target_branch} | {report['local_sha_before'][:8]} -> {report['local_sha_after'][:8]} (updated={report['updated']})")
        else:
            print(f"[pullgama] FAILED: {'; '.join(report['errors'])}", file=sys.stderr)
    return 0 if report["ok"] else 1


def cmd_status(cfg: SyncConfig, *, as_json: bool = False) -> int:
    state = load_state(cfg)
    live_procs = list_live_processes()
    auth = check_github_auth(cfg, require_write=False)

    branch = run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=cfg.project_dir).stdout.strip()
    local_sha = run_cmd(["git", "rev-parse", "HEAD"], cwd=cfg.project_dir).stdout.strip()
    remote_sha = None
    if not cfg.offline_mode:
        ls_rem = run_cmd(["git", "ls-remote", "origin", f"refs/heads/{cfg.target_branch}"], cwd=cfg.project_dir, timeout=20)
        if ls_rem.returncode == 0 and ls_rem.stdout.strip():
            remote_sha = ls_rem.stdout.split()[0]
    if not remote_sha:
        rev_rem = run_cmd(["git", "rev-parse", f"origin/{cfg.target_branch}"], cwd=cfg.project_dir)
        if rev_rem.returncode == 0:
            remote_sha = rev_rem.stdout.strip()

    st_res = run_cmd(["git", "status", "--porcelain"], cwd=cfg.project_dir)
    uncommitted = [l for l in st_res.stdout.splitlines() if l.strip()]

    unpushed: list[str] = []
    if remote_sha:
        up_res = run_cmd(["git", "log", "--oneline", f"{remote_sha}..HEAD"], cwd=cfg.project_dir)
        if up_res.returncode == 0:
            unpushed = [l for l in up_res.stdout.splitlines() if l.strip()]

    datasets = discover_datasets(cfg, live_procs)
    uploaded_map = state.get("uploaded_datasets") or {}
    uploaded_shas = {v.get("bundle_sha256") for v in uploaded_map.values() if v.get("verified_remote")}

    ds_uploaded = list(uploaded_map.values())
    ds_pending = [d for d in datasets if d["eligible"] and d["bundle_sha256"] not in uploaded_shas]
    ds_running = [d for d in datasets if d["status"] == "running"]
    ds_incomplete = [d for d in datasets if d["status"] not in ("verified", "running")]

    collect_info = inspect_collect_status(cfg, live_procs)
    autosync_task = query_scheduled_task(AUTOSYNC_TASK_NAME)

    payload = {
        "machine_id": cfg.machine_id,
        "project_dir": str(cfg.project_dir),
        "repository": cfg.repo_slug,
        "repo_visibility": auth.repo_visibility or "unknown",
        "local_branch": branch,
        "target_branch": cfg.target_branch,
        "local_commit_sha": local_sha,
        "remote_commit_sha": remote_sha,
        "branch_url": f"https://github.com/{cfg.repo_slug}/tree/{cfg.target_branch}",
        "auth": auth.public_dict(),
        "uncommitted_changes": uncommitted,
        "unpushed_commits": unpushed,
        "datasets": {
            "uploaded": ds_uploaded,
            "pending_upload": [{"run_name": d["run_name"], "release_tag": d["release_tag"], "bundle_sha256": d["bundle_sha256"]} for d in ds_pending],
            "running": [{"run_name": d["run_name"], "reasons": d["reasons"]} for d in ds_running],
            "incomplete_or_failed": [{"run_name": d["run_name"], "status": d["status"], "reasons": d["reasons"]} for d in ds_incomplete],
        },
        "collect_status": collect_info,
        "autosync_task": autosync_task,
        "last_successful_sync": state.get("last_successful_sync"),
        "last_error": state.get("last_error"),
    }

    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print("=== GAMA GITHUB SYNC STATUS ===")
        print(f"Machine ID          : {payload['machine_id']}")
        print(f"Project Directory   : {payload['project_dir']}")
        print(f"GitHub Repository   : https://github.com/{payload['repository']} ({payload['repo_visibility']})")
        print(f"Local Branch        : {payload['local_branch']}")
        print(f"Target Branch       : {payload['target_branch']}")
        print(f"Local Commit SHA    : {payload['local_commit_sha']}")
        print(f"Remote Commit SHA   : {payload['remote_commit_sha'] or '(not pushed yet)'}")
        print(f"GitHub Auth         : login={auth.login or 'none'} source={auth.source} push={auth.has_push}")
        if auth.error:
            print(f"Auth Note           : {auth.error}")
        print(f"Uncommitted Changes : {len(uncommitted)}")
        for line in uncommitted[:10]:
            print(f"  {line}")
        print(f"Unpushed Commits    : {len(unpushed)}")
        for line in unpushed[:10]:
            print(f"  {line}")
        print(f"Datasets Uploaded   : {len(ds_uploaded)}")
        for item in ds_uploaded:
            print(f"  - {item.get('tag')} ({item.get('release_url')})")
        print(f"Datasets Pending    : {len(ds_pending)}")
        for item in ds_pending:
            print(f"  - {item['run_name']} -> {item['release_tag']}")
        print(f"Datasets Running    : {len(ds_running)}")
        for item in ds_running:
            print(f"  - {item['run_name']} ({'; '.join(item['reasons'])})")
        print(f"Datasets Incomplete : {len(ds_incomplete)}")
        for item in ds_incomplete:
            print(f"  - {item['run_name']} [{item['status']}] ({'; '.join(item['reasons'][:2])})")
        print(f"Collect Status      : {collect_info['effective_state']} (Task \\{COLLECT_TASK_NAME}: {collect_info['task_scheduler'].get('status', 'unknown')})")
        print(f"AutoSync Task       : \\{AUTOSYNC_TASK_NAME} -> {autosync_task.get('status', 'not_registered')}")
        print(f"Last Successful Sync: {payload['last_successful_sync'] or 'never'}")
        print(f"Last Sync Error     : {payload['last_error'] or 'none'}")
    return 0


def _print_push_summary(report: dict[str, Any]) -> None:
    tag = report["command"]
    status = "OK" if report["ok"] else "FAILED"
    print(f"=== [{tag}] {status} ===")
    print(f"Machine / Repo : {report['machine_id']} -> https://github.com/{report['repository']} (branch: {report['target_branch']})")
    git_info = report.get("git") or {}
    if git_info:
        print(f"Commit         : {git_info.get('commit_message') or '(no code changes — commit skipped)'}")
        print(f"Local SHA      : {git_info.get('local_sha') or git_info.get('local_sha_before')}")
        print(f"Remote SHA     : {git_info.get('remote_sha') or 'n/a'}")
        if git_info.get("branch_url"):
            print(f"Branch URL     : {git_info['branch_url']}")
    ds = report.get("datasets") or {}
    if ds:
        print(f"Datasets       : discovered={ds.get('discovered', 0)}, uploaded={len(ds.get('uploaded', []))}, skipped={len(ds.get('skipped', []))}, errors={len(ds.get('errors', []))}")
        for u in ds.get("uploaded", []):
            print(f"  + RELEASE {u['tag']} -> {u['release_url']} (bundle_sha256={u['bundle_sha256'][:16]}...)")
        for s in ds.get("skipped", []):
            print(f"  - SKIP {s['run_name']} [{s['status']}]")
    for err in report.get("errors") or []:
        print(f"ERROR          : {err}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="GAMA Windows GitHub Synchronization Engine")
    p.add_argument("action", choices=["push", "pull", "status", "auto-publish"])
    p.add_argument("--project-dir", type=Path, default=DEFAULT_PROJECT_DIR)
    p.add_argument("--repo", default=DEFAULT_REPO_SLUG)
    p.add_argument("--branch", default=DEFAULT_TARGET_BRANCH)
    p.add_argument("--state-dir", type=Path, default=None)
    p.add_argument("--dataset-root", type=Path, action="append", default=None)
    p.add_argument("--max-asset-bytes", type=int, default=DEFAULT_MAX_ASSET_BYTES)
    p.add_argument("--quiet-seconds", type=int, default=DEFAULT_QUIET_SECONDS)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--json", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = SyncConfig(
        machine_id=MACHINE_ID,
        project_dir=args.project_dir,
        repo_slug=args.repo,
        target_branch=args.branch,
        state_dir=args.state_dir,
        dataset_roots=args.dataset_root,
        max_asset_bytes=args.max_asset_bytes,
        quiet_seconds=args.quiet_seconds,
        offline_mode=args.offline,
    )
    if args.action == "push":
        return cmd_push(cfg, datasets_only=False, as_json=args.json)
    if args.action == "auto-publish":
        return cmd_push(cfg, datasets_only=True, as_json=args.json)
    if args.action == "pull":
        return cmd_pull(cfg, as_json=args.json)
    if args.action == "status":
        return cmd_status(cfg, as_json=args.json)
    return 2


if __name__ == "__main__":
    sys.exit(main())
