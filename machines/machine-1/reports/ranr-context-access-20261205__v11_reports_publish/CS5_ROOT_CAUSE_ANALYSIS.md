# PHÂN TÍCH NGUYÊN NHÂN GỐC TRẠM `cs_5` — BÃI XE MINH ANH (`CS5_ROOT_CAUSE_ANALYSIS.md`)

## 1. Kết luận nguyên nhân gốc

- **Trong baseline cũ (03–04/12, seed `800001`, commit `e2f31f9` / `d01f628`)**: `cs_5` có **`0` lượt sạc và `0,00 kWh`** ở cả hai chế độ **KHÔNG phải do thiếu nhu cầu**, mà do **lỗi gán cổng đường bộ (`implementation/attachment bug`)**: nút gần nhất trên graph cũ (`node 6482`) nằm trên đoạn đường một chiều không có cung dẫn vào từ 10 trạm còn lại, khiến mọi truy vấn đường đi tới `cs_5` đều thất bại nên `cs_5` bị loại ngay ở bước lọc ứng viên khả thi.
- **Tọa độ GIS gốc giữ nguyên**: `Lon 109.127609, Lat 12.257361` (21 cổng / `1.064 kW` cố định; 18 robot / 15 dock / `1.800 kW` ở chế độ robot).
- **Cách khắc phục (V7–V9 và bảo toàn ở V11)**: Đặt ranh giới cổng dịch vụ (`service portal`, phân loại `INFERRED`/`ASSUMED`, không sửa GIS gốc và không tạo đường nối nhân tạo) lên đường OSM công cộng hiện hữu gần nhất thuộc lõi có hướng `way 196896044` (cách GPS `5,42655 m`). Kiểm chứng độc lập xác nhận **121/121 cặp trạm liên thông 2 chiều** (sai số oracle tối đa `1,79 × 10⁻⁷ m`) và ở V11 xác nhận `cs_5.closest_intersection in access_intersections` (nằm trong lõi 21.688 nút không bẫy).

## 2. Bằng chứng thực nghiệm trước vs sau khắc phục (`cs_5`)

| Tập dữ liệu | Mode | Seed | Số lượt `cs_5` (`station_demand_count`) | Điện lưới Ngày 7 (`kWh`) | Ghi chú |
|---|---|---:|---:|---:|---|
| Baseline cũ 03/12 | `fixed_station` | `800001` | **0** | **0.00** | Cô lập trên graph cũ (0 lượt) |
| Baseline cũ 04/12 | `mobile_robot` | `800001` | **0** | **0.00** | Cô lập trên graph cũ (0 lượt) |
| V9 Canonical `run_01_fixed_station_seed800001` | `fixed_station` | `800001` | **232** | **4532.84** | Hoạt động bình thường (`mean_wait=0.00m`) |
| V9 Canonical `run_02_mobile_robot_seed800001` | `mobile_robot` | `800001` | **233** | **4089.44** | Hoạt động bình thường (`mean_wait=0.64m`) |
| V9 Canonical `run_03_fixed_station_seed800002` | `fixed_station` | `800002` | **209** | **4151.00** | Hoạt động bình thường (`mean_wait=0.00m`) |
| V9 Canonical `run_04_mobile_robot_seed800002` | `mobile_robot` | `800002` | **231** | **4168.96** | Hoạt động bình thường (`mean_wait=0.61m`) |
| V9 Canonical `run_05_fixed_station_seed800003` | `fixed_station` | `800003` | **245** | **4860.23** | Hoạt động bình thường (`mean_wait=0.00m`) |
| V9 Canonical `run_06_mobile_robot_seed800003` | `mobile_robot` | `800003` | **239** | **4130.63** | Hoạt động bình thường (`mean_wait=0.61m`) |

## 3. Giới hạn khoa học
- Cổng dịch vụ `way 196896044` là giả định mô phỏng minh bạch (`INFERRED`/`ASSUMED`), không thay thế khảo sát lối vào pháp lý ngoài thực địa. Kiểm định nhạy portal cho cả 11 trạm (commit `40e0b0c`) đã xác nhận phương án portal thay thế vẫn đạt 121/121 liên thông (chênh lệch khoảng cách qua `cs_5` từ `175–535 m`).
