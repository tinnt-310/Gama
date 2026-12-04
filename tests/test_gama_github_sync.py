"""Comprehensive edge-case tests for scripts/gama_github_sync.py (Windows GitHub Sync)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import gama_github_sync as ggs  # noqa: E402


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        text=True,
        capture_output=True,
        check=True,
    )
    return res.stdout.strip()


def _create_temp_git_env(base: Path) -> tuple[Path, Path]:
    bare = base / "remote.git"
    bare.mkdir()
    _git(bare, "init", "--bare")

    repo = base / "local_repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "config", "user.email", "test@example.com")
    (repo / "README.md").write_text("# Test GAMA\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "Initial commit")
    _git(repo, "branch", "-M", "main")
    _git(repo, "remote", "add", "origin", str(bare))
    _git(repo, "push", "-u", "origin", "main")
    _git(repo, "checkout", "-b", "windows")
    _git(repo, "push", "-u", "origin", "windows")
    return repo, bare


def _create_complete_dataset(run_dir: Path, *, seed: int = 800001, mode: str = "fixed_station", payload_bytes: int = 1024, source_commit: str | None = None) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    cfg = {
        "charging_system_mode": mode,
        "seed": seed,
        "warmup_minutes": 10,
        "measure_minutes": 20,
        "deadline_minutes": 5,
        "schema": "test-schema-1",
    }
    (run_dir / "configuration.json").write_text(json.dumps(cfg), encoding="utf-8")
    (run_dir / "metrics.json").write_text(json.dumps({"completed": 10}), encoding="utf-8")
    (run_dir / "completion.json").write_text(json.dumps({"status": "complete", "simulated_minutes": 35.0}), encoding="utf-8")
    (run_dir / "outcomes.json").write_text(json.dumps([]), encoding="utf-8")
    (run_dir / "charging_intents.json").write_text(json.dumps([]), encoding="utf-8")
    (run_dir / "request_attempts.json").write_text(json.dumps([]), encoding="utf-8")
    (run_dir / "intent_outcomes.json").write_text(json.dumps([]), encoding="utf-8")
    (run_dir / "vehicles.csv").write_bytes(os.urandom(payload_bytes))
    (run_dir / "events.csv").write_text("id,t\n1,10\n", encoding="utf-8")
    (run_dir / "demand.csv").write_text("id,kwh\n1,5.0\n", encoding="utf-8")

    hashes = {}
    for name in ("configuration.json", "metrics.json", "completion.json", "vehicles.csv"):
        hashes[name] = ggs.sha256_file(run_dir / name)
    manifest = {
        "schema": 1,
        "status": "complete",
        "config": cfg,
        "source": {"commit": source_commit} if source_commit else {},
        "artifact_hashes": hashes,
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    # Backdate mtimes beyond quiet window
    old_ts = time.time() - 600
    for fp in run_dir.rglob("*"):
        if fp.is_file():
            os.utime(fp, (old_ts, old_ts))


class GamaGitHubSyncEdgeCaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="gama_sync_test_"))
        self.repo, self.bare = _create_temp_git_env(self.tmp)
        self.state_dir = self.tmp / "state"
        self.pub_dir = self.repo / "docs" / "publications" / "windows"
        self.ds_root = self.tmp / "datasets"
        self.ds_root.mkdir()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _make_cfg(self, **overrides) -> ggs.SyncConfig:
        params = dict(
            project_dir=self.repo,
            repo_slug="tinnt-310/Gama",
            target_branch="windows",
            state_dir=self.state_dir,
            publications_dir=self.pub_dir,
            dataset_roots=[self.ds_root],
            quiet_seconds=120,
            retry_attempts=2,
            retry_backoff_seconds=0.05,
            skip_contract_import=True,
        )
        params.update(overrides)
        return ggs.SyncConfig(**params)

    def _fake_ok_auth(self) -> ggs.AuthInfo:
        return ggs.AuthInfo(ok=True, source="gh_cli", login="tinnt-310", has_push=True, repo_visibility="public", _token="dummy")

    def test_1_no_code_changes_skips_commit_and_scans_datasets(self) -> None:
        cfg = self._make_cfg()
        before_sha = _git(self.repo, "rev-parse", "HEAD")
        with mock.patch.object(ggs, "check_github_auth", return_value=self._fake_ok_auth()), \
             mock.patch.object(ggs, "list_remote_releases", return_value=[]), \
             mock.patch.object(ggs, "list_live_processes", return_value=[]):
            rc = ggs.cmd_push(cfg, as_json=True)
        self.assertEqual(rc, 0)
        after_sha = _git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(before_sha, after_sha, "Clean tree must skip commit")

    def test_2_incomplete_and_failed_datasets_rejected(self) -> None:
        cfg = self._make_cfg()
        # Case A: missing completion.json + real OutOfMemoryError in launch.log
        oom_dir = self.ds_root / "collect7d_fixed_station_800001_20261204_121016"
        _create_complete_dataset(oom_dir)
        (oom_dir / "completion.json").unlink()
        (oom_dir / "launch.log").write_text("java.lang.OutOfMemoryError: Java heap space\n", encoding="utf-8")
        old_ts = time.time() - 600
        os.utime(oom_dir / "launch.log", (old_ts, old_ts))

        # Case B: claims status=complete in JSON, but finished_min < expected horizon
        short_dir = self.ds_root / "collect7d_mobile_robot_800001_20261204_130000"
        _create_complete_dataset(short_dir, mode="mobile_robot")
        (short_dir / "completion.json").write_text(json.dumps({"status": "complete", "finished_min": 12.0}), encoding="utf-8")
        os.utime(short_dir / "completion.json", (old_ts, old_ts))

        # Case C: GAMA 1.9.3 known MemoryUtils display warning on a complete dataset with finished_min is exempt (per monitoring.py)
        ok_warn_dir = self.ds_root / "collect7d_fixed_station_800001_20261204_131500"
        _create_complete_dataset(ok_warn_dir)
        (ok_warn_dir / "completion.json").write_text(json.dumps({"status": "complete", "finished_min": 35.0}), encoding="utf-8")
        (ok_warn_dir / "launch.log").write_text(ggs.GAMA_KNOWN_MEMORY_WARNING + "\n", encoding="utf-8")
        for fn in ("completion.json", "launch.log"):
            os.utime(ok_warn_dir / fn, (old_ts, old_ts))
        # Re-hash completion.json in manifest.json so artifact_hashes remain valid
        m = json.loads((ok_warn_dir / "manifest.json").read_text(encoding="utf-8"))
        m["artifact_hashes"]["completion.json"] = ggs.sha256_file(ok_warn_dir / "completion.json")
        (ok_warn_dir / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
        os.utime(ok_warn_dir / "manifest.json", (old_ts, old_ts))

        results = ggs.discover_datasets(cfg, [])
        by_name = {r["run_name"]: r for r in results}
        self.assertFalse(by_name[oom_dir.name]["eligible"])
        self.assertEqual(by_name[oom_dir.name]["status"], "failed")
        self.assertFalse(by_name[short_dir.name]["eligible"])
        self.assertIn("Incomplete horizon", " ".join(by_name[short_dir.name]["reasons"]))
        self.assertTrue(by_name[ok_warn_dir.name]["eligible"])
        self.assertEqual(by_name[ok_warn_dir.name]["known_memory_warning_count"], 1)

        # Case D: strict mode (skip_contract_import=False) MUST require verification_receipt.json
        strict_cfg = self._make_cfg(skip_contract_import=False)
        strict_ev = ggs.evaluate_dataset_candidate(strict_cfg, ok_warn_dir, [])
        self.assertFalse(strict_ev["eligible"])
        self.assertIn("verification_receipt.json", " ".join(strict_ev["reasons"]))

    def test_3_already_uploaded_dataset_deduplicated(self) -> None:
        cfg = self._make_cfg()
        head_sha = _git(self.repo, "rev-parse", "HEAD")
        ds_dir = self.ds_root / "collect7d_fixed_station_800001_20261204_150000"
        _create_complete_dataset(ds_dir, source_commit=head_sha)

        uploaded_tags: list[str] = []

        def fake_publish(_cfg, _auth, ds, packaged):
            uploaded_tags.append(ds["release_tag"])
            return {
                "tag": ds["release_tag"],
                "release_url": f"https://github.com/tinnt-310/Gama/releases/tag/{ds['release_tag']}",
                "bundle_sha256": ds["bundle_sha256"],
                "archive_sha256": packaged["metadata"]["archive_sha256"],
                "assets": {a.name: a.stat().st_size for a in packaged["assets"]},
                "verified_remote": True,
                "uploaded_at": ggs.utc_now_iso(),
            }

        with mock.patch.object(ggs, "check_github_auth", return_value=self._fake_ok_auth()), \
             mock.patch.object(ggs, "list_remote_releases", return_value=[]), \
             mock.patch.object(ggs, "list_live_processes", return_value=[]), \
             mock.patch.object(ggs, "publish_release_to_github", side_effect=fake_publish):
            rc1 = ggs.cmd_push(cfg, datasets_only=True, as_json=True)
            rc2 = ggs.cmd_push(cfg, datasets_only=True, as_json=True)
        self.assertEqual(rc1, 0)
        self.assertEqual(rc2, 0)
        self.assertEqual(len(uploaded_tags), 1, "Same checksum dataset must never upload twice")

    def test_4_large_dataset_splits_under_limit_and_reassembles_exact(self) -> None:
        # Force a small max_asset_bytes (64 KiB) with 220 KiB incompressible random data to verify splitting
        cfg = self._make_cfg(max_asset_bytes=64 * 1024)
        head_sha = _git(self.repo, "rev-parse", "HEAD")
        ds_dir = self.ds_root / "collect7d_fixed_station_800001_20261204_160000"
        _create_complete_dataset(ds_dir, payload_bytes=220 * 1024, source_commit=head_sha)

        evaluated = ggs.evaluate_dataset_candidate(cfg, ds_dir, [])
        self.assertTrue(evaluated["eligible"])
        packaged = ggs.package_dataset_for_release(cfg, evaluated, self.state_dir / "staging")
        parts = sorted(p for p in packaged["assets"] if ".zip.part" in p.name)
        self.assertGreaterEqual(len(parts), 3)
        for part in parts:
            self.assertLessEqual(part.stat().st_size, 64 * 1024)
        self.assertTrue((packaged["stage_dir"] / "EXTRACT_INSTRUCTIONS.md").is_file())
        self.assertTrue((packaged["stage_dir"] / "SHA256SUMS.txt").is_file())

        # Reassemble parts and verify exact SHA-256 and valid ZIP extraction
        reassembled = self.tmp / "reassembled.zip"
        with reassembled.open("wb") as out_fh:
            for part in parts:
                out_fh.write(part.read_bytes())
        self.assertEqual(ggs.sha256_file(reassembled), packaged["metadata"]["archive_sha256"])
        with zipfile.ZipFile(reassembled, "r") as zf:
            self.assertIn("vehicles.csv", zf.namelist())
            self.assertIn("manifest.json", zf.namelist())

    def test_5_network_failure_preserves_local_data_and_records_error(self) -> None:
        cfg = self._make_cfg()
        ds_dir = self.ds_root / "collect7d_fixed_station_800001_20261204_170000"
        _create_complete_dataset(ds_dir)
        with mock.patch.object(ggs, "check_github_auth", side_effect=ggs.SyncError("NETWORK_ERROR", "Simulated offline")):
            rc = ggs.cmd_push(cfg, datasets_only=True, as_json=True)
        self.assertNotEqual(rc, 0)
        self.assertTrue((ds_dir / "vehicles.csv").is_file(), "Local dataset must remain intact on network error")
        state = ggs.load_state(cfg)
        self.assertIn("NETWORK_ERROR", state["last_error"])

    def test_6_auth_failure_and_missing_push_permission_blocked(self) -> None:
        cfg = self._make_cfg()
        bad_auth = ggs.AuthInfo(ok=False, source="git_credential_manager", login="tinguyenir", has_push=False, error="No push permission")
        with mock.patch.object(ggs, "check_github_auth", return_value=bad_auth):
            rc = ggs.cmd_push(cfg, as_json=True)
        self.assertNotEqual(rc, 0)
        state = ggs.load_state(cfg)
        self.assertIn("AUTH_ERROR", state["last_error"])

    def test_7_git_conflict_refuses_force_push(self) -> None:
        # Advance remote origin/windows from a second clone so local windows is behind
        other = self.tmp / "other_clone"
        _git(self.tmp, "clone", str(self.bare), str(other))
        _git(other, "config", "user.name", "Other")
        _git(other, "config", "user.email", "other@example.com")
        _git(other, "checkout", "windows")
        (other / "remote_change.txt").write_text("from remote\n", encoding="utf-8")
        _git(other, "add", "-A")
        _git(other, "commit", "-m", "Remote commit")
        _git(other, "push", "origin", "windows")
        remote_head = _git(other, "rev-parse", "HEAD")

        # Make conflicting local change
        (self.repo / "local_change.txt").write_text("from local\n", encoding="utf-8")
        cfg = self._make_cfg()
        with mock.patch.object(ggs, "check_github_auth", return_value=self._fake_ok_auth()), \
             mock.patch.object(ggs, "list_live_processes", return_value=[]):
            rc = ggs.cmd_push(cfg, as_json=True)
        self.assertNotEqual(rc, 0)
        state = ggs.load_state(cfg)
        self.assertIn("GIT_CONFLICT_BEHIND", state["last_error"])
        # Confirm remote was NOT force-overwritten
        self.assertEqual(_git(self.bare, "rev-parse", "refs/heads/windows"), remote_head)

    def test_8_concurrent_push_blocked_by_process_lock(self) -> None:
        cfg = self._make_cfg()
        with ggs.SyncProcessLock(cfg.lock_path, "first-push"):
            rc = ggs.cmd_push(cfg, as_json=True)
            self.assertNotEqual(rc, 0)
            state = ggs.load_state(cfg)
            self.assertIn("LOCK_CONTENTION", state["last_error"])

    def test_9_active_simulation_blocks_pull_and_marks_dataset_running(self) -> None:
        cfg = self._make_cfg()
        ds_dir = self.ds_root / "collect7d_fixed_station_800001_20261204_180000"
        _create_complete_dataset(ds_dir)
        fake_procs = [
            {"pid": 99999, "name": "java.exe", "cmdline": f"java -Xmx4096m -jar gama.jar {self.repo}/models/main.gaml {ds_dir}"},
        ]
        # Dataset marked running and ineligible
        ev = ggs.evaluate_dataset_candidate(cfg, ds_dir, fake_procs)
        self.assertEqual(ev["status"], "running")
        self.assertFalse(ev["eligible"])

        # pullgama refuses while simulation uses project_dir
        with mock.patch.object(ggs, "list_live_processes", return_value=fake_procs):
            rc = ggs.cmd_pull(cfg, as_json=True)
        self.assertNotEqual(rc, 0)

    def test_10_secret_leak_and_forbidden_branch_blocked(self) -> None:
        cfg = self._make_cfg()
        # Secret leak blocked before commit
        secret_file = self.repo / "leaked_note.txt"
        secret_file.write_text("token = ghp_1234567890abcdef1234567890abcdef1234\n", encoding="utf-8")
        with mock.patch.object(ggs, "check_github_auth", return_value=self._fake_ok_auth()), \
             mock.patch.object(ggs, "list_live_processes", return_value=[]):
            rc = ggs.cmd_push(cfg, as_json=True)
        self.assertNotEqual(rc, 0)
        self.assertIn("SAFETY_SCAN_FAILED", ggs.load_state(cfg)["last_error"])
        secret_file.unlink()

        # Forbidden branch (main) rejected
        _git(self.repo, "checkout", "main")
        rc_main = ggs.cmd_push(cfg, as_json=True)
        self.assertNotEqual(rc_main, 0)
        self.assertIn("WRONG_BRANCH", ggs.load_state(cfg)["last_error"])
        _git(self.repo, "checkout", "windows")

    def test_11_pullgama_safe_ff_only_and_dirty_worktree_refusal(self) -> None:
        cfg = self._make_cfg()
        # Dirty worktree refused
        (self.repo / "dirty.txt").write_text("uncommitted\n", encoding="utf-8")
        with mock.patch.object(ggs, "list_live_processes", return_value=[]):
            rc_dirty = ggs.cmd_pull(cfg, as_json=True)
        self.assertNotEqual(rc_dirty, 0)
        (self.repo / "dirty.txt").unlink()

        # Clean fast-forward pull from origin/windows succeeds
        other = self.tmp / "other_ff"
        _git(self.tmp, "clone", str(self.bare), str(other))
        _git(other, "config", "user.name", "Other")
        _git(other, "config", "user.email", "other@example.com")
        _git(other, "checkout", "windows")
        (other / "upstream_ok.txt").write_text("ff ok\n", encoding="utf-8")
        _git(other, "add", "-A")
        _git(other, "commit", "-m", "Upstream FF commit")
        _git(other, "push", "origin", "windows")
        expected_sha = _git(other, "rev-parse", "HEAD")

        with mock.patch.object(ggs, "list_live_processes", return_value=[]):
            rc_ok = ggs.cmd_pull(cfg, as_json=True)
        self.assertEqual(rc_ok, 0)
        self.assertEqual(_git(self.repo, "rev-parse", "HEAD"), expected_sha)


if __name__ == "__main__":
    unittest.main(verbosity=2)
