# FINAL REPORT — Canonical 7-Day GAMA/RANR-AW Collect (Fixed Station vs Mobile Robot)

- **Generated at**: `2026-12-08T10:26:54+07:00`
- **Canonical worktree**: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/source-canonical`
- **Git branch / commit**: `research/canonical-collect-freeze-20261206` / `a6b0d9ef71b969bc355b6586397c6ad5bf72194d`
- **Source provenance SHA256**: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`
- **Scope**: 6 sealed 7-day Collect datasets (2 modes × 3 seeds). **NO BUILD calibration, NO RANR-AW training, NO held-out evaluation executed.**

## 1. Per-Episode Sealed Summary

| Run | Mode | Seed | Requests | Contexts | Stranded | Fitness Vector `[stranded, unserved, not_on_time, unmet_kWh, J]` | Wait P95 (min) | Wall (h) | Peak RSS (GiB) | Disk (MiB) |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|
| `run_01_fixed_station_seed800001` | `fixed_station` | `800001` | 14421 | 13695 | 0 | `[0.000000, 5.881463, 0.003060, 0.053327, 0.177946]` | 19.63 | 5.43 | 4.49 | 429.9 |
| `run_02_mobile_robot_seed800001` | `mobile_robot` | `800001` | 13482 | 12816 | 0 | `[0.000000, 5.879933, 0.002576, 0.048069, 0.140802]` | 37.37 | 6.16 | 4.39 | 2215.1 |
| `run_03_fixed_station_seed800002` | `fixed_station` | `800002` | 15787 | 15000 | 0 | `[0.000000, 5.768954, 0.003381, 0.053356, 0.186499]` | 30.14 | 5.90 | 4.53 | 437.6 |
| `run_04_mobile_robot_seed800002` | `mobile_robot` | `800002` | 15018 | 14266 | 0 | `[0.000000, 5.769276, 0.003140, 0.051881, 0.168457]` | 66.31 | 6.61 | 4.54 | 2299.7 |
| `run_05_fixed_station_seed800003` | `fixed_station` | `800003` | 18304 | 17446 | 0 | `[0.000000, 5.863856, 0.004106, 0.068291, 0.178681]` | 22.62 | 6.31 | 4.74 | 445.7 |
| `run_06_mobile_robot_seed800003` | `mobile_robot` | `800003` | 17294 | 16510 | 0 | `[0.000000, 5.865627, 0.003623, 0.061919, 0.158447]` | 56.81 | 6.95 | 4.68 | 2213.7 |

## 2. Three-Seed Aggregate Comparison (Episode-Level `n = 3`)

| Mode | Mean Requests | Mean Contexts | Mean Stranded | Objective J (95% t-CI) | Wait P95 min (95% t-CI) | Mean Wall (h) | Max RSS (GiB) | Total Disk (GiB) |
|---|---:|---:|---:|---|---|---:|---:|---:|
| `fixed_station` | 16170.7 | 15380.3 | 0.00 | 0.18104 ± 0.00474 (95% CI [0.16927, 0.19282]) | 24.13 ± 5.42 (95% CI [10.67, 37.58]) | 5.88 | 4.74 | 1.28 |
| `mobile_robot` | 15264.7 | 14530.7 | 0.00 | 0.15590 ± 0.01400 (95% CI [0.12112, 0.19069]) | 53.50 ± 14.75 (95% CI [16.86, 90.14]) | 6.57 | 4.68 | 6.57 |

## 3. Paired Exogenous Input Parity (6 Artifacts per Seed)

- Seed `800001`: **PASS** (`all_six_matched=True`)
- Seed `800002`: **PASS** (`all_six_matched=True`)
- Seed `800003`: **PASS** (`all_six_matched=True`)

## 4. Station Spotlight: `cs_5` and `cs_6`

| Run | `cs_5` Nonempty Queue Snaps / Max Q | `cs_6` Nonempty Queue Snaps / Max Q | `cs_5` Day-7 Grid kWh | `cs_6` Day-7 Grid kWh |
|---|---|---|---|---|
| `run_01_fixed_station_seed800001` | 0/2016 (max 0) | 153/2016 (max 7) | 4532.84 | 6681.40 |
| `run_02_mobile_robot_seed800001` | 35/2016 (max 4) | 330/2016 (max 4) | 4089.44 | 7236.14 |
| `run_03_fixed_station_seed800002` | 0/2016 (max 0) | 198/2016 (max 9) | 4151.00 | 6302.19 |
| `run_04_mobile_robot_seed800002` | 22/2016 (max 1) | 413/2016 (max 14) | 4168.96 | 7110.94 |
| `run_05_fixed_station_seed800003` | 0/2016 (max 0) | 224/2016 (max 6) | 4860.23 | 6955.83 |
| `run_06_mobile_robot_seed800003` | 28/2016 (max 1) | 498/2016 (max 7) | 4130.63 | 7822.27 |

## 5. Companion V10 Reports & Charts

- `BAO_CAO_PHAN_TICH_7_NGAY_VI.md` (Báo cáo khoa học đầy đủ tiếng Việt)
- `SEVEN_DAY_FIXED_STATION_REPORT.md`
- `SEVEN_DAY_MOBILE_ROBOT_REPORT.md`
- `CROSS_MODE_COMPARISON.md`
- `TRAINING_READINESS_REPORT.md`
- `COLLECT_ANALYSIS_SUMMARY.json`
- Charts generated: `8` files under `canonical_collect_v9/charts/`

## 6. Scientific Interpretation & Limitations

- **Infrastructure budget asymmetry**: `fixed_station` has 125 fixed ports (7,195 kW nameplate); `mobile_robot` has 113 local mobile robots (200 kWh each, 66.67 kW EV output, 120 kW dock recharge, 11,160 kW grid, no inter-station relocation). This is NOT an equal-resource-budget comparison.
- **`queue_component` asymmetry caveat**: `ChargingService.gaml:426-431` uses nameplate robot capacity for `queue_pressure` rather than frozen-state FIFO DES, producing lower `queue_component` in `J` even when `wait_p95` is higher. Always interpret physical service metrics alongside `J`.
- **Recommendation baseline**: Shortest Path is advisory only (`compliance=0.8`, `defer=0.05`, `decline=0.0`, `abandon_after=-1.0`, soft 360-min deadline). RANR-AW predictor is OFF and no calibration was loaded.
- **Simulation assumptions**: Station road portals (including `cs_5` service boundary on OSM way `196896044`, 5.43 m from GPS) are declared `INFERRED`/`ASSUMED` simulation boundaries, NOT legal field entrance certificates. Windows GUI remains `NOT_EXECUTED`.

## 7. Readiness for Next Phase (BUILD Calibration & Training — NOT EXECUTED)

- All 6 train-split 7-day episodes (`fixed_station` & `mobile_robot` × seeds `800001`, `800002`, `800003`) are `VERIFIED_SEALED` under one frozen canonical source identity.
- Paired exogenous SHA256 parity holds across all 3 seeds.
- **Boundary respected**: Official BUILD calibration, RANR-AW training, hyperparameter optimization, and held-out evaluation have NOT been executed.
