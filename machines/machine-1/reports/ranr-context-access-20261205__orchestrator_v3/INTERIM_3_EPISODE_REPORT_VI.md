# BÁO CÁO PHÂN TÍCH TẠM THỜI 3/6 EPISODE 7 NGÀY ĐÃ NIÊM PHONG (`INTERIM_3_OF_6_SEALED`)

- **Thời điểm tạo**: `2026-12-07T15:30:23+07:00`
- **Trạng thái**: **`INTERIM_3_OF_6_SEALED`** (Runs 04–06 đang chạy / chờ; **CHƯA** phải kết quả cuối 6/6 và **CHƯA** chạy BUILD/training/held-out).
- **Nguồn canonical**: `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (`source_provenance_sha256: 81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`)
- **Nguyên tắc thống kê**: Mới có `1` cặp ghép đầy đủ (`seed = 800001`) và `2` seed `fixed_station` (`800001`, `800002`), nên **chưa tính khoảng tin cậy t-CI cho `n=3`**. Chỉ báo cáo trị số trực tiếp từng episode và chênh lệch cặp Seed `800001`.

## 1. Bảng kết quả thực nghiệm 3 episode đã `VERIFIED_SEALED`

| Run ID | Chế độ | Seed | Meas Intents (Comp/Cens/Fail) | Tỷ lệ HT (%) | Wait Mean/P50/P95/P99 (phút) | Comp P50/P95 (phút) | Deliv kWh | Unmet kWh | Grid kWh | `J` | Wall (h) | Disk (MiB) |
|---|---|---:|---|---:|---|---|---:|---:|---:|---:|---:|---:|
| `run_01_fixed_station_seed800001` | `fixed_station` | `800001` | 3996 (3959/37/0) | 99.07 | 2.55/0.00/19.63/53.24 | 42.58/130.65 | 62382.1 | 662.3 | 72393.6 | 0.17795 | 5.43 | 429.9 |
| `run_02_mobile_robot_seed800001` | `mobile_robot` | `800001` | 4005 (3973/32/0) | 99.20 | 5.81/0.50/37.37/86.24 | 43.14/127.40 | 62548.9 | 597.0 | 73836.5 | 0.14080 | 6.16 | 2215.1 |
| `run_03_fixed_station_seed800002` | `fixed_station` | `800002` | 4223 (4181/42/0) | 99.01 | 3.94/0.00/30.14/77.29 | 42.61/134.96 | 64379.2 | 662.7 | 73865.3 | 0.18650 | 5.90 | 437.6 |

## 2. So sánh ghép cặp đầu tiên — Seed `800001` (`PAIRED EXOGENOUS PARITY: 6/6 PASS`)

| Chỉ số (Seed `800001`) | `fixed_station` (`run_01`) | `mobile_robot` (`run_02`) | Chênh lệch (`robot - fixed`) |
|---|---:|---:|---:|
| Intents đo lường | 3996 | 4005 | +9 |
| Số xe cạn pin (`stranded`) | 0 | 0 | +0 |
| Thời gian chờ TB / P95 / P99 (phút) | 2.55 / 19.63 / 53.24 | 5.81 / 37.37 / 86.24 | +3.26 / +17.74 / +33.00 |
| Thời gian sạc TB / P95 (phút) | 27.26 / 48.80 | 24.28 / 39.70 | -2.98 / -9.10 |
| Thời gian hoàn tất TB / P95 (phút) | 52.92 / 130.65 | 53.37 / 127.40 | +0.45 / -3.25 |
| `time_component` / `tail_component` / `queue_component` | 0.0735 / 0.0164 / 0.0881 | 0.0741 / 0.0311 / 0.0355 | +0.0006 / +0.0148 / -0.0526 |
| Năng lượng lưới ngày 7 (kWh) | 72393.6 | 73836.5 | +1442.9 |
| Chi phí truyền thông (GB) | 46.57 | 64.29 | +17.71 |

## 3. Kiểm chứng Bảo toàn Năng lượng Đội Robot (`run_02`, 113 robot, 7 ngày)

- Tổng pin khởi đầu: `22600.00 kWh`; Điện lưới nạp dock: `73836.52 kWh`
- Tổng giao EV: `65586.03 kWh`; Tổn thất truyền EV: `7287.34 kWh`; Tổn thất nạp dock: `7383.65 kWh`; Di chuyển robot: `2.728 kWh`; Pin còn lại cuối kỳ: `16176.77 kWh`
- **Sai số bảo toàn năng lượng toàn đội**: **`-9.000e-08 kWh`** (`PASS`, chính xác tới 1 phần $10^{12}$)
- **Hiệu suất sử dụng (toàn tập 180 giờ: warmup + 7 ngày đo + drain)**: Robot active = `11.16%` (riêng đang sạc EV = `8.06%`), Dock nạp = `3.68%`.

## 4. Điểm nhấn trạm `cs_5` & `cs_6` (7 ngày đầy đủ)

- `cs_5` (đã khắc phục khả năng tiếp cận qua cổng dịch vụ OSM `196896044`): `run_01 = 4532.8 kWh` (max Q `22`), `run_02 = 4089.4 kWh` (max Q `19`), `run_03 = 4151.0 kWh` (max Q `22`).
- `cs_6`: `run_01 = 6681.4 kWh` (max Q `0`), `run_02 = 7236.1 kWh` (max Q `1`), `run_03 = 6302.2 kWh` (max Q `0`).

## 5. Biểu đồ tạm thời đã sinh (`orchestrator_v3/v10/charts_interim/`)

- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/charts_interim/01_wait_and_completion_percentiles.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/charts_interim/02_station_utilization_and_queue.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/charts_interim/03_daily_contexts_and_energy.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/charts_interim/04_seed_variability_and_fitness.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/charts_interim/05_runtime_memory_and_disk.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/charts_interim/06_mobile_robot_energy_ledger.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/charts_interim/07_hourly_arrival_and_congestion.png`
- `/home/tinnt/Vinuni/research/ranr-context-access-20261205/orchestrator_v3/v10/charts_interim/08_robot_and_dock_utilization.png`
