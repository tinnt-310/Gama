# BÁO CÁO KIỂM ĐỊNH TÍNH CÔNG BẰNG HẠ TẦNG (`INFRASTRUCTURE_FAIRNESS_REPORT.md`)

- **Nguồn dữ liệu**: `station_inventory.json` (`fixed_station` & `mobile_robot`), `configs/gama/mobile_robots.json`, `INFRASTRUCTURE_FAIRNESS_MATRIX.csv`.
- **Nguyên tắc phân biệt thiết kế thí nghiệm**:
  - **Thiết kế A — Hạ tầng triển khai của dự án (Existing Infrastructure Baseline)**: Giữ nguyên đúng 125 cổng cố định (`7.195 kW`) và 113 robot cục bộ (`93` dock, `11.160 kW` lưới, `22.600 kWh` pin khởi đầu) theo thiết kế đã phê duyệt. **Không gọi đây là so sánh ngang ngân sách.**
  - **Thiết kế B — So sánh cân bằng ngân sách tài nguyên (Matched-Resource Blueprint, tùy chọn tách biệt)**: Cố định `grid_limit_kw` từng trạm bằng đúng công suất cố định (`7.195 kW`), co dock về `66` dock (`ceil(fixed_kw/120)`), `108` robot (`round(fixed_kw/66.67)`), triệt tiêu lợi thế pin khởi đầu (`initial_soc = 0,55` hoặc warm-up `24h`).

## Bảng đối chiếu từng trạm (`cs_1` – `cs_11`)

| Trạm | Cổng cố định | Nameplate cố định (kW) | Robot | Chỗ đỗ | Dock | Max EV Out Robot (kW) | Lưới Robot (kW) | Pin đầu (kWh) | Công suất EV bền vững Robot* (kW) | Tỷ lệ lưới (R/F) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `cs_1` | 3 | 150.0 | 3 | 40 | 3 | 200.01 | 360.0 | 600 | 123.7 | 2.40× |
| `cs_2` | 6 | 262.0 | 3 | 40 | 3 | 200.01 | 360.0 | 600 | 123.7 | 1.37× |
| `cs_3` | 8 | 322.0 | 8 | 118 | 6 | 533.36 | 720.0 | 1600 | 329.8 | 2.24× |
| `cs_4` | 8 | 322.0 | 8 | 118 | 6 | 533.36 | 720.0 | 1600 | 329.8 | 2.24× |
| `cs_5` | 21 | 1064.0 | 18 | 354 | 15 | 1200.06 | 1800.0 | 3600 | 742.0 | 1.69× |
| `cs_6` | 4 | 101.0 | 3 | 40 | 3 | 200.01 | 360.0 | 600 | 123.7 | 3.56× |
| `cs_7` | 4 | 600.0 | 8 | 118 | 6 | 533.36 | 720.0 | 1600 | 329.8 | 1.20× |
| `cs_8` | 29 | 1614.0 | 18 | 354 | 15 | 1200.06 | 1800.0 | 3600 | 742.0 | 1.11× |
| `cs_9` | 12 | 720.0 | 8 | 118 | 6 | 533.36 | 720.0 | 1600 | 329.8 | 1.00× |
| `cs_10` | 14 | 840.0 | 18 | 354 | 15 | 1200.06 | 1800.0 | 3600 | 742.0 | 2.14× |
| `cs_11` | 16 | 1200.0 | 18 | 354 | 15 | 1200.06 | 1800.0 | 3600 | 742.0 | 1.50× |
| `TOTAL` | 125 | 7195.0 | 113 | 2008 | 93 | 7533.71 | 11160.0 | 22600 | 4658.2 | 1.55× |

*Ghi chú công suất phục vụ EV bền vững dài hạn của robot*: Một robot nạp `10%→100%` (`180 kWh` vào pin) ở `120 kW × 0,90 = 108 kW` mất `100` phút; khi xả `180 kWh` ra EV ở `66,67 kW` (chưa tính trần `max_kw` của xe như VF 3 `24 kW` và thời gian di chuyển/cắm-rút `60 s`) mất `162` phút → hệ số chu kỳ tối đa `162 / (162 + 100) = 61,8%`, tức mỗi robot chỉ đạt tối đa **`~41,2 kW` bền vững dài hạn** ở đầu ra pin (và thấp hơn nữa khi phục vụ VF 3/Minio Green `24 kW`).

## Các bất đối xứng cấu trúc bắt buộc công bố

1. **Công suất lưới**: Robot cao hơn **+55,1%** toàn mạng (`11.160` vs `7.195 kW`), cục bộ tới **3,56×** tại `cs_6` (`360` vs `101 kW`).
2. **Bộ đệm năng lượng khởi đầu**: Robot bắt đầu ở `100% SOC` = **`22.600 kWh`** (`20.340 kWh` khả dụng trên mức dự trữ `10%`), trong khi trạm cố định = `0 kWh`.
3. **Số đầu sạc đồng thời**: Robot ít hơn **−9,6%** (`113` vs `125`), cục bộ ít hơn tại `cs_2` (`3` vs `6`), `cs_6` (`3` vs `4`), `cs_9` (`8` vs `12`), `cs_5` (`18` vs `21`), `cs_8` (`18` vs `29`), nhưng loại bỏ hoàn toàn 25 cổng chậm `11/30 kW`.
4. **Hiệu suất 2 tầng & overhead**: Trạm cố định đạt `0,90`; robot chịu `0,90 × 0,90 = 0,81`, tổn hao di chuyển `0,0001 kWh/m`, tốc độ `0,5 m/s`, cắm `30 s` (vào `wait`) + rút `30 s` (vào `charging`), và không điều chuyển liên trạm.
5. **Chi phí vốn/vận hành (CAPEX/OPEX)**: Chưa có nguồn khảo sát thương mại xác thực tại Nha Trang nên không bịa số tiền; giữ ở mức thông số kỹ thuật vật lý.
