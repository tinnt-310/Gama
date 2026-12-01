# Đội xe VinFast và hai chế độ hạ tầng sạc

Nhánh triển khai mới luôn dùng đội xe VinFast dị thể. Không có tùy chọn đội xe đồng nhất. ThreeFloor, workspace ROS và các source/thí nghiệm đã đóng được giữ nguyên.

## Cấu hình

`configs/gama/vinfast_fleet.json` là nguồn duy nhất của sáu profile kỹ thuật và phân bổ mặc định: 3.000 xe thường, 1.000 EV cá nhân, 700 taxi. VF 5 và Herio Green có chung profile kỹ thuật nhưng giữ hai tên theo nhóm xe. Các giá trị là profile tham chiếu và giả định do người dùng chọn; không phải thống kê xe Nha Trang hay thông số chung cho mọi đời xe.

Dân số khác dùng Hamilton (phần dư lớn nhất), tính riêng cá nhân/taxi; khi bằng phần dư, ưu tiên thứ tự profile trong JSON. Hoán vị Fisher–Yates có seed riêng gán roster chính xác vào ID xe, không tiêu thụ RNG di chuyển/dự báo. Xe vãng lai dùng phép rút riêng theo ID và tỷ lệ của nhóm. Mức tiêu thụ, dung lượng pin và công suất giới hạn thuộc từng EV. SOC hiện vẫn dùng phần trăm (0–100), năng lượng dùng kWh, khoảng cách GIS dùng mét.

Chỉ có một lựa chọn hạ tầng:

```json
{"charging_system_mode": "fixed_station"}
```

hoặc `mobile_robot`. Cả hai dùng cùng đội xe VinFast. Mặc định là `fixed_station`. GUI có tham số **Charging System (restart required)**; không đổi chế độ giữa episode. GUI và headless dùng cùng mô hình GAML/native kernel và JSON profile.

Hai cấu hình kiểm tra có sẵn: `configs/gama/S01_smoke.json` và `S02_smoke.json`. Chúng là thí nghiệm phát triển nhỏ, không phải cấu hình dân số mặc định hoặc bằng chứng chấp nhận khoa học.

## Trạm và tài nguyên

Giữ nguyên `includes/temporary_cs.*`, vị trí GIS, tên `cs_*` và thứ tự SID được sắp theo tên như source gốc. Không suy SID bằng cách lấy hậu tố số: thứ tự từ điển đặt `cs_10`, `cs_11` trước `cs_2`.

| Loại | ID trạm trong GIS | Robot | Chỗ đỗ | Dock |
|---|---|---:|---:|---:|
| I | cs_1, cs_2, cs_6 | 3/trạm | 40/trạm | 3/trạm |
| II | cs_3, cs_4, cs_7, cs_9 | 8/trạm | 118/trạm | 6/trạm |
| III | cs_5, cs_8, cs_11, cs_10 | 18/trạm | 354/trạm | 15/trạm |
| Tổng | 11 trạm | 113 | 2.008 | 93 |

Tên đầy đủ được xuất cùng tọa độ vào `station_inventory.json`. Ở chế độ cố định, 125 cổng và tổng công suất danh định 7.195 kW được bảo toàn; công suất thực tế bị giới hạn bởi từng EV và chia sẻ công suất hiện có. Ở chế độ robot, không chạy bộ phục vụ cổng cố định; cấu hình cổng cũ chỉ còn trong inventory để đối chiếu hạ tầng.

`configs/gama/mobile_robots.json` quản lý profile trạm, SOC ban đầu/dự phòng/đích, hiệu suất, năng lượng di chuyển, thời gian kết nối/ngắt kết nối và giới hạn lưới hữu hạn. Mặc định giới hạn lưới bằng tổng công suất dock lắp đặt, là giả định thí nghiệm, chưa được đo tại địa điểm thật.

Bố trí trong trạm là lưới tổng hợp có đơn vị mét, đường Manhattan, tốc độ 0,5 m/s; chưa có dữ liệu khảo sát hay mô hình tránh va chạm. Không được diễn giải hình vẽ này là sơ đồ công trình thực tế. GUI có overview chỗ đỗ, dock, trạng thái/vị trí và SOC robot; các agent hình vẽ chỉ đọc trạng thái, không điều khiển vật lý.

## Phục vụ và năng lượng

Một robot phục vụ trọn một xe. FIFO theo thời điểm đến, giữ thứ tự nhập cho các thời điểm bằng nhau; chọn robot khả thi theo ID. Không tự chia phiên cho nhiều robot hoặc sạc một phần như chính sách mặc định. Nếu đầu hàng đợi tạm thời chưa có robot đủ pin thì chờ; robot thiếu pin về nạp. Nhu cầu không thể hoàn tất sau nạp bị đánh dấu bất khả thi thay vì nạp/chờ vô hạn.

Chỗ đỗ, robot, hàng đợi xe, dock và hàng đợi robot là các tài nguyên riêng. Khi hết chỗ, xe ở hàng chờ nhập bãi; thời gian này được tính vào thời gian đợi. Chỗ chỉ được trả sau ngắt kết nối. Khi hủy phiên, ngừng cấp điện và giữ thời gian ngắt kết nối; không tiếp tục sạc sau hủy.

Thời điểm `service_started` trong ledger dùng đúng thời điểm bắt đầu truyền điện, kể cả khi xảy ra giữa hai lần đồng bộ. `waiting_min` gồm chờ robot, robot đi đến xe và kết nối. `charging_min` là thời gian chiếm dụng dịch vụ từ bắt đầu truyền điện đến trả xe, gồm ngắt kết nối; nó khớp định nghĩa service duration của predictor. Biến EV `charging_time` riêng ghi thời gian pha truyền điện; ledger robot giữ `charge_finish` và `finish` để kiểm tra riêng thời gian ngắt kết nối. Không tính điện năng từ thời gian chiếm dụng này; điện năng được tích phân theo công suất thực tế.

Công suất robot→EV được định nghĩa tại đầu ra pin robot: `min(66.67, EV.max_kw)`. Pin xe nhận `0.90 * P * dt/3600`; pin robot giảm `P * dt/3600`. Hiệu suất EV chung và hiệu suất truyền cùng biểu diễn một ranh giới vật lý; không nhân 0,90 hai lần. Nạp robot: công suất lưới vào mỗi dock tối đa 120 kW, chia theo giới hạn lưới trạm; pin robot nhận thêm hiệu suất dock. Mất điện lưới làm giảm nạp dock; trạm không hoạt động thì tạm dừng cả cấp điện cho EV và dock.

Ledger phải thỏa:

```
pin robot ban đầu + điện lưới
= pin robot cuối + điện vào pin EV
+ năng lượng di chuyển + tổn hao truyền + tổn hao dock
```

Outcome từng EV ghi `source_output_kwh` từ pin robot và `energy_source=robot_battery`. Điện lưới nạp dock thuộc ledger trạm; không gán lượng điện đó cho từng EV khi chưa có quy tắc phân bổ được kiểm chứng. Chế độ cố định tiếp tục ghi điện lưới trực tiếp của phiên.

Trước phân công, kiểm tra năng lượng đến xe, cấp đủ điện, quay về dock và dự phòng. Đường về có dự trữ cho việc chuyển sang dock khác đang trống. Kiểm tra độc lập nằm trong `ranr.gama.infrastructure.validate_robot_state`.

## Dự báo, P2P và H

Fixed mode dùng bộ lập lịch hiện có với dung lượng/công suất riêng cho từng job. Robot mode dùng bản sao của trạng thái robot/dock/đỗ xe mà bên dự báo được phép quan sát. Các nhánh counterfactual tách bản sao, không thay đổi trạng thái đang chạy. Giữ nguyên công thức recommendation và trọng số thích nghi; giữ bốn phương pháp hiện có.

Thông tin cá thể được truyền qua request/context hợp lệ: năng lượng, công suất giới hạn, dung lượng, SOC và model. No-P2P tiếp tục dùng prior cho trạm khác thay vì đọc đội robot thật của trạm đó. H dùng chênh lệch tổng thời gian đợi giữa hai nhánh có/không có xe được xét. Việc có cùng backend cho physics và forecast không phải bằng chứng độc lập về đúng/sai; vẫn cần oracle và các kiểm chứng native có phạm vi rõ ràng.

Không chuyển calibration hoặc acceptance từ đội xe đồng nhất sang đội xe mới, hay từ fixed sang robot. Environment/fleet/mode phải khớp trước khi nhập dữ liệu. Model công bố, pointer calibration và checkpoint phải gắn mode. Những thành phần calibration không đổi chỉ có thể dùng lại qua chứng nhận tương thích mới có bằng chứng.

## Kiểm chứng và chạy

Dùng Python có các dependency trong `pyproject.toml`; `PYTHONPATH` trỏ vào `src` của checkout đang chạy. Kernel được build riêng dưới thư mục `kernel/` cạnh checkout, không sửa `/opt/gama-platform`.

```bash
PYTHONPATH=src python -m ranr.gama.native_kernel --build
PYTHONPATH=src:tests python -m pytest tests/test_vinfast_mobile.py -q
PYTHONPATH=src python scripts/verify_vinfast_infrastructure.py --suite fixtures --output /duong/dan/moi/fixtures
PYTHONPATH=src python scripts/verify_vinfast_infrastructure.py --suite smoke --output /duong/dan/moi/episodes
```

Runner từ chối ghi đè thư mục chứng cứ. Luôn đóng source thực thi trước khi chạy native; thay đổi source trong khi chạy làm receipt không hợp lệ. Kết quả engineering, calibration, predictive validity và official training là các trạng thái riêng. Xem registry/receipt trong `evidence/vinfast_mobile`; không suy PASS chỉ từ việc JVM thoát mã 0.
