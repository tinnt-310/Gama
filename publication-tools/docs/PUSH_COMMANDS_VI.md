# Xuất bản GAMA theo hệ điều hành

Từ bất kỳ thư mục nào trên Linux:

```bash
pushgama
statusgama
pullgama
```

Repository dùng lại: https://github.com/tinnt-310/Gama (Public).
Ba nhánh: `main` giữ nguyên để tích hợp thủ công; `linux` cho `machine-1`;
`windows` cho `machine-2`. Lệnh nhận diện hệ điều hành và chỉ push nhánh tương ứng.
Không tự merge vào main, force push, đổi nhánh hoặc sửa source đang mô phỏng.

`pushgama` lấy mã đang làm việc, gồm cả file sửa/chưa commit, cấu hình, Native
Kernel, báo cáo và metadata; tạo commit trong worktree xuất bản riêng. Dataset,
cache, môi trường ảo, file tạm và thông tin xác thực bị loại khỏi Git. Lệnh kiểm
tra GitHub, remote SHA, xung đột và xác minh commit/tree sau push.

Dataset Collect chỉ được nén và công bố qua Releases khi đủ manifest/receipt
kiểm chứng, SHA-256 khớp, đã dừng ghi và quiescent ít nhất 120 giây. Asset được
chia dưới 2 GiB; tên Release chứa OS, Machine ID, hệ thống sạc, seed, Run ID và
hash định danh. Lệnh xác minh và bỏ qua dữ liệu đã upload, không ghi đè asset.

`pushgama --check` chuẩn bị commit cục bộ và dry-run, chưa push/upload.
`pullgama` chỉ fast-forward vào worktree xuất bản để xem lại cập nhật; bị chặn
khi simulation đang chạy. Cần hòa giải thay đổi remote vào source trước khi
push tiếp nếu nội dung hai bên khác nhau. `statusgama` hiển thị commit local/
remote, ahead/behind, source chưa xuất bản, dataset chờ upload và lý do bị chặn.

Cấu hình: `ops/gama-sync/config.json`.
State/receipt/worktree: `outputs/gama_sync/production/`.
Timer độc lập: `gama-publish.timer`, kiểm tra mỗi hai phút và chỉ xuất bản khi
có dataset mới đã kiểm chứng; không dùng LLM hoặc Antigravity.

[Hướng dẫn đầy đủ và bộ cài Windows](../ops/gama-sync/README.md).
Chế độ cũ `--registered` và `--source` đã được thay bằng cấu hình tường minh;
`push-gama.sh` và script Python cũ đều gọi publisher có khóa nhánh mới.
Lệnh `pushvinuni` riêng tiếp tục lưu các script/báo cáo được chọn lên Vinuni;
không trộn thay đổi ROS chưa được chọn vào commit đó.
