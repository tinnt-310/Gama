# Đồng bộ toàn bộ project GAMA lên GitHub

Chạy từ thư mục bất kỳ:

```bash
pushgama
```

`pushgama` mặc định lấy **toàn bộ thư mục làm việc GAMA hiện tại**: file đã
tracked, file đã sửa, file mới chưa commit, đổi tên và xóa file. Không cần cập nhật
scientific registration hoặc tự commit source trước khi gọi.

Project mặc định được lấy từ `GAMA_CANONICAL_PROJECT.json` tại repository này (`/home/tinnt/Gama`), độc lập hoàn toàn với `/home/tinnt/Vinuni` (ROS2/robotics). Thư mục terminal đang đứng không tự thay đổi lựa chọn này. Lệnh luôn in đường dẫn source.

Nếu muốn chọn một project GAMA khác một cách tường minh:

```bash
pushgama --source "/duong/dan/project GAMA"
```

Project được chọn phải có `models/main.gaml`. Chọn checkout lịch sử sẽ lấy đúng
nội dung lịch sử của checkout đó; mặc định dùng project hiện hành phía trên.

Kiểm tra trước, chưa push:

```bash
pushgama --check
```

Lệnh chụp source vào checkout tạm, tạo commit mới và push thường lên
<https://github.com/tinnt-310/Gama/tree/main>. Những file đã xóa ở local cũng được
xóa khỏi bản xuất bản. Lịch sử main được giữ, không force push. Nếu main thay đổi
đồng thời hoặc quyền GitHub không cho phép, lệnh báo lỗi; không ghi đè lịch sử.

Source đang mở trong GAMA, HEAD, staging và job đang chạy không bị thay đổi.
Commit mới nằm trong checkout xuất bản riêng, nên `git log` tại project đang chạy
vẫn có thể hiện base commit cũ; xem SHA xuất bản được in cuối lệnh hoặc receipt.

File mới tuân theo `.gitignore`. Ngoài ra luôn loại dataset, output, cache, môi
trường Python, trace/log, metadata riêng tư (`.aws`, `.ssh`, `.codex`, `.agents`),
file từ 100 MiB, `*.egg-info`, build/dist và các thư mục kết quả monitor/replay.
Các loại này vẫn bị loại nếu lỡ tracked. GIS input trong `includes/`, cấu hình,
mã Python/GAML, test, hướng dẫn và mã mới trong `operations/` được giữ.
Symlink ra ngoài project bị từ chối; symlink `models/outputs` chỉ lưu đường dẫn,
không tải dữ liệu ở đích. Không xóa dữ liệu local, không tải môi trường máy lên.

Sau push, lệnh đọc ref main, fetch từ GitHub rồi đối chiếu toàn bộ file, quyền
file và manifest với bản chụp. Nếu source thay đổi giữa chừng, lệnh báo lỗi và
cần chạy lại để lấy bản ổn định mới nhất. Không chỉ dựa vào `Everything up-to-date`.

Bốn file quản lý xuất bản được sinh tự động: `GAMA_STATUS.md`,
`docs/PUSHGAMA.md`, `docs/work_status/snapshot.json`,
`docs/work_status/source_manifest.json`. Các file project còn lại được đồng bộ
đúng nội dung snapshot, kể cả README. Không tự chuyển source mới thành scientific
PASS, calibration/MODEL acceptance hay official training acceptance.

Receipt & state: xem `operations/gama-sync/config.json` (mặc định nằm trong `results/raw/legacy/vinuni_outputs_gama_sync/production` của workspace này). Có thay đổi sẽ báo `SYNC COMPLETE`; đã giống nhau sẽ báo `ALREADY SYNCHRONIZED` và không tạo commit rỗng.

Helper scripts nằm trực tiếp tại `/home/tinnt/Gama/{pushgama,pullgama,statusgama,push-gama.sh}` và đọc cấu hình từ `operations/gama-sync/config.json`. Repository `Gama` (`https://github.com/tinnt-310/Gama.git`) tách biệt hoàn toàn với `Vinuni` (`https://github.com/tinnt-310/Vinuni.git`).
