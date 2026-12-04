# Vận hành và xuất bản trên Linux — machine-1

## Kiểm tra trạng thái

```bash
statusgama
```

Lệnh hiển thị Machine ID, nhánh xuất bản `linux`, source directory, commit local và
remote, ahead/behind, source chưa xuất bản, dataset chờ upload và lý do dataset bị
chặn. Source branch đang chạy có thể giữ tên cũ; publisher dùng nhánh `linux` trong
worktree riêng, không chuyển branch của simulation.

## Push thủ công

```bash
pushgama --check
pushgama
```

Publisher lấy code, cấu hình, Native Kernel, báo cáo và metadata; tạo commit gắn
Machine ID và thời gian rồi chỉ push lên `linux`. README của nhánh này dùng bản
dành riêng cho Linux, được áp dụng lại ở mỗi lần xuất bản.

Dataset Collect đủ kiểm chứng được nén và upload qua GitHub Releases; mỗi Release
có `dataset-manifest.json` và `SHA256SUMS`. Các dataset đã có cùng định danh SHA-256
được xác minh và bỏ qua. Output/cache/môi trường ảo không được đưa vào Git history.

## Tải cập nhật

```bash
pullgama
```

Lệnh bị chặn khi GAMA/Collect đang chạy. Khi được phép, nó chỉ fast-forward vào
worktree xuất bản để xem lại nội dung tải về. Source simulation và thay đổi cục bộ
được giữ nguyên. Remote có thay đổi khác source sẽ chặn lần push tiếp theo cho đến
khi đã hòa giải nội dung; không tự merge vào `main`.

## Timer độc lập

```bash
systemctl --user status gama-publish.timer
journalctl --user -u gama-publish.service -n 30 --no-pager
```

Timer được bật để chạy mỗi hai phút và chỉ xuất bản khi phát hiện dataset mới đã
kiểm chứng. Không dùng LLM để giám sát hoặc push. Nó không restart supervisor hay
simulation và không gọi pipeline calibration/training.

## Đường dẫn trên machine-1

| Thành phần | Đường dẫn |
|---|---|
| Các lệnh toàn cục | `~/.local/bin/pushgama`, `pullgama`, `statusgama` |
| Cấu hình | `/home/tinnt/Vinuni/ops/gama-sync/config.json` |
| Worktree xuất bản | `/home/tinnt/Vinuni/outputs/gama_sync/production/publisher` |
| Receipt và Git bundle | `/home/tinnt/Vinuni/outputs/gama_sync/production/` |
| Project GAMA | `/home/tinnt/Gama_Workspace/Nha Trang CSs planning` |

[README Linux](README.md) ·
[Hướng dẫn publisher](publication-tools/ops/gama-sync/README.md) ·
[Releases](https://github.com/tinnt-310/Gama/releases).
