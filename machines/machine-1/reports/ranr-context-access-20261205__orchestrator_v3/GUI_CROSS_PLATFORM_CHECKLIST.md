# GUI & Cross-Platform Verification Checklist (Linux + Windows — V10 Audited)

- **Updated at**: `2026-12-07T15:30:00+07:00`
- **Canonical Scientific Source (Frozen Collect)**: `research/canonical-collect-freeze-20261206` / `a6b0d9ef71b969bc355b6586397c6ad5bf72194d`
- **Isolated Dev Worktree (Windows/P1 Fixes)**: `dev/v10-readiness-and-fixes-20261207` / `a22574e012f9cb58e99472796b1289eb48bb817a`
- **Source Provenance SHA256 (Canonical)**: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`
- **Native Kernel JAR SHA256**: `d3a5b40811b8ff7fa3de79af1a1ea95833922dabe579d66fc8747bcdd1513a40`

---

## 1. Platform Verification Matrix (Honest Status — Zero Fabrication)

| Target | Mode | Status | Evidence / Reason |
|---|---|---|---|
| **Linux GAMA 1.9.3 Headless** (`models/main.gaml` 4/4 XML bindings) | Headless | **`VERIFIED`** | `source-canonical/evidence/canonical_20261206/portable_gama193.json` |
| **Linux GAMA 1.9.3 Headless `Quick Preview`** | Headless | **`VERIFIED`** (`PREVIEW_PASS`) | `source-canonical/evidence/canonical_20261206/portable_gama193.json` |
| **Linux GAMA 1.9.3 Headless `Collect training data` (7-day)** | Headless | **`RUNNING`** (3/6 `VERIFIED_SEALED`, Run 04 `RUNNING`) | `COLLECT_STATUS.json`, `VALIDATION_SUMMARY.json` |
| **Linux Native `verify_vinfast_infrastructure.py` (7/7 fixtures)** | Headless (`source-dev-v10`) | **`PASS`** (7/7 exit 0) | `orchestrator_v3/v10/evidence/verify_vinfast_fixtures_v10/receipt.json` |
| **Linux Interactive GAMA GUI** (displays/monitors/controls) | Interactive GUI | **`NOT_RUN_IN_HEADLESS`** | Headless automation cannot drive Eclipse SWT GUI; user GUI PID `855603` left untouched |
| **Windows Static Line-Ending & Bundle Audit** (`.gitattributes`, `build.json` 8/8) | Static audit | **`VERIFIED`** | `WINDOWS_SUCCESSOR_CHECKOUT_BYTES.json`, Agent 09 V10 audit |
| **Windows GAMA 1.9.3 Interactive GUI & Execution** | Windows Host | **`NOT_EXECUTED`** | No Windows host accessible; runbook & PS1 script prepared in `orchestrator_v3/v10/` |

---

## 2. `models/main.gaml` Verified GUI Architecture (Agent 09 V10 Audit)

- **4 GUI Experiments**:
  1. `"Run me"` (`main.gaml:421-619`) — base GUI (`seed=42`, `Shortest Path`, `fixed_station`, `ranr_managed_session=true`, `72` parameters across 10 categories, `52` monitors, `4` 2D displays: `"Mobile station layouts (synthetic)"`, `Computer`, `"Chart"`, `"Inconvenience Parameters"`).
  2. `"Collect training data"` (`main.gaml:620-633`, `parent:"Run me"`) — `seed=800001`, 7-day protocol (`warmup=360, measure=10080, deadline=360`), `train` split, `"Validate and build calibration"` user command.
  3. `"Quick Preview"` (`main.gaml:635-640`, `parent:"Run me"`) — `warmup=0, measure=10, deadline=10`.
  4. `"Scientific Evaluation"` (`main.gaml:642-646`, `parent:"Run me"`) — `RANR-AW` / ablations, enforces trained artifacts (`ranr_development=false`).
- **Mode Switch (`fixed_station` ↔ `mobile_robot`)**: Switching `charging_system_mode="mobile_robot"` unlocks the 8 Robot parameters and activates `"Mobile station layouts (synthetic)"` (`113` robots, `93` docks, `2,008` parking bays).

---

## 3. Cross-Platform Risks Found in V10 Audit & Remediation Status

| ID | Severity | Finding | Status |
|---|---|---|---|
| `P0_WINDOWS_PRECOLLECT_POSIX_PATH` | `P0` (Windows) | `precollect.py:34` uses `str(p.relative_to(ROOT))` (backslashes on Windows) vs POSIX keys in `station_access_review.json`, blocking `"Collect training data"` on Windows. | **FIXED & TESTED** on `source-dev-v10` (`a22574e`, `.as_posix()` + `encoding='utf-8'`) |
| `P0_WINDOWS_HEADLESS_LAUNCHER` | `P0` (Windows CLI) | `launcher.py`/`headless.py`/`validation.py` use `/usr/bin/time`, `os.killpg`, `fcntl`, `/proc`, and raw `file:{path}` URIs. Stock GAMA GUI + `gui_calibration.py` bridge avoids these. | Logged for post-Collect Windows CLI successor |
| `P1_WINDOWS_UTF8_AND_PROVENANCE_POSIX` | `P1` | Unqualified `read_text()`/`write_text()` risks cp1252 failure on Vietnamese streets (`Hoàng Hoa Thám`, `Nguyễn Cơ Thạch`); `headless.py:provenance()` uses OS path separators. | `precollect.py` & `paths.py` fixed on `a22574e`; full `provenance()` POSIX normalization deferred to successor |
| `P1_CAI_DAT_WINDOWS_PYTHON_GUARD` | `P1` | `CAI_DAT_WINDOWS.cmd:20-30` may create a broken `.venv` on Python 3.14 and skip recreation; trailing backslash breaks process check. | Documented in `WINDOWS_VERIFICATION_RUNBOOK.md` |

---

## 4. Actionable Windows Verification Assets (Ready for Windows Host)

- Step-by-step runbook: [`WINDOWS_VERIFICATION_RUNBOOK.md`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/WINDOWS_VERIFICATION_RUNBOOK.md)
- PowerShell parity & dropin JAR verifier: [`verify_windows_parity.ps1`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/verify_windows_parity.ps1)
