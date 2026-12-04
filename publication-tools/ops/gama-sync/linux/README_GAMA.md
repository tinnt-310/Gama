# Chạy GAMA trên Linux — machine-1

Nhánh `linux` lưu bản chụp project và các source nghiên cứu đã đóng băng.
Project đang làm việc trên máy này:

```bash
cd "/home/tinnt/Gama_Workspace/Nha Trang CSs planning"
```

Máy đã có GAMA Platform tại `/opt/gama-platform`. Launcher Bash của project gọi
`scripts/gama_gui.py`:

```bash
bash MO_GAMA_RANR.sh
```

Trong GAMA, mở `models/main.gaml` và chọn experiment phù hợp như **Run me**,
**Quick Preview** hoặc **Collect training data**. Cấu hình thời gian, seed và
charging system phải được kiểm tra trong preset/configuration của experiment đó.

Chiến dịch Collect 7 ngày dùng các source và cấu hình đóng băng riêng trong
`machines/machine-1/sources/`. Tổng thời lượng đăng ký là 10.800 phút: 360 phút
warm-up, 10.080 phút measurement và 360 phút drain. Các hướng dẫn/preset 72 giờ
trong tài liệu nghiên cứu lịch sử không thay thế cấu hình của chiến dịch này.

Khi một lượt Collect đang chạy, giữ nguyên source, plugin native, cấu hình và
supervisor của lượt đó. Dùng `statusgama` để xem trạng thái xuất bản; không mở thêm
worker cho cùng một lượt. `pushgama` đọc source và xuất bản qua worktree riêng.

Nếu tải từ GitHub sang một môi trường Linux mới, cần chuẩn bị GAMA, Java và môi
trường Python theo project trước khi chạy. `.venv`, output, cache và thông tin xác
thực không được đưa vào Git. Các đường dẫn tuyệt đối trong cấu hình publisher là
cấu hình của `machine-1`, cần được đối chiếu khi phục hồi sang môi trường khác.

[README Linux](README.md) · [Các lệnh Linux](README_LENH.md) ·
[Thiết lập và tham số mô hình](docs/GAMA_SETTINGS_REFERENCE_VI.md) ·
[Hướng dẫn GAMA chi tiết](docs/GAMA_RANR_RUN_GUIDE_VI.md).
