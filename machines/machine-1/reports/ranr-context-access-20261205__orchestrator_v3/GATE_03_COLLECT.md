# GATE 03 — Seven-Day Collect Operations, Validation & Sealing Status

- **Mission ID**: `gama-ranr-aw-orchestrator-v3-20261206`
- **Updated at**: `2026-12-07T00:37:30+07:00`
- **Gate 3 Status**: **`RUNNING`** (**NOT `COMPLETE`** until all 6 episodes are `VERIFIED_SEALED` and all 3 paired exogenous parity checks PASS)
- **Durable Service**: `systemd --user` unit `ranr-canonical-collect-v9.service` (`Linger=yes`, Main PID `676996`, started `2026-12-06T20:55:40+07:00`)
- **Strict Boundary**: `BUILD_calibration = false`, `training = false`, `heldout = false`.

---

## 1. Frozen Collect Protocol (`COLLECT_PLAN.json`)

- **Protocol**: `collect-7day-measurement-v1` (`data_split = "train"`, `calibrating = true`, `calibration = ""`, `recommendation_method = "Shortest Path"`)
- **Horizon per Episode**: `10,800` simulated minutes (`warmup = 360 min` + `measure = 10,080 min [7 days]` + `deadline = 360 min`, `step = 60 s`, `physical_substep = 1.0 s`)
- **Execution Profile**: `agent_query_cache = true`, `timeout_seconds = null`, `RANR_JAVA_HEAP_MIB = 8192`, `RANR_JAVA_GC = serial`, `OPENBLAS_NUM_THREADS = 1`, `OMP_NUM_THREADS = 1`
- **Frozen Source**: `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (`source_provenance_sha256: 81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`)

---

## 2. Live 6-Episode Queue Status (as of `2026-12-07T00:36:35+07:00`)

Source: [`COLLECT_STATUS.json`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/COLLECT_STATUS.json)

| # | Run ID | Mode | Seed | Status | Progress | Worker / JVM PID | RSS / Resources |
|---:|---|---|---:|---|---|---|---|
| 1 | `run_01_fixed_station_seed800001` | `fixed_station` | `800001` | **`RUNNING`** | `8,298 / 10,800` min (**76.83%**), `10,600` requests, `0` scenario gens | `677002` / `677180` | `3.96 GiB` RSS (`16.60 GiB` host avail, `591.76 GiB` disk free) |
| 2 | `run_02_mobile_robot_seed800001` | `mobile_robot` | `800001` | `PENDING` | Queued | — | Config SHA `3f0825f0...` |
| 3 | `run_03_fixed_station_seed800002` | `fixed_station` | `800002` | `PENDING` | Queued | — | Config SHA `eb8d5c53...` |
| 4 | `run_04_mobile_robot_seed800002` | `mobile_robot` | `800002` | `PENDING` | Queued | — | Config SHA `11c2ec79...` |
| 5 | `run_05_fixed_station_seed800003` | `fixed_station` | `800003` | `PENDING` | Queued | — | Config SHA `46fc1921...` |
| 6 | `run_06_mobile_robot_seed800003` | `mobile_robot` | `800003` | `PENDING` | Queued | — | Config SHA `b7a6790e...` |

**Resource Admission Note**: Because interactive GAMA GUI PID `855603` remains open and untouched on this 30 GiB host (`MemAvailable ~16.60 GiB`), the supervisor safely enforces 1 active JVM (`9 GiB reservation + 4 GiB reserve`) with zero swap pressure. Estimated completion for Run 01 is ~`02:05+07:00`, followed automatically by Runs 02–06 (~24–27h total wall time for all 6 episodes if serialized, or faster if host RAM frees up above 22 GiB).

---

## 3. Automated Post-Collect Validation, Sealing & Final Report Pipeline

Each completed episode automatically triggers [`validate_and_seal_episode.py`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/validate_and_seal_episode.py) (fresh subprocess, read-only on raw outputs):
1. Frozen `source_provenance_sha256` & `CANONICAL_MANIFEST.json` hash verification.
2. Full independent native validation stack (`checked_result`, `validate_collection`, `validate_native_result`, `validate_days(7)`, `validate_measurement_coverage`, `validate_collection_payloads`, `validate_communication_counter`, `audit_collect_folder(full=True)`).
3. Typed 5-field routing-context telemetry check + read-only calibration consumer dry-run (`ranr.gama.pipeline.arrival_context` + `validate_recorded_context`, **zero BUILD/training**).
4. Per-episode immutable outputs written outside raw dataset folder: `SHA256_MANIFEST.json`, `VALIDATION_REPORT.json`, `DATASET_METADATA.json`, `SEALED_RECEIPT.json`.
5. Once both `fixed_station` and `mobile_robot` for any seed (`800001`, `800002`, `800003`) are `VERIFIED_SEALED`, automatic 6-artifact paired exogenous SHA256 parity (`PAIRED_EXOGENOUS_PARITY_seed<S>.json`).
6. Once all 6 episodes are `VERIFIED_SEALED` and all 3 paired exogenous parity checks PASS, automatic execution of [`analyze_canonical_collect.py`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/analyze_canonical_collect.py), producing:
   - `COLLECT_ANALYSIS_SUMMARY.json`
   - Matplotlib charts under `canonical_collect_v9/charts/`
   - `SEVEN_DAY_FIXED_STATION_REPORT.md`
   - `SEVEN_DAY_MOBILE_ROBOT_REPORT.md`
   - `CROSS_MODE_COMPARISON.md`
   - `TRAINING_READINESS_REPORT.md`
   - `FINAL_REPORT.md`

---

## 4. Monitoring Commands (Read-Only)

```bash
systemctl --user status ranr-canonical-collect-v9.service --no-pager
cat /home/tinnt/Vinuni/research/ranr-context-access-20261205/CURRENT_STATUS.json
cat /home/tinnt/Vinuni/research/ranr-context-access-20261205/COLLECT_STATUS.json
journalctl --user -u ranr-canonical-collect-v9.service -n 50 --no-pager
```
