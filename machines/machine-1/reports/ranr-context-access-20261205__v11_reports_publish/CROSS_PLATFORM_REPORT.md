# BÁO CÁO TÍNH TƯƠNG THÍCH ĐA NỀN TẢNG LINUX / WINDOWS (`CROSS_PLATFORM_REPORT.md`)

## 1. Đồng nhất mô hình khoa học
- Windows và Linux sử dụng **cùng một canonical source**, cùng GAML (`models/`), cùng Native Java (`scripts/java/` + portable JAR `extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar`), cùng Python (`src/ranr/`), cùng GIS/OSM (`includes/`) và cùng cấu hình (`configs/gama/`).
- Các điểm khác biệt kỹ thuật trước đây trên Windows đã được sửa triệt để trong V10–V11 và có unit test bảo vệ:
  1. `P0_WINDOWS_PRECOLLECT_POSIX_PATH` (`precollect.py`, `paths.py`): Chuẩn hóa khóa đường dẫn dạng POSIX (`as_posix()`) và ép `encoding='utf-8'` khi đọc/ghi manifest SHA-256 trên Windows.
  2. `P0_WINDOWS_HEADLESS_LAUNCHER` (`launcher.py`): Dùng `_jdk_tool()` hỗ trợ `java.exe`/`javac.exe`/`jar.exe` và `_file_uri_prefix()` (`Path.as_uri()`) để sinh URI hợp lệ cho Equinox `bundles.info` và `config.ini` trên cả Windows lẫn Linux.
  3. `CAI_DAT_WINDOWS.cmd`: Giữ đúng kết thúc dòng CRLF qua `.gitattributes`.

## 2. Trạng thái thực thi thực tế
- **Linux GAMA 1.9.3 Headless & Native Kernel**: **`VERIFIED / PASS`** (đã biên dịch `models/main.gaml` sạch lỗi, chạy `7/7` VinFast native fixtures PASS, chạy `670+` pytest PASS, chạy paired pilot và Collect 7 ngày thực tế).
- **Windows GUI / Windows Headless trên máy Windows thật**: **`NOT_EXECUTED`** (host hiện tại là Ubuntu 22.04 Linux; không giả mạo kết quả chạy trên máy Windows; đã cung cấp runbook kiểm chứng `orchestrator_v3/v10/WINDOWS_VERIFICATION_RUNBOOK.md` và script `verify_windows_parity.ps1`).
