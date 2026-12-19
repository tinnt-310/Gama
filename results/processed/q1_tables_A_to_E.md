# Publication-Ready Benchmark Tables (Tables A–E)

> Generated directly from raw GAMA 1.9.3 simulation outputs on `2026-12-19 09:41 +0700`. Reference Fidelity (`coupled_physics=True, dt=1s`) and Screening Fidelity (`fast_uncoupled_60s`) are strictly separated.

## Table A — Operational Performance (Fixed Station, Screening Fidelity `fast_uncoupled_60s`, Validation Seeds `950001..950003`)

| Method | Fidelity Class | Seeds | Mean Wait (min) | P95 Wait (min) | Travel (min) | Completion (min) | EV Dist (km) | Delivered (kWh) | Success (%) | $J$ (Mean ± SD) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ranr_aw` | Proposed Method | 3 | 0.126 | 0.00 | 13.34 | 52.56 | 5.55 | 9418.9 | 100.00 | `0.08813 ± 0.00198` |
| `evquarium` | Adapted Static Equilibrium Baseline | 3 | 0.260 | 0.00 | 13.91 | 53.14 | 5.98 | 9408.4 | 100.00 | `0.09170 ± 0.01196` |
| `semi_bandit` | Original Implementation | 3 | 0.362 | 0.00 | 13.80 | 53.78 | 5.75 | 9402.8 | 100.00 | `0.09649 ± 0.00389` |
| `mgm` | Original Implementation | 3 | 0.477 | 0.00 | 13.76 | 53.73 | 5.73 | 9417.9 | 100.00 | `0.09996 ± 0.00644` |
| `cohda` | Original Implementation | 3 | 0.801 | 0.77 | 13.99 | 54.11 | 5.78 | 9436.0 | 100.00 | `0.10340 ± 0.01601` |
| `decharge` | Original Implementation | 3 | 0.408 | 0.00 | 13.83 | 53.52 | 5.74 | 9412.2 | 100.00 | `0.10493 ± 0.01161` |
| `master` | Adapted Implementation | 3 | 0.770 | 1.67 | 14.63 | 55.68 | 6.47 | 9453.2 | 100.00 | `0.10969 ± 0.00786` |
| `nearest` | Native Baseline | 3 | 10.855 | 80.00 | 12.89 | 65.75 | 5.31 | 9371.3 | 100.00 | `0.23808 ± 0.04397` |

## Table B — System Performance (Fixed Station, Screening Fidelity `fast_uncoupled_60s`)

| Method | Seeds | Queue Pressure | Load Imbalance (CV) | Peak Queue (EVs) | Congestion Dur. (min) | Station Util. | Robot Util. | Dock Util. | Robot ΔE (kWh) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ranr_aw` | 3 | 0.0757 | 0.6664 | 2.7 | 57.3 | 0.1495 | N/A | N/A | N/A |
| `evquarium` | 3 | 0.0895 | 0.5458 | 4.0 | 57.0 | 0.1496 | N/A | N/A | N/A |
| `semi_bandit` | 3 | 0.1089 | 0.6592 | 2.3 | 128.0 | 0.1522 | N/A | N/A | N/A |
| `mgm` | 3 | 0.1267 | 0.6718 | 4.0 | 148.3 | 0.1506 | N/A | N/A | N/A |
| `cohda` | 3 | 0.1380 | 0.5808 | 5.3 | 139.3 | 0.1505 | N/A | N/A | N/A |
| `decharge` | 3 | 0.1530 | 0.5827 | 5.3 | 91.3 | 0.1507 | N/A | N/A | N/A |
| `master` | 3 | 0.1549 | 0.5706 | 6.7 | 150.7 | 0.1550 | N/A | N/A | N/A |
| `nearest` | 3 | 0.4005 | 0.8874 | 32.7 | 554.7 | 0.1649 | N/A | N/A | N/A |

## Table C — Computational & Communication Performance (Fixed Station, Screening Fidelity `fast_uncoupled_60s`)

| Method | Mean Latency (ms) | P95 Latency (ms) | Peak RAM (MiB) | Wall Time (s) | Messages | Comm Volume (MB) | Info Age (min) | Training Cost |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `ranr_aw` | 66.803 | 109.98 | 2546.7 | 792.0 | 32482 | 46.88 | 1.16 | Offline CMA-ES (Separate 20p) |
| `evquarium` | 0.649 | 6.33 | 2548.8 | 778.8 | 35000 | 353.46 | 1.15 | None (Zero-shot) |
| `semi_bandit` | 0.046 | 5.67 | 2536.6 | 778.2 | 34853 | 349.76 | 1.15 | None (Zero-shot) |
| `mgm` | 0.274 | 6.00 | 2514.4 | 758.6 | 34857 | 350.44 | 1.15 | None (Zero-shot) |
| `cohda` | 0.867 | 7.00 | 2534.9 | 796.0 | 34830 | 350.02 | 1.15 | None (Zero-shot) |
| `decharge` | 204.445 | 239.93 | 2511.2 | 908.1 | 34900 | 350.29 | 1.15 | None (Zero-shot) |
| `master` | 0.992 | 7.33 | 2546.9 | 765.3 | 34990 | 355.81 | 1.15 | Offline PyTorch (1.95s, 9,288 trans.) |
| `nearest` | 0.000 | 0.00 | 2540.7 | 733.1 | N/A | N/A | N/A | None (Zero-shot) |

## Table A — Operational Performance (Mobile Robot, Screening Fidelity `fast_uncoupled_60s`, Validation Seeds `950001..950003`)

| Method | Fidelity Class | Seeds | Mean Wait (min) | P95 Wait (min) | Travel (min) | Completion (min) | EV Dist (km) | Delivered (kWh) | Success (%) | $J$ (Mean ± SD) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ranr_aw` | Proposed Method | 3 | 0.800 | 1.37 | 13.39 | 52.74 | 5.70 | 9411.8 | 100.00 | `0.09723 ± 0.00213` |
| `master` | Adapted Implementation | 3 | 1.720 | 7.14 | 15.26 | 55.78 | 7.05 | 9490.7 | 100.00 | `0.11401 ± 0.01088` |
| `decharge` | Original Implementation | 3 | 2.545 | 14.47 | 13.74 | 54.98 | 5.64 | 9400.4 | 100.00 | `0.13302 ± 0.00910` |
| `mgm` | Original Implementation | 3 | 2.897 | 20.08 | 13.87 | 55.48 | 5.72 | 9420.5 | 100.00 | `0.13471 ± 0.02015` |
| `semi_bandit` | Original Implementation | 3 | 2.826 | 14.19 | 13.59 | 55.04 | 5.61 | 9404.5 | 100.00 | `0.13753 ± 0.01185` |
| `cohda` | Original Implementation | 3 | 3.541 | 20.47 | 14.23 | 56.49 | 5.80 | 9426.7 | 100.00 | `0.14607 ± 0.01898` |
| `nearest` | Native Baseline | 3 | 19.611 | 113.42 | 12.79 | 70.87 | 5.28 | 9381.8 | 100.00 | `0.26280 ± 0.02590` |
| `evquarium` | Adapted Static Equilibrium | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | **N/A (Incompatible: M/D/c)** |

## Table B — System Performance (Mobile Robot, Screening Fidelity `fast_uncoupled_60s`)

| Method | Seeds | Queue Pressure | Load Imbalance (CV) | Peak Queue (EVs) | Congestion Dur. (min) | Station Util. | Robot Util. | Dock Util. | Robot ΔE (kWh) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `ranr_aw` | 3 | 0.1142 | 0.4934 | 3.3 | 449.7 | 0.1595 | 0.1370 | 0.0329 | -5924.9 |
| `master` | 3 | 0.1529 | 0.4790 | 5.0 | 534.3 | 0.1601 | 0.1364 | 0.0306 | -6674.0 |
| `decharge` | 3 | 0.2230 | 0.5672 | 6.3 | 568.3 | 0.1589 | 0.1369 | 0.0332 | -5826.8 |
| `mgm` | 3 | 0.2047 | 0.5692 | 7.0 | 618.3 | 0.1593 | 0.1368 | 0.0329 | -5924.4 |
| `semi_bandit` | 3 | 0.2463 | 0.5876 | 6.3 | 579.7 | 0.1582 | 0.1382 | 0.0348 | -5454.8 |
| `cohda` | 3 | 0.2528 | 0.5756 | 7.0 | 607.3 | 0.1585 | 0.1379 | 0.0342 | -5610.9 |
| `nearest` | 3 | 0.3493 | 0.7339 | 28.3 | 804.0 | 0.1564 | 0.1403 | 0.0372 | -4839.2 |

## Table C — Computational & Communication Performance (Mobile Robot, Screening Fidelity `fast_uncoupled_60s`)

| Method | Mean Latency (ms) | P95 Latency (ms) | Peak RAM (MiB) | Wall Time (s) | Messages | Comm Volume (MB) | Info Age (min) | Training Cost |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `ranr_aw` | 142.101 | 202.57 | 2597.3 | 871.9 | 33658 | 233.08 | 1.15 | Offline CMA-ES (Separate 20p) |
| `master` | 1.077 | 10.33 | 2531.7 | 762.4 | 35710 | 554.84 | 1.15 | Offline PyTorch (1.33s, 9,288 trans.) |
| `decharge` | 210.947 | 247.33 | 2536.1 | 953.2 | 35977 | 549.70 | 1.15 | None (Zero-shot) |
| `mgm` | 0.282 | 6.00 | 2493.9 | 800.8 | 36137 | 552.30 | 1.15 | None (Zero-shot) |
| `semi_bandit` | 0.048 | 5.33 | 2549.7 | 777.0 | 36073 | 551.24 | 1.15 | None (Zero-shot) |
| `cohda` | 0.849 | 6.00 | 2585.3 | 796.6 | 36110 | 552.57 | 1.15 | None (Zero-shot) |
| `nearest` | 0.000 | 0.00 | 2515.1 | 736.5 | N/A | N/A | N/A | None (Zero-shot) |

## Table A-Ref24h — TRUE Reference Fidelity Head-to-Head (Fixed Station, `coupled_physics=True, dt=1s`, Seed `950001`, `normal`)

| Method | Fidelity Class | Mean Wait (min) | P95 Wait (min) | Travel (min) | Completion (min) | EV Dist (km) | Peak Q | Queue Pressure | Robot Dist (km) | Latency (ms) | $J$ ↓ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `cohda` | Original Implementation | 0.035 | 0.00 | 13.01 | 49.96 | 5.82 | 2 | 0.0537 | N/A | 0.78 | `0.08013` |
| `evquarium` | Adapted Static Equilibrium Baseline | 0.043 | 0.00 | 12.99 | 49.83 | 6.06 | 2 | 0.0572 | N/A | 0.65 | `0.08066` |
| `w0_mean_learned` | Reference-Fidelity V12.1 | 0.013 | 0.00 | 12.80 | 49.54 | 6.11 | 1 | 0.0700 | N/A | 71.00 | `0.08280` |
| `master` | Adapted Implementation | 0.331 | 0.00 | 13.67 | 51.69 | 6.55 | 3 | 0.0595 | N/A | 0.82 | `0.08369` |
| `ranr_separate_20p` | Reference-Fidelity V12.1 | 0.088 | 0.00 | 12.42 | 49.09 | 5.58 | 2 | 0.0810 | N/A | 68.01 | `0.08437` |
| `online_comp_beta` | Reference-Fidelity V12.1 | 0.084 | 0.00 | 12.48 | 49.24 | 5.59 | 2 | 0.0806 | N/A | 69.92 | `0.08450` |
| `w0_uniform` | Reference-Fidelity V12.1 | 0.084 | 0.00 | 12.36 | 49.54 | 5.66 | 2 | 0.0815 | N/A | 68.42 | `0.08511` |
| `online_comp_ema` | Reference-Fidelity V12.1 | 0.108 | 0.00 | 12.46 | 49.34 | 5.59 | 2 | 0.0849 | N/A | 66.44 | `0.08550` |
| `mgm` | Original Implementation | 0.422 | 0.00 | 13.00 | 50.56 | 5.87 | 7 | 0.0941 | N/A | 0.30 | `0.08904` |
| `intention_aware` | Reference-Fidelity V12.1 | 0.196 | 0.49 | 12.32 | 49.47 | 5.50 | 2 | 0.1015 | N/A | 43.73 | `0.08941` |
| `mect` | Reference-Fidelity V12.1 | 0.641 | 4.44 | 12.48 | 49.44 | 5.67 | 4 | 0.0926 | N/A | 75.69 | `0.09088` |
| `semi_bandit` | Original Implementation | 0.321 | 0.00 | 13.00 | 50.47 | 5.81 | 4 | 0.1173 | N/A | 0.05 | `0.09356` |
| `decharge` | Original Implementation | 0.364 | 0.00 | 12.97 | 50.72 | 5.82 | 6 | 0.1323 | N/A | 206.90 | `0.09691` |
| `queue_aware` | Reference-Fidelity V12.1 | 0.432 | 2.06 | 12.63 | 50.04 | 5.70 | 4 | 0.1532 | N/A | 37.18 | `0.10185` |
| `random_feasible` | Reference-Fidelity V12.1 | 3.658 | 24.93 | 19.10 | 63.19 | 9.10 | 8 | 0.2980 | N/A | 0.00 | `0.16813` |
| `nearest_v12_1` | Reference-Fidelity V12.1 | 10.389 | 74.81 | 11.93 | 62.30 | 5.31 | 30 | 0.4446 | N/A | 0.00 | `0.23780` |

## Table A-Ref24h — TRUE Reference Fidelity Head-to-Head (Mobile Robot, `coupled_physics=True, dt=1s`, Seed `950001`, `normal`)

| Method | Fidelity Class | Mean Wait (min) | P95 Wait (min) | Travel (min) | Completion (min) | EV Dist (km) | Peak Q | Queue Pressure | Robot Dist (km) | Latency (ms) | $J$ ↓ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `w0_uniform` | Reference-Fidelity V12.1 | 0.696 | 1.20 | 12.29 | 49.32 | 5.65 | 2 | 0.1054 | 6.71 | 168.00 | `0.09057` |
| `ranr_separate_20p` | Reference-Fidelity V12.1 | 0.679 | 1.18 | 12.28 | 49.25 | 5.68 | 2 | 0.1067 | 6.58 | 152.40 | `0.09072` |
| `online_comp_beta` | Reference-Fidelity V12.1 | 0.671 | 1.20 | 12.32 | 49.31 | 5.70 | 2 | 0.1067 | 6.47 | 151.88 | `0.09082` |
| `w0_mean_learned` | Reference-Fidelity V12.1 | 0.666 | 1.01 | 13.07 | 50.11 | 6.46 | 3 | 0.1048 | 6.28 | 164.16 | `0.09139` |
| `mect` | Reference-Fidelity V12.1 | 1.238 | 4.25 | 12.28 | 49.90 | 5.56 | 2 | 0.1253 | 6.97 | 165.49 | `0.09792` |
| `master` | Adapted Implementation | 1.586 | 6.22 | 13.97 | 52.09 | 7.00 | 4 | 0.1584 | 6.39 | 0.88 | `0.10921` |
| `cohda` | Original Implementation | 1.690 | 3.49 | 13.03 | 51.26 | 5.74 | 4 | 0.1860 | 6.49 | 0.82 | `0.11130` |
| `online_comp_ema` | Reference-Fidelity V12.1 | 2.963 | 1.80 | 12.43 | 51.77 | 5.73 | 11 | 0.2442 | 6.94 | 156.43 | `0.12224` |
| `mgm` | Original Implementation | 2.791 | 6.66 | 12.93 | 52.31 | 5.75 | 6 | 0.2246 | 6.39 | 0.27 | `0.12312` |
| `decharge` | Original Implementation | 1.844 | 2.44 | 12.78 | 51.13 | 5.65 | 4 | 0.2526 | 6.54 | 206.75 | `0.12357` |
| `intention_aware` | Reference-Fidelity V12.1 | 1.650 | 4.06 | 12.22 | 50.24 | 5.45 | 4 | 0.2578 | 7.05 | 126.01 | `0.12473` |
| `queue_aware` | Reference-Fidelity V12.1 | 3.072 | 16.22 | 12.20 | 51.63 | 5.41 | 14 | 0.2103 | 7.02 | 161.21 | `0.12729` |
| `semi_bandit` | Original Implementation | 2.421 | 10.33 | 12.83 | 51.79 | 5.68 | 6 | 0.2484 | 6.86 | 0.04 | `0.13022` |
| `nearest_v12_1` | Reference-Fidelity V12.1 | 15.860 | 88.19 | 12.00 | 64.14 | 5.34 | 25 | 0.3373 | 8.59 | 0.00 | `0.23004` |
| `random_feasible` | Reference-Fidelity V12.1 | 23.652 | 137.74 | 18.96 | 79.98 | 9.04 | 18 | 0.3923 | 8.20 | 0.00 | `0.30434` |
| `evquarium` | Adapted Static Equilibrium Baseline | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | **N/A (Incompatible)** |

## Table A-Ref — 72-Hour Continuous Reference Fidelity (`coupled_physics=True, dt=1s`, 360w + 4320m + 360d = 5040 min, Seed `950001`)

| Infrastructure | Method | Mean Wait (min) | P95 Wait (min) | P99 Wait (min) | Travel (min) | EV Dist (km) | Delivered (kWh) | Robot Dist (km) | Robot ΔE (kWh) | Sys Energy Eff. | Peak Q | Not-On-Time | $J$ ↓ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fixed_station | `ranr_aw` | 0.210 | 0.00 | 6.18 | 11.48 | 5.65 | 53954.5 | N/A | N/A | 0.9000 | 4 | 0 | `0.08867` |
| fixed_station | `nearest` | 21.152 | 136.00 | 210.23 | 10.97 | 5.38 | 53657.8 | N/A | N/A | 0.9000 | 30 | 3 | `0.31708` |
| mobile_robot | `ranr_aw` | 1.143 | 2.43 | 14.23 | 11.74 | 5.82 | 54051.2 | 24.24 | -7367.5 | 0.7705 | 7 | 0 | `0.11353` |
| mobile_robot | `nearest` | 41.533 | 215.94 | 314.99 | 10.95 | 5.38 | 53546.2 | 35.64 | -5927.5 | 0.7688 | 41 | 30 | `0.41194` |

## Table D — Robustness Across Stress Scenarios (Screening Phase-11 `V12_R2_Final` + Reference-Fidelity V12.1 `normal` vs `combined`)

### D1. Reference Fidelity (`coupled_physics=True, dt=1s`, V12.1 + External SOTA, Normal `s950001` vs Combined Stress `s950002`)
| Infrastructure | Method | Normal $J$ (`s950001`) | Normal Wait (min) | Combined $J$ (`s950002`) | Combined Wait (min) | Combined P95 (min) |
|---|---|---:|---:|---:|---:|---:|
| fixed_station | `cohda` | 0.08013 | 0.04 | 0.11741 | 1.07 | 8.76 |
| fixed_station | `master` | 0.08369 | 0.33 | 0.11876 | 1.07 | 9.70 |
| fixed_station | `w0_mean_learned` | 0.08280 | 0.01 | 0.12170 | 1.00 | 6.18 |
| fixed_station | `queue_aware` | 0.10185 | 0.43 | 0.12218 | 1.66 | 12.63 |
| fixed_station | `w0_uniform` | 0.08511 | 0.08 | 0.12265 | 1.71 | 13.34 |
| fixed_station | `mect` | 0.09088 | 0.64 | 0.12305 | 1.54 | 11.42 |
| fixed_station | `online_comp_beta` | 0.08450 | 0.08 | 0.12426 | 1.55 | 10.95 |
| fixed_station | `intention_aware` | 0.08941 | 0.20 | 0.12982 | 1.64 | 14.21 |
| fixed_station | `semi_bandit` | 0.09356 | 0.32 | 0.13120 | 1.48 | 11.27 |
| fixed_station | `mgm` | 0.08904 | 0.42 | 0.13391 | 1.46 | 11.78 |
| fixed_station | `evquarium` | 0.08066 | 0.04 | 0.13482 | 1.39 | 10.57 |
| fixed_station | `ranr_separate_20p` | 0.08437 | 0.09 | 0.13648 | 2.15 | 16.08 |
| fixed_station | `nearest_v12_1` | 0.23780 | 10.39 | 0.13722 | 2.03 | 14.50 |
| fixed_station | `random_feasible` | 0.16813 | 3.66 | 0.13916 | 1.58 | 12.63 |
| fixed_station | `decharge` | 0.09691 | 0.36 | 0.14508 | 2.11 | 15.40 |
| fixed_station | `online_comp_ema` | 0.08550 | 0.11 | 0.20567 | 6.16 | 47.18 |
| mobile_robot | `w0_mean_learned` | 0.09139 | 0.67 | 0.17922 | 6.68 | 50.10 |
| mobile_robot | `master` | 0.10921 | 1.59 | 0.18985 | 7.95 | 57.42 |
| mobile_robot | `online_comp_beta` | 0.09082 | 0.67 | 0.19305 | 8.15 | 62.57 |
| mobile_robot | `semi_bandit` | 0.13022 | 2.42 | 0.19570 | 8.20 | 65.23 |
| mobile_robot | `mect` | 0.09792 | 1.24 | 0.19843 | 7.45 | 63.12 |
| mobile_robot | `ranr_separate_20p` | 0.09072 | 0.68 | 0.19859 | 9.03 | 63.53 |
| mobile_robot | `nearest_v12_1` | 0.23004 | 15.86 | 0.19860 | 10.46 | 65.22 |
| mobile_robot | `intention_aware` | 0.12473 | 1.65 | 0.20201 | 9.43 | 72.08 |
| mobile_robot | `queue_aware` | 0.12729 | 3.07 | 0.20327 | 8.52 | 71.57 |
| mobile_robot | `random_feasible` | 0.30434 | 23.65 | 0.20461 | 10.76 | 61.94 |
| mobile_robot | `w0_uniform` | 0.09057 | 0.70 | 0.20513 | 8.88 | 71.33 |
| mobile_robot | `cohda` | 0.11130 | 1.69 | 0.21230 | 9.97 | 75.70 |
| mobile_robot | `decharge` | 0.12357 | 1.84 | 0.21598 | 10.66 | 82.85 |
| mobile_robot | `mgm` | 0.12312 | 2.79 | 0.23070 | 11.09 | 94.23 |
| mobile_robot | `online_comp_ema` | 0.12224 | 2.96 | 0.24230 | 13.21 | 102.22 |

## Table E — Ablation Study

### E1. Reference-Fidelity P2P Ablation (`ablation_nop2p_vs_p2p_20261215`, `coupled_physics=True, dt=1s`)
| Infrastructure | Variant | Paired $n$ | Mean $J$ ± SD | Mean Wait (min) | P95 Wait (min) | Pred. MAE (min) | Peak Q | Stranded | Improvement in $J$ vs No-P2P | Exact Wilcoxon $p$ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fixed_station | `ranr_delta_ttl_p2p` | 9 | `0.08725 ± 0.00705` | 0.203 | 0.14 | 0.252 | 2.7 | 0 | **-55.14%** (`-0.10725`) | `0.00391` |
| fixed_station | `no_p2p` | 9 | `0.19450 ± 0.01954` | 8.297 | 59.48 | 4.007 | 22.8 | 0 | — | — |
| mobile_robot | `ranr_delta_ttl_p2p` | 6 | `0.09025 ± 0.00268` | 0.782 | 1.38 | 0.333 | 3.2 | 0 | **-47.33%** (`-0.08111`) | `0.03125` |
| mobile_robot | `no_p2p` | 6 | `0.17136 ± 0.01196` | 9.941 | 53.34 | 13.668 | 17.2 | 0 | — | — |

