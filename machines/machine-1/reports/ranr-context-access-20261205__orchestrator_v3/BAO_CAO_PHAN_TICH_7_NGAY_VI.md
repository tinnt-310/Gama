# BÁO CÁO PHÂN TÍCH KHOA HỌC 7 NGÀY — GAMA/RANR-AW COLLECT (`fixed_station` vs `mobile_robot`)

- **Thời điểm tạo**: `2026-12-08T10:26:54+07:00`
- **Nguồn canonical đóng băng**: `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (`research/canonical-collect-freeze-20261206`)
- **Source Provenance SHA256**: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`
- **Phạm vi**: 6 tập dữ liệu Collect 7 ngày đã `VERIFIED_SEALED` (`2` chế độ × `3` seed độc lập `800001`, `800002`, `800003`). **Chưa thực hiện BUILD calibration chính thức, training RANR-AW chính thức hoặc đánh giá held-out.**
- **Nguyên tắc thống kê**: Đơn vị quan sát độc lập là từng episode 7 ngày (`n = 3` seed/chế độ, bậc tự do `df = 2`, `t_{0.975,2} = 4.3027`). Không coi các request tương quan trong cùng một episode là mẫu độc lập.

## 1. Bảng tổng hợp cấp Episode & Khoảng tin cậy 95% (`n = 3` seed)

| Chỉ số (Episode-level) | `fixed_station` (Mean ± SD, 95% t-CI) | `mobile_robot` (Mean ± SD, 95% t-CI) | Chênh lệch ghép cặp `robot - fixed` (95% t-CI) |
|---|---|---|---|
| Nhu cầu đo lường (intents / 7 ngày) | 4098.7 ± 115.0 (95% CI [3812.9, 4384.4]) | 4094.0 ± 112.9 (95% CI [3813.5, 4374.5]) | -4.7 ± 15.2 (95% CI [-42.4, 33.0]) |
| Tốc độ đến trung bình (intents / giờ) | 24.40 ± 0.68 (95% CI [22.70, 26.10]) | 24.37 ± 0.67 (95% CI [22.70, 26.04]) | -0.03 ± 0.09 (95% CI [-0.25, 0.20]) |
| Tỷ lệ hoàn tất đo lường (%) | 98.94 ± 0.17 (95% CI [98.52, 99.37]) | 99.06 ± 0.16 (95% CI [98.67, 99.44]) | 0.11 ± 0.04 (95% CI [0.02, 0.21]) |
| Thời gian chờ trung bình (phút, completed) | 3.12 ± 0.73 (95% CI [1.31, 4.93]) | 7.67 ± 1.72 (95% CI [3.39, 11.94]) | 4.54 ± 1.11 (95% CI [1.78, 7.31]) |
| Thời gian chờ P95 (phút, completed) | 24.13 ± 5.42 (95% CI [10.67, 37.58]) | 53.50 ± 14.75 (95% CI [16.86, 90.14]) | 29.37 ± 10.11 (95% CI [4.24, 54.49]) |
| Thời gian hoàn tất P95 (phút, completed) | 133.16 ± 2.24 (95% CI [127.59, 138.72]) | 139.00 ± 11.07 (95% CI [111.49, 166.51]) | 5.85 ± 8.88 (95% CI [-16.22, 27.91]) |
| Năng lượng giao EV (kWh, measured intents) | 63946.7 ± 1399.4 (95% CI [60470.4, 67423.0]) | 63930.2 ± 1225.6 (95% CI [60885.6, 66974.9]) | -16.5 ± 179.1 (95% CI [-461.5, 428.5]) |
| Năng lượng chưa đáp ứng (kWh) | 724.4 ± 107.2 (95% CI [458.1, 990.8]) | 670.2 ± 88.9 (95% CI [449.4, 891.0]) | -54.3 ± 31.9 (95% CI [-133.5, 24.9]) |
| Số lượt di chuyển chưa phục vụ (`mobility_unserved`) | 72515 ± 750 (95% CI [70651, 74378]) | 72517 ± 746 (95% CI [70663, 74371]) | 2 ± 21 (95% CI [-49, 53]) |
| Hàm mục tiêu vận hành `J` *(xem lưu ý queue_component)* | 0.18104 ± 0.00474 (95% CI [0.16927, 0.19282]) | 0.15590 ± 0.01400 (95% CI [0.12112, 0.19069]) | -0.02514 ± 0.01045 (95% CI [-0.05111, 0.00083]) |
| Chi phí truyền thông (GB gửi) | 58.14 ± 11.33 (95% CI [29.99, 86.29]) | 76.92 ± 12.46 (95% CI [45.97, 107.86]) | 18.78 ± 1.13 (95% CI [15.96, 21.60]) |

## 2. Đối chiếu từng cặp Seed & Tính tương đương ngoại sinh

| Seed | Parity 6 ngoại sinh | `Δ Wait P95` (phút) | `Δ Comp P95` (phút) | `Δ Delivered kWh` | `Δ J` (robot - fixed) |
|---:|---|---:|---:|---:|---:|
| `800001` | **PASS** | +17.74 | -3.25 | +166.8 | -0.037144 |
| `800002` | **PASS** | +36.17 | +14.50 | -25.0 | -0.018041 |
| `800003` | **PASS** | +34.19 | +6.28 | -191.2 | -0.020234 |

## 3. Lưu ý Khoa học & Truy xuất Dữ liệu Gốc

- **Không phải so sánh cân bằng ngân sách**: `fixed_station` (`125` cổng, `7,195 kW` lưới, `0 kWh` pin đệm) vs `mobile_robot` (`113` robot cục bộ, `93` dock, `11,160 kW` lưới [`+55.1%`], `22,600 kWh` pin khởi đầu, hiệu suất kép `0.81`).
- **Lưu ý bất đối xứng `queue_component` (`P1_ROBOT_QUEUE_PRESSURE_ASYMMETRY`)**: `ChargingService.gaml:426-431` tính `queue_pressure` của `mobile_robot` theo công suất danh định thay vì DES FIFO đóng băng như `fixed_station`, làm `queue_component` của `mobile_robot` thấp hơn về mặt công thức ngay cả khi `wait_p95` cao hơn. Cần đọc đồng thời các chỉ số vật lý (`wait_p50/p95/p99`, `completion_time`, `delivered_kwh`, `unmet_kwh`) thay vì chỉ nhìn `J` tổng hợp.
- **Lưu ý truyền thông `mobile_robot`**: `VinfastInfrastructure.java` lưu lịch sử `jobs` trong `robot_state` nên `communication_bytes` và dung lượng đĩa của `mobile_robot` tăng theo $O(T^2)$ so với `fixed_station`.
- **Truy xuất dữ liệu gốc (Provenance)**:
  - `run_01_fixed_station_seed800001`: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/runs/run_01_fixed_station_seed800001/attempt_1/native/collection/fixed_station/collection_1.796565348811E12_800001` (`manifest_sha256=eefa68a14c84a0966cedfdc901488a9b3164bf91efb4ccace0638522f6301ec9`, `sha256_manifest=15b75fa97fcc7ce10af788f9aaccaab9ae9610cce3cb35e7ce9abb943aa1838a`)
  - `run_02_mobile_robot_seed800001`: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/runs/run_02_mobile_robot_seed800001/attempt_1/native/collection/mobile_robot/collection_1.796584955477E12_800001` (`manifest_sha256=bc7614b7ec90449745270d6e4c4d3598b3fda35aa6e1c3d007a54f12728ab53f`, `sha256_manifest=68010a75a41cce3f99624bcf1b1c3e81953040afa4dcfa9297365f7121fc8bd7`)
  - `run_03_fixed_station_seed800002`: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/runs/run_03_fixed_station_seed800002/attempt_1/native/collection/fixed_station/collection_1.796607252133E12_800002` (`manifest_sha256=ff64240eaabbd880ade8df2a339790483adbf7ca88c4ebc68d3c7d616b6c96a1`, `sha256_manifest=e2f3a17447e39ca92fe27927a977ecbed859a7aeb98afa9f97897ab81781f00c`)
  - `run_04_mobile_robot_seed800002`: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/runs/run_04_mobile_robot_seed800002/attempt_1/native/collection/mobile_robot/collection_1.796628568601E12_800002` (`manifest_sha256=d287cf31ce8b410084837f680b74cf7be39888652afec09110af52f734618f8b`, `sha256_manifest=74c25c9386842158d7d6730597fd43ae72a46ccd79f0d34d332eb1988984c414`)
  - `run_05_fixed_station_seed800003`: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/runs/run_05_fixed_station_seed800003/attempt_1/native/collection/fixed_station/collection_1.796652456218E12_800003` (`manifest_sha256=64e714d1dd655b084747eb6949a7eae7c718c172f54b1f71cec7af5e4c67d9fa`, `sha256_manifest=4a2e007c821e645172ea6c26fcbd79fe0cc71efe1179bba9680fcf92fd92671a`)
  - `run_06_mobile_robot_seed800003`: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/runs/run_06_mobile_robot_seed800003/attempt_1/native/collection/mobile_robot/collection_1.796675242932E12_800003` (`manifest_sha256=860893c4e26e0d31e6e1dc7bfc74f7eea69b4d04ac679388799cff413d17e12f`, `sha256_manifest=5ce6377d371cc7fa91f6140151e000fff8e58ed05372e660e91addebe62bce40`)
