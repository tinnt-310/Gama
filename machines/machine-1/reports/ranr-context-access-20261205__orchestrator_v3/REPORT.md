# GAMA/RANR-AW — Trạng thái Tiếp quản, Canonical Freeze và Collect 7 ngày

Mốc cập nhật: **2026-12-06T20:56:00+07:00**  
Worktree canonical: `/home/tinnt/Vinuni/research/ranr-context-access-20261205/source-canonical`  
Nhánh / Commit canonical: `research/canonical-collect-freeze-20261206` / `a6b0d9ef71b969bc355b6586397c6ad5bf72194d`  
Base scientific commit (giữ nguyên 100% mã vật lý/GIS/Java/GAML): `2f961b8422a5eaea9e59ce02751b4443815dcd88` (`source-telemetry`, bất biến)  
Source provenance SHA256: `81095ad28f47c9b4cbf12f029d41ebeec4e522982f0ea105bace8f49674042ec`  
Trạng thái tổng thể: **RUNNING** (Canonical Freeze hoàn tất; Supervisor Collect 7 ngày đang thực thi thực tế qua `systemd --user`).  
**Chưa thực hiện BUILD calibration, training RANR-AW, hyperparameter optimization hay held-out evaluation.**

## 1. Kế thừa và kết quả kiểm chứng hoàn tất từ Codex

Toàn bộ batch kiểm chứng V7 (`9670d3d`) và chuỗi follow-up V8 (`2f961b8`) do Codex khởi chạy đã hoàn tất sạch lúc `2026-12-06T00:53+07:00`:

| Hạng mục | Trạng thái | Bằng chứng hiện tại |
|---|---|---|
| 4 lượt full-fleet 730 phút `source-way-state` (`9670d3d`, fixed/robot × cache ON/OFF) | **PASS_BOUNDED** | `V7_VALIDATION_DISPATCH_STATE.json`, `V7_RECOVERY_POSTPROCESS_STATE.json` |
| Đối chiếu cache ON vs OFF + 6 artifact ngoại sinh | **VERIFIED** | `v7_analysis_recovery/REPRODUCIBILITY_AND_BENCHMARK.json` — fixed 29/29 & robot 31/31 file khớp byte; tăng tốc 2,57x (fixed) và 2,16x (robot) |
| Native portal sensitivity cho cả 11 trạm (`source-way-sensitivity` `40e0b0c`) | **VERIFIED** (static route scope) | `STATION_PORTAL_SENSITIVITY.json`, `v7_sensitivity/RAW_ROUTE_COMPARISON.json` — 121/121 cặp trạm khả thi, sai số oracle tối đa 1,76e-7 m, chênh lệch tối đa 559,17 m |
| 2 lượt full-fleet 730 phút `source-telemetry` (`2f961b8`, fixed & robot, cache ON) + consumer thực | **PASS_BOUNDED** | `V8_BOUNDED_FINAL_REVIEW.json` — 28/28 (fixed) & 30/30 (robot) file vật lý/event khớp byte với source7; 5 trường telemetry mới đúng kiểu; 6 artifact ngoại sinh khớp byte |
| Kiểm thử đơn vị Python (`tests/`, loại `recovery_integration`) | **VERIFIED** | 665 passed, 0 failed trên `2f961b8`; 86 passed trên `a6b0d9e` (bao gồm `test_precollect.py` sau freeze) |
| Kiểm tra caller định tuyến production | **VERIFIED** | Toàn bộ caller vật lý trong `main.gaml`, `Mobility.gaml`, `ChargingService.gaml`, `Fleet.gaml`, `Runtime.gaml` đi qua `ranr_kernel_route` khi `ranr_motorcar_routing=true` |
| Kiểm tra GAMA Platform 1.9.3 (Linux) | **VERIFIED** (Linux) / **NOT_EXECUTED** (Windows GUI) | 86 GAML compile, 4/4 experiment (`Run me`, `Collect training data`, `Quick Preview`, `Scientific Evaluation`) bind XML, `Quick Preview` & `Collect training data` chạy thật |

## 2. Canonical Acceptance Gates (G0–G12)

Chi tiết đầy đủ nằm tại [ACCEPTANCE_GATES.json](ACCEPTANCE_GATES.json) và [CANONICAL_MANIFEST.json](CANONICAL_MANIFEST.json):

- **G0–G12**: Toàn bộ 13 gate kỹ thuật bắt buộc đều đạt **VERIFIED**.
- `source-canonical/configs/gama/station_access_review.json` đã đóng dấu 9 hồ sơ bằng chứng trong `source-canonical/evidence/canonical_20261206/` và 308 `scientific_source_hashes` (khớp 100% mã khoa học của `2f961b8`), vượt qua `require_collect_readiness()` gốc.
- Giả định mô phỏng (`cs_5` service boundary trên way `196896044` cách GPS 5,43 m; 37 gate mở; relation `18255797` không đảo chiều cùng way) vẫn giữ phân loại `INFERRED`/`ASSUMED`, tách biệt với xác minh pháp lý thực địa (`UNVERIFIED_SEPARATE_FROM_SIMULATION_READINESS`).

## 3. Collect 7 ngày đang thực thi thực tế

- **Service bền vững**: `systemd --user` unit `ranr-canonical-collect-v9.service` (`Linger=yes`, độc lập với phiên chat).
- **Kế hoạch 6 episode** ([COLLECT_PLAN.json](COLLECT_PLAN.json)):
  - `run_01_fixed_station_seed800001` (fixed_station, 800001)
  - `run_02_mobile_robot_seed800001` (mobile_robot, 800001)
  - `run_03_fixed_station_seed800002` (fixed_station, 800002)
  - `run_04_mobile_robot_seed800002` (mobile_robot, 800002)
  - `run_05_fixed_station_seed800003` (fixed_station, 800003)
  - `run_06_mobile_robot_seed800003` (mobile_robot, 800003)
- **Protocol mỗi episode**: 360 warm-up + 10.080 measurement + 360 drain = 10.800 phút, world 60s, substep 1s, `coupled_physics=true`, `prediction_physical_clock=true`, 4.700 xe cơ sở + 30% rush, 11 trạm, Shortest Path (advisory only), driver behavior active, RANR-AW predictor OFF, `calibration=""`, `agent_query_cache=true`, `data_split=train`.
- **Tự động hậu kiểm & niêm phong**: Ngay sau mỗi episode, supervisor tự động gọi `validate_and_seal_episode.py` để chạy toàn bộ validator độc lập, xuất `SHA256_MANIFEST.json` và `SEALED_RECEIPT.json`, đối chiếu SHA256 6 artifact ngoại sinh theo từng seed, và sau khi đủ 6 episode sẽ tự động tạo `FINAL_REPORT.md` và `COLLECT_ANALYSIS_SUMMARY.json` mà **không** chạy BUILD hay training.
- **Trạng thái trực tiếp**: Xem [COLLECT_STATUS.json](COLLECT_STATUS.json), [CURRENT_STATUS.json](CURRENT_STATUS.json), [DATASET_INVENTORY.json](DATASET_INVENTORY.json), [VALIDATION_SUMMARY.json](VALIDATION_SUMMARY.json), và [NEXT_ACTION.md](NEXT_ACTION.md).
