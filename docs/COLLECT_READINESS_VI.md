# Kiểm chứng Collect sau sửa endpoint

Source kế nhiệm sửa việc hoàn tất tuyến tại cuối khoảng di chuyển được cấp. `models/main.gaml` vẫn là điểm mở trên GAMA Platform 1.9.3; hai lựa chọn là `fixed_station` và `mobile_robot`. Hành vi tuân thủ, không tuân thủ, hoãn và từ chối giữ nguyên.

Collect chính thức đang **BLOCKED**. Graph kế nhiệm loại tag cấm ô tô tường minh theo phân cấp motorcar/motor_vehicle/vehicle/access và áp dụng override oneway riêng cho ô tô. Các quyền có điều kiện như private/destination và metadata bị cắt còn chưa được xác minh; lối vào của 11 trạm chưa được kiểm chứng. Đặc biệt cs_5 đang gắn vào nút không có cung đi vào. Không đổi tọa độ, tạo connector hay suy ra quyền đi qua từ khoảng cách gần nhất.

`configs/gama/station_access_review.json` ghi các mục cần bằng chứng. `precollect.py` chặn phiên Collect khớp protocol trước khi khởi tạo mô phỏng. Đổi riêng cờ READY không đủ mở guard. Kiểm thử ngắn có cấu hình riêng và Run me vẫn sử dụng cùng simulator; kết quả này không được ghi thành dataset canonical.

Cấu hình dự kiến cho mỗi mode và seed 800001, 800002, 800003 là warm-up 360 phút, measurement 10.080 phút, drain 360 phút, world step 60 giây và physical substep 1 giây. Đây là **7 ngày đo, tổng 7,5 ngày mô phỏng**. Trong experiment Collect, mặc định measurement đã đổi sang 10.080 phút; warm-up và drain giữ nguyên. Các profile 3 ngày cũ vẫn được bảo toàn cho tái lập.

Trước khi mở Collect chính thức cần hoàn thiện quyền đi lại theo ngữ cảnh và kiểm định graph mới; kiểm chứng đường có điều kiện theo đúng ngữ cảnh, cập nhật attachment từ lối vào có bằng chứng và kiểm định lại road graph cùng caller. Nguồn quy ước tag: [OpenStreetMap access](https://wiki.openstreetmap.org/wiki/Key:access), [Computing access restrictions](https://wiki.openstreetmap.org/wiki/Computing_access_restrictions). Các tag này không thay thế xác minh thực địa.

Đồng nhất sáu artifact ngoại sinh giữa hai mode cho từng seed: activity_plan, traffic_plan, initial_fleet, vehicle_traits, planned_exposure và road_graph. Sai khác nội sinh giữa hai mode là kết quả cần đo; không ép toàn bộ kết quả hai mode bằng nhau.

Hai dataset 7 ngày đã sealed thuộc physics cũ. Giữ nguyên raw, manifest và chứng cứ FAIL; chỉ dùng làm đối chứng lịch sử sau sửa endpoint. Không sửa nhãn thời gian hoặc chuyển acceptance sang source mới. Guard import cũ phải tiếp tục từ chối source có thay đổi vật lý.

ETA hiện dùng khoảng cách chia tốc độ tự do, trong khi native có tăng tốc và hãm. Không cắt factor bất thường hay BUILD lại prior để che sai khác. Thử nghiệm kinematics chỉ là kiểm chứng cơ chế; cần validation độc lập trước khi chọn một mô hình ETA mới. Patience `-1` vẫn vô hiệu bỏ hàng đợi và deadline là soft deadline; phải báo cáo các intent chưa hoàn tất cùng estimand rõ ràng.

Bundle Native đã được đóng gói theo Java 17/GAMA 1.9.3. Kiểm chứng Native Linux không chứng minh GUI tương tác Windows đã chạy thành công. Máy Windows cần cài đúng bundle, môi trường Python theo hướng dẫn sẵn có và khởi động lại GAMA trước khi mở main.gaml.

Nén offline bằng `python -m ranr.gama.lossless_archive RAW_FILE ARCHIVE_FILE.gz` tạo bản sao lossless ngoài thư mục raw, kiểm tra SHA256 sau giải nén và từ chối ghi đè. Giữ raw để consumer hiện tại đọc; chưa thay schema telemetry hoặc xóa lịch sử job.

Bản graph dùng environment `vinfast-selectable-infrastructure-4-motorcar-access`, là thay đổi vật lý so với v3 endpoint. Không chuyển byte-parity của graph v3 thành acceptance v4. Dữ liệu cũ và proof generic oneway được giữ nguyên để đối chiếu. Mode legacy_bidirectional vẫn là comparator lịch sử; không phải mạng ô tô hợp lệ đã được chứng nhận.
