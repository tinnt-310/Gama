# SEVEN-DAY COLLECT REPORT — Fixed Station (`fixed_station`)

- **Generated at**: `2026-12-08T10:26:54+07:00`
- **Canonical commit**: `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (`research/canonical-collect-freeze-20261206`)
- **Source provenance SHA256**: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`
- **Infrastructure**: 11 stations (`cs_1`–`cs_11`), 125 fixed ports, 7,195 kW total nameplate.
- **Protocol**: `collect-7day-measurement-v1` (360 min warmup + 7-day 10,080 min measurement + 360 min deadline; Shortest Path advisory baseline; predictor OFF; NO BUILD/training).

## 1. Per-Seed Episode Metrics

| Run | Seed | Meas Intents (Comp / Cens / Fail) | Stranded | Fitness Vector | Wait P50/P95/P99 (min) | Comp P50/P95 (min) | Deliv kWh | Unmet kWh | Wall (h) | RSS (GiB) |
|---|---:|---|---:|---|---|---|---:|---:|---:|---:|
| `run_01_fixed_station_seed800001` | `800001` | 3996 (3959/37/0) | 0 | `[0.0000, 5.8815, 0.0031, 0.0533, 0.1779]` | 0.00/19.63/53.24 | 42.58/130.65 | 62382.1 | 662.3 | 5.43 | 4.49 |
| `run_03_fixed_station_seed800002` | `800002` | 4223 (4181/42/0) | 0 | `[0.0000, 5.7690, 0.0034, 0.0534, 0.1865]` | 0.00/30.14/77.29 | 42.61/134.96 | 64379.2 | 662.7 | 5.90 | 4.53 |
| `run_05_fixed_station_seed800003` | `800003` | 4077 (4026/51/0) | 0 | `[0.0000, 5.8639, 0.0041, 0.0683, 0.1787]` | 0.00/22.62/60.32 | 43.70/133.87 | 65078.8 | 848.3 | 6.31 | 4.74 |

## 2. Per-Station 7-Day Profile (Mean Across Sealed Seeds, Including `cs_5` & `cs_6`)

| Station | Mean Busy Ratio | Mean Queue | Mean Queue-Nonempty Snaps | Max Queue | Mean Day-7 Grid kWh |
|---|---:|---:|---:|---:|---:|
| `cs_1` | 0.3710 | 0.273 | 212.7 | 10 | 7572.31 |
| `cs_2` | 0.1197 | 0.000 | 1.0 | 1 | 4893.09 |
| `cs_3` | 0.2492 | 0.703 | 192.0 | 22 | 10983.78 |
| `cs_4` | 0.0488 | 0.000 | 0.0 | 0 | 2905.91 |
| `cs_5` | 0.0304 | 0.000 | 0.0 | 0 | 4514.69 |
| `cs_6` | 0.3832 | 0.256 | 191.7 | 9 | 6646.47 |
| `cs_7` | 0.1667 | 0.003 | 5.7 | 2 | 5492.84 |
| `cs_8` | 0.0518 | 0.000 | 0.0 | 0 | 11524.41 |
| `cs_9` | 0.1297 | 0.024 | 15.7 | 7 | 11782.25 |
| `cs_10` | 0.0604 | 0.000 | 0.0 | 0 | 6211.58 |
| `cs_11` | 0.0085 | 0.000 | 0.0 | 0 | 1179.08 |

## 4. Censored vs Completed Separation & SOC Summary

- Percentiles above are computed strictly on **completed measured intents** (`measured=true`, `status='completed'`, `right_censored=false`).
- Right-censored measured intents (`right_censored=true`) are reported separately in `COLLECT_ANALYSIS_SUMMARY.json` to avoid downward bias.
- Mean SOC at need (measured): `45.82%`; Mean final SOC (completed): `85.88%`.
