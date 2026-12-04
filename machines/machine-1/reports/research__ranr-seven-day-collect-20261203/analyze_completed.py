"""Read sealed Collect outputs and report measurement coverage and paired metrics."""
from collections import Counter, defaultdict
from pathlib import Path
import csv
import hashlib
import json
import math
import statistics

BASE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text())


def coverage(folder, manifest):
    config = manifest['config']
    start = config['warmup_minutes']
    end = start + config['measure_minutes']
    counts = dict(station=Counter(), vehicle_model=Counter(), measurement_day=Counter(),
                  hour_of_day=Counter(), soc_band=Counter())
    contexts = 0
    arrivals = set()
    service_starts = set()
    with (folder/'events.csv').open() as stream:
        for row in csv.DictReader(stream):
            key = (row['request_id'], row['leg'], row['token'])
            if row['terminal_record'] == 'arrival':
                arrivals.add(key)
            if row['terminal_record'] == 'service_started':
                service_starts.add(key)
    labels = Counter()
    with (folder/'calibration_contexts.csv').open() as stream:
        for row in csv.DictReader(stream):
            context = json.loads(row['context'])
            at = context['at']
            if not start <= at < end:
                raise ValueError('Context outside measurement window')
            counts['station'][str(context['chosen'])] += 1
            counts['vehicle_model'][context['vehicle_model']] += 1
            counts['measurement_day'][str(int((at-start)//1440)+1)] += 1
            counts['hour_of_day'][str(int((config['initial_hour']+at/60)%24))] += 1
            counts['soc_band'][str(min(90, int(context['soc']//10)*10))] += 1
            key = (context['request_id'],str(context['leg']),context['token'])
            labels['contexts_with_observed_arrival'] += key in arrivals
            labels['contexts_with_observed_service_start'] += key in service_starts
            contexts += 1
    if set(counts['measurement_day']) != {str(day) for day in range(1,8)}:
        raise ValueError('Measurement day coverage incomplete')
    return dict(contexts=contexts, counts={k:dict(v) for k,v in counts.items()},
        observed_labels=dict(labels),
        note='Unobserved/censored outcomes are retained; no missing label is filled with zero.')


def main():
    paired = read(BASE/'PAIRED_COLLECTION_RECEIPT.json')
    summary = dict(source_commit=read(BASE/'COLLECT_PLAN.json')['source_commit'],
                   scientific_acceptance=False, datasets={})
    for mode, job in paired['jobs'].items():
        folder = Path(job['result']['folder'])
        manifest = read(folder/'manifest.json')
        if manifest['status'] != 'complete' or not manifest['dataset_verified']:
            raise ValueError('Dataset is not sealed')
        hashes = manifest['artifact_hashes']
        for name, expected in hashes.items():
            if hashlib.sha256((folder/name).read_bytes()).hexdigest() != expected:
                raise ValueError('Sealed file changed: '+name)
        summary['datasets'][mode] = dict(path=str(folder), source_sha256=manifest['source_sha256'],
            configuration_sha256=manifest['configuration_sha256'], files=len(hashes),
            bytes=sum(path.stat().st_size for path in folder.iterdir() if path.is_file()),
            collection_protocol=manifest['collection_protocol'],
            measurement_validation=read(folder/'measurement_validation.json'),
            payload_validation=read(folder/'payload_validation.json'),
            physical_validation=read(folder/'physical_validation.json'),
            coverage=coverage(folder,manifest), metrics=read(folder/'metrics.json'),
            independent_seeds=1, readiness='Verified raw collection; current BUILD requires three independent seeds of the same mode.')
    (BASE/'FINAL_ANALYSIS.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
    fixed = summary['datasets']['fixed_station']
    robot = summary['datasets']['mobile_robot']
    lines = ['# Kết quả Collect 7 ngày đo — GAMA/RANR',
        '', 'Hai dataset đã hoàn tất và được kiểm chứng trên source đóng băng.',
        'Commit thực thi '+summary['source_commit']+'.',
        '', '| Chỉ tiêu | Fixed station | Mobile robot |', '|---|---:|---:|']
    keys = [
        ('Số intent trong measurement','measurement_intent_count'),
        ('Intent hoàn tất','completed_count'),('Không đúng hạn','not_on_time_count'),
        ('Intent unresolved','unresolved_intent_count'),('Mean wait, phút','mean_wait_min'),
        ('P95 wait theo contract, phút','p95_wait_min'),('Queue lớn nhất','maximum_physical_queue_length'),
        ('Unmet energy, kWh','unmet_kwh'),('Mobility unserved','mobility_unserved_count'),
        ('Payload UTF-8 sent, byte','communication_bytes')]
    for label,key in keys:
        lines.append(f"| {label} | {fixed['metrics'][key]} | {robot['metrics'][key]} |")
    lines += ['', 'Các kế hoạch ngoại sinh và source của hai lượt đã được đối chiếu theo SHA256.',
        'Mỗi lượt có 10.080 phút đo, 360 phút warm-up và 360 phút drain.',
        'Các thay đổi chính gồm sửa tràn bộ đếm, đếm payload UTF-8, cách ly OSGi/native binding và bổ sung xác minh cửa sổ đo/payload.',
        '', 'Source đóng băng và output nằm trong checkout cách ly. Các dataset cũ được giữ nguyên.',
        'Một episode/seed mỗi mode vẫn là một replicate độc lập. Chưa đủ ba seed cho BUILD hiện hành.',
        'Chưa chạy calibration, training hoặc held-out; dataset verification không cấp scientific acceptance.',
        'cs_5 không có cung đi vào tại node gắn trạm; cấu hình GIS và hạ tầng được giữ nguyên.',
        'Tải cs_6, hành vi tài xế, cơ chế Shortest Path, tài nguyên robot và mô hình vật lý được giữ nguyên.',
        'Các FAIL và hạn chế của nhóm recovery lịch sử được lưu riêng trong PYTEST_RECOVERY.log.',
        '', '## Dataset']
    for mode, data in summary['datasets'].items():
        lines += ['', '- '+mode+' — '+data['path'],
            '  '+str(data['files'])+' sealed artifacts, '+str(data['bytes'])+' bytes.',
            '  Context coverage '+json.dumps(data['coverage']['counts']['measurement_day'],ensure_ascii=False)]
    lines += ['', 'Chi tiết và giới hạn phương pháp nằm trong FINAL_ANALYSIS.json và ISSUES.json.']
    (BASE/'FINAL_REPORT.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({mode:dict(path=data['path'],files=data['files'],bytes=data['bytes'])
        for mode,data in summary['datasets'].items()},ensure_ascii=False),flush=True)


if __name__ == '__main__':
    main()
