#!/usr/bin/env python3
"""Derived overnight reports only: no GAMA, signals, retries, locks or checkpoint writes."""
from __future__ import annotations
import argparse
import csv
import importlib.util
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import time

spec=importlib.util.spec_from_file_location('ranr_status',Path(__file__).with_name('ranr-status.py'))
monitor=importlib.util.module_from_spec(spec)
spec.loader.exec_module(monitor)
ROOT=monitor.DEFAULT_ROOT
OUT=ROOT/'reports/overnight_20261121'
STOP=False


def publish_best(data,slots):
    """Export a derived best record only against completed, hashed native validation."""
    for slot in slots:
        if slot['best_vector'] is None:continue
        row=next((x for x in slot['history'] if x.get('validation_fitness_vector')==slot['best_vector']
            and x.get('validation_parameters')==slot['best_parameters']),None)
        if row is None:continue
        path=ROOT/'execution/optimizer'/slot['method']/str(slot['seed'])/'validation'/str(row['evaluations'])/'burst'
        manifest=monitor.read(path/'manifest.json') or {};proof=monitor.read(path/'fitness_validation.json') or {}
        metrics=monitor.read(path/'metrics.json') or {}
        if not (manifest.get('status')=='complete' and proof.get('passed') is True and proof.get('before_fitness') is True
            and manifest.get('parameters',{}).get('parameters')==slot['best_parameters']
            and metrics.get('fitness_vector')==slot['best_vector']):continue
        refs={}
        for name in ['metrics.json','fitness_validation.json','manifest.json']:
            digest=hashlib.sha256((path/name).read_bytes()).hexdigest()
            expected=manifest.get('artifact_hashes',{}).get(name)
            if name!='manifest.json' and digest!=expected:break
            refs[name]=dict(path=str(path/name),sha256=digest)
        if len(refs)!=3:continue
        record=dict(status='AVAILABLE',scope='Derived best fixed-validation candidate; not official training or scientific accuracy',
            method=slot['method'],optimizer_seed=slot['seed'],generation=row['generation'],evaluations=row['evaluations'],
            fitness_vector=slot['best_vector'],parameters=slot['best_parameters'],validation_case='burst',validation_seed=21003,
            native_evidence=refs,optimizer_commit=data.get('optimizer_commit'),official_training=False,MODEL=False,accuracy_target60='FAIL')
        key=hashlib.sha256(json.dumps(record,sort_keys=True).encode()).hexdigest()[:16]
        archive=OUT/('best_validated_'+key+'.json')
        if not archive.exists():atomic(archive,json.dumps(record,indent=2,ensure_ascii=False)+'\n')
        atomic(OUT/'BEST_VALIDATED_CANDIDATE.json',json.dumps(record,indent=2,ensure_ascii=False)+'\n')


def stop(*_):
    global STOP
    STOP=True


def atomic(path,text):
    temporary=path.with_suffix(path.suffix+'.tmp')
    with temporary.open('w') as stream:
        stream.write(text);stream.flush();os.fsync(stream.fileno())
    temporary.replace(path)


def report():
    data=monitor.snapshot(ROOT)
    context=os.path.relpath(ROOT/'reports/overnight_20261121',OUT)
    data['scope']='Derived exploratory observation; no scientific acceptance or execution ownership'
    candidates=[]
    for job in data['jobs']:
        if '/candidates/' not in job['path'] and '/validation/' not in job['path']:continue
        path=ROOT/'execution'/job['path']
        metrics=monitor.read(path/'metrics.json') if job['sealed'] else {}
        manifest=monitor.read(path/'manifest.json') or {}
        candidates.append(dict(**job,fitness=(metrics or {}).get('fitness_vector'),
            operational_objective=(metrics or {}).get('operational_objective'),
            wall_seconds=(metrics or {}).get('wall_seconds'),
            error=manifest.get('error') or manifest.get('reason')))
    data['candidate_results']=candidates
    OUT.mkdir(parents=True,exist_ok=True)
    atomic(OUT/'CURRENT.json',json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    with (OUT/'observations.jsonl').open('a') as stream:
        stream.write(json.dumps(data,ensure_ascii=False,allow_nan=False)+'\n')
    slots=data['checkpoint'].get('slots',[])
    publish_best(data,slots)
    lines=['# Exploratory RANR — báo cáo qua đêm',
        '',f"Snapshot **{monitor.stamp(data['at'])}**. **{data['status']} / {data['stage']}**.",
        '',f"Service `{data['unit']}`: {data['service'].get('ActiveState','chưa xác minh')}/{data['service'].get('SubState','—')}; "
        +(f"heartbeat clock {data['clock_heartbeat_age']:.0f}s trước." if data['clock_active'] else 'clock đã dừng/checkpoint.'),
        f"Deadline **{monitor.stamp(data['deadline'])}**; còn tối đa **{monitor.duration(data['remaining_seconds'])}**. Không gia hạn.",
        '',f"Preflight: **{data['proofs']['preflight']}**. Pilot: **{data['proofs']['pilot']}**. Resume: **{data['proofs']['resume']}**.",
        '',f"Candidates sealed: **{sum(x['sealed'] for x in candidates if '/candidates/' in x['path'])}/{data.get('maximum_candidate_evaluations',12)}** theo contract (giới hạn trên, còn phụ thuộc ngân sách); "
        f"fixed validations sealed: **{sum(x['sealed'] for x in candidates if '/validation/' in x['path'])}/{data.get('maximum_fixed_validations',3)}**."]
    progression=io.StringIO()
    writer=csv.writer(progression)
    writer.writerow(['method','optimizer_seed','generation','evaluations','candidate_fitness','fixed_validation_fitness','validation_parameters'])
    for slot in slots:
        lines.extend(['',f"CMA updates đã ghi checkpoint: **{slot['updates']}**; generations đã fixed validation: **{slot['validated_generations']}**; "
            f"pending candidates {slot['pending_candidates']}; pending validation {slot['pending_validation']}."])
        if slot['best_vector'] is not None:
            lines.extend(['',f"Best fixed-validation fitness: `{slot['best_vector']}`.",
                f"Best parameters (20 coefficients): `{slot['best_parameters']}`."])
        else:lines.extend(['','Best candidate đã fixed validation: **PENDING**.'])
        for row in slot['history']:
            writer.writerow([slot['method'],slot['seed'],row['generation'],row['evaluations'],
                json.dumps(row['fitness_vector']),json.dumps(row.get('validation_fitness_vector')),json.dumps(row.get('validation_parameters'))])
    if data['checkpoint'].get('error'):lines.extend(['',data['checkpoint']['error']])
    lines.extend(['','|Episode|State|Sealed|Fitness native|Phút mô phỏng|','|---|---|---|---|---|'])
    for item in candidates:
        state=('INTERRUPTED / pending resume' if item['status']=='failed' and item.get('error_type') in ('InterruptedError','interrupted') else item['status'])
        lines.append(f"|{item['path']}|{state}|{item['sealed']}|{item['fitness'] or 'PENDING'}|{item['simulated_minutes']}/{item['horizon']}|")
    if data['at']>=data['deadline']:lines.extend(['','**Cửa sổ native đã hết: AUTHORIZATION_REQUIRED cho native mới. Báo cáo chỉ tiếp tục đọc shutdown; không gia hạn execution.**'])
    if data.get('codex_quota'):
        q=data['codex_quota'];lines.extend(['',f"Codex quota **{q['mode']}**, còn **{q.get('remaining_percent')}%**, độc lập ngân sách native; continuation guard: `{data.get('autonomy_guard')}`.",
            '[Persistent task queue và handoff](../../autonomy/HANDOFF.md).'])
    lines.extend(['','Fitness của candidate chưa fixed validation không được coi là best validated candidate. Generation đã tell nhưng validation chưa hoàn tất được ghi riêng. Số checkpoint evaluations tăng theo toàn generation; sealed files đếm từng episode.',
        '',f"Lý do/lỗi controller: `{data['reason']}`.",
        '',f"Log: `{data['controller_log']}`.",
        '', '**Scientific accuracy 60s: FAIL. MODEL/official training: BLOCKED.** Exploratory dùng seed11003 cho candidates và21003 cho fixed validation; historical accuracy900101 không phải paired baseline cho các lượt này.',
        '', f"Source optimizer{str(data.get('optimizer_commit','—'))[:8]}, native26b2acea; calibration v5 và historical evidence giữ nguyên. Native JVM limit={data.get('maximum_native_JVMs',2)}. Báo cáo này chỉ đọc execution; không gửi signal, giữ execution lock hoặc retry/khởi chạy native.",
        '', f'[Scientific audit]({context}/SCIENTIFIC_ACCURACY_VI.md) · [Reliability audit]({context}/RELIABILITY_VI.md) · [Baseline context]({context}/BASELINE_COMPARISON_VI.md) · [Resume procedure]({context}/RESUME_PROCEDURE_VI.md) · [Fitness progression](FITNESS_PROGRESSION.csv) · [Best validated](BEST_VALIDATED_CANDIDATE.json) · [Live JSON](CURRENT.json).'])
    atomic(OUT/'CURRENT_VI.md','\n'.join(lines)+'\n')
    atomic(OUT/'FITNESS_PROGRESSION.csv',progression.getvalue())
    return data


def main():
    global OUT
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--watch',action='store_true')
    parser.add_argument('--output',type=Path,default=OUT,help='Derived report directory; original snapshots remain available')
    args=parser.parse_args()
    OUT=args.output.resolve()
    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)
    while True:
        data=report()
        print(f"{monitor.stamp(data['at'])} {data['status']}/{data['stage']} sealed={data['sealed_jobs']}",flush=True)
        if not args.watch or STOP:break
        # Read-only reporting can finish after native deadline to capture shutdown.
        if data['at']>=data['deadline']+90:break
        for _ in range(60):
            if STOP:break
            time.sleep(1)
    if STOP:report()


if __name__=='__main__':main()
