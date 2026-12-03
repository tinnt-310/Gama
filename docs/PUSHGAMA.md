# Hai lệnh đồng bộ GitHub

Chạy từ thư mục bất kỳ:

```bash
pushgama
pushvinuni
```

`/home/tinnt/.local/bin/pushgama` liên kết tới `/home/tinnt/Vinuni/pushgama`.
Tên tương thích `/home/tinnt/Vinuni/push-gama.sh` cũng gọi `pushgama` và đẩy vào
`Gama:main`; dùng `pushvinuni` khi muốn đồng bộ repository Vinuni.
Lệnh đọc `GAMA_CANONICAL_PROJECT.json` và đối chiếu với
`outputs/gama_ranr/github_sync/canonical_source.json` trong workspace Vinuni.
Source hiện hành là `/home/tinnt/Gama_Workspace/Nha Trang CSs planning`,
branch `feature/project-unified-20261202`; model chính là `models/main.gaml`.
Thiếu đăng ký hoặc hai đường dẫn không khớp sẽ báo lỗi; không quay về source cũ.

Lệnh dùng checkout tạm để merge source vào `tinnt-310/Gama:main`, cập nhật
`GAMA_STATUS.md`, `docs/work_status/snapshot.json`, manifest nội dung source và
bản hướng dẫn này ở `docs/PUSHGAMA.md`. Main, branch source và các ref archive
đã đăng ký được push thường trong cùng một giao dịch atomic. Không force push.
Checkout và tiến trình worker không bị thay đổi, không restart job.

Sau push, lệnh đọc lại các ref và fetch main từ GitHub, đối chiếu toàn bộ blob,
quyền file và manifest với bản chuẩn bị và source. Các file source phải khớp;
README chỉ được thêm khối liên kết trạng thái. File runtime khác do remote merge
đưa vào sẽ chặn xuất bản để kiểm tra, kể cả Git báo merge không xung đột.
SHA main có thể khác SHA source do commit xuất bản tài liệu; receipt ghi cả
`source_commit`, `local_publication_commit` và `published_main_commit`.

Lệnh chỉ đồng bộ source đã commit và đăng ký đúng SHA. Nó không tự commit mọi
thay đổi trong project đang chạy. Khi sửa source, cần kiểm tra, commit và cập nhật
đăng ký cùng bằng chứng phù hợp trước khi chạy lại; nếu chưa làm, lệnh báo lỗi và
không báo đồng bộ thành công. Publication không cấp scientific acceptance.
Đăng ký bằng chứng phải trỏ tới bản chụp bất biến, không tới log GUI còn ghi tiếp.
Nếu log đã append, chỉ phục hồi bản gốc khi bytes phục hồi khớp SHA đã đăng ký;
giữ log và receipt lịch sử, ghi riêng biên bản phục hồi, không đổi hash để bỏ lỗi.

Dataset, output, cache, môi trường Python, trace và file quá lớn bị từ chối nếu
đã lỡ được tracked, kể cả nằm trong commit chưa push rồi bị xóa ở commit sau;
`.gitignore` đơn thuần không đủ. Các GIS input trong `includes/`
và cấu hình cần thiết của model được giữ. Symlink `models/outputs` chỉ lưu đường
dẫn tương đối, không tải dữ liệu ở đích. Không xóa dữ liệu local hay viết lại lịch sử.

`pushvinuni` lưu và push các script/báo cáo RANR được chọn lên branch hiện tại của
Vinuni; giữ nguyên những thay đổi ROS và staging không thuộc phạm vi đó.

Cả hai dùng phiên đăng nhập GitHub CLI đã lưu. Không chứa token trong script và
không hỏi đăng nhập trong lúc chạy. Nếu quyền đã lưu hết hạn, lệnh báo lỗi rõ ràng;
không thể bỏ cơ chế xác thực của GitHub.

`pushgama --check` chuẩn bị merge và dry-run push trong thư mục tạm. Nó không push,
không commit ở source và không cập nhật báo cáo production. Xung đột Git, main được
bảo vệ hoặc source chưa đăng ký/dirty khiến lệnh dừng; không force-push. Lệnh chỉ
chạy khi bạn gọi, chưa cài lịch tự push định kỳ.

Receipt sau push thành công nằm ở
`outputs/gama_ranr/github_sync/last_gama_push.json`, gồm SHA trước/sau, danh sách
thay đổi và số file đã xác minh. Có thay đổi sẽ báo `SYNC COMPLETE`; nếu nội dung
đã đồng bộ thì báo `ALREADY SYNCHRONIZED`, không tạo commit rỗng. Kiểm tra đúng
nhánh tại <https://github.com/tinnt-310/Gama/tree/main>, hoặc mở URL chứa SHA được
in sau lệnh để tránh xem nhầm nhánh/cached page. Trạng thái GitHub là snapshot
tại lần push, không thay monitor live hoặc scientific acceptance trên HPC.
