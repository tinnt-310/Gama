# TRAINING & CALIBRATION READINESS REPORT (NO BUILD / NO TRAINING EXECUTED)

- **Generated at**: `2026-12-08T10:26:54+07:00`
- **Canonical commit**: `a6b0d9ef71b969bc355b6586397c6ad5bf72194d`
- **Source provenance SHA256**: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`
- **Scope Boundary**: Official BUILD calibration, RANR-AW training, hyperparameter optimization, and held-out scientific evaluation have **NOT** been executed.

## 1. Dataset Seal & Consumer Verification Checklist

| Run ID | Mode | Seed | Sealed | Contexts | Turn-Prefix Nonempty | Via-Relation Nonempty | Consumer Dry-Run |
|---|---|---:|---|---:|---:|---:|---|
| `run_01_fixed_station_seed800001` | `fixed_station` | `800001` | `VERIFIED_SEALED` | 13695 | 8173 | 24 | `PASS` |
| `run_02_mobile_robot_seed800001` | `mobile_robot` | `800001` | `VERIFIED_SEALED` | 12816 | 7263 | 25 | `PASS` |
| `run_03_fixed_station_seed800002` | `fixed_station` | `800002` | `VERIFIED_SEALED` | 15000 | 8915 | 22 | `PASS` |
| `run_04_mobile_robot_seed800002` | `mobile_robot` | `800002` | `VERIFIED_SEALED` | 14266 | 8211 | 25 | `PASS` |
| `run_05_fixed_station_seed800003` | `fixed_station` | `800003` | `VERIFIED_SEALED` | 17446 | 12207 | 15 | `PASS` |
| `run_06_mobile_robot_seed800003` | `mobile_robot` | `800003` | `VERIFIED_SEALED` | 16510 | 11287 | 16 | `PASS` |

## 2. Paired Exogenous Input Parity (6 Artifacts per Seed)

- Seed `800001`: **PASS** (`all_six_matched=True`)
- Seed `800002`: **PASS** (`all_six_matched=True`)
- Seed `800003`: **PASS** (`all_six_matched=True`)

## 3. Pre-BUILD Engineering Checklist (Identified in V10 Audit)

- Resolve 7-day vs 60h downstream binding mismatch (`research_accuracy.py`, `matched_binding.py`, `long_collection.py`) on successor before official BUILD.
- Ensure mode-qualified calibration pointer (`gui_calibration/<mode>/latest.json`, already fixed on `source-dev-v10`).
- Add `Shortest Path` baseline to held-out `METHODS` (`headless.py`, `evaluation.py`) and evaluate `response_prior` Shortest-Path shift.
- Reconcile `mobile_robot` `queue_pressure` & `snapshot_load` (`ChargingService.gaml:360-377,426-431`) before official `mobile_robot` RANR-AW training.
- Proceed to official BUILD / training **only** upon explicit authorization.
