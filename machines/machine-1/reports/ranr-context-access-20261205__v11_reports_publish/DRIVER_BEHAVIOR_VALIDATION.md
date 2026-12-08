# KIỂM ĐỊNH ĐỘI XE, HÀNH VI TÀI XẾ VÀ NHU CẦU DI CHUYỂN (`DRIVER_BEHAVIOR_VALIDATION.md`)

## 1. Đội xe điện VinFast dị thể (`configs/gama/vinfast_fleet.json`)
- Tổng quần thể nền: **4.700 xe** (`3.000` xe xăng + `1.000` EV cá nhân + `700` taxi điện) + tối đa `30%` xe giờ cao điểm (`rush_extra_percent = 30.0`), hiệu suất sạc EV `0,90`.
- Phân bổ cố định qua Hamilton + hoán vị Fisher–Yates có seed riêng (`VinfastInfrastructure.java:52-73`): VF 3 (`619` cá nhân, `18,64 kWh`, `0,11 kWh/km`, `24 kW`), VF 5 / Herio Green (`180` cá nhân / `229` taxi, `37,23 kWh`, `0,14 kWh/km`, `50 kW`), Limo Green (`404` taxi, `60,13 kWh`, `0,19 kWh/km`, `80 kW`), VF 6 (`121` cá nhân, `59,60 kWh`, `0,17 kWh/km`, `100 kW`), VF 8 (`80` cá nhân, `60,13 kWh`, `0,22 kWh/km`, `100 kW`), Minio Green (`67` taxi, `18,30 kWh`, `0,10 kWh/km`, `24 kW`).
- Công suất sạc thực tế luôn bị chặn bởi `min(port_or_robot_kw, ev.ranr_max_kw)` (và chia tỷ lệ theo giới hạn lưới trạm nếu vượt ngưỡng). Đường cong sạc hiện dùng mô hình phẳng (`taper_soc=[0,100], taper_factors=[1,1]`) — được ghi nhận rõ là giả định đơn giản hóa.

## 2. Hành vi tài xế & Recommendation-only (`models/ranr/Runtime.gaml:565-618`)
- **Đồng nhất 100% giữa Fixed Station và Mobile Robot** (cùng hàm `ranr_recommend` & `ranr_choose_station`, không đọc chế độ trạm).
- **Tham số chuẩn**: `compliance = 0,80`, `defer_probability = 0,05`, `decline_probability = 0,00`, `abandon_after_minutes = -1,0` (tắt bỏ hàng đợi), `deadline_minutes = 360,0` (soft deadline để đánh giá đúng hạn `on_time`, không hủy hàng đợi).
- **Recommendation-only**: Trong Collect, thuật toán `Shortest Path` chỉ đưa ra khuyến nghị (`recommended`), tài xế tuân theo với xác suất `0,80`, tự chọn trạm khác hoặc hoãn (`voluntary_deferred`, `0,05`). **Tỷ lệ khớp khuyến nghị thực đo**: `78,3%–79,3%` (khớp lý thuyết `0,80`). Predictor RANR-AW tắt hoàn toàn (`scenario_generations = 0`, `future_calls = 0`).
- **Vì sao EV có thể chờ >24–49 giờ trong kịch bản quá tải (`cs_6` cũ)?** Vì `abandon_after_minutes = -1,0`, tài xế không biết độ dài hàng đợi thời gian thực trước khi vào trạm (Shortest Path không dùng dự báo hàng đợi) và không được tự ý bỏ hàng sau khi đã nhập hàng đợi. Theo yêu cầu khoa học, không đặt ngưỡng cắt thời gian chờ giả tạo để giấu các giá trị đuôi.

## 3. Kiểm định `mobility_unserved` & Phát hiện P0 Barrier Black-Hole
- **Định nghĩa `mobility_unserved`**: Đếm số hoạt động di chuyển duy nhất trong `mobility_outcomes.json` có lịch trong cửa sổ Measurement nhưng kết thúc ở trạng thái `missed` hoặc `unresolved` (không đếm lặp qua nhiều timestep — mỗi `activity_id = vehicle_id:sequence` chỉ xuất hiện đúng 1 dòng).
- **Phát hiện P0 trên V9 (`run_01`)**: `mobility_unserved_count = 73.049 / 142.227` (`51,4%`), trong đó `65.889` là `route_unavailable` (`60.888` sau khi xe đi vào 1 trong `168` nút barrier đóng và bị khóa vĩnh viễn + `9.134` chuyến có đầu/cuối nằm sau barrier đóng). **Bản sửa V11** gắn toàn bộ tòa nhà vào lõi 2 chiều không bẫy `21.688` nút, loại bỏ tận gốc lỗi kẹt barrier mà vẫn giữ 100% barrier OSM đóng.
