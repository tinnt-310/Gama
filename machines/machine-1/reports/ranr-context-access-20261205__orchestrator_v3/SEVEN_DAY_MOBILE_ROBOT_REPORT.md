# SEVEN-DAY COLLECT REPORT — Mobile Robot (`mobile_robot`)

- **Generated at**: `2026-12-08T10:26:54+07:00`
- **Canonical commit**: `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (`research/canonical-collect-freeze-20261206`)
- **Source provenance SHA256**: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`
- **Infrastructure**: 11 stations (`cs_1`–`cs_11`), 113 local mobile robots (200 kWh each, 66.67 kW EV output, 120 kW dock recharge, 93 docks, 11,160 kW grid, no inter-station relocation).
- **Protocol**: `collect-7day-measurement-v1` (360 min warmup + 7-day 10,080 min measurement + 360 min deadline; Shortest Path advisory baseline; predictor OFF; NO BUILD/training).

## 1. Per-Seed Episode Metrics

| Run | Seed | Meas Intents (Comp / Cens / Fail) | Stranded | Fitness Vector | Wait P50/P95/P99 (min) | Comp P50/P95 (min) | Deliv kWh | Unmet kWh | Wall (h) | RSS (GiB) |
|---|---:|---|---:|---|---|---|---:|---:|---:|---:|
| `run_02_mobile_robot_seed800001` | `800001` | 4005 (3973/32/0) | 0 | `[0.0000, 5.8799, 0.0026, 0.0481, 0.1408]` | 0.50/37.37/86.24 | 43.14/127.40 | 62548.9 | 597.0 | 6.16 | 4.39 |
| `run_04_mobile_robot_seed800002` | `800002` | 4221 (4182/39/0) | 0 | `[0.0000, 5.7693, 0.0031, 0.0519, 0.1685]` | 0.60/66.31/122.78 | 43.40/149.46 | 64354.2 | 644.4 | 6.61 | 4.54 |
| `run_06_mobile_robot_seed800003` | `800003` | 4056 (4011/45/0) | 0 | `[0.0000, 5.8656, 0.0036, 0.0619, 0.1584]` | 0.60/56.81/98.75 | 44.76/140.15 | 64887.5 | 769.1 | 6.95 | 4.68 |

## 2. Per-Station 7-Day Profile (Mean Across Sealed Seeds, Including `cs_5` & `cs_6`)

| Station | Mean Busy Ratio | Mean Queue | Mean Queue-Nonempty Snaps | Max Queue | Mean Day-7 Grid kWh |
|---|---:|---:|---:|---:|---:|
| `cs_1` | 0.0000 | 0.922 | 529.3 | 15 | 8352.67 |
| `cs_2` | 0.0000 | 0.248 | 219.7 | 9 | 5267.18 |
| `cs_3` | 0.0000 | 0.844 | 257.3 | 29 | 10879.26 |
| `cs_4` | 0.0000 | 0.008 | 15.7 | 1 | 2637.84 |
| `cs_5` | 0.0000 | 0.015 | 28.3 | 4 | 4129.68 |
| `cs_6` | 0.0000 | 0.549 | 413.7 | 14 | 7389.79 |
| `cs_7` | 0.0000 | 0.017 | 34.3 | 2 | 5020.74 |
| `cs_8` | 0.0000 | 0.031 | 60.3 | 2 | 11532.47 |
| `cs_9` | 0.0000 | 0.415 | 177.3 | 17 | 12126.33 |
| `cs_10` | 0.0000 | 0.015 | 29.7 | 2 | 6625.91 |
| `cs_11` | 0.0000 | 0.002 | 4.0 | 1 | 901.18 |

## 3. Mobile Robot Fleet Energy Conservation Ledger & Utilization

| Run | Seed | Initial kWh | Grid kWh | EV Delivered kWh | Transfer Loss kWh | Dock Loss kWh | Move kWh | Final Stored kWh | Residual kWh | Robot Active Util | Dock Util |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `run_02_mobile_robot_seed800001` | `800001` | 22600.00 | 73836.52 | 65586.03 | 7287.34 | 7383.65 | 2.728 | 16176.77 | -9.000e-08 | 0.1116 | 0.0368 |
| `run_04_mobile_robot_seed800002` | `800002` | 22600.00 | 75498.29 | 66706.91 | 7411.88 | 7549.83 | 3.026 | 16426.64 | -1.300e-07 | 0.1154 | 0.0376 |
| `run_06_mobile_robot_seed800003` | `800003` | 22600.00 | 76045.88 | 67335.80 | 7481.76 | 7604.59 | 3.005 | 16220.72 | -1.400e-07 | 0.1163 | 0.0379 |

## 4. Censored vs Completed Separation & SOC Summary

- Percentiles above are computed strictly on **completed measured intents** (`measured=true`, `status='completed'`, `right_censored=false`).
- Right-censored measured intents (`right_censored=true`) are reported separately in `COLLECT_ANALYSIS_SUMMARY.json` to avoid downward bias.
- Mean SOC at need (measured): `45.81%`; Mean final SOC (completed): `85.87%`.
