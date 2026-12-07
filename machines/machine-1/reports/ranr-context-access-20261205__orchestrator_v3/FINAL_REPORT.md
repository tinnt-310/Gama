# INTERIM PROGRESS REPORT — Canonical 7-Day GAMA/RANR-AW Collect (`3 OF 6 VERIFIED_SEALED`, `RUNNING`)

> **STATUS: `RUNNING` (`INTERIM_3_OF_6_SEALED` — NOT FINAL `COMPLETE`)**
> This interim report tracks the 3 already-sealed 7-day episodes while `ranr-canonical-collect-v9.service` executes Runs 04–06. Once all 6 episodes reach `VERIFIED_SEALED` and all 3 paired exogenous parity checks PASS, `canonical_collect_supervisor.py` will automatically run `analyze_canonical_collect.py` and replace this file with the complete 6-of-6 `FINAL_REPORT.md` plus `BAO_CAO_PHAN_TICH_7_NGAY_VI.md`, `SEVEN_DAY_FIXED_STATION_REPORT.md`, `SEVEN_DAY_MOBILE_ROBOT_REPORT.md`, `CROSS_MODE_COMPARISON.md`, `TRAINING_READINESS_REPORT.md`, and 8 final charts.

- **Updated at**: `2026-12-07T15:32:00+07:00`
- **Canonical Worktree (Frozen & Clean)**: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/source-canonical` (`a6b0d9ef71b969bc355b6586397c6ad5bf72194d`)
- **Source Provenance SHA256**: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`
- **Strict Boundary**: `BUILD_calibration = false`, `training = false`, `heldout = false`.

## 1. Live 6-Episode Progress

| # | Run ID | Mode | Seed | Status | Meas Intents (Comp/Cens/Fail) | Stranded | Wait P50/P95/P99 (min) | Operational `J` | Wall (h) |
|---:|---|---|---:|---|---|---:|---|---:|---:|
| 1 | `run_01_fixed_station_seed800001` | `fixed_station` | `800001` | **`VERIFIED_SEALED`** | `3,996` (`3,959`/`37`/`0`) | `0` | `0.00 / 19.63 / 53.24` | `0.17795` | `5.43` |
| 2 | `run_02_mobile_robot_seed800001` | `mobile_robot` | `800001` | **`VERIFIED_SEALED`** | `4,005` (`3,973`/`32`/`0`) | `0` | `0.50 / 37.37 / 86.24` | `0.14080` | `6.16` |
| 3 | `run_03_fixed_station_seed800002` | `fixed_station` | `800002` | **`VERIFIED_SEALED`** | `4,223` (`4,181`/`42`/`0`) | `0` | `0.00 / 30.14 / 77.29` | `0.18650` | `5.90` |
| 4 | `run_04_mobile_robot_seed800002` | `mobile_robot` | `800002` | **`RUNNING`** (`23.74%`) | In progress (`2,564 / 10,800` min) | — | — | — | — |
| 5 | `run_05_fixed_station_seed800003` | `fixed_station` | `800003` | **`PENDING`** | Queued | — | — | — | — |
| 6 | `run_06_mobile_robot_seed800003` | `mobile_robot` | `800003` | **`PENDING`** | Queued | — | — | — | — |

- **Paired Exogenous Parity**: Seed `800001` = **`PASS` (6/6 bit-for-bit identical)**; Seeds `800002`, `800003` = `PENDING`.

## 2. Detailed V10 Companion Reports

- Interim Vietnamese 3-episode analysis + 8 charts: [`INTERIM_3_EPISODE_REPORT_VI.md`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/INTERIM_3_EPISODE_REPORT_VI.md)
- Scientific experimental design audit & equal-budget blueprint: [`EXPERIMENTAL_DESIGN_AUDIT.md`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/EXPERIMENTAL_DESIGN_AUDIT.md)
- Training & calibration readiness report (`DRY_RUN_PASS`): [`TRAINING_READINESS_REPORT.md`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/TRAINING_READINESS_REPORT.md)
- Cross-platform GUI checklist & Windows runbook (`NOT_EXECUTED`): [`GUI_CROSS_PLATFORM_CHECKLIST.md`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/GUI_CROSS_PLATFORM_CHECKLIST.md), [`WINDOWS_VERIFICATION_RUNBOOK.md`](file:///home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/WINDOWS_VERIFICATION_RUNBOOK.md)
