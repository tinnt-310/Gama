# KIỂM ĐỊNH THIẾT KẾ THÍ NGHIỆM KHOA HỌC (`fixed_station` vs `mobile_robot`)

- **Phiên bản**: GAMA/RANR V10 (`2026-12-07T15:25:00+07:00`)
- **Nguồn đóng băng canonical được kiểm định (chỉ đọc)**: `a6b0d9ef71b969bc355b6586397c6ad5bf72194d` (`source_provenance_sha256: 81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`)
- **Bằng chứng thực nghiệm 7 ngày đã niêm phong tại thời điểm viết**: 3/6 episode (`run_01_fixed_station_seed800001`, `run_02_mobile_robot_seed800001`, `run_03_fixed_station_seed800002`), trong đó cặp ghép **Seed `800001`** đã vượt qua kiểm định tương đương 6/6 ngoại sinh (`PAIRED_EXOGENOUS_PARITY_seed800001.json: PASS`).

---

## 1. Tính đối xứng ngoại sinh (Common Random Numbers & Paired Seeds) — `VERIFIED`

| Thành phần ngoại sinh | Cơ chế đảm bảo đối xứng | Bằng chứng thực nghiệm Seed `800001` (7 ngày) |
|---|---|---|
| **Hạt giống & luồng ngẫu nhiên (CRN)** | `mobility_master_seed <- float(seed); rng <- "mersenne"` (`main.gaml:89`), hash Park-Miller theo miền `keyed_uniform(master, domain, entity, draw)` (`Mobility.gaml:53-68`, `RanrKernel.java:584-620`) | `VERIFIED` |
| **Đội xe ban đầu (`initial_fleet.json`)** | `3,000` xe xăng, `1,000` EV cá nhân, `700` taxi điện sinh trước khi rẽ nhánh `charging_system_mode` (`main.gaml:147-151`, `Runtime.gaml:337`) | Trùng khớp bit-for-bit SHA256 `65177e68...` |
| **Đặc tính đội xe VinFast (`vehicle_traits.json`)** | 6 cấu hình VinFast (`vinfast_fleet.json`), SOC ban đầu `U[40,100]`, ngưỡng sạc & SOC mục tiêu bất biến theo chế độ | Trùng khớp bit-for-bit SHA256 `dbb5bc52...` |
| **Kế hoạch hoạt động (`activity_plan.json`) & giao thông giờ cao điểm (`traffic_plan.json`)** | Sinh hoàn toàn từ seed + đồ thị đường (`Fleet.gaml:151-258`) | Trùng khớp bit-for-bit SHA256 `2f2db9aa...` & `393338d8...` |
| **Đồ thị đường bộ & cổng trạm (`road_graph.json`)** | `motorcar-road-profile-v2-way-state`: `22,929` nút, `52,922` cung có hướng, `331` cấm rẽ nút, `30` quy tắc via-way, `11` cổng trạm | Trùng khớp bit-for-bit SHA256 `c94a9e48...` |
| **Phơi nhiễm dự kiến (`planned_exposure.json`)** | `planned_ev_days = 12,420.21003415` EV-ngày (tính từ lịch ngoại sinh chồng lấn Measurement, bao gồm xe bị chặn đầu vào) | Trùng khớp bit-for-bit SHA256 `6f63eef9...` |

**Phơi nhiễm dự kiến vs thực tế (Planned vs Realized Exposure)**:
- Mẫu số chuẩn hóa các chỉ số ưu tiên 1–4 sử dụng `planned_ev_days` ngoại sinh bất biến, **ngăn chặn gian lận tối ưu hóa** bằng cách kìm hãm nhu cầu sạc hoặc chặn xe giờ cao điểm.
- Tuy nhiên, số lượt sạc thực tế (`intent_count`) vẫn có thể dao động nội sinh nhẹ giữa 2 chế độ (Seed `800001`: `3,996` intent ở `fixed_station` vs `4,005` intent ở `mobile_robot`, chênh `+0.23%`) do quỹ đạo tiêu thụ/đợi sạc khác nhau sau lần sạc đầu tiên — đây là hành vi vật lý đúng của hệ thống khép kín.

---

## 2. Phân biệt rõ: Thí nghiệm hạ tầng hiện hữu vs Thí nghiệm cân bằng ngân sách

**Kết luận khoa học bắt buộc nêu rõ trong mọi báo cáo**: Bộ Collect canonical hiện tại là **thí nghiệm so sánh hạ tầng triển khai thực tế (Deployed-Architecture Comparison)**, **KHÔNG PHẢI** thí nghiệm cân bằng ngân sách tài nguyên (Equal-Resource-Budget Comparison).

| Trạm | Cổng cố định | Tổng công suất cố định (kW) | Số robot | Công suất EV robot (kW, `66.67`/robot) | Số dock (`120 kW`) | Giới hạn lưới robot (kW) | Pin khởi đầu robot (kWh, `200`/robot) | Chỗ đỗ robot |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `cs_1` | 3 | 150.0 | 3 | 200.01 | 3 | 360.0 | 600 | 40 |
| `cs_2` | 6 | 262.0 | 3 | 200.01 | 3 | 360.0 | 600 | 40 |
| `cs_3` | 8 | 322.0 | 8 | 533.36 | 6 | 720.0 | 1,600 | 118 |
| `cs_4` | 8 | 322.0 | 8 | 533.36 | 6 | 720.0 | 1,600 | 118 |
| `cs_5` | 21 | 1,064.0 | 18 | 1,200.06 | 15 | 1,800.0 | 3,600 | 354 |
| `cs_6` | 4 | 101.0 | 3 | 200.01 | 3 | 360.0 | 600 | 40 |
| `cs_7` | 4 | 600.0 | 8 | 533.36 | 6 | 720.0 | 1,600 | 118 |
| `cs_8` | 29 | 1,614.0 | 18 | 1,200.06 | 15 | 1,800.0 | 3,600 | 354 |
| `cs_9` | 12 | 720.0 | 8 | 533.36 | 6 | 720.0 | 1,600 | 118 |
| `cs_10` | 14 | 840.0 | 18 | 1,200.06 | 15 | 1,800.0 | 3,600 | 354 |
| `cs_11` | 16 | 1,200.0 | 18 | 1,200.06 | 15 | 1,800.0 | 3,600 | 354 |
| **TỔNG** | **125** | **7,195.0** | **113** | **7,533.71** | **93** | **11,160.0** | **22,600** | **2,008** |

**Các bất đối xứng tài nguyên cốt lõi**:
1. **Công suất lưới**: `mobile_robot` có **+55.1%** công suất lưới (`11,160 kW` vs `7,195 kW`), cục bộ tới **3.56×** tại `cs_6` (`360` vs `101 kW`).
2. **Quỹ pin tích sẵn ban đầu**: `mobile_robot` bắt đầu với `initial_soc = 1.0` = **`22,600 kWh`** (`20,340 kWh` khả dụng trên mức dự trữ `10%`), đóng vai trò bộ đệm năng lượng ban đầu mà `fixed_station` không có (`0 kWh`).
3. **Số đầu sạc vs chất lượng công suất**: `mobile_robot` ít hơn `-9.6%` đầu sạc đồng thời (`113` vs `125`), nhưng tổng công suất giao EV cao hơn `+4.7%` (`7,533.7` vs `7,195 kW`) và loại bỏ toàn bộ `25` cổng chậm `11/30 kW`.
4. **Hiệu suất & chu kỳ làm việc**: `fixed_station` đạt hiệu suất `0.90` (lưới→EV); `mobile_robot` chịu chuyển đổi kép `0.90 × 0.90 = 0.81`, năng lượng di chuyển `0.0001 kWh/m`, thời gian di chuyển (`0.5 m/s`) + cắm (`30 s`, tính vào wait) + rút (`30 s`, tính vào charging) và thời gian nạp lại tại dock (`100 phút` cho `10%→100%` ở `120 kW`). Robot hoạt động **cục bộ trong từng trạm** (không điều chuyển liên trạm).

---

## 3. Công bằng của hàm mục tiêu, Warm-up, Drain & Right-Censoring

### Phát hiện thực nghiệm quan trọng trên Seed `800001` (`P1_ROBOT_QUEUE_PRESSURE_ASYMMETRY`)
Đối chiếu dữ liệu 7 ngày đã niêm phong trên Seed `800001`:
- `fixed_station`: `mean_wait = 2.55 min`, `p95_wait = 19.63 min`, `mean_comp = 52.92 min`, `time_component = 0.0735`, `tail_component = 0.0164`, **`queue_component = 0.0881`** → **`J = 0.177946`**.
- `mobile_robot`: `mean_wait = 5.81 min`, `p95_wait = 37.37 min` (gấp **1.90×**), `mean_comp = 53.37 min`, `time_component = 0.0741`, `tail_component = 0.0311`, **`queue_component = 0.0355`** (thấp hơn **2.48×**) → **`J = 0.140802`**.

**Nguyên nhân gốc đã xác minh trong source (`ChargingService.gaml:426-431` vs `432-444`)**:
- `fixed_station` tính `ranr_measure_pressure` bằng DES FIFO đóng băng (tính đến giới hạn `max_kw` của xe, giới hạn lưới và sự cố).
- `mobile_robot` bỏ qua `ranr_kernel_robot("shadow")` và chia năng lượng tồn đọng cho công suất danh định `N_robot * 60.0 kW`, không trừ trần `max_kw` xe (`VF 3 = 24 kW`), thời gian di chuyển/cắm-rút và robot đang cạn pin/nạp dock.
- **Tác động đối với Collect hiện tại**: **KHÔNG làm sai lệch dữ liệu Collect `Shortest Path`** (bởi `Shortest Path` không đọc `queue_component` và động lực vật lý/thời gian chờ/bảo toàn năng lượng là hoàn toàn chính xác — sai số cân bằng năng lượng đội robot trên `run_02` chỉ là `-9.0e-8 kWh` trên `73,836.5 kWh` điện lưới!). Tuy nhiên, khi so sánh hai chế độ trong báo cáo và trước khi train RANR-AW chính thức trên successor, **bắt buộc báo cáo riêng từng thành phần (`mean_wait`, `p95_wait`, `mean_comp`, `unmet_kwh`) chứ không kết luận ưu thế chỉ dựa trên tổng hợp `J`**.

### Phân tích Warm-up, Drain & Right-Censoring
- **Warm-up (`360 min`) & Drain (`360 min == deadline`)**: Bảo đảm chỉ số đúng hạn `on_time` **không bị kiểm duyệt phải** cho toàn bộ cohort Measurement (`[360, 10440)`).
- **Right-censoring thực tế (3 episode 7 ngày đã niêm phong)**:
  - `run_01` (`fixed`, `800001`): `3,996` measured intents → `3,959` completed (`99.07%`), **`37` right-censored (`0.93%`)**, `0` failed, `0` stranded.
  - `run_02` (`robot`, `800001`): `4,005` measured intents → `3,973` completed (`99.20%`), **`32` right-censored (`0.80%`)**, `0` failed, `0` stranded.
  - `run_03` (`fixed`, `800002`): `4,223` measured intents → `4,181` completed (`99.01%`), **`42` right-censored (`0.99%`)**, `0` failed, `0` stranded.
- Tỷ lệ right-censored dưới `1.0%` và mọi phân vị thời gian hoàn tất đều tách bạch hoàn toàn nhóm `completed` khỏi nhóm `right_censored` (`completion_time_min = null`, cấm nội suy giả).
- **Cảnh báo P1 Drain-Window Energy-Hold (`Fleet.gaml:356-363,459,576`)**: Trong cửa sổ Drain (`t >= 10440`), xe không được mở intent sạc mới nhưng vẫn có thể bị `ranr_energy_hold = true` nếu SOC xuống dưới ngưỡng khi còn chuyến trễ vào Drain. Đã ghi nhận trong `ISSUE_REGISTRY.json` cho bản successor sau Collect.

---

## 4. Đề xuất Kịch bản Bổ sung Cân bằng Ngân sách (TÙY CHỌN — Tách biệt hoàn toàn khỏi Canonical)

*Không sửa `source-canonical` hay cấu hình Collect 7 ngày hiện hành. Kịch bản dưới đây chỉ dùng cho thí nghiệm đối chứng bổ sung sau khi hoàn tất 6 episode canonical.*

- **Giả thuyết (`H-EB`)**: Khi khóa công suất lưới từng trạm của `mobile_robot` đúng bằng `fixed_station` (`7,195 kW` tổng) và triệt tiêu lợi thế pin khởi đầu (`initial_soc = 0.55` hoặc warmup `1,440 min`), `mobile_robot` đánh đổi `+10%` tổn thất chuyển đổi kép và thời gian quay vòng dock lấy khả năng san tải giờ cao điểm & đầu ra đồng đều `66.67 kW`; dự đoán `mobile_robot` giảm `W_P95` ở các trạm bị nghẽn cổng chậm (`cs_2, cs_3, cs_4, cs_6`) nhưng `fixed_station` thắng ở tải bền bỉ cao (`case="high"`).
- **Arm `EB-1` (Cân bằng lưới & công suất đồng thời)**:
  - `grid_limit_kw` từng trạm = đúng công suất trạm cố định (`7,195 kW` tổng).
  - `docks = ceil(fixed_kw_s / 120)` → `66` dock tổng (`cs_1:2, cs_2:3, cs_3:3, cs_4:3, cs_5:9, cs_6:1, cs_7:5, cs_8:14, cs_9:6, cs_10:7, cs_11:10`).
  - `robots = round(fixed_kw_s / 66.67)` → `108` robot tổng (`7,200 kW` EV).
  - `initial_soc = 0.55` (hoặc warmup `24 h`) + thống nhất `queue_pressure` qua `robot("shadow")` (cần nhánh successor bỏ ghi đè scalar tại `ChargingService.gaml:102-108`).
- **Arm `EB-2` (Nhạy theo CAPEX)**: Giữ lưới `7,195 kW`, co số robot theo tỷ số chi phí $C_{\text{robot}}/C_{\text{port}} \in [0.5, 0.8]$ (`54–86` robot) và thử nghiệm dung lượng pin `100` vs `200 kWh`.
