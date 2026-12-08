# CROSS-MODE COMPARISON — Fixed Station vs Mobile Robot (3 Paired Seeds)

- **Generated at**: `2026-12-08T10:26:54+07:00`
- **Canonical commit**: `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (`source_provenance_sha256: 81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`)
- **Statistical unit**: Independent 7-day episode (`n=3` seeds, `df=2`, `t_crit=4.3027`). Correlated within-episode requests are NOT treated as independent replicates.
- **Critical Caveats**: (1) Deployed infrastructure budgets are NOT equal (`+55.1%` grid kW and `22.6 MWh` initial battery in `mobile_robot`); (2) `queue_component` in `J` has a verified `P1` downward bias in `mobile_robot` (`ChargingService.gaml:426-431`). Evaluate physical metrics alongside `J`.

## 1. Episode-Level Comparison with 95% Student-t CI (`n = 3`)

| Mode | Objective J (Mean ± SD, 95% CI) | Wait P95 min (95% CI) | Comp P95 min (95% CI) | Delivered kWh (95% CI) | Mean Wall (h) | Max RSS (GiB) |
|---|---|---|---|---|---:|---:|
| `fixed_station` | 0.18104 ± 0.00474 (95% CI [0.16927, 0.19282]) | 24.13 ± 5.42 (95% CI [10.67, 37.58]) | 133.16 ± 2.24 (95% CI [127.59, 138.72]) | 63946.7 ± 1399.4 (95% CI [60470.4, 67423.0]) | 5.88 | 4.74 |
| `mobile_robot` | 0.15590 ± 0.01400 (95% CI [0.12112, 0.19069]) | 53.50 ± 14.75 (95% CI [16.86, 90.14]) | 139.00 ± 11.07 (95% CI [111.49, 166.51]) | 63930.2 ± 1225.6 (95% CI [60885.6, 66974.9]) | 6.57 | 4.68 |

## 2. Paired Seed-by-Seed Deltas (`mobile_robot - fixed_station`)

| Seed | Exogenous Parity | Δ Objective J | Δ Wait P95 (min) | Δ Comp P95 (min) | Δ Delivered kWh | Δ Comm (GB) |
|---:|---|---:|---:|---:|---:|---:|
| `800001` | **PASS** | -0.037144 | +17.74 | -3.25 | +166.8 | +17.71 |
| `800002` | **PASS** | -0.018041 | +36.17 | +14.50 | -25.0 | +18.66 |
| `800003` | **PASS** | -0.020234 | +34.19 | +6.28 | -191.2 | +19.97 |

## 3. Generated Charts

- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/charts/01_wait_and_completion_percentiles.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/charts/02_station_utilization_and_queue.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/charts/03_daily_contexts_and_energy.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/charts/04_seed_variability_and_fitness.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/charts/05_runtime_memory_and_disk.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/charts/06_mobile_robot_energy_ledger.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/charts/07_hourly_arrival_and_congestion.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/charts/08_robot_and_dock_utilization.png`
