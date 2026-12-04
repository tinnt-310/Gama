# GAMA / RANR-AW — Linux · machine-1

Đây là nhánh **`linux`**, dành cho máy Linux `machine-1`. Mã nguồn, cấu hình,
Native Kernel, báo cáo và metadata của máy này được xuất bản tại đây.
`main` dành cho tích hợp chính thức; máy Windows sử dụng nhánh `windows` riêng.

## Các lệnh trên máy Linux

Các lệnh đã được cài trong Bash, dùng từ bất kỳ thư mục nào:

```bash
statusgama          # Trạng thái source, commit local/remote và dataset
pushgama            # Commit/push lên linux và xuất bản dataset hợp lệ
pushgama --check    # Chuẩn bị commit và dry-run, chưa push/upload
pullgama            # Tải fast-forward vào worktree xuất bản khi simulation đã dừng
```

`pushgama` giữ nguyên branch, index và source của simulation; commit được tạo trong
worktree xuất bản riêng. `pullgama` bị chặn khi GAMA/Collect đang chạy. Nếu remote
có thay đổi khác source, cần đối chiếu và hòa giải trước khi push tiếp.

## Mã nguồn và bằng chứng trên nhánh này

| Đường dẫn | Nội dung |
|---|---|
| `models/`, `src/`, `scripts/`, `configs/`, `includes/` | Bản chụp project GAMA đang làm việc, gồm thay đổi chưa commit |
| `scripts/java/`, `extensions/ranrkernel/` | Source Java và plugin Native Kernel của project |
| `machines/machine-1/sources/seven-day-original/` | Source đóng băng của đợt Collect 7 ngày ban đầu |
| `machines/machine-1/sources/seven-day-telemetry-v2/` | Source đóng băng của lượt phục hồi telemetry |
| `machines/machine-1/kernels/` | Các bản build Native Kernel tương ứng |
| `machines/machine-1/reports/` | Báo cáo, kế hoạch và bằng chứng kiểm định trên Linux |
| `docs/publication/` | Định danh source, SHA-256, danh mục dataset và lịch sử lưu trữ nhánh |
| `publication-tools/` | Publisher, cấu hình và tài liệu vận hành |

Thư mục project gốc trên máy này là
`/home/tinnt/Gama_Workspace/Nha Trang CSs planning`.
Source đóng băng của từng lượt Collect được giữ riêng; không lấy README hay preset
GUI của project gốc làm bằng chứng về cấu hình của một lượt nghiên cứu.

## Collect và dataset

Đợt Collect 7 ngày được đăng ký cho `fixed_station` và `mobile_robot`, seed `800001`:
warm-up 360 phút, measurement 10.080 phút, drain 360 phút; world timestep 60 giây,
physical substep 1 giây và recommendation **Shortest Path**. Đây là cấu hình của
chiến dịch đã đăng ký, không phải tuyên bố rằng mọi preset GUI đều mặc định 7 ngày.

Dataset lớn nằm trong [GitHub Releases](https://github.com/tinnt-310/Gama/releases).
Tên Release chứa `linux`, `machine-1`, charging system, seed, Run ID và hash định danh.
Chỉ dataset hoàn tất, đủ receipt kiểm chứng, khớp SHA-256 và đã dừng ghi mới được
upload. Asset được chia dưới 2 GiB; dữ liệu trùng hash không được upload lại.

Xem [danh mục dataset đã xuất bản](docs/publication/datasets.json).
Dataset verification không đồng nghĩa với scientific acceptance, calibration hay
training acceptance. Lệnh xuất bản không khởi chạy calibration hoặc training.

## Tự động xuất bản

`gama-publish.timer` kiểm tra mỗi hai phút và xuất bản khi có dataset mới đã kiểm
chứng. Timer chạy Python trực tiếp, độc lập với Antigravity và không dùng LLM.

```bash
systemctl --user status gama-publish.timer
journalctl --user -u gama-publish.service -n 30 --no-pager
```

[Chạy GAMA trên Linux](README_GAMA.md) ·
[Các lệnh vận hành Linux](README_LENH.md) ·
[Chi tiết publisher](publication-tools/ops/gama-sync/README.md) ·
[Biên bản nghiệm thu](publication-tools/ops/gama-sync/ACCEPTANCE.json).
