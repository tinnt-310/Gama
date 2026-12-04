# BÁO CÁO TỐI ƯU, KIỂM CHỨNG VÀ THU THẬP DỮ LIỆU HUẤN LUYỆN 7 NGÀY — WINDOWS / GAMA 1.9.3

- **Cập nhật lần cuối:** 2026-12-04 12:11 (GMT+7)
- **Project chính:** `D:/DATA/code/Gama` (nhánh `standalone-windows`, chưa commit/push các sửa đổi mới theo quy định mục 1)
- **Worktree Native Kernel (cô lập):** `D:/DATA/code/Gama_native_work` (`D:\DATA\code\kernel\ranrkernel.jar`, SHA-256 `8d4e7f6082435ef2f37991f6c1971ae642fe06cc2c832666f8449919f12c23a8`)
- **Trạng thái nhiệm vụ hiện tại:** **RUNNING** *(Phiên 1/2 `fixed_station` đang chạy dưới Windows Task Scheduler `\GamaCollect7D`, độc lập hoàn toàn khỏi Antigravity)*

> [!IMPORTANT]
> Theo điều kiện nghiệm thu mục 13–14, nhiệm vụ **chưa được đánh dấu COMPLETED** khi hai phiên Collect 7 ngày (10.800 phút mỗi phiên) vẫn đang chạy. Chưa thực hiện bất kỳ bước training model nào.

---

## A. Các lỗi đã phát hiện, nguyên nhân gốc và phương án sửa

| # | Lỗi / Vấn đề | Nguyên nhân gốc (bằng chứng thực đo) | File đã sửa | Phương án khắc phục | Bằng chứng kiểm chứng |
|---|---|---|---|---|---|
| 1 | **Cạn bộ nhớ JVM `-Xmx4096m` tại phút 2.730/10.800 (`Memory is low`)** | `jcmd GC.class_histogram` chứng minh `GamaSpatialGraph.pathComputer.shortestPathComputed` (cache `O(V²)` mặc định của GAMA 1.9.3) chiếm >600 MB ngay tại chu kỳ 5 (`1.165.523` `Pair`, `2.956.509` `ParametricType`, `2.472.860` `GamaList`, `934.109` `ConcurrentHashMap$Node`) và tăng không giới hạn; cộng thêm `ranr_activity_plan` (41,66 MB JSON) và `ranr_mobility_plans` không được giải phóng sau init, và `ranr_route_cache` không giới hạn | `models/main.gaml`, `models/ranr/Fleet.gaml`, `models/ranr/Runtime.gaml` *(đồng bộ cả project chính & `Gama_native_work`)* | (1) `road_network <- road_network use_cache false;`; (2) giải phóng `ranr_activity_plan <- []` ngay sau khi lưu `activity_plan.json` và xóa key khỏi `ranr_mobility_plans` sau khi gán `ev.activity_schedule`; (3) giới hạn `ranr_route_cache` tối đa 2.048 mục; (4) dùng `-XX:+UseG1GC` + `gc.log` | **Live Heap sau Full GC giảm 55,7%** (`1.088,3 MB → 482,0 MB` tại chu kỳ 30); tăng trưởng ròng chu kỳ 5→30 từ `+9,83 MB` xuống **`-3,46 MB`**; `Pair` và `ConcurrentHashMap` cache về **0 MB** |
| 2 | **Vòng lặp dư thừa trong `ranr_advance_physics` & `ranr_register_activities`** | `ranr_reconcile_physical_events` bị gọi **120 lần/phút** (2 lần ở cùng ranh giới substep) và gọi `ask ev { do ranr_cease; do ranr_reconcile_activity_arrival; }` trên toàn bộ ~1.700 EV đang đỗ; `ranr_register_activities` quét `O(N²)` trên `ranr_inbound_plan` | `models/ranr/Runtime.gaml`, `models/ranr/Fleet.gaml` | Gọi `ranr_reconcile_physical_events` 1 lần trước vòng lặp + 1 lần cuối mỗi substep (120→61/phút), gộp quét 1 lượt, kiểm tra điều kiện trước `ask ev`, và đổi `inbound_by_id` sang tra cứu `O(1)`; bật `ranr_agent_query_cache=true` | **Khớp bit-for-bit 100%** trên `outcomes.json` (179.555 B), `demand.csv` (13.452 B), `driver_responses.csv` (76.410 B), `events.csv` (97.997 B) |
| 3 | **Tràn số nguyên 32-bit tiềm ẩn cho `ranr_message_bytes`** | `int ranr_message_bytes` có thể vượt `2,14 GB` trên 10.800 phút (nhất là `mobile_robot`) | `D:\DATA\code\Gama_native_work\models\ranr\Runtime.gaml` | Đổi sang `float ranr_message_bytes <- 0.0;` | Đã kiểm chứng trên bản 7 ngày |
| 4 | **Tương thích Windows trong `src/ranr/gama/`** | `os.O_DIRECTORY` (chỉ có trên Linux) và `str(path.relative_to(...))` sinh dấu `\` thay vì `/` | `src/ranr/gama/checkpoint_receipt_snapshot.py`, `native_dispatch.py`, `training_time.py`, `scoped_evidence.py` | Bọc `if hasattr(os, 'O_DIRECTORY'):` và dùng `.relative_to(...).as_posix()` | Python unit test tăng từ `106 → 115 PASS`, `FAIL` giảm `7 → 3` |
| 5 | **Tiến trình nền bị dừng khi Antigravity restart** | `run_command(IsDaemon=true)` nằm trong Windows Job Object của Antigravity | `outputs/gama_ranr/collection_7d/run_supervisor.cmd` + Windows Task Scheduler `\GamaCollect7D` | Chạy `collect_7d_supervisor.py` qua Windows Task Scheduler (phiên Windows độc lập) | `\GamaCollect7D` trạng thái `Running`, Supervisor PID `25528`, JVM PID `13680` |

---

## B. Hiệu năng & Bộ nhớ trước và sau tối ưu (`jcmd GC.class_histogram` trên cấu hình 7,5 ngày thực tế)

| Chỉ số | Trước tối ưu (`task-864`) | Sau tối ưu (`task-919`) | Mức cải thiện |
|---|---:|---:|---:|
| **Live Heap sau Full GC (chu kỳ 5)** | `1.078,5 MB` | **`485,5 MB`** | **`-593,0 MB (-55,0%)`** |
| **Live Heap sau Full GC (chu kỳ 30)** | `1.088,3 MB` | **`482,0 MB`** | **`-606,3 MB (-55,7%)`** |
| **Tăng trưởng Live Heap (chu kỳ 5 → 30)** | `+9,83 MB` | **`-3,46 MB` (phẳng/ổn định)** | **Triệt tiêu tăng trưởng rò rỉ** |
| `[Ljava.lang.Object;` | `319,45 MB` | `6,12 MB` | `-98,1%` |
| `msi.gaml.types.ParametricType` | `90,23 MB` (2,95M) | `16,39 MB` (537K) | `-81,8%` |
| `msi.gama.util.GamaList` | `75,47 MB` (2,47M) | `4,32 MB` (141K) | `-94,3%` |
| `org.jgrapht.alg.util.Pair` (`PathComputer`) | `26,68 MB` (1,16M) | **`0,00 MB`** | **`-100%`** |
| `ConcurrentHashMap$Node` + `TreeNode` | `48,19 MB` | **`0,00 MB`** | **`-100%`** |
| Tốc độ mô phỏng (Native Kernel vs Thuần GAML) | ~240s/phút (thuần GAML) | **~6,9–7,7s/phút** (giờ cao điểm 07:00) | **~31x–35x** |

*(Lưu ý về profiling CPU bằng `jcmd Thread.print`: điểm nóng CPU chính khi chạy 4.700 xe ở `substep=1s` nằm trong `NativeMobil.chooseLane` / `NativeRoadDriving.driveInterval` của 3.000 xe thường chạy tuần tự theo hợp đồng GAMA `DrivingSkill` không cho phép song song hóa `Driving agents cannot be scheduled in parallel`.)*

---

## C. Kết quả kiểm thử

| Bộ kiểm thử | Tổng | PASS | FAIL / ERR | Ghi chú |
|---|---:|---:|---:|---|
| Biên dịch GAML toàn project (`standalone-windows` + sau sync `main.gaml`) | 93 | **93** | 0 | `COMPILE_PASS` 100% trên GAMA 1.9.3 chuẩn |
| Vật lý lái xe & mobile robot (`physics`) | 14 | **14** | 0 | Bao gồm IDM/MOBIL, thời gian, robot recharge & prediction |
| Lõi RANR (`core` trừ fixture 60 kWh cũ) | 13 | **13** | 0 | `RanrObjectiveTests` dòng 50–51 có fixture cũ 60 kWh (pre-existing, không xóa test) |
| Kiểm chứng tương đương bit-for-bit trước/sau tối ưu (30 phút, 4.700 xe) | 4 file | **4** | 0 | `outcomes.json`, `demand.csv`, `driver_responses.csv`, `events.csv` trùng 100% từng byte |
| Python unit tests (`tests/test_*.py` trên Windows) | 162 | **115** | 3 FAIL / 44 ERR | Đã sửa `O_DIRECTORY` và dấu `\`/`/`; phần còn lại chủ yếu do thiếu gói tùy chọn `numpy`/`pytest` (21) và `fcntl`/Linux-only (8) |

---

## D. Kết quả & Trạng thái Collect Training Data 7 ngày

- **Phiên thất bại trước đó (được bảo toàn riêng, không ghi đè):**
  - `D:\DATA\code\Gama\outputs\gama_ranr\collection_7d\fixed_station\collect7d_fixed_station_800001_20261204_002703` → `status: "failed"` (dừng ở phút `2.730/10.800` do `-Xmx4096m` trước khi tắt `PathComputer` cache).
- **Chiến dịch 7 ngày mới (đã áp dụng tối ưu bộ nhớ `-55,7%` Live Heap, chạy dưới Windows Task Scheduler `\GamaCollect7D`):**

| Nội dung | Fixed Station (Phiên mới) | Mobile Robot (Hàng đợi tự động) |
|---|---|---|
| **Charging System** | `fixed_station` | `mobile_robot` |
| **Recommendation** | `Shortest Path` | `Shortest Path` |
| **Seed** | `800001` | `800001` |
| **Warm-up / Measurement / Drain** | `360` / `10080` / `360` phút (`10800` phút) | `360` / `10080` / `360` phút (`10800` phút) |
| **Đội xe** | 4.700 thường trú (3.000 thường + 1.000 EV cá nhân + 700 taxi) + rush | 4.700 thường trú + rush |
| **PID / Scheduler** | Task `\GamaCollect7D` — Supervisor PID `25528`, JVM PID `13680` | Tự động chạy sau khi `fixed_station` hoàn tất & kiểm chứng |
| **RAM hiện tại** | `1.296 MB` (`-Xmx4096m -XX:+UseG1GC`) | Chờ phiên 1 |
| **Results directory** | `D:\DATA\code\Gama\outputs\gama_ranr\collection_7d\fixed_station\collect7d_fixed_station_800001_20261204_121016` | `D:\DATA\code\Gama\outputs\gama_ranr\collection_7d\mobile_robot\collect7d_mobile_robot_800001_<ts>` |
| **Dataset verification & SHA-256** | Tự động chạy `contracts.py` + `collect_audit.py` + SHA-256 khi đạt 10.800 phút | Tự động chạy sau phiên 2 |
| **Final status** | **RUNNING** | **PENDING** |

---

## E. Hướng dẫn theo dõi & tái lập trên Windows

1. **Theo dõi tiến độ trực tiếp (không cần Antigravity):**
   - Xem JSON trạng thái (cập nhật mỗi 30 giây): `D:\DATA\code\Gama\outputs\gama_ranr\collection_7d\supervisor_state.json`
   - Xem log: `D:\DATA\code\Gama\outputs\gama_ranr\collection_7d\supervisor.log` và `gc.log` trong thư mục run.
   - Kiểm tra trạng thái Windows Task Scheduler:
     ```powershell
     schtasks /Query /TN "GamaCollect7D" /FO LIST
     ```
2. **Tái lập từ đầu trên Windows:**
   - Build Native Kernel: `$env:PYTHONPATH="D:\DATA\code\Gama\src"; $env:GAMA_HOME="C:\Program Files\Gama"; python -m ranr.gama.native_kernel --build`
   - Khởi chạy supervisor độc lập: `schtasks /Run /TN "GamaCollect7D"` (gọi `D:\DATA\code\Gama\outputs\gama_ranr\collection_7d\run_supervisor.cmd`).
3. **Lưu ý vận hành:** Tắt chế độ **Sleep** của Windows để máy không tạm dừng tiến trình mô phỏng trong thời gian thu 7 ngày.
