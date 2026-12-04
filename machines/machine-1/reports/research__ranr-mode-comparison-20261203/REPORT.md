# Đối chiếu Collect fixed_station và mobile_robot — seed 800001

So sánh chỉ đọc hai lượt native đủ 4.320 phút:
- Fixed: collection_1.796276632497E12_800001.
- Robot: collection_1.796290355797E12_800001.

Nguồn dữ liệu nằm tại /home/tinnt/Gama_Workspace/Nha Trang CSs planning/outputs/gama_ranr/collection, trong thư mục mode tương ứng. Không sửa source, tham số, dữ liệu hoặc trạng thái xác nhận. Không chạy simulation/calibration/training mới.

## Khả năng đối chiếu

Hai cấu hình manifest chỉ khác charging_system_mode. Cùng seed 800001, world step 60 giây, physical substep 1 giây, warm-up 360 + đo 3.600 + drain 360 phút. Cả hai thực hiện Shortest Path, có hành vi tài xế, không chạy predictor RANR-AW trong Collect.

Hash của activity_plan, traffic_plan, initial_fleet, vehicle_traits, planned_exposure và road_graph hoàn toàn giống nhau. Vì thế lịch ngoại sinh và đội xe đầu vào đã ghép được. Nhu cầu thực phát sinh và quỹ đạo có thể khác do tương tác giữa thời gian phục vụ, SOC và lịch hoạt động.

Source manifest có 5 tệp khác nhau giữa hai lượt, đúng các cập nhật Windows đã được xác định trong audit trước. Fixed có source drift trong phiên và verification_failed. Robot có status=complete, dataset_verified=true, scientific_acceptance=false, cùng physical/graph/day verification receipts. Đã đối chiếu SHA256 **44 tệp** theo artifact_hashes của robot, không thấy sai khác.

Đây là so sánh mô tả một cặp seed. Chưa chứng minh superiority, ý nghĩa thống kê hoặc tính tương đương nguồn để quy toàn bộ chênh lệch cho hạ tầng.

## Kết quả trong cửa sổ đo

| Chỉ tiêu | Fixed | Robot |
|---|---:|---:|
| Intent phát sinh | 2.631 | 2.624 |
| Intent hoàn tất | 2.493 | 2.483 |
| Tỷ lệ hoàn tất | 94,75% | 94,63% |
| Hoàn tất đúng hạn | 2.209 | 2.193 |
| Tỷ lệ đúng hạn | 83,96% | 83,57% |
| Không đúng hạn | 422 | 431 |
| Intent unresolved | 138 | 141 |
| Mean wait, phút | 154,85 | 169,35 |
| P95 wait, phút | 1.134,49 | 1.238,61 |
| Mean charging, phút, theo metrics | 25,42 | 21,15 |
| Queue lớn nhất quan sát vật lý | 161 | 170 |
| Unmet energy, kWh | 2.294,55 | 2.421,68 |
| Mobility unserved | 2.906 | 2.955 |
| Xe stranded | 0 | 0 |

Mean wait tăng 14,50 phút (+9,37%), P95 tăng 104,12 phút (+9,18%), unmet energy tăng 127,13 kWh (+5,54%) ở lượt robot.

P95 sử dụng quy ước waiting/censoring của contract, với 138 và 141 mẫu censored tương ứng. Không diễn giải thành quantile hoàn chỉnh của mọi thời gian chờ đã quan sát đến lúc bắt đầu phục vụ.

## Cơ chế chi phối đã thấy trong ledger

### 1. cs_6 tập trung gần như toàn bộ thời gian chờ

Tại cs_6, fixed có 451 intent đo, robot có 453. Fixed hoàn tất 313, còn 138 unresolved. Robot hoàn tất 312, còn 141 unresolved.

Mean wait tại cs_6:
- Fixed: 885,99 phút.
- Robot: 946,80 phút.

cs_6 chiếm **98,08% tổng waiting minutes của fixed** và **96,52% của robot**, tính trên toàn bộ measured intent gồm các thời gian chờ censored.

Ngoài cs_6, mean wait vẫn tăng từ 3,59 lên 7,13 phút. Như vậy chênh lệch tập trung chủ yếu vào một điểm nghẽn, đồng thời một số trạm khác cũng tăng chờ.

### 2. Robot có chu kỳ tự sạc và số bộ phục vụ khác fixed

station_inventory ghi cs_6 fixed có 4 cổng, lần lượt 30/30/30/11 kW. Mode robot bố trí 3 robot, mỗi robot pin 200 kWh, đầu ra định mức 66,67 kW.

Trong measurement, ledger của 3 robot tại cs_6 phân bố thời gian:
- Truyền năng lượng cho EV: 66,13%.
- Tự sạc lại tại dock: 29,42%.
- Di chuyển: 1,75%.
- Các trạng thái khác gộp: 2,70%.

Các trạng thái khác bao gồm kết nối/ngắt kết nối và chờ/idle nếu có, không thể gọi toàn bộ 2,70% là idle. Cột dock_wait_seconds bằng 0 tại cs_6. Không có bằng chứng chờ dock là nguyên nhân chính tại trạm này.

Do vậy utilization=66,13% của robot không có nghĩa 33,87% thời gian bị bỏ phí. Phần lớn thời gian ngoài phục vụ là tự sạc. Fixed tại cs_6 có occupancy khoảng 99,88%, nhưng cổng cố định không cần chu kỳ tự nạp pin.

Công suất robot định mức cao hơn một số cổng fixed không bảo đảm phục vụ nhiều xe hơn. Công suất EV bị chặn bởi max_kw riêng của từng profile, trong khi robot phải quay về dock, tự sạc và kết nối/ngắt kết nối.

Tham chiếu source:
- models/ChargingService.gaml:92–110, cấu hình robot theo trạm.
- models/ChargingService.gaml:143–155, công suất EV và thời điểm bắt đầu/kết thúc.
- scripts/java/VinfastInfrastructure.java:88–103, kết nối, hoàn tất và ngắt kết nối.
- scripts/java/VinfastInfrastructure.java:111–141, phân công và dock/recharge.

### 3. Robot đang di chuyển trong bãi của từng trạm

Mỗi trạm giữ robot_state riêng. Robot dùng layout bãi tổng hợp và đường Manhattan cục bộ. EV vẫn chọn trạm và chạy đến trạm. Không có điều chuyển đội robot từ cs_11/cs_5 sang cs_6 trong implementation này.

Ví dụ cs_5 có 18 robot, không có intent trong cả hai lượt; robot ledger tại đây ghi other_seconds chiếm 100%. cs_11 cũng có 18 robot nhưng chỉ có 37 measured intent ở lượt robot.

Do vậy tổng robot toàn mạng còn rảnh không giải quyết được queue cs_6. Đây là đặc tính cấu hình và kiến trúc hiện hành.

### 4. Shortest Path không tối ưu tải hàng đợi

Runtime.gaml:565–578 chọn trạm khả thi có đường ngắn nhất trong nhánh Collect. Driver compliance, chọn khác và defer vẫn được áp dụng tại Runtime.gaml:594–618.

Thời gian chờ và số robot đang recharge không phải tiêu chí tối ưu tải của baseline Shortest Path. Vì thế tải có thể tiếp tục tập trung ở cs_6 trong khi trạm khác rảnh. Kết quả này chưa đánh giá hiệu quả của khuyến nghị RANR-AW có prediction và adaptive weights.

### 5. Chênh lệch cục bộ khác cũng góp phần

| Trạm | Fixed mean wait, phút | Robot mean wait, phút | Số bộ phục vụ fixed / robot |
|---|---:|---:|---:|
| cs_1 | 7,24 | 12,03 | 3 / 3 |
| cs_2 | 0,23 | 28,48 | 6 / 3 |
| cs_3 | 14,45 | 12,59 | 8 / 8 |
| cs_6 | 885,99 | 946,80 | 4 / 3 |
| cs_7 | 1,54 | 3,20 | 4 / 8 |
| cs_9 | 0,014 | 5,60 | 12 / 8 |

Các mức này là thống kê trên intent thực phát sinh ở mỗi lượt, không phải cùng một tập khách hàng được giữ cố định sau khi mô phỏng.

Robot cải thiện mean wait tại cs_3 nhưng tăng ở nhiều nơi khác. Cần xét số thiết bị, thời gian recharge, arrival burst, năng lượng từng job, FIFO và connection overhead cùng nhau. Chưa có ablation để tách tỷ lệ đóng góp nhân quả của từng yếu tố.

## Các giới hạn dữ liệu

- Fixed verification_failed do source thay đổi trong lúc chạy. Lỗi này đã được xác nhận trong audit trước và chưa được sửa bằng chứng.
- Cả hai metrics đều có communication_bytes âm: fixed -723.699.906, robot -55.184.972. Robot dataset_verified không có nghĩa validator đã bắt được lỗi bộ đếm truyền thông này.
- Hai phương án không cùng ngân sách hạ tầng. Fixed có 125 cổng/7.195 kW nameplate. Robot có 113 robot, tổng dock-grid limit 11.160 kW và pin ban đầu 22.600 kWh. Các công suất này thuộc các vị trí khác nhau của chuỗi năng lượng.
- Utilization chia cho số cổng/robot khác nhau và chỉ tính thời gian phục vụ, nên không so trực tiếp như một thước đo hiệu quả toàn hệ thống.
- Hai lượt có cùng exogenous plans nhưng measured intents khác nhau. Không dùng toàn bộ intent như các replicate độc lập để suy ra significance.
- Chưa có nhiều seed hợp lệ để kết luận tổng quát. Robot collection này là một train seed đã verified, chưa phải calibration acceptance hoặc official training.

## Kết luận

Ở cặp seed đã quan sát, fixed có mean/tail waiting, đúng hạn và unmet energy tốt hơn robot; robot có mean charging thấp hơn. Ledger cho thấy điểm nghẽn cs_6, chu kỳ recharge và cách chia thiết bị theo trạm là các cơ chế trực tiếp phù hợp với kết quả. Baseline Shortest Path cùng việc đội robot không điều chuyển liên trạm giữ tải mất cân bằng.

Chưa có bằng chứng kết luận robot luôn kém hơn hoặc thuật toán RANR-AW kém. Để tách nguyên nhân cần các đối chiếu riêng về phân bổ tài nguyên, policy và nhiều seed trên source đã cố định, sau khi xử lý các vấn đề provenance/metric. Báo cáo này chỉ phân tích dữ liệu hiện có.
