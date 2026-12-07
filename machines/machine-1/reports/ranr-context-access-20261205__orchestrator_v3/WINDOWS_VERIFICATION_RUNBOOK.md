# Windows Clean-Install, Parity & GAMA 1.9.3 GUI Verification Runbook

- **Status**: Windows GUI & Windows execution = **`NOT_EXECUTED`** (this Linux session has no Windows host access; never mark Windows PASS without executing this runbook on an actual Windows machine).
- **Canonical Linux Collect Commit**: `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (`source_provenance_sha256: 81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`)
- **Isolated Dev Fix Commit (`source-dev-v10`)**: `a22574e012f9cb58e99472796b1289eb48bb817a` (fixes Windows `precollect.py` `.as_posix()` + UTF-8 P0, `paths.py` UTF-8/POSIX, `long_collection.py` mode pointer, `verify_vinfast_infrastructure.py`).

---

## Critical Windows Blocker Warning (Discovered in V10 Agent 09 Audit)

1. **`P0_WINDOWS_PRECOLLECT_POSIX_PATH` (`src/ranr/gama/precollect.py:34`)**: On frozen commit `a6b0d9e`, `str(p.relative_to(ROOT))` emits Windows backslashes (`models\main.gaml`), which fails matching POSIX keys in `station_access_review.json` during `"Collect training data"` on Windows. **Already fixed on `dev/v10-readiness-and-fixes-20261207` (`a22574e`)** — verify with `verify_windows_parity.ps1` before running official GUI Collect on Windows.
2. **Headless CLI (`scripts/gama.py`, `scripts/run_session.py`, `ranr validate`)**: Uses Linux-specific `/usr/bin/time`, `os.killpg`, `fcntl`, `/proc`, and raw `file:{path}` URIs. On Windows, use **stock GAMA 1.9.3 GUI + `scripts/gui_calibration.py` bridge** (which uses `PYTHONUTF8=1` and `encoding='utf-8-sig'` cleanly).
3. **`CAI_DAT_WINDOWS.cmd` clean-install note**: Install **64-bit Python 3.10–3.13** (do NOT let `py -3` pick Python 3.14 or 32-bit; if `.venv` fails version check, delete `.venv` before re-running `CAI_DAT_WINDOWS.cmd`), and enter the GAMA 1.9.3 path **without** a trailing backslash (e.g. `C:\GAMA_1.9.3`).

---

## Step-by-Step Windows Verification Procedure

1. **Fetch from `origin/linux`** (never touch `main`):
   ```powershell
   git fetch origin linux
   ```
2. **Run checksum & plugin verification script** (`verify_windows_parity.ps1`):
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\verify_windows_parity.ps1 -CheckoutDir "C:\Gama_Checkouts\canonical-20261206" -GamaHome "C:\GAMA_1.9.3"
   ```
   Confirm `JAR SHA256 == d3a5b40811b8ff7fa3de79af1a1ea95833922dabe579d66fc8747bcdd1513a40` and `roads_motorcar_20261205.shp SHA256 == e94bd1ff96dddff280a47b27cd3a8f6b63b877faf3c3f884cec9daf7c258618b`.
3. **Install clean `.venv` & stock GAMA dropin plugin**:
   Run `CAI_DAT_WINDOWS.cmd` with 64-bit Python 3.10–3.13 and GAMA 1.9.3 closed.
4. **Open `models/main.gaml` in GAMA 1.9.3 GUI on Windows** and verify all 4 experiments:
   - **`Quick Preview`**: Runs 20 min (`warmup=0, measure=10, deadline=10`), renders `Computer`, `Chart`, `Inconvenience Parameters` cleanly with 11 stations (`cs_1`–`cs_11`), zero red exceptions.
   - **Mode Switch (`fixed_station` ↔ `mobile_robot`)**: Switching `charging_system_mode = "mobile_robot"` unlocks the 8 Robot parameters and renders `"Mobile station layouts (synthetic)"` with 113 robots / 93 docks / 2,008 parking bays.
   - **`Run me`**: Verify 72 parameters, 52 monitors, 4 displays, and mid-run `ranr_configuration_guard` abort on non-visual edits.
   - **`Collect training data`**: Verify defaults (`seed=800001`, `Shortest Path`, 7-day `10080 min` measure, `train` split) and test `"Validate and build calibration"` button (using `source-dev-v10` fix for `precollect.py`).
   - **`Scientific Evaluation`**: Confirm refusal to run without trained `RANR-AW` artifacts (`ranr_development = false`).
5. **Cross-OS Bounded Parity Check**: Execute one 730-min bounded Collect (`seed=800001`, `fixed_station`) on Windows and compare all 6 exogenous SHA256 hashes against Linux `V8_BOUNDED_FINAL_REVIEW.json` / `run_01`.
