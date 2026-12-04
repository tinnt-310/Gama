"""Consolidate actual sealed evidence; never changes a raw dataset or acceptance receipt."""
from datetime import datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parent
MODES = ('fixed_station', 'mobile_robot')


def read(name):
    return json.loads((BASE / name).read_text())


def main():
    analysis = read('FINAL_ANALYSIS.json')
    pair = read('PAIRED_COLLECTION_RECEIPT.json')
    state = read('CAMPAIGN_STATE.json')
    if state['status'] != 'COMPLETE' or pair['status'] != 'VERIFIED_PAIRED_WITH_SCOPED_FIXED_COMPATIBILITY':
        raise ValueError('Final report requires both completed verified datasets')
    reviews = {m:read(('FIXED' if m == 'fixed_station' else 'ROBOT') + '_SEALED_REVIEW.json') for m in MODES}
    schemas = {m:read('CONSUMER_SCHEMA_' + m + '.json') for m in MODES}
    states = {m:read('STATE_COVERAGE_' + m + '.json') for m in MODES}
    if any(v['status'] != 'NO_DUPLICATES_OBSERVED' for v in states.values()):
        raise ValueError('Duplicate telemetry flags require review before final reporting')
    datasets = analysis['datasets']
    findings = read('AUDIT_FINDINGS.json')
    fixed, robot = (datasets[m] for m in MODES)
    metrics = {m:datasets[m]['metrics'] for m in MODES}
    stamp = datetime.now(ZoneInfo('Asia/Bangkok')).isoformat()
    lines = ['# GAMA/RANR — kiểm định và Collect bảy ngày đo', '',
        'Mốc tổng hợp: ' + stamp + '.', '',
        '**Hai dataset đã hoàn tất, sealed và qua kiểm định theo protocol đã đăng ký.** '
        'Mỗi mode có một episode train seed 800001, đủ 10.080 phút đo; không chạy BUILD calibration, training RANR-AW hoặc held-out. '
        'Dataset verification không cấp scientific acceptance, MODEL hoặc canonical acceptance.', '',
        '## 1. Source và phạm vi thực thi', '',
        'Source robot kế nhiệm: `' + str(BASE / 'source') + '`, commit `' + analysis['source_commit'] + '`. '
        'Fixed giữ source đóng băng e2f31f9 tại checkout cha. Source robot/private kernel có 562 tham chiếu hash trong '
        '[SOURCE_FREEZE.json](SOURCE_FREEZE.json). Hai source hash KHÁC NHAU và được ghi đúng identity riêng:', '',
        '- Fixed: `' + fixed['source_sha256'] + '`.',
        '- Robot mới: `' + robot['source_sha256'] + '`.', '',
        'Không relabel fixed thành source mới. Báo cáo FIXED_PHYSICAL_COMPATIBILITY_REPORT.json xác minh delta chỉ có tác động ở mobile '
        'và 28 artifact fixed smoke khớp bitwise; scope này cho đối chiếu vật lý fixed, không cấp formal calibration import gate.', '',
        'Checkout được tạo từ nội dung thực tế của `/home/tinnt/Gama_Workspace/Nha Trang CSs planning`, '
        'giữ cả thay đổi chưa commit của người dùng trước khi sửa. Project GUI gốc, GAMA cài đặt toàn cục và dataset cũ được giữ nguyên. '
        'Không sửa source đóng băng trong Collect và không push dữ liệu lên GitHub.', '',
        '## 2. Lỗi đã sửa và tác động', '',
        '- **Tràn `communication_bytes` int32:** đổi accumulator thành float64 với hợp đồng số nguyên chính xác tới 2^53; '
        'dùng Native UTF-8 byte count. Packet được serialize/count một lần cho mỗi broadcast. '
        'Đây là byte payload JSON gửi, không bao gồm network framing. Không sửa lại dữ liệu âm lịch sử.',
        '- **Native binding sai:** trace class-load xác nhận Equinox từng kế thừa bundle trong installation thay vì private JAR. '
        'Private launcher tắt cấu hình cascaded/shared và kiểm tra ABI cùng đường dẫn JAR thực tế. Cả hai console thật xác nhận private kernel.',
        '- **Source drift lịch sử:** dùng checkout/hash/config/output riêng, kiểm tra lại sau Collect. Các FAIL lịch sử được bảo toàn.',
        '- **Protocol bảy ngày:** thêm `calibration_7day.json` và identity `collect-7day-measurement-v1`; '
        'giữ profile cũ. Thêm xác minh chính xác cửa sổ đo, payload JSON/CSV, finite values và counter.', '',
        'Phân tích chi tiết nguyên nhân, mức độ, đường dẫn/hàm và bằng chứng: [AUDIT_FINDINGS.json](AUDIT_FINDINGS.json).', '',
        'Lượt robot đầu đã mô phỏng đủ10.800phút nhưng verification_failed vì tổng trạm và tổng từng robot lệch1,60e-7kWh, '
        'vượt ngưỡng1e-7. Fail, manifest và toàn bộ raw output gốc được bảo toàn trong thư mục cha. '
        'Source kế nhiệm tổng hợp telemetry trạm từ ledger từng robot bằng compensated reduction và export binary64-hex cho ledger cuối. '
        'Validator đối chiếu numeric display với giá trị producer chính xác rồi giữ nguyên tolerance vật lý. '
        'Không tăng tolerance hoặc chữa output cũ thành PASS. Chỉ chạy lại robot vì lỗi producer; giữ fixed đã hợp lệ.', '',
        '## 3. Source đã thay đổi', '']
    lines += ['- `' + name + '`' for name in findings['changed_files']]
    lines += ['', '## 4. Kiểm định trước Collect', '',
        '- Wave trước:591root và64targeted pass (có giao nhau). Source kế nhiệm:596root tests pass, giữ một warning Axes3D.',
        '- Kế nhiệm:82model compile,8fixture Native pass và một actual Native check cho heap8GiB. '
        'Stress648.000bước một giây/700job tái hiện lỗi trên source cũ; bản sửa giảm sai khác năng lượng lớn nhất1,51e-7 xuống1,82e-12kWh '
        'so với Decimal reference. Toàn bộ state vật lý/job/từng robot/event khớp bitwise khi tách11tổng telemetry được sửa.',
        '- Thêm hai city smoke361phút trên kế nhiệm đã pass. Fixed có28artifact khớp; robot chỉ khác messages.csv, '
        'calibration_snapshots.csv và robot_ledger.json ở các trường telemetry/transport đã khai báo. '
        'FULL_ROBOT_PHYSICAL_PARITY.json đối chiếu thêm core physical data của hai episode robot đầy đủ; lượt FAIL vẫn không được dùng làm dataset train.',
        '- 82 model GAML compile; 5 fixture Native pass, gồm vật lý, protocol, outage, hành vi tài xế và counter/Unicode vượt 2^31.',
        '- Bốn smoke full-fleet 361 phút đã hoàn tất: hai lần mỗi mode. Các artifact ngoại sinh/vật lý/CSV đã đối chiếu bitwise giữa hai lần cùng mode. '
        'Đây là kiểm chứng lặp lại ở scope smoke, không phải hai lần lặp lại episode bảy ngày.',
        '- Native private bundle cũng được kiểm tra trong đường dẫn có dấu cách. Thực thi thật trên Linux/GAMA 1.9.3; không tuyên bố đã chạy trực tiếp trên Windows trong nhiệm vụ này.',
        '- 42 test recovery lịch sử pass, 55 fail do artifact/certificate/authorization lịch sử không có và một kỳ vọng thông báo guard cũ. '
        'Các fail này nằm ngoài đường Collect hiện hành, không đổi thành PASS. Một warning Matplotlib Axes3D được giữ trong log; Collect không cần Axes3D.', '',
        'Bằng chứng: `PYTEST_FINAL.log`, `PYTEST_PAYLOADS.log`, `PYTEST_RECOVERY.log`, `NATIVE_PREFLIGHT.log`, '
        '`REPRODUCIBILITY.json`, `PORTABILITY_SPACES.log`.', '',
        '## 5. Cấu hình và runtime', '',
        '| Thuộc tính | Hai lượt |', '|---|---|',
        '| Seed / split | 800001 / train |',
        '| Recommendation | Shortest Path; giữ hành vi tuân thủ, chọn khác và hoãn/từ chối theo probability đã đăng ký |',
        '| Predictor RANR-AW | Tắt; không dùng kết quả Collect để tuyên bố prediction accuracy |',
        '| Đồng hồ | World 60 s; coupled physics true; physical substep 1 s; prediction physical clock true |',
        '| Warm-up / measurement / drain | 360 / 10.080 / 360 phút = 10.800 phút vật lý |',
        '| Trigger SOC / target SOC | -1 / -1, dùng phân bố hành vi đã đăng ký |',
        '| Robot | 200 kWh; output 66,67 kW; dock 120 kW; speed 0,5 m/s; SOC initial/reserve/recharge 1 / 0,1 / 1 |',
        '| Native JVM | Fixed4.096MiB trong batch cũ; robot kế nhiệm8.192MiB chạy riêng; SerialGC, output/process group cách ly |', '',
        'Driver không có wall timeout. `timeout_seconds=21600` trong native-decoded metadata là giá trị mặc định không được transport từ driver, '
        'không phải giới hạn thực thi. Đã lưu registration ban đầu và amendment metadata-only; không thay source/config vật lý. '
        'Controller wave đầu đã reattach đúng worker/JVM qua reload; không gọi đó là physical checkpoint/resume. '
        'Recovery v2 là episode robot mới từ thời điểm0, không resume phần vật lý của lượt FAIL. '
        'Wall/RSS bên dưới là telemetry thực, không phải benchmark ngang ngân sách vì heap và concurrency khác nhau.', '',
        '| Mode | Wall native, giờ | CPU user+system, giờ | RSS đỉnh, GiB | Dòng warning memory |',
        '|---|---:|---:|---:|---:|']
    for mode in MODES:
        resource = next(r for r in reviews[mode]['resources'] if r['phase'] == 'simulation')
        lines.append(f"| {mode} | {resource['wall_seconds']/3600:.3f} | {(resource['cpu_user_seconds']+resource['cpu_system_seconds'])/3600:.3f} | {resource['max_rss_kib']/1048576:.3f} | {reviews[mode]['console']['known_memory_warning_lines']} |")
    lines += ['', 'Hai console không có dòng error marker khác sau khi phân loại đúng literal warning có sẵn; exit code native là 0. '
        'Warning memory vẫn được bảo toàn. Bytecode GAMA cài đặt cho thấy `availableMemory()` trả đơn vị 10^7 byte, '
        'nhưng timer chia thêm 10^6 khi hiển thị, nên “0 megabytes” không phải số byte RAM thật. Predicate vẫn phản ánh headroom heap thấp '
        '(ngưỡng mặc định 20%); không gọi toàn bộ warning là false positive hoặc bằng chứng OOM. '
        'Không thay guard để tạo PASS, không sửa GAMA/heap giữa Collect. `GAMA_MEMORY_TIMER_BYTECODE.log`, '
        '`GAMA_MEMORY_PREFERENCES_BYTECODE.log`, `RESOURCE_SAMPLES.jsonl`, `RUNTIME_HISTORY.jsonl` lưu bằng chứng. '
        'Chưa có bằng chứng đủ để kết luận rò rỉ bộ nhớ hoặc quy toàn bộ CPU cho một hàm; không attach profiler nặng.', '',
        '## 6. Dataset và kiểm định sau Collect', '',
        '| Mode | Artifact đã hash | Dung lượng toàn folder, MiB | Snapshot đo | Context |', '|---|---:|---:|---:|---:|']
    for mode in MODES:
        d = datasets[mode]
        lines.append(f"| {mode} | {d['files']} | {d['bytes']/1048576:.2f} | {d['measurement_validation']['station_snapshots']} | {d['coverage']['contexts']} |")
    for mode in MODES:
        lines += ['', mode + ':', '', '`' + datasets[mode]['path'] + '`']
    lines += ['', 'Manifest SHA được lưu riêng trong paired receipt. Các hash raw artifact đã đọc lại độc lập sau sealing. '
        'Mỗi mode có 22.176 snapshot = 11 trạm × 2.016 thời điểm, từ phút 360 đến 10.435. '
        '77 dòng station/day là thống kê ngày vật lý, không được dùng thay cho chứng minh bảy ngày measurement. '
        'Physical, SOC, energy, lifecycle, FIFO/port, graph/Dijkstra, hành vi tài xế, finite JSON/CSV và duration/config/source checks đều có receipt riêng. '
        'Schema consumer được kiểm tra bằng đọc dữ liệu; không gọi BUILD hoặc fit prior. '
        'Các dòng fraction lặp do trạng thái/capture không tự bị coi là duplicate và không bị xóa.', '',
        '## 7. Đối chiếu fixed và robot', '',
        'SHA256 sáu tệp `activity_plan`, `traffic_plan`, `initial_fleet`, `vehicle_traits`, `planned_exposure`, `road_graph` khớp. '
        'Hai cấu hình vật lý manifest chỉ khác `charging_system_mode`; source identity và envelope thực thi khác đã được khai báo riêng. Nhu cầu thực, hành trình và quyết định tài xế có thể khác do tương tác nội sinh; '
        'không ép intent hoặc mọi random draw sau phân nhánh phải giống nhau.', '',
        '| Chỉ tiêu trong measurement/contract | Fixed | Robot |', '|---|---:|---:|']
    fields = [('Intent đo','measurement_intent_count'),('Intent hoàn tất','completed_intent_count'),
        ('Intent không đúng hạn','not_on_time_count'),('Intent unresolved','unresolved_intent_count'),
        ('Mean observed wait, phút','mean_wait_min'),('P95 observed wait theo contract, phút','p95_wait_min'),
        ('Mean charging, phút','mean_charging_min'),('Queue vật lý lớn nhất','maximum_physical_queue_length'),
        ('Unmet energy, kWh','unmet_kwh'),('Mobility unserved','mobility_unserved_count')]
    for label,key in fields:
        lines.append(f"| {label} | {metrics[MODES[0]][key]} | {metrics[MODES[1]][key]} |")
    lines += ['', 'Full fitness vector `[stranded/exposure, mobility_unserved/exposure, not_on_time/exposure, unmet_kWh/exposure, J]`:', '',
        '- Fixed: `' + str(metrics[MODES[0]]['fitness_vector']) + '`.',
        '- Robot: `' + str(metrics[MODES[1]]['fitness_vector']) + '`.', '',
        'Giữ thứ tự lexicographic; scalar J hoặc mean charging tốt hơn không bù được suy giảm thành phần ưu tiên cao hơn. '
        'Đây là một cặp train seed của baseline Shortest Path, không phải đánh giá RANR-AW, superiority hay kiểm định significance. '
        'Ngân sách hạ tầng/phân bổ không tương đương: fixed 125 cổng/7.195 kW nameplate; robot 113 thiết bị, pin khởi tạo 22.600 kWh '
        'và dock-grid limit 11.160 kW. Công suất dock và output EV nằm ở các vị trí khác nhau trong chuỗi năng lượng. '
        'Không so utilization phục vụ trực tiếp như hiệu quả toàn hệ thống.', '',
        'Communication counters có scope toàn episode 10.800 phút, gồm warm-up/drain:', '',
        '| Mode | Payload UTF-8 gửi, byte | Gói gửi | Gói có terminal log | Pending suy ra |', '|---|---:|---:|---:|---:|']
    for mode in MODES:
        c = reviews[mode]['communication']
        lines.append(f"| {mode} | {c['sent_payload_bytes']:.0f} | {c['sent_messages']} | {sum(c['logged_status_counts'].values())} | {c['inflight_count_inferred']} |")
    lines += ['', '`messages.csv` ghi delivery/loss terminal, không ghi mọi send ngay lập tức. Pending không được gán thành mất gói; '
        'payload/identity cuối của các gói pending không được export riêng. Received counter đã khớp delivery rows. '
        'Không gọi chênh lệch send/terminal log là overflow hoặc tự điền delivery chưa quan sát.', '',
        '## 8. Độ bao phủ, label và hành vi', '',
        '| Ngày đo | Context fixed | Context robot |', '|---|---:|---:|']
    for day in map(str,range(1,8)):
        lines.append(f"| {day} | {fixed['coverage']['counts']['measurement_day'][day]} | {robot['coverage']['counts']['measurement_day'][day]} |")
    lines += ['', '| Mode | Arrival label quan sát | Service-start label quan sát | ETA nonzero-route label |', '|---|---:|---:|---:|']
    for mode in MODES:
        labels = datasets[mode]['coverage']['observed_labels']
        lines.append(f"| {mode} | {labels['contexts_with_observed_arrival']} | {labels['contexts_with_observed_service_start']} | {schemas[mode]['eta_labels']['observed']} |")
    lines += ['', 'Coverage theo model xe, giờ, SOC, trạm và ngày nằm trong `FINAL_ANALYSIS.json`; '
        'queue/busy/robot-state/SOC coverage và kiểm tra duplicate nằm trong `STATE_COVERAGE_<mode>.json`. '
        'Đây là các appearance trên lưới năm phút, không phải thời gian utilization hoặc replicate độc lập. '
        'Không phát hiện duplicate event row chính xác hoặc trùng robot sid/sequence/payload-trừ-sequence trong phạm vi kiểm tra. '
        'Fixed không có snapshot nonempty queue trong khi còn cổng powered rảnh; không suy rộng kết quả này thành kiểm chứng mọi thời điểm cho robot.', '',
        '- **cs_5:** node 6482 không có cung đi vào, chỉ một cung đi ra trên way OSM 196896042 one-way. '
        'Chỉ chính node đó có thể tới nó. Snapshot có đủ nhưng không tạo được label dịch vụ cho trạm bất khả tiếp cận. '
        'Đã khớp 73.908 đoạn nguồn có hướng; không bịa đường, di chuyển trạm hoặc giả định turn restriction chưa có.',
        '- **cs_6:** fixed có queue tại 2.008/2.016 snapshot, queue snapshot lớn nhất 205, metric liên tục 206; '
        'bốn cổng 30/30/30/11 kW gần bận liên tục. Robot tại đây chỉ ba thiết bị, có recharge/travel và không điều chuyển liên trạm. '
        'Công suất rảnh ở trạm khác cùng baseline SP không tự cân bằng tải. Đây là cơ chế phù hợp với hiện tượng quá tải; không sửa tài nguyên để đổi kết quả.',
        '- **Deadline/censoring:** deadline 360 phút là target đúng hạn, không hủy queue bắt buộc; abandonment=-1. '
        'Có thể chờ hơn một ngày và còn unresolved sau drain. P95 của observed intervals theo contract không chứng minh unconditional wait-tail. '
        'Giữ nguyên censored/unresolved và label thiếu, không điền zero hoặc loại mẫu bất lợi.',
        '- **ETA factor:** fixed có mean 1,20353, min 1,00619, max 13,44383 và không có factor dưới một. '
        'Max ratio là route 8,678 m, ETA nền 1,041 s nhưng travel thực 14 s. Giữ nguyên mẫu; nguyên nhân vật lý cụ thể của delay chưa tách độc lập. '
        'Cần kiểm định phụ thuộc khoảng cách trước khi chấp nhận global multiplicative prior; không cắt tail để ổn định.',
        '- Các slot trạm/model/giờ/SOC có coverage không đều; nhiều dòng trong cùng episode và repeated fractions có phụ thuộc. '
        'Không coi hàng triệu fraction là hàng triệu replicate. Không có kiểm chứng thực địa về driver patience, nhu cầu, turn restriction hoặc generalization.', '',
        '## 9. Readiness và hạn chế', '',
        'Hai mode: **raw dataset VERIFIED, consumer schema PASS, calibration/training acceptance CHƯA ĐẠT**. '
        'Mỗi mode chỉ có seed800001. BUILD hiện hành yêu cầu ba seed800001/800002/800003 cùng mode/cấu hình/source tương thích. Fixed vẫn ở source cũ; muốn dùng nó dưới source kế nhiệm cần formal compatibility/import được pipeline công nhận. Báo cáo noninterference hiện tại KHÔNG tự cấp gate đó. '
        'Không gộp hai mode hoặc relabel collection cũ thành protocol mới. Bảy ngày trong một episode vẫn là một experimental unit. '
        'Không chạy calibration, training, held-out hoặc cấp MODEL/canonical acceptance trong nhiệm vụ này.', '',
        '## 10. Thứ tự xử lý tiếp theo và tái lập', '',
        '1. Bảo toàn hai raw dataset/manifest/hash và source đã đóng băng. Trước BUILD thực cần đủ seed độc lập cùng protocol và xác minh compatibility/source; chưa khởi chạy seed mới trong nhiệm vụ này.',
        '2. Xác thực dữ liệu lối vào cs_5 và cơ sở hành vi patience/abandonment. Thay đổi nghiên cứu phải có version/protocol riêng, không sửa dữ liệu đã sealed.',
        '3. Kiểm định bias/censoring, ETA theo khoảng cách và predictive validity trên episode độc lập trước khi chấp nhận calibration hoặc huấn luyện chính thức.',
        '4. Benchmark riêng heap/GC và profiling khi cần quy CPU cho hàm cụ thể; sửa display warning GAMA trong installation thử nghiệm, không hot-patch runtime đang chạy.',
        '5. Khôi phục artifact recovery lịch sử hợp lệ để xử lý 55 test fail; sửa môi trường plotting riêng nếu thực sự cần Axes3D.', '',
        'Để xem lại không chạy simulation: đọc `COLLECT_PLAN.json`, `SOURCE_FREEZE.json`, `PAIRED_COLLECTION_RECEIPT.json`, '
        '`<FIXED|ROBOT>_SEALED_REVIEW.json`, `CONSUMER_SCHEMA_<mode>.json`, `STATE_COVERAGE_<mode>.json` và `FINAL_ANALYSIS.json`. '
        '`audit_consumer_schema.py` và `audit_state_coverage.py` chỉ đọc các collection đã sealed; không fit prior. '
        '`campaign.py`, `EXECUTION_PROGRAMS.json`, `EXECUTION_SUPPLEMENTS.json` lưu đúng executor/hashes; không tự chạy lại campaign vào output cũ. '
        'Physical checkpoint/resume không được tạo giả; bằng chứng recovery ở đây chỉ là controller process reattachment.', '',
        'Kết luận: hai episode đã hoàn tất và có tính toàn vẹn theo mô hình/protocol đã đăng ký. '
        'Các giới hạn coverage, hành vi, censoring, ngân sách hạ tầng và một seed vẫn ngăn việc đồng nhất kết quả này với thực tế hoặc scientific acceptance.']
    destination = BASE / 'FINAL_REPORT.md'
    original = BASE / 'FINAL_REPORT.auto.md'
    if destination.exists() and not original.exists():
        original.write_bytes(destination.read_bytes())
    destination.write_text('\n'.join(lines) + '\n')
    print(str(destination), flush=True)


if __name__ == '__main__':
    main()
