# BÁO CÁO KỸ THUẬT CHI TIẾT — GAMA/RANR-AW: TIẾP QUẢN, KIỂM CHỨNG, CANONICAL FREEZE VÀ COLLECT 7 NGÀY

- **Thời điểm cập nhật**: `2026-12-06T23:05:00+07:00`
- **Trạng thái tổng thể**: **`RUNNING`** *(Tất cả 13 gate kỹ thuật G0–G12 đã `VERIFIED`, đã đóng băng canonical, và supervisor `systemd --user` đang chạy thực tế 6 episode Collect 7 ngày; chưa ghi `COMPLETE` vì Collect đang thực thi)*
- **Workspace nghiên cứu**: `/home/tinnt/Vinuni/research/ranr-context-access-20261205`
- **Worktree canonical đang dùng**: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/source-canonical`
- **Nhánh / Commit canonical**: `research/canonical-collect-freeze-20261206` / `a6b0d9ef71b969bc355b6586397c6ad5bf72194d`
- **Commit khoa học nền (bất biến, 0 thay đổi vật lý/GIS/Java/GAML)**: `2f961b8422a5eaea9e59ce02751b4443815dcd88` (`source-telemetry`)
- **Source Provenance SHA256**: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`
- **Canonical Manifest SHA256**: `482b068cbd5e2524aa20db46100c1fc943c1d0c11999d09a4e57a9318de602db`
- **Ranh giới nhiệm vụ**: **Chưa BUILD calibration chính thức, chưa training RANR-AW, chưa tối ưu siêu tham số, chưa đánh giá held-out.**

---

## 1. Tóm tắt điều hành (Executive Summary)

Sau khi tiếp quản trực tiếp từ mốc bàn giao của Codex (`2026-12-05T23:37:50+07:00`), toàn bộ bằng chứng kiểm chứng, tiến trình, git worktree, source code và artifact thực tế đã được kiểm tra lại hoàn toàn:

1. **Hoàn tất trọn vẹn chuỗi kiểm chứng tồn đọng từ Codex**:
   - Toàn bộ 4 lượt full-fleet 730 phút của `source-way-state` (`9670d3d`, 2 chế độ × cache ON/OFF) đã hoàn tất lúc `2026-12-06T00:23+07:00`, chứng minh **khớp byte tuyệt đối** giữa cache ON và cache OFF (29/29 file cho `fixed_station`, 31/31 file cho `mobile_robot`) với mức tăng tốc **2,57×** (`fixed_station`) và **2,16×** (`mobile_robot`).
   - Toàn bộ kiểm chứng **Station Portal Sensitivity** cho 11 trạm trên nhánh thay thế (`source-way-sensitivity`, `40e0b0c`) đã hoàn tất lúc `2026-12-06T00:24+07:00` (121/121 cặp trạm khả thi, sai số oracle tối đa `1.76×10⁻⁷ m`, độ lệch tối đa giữa 2 phương án portal là `559.17 m`).
   - Toàn bộ 2 lượt full-fleet 730 phút của `source-telemetry` (`2f961b8`, fixed & robot, cache ON) + consumer thực đã hoàn tất và PASS lúc `2026-12-06T00:53+07:00` (`PASS_BOUNDED_NATIVE_AND_RAW_CONSUMER_SCOPE`), xác nhận 5 trường telemetry mới đúng kiểu dữ liệu và không gây can nhiễu vật lý (28/28 và 30/30 file vật lý/event khớp byte với `9670d3d`, 6/6 artifact ngoại sinh khớp byte giữa 2 chế độ).
2. **Kiểm tra độc lập bổ sung sau tiếp quản**:
   - Chạy toàn bộ bộ test Python `tests/` trên `source-telemetry` (`2f961b8`): **665 passed, 0 failed** (9 test fail nằm ở thư mục legacy `operations/mc_*_20261023`, không thuộc đường kiểm thử hiện hành).
   - Kiểm tra toàn bộ caller định tuyến trong mã GAML production (`main.gaml`, `Mobility.gaml`, `ChargingService.gaml`, `Fleet.gaml`, `Runtime.gaml`): 100% caller vật lý đi qua `ranr_kernel_route` khi `ranr_motorcar_routing = true`.
   - Kiểm tra an toàn bộ nhớ dài hạn của `ranr_agent_query_cache` trong `Fleet.gaml`: chỉ giữ 2 danh sách bị vô hiệu hóa theo `ranr_fleet_generation` ở mọi điểm tạo/xóa xe, không rò rỉ bộ nhớ và không trả dữ liệu cũ qua 7 ngày.
   - Kiểm tra GAMA Platform 1.9.3 Linux: cả 4/4 experiment (`Run me`, `Collect training data`, `Quick Preview`, `Scientific Evaluation`) bind XML thành công; thực thi trực tiếp `Quick Preview` PASS (`PREVIEW_PASS: complete Quick Preview`).
3. **Canonical Freeze (G0–G12 đều `VERIFIED`)**:
   - Tạo worktree riêng `source-canonical` trên nhánh `research/canonical-collect-freeze-20261206` từ đúng `2f961b8`.
   - Đóng gói 9 hồ sơ bằng chứng JSON trong `source-canonical/evidence/canonical_20261206/`, niêm phong 308 `scientific_source_hashes` trong `configs/gama/station_access_review.json` (`ready_for_official_collect: true`) để cổng kiểm định gốc `require_collect_readiness()` PASS thực sự, cập nhật `tests/test_precollect.py` (86/86 test liên quan PASS), và commit thành `a6b0d9ef71b969bc355b6586397c6ad5bf72194d`. **0 byte thay đổi trên mã `.gaml`, `.java`, `.jar`, GIS hay `src/ranr/*.py`.**
4. **Triển khai Collect 7 ngày tự động & bền vững (`systemd --user`, `Linger=yes`)**:
   - Đã khởi chạy service `ranr-canonical-collect-v9.service` (PID `676996`) điều phối tuần tự/song song động theo RAM/disk cho đủ **6 episode** (`fixed_station` và `mobile_robot` × 3 seed `800001`, `800002`, `800003`).
   - **Tại mốc `2026-12-06T23:04:29+07:00`** (sau 2 giờ 08 phút thực thi):
     - `run_01_fixed_station_seed800001` đã đạt **51,65%** (`cycle = 5.578 / 10.800`, 3 ngày hoàn chỉnh = 33 dòng `daily_statistics.csv`, 6.590 requests, 6.358 contexts, 12.541 snapshots, RSS `3.69 GiB`, dung lượng thư mục `222.49 MiB`).
     - Đặc biệt: **`cs_5` đã thực sự hoạt động bình thường** (tích lũy `3.249,33 kWh` điện lưới tính đến hết Ngày 3, thay vì `0 kWh` như trên graph cũ), và `calibration_contexts.csv` đang ghi nhận thực tế **2.776 context có `route_turn_prefix`** cùng **16 context có `route_via_relations`** đang kích hoạt!

---

## 2. Kiểm tra hiện trạng tiếp quản: Git, Worktree và Tiến trình Host

### 2.1. Toàn bộ Git Worktree & Nhánh bảo toàn

Không xóa hoặc ghi đè bất kỳ worktree/nhánh nghiên cứu nào trước đó; toàn bộ lịch sử được giữ nguyên vẹn:

| Worktree | Nhánh | Commit | Vai trò & Trạng thái |
|---|---|---|---|
| `source-canonical` *(mới tạo)* | `research/canonical-collect-freeze-20261206` | `a6b0d9e` | **Canonical freeze đang dùng cho Collect 7 ngày** (`clean`, bất biến trong khi chạy) |
| `source-telemetry` | `research/persistent-context-telemetry-20261205` | `2f961b8` | Source kế nhiệm từ Codex (bảo toàn nguyên vẹn, bất biến) |
| `source-way-state` | `research/persistent-via-state-20261205` | `9670d3d` | Source kiểm chứng vật lý/cache V7 (bảo toàn nguyên vẹn) |
| `source-way-sensitivity` | `research/persistent-access-sensitivity-20261205` | `40e0b0c` | Source kiểm chứng portal thay thế 11 trạm |
| `source-next` | `research/complete-context-callers-20261205` | `e0277b5` | Source hoàn thiện caller & build isolation trước đó |
| `source` / `source-sensitivity` | `research/contextual-access-20261205` | `b36f112` | Source khôi phục OSM motorcar ban đầu |
| Các worktree `20261203` / `20261204` | `seven-day-collect`, `collect-repair`, `postcollect-audit` | `e2f31f9`–`59042a2` | Thế hệ lịch sử (giữ nguyên làm đối chiếu, không relabel thành canonical) |

### 2.2. Kiểm toán tiến trình trên máy Ubuntu 22.04

- **Tiến trình Codex trước đó** (PIDs `2502974`, `2502981`, `2503260`, `2535691`, `2535886`, `2549703`): Đều đã kết thúc hoàn toàn với exit code `0` từ `00:23`–`00:53` ngày `2026-12-06`, để lại đủ receipt và log xác nhận. Không còn tiến trình treo hay mồ côi.
- **Tiến trình hệ thống/nghiên cứu khác được bảo toàn tuyệt đối (KHÔNG chạm vào)**:
  - GAMA GUI PID `855603` (khởi chạy từ Thu Dec 3 12:05, RSS `2.06 GiB`).
  - Tiến trình legacy từ Dec 1 (`1447368`, `3336318` trong `event_recovery_20261110`).
- **Tài nguyên host thực đo (`2026-12-06T23:04+07:00`)**:
  - CPU: **32 cores**, load trung bình nhẹ (~1 core đang dùng cho JVM Collect).
  - RAM: `30 GiB` tổng, **`17.12 GiB` available** khi JVM Run 01 đang dùng `3.69 GiB` RSS (trước khi chạy là `20.0 GiB` available).
  - Disk NVMe (`/home/tinnt/Vinuni` & `/tmp`): **`591.9 GiB` trống** (32% đã dùng) so với ước tính chỉ ~`10.5 GiB` cho toàn bộ 6 episode 7 ngày.

---

## 3. Kiểm chứng GIS, Mạng giao thông OSM, `cs_5` và Portal Sensitivity

### 3.1. Thông số Graph & Phủ dữ liệu OSM thực tế (`VERIFIED`)

Đối chiếu trực tiếp từ `CURRENT_NETWORK_COMPILATION.json`, `RAW_OSM_COVERAGE.json`, và `v7_graph/RAW_ROUTE_COMPARISON.json`:

| Chỉ số | Giá trị kiểm chứng | Ghi chú / Phạm vi |
|---|---:|---|
| Tổng OSM ways trong snapshot | **16.063** | `includes/osm_snapshot_20261205.json.gz` (SHA256 `a351aafa...`) |
| Ways được đưa vào mạng ô tô (`ordinary_motorcar_road`) | **13.194** | Loại bảo thủ: 140 `explicit_denial`, 2.146 phi-ô-tô, 522 `context_not_granted` (private/destination/permit), 2 `conditional`, 21 `unregistered_clearance`, 38 `not_operational` |
| Relations turn-restriction trong raw OSM | **44** | **43** relation hợp lệ kiểm chứng bởi oracle độc lập; **1** relation malformed (`18255797`, thiếu role from/to/via) tách riêng thành giả định mô phỏng không đảo chiều cùng way (`INFERRED`) |
| Barriers | **253** | `includes/osm_barriers_20261205.json.gz` (SHA256 `d1118e03...`): 37 gate có tag phù hợp giả định mở (`ASSUMED`), 216 barrier đóng |
| Directed arcs trong Native graph | **52.922** | Khớp 211.265 đoạn gốc có hướng / 211.279 đoạn con sau chia nút |
| Junctions (nodes) | **22.929** | `includes/roads_motorcar_20261205.shp` (SHA256 `e94bd1ff...`) |
| Sai số tọa độ nguồn tối đa | **1,99 × 10⁻⁹ m** | Chuyển đổi UTM/EPSG và GAMA native projection nhất quán |
| Số trạm sạc & cặp trạm khả thi | **11 trạm / 121 cặp** | 100% cặp trạm liên thông hai chiều trong lõi công cộng có hướng |
| Sai số khoảng cách Native vs Oracle độc lập | **1,79 × 10⁻⁷ m** | Oracle đọc trực tiếp raw OSM, chạy explicit-relation Dijkstra độc lập |
| Trạng thái sửa GIS gốc / bịa đường driveway | **KHÔNG** (`original_GIS_modified = false`, `no_invented_public_connector = true`) | Giữ nguyên toàn bộ shapefile gốc và GPS gốc của 11 trạm |

### 3.2. Kiểm toán 11 trạm sạc, `cs_5` và Portal Sensitivity (`VERIFIED` static route scope)

- **`cs_5` — Bãi xe Minh Anh** (GPS gốc giữ nguyên: `Lon 109.127609`, `Lat 12.257361`):
  - Trên graph cũ (`20261203`), node gắn gần nhất (`6482`) nằm trên way one-way không có cung đi vào, khiến `cs_5` không thể tiếp cận từ 10 trạm còn lại.
  - Ở phiên bản canonical, service boundary đặt trên OSM way `196896044` phía tây, cách tọa độ GPS `5,42655 m`, giữ nguyên GPS gốc và không tạo đường driveway nhân tạo. Phân loại: **`INFERRED` / `ASSUMED`** (không tuyên bố là chứng nhận lối vào pháp lý ngoài thực địa).
- **Rà soát dữ liệu Nha Trang cục bộ** (`DOWNLOADS_INVENTORY.json`): 164 file đã kiểm tra, 157 file GIS trùng byte với input gốc, không có lớp dữ liệu entrance hoặc ảnh vệ tinh pháp lý độc lập.
- **Native Portal Sensitivity cho cả 11 trạm** (`STATION_PORTAL_SENSITIVITY.json`, `v7_sensitivity/RAW_ROUTE_COMPARISON.json` trên commit `40e0b0c`):
  - Phương án portal thay thế đã đăng ký trước cho cả 11 trạm đều đạt **121/121 cặp trạm liên thông**, 311 trace / 77 rejection khớp oracle độc lập với sai số tối đa **`1,76 × 10⁻⁷ m`**.
  - Chênh lệch khoảng cách tĩnh lớn nhất giữa nominal portal và alternative portal là **`559,17 m`** (tuyến `cs_10 → cs_3`: `8.514,91 m` vs `7.955,75 m`; các tuyến qua `cs_5` chênh `175–535 m`).
  - Lựa chọn portal hoàn toàn theo quy tắc hình học gần nhất trên lõi công cộng bên phải chiều xe chạy, **không** chọn theo chỉ số fitness. So sánh route tĩnh không tự suy thành so sánh causal toàn episode.

---

## 4. Kiểm chứng Routing Engine, Persistent Via-Way State và toàn bộ Caller

### 4.1. Sửa lỗi mất ngữ cảnh Turn Restriction khi đảo chiều/dừng trong Via-Way (`VERIFIED`)

- **Lỗi lịch sử**: Khớp hậu tố edge-prefix làm mất trạng thái turn restriction khi xe đảo chiều hoặc dừng trong via-way (28 witness xác nhận bypass thực tế trên bản đồ Nha Trang; `VIA_LOOP_BYPASS_WITNESS.json`).
- **Cơ chế đã kiểm chứng (`RanrKernel.java` lớp `MotorcarRouting`, kế thừa nguyên vẹn ở `a6b0d9e`)**:
  - Biểu diễn trạng thái `(incoming_arc, BigInteger pending_via_relations)` trong `MotorcarRouting.Engine`.
  - Lưu trữ `HISTORY` (`ranr_motorcar_turn_state_v2`) trên từng agent xe xuyên suốt các thao tác dừng tại endpoint, đảo chiều trong via-way và đổi mục tiêu (`completed()` cập nhật state khi xe hoàn thành arc và ném `GamaRuntimeException` kèm đặt `ranr_failed = true` nếu có bất kỳ chuyển động trái phép nào).
  - **Bằng chứng Native**: 311 trace (77 ca từ chối đúng) + 121 tuyến liên trạm khớp 100% oracle độc lập (`v7_graph/RAW_ROUTE_COMPARISON.json`); witness `FleetExitV7.json` xác nhận xe dừng trong via-way vẫn giữ `pending_after_physical_via_stop = ["1"]`, từ chối lối ra trái phép (`wrong_exit_after_via = -1.0`, `installed_bad_exit = false`) và đi đúng lối ra hợp lệ (`10.0 m`).

### 4.2. Kiểm toán toàn bộ Caller định tuyến trong mã GAML Production (`VERIFIED`)

Rà soát toàn bộ lời gọi `compute_path`, `path_between`, `goto`, `ranr_compute_path`, `ranr_road_path`, `ranr_kernel_route` trên `source-canonical/models/`:

| File GAML | Caller vật lý / chức năng | Cơ chế định tuyến khi `ranr_motorcar_routing = true` |
|---|---|---|
| `models/main.gaml:415` | Cấu hình graph ban đầu | `ranr_kernel_route(["op"::"configure", ...])` |
| `models/Mobility.gaml:23,112` | Wrapper `ranr_road_path`, `ranr_compute_path` | `ranr_kernel_route("query_one")` / `ranr_kernel_route("install")` (nhánh `path_between`/`compute_path` chỉ chạy khi `!ranr_motorcar_routing`) |
| `models/Mobility.gaml:204–292` | Di chuyển xe thường, EV cá nhân, taxi, về nhà | 100% gọi `ranr_compute_path` |
| `models/ChargingService.gaml:629,808` | Di chuyển tới trạm sạc & tiếp tục hành trình sau sạc | 100% gọi `ranr_compute_path` |
| `models/ranr/Fleet.gaml:77–94,291,303,337,392,651` | Gateway validation, rush inbound spawn/exit, ước lượng năng lượng taxi (có truyền `ev`), lập kế hoạch hoạt động (gắn nhãn rõ `constrained_empty_history_planning_lower_bound`) | 100% gọi `ranr_road_path` / `ranr_compute_path` |
| `models/ranr/Runtime.gaml:387,531,538` | `station_reachability.json`, tạo khóa context (`op="key"`), truy vấn 11 trạm (`op="query"`) | 100% gọi `ranr_kernel_route` (nhánh `path_between` chỉ ở fallback `!ranr_motorcar_routing`) |

**Kết luận**: Không còn bất kỳ caller vật lý nào bỏ qua context-aware Native planner.

---

## 5. Kiểm chứng Telemetry Schema, Consumer thực và Sub-day Validator

### 5.1. Chính xác 5 trường Telemetry mới (`commit 811ec64`, bảo toàn ở `a6b0d9e`)

Trong `models/ranr/Runtime.gaml:673`, 5 trường sau được đưa trực tiếp vào map literal khi ghi `calibration_contexts.csv` (tránh lỗi GAML tự ép scalar thành list khi gán key sau khởi tạo):

1. `routing_context_schema`: `string` = `"persistent-turn-context-v1"`
2. `route_turn_prefix`: `list<int>` (các arc ID liên quan không âm)
3. `route_via_relations`: `list<string>` (các OSM via-relation ID đang kích hoạt, không trùng lặp)
4. `origin_speed_mps`: `float` (scalar hữu hạn `≥ 0.0`, m/s)
5. `origin_path_active`: `bool` (scalar boolean: `ev.final_target != nil`)

**Kiểm chứng consumer & non-interference (`VERIFIED`)**:
- `src/ranr/gama/persistent_turns.py::validate_recorded_context` + `src/ranr/gama/collect_audit.py::audit_collect_folder` kiểm tra nghiêm ngặt kiểu scalar/list/bool và từ chối mọi dữ liệu sai kiểu (không nới lỏng consumer).
- `CONTEXT_PROJECTION_BEFORE_AFTER.json` & `CONTEXT_TYPED_CONSUMER_NATIVE.json`: Xác nhận với ca có ngữ cảnh thật (`route_turn_prefix=[37990]`, `route_via_relations=["15738574"]`, `origin_speed_mps=2.5`, `origin_path_active=true`) rằng các trường cũ trùng số tuyệt đối và `driver_responses` khớp byte.
- `TELEMETRY_SOURCE_NONINTERFERENCE.json`: Biến đổi nghịch đảo xóa đúng 5 cặp key-value khôi phục byte-cho-byte file `Runtime.gaml` của `9670d3d`; 174 file Java/GIS và portable JAR trùng byte 100%.
- `V8_BOUNDED_FINAL_REVIEW.json`: Trên 2 lượt full-fleet 730 phút của `2f961b8`, toàn bộ **28/28** file vật lý/event (`fixed_station`) và **30/30** file (`mobile_robot`) khớp byte 100% với `9670d3d`; khi loại đúng 5 trường telemetry mới trong bộ nhớ (không sửa CSV), `calibration_contexts.csv` trùng khít với `9670d3d`.

### 5.2. Sub-day Validator (`commit 2f961b8`, bảo toàn ở `a6b0d9e`)

- Trong `src/ranr/gama/long_collection.py::validate_days(folder, days)`:
  - Chỉ sửa nhánh `days == 0`: yêu cầu `daily_statistics.csv` có đúng `0` dòng trước ranh giới ngày đầu tiên (và tách riêng kiểm tra 11 trạm qua station inventory).
  - Toàn bộ ràng buộc cho `days >= 1` (đủ 11 trạm × `days` dòng, không thiếu ngày, không thiếu trạm, không trùng dòng — ví dụ `77` dòng cho Collect 7 ngày) được giữ nguyên tuyệt đối.
- Giữ nguyên `v7_analysis/robot_peak_on_a_FAILURE.log` và `SUBDAY_ANALYZER_RECOVERY_REGISTRATION.json`; không relabel dữ liệu source cũ thành canonical.

---

## 6. Kiểm chứng Cache (`agent_query_cache`) & Báo cáo Hiệu năng

### 6.1. Profiling JFR (`V7_FIXED_PROFILE_SUMMARY.json`)

Mẫu JFR 30 giây trên `fixed_station` (`9670d3d`, cache OFF) ghi nhận 2.124 execution samples / 2.970 allocation samples / 48 GC events, tập trung tại:
- `java/util/HashMap$TreeNode.getTreeNode` (564 mẫu)
- `msi/gama/metamodel/agent/GamlAgent.getAgents` (240 mẫu)
- `msi/gaml/species/AbstractSpecies.extendsSpecies` (214 mẫu)
- `msi/gaml/types/GamaAgentType.cast` (192 mẫu)
- `msi/gama/metamodel/population/IPopulation$IsLiving.apply` (148 mẫu)

### 6.2. Đối chứng Cache ON vs OFF & Quyết định chính sách (`VERIFIED`)

Cơ chế `ranr_agent_query_cache` trong `models/ranr/Fleet.gaml` lưu đúng 2 danh sách (`ranr_cached_vehicles`, `ranr_cached_evs`) giữ nguyên thứ tự gốc của `agents of_generic_species` và tăng `ranr_fleet_generation` tại **mọi** điểm tạo xe (`ranr_configure_vehicle`) và xóa xe (`do unregister; do die`).

| Chế độ (730 phút, 4.700 xe + 1.410 rush) | Cache OFF Wall (s) | Cache ON Wall (s) | Hệ số tăng tốc | Peak RSS OFF (GiB) | Peak RSS ON (GiB) | Khớp byte file vật lý/event | Khớp byte 6 file ngoại sinh |
|---|---:|---:|---:|---:|---:|---:|---|
| `fixed_station` (`9670d3d`) | 2.510,35 | 976,54 | **2,57×** | 1,84 | 2,15 | **29 / 29** | **6 / 6** |
| `mobile_robot` (`9670d3d`) | 2.163,25 | 1.001,60 | **2,16×** | 1,87 | 1,95 | **31 / 31** | **6 / 6** |
| `fixed_station` (`2f961b8`, V8) | — | 857,93 | — | — | 2,16 | **28 / 28** vs `9670d3d` | **6 / 6** |
| `mobile_robot` (`2f961b8`, V8) | — | 861,68 | — | — | 2,15 | **30 / 30** vs `9670d3d` | **6 / 6** |

**Quyết định**: Chấp nhận **`agent_query_cache = true`** cho toàn bộ 6 episode canonical Collect 7 ngày. Hiệu quả thực tế quan sát trên Run 01 đang chạy: đạt 51,65% trong 2 giờ 08 phút (dự kiến ~4,1 giờ thay vì 8,08 giờ như thế hệ trước không bật cache).

---

## 7. GAMA Platform 1.9.3, Kiểm thử Tự động & Tính tương thích

- **Môi trường thực thi**: GAMA Platform `1.9.3` (`/opt/gama-platform`), OpenJDK `17.0.8.1` (`Temurin-17.0.8.1+1`), Python `3.10.12`.
- **Biên dịch & Native Kernel**:
  - **86 / 86 root GAML** biên dịch PASS trên GAMA 1.9.3 Linux (`TELEMETRY_ALL_GAML_COMPILE_V2.log`).
  - **30 / 30 class** trong private bundle khớp byte 100% với portable JAR `extensions/ranrkernel/evstation.ranrkernel_1.0.0.jar` (SHA256 `d3a5b40811b8ff7fa3de79af1a1ea95833922dabe579d66fc8747bcdd1513a40`).
  - Cơ chế tràn bộ đếm & sai số số học đã được xác minh hiện diện: `ranr_message_bytes` dùng `float64` (chính xác tới `2^53`), `VinfastInfrastructure.java` dùng `binary64-hex-v1` với cộng bù trừ (compensated reduction).
- **Kiểm chứng 4 Experiment gốc trong `models/main.gaml`**:
  - `Run me`: XML bind PASS (`11.801 bytes`)
  - `Collect training data`: XML bind PASS (`11.922 bytes`), đã chạy thực tế đầy đủ cả bounded V8 và canonical Collect 7 ngày
  - `Quick Preview`: XML bind PASS (`11.892 bytes`), đã chạy thực tế PASS (`PREVIEW_PASS: complete Quick Preview`)
  - `Scientific Evaluation`: XML bind PASS (`11.913 bytes`)
- **Kiểm thử Python**:
  - Toàn bộ `tests/` trên `2f961b8`: **665 passed, 0 failed**.
  - Kiểm thử sau canonical freeze trên `a6b0d9e` (`test_precollect.py`, `test_gama_long_collection.py`, `test_unified_sessions.py`, `test_persistent_turns.py`, `test_motorcar_audit.py`, `test_seven_day_collection.py`, `test_native_build_scope.py`): **86 passed, 0 failed**.
- **Tương thích Windows**:
  - Kiểm tra `git checkout-index` với `core.autocrlf=true`: 459 file khoa học giữ nguyên byte, `CAI_DAT_WINDOWS.cmd` dùng CRLF (`WINDOWS_SUCCESSOR_CHECKOUT_BYTES.json`).
  - **Windows GUI**: **`NOT_EXECUTED`** (chưa chạy trên máy Windows thật; không cấp Windows GUI PASS).

---

## 8. Bảng đánh giá 13 Acceptance Gates (G0–G12) & Canonical Freeze

Nguồn máy đọc: `ACCEPTANCE_GATES.json` và `CANONICAL_MANIFEST.json`.

| Gate | Nội dung | Trạng thái | Bằng chứng xác nhận |
|---|---|---|---|
| **G0** | Tiếp quản trạng thái, source & process hiện tại | `VERIFIED` | `V7_VALIDATION_DISPATCH_STATE.json`, `V8_VALIDATION_DISPATCH_STATE.json`, `V8_BOUNDED_FINAL_REVIEW.json` |
| **G1** | Toàn vẹn input & khả năng tái lập | `VERIFIED` | `CANONICAL_MANIFEST.json` (308 file khoa học + input SHA256), `RAW_OSM_COVERAGE.json` |
| **G2** | Topology GIS & tính hợp pháp định tuyến | `VERIFIED` | `source-canonical/evidence/canonical_20261206/raw_osm_coverage.json`, `directed_native_graph.json` |
| **G3** | Khớp Native vs Oracle độc lập | `VERIFIED` | `v7_graph/RAW_ROUTE_COMPARISON.json` (311 traces, 121 pairs, max err `1.79e-7 m`), `TELEMETRY_SOURCE_NONINTERFERENCE.json` |
| **G4** | Độ phủ caller & regression witnesses | `VERIFIED` | `native_turn_history.json`, `FleetExitV7.json`, `CALLER_BEFORE_AFTER.json`, `VIA_LOOP_BYPASS_WITNESS.json` |
| **G5** | Full-fleet bounded physical validation | `VERIFIED` | `V8_BOUNDED_FINAL_REVIEW.json`, `both_modes_physical_energy.json` |
| **G6** | Cache equivalence / chọn cấu hình cache an toàn | `VERIFIED` | `v7_analysis_recovery/REPRODUCIBILITY_AND_BENCHMARK.json` (`agent_query_cache=true` khớp byte 29/29 & 31/31) |
| **G7** | Tính đúng đắn Telemetry / Schema / Consumer | `VERIFIED` | `V8_BOUNDED_FINAL_REVIEW.json`, `CONTEXT_PROJECTION_BEFORE_AFTER.json`, `CONTEXT_TYPED_CONSUMER_NATIVE.json` |
| **G8** | Station portal sensitivity thực thi & báo cáo | `VERIFIED` | `STATION_PORTAL_SENSITIVITY.json`, `v7_sensitivity/RAW_ROUTE_COMPARISON.json` |
| **G9** | Toàn vẹn Energy, SOC, Clock & Event | `VERIFIED` | `V8_BOUNDED_FINAL_REVIEW.json`, `both_modes_physical_energy.json` |
| **G10** | GAML compile, Native integration & GAMA 1.9.3 | `VERIFIED` *(Linux)* | `portable_gama193.json`, `TELEMETRY_ALL_GAML_COMPILE_V2.log` *(Windows GUI: `NOT_EXECUTED`)* |
| **G11** | Cấu hình canonical & dataset protocol | `VERIFIED` | `COLLECT_PLAN.json`, `source-canonical/configs/gama/station_access_review.json` (`protocol_deviations = {}`) |
| **G12** | Freeze manifest & pre-Collect resource checks | `VERIFIED` | `CANONICAL_MANIFEST.json`, `long_duration_resource_admission.json` |

---

## 9. Thực thi Collect 7 ngày (6 Episode) & Dữ liệu trực tiếp tại `23:04+07:00`

### 9.1. Kiến trúc Supervisor bền vững

- **Service `systemd --user`**: `ranr-canonical-collect-v9.service` (`Linger=yes`, sống độc lập với phiên chat).
  - Unit file: `canonical_collect_v9/ranr-canonical-collect-v9.service`
  - Main PID: `676996` (`canonical_collect_v9/canonical_collect_supervisor.py`)
  - Bảo vệ đơn thể: `flock` trên `canonical_collect_v9/supervisor.lock`
  - Kiểm tra nguồn bất biến: đối chiếu `source_provenance_sha256` & `canonical_manifest_sha256` trước và sau mỗi run
  - Admission tài nguyên động: `-Xmx8192m -XX:+UseSerialGC`, cho phép tối đa 2 JVM khi `MemAvailable - uncommitted >= 9 GiB + 4 GiB reserve` và disk trống `>= 40 GiB` (tự động chạy tuần tự 1 JVM trong khung RAM `17–20 GiB` hiện tại để triệt tiêu nguy cơ swap/OOM)
  - Chính sách retry: chỉ retry lỗi tài nguyên/OOM/tín hiệu OS tối đa 2 lần vào thư mục `attempt_<k+1>` mới; **tuyệt đối không retry** lỗi deterministic/khoa học/validation
  - Hậu kiểm & niêm phong tự động sau từng episode (`validate_and_seal_episode.py`): chạy toàn bộ `checked_result`, `validate_collection`, `validate_native_result`, `validate_days(7)`, `validate_measurement_coverage`, `validate_collection_payloads`, `audit_collect_folder(..., full=True)` → xuất `SHA256_MANIFEST.json`, `SEALED_RECEIPT.json` (`VERIFIED_SEALED`), kiểm tra SHA256 6 artifact ngoại sinh theo cặp seed (`PAIRED_EXOGENOUS_PARITY_seed<seed>.json`)
  - Phân tích cuối tự động khi đủ 6 episode (`analyze_canonical_collect.py`): tự sinh `COLLECT_ANALYSIS_SUMMARY.json` và `FINAL_REPORT.md` mà **không** chạy BUILD hay training.

### 9.2. Protocol đóng băng cho cả 6 Episode (`COLLECT_PLAN.json`)

- **Thời lượng**: Warm-up `360` phút + Measurement `10.080` phút (7 ngày) + Drain `360` phút = **`10.800` phút** (`180` giờ vật lý)
- **Đồng hồ**: World timestep `60 s`, `coupled_physics = true`, `physical_substep_seconds = 1.0`, `prediction_physical_clock = true`
- **Quần thể & Hạ tầng**: 4.700 xe cơ sở (3.000 xe xăng + 1.000 EV cá nhân + 700 taxi điện) + tối đa 30% rush inbound; 11 trạm sạc (fixed: 125 cổng / 7.195 kW nameplate; robot: 113 thiết bị địa phương, pin 200 kWh, sạc EV 66,67 kW, dock 120 kW)
- **Khuyến nghị & Hành vi**: `Shortest Path` (chỉ mang tính khuyến nghị), hành vi tài xế hoạt động (`compliance = 0.8`, `defer = 0.05`, `decline = 0.0`, `abandon_after = -1.0`, soft deadline `360` phút), RANR-AW predictor **OFF**, `calibration = ""`, `calibrating = true`, `trace = true`, `agent_query_cache = true`, `data_split = "train"`.

### 9.3. Trạng thái 6 Episode tại `2026-12-06T23:04:29+07:00`

| Run | Mode | Seed | Trạng thái | Tiến độ thực tế | Worker / JVM PID | RSS / Dung lượng |
|---|---|---:|---|---|---|---|
| `run_01_fixed_station_seed800001` | `fixed_station` | `800001` | **`RUNNING`** | **5.578 / 10.800 phút (51,65%)**, 6.590 requests, 4.041.838 queue calls | `677002` / `677180` | `3.69 GiB` / `222.49 MiB` |
| `run_02_mobile_robot_seed800001` | `mobile_robot` | `800001` | `PENDING` | Chờ trong hàng đợi supervisor | — | — |
| `run_03_fixed_station_seed800002` | `fixed_station` | `800002` | `PENDING` | Chờ trong hàng đợi supervisor | — | — |
| `run_04_mobile_robot_seed800002` | `mobile_robot` | `800002` | `PENDING` | Chờ trong hàng đợi supervisor | — | — |
| `run_05_fixed_station_seed800003` | `fixed_station` | `800003` | `PENDING` | Chờ trong hàng đợi supervisor | — | — |
| `run_06_mobile_robot_seed800003` | `mobile_robot` | `800003` | `PENDING` | Chờ trong hàng đợi supervisor | — | — |

### 9.4. Quan sát trực tiếp (Live Telemetry) tại hết Ngày 3 của Run 01

*(Lưu ý: số liệu trung gian đang chạy, chưa phải kết quả sealed cuối cùng)*

- **Tín hiệu sức khỏe hệ thống**: `bridge_status.json = SESSION CONFIGURATION VERIFIED`; `33` dòng `daily_statistics.csv` (tròn 3 ngày × 11 trạm); `12.541` snapshot trạm; `6.358` dòng `calibration_contexts.csv` trong đó có **`2.776` dòng có `route_turn_prefix` khác rỗng** và **`16` dòng có `route_via_relations` khác rỗng**.
- **Thống kê tích lũy hết Ngày 3 theo từng trạm (`run_01_fixed_station_seed800001`)**:

| Trạm | Mean Service (phút) | Mean Wait (phút) | Cumulative Grid (kWh) | Ghi chú |
|---|---:|---:|---:|---|
| `cs_1` | 25,31 | 16,79 | 4.130,42 | Hoạt động ổn định |
| `cs_2` | 27,09 | 1,34 | 2.415,87 | Hoạt động ổn định |
| `cs_3` | 31,78 | 14,00 | 6.178,15 | Phụ tải cao |
| `cs_4` | 25,41 | 0,00 | 2.173,18 | Không hàng đợi |
| **`cs_5`** | **28,02** | **0,00** | **3.249,33** | **Đã tiếp nhận phụ tải bình thường (graph cũ là `0 kWh`)** |
| **`cs_6`** | **42,18** | **15,16** | **3.759,34** | **Vẫn có thời gian phục vụ & hàng đợi cao nhất theo đúng giới hạn 4 cổng** |
| `cs_7` | 20,42 | 1,82 | 3.452,33 | Hoạt động ổn định |
| `cs_8` | 23,43 | 0,00 | 6.720,87 | Phụ tải lớn, không hàng đợi |
| `cs_9` | 27,55 | 1,00 | 6.913,88 | Phụ tải lớn nhất đến Ngày 3 |
| `cs_10` | 23,24 | 0,00 | 3.708,48 | Không hàng đợi |
| `cs_11` | 23,47 | 0,00 | 906,14 | Ngoại vi |

---

## 10. Giả định mô phỏng, Giới hạn khoa học & Ranh giới chưa BUILD/Training

1. **Giả định truy cập & lối vào trạm (`INFERRED` / `ASSUMED`)**: Service boundary trên các đường OSM hiện hữu (gồm `cs_5` trên way `196896044` cách GPS `5,43 m`), 37 gate mở và giả định không đảo chiều cùng way cho relation malformed `18255797` là giả định mô phỏng có tài liệu hóa — **không** phải xác nhận pháp lý hay khảo sát driveway thực địa.
2. **Bất đối xứng ngân sách hạ tầng**: `fixed_station` (125 cổng cố định, 7.195 kW) và `mobile_robot` (113 robot cục bộ, không điều chuyển liên trạm, phải sạc lại tại dock) khác nhau về cấu trúc tài nguyên; không gọi là so sánh ngang ngân sách.
3. **Mô hình ETA & Patience**: ETA free-flow (`30 km/h`) chưa phải field calibration; `abandon_after = -1.0` và soft deadline `360` phút được giữ nguyên; giữ đầy đủ quan sát censored/unresolved, không loại outlier.
4. **Ranh giới tuyệt đối**:
   - `BUILD_calibration = false`
   - `training = false`
   - `heldout = false`
   - Không chạy `Validate and build calibration` trong GUI.
   - Không tự merge vào `main`, không force push, không đẩy raw dataset lớn lên GitHub.

---

## 11. Danh mục toàn bộ Hồ sơ & File đầu ra chính

Toàn bộ nằm dưới `/home/tinnt/Vinuni/research/ranr-context-access-20261205/`:

- **Báo cáo & Bàn giao**:
  - `FULL_TECHNICAL_REPORT.md` *(tài liệu tổng hợp chi tiết này)*
  - `REPORT.md` · `HANDOFF.md` · `NEXT_ACTION.md` · `PERFORMANCE_REPORT.md`
  - `FINAL_REPORT.md` *(sẽ tự động tạo bởi `analyze_canonical_collect.py` khi đủ 6 episode `VERIFIED_SEALED`)*
- **Trạng thái & Gate máy đọc**:
  - `CURRENT_STATUS.json` · `COLLECT_STATUS.json` · `COLLECT_PLAN.json`
  - `ACCEPTANCE_GATES.json` · `CANONICAL_MANIFEST.json`
  - `DATASET_INVENTORY.json` · `VALIDATION_SUMMARY.json`
  - `ISSUE_REGISTRY.json` · `CHANGED_FILES.json`
- **Kiểm chứng V7 / V8 kế thừa (bảo toàn nguyên vẹn)**:
  - `V8_BOUNDED_FINAL_REVIEW.json` · `STATION_PORTAL_SENSITIVITY.json`
  - `v7_analysis_recovery/REPRODUCIBILITY_AND_BENCHMARK.json`
  - `v7_graph/RAW_ROUTE_COMPARISON.json` · `v7_sensitivity/RAW_ROUTE_COMPARISON.json`
  - `FleetExitV7.json` · `CONTEXT_PROJECTION_BEFORE_AFTER.json` · `CONTEXT_TYPED_CONSUMER_NATIVE.json` · `TELEMETRY_SOURCE_NONINTERFERENCE.json` · `SUBDAY_ANALYZER_RECOVERY_REGISTRATION.json`
- **Hạ tầng Supervisor Collect v9**:
  - `canonical_collect_v9/ranr-canonical-collect-v9.service`
  - `canonical_collect_v9/canonical_collect_supervisor.py`
  - `canonical_collect_v9/validate_and_seal_episode.py`
  - `canonical_collect_v9/analyze_canonical_collect.py`
  - `canonical_collect_v9/configs/run_01..06_*.json`
  - `canonical_collect_v9/supervisor.log`

---

## 12. Lệnh giám sát & Hướng dẫn tiếp tục cho phiên sau

1. **Kiểm tra trạng thái trực tiếp (tuyệt đối không kill worker đang khỏe)**:
   ```bash
   systemctl --user status ranr-canonical-collect-v9.service --no-pager
   cat /home/tinnt/Vinuni/research/ranr-context-access-20261205/CURRENT_STATUS.json
   tail -n 30 /home/tinnt/Vinuni/research/ranr-context-access-20261205/canonical_collect_v9/supervisor.log
   ```
2. **Khi `overall_status == "COMPLETE"`**:
   - Kiểm tra đủ 6 `SEALED_RECEIPT.json` (`VERIFIED_SEALED`), đủ 3 `PAIRED_EXOGENOUS_PARITY_seed*.json` (`PASS`), và đọc `FINAL_REPORT.md` + `COLLECT_ANALYSIS_SUMMARY.json`.
   - Đồng bộ source/configs/manifests/reports (không đưa raw dataset lớn) lên nhánh `linux` nếu được phép theo quy ước Git/pushgama; không merge vào `main`.
   - Dừng đúng tại ranh giới sẵn sàng trước BUILD calibration & training.
3. **Nếu máy khởi động lại khiến service tạm dừng (`INTERRUPTED`)**:
   ```bash
   systemctl --user start ranr-canonical-collect-v9.service
   ```
   *(Supervisor tự nhận diện các episode đã `VERIFIED_SEALED` và chỉ tiếp tục phần còn lại, không ghi đè dữ liệu cũ.)*
