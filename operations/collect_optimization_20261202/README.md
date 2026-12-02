# Shortest Path Collect — kiểm chứng và thực thi ngày 02/12/2026

Source thực thi được đóng băng tại `9b0032995b90e73f6b0db078f34650877ad57a4a`. Các script trong thư mục này là bản lưu của workflow tại `/home/tinnt/Vinuni/research/ranr-collect-reachability-v2`. Branch lưu workflow bổ sung tài liệu và bằng chứng; các job đang chạy tiếp tục dùng checkout thực thi gốc.

Đã kiểm chứng native lỗi đường đi rỗng: GAMA 1.9.3 trả về path khác `nil`, có 0 cạnh, cho một đích không thể tới. Source cũ trả khoảng cách `[100, 0, 0]`; caller đã sửa trả `[100, -1, 0]`. Đã kiểm tra đi ngược chiều, ở đúng đích và SOC thấp. Hai episode đủ 4.700 xe, mỗi episode 361 phút, đã qua physical/fitness validation, Dijkstra độc lập và kiểm tra dữ liệu hành vi; mỗi mode có 152 context trong cửa sổ đo một phút. Đây là kiểm chứng có phạm vi, không phải collection đủ ba ngày.

Trước đó oracle SHP độc lập phát hiện mất dấu ngoặc kép khi đọc thuộc tính, làm 278 way một chiều bị nhận thành hai chiều, và đảo hướng vòng kín khi GAMA chuẩn hóa hình học. Manifest `configs/gama/road_orientation.json` bảo toàn thuộc tính và thứ tự điểm từ SHP; generator và kiểm thử được lưu trong source. Đồ thị native có 22.910 cung, khớp đủ 73.908 đoạn có hướng của SHP. Giữ nguyên vị trí và ID trạm. Theo GIS hiện tại, `cs_5` không thể tới từ 10 trạm còn lại; các cặp này được ghi khoảng cách `-1`, không gán khoảng cách 0. Chưa có dữ liệu turn restriction; thuộc tính thiếu/truncated được ghi rõ là giả định hai chiều.

Collect mới dùng khoảng cách đường đi khả thi ngắn nhất làm khuyến nghị. Giữ nguyên nhánh tuân thủ, không tuân thủ, hoãn và từ chối của tài xế. Khuyến nghị, lựa chọn thực tế và nhánh hành vi được ghi riêng. Hai mode dùng cùng fleet VinFast; ThreeFloor và checkout gốc đang có thay đổi riêng được giữ nguyên.

Workflow deterministic đã đăng ký gồm:

1. Caller fixture và native physical/drain ở cả hai mode.
2. Prefix 10 phút; zero calibration context/snapshot trong warm-up 360 phút là đúng protocol.
3. 24 benchmark 180 phút, sáu cấu hình cache/GC/heap/CPU, hai seed theo thứ tự đã đăng ký; checkpoint 10/30/60/180 và kiểm tra parity trong từng mode.
4. Baseline và tối đa hai candidate hợp lệ chạy 720 phút, điều kiện thường và cửa sổ rush đã định trước. Chỉ gọi là quá tải khi có bằng chứng occupancy/waiting thực tế.
5. Đối chiếu serial/concurrent, drain trên cấu hình được chọn, rồi mới tạo hai task Collect 4.320 phút, seed train 800001, mỗi mode một episode.
6. Kiểm chứng dữ liệu, tạo prior train riêng từng mode từ đúng một episode và đối chiếu bốn tệp ngoại sinh. Prior này còn experimental; không cấp calibration, predictive, MODEL hoặc official-training acceptance.

`ALL_WITH_FINAL_TASKS.json` và `POSTPROCESS_PRODUCER_TASK.json` là registration của phiên thực thi. Mỗi task ghi source, input hash, tài nguyên, dependency và output validator; producer chỉ đăng ký data task sau khi các kiểm chứng cần thiết thực sự hoàn tất. Worker không cần AI inference để chạy các bước đã đăng ký. FAIL, raw output và kết quả bị loại được giữ nguyên. Hai prefix 180 phút trên source trước sửa empty-path được giữ để chẩn đoán, không dùng chọn cấu hình sản xuất.

Các manifest giữ đường dẫn tuyệt đối và provenance của host gốc. Không submit nguyên bản trên checkout khác. Khi tái lập, dùng source thực thi gốc, build private native kernel bằng `python -m ranr.gama.native_kernel --build`, tạo registration mới với source/provenance và thư mục output mới, giữ nguyên cấu hình và tiêu chí. Kiểm tra receipt cùng hash raw artifact trước khi tái sử dụng dữ liệu. `ARCHIVE.json` là inventory của bản lưu này; raw dataset lớn vẫn ở thư mục thực thi, không được sao chép vào Git.

Kết quả kiểm thử trên source thực thi: 535 Python test pass. Bản sửa live report có 65 test control liên quan pass, đưa scope hiện tại lên đầu và chỉ đếm JVM thuộc owner đã xác minh. Báo cáo service active hoặc timestamp mới không chứng minh scientific acceptance hay AI auto-resume.
