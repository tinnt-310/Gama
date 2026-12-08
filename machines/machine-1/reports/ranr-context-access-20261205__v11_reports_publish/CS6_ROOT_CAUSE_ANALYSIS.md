# PHÂN TÍCH NGUYÊN NHÂN GỐC TRẠM `cs_6` — BÃI XE CHAMPA ISLAND (`CS6_ROOT_CAUSE_ANALYSIS.md`)

## 1. Kết luận nguyên nhân gốc

- **Hạ tầng thực tế của `cs_6`**: Trạm nhỏ nhất toàn mạng — chế độ cố định chỉ có **4 cổng (`30 + 30 + 30 + 11 = 101 kW`)**; chế độ robot có **3 robot (`200 kWh`, `66,67 kW`/robot), 3 dock (`120 kW`/dock, lưới `360 kW`)**.
- **Vì sao baseline 03–04/12 ùn tắc cực đoan (`1.552,91` phút Fixed; `1.772,38` phút Robot; toàn bộ `134` / `188` ca `unresolved` tập trung ở `cs_6`)?**
  1. **Quá tải vật lý thực sự do tổ hợp 3 yếu tố**: (a) `cs_5` bị cô lập làm tải khu vực phía Bắc/Tây đổ dồn về `cs_6`; (b) chính sách `Shortest Path` khuyến nghị trạm gần nhất theo khoảng cách mà không xét hàng đợi; (c) hành vi tài xế đặt `abandon_after_minutes = -1.0` (không bỏ hàng đợi) và `compliance = 0,8`, khiến hàng đợi FIFO tại trạm 101 kW / 3 robot tích lũy không xả kịp qua nhiều ngày (đỉnh `161–170` xe, chờ cực đại gần 2 ngày).
  2. **Không phải deadlock phần mềm**: Kiểm chứng sổ cái xác nhận cổng cố định đạt occupancy `99,88%` và 3 robot tại `cs_6` dành `66,13%` thời gian sạc EV + `29,42%` tự nạp dock + `1,75%` di chuyển (`0` deadlock, sai số bảo toàn năng lượng `< 10⁻⁷ kWh`).
  3. **Lưu ý quan trọng về V9 vs V11**: Trong V9, hàng đợi `cs_6` giảm mạnh một phần nhờ mở khóa `cs_5`, nhưng **một phần bị giảm giả tạo do lỗi P0 168 hố đen barrier làm tê liệt 38% đội EV từ Ngày 2–7**. Do đó mức tải thật của `cs_6` khi cả `cs_5` hoạt động lẫn 0 xe bị kẹt barrier sẽ được đo chính xác trong **Collect 7 ngày V11**.

## 2. Số liệu đối chiếu `cs_6` qua các phiên bản

| Tập dữ liệu | Mode | Seed | Lượt `cs_6` | Mean Service (phút) | Mean Wait tích lũy Ngày 7 (phút) | Grid Ngày 7 (kWh) |
|---|---|---:|---:|---:|---:|---:|
| Baseline cũ 03/12 | `fixed_station` | `800001` | 1012 | 47.20 | **1512.14** | 16083.01 |
| Baseline cũ 04/12 | `mobile_robot` | `800001` | 1039 | 24.47 | **1711.74** | 16815.21 |
| V9 `run_01_fixed_station_seed800001` | `fixed_station` | `800001` | 394 | 39.13 | **9.05** | 6681.40 |
| V9 `run_02_mobile_robot_seed800001` | `mobile_robot` | `800001` | 374 | 22.70 | **9.56** | 7236.14 |
| V9 `run_03_fixed_station_seed800002` | `fixed_station` | `800002` | 358 | 41.08 | **9.57** | 6302.19 |
| V9 `run_04_mobile_robot_seed800002` | `mobile_robot` | `800002` | 378 | 23.12 | **23.25** | 7110.94 |
| V9 `run_05_fixed_station_seed800003` | `fixed_station` | `800003` | 379 | 43.11 | **9.46** | 6955.83 |
| V9 `run_06_mobile_robot_seed800003` | `mobile_robot` | `800003` | 406 | 23.91 | **14.84** | 7822.27 |

## 3. Chính sách khoa học
- Giữ nguyên cấu hình 4 cổng (`101 kW`) / 3 robot tại `cs_6` và giữ nguyên `abandon_after_minutes = -1.0` trong Collect baseline; không tăng cổng/robot giả tạo để xóa ùn tắc.
