# BÁO CÁO KIỂM ĐỊNH HÀM MỤC TIÊU VẬN HÀNH (`OBJECTIVE_VALIDATION_REPORT.md`)

- **Nguồn chuẩn**: `configs/gama/objective.json` (`objective_version = intent-service-5`), `src/ranr/gama/contracts.py`, `models/ChargingService.gaml:425-444`.

## 1. Cấu trúc từ điển 5 tầng (Lexicographic Fitness Vector)

1. `unique_stranded_ev_per_evday` = `stranded_count / planned_ev_days`
2. `unserved_planned_activity_per_evday` = `mobility_unserved_count / planned_ev_days`
3. `not_on_time_intent_per_evday` = `not_on_time_count / planned_ev_days`
4. `unmet_kwh_at_observation_end_per_evday` = `unmet_kwh / planned_ev_days`
5. `operational_objective` ($J$):
   $$J = 0.5 \cdot \frac{\text{mean\_completion\_min}}{360} + 0.3 \cdot \frac{\text{p95\_wait\_min}}{360} + 0.2 \cdot \max_{s,t} \text{queue\_pressure}_{s,t}$$

## 2. Sửa lỗi bất đối xứng `queue_pressure` ở V11 (`P0_ROBOT_QUEUE_PRESSURE_ASYMMETRY`)
- **Trong V9 (`a6b0d9e`)**: `fixed_station` tính $P_{\text{eff}} = \text{backlog} \times 60 / \text{duration}_{\text{DES}}$ theo đúng `objective.json`, còn `mobile_robot` dùng công suất danh định $N_{\text{robot}} \times 66{,}67 \times 0{,}90$, bỏ qua giới hạn `max_kw` của EV (VF 3 = `24 kW`), thời gian di chuyển/cắm-rút và chu kỳ nạp dock. Kết quả trên V9 (3 seed): `mobile_robot` có `Wait P95 = 53,50` phút (tệ gấp **2,22×** `fixed_station = 24,13` phút), nhưng `queue_component` lại thấp hơn giả tạo (`0,0355` vs `0,0881` ở seed `800001`), khiến $J$ của robot bị đánh giá 'tốt hơn' (`0,1559` vs `0,1810`) một cách sai lệch.
- **Trong V11**: `VinfastInfrastructure.java` (`action="shadow"`) trả về `cleared` và `duration` chính xác của hàng đợi hiện hữu, và `ChargingService.gaml:425-434` áp dụng **cùng công thức** `effective = backlog * 60.0 / duration` cho cả `fixed_station` lẫn `mobile_robot`. Không thay đổi bất kỳ trọng số `[0.5, 0.3, 0.2]` hay chuẩn hóa `360` phút nào.
