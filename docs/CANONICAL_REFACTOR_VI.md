# Canonical RANR–AW: implementation và evidence

Ngày 05/11/2026. Báo cáo trạng thái thực thi duy nhất: `canonical/STATUS_VI.md`,
được dựng từ durable `state.json` và artifacts thực tế. Tài liệu này mô tả
implementation, phạm vi bằng chứng và giới hạn; không tự cấp scientific PASS.

## Root cause năng lượng 0,993 kWh

Hai lượt 10s cũ dừng ở request `ranr_247`, intent `intent_20653_1`, taxi 20653.
Khi chọn trạm, SOC 55,126204231728934%, pin 33,07572253903736 kWh:
nhu cầu pin 26,92427746096264 cộng forecast tuyến 1,165588454449973 kWh.
Tại cutoff 550 phút, xe vẫn en-route, đi được 958,1401036267744 m của leg,
tiêu thụ 0,1724652186528194 kWh ở 0,18 kWh/km. Forecast chưa phát sinh
1,165588454449973−0,1724652186528194 = **0,9931232357971536 kWh**.
Attempt.requested=28,08986592; intent.requested=27,09674268; delivered=0.
Validator cũ so reservation gồm tương lai với nhu cầu đã thực phát sinh.

Native Runtime ghi `energy_accounting` từ pin, odometer và charged counters
trước khi đóng intent. Contract phân biệt route_forecast và observed; kiểm
bảo toàn pin, điện đã cấp, SOC target, route origin, realized need và forecast
chưa đi. Record thiếu chứng cứ vẫn giữ bound cũ. Không tăng tolerance, clamp
file, xóa row hay sửa dữ liệu lịch sử. Physics movement/service không đổi.

Một lỗi khác ở cùng attempt chuyển trạm: tính lại requested thiếu delivered
prefix. Action canonical `reserve_route_energy` giữ prefix; fixture transfer
kiểm độc lập tổng 30 kWh qua hai trạm. Đây là sửa accounting theo nhu cầu
còn lại; không thay power, hiệu suất, FIFO, target, chính sách hay seed.

## Đường chạy chính thức

`scripts/ranr_checked.py pipeline` → `ranr.gama.controller` → CLI stage →
`headless.run` → GAMA native → Runtime/ChargingService → contracts/F04 →
metrics/seal → benchmark hoặc training ask/evaluate/tell.

| Trách nhiệm | Implementation duy nhất trong đường chạy mới |
|---|---|
| Durable orchestration, ownership, resources | controller.py |
| Bounded scheduling, ordered reduction, output lock | concurrency.py |
| GAMA launch, raw F04 cho fresh/cache, sealed results | headless.py + contracts.py |
| Physical/MC accuracy, serial/parallel native timing | benchmarking.py |
| 36 paired predictive episodes và native replay | predictive.py + counterfactual.py |
| CMA checkpoint, RNG, budget journal | training.py + training_time.py |
| Native smoke + read-only continuous RNG comparison | optimizer_smoke.py + native_rng.py |
| Typed v5/MC adoption, không chuyển gate | adoption.py + calibration_import.py |
| Scientific acceptance, 13 gates, conditional launch | acceptance.py + evidence.py |

Không production import từ recovery_pipeline, parallel_execution hoặc
parallel_utilization; không gán lại training.run/benchmark.run, sys.modules,
scheduler hay controller ở runtime. Các entrypoint recovery/release lịch sử
trong worktree này đã bị khóa khi chạy trực tiếp; bản gốc ngoài worktree,
artifact và Git history giữ nguyên để kiểm toán. Test legacy không phải gate
production. Các regression optimizer/statistics quan trọng đã port sang
`tests/test_gama_optimizer_resume.py`, `test_gama_predictive_statistics.py`.

Hai JVM heap 8192 MiB, mỗi JVM dự phòng native 1024 MiB, host reserve 2 GiB,
service MemoryMax 24 GiB. Scheduler nạp job mới ngay khi trống slot, giữ thứ tự
aggregation. Các benchmark baseline 1 worker và 2 workers chạy riêng để đo
speedup thực. Full native/F04 timing được ghi ngoài sealed result; cache
lookup không được dùng để tính tốc độ. Concurrency benchmark có hai grid
đủ method×case (24 jobs mỗi chế độ), đáp ứng guard cũ >=24 thay vì hạ gate.

## Evidence và phạm vi

209 kiểm thử engineering đã PASS trước source registration, gồm 1000 energy
conservation mutations, FIFO/accounting contracts, bounded refill/fail-stop,
duplicate lock, F04 cache, positive/negative launch ownership, synthetic CMA
ask/tell, 3 seeds×2 generations, candidate/validation interruption, RNG resume,
SIGTERM, journal và atomic checkpoint. Engineering runner cấm khởi chạy GAMA
và ghi ra ngoài thư mục test; đây **không phải native smoke acceptance**.

25 native energy fixtures (5 modes×5 steps) đã PASS trên snapshot sửa ban đầu.
Pipeline cuối chạy lại compile + 51 fixtures cũ + 25 energy + 14 chronology,
cộng negative service-clock guard, gắn với source cuối. Energy/SOC và grid
conservation được assert trong GAML độc lập với Python ledger validator.
Receipt nằm ở `source/outputs/gama_ranr/validation.json`,
`canonical/energy_regression.json`; chỉ dùng khi current source/hash khớp.

Adoption v5 là **limited**, không global equivalence: giữ byte calibration/raw,
14 file science/physics chính exact hash, named Python AST/numerics và các
action tích phân/dispatch/movement exact. Frozen verifier cũ kiểm read-only;
source mới chạy 2×7883 native domain cases, 165 native MC32 probes và 4 native
calibration bindings. Scan raw events phải chứng minh repaired partial replan
không xuất hiện trong ba collection. Nếu không đạt thì fail closed.
MC32..32768 cache giữ execution source cũ; chỉ thống kê gate được tính lại,
không đổi tên old FAIL thành PASS. Không chuyển optimizer checkpoint cũ.

## Accuracy timestep và điều kiện tiếp tục

Kết quả lịch sử: 8/20 jobs hoàn tất, không phải 8 PASS. 5s No-P2P và
No-Prediction FAIL operational objective 1%; 10s hai job gặp lỗi ledger nêu
trên. No-P2P P95 wait 6,26166667→10,175 phút; mean completion
70,77980785→71,77880053. No-Prediction queue pressure
0,23729151→0,21887559. Chưa có kết luận đầy đủ A/B/C cho độ nhạy này.

Source review: native charging tích phân theo event boundaries; arrival,
dispatch, P2P delivery/prediction và driving behavior được quan sát ở tick.
Mobility keyed draws dùng cycle, nên cùng seed khác timestep không bảo đảm
cùng đường đi realized. Đây là cơ chế có thể gây khác biệt; chưa tự kết luận
đó là nguyên nhân duy nhất hoặc thay đổi semantics để ép gate.

Full accuracy mới: 4 methods×[1,5,10,30,60] =20 jobs, seed900101, burst,
giữ ngưỡng. 1s reference và 5/10/30/60s đều được chạy và F04 nghiệm thu.
Nếu 60s FAIL thực chất, dependent predictive/model/smoke/training bị chặn;
báo step nào đạt, metrics và chi phí thực, cần người dùng quyết định protocol.
Không tự đổi timestep, threshold, calibration hoặc fidelity.

Sau accuracy PASS: 36 episodes → model → 408 native smoke + native RNG reuse
→ development → design/freeze → performance → 13 gates → official training.
Official chỉ dùng 4 methods, seeds41001/41002/41003, population16,
<=72h cumulative active training, reserve15%, durable checkpoint/journal;
không reset/double-count, không chạy 720 held-out. Training chưa bắt đầu thì
budget official vẫn bằng0. Timeout/error giữ artifacts, không blind retry.

## Vận hành

Worktree `canonical/source`, branch `fix/canonical-energy-timestep-20261105`,
base `0a3caa1143e482fd1629d339f18a8025f141427d`. Commit/source fingerprint cuối
được ghi trong `canonical/registration.json`; không chỉnh source khi service
đang chạy. Runtime tự kiểm source, clean Git, config, ownership và hold.

Một service duy nhất: `gama-ranr-canonical.service`. Initialize chỉ sau clean
commit; install chỉ khi service cũ không có MainPID; receipt chỉ sau active
thực. Controller giữ các lock lịch sử để chống launch cạnh tranh. Một stage
chỉ hoàn tất khi có current-source hash-linked evidence, không theo exit0.
Recovery từ dead parent phải xác minh không còn child/stage sở hữu work.
Không giả định Codex còn chạy khi phiên đóng: chỉ service đã có receipt mới
được tiếp tục. Xem `STATUS_VI.md`, `state.json`, `diagnostic.json` và stage logs.


## Technical revision: negative clock evidence

90/90 native positive fixtures đã hoàn tất trên commit56273b7. Final gate dừng
vì harness kỳ vọng Python exception ở negative clock test, trong khi GAMA1.9.3
có thể kết thúc init sau assert mà vẫn exit0 và chỉ in guard marker.
Fixture sửa dùng native try/catch, kiểm caught=true, returned=false, clock=1.0
và ghi raw JSON; Python yêu cầu cả guard marker lẫn post-catch PASS và không
có unknown error. Production ChargingService/physics không đổi.

Canonical `pipeline revise --repair-review PATH` chỉ mở lại technical failure
có review/hash/current engineering test. Cấm scientific failure, đổi physics,
protocol hoặc reset official lineage. Archive registration/state/log cũ,
giữ raw native fixtures và chạy lại toàn bộ gate trên source mới. Không thêm
controller hoặc wrapper runtime. Receipt final là nguồn xác định commit/tests.


Compatibility receipt correction: configuration.json xuất calibration_source,
không xuất calibration_file. Path được xác minh từ actual executed-parameter
receipt có model hash, kết hợp native GAMA_train/method state và các assert
6475 energy/arrival priors, 1408 snapshots, 11 stations/125 ports của fixture.
Verifier áp dụng lại các ràng buộc này mỗi lần dùng certificate. Không đổi
calibration, fixture, physics, seed, threshold hoặc nghiệm thu domain/MC.
