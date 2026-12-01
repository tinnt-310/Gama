# GAMA/RANR — VinFast và lựa chọn hạ tầng sạc

Nhánh triển khai dùng đội xe VinFast dị thể; mặc định 3.000 xe thường, 1.000 EV cá nhân và 700 taxi. Chọn `fixed_station` hoặc `mobile_robot` trước mỗi episode. ThreeFloor không bị sửa.

Cặp native mới nhất trên source `816a8d6` đã chạy hết 370 phút cho cả hai chế độ và qua validator vật lý/fitness nghiêm ngặt. Đây là kiểm tra phát triển với 19 xe và 4 scenario MC, chưa phải kết quả khoa học ở dân số mặc định. Khởi tạo 4.700 xe/phân bổ 1.700 EV, service/recharge, replay H và 144 trường hợp pin/tài nguyên đã có chứng cứ riêng.

Cả bốn phương pháp đã hoàn tất trên hai chế độ: 8 episode phát triển, tất cả qua validator native; bốn tệp đầu vào ngoại sinh giống hệt nhau. Probe chuyển động GIS với 4.700 xe cũng hoàn tất: snapshot đúng mốc 120 giây, 568.700 dòng trajectory và 121 checkpoint RNG khớp hoàn toàn giữa hai chế độ. Probe này giữ tuyến cố định, không kiểm tra quyết định sạc ở toàn bộ dân số. Hai pilot collection 370 phút cũng đã hoàn tất; schema giữ đúng model/pin/công suất của từng EV. Pilot ngắn bị gate collection đầy đủ từ chối đúng quy định; chỉ tái sử dụng raw output để kiểm tra schema, chưa tạo calibration. [Báo cáo pilot](docs/infrastructure/evidence/development_collection_pilot_816a8d6.json).

API replay công khai cũng đã chạy trên hai episode sealed: 4 cohort dự báo, 6 so sánh insertion fidelity, sai số lớn nhất khoảng 3,4×10⁻⁹ phút. Cả 4 H của hai episode nhỏ đều bằng 0.

Fixture vật lý bổ sung đã chạy qua clock coupled thật rồi vào API công khai: hai EV VF 3/VF 5, một tài nguyên phục vụ, arrival phân số giây. H fixed = 2,27777778 phút, H robot = 3,37777778 phút; sai số với công thức độc lập khoảng 2,23×10⁻⁹ phút và insertion fidelity khớp hoàn toàn. Đây là kiểm chứng nonzero H trên fixture có kiểm soát; predictive validity toàn cục vẫn chưa được cấp. Chạy verifier bằng `python scripts/verify_vinfast_observed_h.py --output /đường/dẫn/mới` sau khi build kernel tại checkout tương ứng.

Hai lượt native dân số đầy đủ trên source `13a7513` đã hoàn tất **361 phút**: 4.700 xe thường trú, đúng 1.700 EV và 131 EV khách có lịch; cả hai đạt validator vật lý/fitness, bốn tệp ngoại sinh giống hệt nhau. Analyzer ban đầu đếm nhầm EV khách vào đội xe thường trú; FAIL được giữ nguyên và phân tích phục hồi dùng lại raw output, không rerun. Mỗi lượt chỉ đo 1 phút rồi drain 360 phút, nên chưa phải bằng chứng chất lượng quyết định hay calibration đầy đủ. [Bằng chứng](docs/infrastructure/evidence/full_fleet_361min_13a7513.json).

API timeout hỗ trợ `None` rõ ràng qua cả compile XML và native simulation; 403 kiểm thử Python pass, timeout mặc định và giới hạn wall-budget được cung cấp vẫn có hiệu lực. Hai prefix 2 phút bị từ chối đúng vì thiếu drain; không chuyển thành PASS. [Kiểm tra](docs/infrastructure/evidence/optional_timeout_13a7513.json).

Đã đăng ký ba seed train `800101–800103` riêng cho mỗi chế độ, mỗi seed 4.320 phút (360 warmup + 3.600 đo + 360 drain). Seed `800101` ở hai chế độ đã khởi chạy; mỗi lane chỉ chạy seed tiếp theo khi lượt trước có đủ receipt hợp lệ. BUILD chờ đủ ba collection cùng chế độ; chưa có collection mới sealed hay calibration mới. Đây là snapshot lúc khởi chạy, không phải trạng thái trực tiếp.

Calibration mới theo từng chế độ, predictive validity, MC accuracy, canonical freeze và official training chưa được chấp nhận. Không chuyển acceptance của dữ liệu/đội xe cũ sang model mới.

- [Hướng dẫn cấu hình và ranh giới năng lượng](docs/infrastructure/VINFAST_MOBILE_VI.md).
- [Trạng thái engineering và phạm vi chứng cứ](docs/infrastructure/evidence/ENGINEERING_STATUS.json).
- [Receipt native fixed](docs/infrastructure/evidence/fixed_station_native_smoke_816a8d6.json), [receipt native robot](docs/infrastructure/evidence/mobile_robot_native_smoke_816a8d6.json).
- [Snapshot main trước tích hợp](docs/work_status/history/remote_main_9fddd62.md), [snapshot DES cũ](docs/work_status/history/legacy_des_source_e393579.md).

Đây là snapshot tại commit, không phải monitor trực tiếp. Chứng cứ native gốc và các nghiên cứu tiếp theo ở workspace nghiên cứu; xem `research/ranr-vinfast-validation` và `research/ranr-vinfast-accounting-execution` trên host. Không suy rằng service/controller active đồng nghĩa scientific acceptance.
