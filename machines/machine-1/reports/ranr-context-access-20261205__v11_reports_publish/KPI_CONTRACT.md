# HỢP ĐỒNG CHỈ SỐ DÙNG CHUNG (`KPI_CONTRACT.md`)

- **Phạm vi**: Áp dụng thống nhất 100% cho cả `fixed_station` và `mobile_robot` (`objective_version = intent-service-5`).
- **Cohort đo lường**: Toàn bộ `charging_intent` được tạo trong cửa sổ Measurement $t \in [360, 360 + T_{\text{meas}})$ và được quan sát xuyên suốt đến hết Drain $T_{\text{end}} = 360 + T_{\text{meas}} + 360$.
- **Mẫu số chuẩn hóa phơi nhiễm**: `planned_ev_days` = tổng EV-ngày dự kiến từ lịch ngoại sinh chồng lấn Measurement (bao gồm cả xe bị chặn đầu vào) — bất biến theo chế độ sạc, ngăn tối ưu hóa gian lận bằng cách kìm nhu cầu.

## 1. Bảng định nghĩa chuẩn các KPI cốt lõi

| KPI | Đơn vị | Tập mẫu / Mẫu số | Định nghĩa chuẩn |
|---|---|---|---|
| `measurement_intent_count` | lượt | Cohort Measurement | Số ý định sạc (`charging_intent`) mở trong $[360, 360+T_{\text{meas}})$ |
| `completed_count` / `completion_rate` | lượt / % | Cohort Measurement | Số intent đạt đủ năng lượng yêu cầu trước hết Drain (`remaining <= 1e-6 kWh`) |
| `unresolved_count` (`right_censored`) | lượt | Cohort Measurement | Intent chưa hoàn tất khi kết thúc Drain (`completion_time_min = null`, giữ nguyên quan sát kiểm duyệt phải, cấm nội suy giả) |
| `voluntary_deferred_count` | lượt thử | `outcomes.json` | Số lần tài xế tự nguyện hoãn sạc (xác suất `0,05`) |
| `no_feasible_station_count` | lượt thử | `outcomes.json` | Số lần thử không tìm được trạm khả thi (V9: `8.613` do lỗi barrier; V11 kỳ vọng `0`) |
| `waiting_min` | phút | Intent `completed` vs `right_censored` (tách riêng) | Tổng thời gian xếp hàng vật lý duy nhất của intent; ở `mobile_robot` gồm chờ robot + robot di chuyển tới EV + cắm súng `30 s`. Báo cáo đủ `mean, P50, P90, P95, P99, min, max, n` |
| `travel_min` | phút | Intent `completed` (riêng) vs mọi `outcomes` | Cần phân biệt: `intent_outcomes.travel_min` là thời gian lái thực tế tới trạm của lượt sạc thành công; `metrics.mean_travel_min` chia cho mọi lượt thử trong `outcomes.json` (gồm cả `0` phút của lượt hoãn/thất bại) |
| `charging_min` | phút | Intent `completed` | Thời gian chiếm dụng dịch vụ từ `service_started` đến trả xe (ở `mobile_robot` gồm `30 s` rút súng) |
| `delivered_kwh` / `unmet_kwh` | kWh | Cohort Measurement | Điện thực giao vào pin EV / điện còn thiếu của cohort tại thời điểm hoàn tất hoặc cuối Drain |
| `grid_kwh` | kWh | Toàn episode / từng trạm | Điện lưới tiêu thụ thực tế (cố định: `delivered / 0,90`; robot: tổng điện nạp qua dock trong `robot_ledger.json`) |
| `mobility_unserved_count` | chuyến | Lịch hoạt động trong Measurement | Số hoạt động duy nhất trạng thái `missed` hoặc `unresolved` |
| `stranded_count` | xe | `planned_exposure` EVs | Số EV duy nhất cạn pin (`SOC <= 0`) từ đầu đến hết Drain |
| `communication_bytes` | bytes | Toàn episode | Tổng dung lượng JSON UTF-8 nội bộ của toàn bộ gói `peer-packet-3` gửi tới 10 trạm lân cận |

## 2. Phân tích chỉ số Truyền thông (`Communication` — Phase 7.4)
- Số liệu `21,02 GB` / `49,01 GB` (baseline 03–04/12) và `46,57 GB` / `64,29 GB` (V9) **KHÔNG phải lưu lượng mạng nén thực tế ngoài hiện trường**, mà là **tổng dung lượng chuỗi JSON nội bộ chưa nén** (`ranr_kernel_utf8_bytes(to_json(packet))` trong `Runtime.gaml:495`) nhân cho 10 trạm nhận (~`270k–297k` lượt giao gói trong 7 ngày).
- Hai nguyên nhân làm gói lớn: (1) `Policy.gaml:156` đặt thời hạn `expires` cho mỗi bản ghi `ranr_local_exposure` kéo dài tới cuối episode (`remaining_observation`), làm mảng JSON phình dần qua 7 ngày (đạt tới `425 KB`/gói ở `fixed_station`); (2) ở V9 `mobile_robot`, `snapshot["robot_state"]["jobs"]` phát lại toàn bộ lịch sử job đã hoàn tất trên mọi gói P2P (+`18–28 GB` và làm `calibration_snapshots.csv` phình tới `1,87 GB`). **Bản sửa V11 (`action="snapshot_state"`)** loại bỏ hoàn toàn job lịch sử khỏi snapshot/P2P.
