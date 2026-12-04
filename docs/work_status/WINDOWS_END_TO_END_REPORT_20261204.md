# BÁO CÁO TRIỂN KHAI END-TO-END — GAMA WINDOWS (NATIVE KERNEL + GUI + HEADLESS + 7-DAY COLLECT)

- **Ngày cập nhật:** 2026-12-04 (GMT+7)
- **Repository:** https://github.com/tinnt-310/Gama (Visibility: `public`, nhánh đích: `windows`)
- **Môi trường:** Windows 64-bit (Intel Core i7-14700HX, 16 GB RAM), GAMA Platform 1.9.3, Python 3.11.16 (`.venv`), GitHub CLI `gh` v2.106.1
- **Trạng thái nhiệm vụ:** **COLLECT_RUNNING (IN PROGRESS)** — Chưa đánh dấu `MISSION_COMPLETE` do hai phiên Collect 7 ngày (`fixed_station` và `mobile_robot`, mỗi phiên 10.800 phút) đang chạy nền độc lập qua Windows Task Scheduler `\GamaCollect7D`.

---

## 1. Điều tra nguyên nhân gốc phiên Collect Windows trước dừng ở chu kỳ 2730 và 4325

| Phiên lịch sử (bảo toàn nguyên vẹn) | Chu kỳ dừng | Bằng chứng thực đo | Nguyên nhân gốc xác minh |
|---|---|---|---|
| `collect7d_fixed_station_800001_20261204_002703` | `2730 / 10800` | `launch.log`: 1.422 dòng cảnh báo `Memory is low (0 megabytes)`, **0** `OutOfMemoryError`; dừng lúc 06:56 AM | Phiên chạy trong Job Object của tiến trình nền cũ trước tối ưu `PathComputer` cache |
| `collect7d_fixed_station_800001_20261204_121016` | `4325 / 10800` | `gc.log` tại `13:56:33`: `GC(34213) Pause Young 3315M->1116M(4096M) 76.995ms` (**Live Heap chỉ 1.116 MB / 4.096 MB = 27,2%**, 0 Full GC, 0 OOM); `schtasks /Query /TN GamaCollect7D /XML` cho thấy `<StopIfGoingOnBatteries>true</StopIfGoingOnBatteries>` + cửa sổ console `cmd.exe` + `LastTaskResult = 3221225786` (`0xC000013A`, `STATUS_CONTROL_C_EXIT`) | **KHÔNG phải Java Heap OOM.** Nguyên nhân gốc là Task Scheduler mặc định bật `StopIfGoingOnBatteries=true` và chạy qua cửa sổ console tương tác → Windows gửi `CTRL_CLOSE_EVENT` (`0xC000013A`). Cảnh báo `Memory is low (0 megabytes)` (111 dòng) là lỗi hiển thị đã biết của `MemoryUtils` GAMA 1.9.3 (được miễn trừ trong `src/ranr/gama/monitoring.py`). |

**Khắc phục triệt để:**
- Chuyển supervisor vào trong repo: `scripts/windows_collect_7d_supervisor.py` + `scripts/install_collect_7d_task_windows.ps1`.
- Đăng ký `\GamaCollect7D` bằng `pythonw.exe` (ẩn cửa sổ console, miễn nhiễm `0xC000013A`), bật `AllowStartIfOnBatteries=True`, `DontStopIfGoingOnBatteries=True`, `ExecutionTimeLimit=PT0S` (không giới hạn 72 giờ), `MultipleInstances=IgnoreNew`, heap `6144 MiB` (`-XX:+UseG1GC`).
- Do GAMA 1.9.3 headless không hỗ trợ snapshot nhị phân đầy đủ RNG/heap (`Snapshot services inactive`), không phục hồi ghép nối chu kỳ 4325 mà bảo toàn nguyên vẹn 2 phiên lịch sử và chạy mới từ chu kỳ 0.

---

## 2. Chuẩn hóa kiến trúc & Tích hợp ưu điểm Linux (`seven-day-telemetry-v2`)

### A. Khôi phục kiến trúc Native Java Kernel thống nhất (GUI + Headless)
- Khôi phục toàn bộ lời gọi Native Java Kernel (`ranr_kernel_*`) trong `models/Mobility.gaml`, `models/ChargingService.gaml`, `models/ranr/{Fleet,Math,Prediction,Runtime}.gaml` và các fixture native trong `models/tests/`.
- Giữ `models/ranr/RobotEngine.gaml` làm bản đối chứng/dự phòng (không dùng cho Collect chính thức).
- Khôi phục `scripts/package_native_kernel.py`, `scripts/run_session.py`, `CAI_DAT_WINDOWS.cmd`, `CANONICAL_SOURCE.json`, `.gitattributes`.
- Đóng gói Native Kernel ngay trong repository tại `extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar` + `extensions/ranrkernel/build.json`:
  - **JAR SHA-256:** `23ce48745994e3c1903423c6882934adf69d13632896b77dec5f6f1ce0bb90a0`
  - **Build inventory SHA-256:** `71eebacaa96b5cb332b4308d6f905cefe8b54cdaf25c1f87bb707d2cb7b8ac0a`
  - **ABI xác minh khi nạp:** `RANR_KERNEL_ABI=utf8-counter-v1`

### B. Các cải tiến tích hợp chọn lọc từ Linux `machines/machine-1/sources/seven-day-telemetry-v2`
- **Đếm byte UTF-8 chính xác & chống tràn int32:** `scripts/java/RanrGamlAdditions.java`, `scripts/java/RanrKernel.java` (`ranr_kernel_utf8_bytes`), `models/ranr/Runtime.gaml` (`float ranr_message_bytes`), `models/tests/RanrCommunicationCounterTests.gaml`.
- **Telemetry robot chính xác (Kahan summation + binary64 hex):** `scripts/java/VinfastInfrastructure.java` (`synchronizeTelemetry`, `exactTelemetry`, `export_telemetry`), `scripts/java/VinfastHarness.java`, `src/ranr/gama/infrastructure.py` (`_canonical_robot_telemetry`).
- **Giao thức Collect 7 ngày chính thức:** `configs/gama/calibration_7day.json` (`360/10080/360 = 10800` phút), `src/ranr/gama/collection_coverage.py`, `src/ranr/gama/collection_payloads.py`, `src/ranr/gama/session.py` (`collect-7day-measurement-v1`, `payload_validation.json`, `measurement_validation.json`, `day_validation.json`), `src/ranr/gama/gui_collection.py`, `tests/test_seven_day_collection.py`.
- **Cô lập OSGi:** `src/ranr/gama/launcher.py` (`osgi.configuration.cascaded=false`, `osgi.sharedConfiguration.area=`, `bind_private_bundle`).

---

## 3. Bảo toàn tối ưu Windows & Hoàn thiện tương thích Windows (GUI + Headless + Python)

### A. Tối ưu Windows được bảo toàn trên nền Native Kernel
- `models/main.gaml`: `road_network <- road_network use_cache false;` (triệt tiêu cache `O(V^2)` của `PathComputer`, giảm `-55,7%` Live Heap `1.088,3 → 482,0 MB` theo `jcmd`).
- `models/ranr/Fleet.gaml`: giải phóng `ranr_activity_plan <- []` sau khi lưu JSON, xóa key khỏi `ranr_mobility_plans` sau khi gán `activity_schedule`, tra cứu `inbound_by_id` `O(1)`.
- `models/ranr/Runtime.gaml`: gộp `ranr_reconcile_physical_events` 1 lượt (120→61 lần/phút), điều kiện bảo vệ trước `ask ev`, giới hạn `ranr_route_cache <= 2048`.

### B. Sửa tương thích Windows toàn diện
- Tạo `src/ranr/gama/_compat.py` (khóa file chéo nền tảng `msvcrt.locking`/`fcntl.flock`, `kill_process_tree`, `write_windows_resource_measurement` thay `/usr/bin/time`, `fsync_dir`).
- Cập nhật `concurrency.py`, `long_collection.py`, `training.py`, `release.py`, `optimizer_smoke.py`, `rehearsal.py`, `controller.py`, `headless.py`, `validation.py`, `monitoring.py`, `training_time.py` (`owner_token`/`still_alive` qua Win32 API thay `/proc/<pid>/stat`), `fixed_step.py` (`Path.name`), `session.py` (`.as_posix()`), `launcher.py` và `native_kernel.py` (URI `file:/C:/...` không mã hóa `%20` cho Equinox, `javac -encoding UTF-8`, tự nhận `C:/Program Files/Gama`).
- **Bảo toàn GAMA 1.9.3 GUI:** Cập nhật `scripts/gama_gui.py` (dùng `-data @noDefault` tránh lỗi `InvalidPathException: Illegal char <:>` của `WorkspacePreferences` GAMA 1.9.3 trên Windows, thêm đầy đủ `--add-exports`/`--add-opens` Java 17 và nạp trực tiếp `extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar` không cần quyền Administrator) + tạo launcher một chạm `MO_GAMA_WINDOWS.cmd`.
- **Chuẩn hóa Windows GitHub Sync (`scripts/gama_github_sync.py`):** Sửa toàn bộ 3 bất nhất hợp đồng với Linux — đọc `finished_min` trong `completion.json`, miễn trừ `GAMA_KNOWN_MEMORY_WARNING` khớp `monitoring.py`, bắt buộc đủ bộ biên nhận (`verification_receipt.json`, `physical/measurement/payload/day/gateway_validation.json`, `collection_audit.json`) và chặn `communication_bytes < 0`.

---

## 4. Kết quả kiểm chứng thực tế trên Windows

| Hạng mục kiểm chứng | Kết quả | Bằng chứng |
|---|---|---|
| Biên dịch Native Java Kernel (`package_native_kernel.py`) | **PASS** | `evstation.ranrkernel_1.0.0.jar` SHA-256 `23ce4874…b90a0` |
| Biên dịch toàn bộ mô hình GAML (`validation.check_models`) | **83 / 83 COMPILE_PASS** | Cô lập OSGi, nạp `RANR_KERNEL_ABI=utf8-counter-v1` |
| Native UTF-8 & int32 overflow (`RanrCommunicationCounterTests.gaml`) | **PASS** | `RANR_COMMUNICATION_COUNTER_PASS` |
| Native Robot Recharge (`VinfastRechargeNative.gaml`) | **PASS** | `VINFAST_NATIVE_RECHARGE_PASS` |
| Native Charging Service (`VinfastServiceNative.gaml`) | **PASS** | `VINFAST_NATIVE_SERVICE_PASS` |
| GAMA 1.9.3 GUI khởi động thực tế (`scripts/gama_gui.py` / `MO_GAMA_WINDOWS.cmd`) | **PASS** | `RANR_KERNEL_ABI=utf8-counter-v1` nạp trong 45ms, OpenGL 4.6.0 active, `gui mode`, 0 lỗi `.metadata/.log` |
| Python core verification + 7-day protocol + sync tests | **115 / 115 PASS** | `test_seven_day_collection`, `test_gama_contracts`, `test_gama_unified`, `test_gama_evaluation`, `test_gama_requested_energy`, `test_gama_canonical_control`, `test_fixed_step_acceptance`, `test_gama_github_sync` |
| Headless paired smoke (`fixed_station` + `mobile_robot`, `Shortest Path`, F04 strict) | *Đang cập nhật sau `task-1367`* | `headless.run` + `validate_fitness` + `validate_native_result` + `validate_collection_payloads` |

---

## 5. Hướng dẫn tái lập & theo dõi

1. **Mở GAMA 1.9.3 GUI (có sẵn Native Java Kernel, không cần Admin):**
   - Nhấp đúp `D:\DATA\code\Gama\MO_GAMA_WINDOWS.cmd` (hoặc chạy `.venv\Scripts\python.exe scripts\gama_gui.py`), mở `models/main.gaml`.
   - *(Tùy chọn)* Nếu muốn mở trực tiếp `Gama.exe` không qua `MO_GAMA_WINDOWS.cmd`, chạy `CAI_DAT_WINDOWS.cmd "C:\Program Files\Gama"` với quyền **Run as Administrator** để cài JAR vào `C:\Program Files\Gama\dropins\`.
2. **Theo dõi Collect 7 ngày độc lập (không cần Antigravity):**
   - Trạng thái: `outputs/gama_ranr/mission_windows/{MISSION_STATE,PROGRESS,HEALTH,ERRORS,BENCHMARK}.json`
   - Nhật ký: `outputs/gama_ranr/mission_windows/supervisor.log`
   - Task Scheduler: `schtasks /Query /TN "GamaCollect7D" /FO LIST` và `schtasks /Query /TN "GamaAutoSyncWindows" /FO LIST`
3. **Đồng bộ GitHub từ bất kỳ thư mục PowerShell nào:** `statusgama`, `pushgama`, `pullgama`.
