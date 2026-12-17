#!/usr/bin/env python3
"""Persistent RANR task/quota supervision. Never starts/stops a GAMA executor."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from datetime import datetime,timezone,timedelta
import fcntl
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import time

WORKSPACE=Path(__file__).resolve().parents[1]
NATIVE=WORKSPACE/'outputs/gama_ranr/work_end_to_end/event_recovery_20261110/exploratory_preparation_20261121'
AUTONOMY_DIR=NATIVE/'autonomy'
ZONE=timezone(timedelta(hours=7))
RPC_METHODS={'initialize','account/rateLimits/read','thread/read','thread/turns/list'}


def read(path,default=None):
    try:return json.loads(Path(path).read_text())
    except (OSError,ValueError):return default


def atomic(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(path.suffix+'.tmp')
    text=value if isinstance(value,str) else json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n'
    with temporary.open('w') as stream:
        stream.write(text);stream.flush();os.fsync(stream.fileno())
    temporary.replace(path)


def sha(value):return hashlib.sha256(value).hexdigest()
def fingerprint(value):return sha(json.dumps(value,sort_keys=True,allow_nan=False).encode())
def stamp(epoch):return datetime.fromtimestamp(epoch,ZONE).isoformat()


def token(pid):
    fields=(Path('/proc')/str(pid)/'stat').read_text().rsplit(')',1)[1].split()
    return dict(pid=int(pid),start_ticks=fields[19],boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip())


def alive(owner):
    try:return bool(owner) and token(owner['pid'])==owner
    except (OSError,KeyError,IndexError):return False


class RPC:
    """Supported metadata-only stdio protocol; no model turns or credential extraction."""
    def __init__(self,binary):
        self.process=subprocess.Popen([binary,'app-server','--listen','stdio://'],stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
        self.selector=selectors.DefaultSelector();self.selector.register(self.process.stdout,selectors.EVENT_READ)
        self.buffer=b'';self.counter=0
        try:
            self.call('initialize',dict(clientInfo=dict(name='ranr_quota_supervisor',version='1.0.0')))
            self.send(dict(method='initialized'))
        except BaseException:self.close();raise

    def send(self,value):
        self.process.stdin.write((json.dumps(value)+'\n').encode());self.process.stdin.flush()

    def call(self,method,params=None):
        if method not in RPC_METHODS:raise ValueError('Metadata RPC method not allowed')
        self.counter+=1;number=self.counter
        request=dict(id=number,method=method)
        if params is not None:request['params']=params
        self.send(request);deadline=time.monotonic()+20
        while time.monotonic()<deadline:
            while b'\n' in self.buffer:
                line,self.buffer=self.buffer.split(b'\n',1)
                if not line:continue
                value=json.loads(line)
                if value.get('id')==number and 'method' not in value:
                    if 'error' in value:raise RuntimeError('RPC error code '+str(value['error'].get('code')))
                    return value['result']
            for key,_ in self.selector.select(timeout=.5):
                chunk=os.read(key.fileobj.fileno(),65536)
                if not chunk:raise RuntimeError('Metadata RPC closed')
                self.buffer+=chunk
        raise TimeoutError('Metadata RPC timeout')

    def close(self):
        self.selector.close()
        if self.process.stdin:
            try:self.process.stdin.close()
            except OSError:pass
        try:self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
        if self.process.stdout:self.process.stdout.close()


def classify_quota(response,now,bucket='codex'):
    """Percent remaining, conservative across this bucket's actual windows only."""
    result=dict(mode='UNKNOWN',remaining_percent=None,observed_at=now,source='account/rateLimits/read',bucket=bucket)
    if not isinstance(response,dict):return {**result,'reason':'No supported response'}
    limits=response.get('rateLimitsByLimitId')
    snapshot=limits.get(bucket) if isinstance(limits,dict) else None
    if snapshot is None:
        candidate=response.get('rateLimits')
        if isinstance(candidate,dict) and candidate.get('limitId') in (bucket,None):snapshot=candidate
    if not isinstance(snapshot,dict):return {**result,'reason':'Requested quota bucket unavailable'}
    windows={}
    for name in ['primary','secondary']:
        value=snapshot.get(name)
        if value is None:continue
        if not isinstance(value,dict):return {**result,'reason':'Malformed quota window'}
        used=value.get('usedPercent');reset=value.get('resetsAt')
        if type(used) not in (int,float) or not math.isfinite(used) or not 0<=used<=100:
            return {**result,'reason':'Invalid supported usedPercent'}
        if reset is not None and (type(reset) not in (int,float) or not math.isfinite(reset)):
            return {**result,'reason':'Invalid reset timestamp'}
        if reset is not None and reset<=now and used>0:
            return {**result,'reason':'Window timestamp passed; fresh restored quota not established'}
        windows[name]=dict(usedPercent=used,remainingPercent=100-used,resetsAt=reset,
            windowDurationMins=value.get('windowDurationMins'))
    blocked=(response.get('ordinaryUsageAllowed') is False or snapshot.get('spendControlReached') is True
        or snapshot.get('rateLimitReachedType') is not None)
    if not windows and not blocked:return {**result,'reason':'No metered percentage windows'}
    remaining=min(x['remainingPercent'] for x in windows.values()) if windows else None
    if blocked or remaining==0:mode='WAIT'
    elif remaining<=5:mode='CHECKPOINT_HANDOFF'
    elif remaining<=20:mode='ECONOMY'
    else:mode='NORMAL'
    return {**result,'mode':mode,'remaining_percent':remaining,'windows':windows,
        'ordinary_usage_allowed':response.get('ordinaryUsageAllowed'),
        'server_limit_state':snapshot.get('rateLimitReachedType'),'server_blocked':blocked,
        'reason':'Official backend quota response; credits balance is not a percentage'}


def officially_restored(previous,current):
    if previous.get('mode') not in ('WAIT','CHECKPOINT_HANDOFF') or current.get('mode') not in ('NORMAL','ECONOMY'):return False
    if previous.get('bucket')!=current.get('bucket') or current['observed_at']<=previous['observed_at']:return False
    # Time passage alone is never a quota reset; require changed official window data.
    return any(name in current.get('windows',{}) and (
        value['usedPercent']>current['windows'][name]['usedPercent'] or
        (value.get('resetsAt') is not None and current['windows'][name].get('resetsAt') is not None
         and current['windows'][name]['resetsAt']>value['resetsAt']))
        for name,value in previous.get('windows',{}).items()) or (
        previous.get('server_blocked') is True and current.get('server_blocked') is False)


TASKS=[
 ('preserve_native',0,'Giữ một execution owner và native work đang chạy tốt',[], 'Kiểm tra live service/locks; không restart hoặc duplicate'),
 ('preflight',1,'Native60s nonzero/repeatability theo contract',[], 'Reuse preflight PASS nếu dependencies còn hợp lệ'),
 ('first_update',1,'Generation đầu đủ4sealed và genuine CMA tell',['preflight'],'Đọc optimizer.countiter và generation evidence'),
 ('fixed_validation',1,'Fixed native validation cho candidate đã chọn',['first_update'],'Chờ existing native validation; không chạy cạnh tranh'),
 ('resume_rng',1,'Native SIGTERM/checkpoint/resume/RNG acceptance',['fixed_validation'],'Đợi controller nghiệm thu native pilot và next population'),
 ('pilot',1,'Nghiệm thu native CMA pilot4candidates+1validation',['fixed_validation','resume_rng'],'Dùng receipt native controller, không dùng engineering PASS thay thế'),
 ('optimization',1,'Tiếp tục cùng checkpoint tới tối đa12evaluations/3generations trong grant',['pilot'],'Để controller tiếp tục; không đổi hyperparameters hoặc budget'),
 ('best_candidate',1,'Best fitness/parameters có fixed native validation',['fixed_validation'],'Đọc best trong checkpoint và giữ native references'),
 ('deadline_stop',0,'Checkpoint và dừng native trước03:58:06+07',['preserve_native'],'Theo dõi controller stop; không gia hạn hoặc reset'),
 ('accuracy_research',3,'Tiếp tục root-cause investigation accuracy60s',[],'Phân tích offline clock/SOC/mobility/dispatch/station facts; tách causal claims'),
 ('accuracy_native_revalidation',3,'Controlled fixtures/recovery và full accuracy khi có quyền',['accuracy_research'],'Không dùng exploratory grant cho TrackA; cần native authorization phù hợp'),
 ('reliability',3,'Kiểm toán checkpoint, crash, duplicate, resources và performance',[],'Đối chiếu live handoff/RNG và timings; giữ source đang chạy frozen'),
 ('scientific_pipeline',4,'Predictive36/MODEL/readiness/design/performance/official-training gates',['accuracy_native_revalidation'],'Giữ BLOCKED khi accuracy FAIL; không chạy720heldout'),
 ('reporting',2,'Lưu fitness progression, blockers và handoff bền vững',[],'Cập nhật reports/overnight và queue theo evidence'),
 ('future_native_grant',4,'Resume native cho lần cấp budget tiếp theo',['deadline_stop'],'AUTHORIZATION_REQUIRED sau deadline; giữ checkpoint và identity migration plan'),
 ('quota_source',2,'Đọc quota thực qua API Codex được hỗ trợ',[],'account/rateLimits/read; UNKNOWN nếu không xác minh được'),
 ('quota_supervisor',2,'NORMAL/ECONOMY/CHECKPOINT_HANDOFF/WAIT/RESUME bền vững',['quota_source'],'Không để quota Codex điều khiển hoặc tăng native budget'),
 ('agent_continuation',2,'Resume đúng Codex thread sau official restoration khi an toàn',['quota_supervisor'],'Không dùng --last; chặn khi harness/agent khác còn sống hoặc auth/quota UNKNOWN'),
 ('calibration_applicability',4,'Calibrationv5 applicability và empirical/predictive scope',['accuracy_native_revalidation'],'Giữ scoped prior import PASS riêng; không cấp empirical certificate từ native suite'),
 ('full_fleet_physics',3,'Root-cause recovery và full-fleet native physics trên5timesteps',['accuracy_research'],'Reuse valid fixtures; chỉ revalidate dependencies bị ảnh hưởng với grant thích hợp'),
 ('predictive_36',4,'Hoàn thành36predictive validation episodes',['accuracy_native_revalidation','calibration_applicability'],'BLOCKED bởi scientific accuracy và native authorization'),
 ('model_acceptance',4,'Nghiệm thu MODEL VALIDATED',['predictive_36','full_fleet_physics','gui_headless_acceptance'],'Không dùng exploratory pilot thay MODEL acceptance'),
 ('official_optimizer_smoke',4,'Native CMA smoke/RNG/checkpoint-resume theo official protocol',['model_acceptance'],'Exploratory4candidates không thay full official smoke'),
 ('gui_headless_acceptance',4,'GUI/headless và locked configuration acceptance',['full_fleet_physics'],'Cần source/config hiện hành và evidence phù hợp trước MODEL acceptance'),
 ('development_freeze',4,'Development/design freeze và13pre-training gates',['model_acceptance','gui_headless_acceptance'],'Giữ mọi gate chưa nghiệm thu BLOCKED/PENDING'),
 ('performance_72h',4,'Full-workload performance feasibility cho72h active training',['development_freeze'],'Timings exploratory không thay72full-workload benchmark'),
 ('official_training',4,'Official CMA-ES chỉ sau đủ gate và quyền phù hợp',['official_optimizer_smoke','development_freeze','performance_72h'],'AUTHORIZATION_REQUIRED: grant hiện tại chỉ exploratory, không720heldout'),
]


def seed_queue(config):
    return dict(schema=1,mission_id=config['mission_id'],objective='Continue the existing RANR end-to-end mission; never reset/reduce original scope',
        original_requests=config['original_requests'],native_deadline_epoch=config['native_deadline_epoch'],
        official_training=False,held_out_720=False,tasks=[dict(id=i,objective=o,priority=p,state='PENDING',
            dependencies=d,evidence=[],checkpoint=None,next_action=n) for i,p,o,d,n in TASKS])


def native_snapshot():
    cached=read(NATIVE/'reports/overnight_20261121/CURRENT.json')
    if cached and time.time()-cached['at']<=120:return cached
    spec=importlib.util.spec_from_file_location('ranr_status',WORKSPACE/'scripts/ranr-status.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.snapshot(NATIVE)


def registered_lane_states(queue,now):
    """Read actual grant bindings for reporting; never launch or alter a budget."""
    result={}
    for lane,reference in queue.get('active_native_grants',{}).items():
        try:
            path=Path(reference['path']);raw=path.read_bytes()
            if sha(raw)!=reference['sha256']:raise ValueError('Grant hash changed')
            grant=json.loads(raw);contract=grant['contract'];decision=grant['user_decision']
            if not grant.get('approved') or grant.get('lane')!=lane or grant.get('official_training'):
                raise ValueError('Wrong grant scope')
            if grant.get('max_native_JVMs',grant.get('maximum_native_JVMs'))!=1:
                raise ValueError('Registered lane requires one JVM')
            for item in (contract,decision):
                if sha(Path(item['path']).read_bytes())!=item['sha256']:raise ValueError('Bound file changed')
            start,end,allowance=grant['starts_at'],grant['deadline_epoch'],grant['allowance_seconds']
            if any(type(x) not in (int,float) or not math.isfinite(x) for x in (start,end,allowance)):
                raise ValueError('Invalid absolute grant window')
            if not 0<end-start<=allowance or allowance>(25200 if lane=='A' else 43200):
                raise ValueError('Grant window/allowance exceeds registered policy')
            state='REGISTERED_WAITING' if now<start else ('AUTHORIZATION_EXPIRED' if now>=end else 'AUTHORIZED_WINDOW')
            root=Path(contract['path']).parent
            progress=read(root/('state.json' if lane=='A' else 'EXPLORATORY_TRAINING_STATUS.json')) or {}
            result[lane]=dict(state=state,execution_status=progress.get('status','NOT_STARTED'),
                              phase=progress.get('phase',progress.get('stage')),deadline_epoch=end,
                              grant_path=str(path),scope='Read-only grant/execution reporting; live controller owns admission')
        except (OSError,ValueError,KeyError,TypeError) as error:
            result[lane]=dict(state='INVALID_GRANT_BINDING',reason=str(error))
    return result


def registered_live_native(queue,lanes,now):
    """Report an already owned B executor; never admit, signal, or resume it.

    The historical parent snapshot cannot describe a migrated fork. Bind this
    view to its actual grant, fresh report, process token and service cgroup.
    """
    if lanes.get('B',{}).get('state') not in ('AUTHORIZED_WINDOW','AUTHORIZATION_EXPIRED'):return None
    try:
        grant=read(queue['active_native_grants']['B']['path'])
        root=Path(grant['contract']['path']).parent
        report=read(Path(queue['current_report']).with_name('CURRENT.json'))
        if not report or report.get('mission')!=queue['mission_id']:return None
        current=report['B'];owner=read(root/'execution/owner.json')
        running=current['status']=='RUNNING'
        terminal=current['status'] in ('COMPLETE','CHECKPOINTED_STOP','BUDGET_EXHAUSTED','BUDGET_LIMITED')
        if not (running or terminal) or current['deadline']!=grant['deadline_epoch']:return None
        if running and (lanes['B']['state']!='AUTHORIZED_WINDOW' or not -5<=now-report['at']<=120):return None
        identity={key:owner[key] for key in ('pid','start_ticks','boot_id')}
        service=owner['service']
        if not service.startswith('gama-ranr-exploratory-e0fork-'):return None
        checkpoint=current['checkpoint']
        if running:
            if not alive(identity):return None
            cgroup=(Path('/proc')/str(owner['pid'])/'cgroup').read_text()
            if not any(service in line.split('/') for line in cgroup.splitlines()):return None
        else:
            if alive(identity):return None
            journal=read(root/'execution/budget_fork/training_time.json')
            if not journal or journal.get('active') is not False:return None
            if sha((root/'execution/optimizer/checkpoint.pkl').read_bytes())!=checkpoint['checkpoint_sha256']:return None
            processes=subprocess.run(['ps','-C','java','-o','pid='],capture_output=True,text=True,timeout=3)
            if processes.returncode not in (0,1) or processes.stdout.strip():return None
            unit=subprocess.run(['systemctl','--user','show',service,'-pActiveState','--value'],capture_output=True,text=True,timeout=3)
            if unit.returncode!=0 or unit.stdout.strip() not in ('inactive','failed'):return None
        return dict(status=current['status'],stage=current['stage'],service=service,
            updates=checkpoint['updates'],validated_generations=checkpoint['validated_generations'],
            candidate_sealed=20+len(current['new_sealed_candidates']),maximum_candidate_evaluations=28,
            maximum_native_JVMs=1,best_fitness=current['best']['fitness'],
            best_parameters=current['best']['parameters'],checkpoint=str(root/'execution/optimizer/checkpoint.pkl'),
            checkpoint_sha256=checkpoint['checkpoint_sha256'],deadline_epoch=grant['deadline_epoch'],
            native_remaining_seconds=max(0,grant['deadline_epoch']-now),lane='B',
            report_at=report['at'],owner=identity,shutdown_verified=terminal,
            scope='Owned live E0 fork; remaining is an absolute-window upper bound, not a budget refund')
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):return None


def research_snapshot(queue,now):
    """Observe separately approved S/C work; never create admission or budgets."""
    result={}
    report=read(queue.get('research_current_report','')) or {}
    if report.get('mission')!=queue['mission_id'] or not -5<=now-report.get('at',0)<=120:return result
    for lane,item in queue.get('actual_research_grants',{}).items():
        try:
            raw=Path(item['path']).read_bytes();grant=json.loads(raw)
            if sha(raw)!=item['sha256'] or grant.get('approved') is not True:raise ValueError('Changed actual research grant')
            if grant.get('mission')!=queue['mission_id'] or grant.get('max_native_JVMs')!=1 or grant.get('CMA') or grant.get('official_training'):raise ValueError('Wrong scope')
            for ref in (grant['contract'],grant['user_decision']):
                if sha(Path(ref['path']).read_bytes())!=ref['sha256']:raise ValueError('Changed research binding')
            window='REGISTERED_WAITING' if now<grant['starts_at'] else 'EXPIRED' if now>=grant['deadline_epoch'] else 'AUTHORIZED_WINDOW'
            observed=report.get(lane,{})
            result[lane]=dict(window=window,status=observed.get('startup',observed.get('status','NOT_STARTED')),
                result=observed.get('result'),completed=len(observed.get('completed',[])),grant_path=item['path'],deadline=grant['deadline_epoch'])
        except (OSError,ValueError,KeyError,TypeError) as error:result[lane]=dict(window='INVALID_BINDING',error=str(error))
    return result


def standing_authority(queue):
    """New explicit user authority supersedes internal grants, never scientific gates."""
    item=queue.get('standing_authorization')
    if not item:return None
    try:
        raw=Path(item['path']).read_bytes();value=json.loads(raw)
        if sha(raw)!=item['sha256'] or value.get('approved') is not True:return None
        if value.get('mission')!=queue['mission_id']:return None
        decision=value['user_decision']
        if sha(Path(decision['path']).read_bytes())!=decision['sha256']:return None
        return value
    except (OSError,ValueError,KeyError,TypeError):return None


def apply_standing_authority(queue,now):
    value=standing_authority(queue)
    if value is None:return
    tasks={t['id']:t for t in queue['tasks']}
    evidence=queue['standing_authorization']['path']
    queue['native_authority_scope']='STANDING_USER_AUTHORITY; internal deadlines/count/JVM/72h restrictions superseded'
    queue['official_training_authorized']=True
    queue.setdefault('official_training',False) # preserve actual execution state; authority never creates readiness
    for task in tasks.values():
        if task['state']=='AUTHORIZATION_REQUIRED':
            task.setdefault('authorization_history',[])
            if not task['authorization_history']:
                task['authorization_history'].append(dict(state=task['state'],next_action=task['next_action'],at=now))
            task['state']='PENDING'
            task['next_action']='Authorized by standing user decision. Inspect scientific/technical dependencies and existing controllers before dispatch.'
            if evidence not in task['evidence']:task['evidence'].append(evidence)
    tasks['future_native_grant'].update(state='PASS',next_action='Standing authority active; do not request expired internal grants again.')
    tasks['future_native_grant']['evidence']=[evidence]
    official=tasks['official_training']
    if official['state'] not in ('RUNNING','PASS','COMPLETED'):
        missing=[key for key in official['dependencies'] if tasks.get(key,{}).get('state') not in ('PASS','COMPLETED')]
        official.update(state='BLOCKED' if missing else 'PENDING',next_action='Authority granted; close scientific dependencies then dispatch through verified native launch: '+', '.join(missing))
    if evidence not in official['evidence']:official['evidence'].append(evidence)
    tasks['performance_72h'].setdefault('historical_objective',tasks['performance_72h']['objective'])
    tasks['performance_72h']['objective']='Measured runtime/resource feasibility; historical 72h execution ceiling superseded'
    location=queue.get('standing_execution_root')
    if location:
        live=read(Path(location)/'STATUS.json') or {}
        queue['standing_execution']=live
        if live.get('status')=='RUNNING':
            tasks['preserve_native'].update(state='RUNNING',evidence=[str(Path(location)/'STATUS.json')],next_action='Keep standing native A/B controller untouched; no duplicate jobs.')
            stop=tasks['deadline_stop'];stop.setdefault('historical_objective',stop['objective'])
            stop.update(state='RUNNING',objective='Safe stop/checkpoint on user request, technical/scientific failure or registered stopping criterion; internal deadlines superseded',next_action='Standing service owns safe stop; CONTROL.json stop_requested or supported service SIGTERM, no arbitrary clock stop.')
        throughput=read(Path(location)/'THROUGHPUT_STATUS.json') or {}
        if 'dynamic_resource_throughput' in tasks and throughput:
            tasks['dynamic_resource_throughput'].update(state='RUNNING' if throughput.get('status')=='RUNNING' else ('PASS' if throughput.get('status')=='COMPLETED' else 'BLOCKED'),next_action='Read throughput controller state and measured serial/concurrent results; waiting for controlled A/B is intentional.',evidence=[str(Path(location)/'THROUGHPUT_STATUS.json')])


def update_tasks(queue,native,quota,now):
    tasks={t['id']:t for t in queue['tasks']}
    if len(tasks)!=len(queue['tasks']):raise ValueError('Duplicate task ID; refuse ambiguous mission state')
    registered=queue.get('registered_task_ids',[i for i,_,_,_,_ in TASKS[:18]])
    if any(i not in tasks for i in registered):raise ValueError('Original mission tasks removed; refuse replacement')
    # Add explicit inherited pipeline tasks without replacing existing objectives/progress.
    for i,p,o,d,n in TASKS:
        if i not in tasks:
            task=dict(id=i,objective=o,priority=p,state='PENDING',dependencies=d,evidence=[],checkpoint=None,next_action=n)
            queue['tasks'].append(task);tasks[i]=task
    queue['registered_task_ids']=[t['id'] for t in queue['tasks']]
    def set_task(key,state,evidence,checkpoint=None):
        tasks[key].update(state=state,evidence=evidence,checkpoint=checkpoint)
    proof=native['proofs'];checkpoint=str(NATIVE/'execution/optimizer/checkpoint.pkl')
    slots=native['checkpoint'].get('slots',[]);slot=slots[0] if slots else {}
    active=native['status']=='RUNNING' and native.get('owner_alive') is True
    terminal=(not active and native.get('clock_active') is False and not native.get('java_pids')
        and native['service'].get('ActiveState')!='active' and bool(slots)
        and native['status'] in ('COMPLETE','CHECKPOINTED_STOP','BUDGET_EXHAUSTED','BUDGET_LIMITED'))
    set_task('preserve_native','RUNNING' if active else ('PASS' if terminal else 'BLOCKED'),[str(NATIVE/'execution/owner.json')],checkpoint)
    set_task('preflight','PASS' if proof['preflight']=='PASS' else 'PENDING',[str(NATIVE/'SIMULATOR_60S_PREFLIGHT.json')])
    set_task('first_update','PASS' if slot.get('updates',0)>=1 else 'PENDING',[checkpoint,str(NATIVE/'execution/optimizer/RANR-AW/41001/generations/0.json')],checkpoint)
    set_task('fixed_validation','PASS' if slot.get('validated_generations',0)>=1 else ('RUNNING' if slot.get('pending_validation') else 'PENDING'),[checkpoint],checkpoint)
    for task,name,path in [('resume_rng','resume','OPTIMIZER_RESUME_AUDIT.json'),('pilot','pilot','CMA_NATIVE_PILOT_RESULTS.json')]:
        set_task(task,'PASS' if proof[name]=='PASS' and proof['pilot']=='PASS' else 'PENDING',[str(NATIVE/path)],checkpoint)
    set_task('optimization','PASS' if native['status']=='COMPLETE' else ('RUNNING' if native['stage']=='EXPLORATORY_OPTIMIZATION' and active else 'BLOCKED'),[checkpoint],checkpoint)
    set_task('best_candidate','PASS' if slot.get('best_vector') is not None else 'PENDING',[checkpoint],checkpoint)
    set_task('deadline_stop','PASS' if terminal else ('RUNNING' if active else 'BLOCKED'),[native.get('budget_journal',str(NATIVE/'execution/budget/training_time.json'))],checkpoint)
    set_task('accuracy_native_revalidation','AUTHORIZATION_REQUIRED',[str(NATIVE.parent/'pressure_revalidation_20261121/CURRENT_BLOCKERS_VI.md')])
    set_task('scientific_pipeline','BLOCKED',[str(NATIVE.parent/'pressure_revalidation_20261121/READINESS_13_GATES.md')])
    for task in ['calibration_applicability','full_fleet_physics','predictive_36','model_acceptance','official_optimizer_smoke','gui_headless_acceptance','development_freeze','performance_72h']:
        if not standing_authority(queue) or tasks[task]['state'] not in ('RUNNING','PASS','COMPLETED'):
            set_task(task,'BLOCKED',[str(NATIVE.parent/'pressure_revalidation_20261121/READINESS_13_GATES.md')])
    if not standing_authority(queue):
        set_task('official_training','AUTHORIZATION_REQUIRED',[str(NATIVE/'EXPLORATORY_EXECUTION_CONTRACT_runtime_revision1.json')])
    # These remain research missions, not completed merely because a report exists.
    if tasks['accuracy_research']['state']=='PENDING':
        set_task('accuracy_research','RUNNING',[str(NATIVE/'reports/overnight_20261121/SCIENTIFIC_ACCURACY_VI.md'),str(NATIVE/'reports/overnight_20261121/CLOCK_CALLGRAPH.json')])
    if tasks['reliability']['state']=='PENDING':
        set_task('reliability','RUNNING',[str(NATIVE/'reports/overnight_20261121/ACTUAL_HANDOFF_CONTINUITY.json'),str(NATIVE/'reports/overnight_20261121/RELIABILITY_VI.md')],checkpoint)
    set_task('future_native_grant','AUTHORIZATION_REQUIRED' if now>=queue['native_deadline_epoch'] else 'PENDING',[str(NATIVE/'reports/overnight_20261121/RESUME_PROCEDURE_VI.md')],checkpoint)
    set_task('quota_source','PASS' if quota['mode']!='UNKNOWN' else 'BLOCKED',[str(AUTONOMY_DIR/'QUOTA_STATE.json')])
    set_task('quota_supervisor','RUNNING',[str(AUTONOMY_DIR/'SUPERVISOR_STATE.json')])
    set_task('reporting','RUNNING',[queue.get('current_report',str(NATIVE/'reports/overnight_20261121/CURRENT_VI.md')),str(AUTONOMY_DIR/'HANDOFF.md')])
    queue.update(updated_at=now,status='ACTIVE',native_state=dict(status=native['status'],stage=native['stage'],
        service=native['unit'],updates=slot.get('updates',0),validated_generations=slot.get('validated_generations',0),
        best_fitness=slot.get('best_vector'),best_parameters=slot.get('best_parameters'),
        candidate_sealed=sum(j['sealed'] for j in native['jobs'] if '/candidates/' in j['path']),
        maximum_candidate_evaluations=native.get('maximum_candidate_evaluations',12),
        maximum_native_JVMs=native.get('maximum_native_JVMs',2),
        native_remaining_seconds=native['remaining_seconds'],checkpoint=checkpoint),quota_mode=quota['mode'])
    lanes=registered_lane_states(queue,now)
    for lane,observed in lanes.items():
        queue.setdefault('execution_lanes',{}).setdefault(lane,{}).update(observed)
    authorized=[row for row in lanes.values() if row['state'] in ('AUTHORIZED_WINDOW','REGISTERED_WAITING')]
    if authorized:
        set_task('future_native_grant','PASS',[row['grant_path'] for row in authorized],checkpoint)
    scientific=lanes.get('A',{})
    if scientific.get('state')=='AUTHORIZED_WINDOW':
        set_task('accuracy_native_revalidation','RUNNING' if scientific.get('execution_status')=='RUNNING' else 'PENDING',
                 [scientific['grant_path'],queue.get('current_report','')])
    live=registered_live_native(queue,lanes,now)
    queue['live_native_state']=live
    if live:
        evidence=[queue['current_report'],str(Path(live['checkpoint']).parents[1]/'owner.json')]
        running=live['status']=='RUNNING'
        for key in ('preserve_native','deadline_stop'):
            set_task(key,'RUNNING' if running else 'PASS',evidence,live['checkpoint'])
        set_task('optimization','PASS' if live['status']=='COMPLETE' else ('RUNNING' if running else 'PENDING'),evidence,live['checkpoint'])
        if 'further_CMA_deferred' in tasks:
            set_task('further_CMA_deferred','PASS' if live['status']=='COMPLETE' else ('RUNNING' if running else 'AUTHORIZATION_REQUIRED'),evidence,live['checkpoint'])
        tasks['deadline_stop'].setdefault('historical_objective',tasks['deadline_stop']['objective'])
        tasks['deadline_stop']['objective']='Checkpoint và dừng native trong actual grant đang có hiệu lực'
        root=Path(live['checkpoint']).parents[2]
        migration=read(root/'execution/MIGRATION_ACCEPTANCE.json') or {}
        if 'cma_registered_fork' in tasks and migration.get('status')=='PASS':
            set_task('cma_registered_fork','PASS',[str(root/'execution/MIGRATION_ACCEPTANCE.json')],live['checkpoint'])
        acceptance=read(root/'OPTIMIZER_RESUME_AUDIT.json') or {}
        if 'cma_fork_native_acceptance' in tasks:
            set_task('cma_fork_native_acceptance','PASS' if acceptance.get('status')=='PASS' else 'RUNNING',
                     [str(root/'OPTIMIZER_RESUME_AUDIT.json')],live['checkpoint'])
    research=research_snapshot(queue,now);queue['research_execution']=research
    for lane,observed in research.items():
        if observed['window'] in ('AUTHORIZED_WINDOW','REGISTERED_WAITING'):
            set_task('future_native_grant','PASS',[observed['grant_path']])
        keys=['accuracy_native_revalidation'] if lane=='S' else ['matched_baseline_evaluation','multiseed_evaluation']
        state='PENDING'
        if observed.get('result') in ('PASS','FAIL'):state=observed['result']
        elif lane=='C' and observed.get('completed')==5:state='PASS'
        elif observed.get('status') in ('NATIVE_DRIVER_RUNNING','RUNNING'):state='RUNNING'
        elif observed.get('status') in ('FAILED','OWNER_NOT_ALIVE','TECHNICAL_START_OR_DRIVER_FAILURE','CONTINUATION_NOT_OBSERVED'):state='BLOCKED'
        elif observed['window']=='EXPIRED':state='AUTHORIZATION_REQUIRED'
        if state in ('RUNNING','PENDING','PASS','FAIL','BLOCKED','AUTHORIZATION_REQUIRED'):
            for key in keys:
                set_task(key,state,[observed['grant_path'],queue['research_current_report']])
                directory=Path(queue['research_current_report']).parent
                names=('S_ORIGINAL_REPLAY.json','S_TARGETED_CORRECTION.md','S_ACTUAL_FULL_WITNESSES.json','S_NEW_FULL_QUEUE_REPLAY.json') if lane=='S' else ('C_PAIR_COHORT_METRICS.json','C_VALUE_DIAGNOSIS.json')
                tasks[key]['evidence'].extend(str(directory/name) for name in names if (directory/name).exists())
                tasks[key]['research_scope']=('One same-source No-P2P900101/P01 full pair; not global accuracy/MODEL acceptance' if lane=='S' else 'Five frozen E0 evaluations; completion is not generalization PASS')
                tasks[key]['next_action']=('Read S result and sealed diagnostics; no scientific retry or global gate transfer' if lane=='S' and observed.get('result') in ('PASS','FAIL') else 'Existing S service owns full60; preserve the live JVM' if lane=='S' and state=='RUNNING' else 'Wait for actual S window/guards; no duplicate launch' if lane=='S' else 'Read paired value, lexicographic priorities and descriptive two-seed screen; no CMA update' if observed.get('completed')==5 else 'Existing C timer/controller owns the five frozen jobs; no duplicate or early launch')
                if lane=='S':tasks['accuracy_research']['next_action']=tasks[key]['next_action']+'; retain separate P03/motion/global-method work'
        if state=='RUNNING':
            for key in ('preserve_native','deadline_stop'):set_task(key,'RUNNING',[observed['grant_path'],queue['research_current_report']])

    apply_standing_authority(queue,now)


def harnesses(exclude=()):
    result=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdigit() or int(p.name) in exclude:continue
        try:
            cmd=(p/'cmdline').read_bytes().split(b'\0')
            if Path(cmd[0].decode()).name=='codex' and b'app-server' in cmd:result.append(token(int(p.name)))
        except (OSError,ValueError,IndexError):pass
    return result


def dispatch_guard(config,quota,supervisor,workers,now):
    if quota['mode'] not in ('NORMAL','ECONOMY'):return False,'QUOTA_'+quota['mode']
    if now-quota['observed_at']>config['quota_ttl_seconds']:return False,'STALE_QUOTA'
    if supervisor.get('active_agent_unit'):return False,'OWNED_AGENT_RUNNING_OR_UNVERIFIED'
    if workers:return False,'LIVE_CODEX_HARNESS: idle cannot be proven across standalone IDE servers'
    owned=supervisor.get('agent_owner')
    if owned and alive(owned):return False,'OWNED_AGENT_RUNNING'
    if not config.get('auto_resume'):return False,'AUTO_RESUME_DISABLED'
    recent=[x for x in supervisor.get('dispatches',[]) if now-x['at']<3600]
    if len(recent)>=(1 if quota['mode']=='ECONOMY' else 4):return False,'BOUNDED_AGENT_DISPATCH_RATE'
    return True,'SAFE_TO_DISPATCH'


def explicit_handoff_trigger(config,queue,value):
    if not isinstance(value,dict) or value.get('ready') is not True:return None
    if value.get('mission_id')!=config['mission_id'] or value.get('thread_id')!=config['thread_id']:return None
    if not value.get('continuation_id') or not value.get('next_task_ids'):return None
    tasks={t['id']:t for t in queue['tasks']}
    if any(key not in tasks or tasks[key]['state'] not in ('PENDING','RUNNING') for key in value['next_task_ids']):return None
    return dict(type='EXPLICIT_EXISTING_MISSION_HANDOFF',continuation_id=value['continuation_id'])


def checkpoint_owned_agent(supervisor,mode):
    """Only after durable task/handoff writes; never stop an IDE or native unit."""
    if mode not in ('CHECKPOINT_HANDOFF','WAIT'):return 'NO_QUOTA_STOP'
    unit=supervisor.get('active_agent_unit')
    if not unit:return 'NO_OWNED_AGENT'
    if (not unit.startswith('ranr-codex-continuation-') or
            not any(x['unit']==unit for x in supervisor.get('dispatches',[]))):
        return 'REFUSED_UNOWNED_UNIT'
    if supervisor.get('stop_requested_unit')==unit:return 'STOP_ALREADY_REQUESTED'
    result=subprocess.run(['systemctl','--user','stop','--no-block',unit],capture_output=True,text=True,timeout=5)
    if result.returncode==0:supervisor['stop_requested_unit']=unit
    return 'OWNED_CODEX_STOP_REQUESTED' if result.returncode==0 else 'STOP_NOT_CONFIRMED'


def handoff(queue,quota,supervisor):
    state=queue['native_state'];lines=['# RANR persistent handoff',
        '',f"Updated {stamp(queue['updated_at'])}. Mission `{queue['mission_id']}`; same original mission.",
        '',f"Historical parent account: **{state['status']}/{state['stage']}**, service `{state['service']}`, updates={state['updates']}, "
        f"validated generations={state['validated_generations']}, candidates sealed={state['candidate_sealed']}/{state.get('maximum_candidate_evaluations',12)}.",
        f"Native deadline **{stamp(queue['native_deadline_epoch'])}**. Remaining {state['native_remaining_seconds']:.0f}s; no automatic extension/reset.",
        '',f"Codex quota: **{quota['mode']}**, remaining={quota.get('remaining_percent')}%, source={quota['source']}, observed={stamp(quota['observed_at'])}.",
        f"Agent continuation: `{supervisor.get('dispatch_guard')}`. Do not infer global idle from a standalone app-server's notLoaded status.",
        '',f"Best fixed-validation fitness: `{state['best_fitness']}`; parameters: `{state['best_parameters']}`.",
        '', '**FIRST ACTION AFTER RESET:** read TASK_QUEUE.json, this handoff and original requests; inspect live service/checkpoint/locks. Continue first unfinished authorized task. Never rerun valid PASS or sealed candidates. Native belongs only to existing controller.',
        '', '**INVARIANTS:** no extra/competing GAMA, no native budget extension, no canonical/calibration/seed/objective/RNG/policy/threshold changes, no MODEL/official-training PASS, no720heldout. Quota recovery does not authorize native work after deadline.',
        '', '|Priority|Task|State|Next action|','|---|---|---|---|']
    live=queue.get('live_native_state')
    if queue.get('research_execution'):
        lines[3:3]=['','**ACTUAL SCIENTIFIC S / FROZEN E0 VALUE C — no optimizer updates:**',
            *[f"{lane}: {row.get('window')} / {row.get('status')}; result={row.get('result')}; completed={row.get('completed')}; deadline={stamp(row.get('deadline',0))}." for lane,row in queue['research_execution'].items()],
            f"Read `{queue.get('research_current_report')}`. Existing timers/controllers own admission; no manual duplicate launch."]
    if live:
        label='LIVE GRANT B' if live['status']=='RUNNING' else 'CURRENT GRANT B RECORD'
        ownership=(f"Service `{live['service']}` owns `{live['checkpoint']}`. Do not signal/restart or create a second controller."
            if live['status']=='RUNNING' else f"No active native execution owner; checkpoint `{live['checkpoint']}` is preserved. Expired grants cannot launch new work.")
        lines[3:3]=['',f"**{label}: {live['status']}/{live['stage']}**, updates={live['updates']}, "
            f"validated generations={live['validated_generations']}, total candidates sealed={live['candidate_sealed']}/28. "
            f"Deadline {stamp(live['deadline_epoch'])}; absolute-window upper bound {live['native_remaining_seconds']:.0f}s.",
            ownership]
    for task in sorted(queue['tasks'],key=lambda t:(t['priority'],t['id'])):
        lines.append(f"|P{task['priority']}|{task['id']}|{task['state']}|{task['next_action']}|")
    if queue.get('execution_lanes'):
        lines += ['', '**THREE EXECUTION LANES — same mission, separate authorization:**',
                  '|Lane|State|Next action|','|---|---|---|']
        for name,lane in sorted(queue['execution_lanes'].items()):
            lines.append(f"|{name}|{lane['state']}|{lane['next_action']}|")
        lines += ['', f"Current master report: `{queue.get('current_report')}`. Codex quota does not grant native budget."]
    focused_root=queue.get('focused_execution_root')
    if focused_root:
        focused=read(Path(focused_root)/'state.json') or {}
        recovery=queue.get('scientific_recovered_reference');recovered=False
        if recovery:
            try:
                raw=Path(recovery['path']).read_bytes();receipt=json.loads(raw)
                recovered=(sha(raw)==recovery['sha256'] and receipt.get('status')=='SEALED_RECOVERED_FULL_NATIVE_F04')
            except (OSError,ValueError,KeyError,TypeError):pass
        count=sum(x.get('status')=='SEALED' for x in focused.get('jobs',[]))+int(recovered)
        displayed='PARTIAL_RECOVERED_GRANT_EXPIRED' if recovered and queue['updated_at']>=focused.get('deadline',0) else focused.get('status','UNKNOWN')
        lines += ['', '**SCIENTIFIC EXECUTION STATUS (separate from completed exploratory account):**',
            f"{displayed} / {focused.get('phase','UNKNOWN')}; "
            f"sealed/recovered={count}; original controller status={focused.get('status','UNKNOWN')} preserved; "
            f"deadline={stamp(focused.get('deadline'))}. Respect recorded controller ownership; do not duplicate or relaunch completed work.",
            f"Read `{Path(focused_root)/'state.json'}` and `{Path(focused_root)/'NATIVE_EXECUTION_SUMMARY.md'}`. "
            'The historical exploratory COMPLETE status above does not describe this focused service.']
    if standing_authority(queue):
        lines[1:1]=['', '**CURRENT STANDING USER AUTHORITY supersedes all historical internal windows/count/JVM/72h restrictions below.**',
            f"Read `{queue['standing_authorization']['path']}` and `{queue.get('standing_execution_root')}/STATUS.json` first.",
            'Historical FAIL and evidence remain unchanged. Scientific correctness and external Codex/OS limits remain binding. Native training/evaluation are authorized once scientific dependencies pass.',
            'Existing A/B service owns its jobs. Performance comparisons are controlled serial experiments, not a permanent one-JVM quota.']
        lines=[line for line in lines if not line.startswith('**INVARIANTS:**')]
    atomic(AUTONOMY_DIR/'HANDOFF.md','\n'.join(lines)+'\n')


def event(kind,**fields):
    with (AUTONOMY_DIR/'events.jsonl').open('a') as stream:stream.write(json.dumps(dict(at=time.time(),kind=kind,**fields),ensure_ascii=False)+'\n')


def trigger_key(config,trigger):return fingerprint(dict(mission=config['mission_id'],trigger=trigger))[:16]


def first_unhandled(config,supervisor,candidates):
    done={x['key'] for x in supervisor.get('dispatches',[])}
    return next((x for x in candidates if x is not None and trigger_key(config,x) not in done),None)


def launch_agent(config,supervisor,trigger,quota):
    number=len(supervisor.get('dispatches',[]))+1
    key=trigger_key(config,trigger)
    if any(x['key']==key for x in supervisor.get('dispatches',[])):return 'TRIGGER_ALREADY_HANDLED'
    unit='ranr-codex-continuation-'+key
    output=AUTONOMY_DIR/'agent_runs'/key;output.mkdir(parents=True,exist_ok=True)
    prompt=(f"Continue the SAME existing RANR end-to-end mission, not a new project. Read {AUTONOMY_DIR/'HANDOFF.md'} "
        f"and {AUTONOMY_DIR/'TASK_QUEUE.json'} and original request files FIRST, then inspect live services/checkpoints. "
        f"Quota mode is {quota['mode']}; prioritize bounded useful work and persist task/evidence/handoff before ending. "+
        ("Standing user authorization is active: read its bound user decision and current native execution root. Internal expired grants, job counts, fixed JVM and 72h ceilings are superseded. Preserve healthy services, use resource-aware admission and enforce scientific dependencies; start official training when mandatory gates pass. "
         if standing_authority(queue) else "Historical authority only: honor its scope and deadlines; do not infer native authority from quota reset. ")+
        "Preserve frozen active optimizer/native/canonical/calibration/scientific semantics. "
        "Technical fixes need reproduction/regression in experimental revision and checkpoint compatibility before integration. "
        "Do not run supervisor recursively or launch other Codex agents. Do not rerun PASS. Persist task changes under autonomy/.queue.lock "
        "without deleting/resetting objectives. If useful authorized work needs a later continuation, after saving NEW evidence write "
        "autonomy/AGENT_HANDOFF.json with ready=true, this exact mission_id/thread_id, a unique continuation_id and unfinished next_task_ids. "
        "If every useful authorized task is blocked, write ready=false, record exact blockers/next actions and finish; do not busy-loop or redefine the mission.")
    command=['systemd-run','--user','--unit='+unit,'--property=Restart=no','--property=RuntimeMaxSec=1200',
        '--property=TimeoutStopSec=120','--property=KillMode=control-group','--property=WorkingDirectory='+str(WORKSPACE),
        '--property=Nice=19','--property=MemoryMax=2G','--property=CPUAffinity=4-7',
        '--property=StandardOutput=append:'+str(output/'events.jsonl'),'--property=StandardError=append:'+str(output/'stderr.log'),
        config['codex_binary'],'--no-daemon','--cd',str(WORKSPACE),'--sandbox','workspace-write','--approve-for-me',
        'exec','resume',config['thread_id'],'--json','--output-last-message',str(output/'LAST_MESSAGE.md'),prompt]
    # Claim once before external dispatch; ambiguous launch is never blindly replayed.
    claim=dict(at=time.time(),key=key,trigger=trigger,unit=unit+'.service',state='CLAIMED')
    supervisor.setdefault('dispatches',[]).append(claim)
    supervisor['active_agent_unit']=claim['unit']
    atomic(AUTONOMY_DIR/'SUPERVISOR_STATE.json',supervisor)
    result=subprocess.run(command,capture_output=True,text=True,timeout=20)
    claim.update(state='STARTED' if result.returncode==0 else 'LAUNCH_FAILED',returncode=result.returncode)
    if result.returncode==0:
        supervisor['active_agent_unit']=claim['unit']
        observed=subprocess.run(['systemctl','--user','show',claim['unit'],'--value','-pMainPID'],capture_output=True,text=True,timeout=3)
        if observed.returncode==0 and observed.stdout.strip().isdigit() and int(observed.stdout)>0:
            try:supervisor['agent_owner']=token(int(observed.stdout))
            except OSError:pass
    atomic(output/'LAUNCH.json',dict(command=command,claim=claim))
    event('agent_dispatch',claim=claim)
    return claim['state']


def tick():
    AUTONOMY_DIR.mkdir(parents=True,exist_ok=True)
    with (AUTONOMY_DIR/'.supervisor.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return
        config=read(AUTONOMY_DIR/'config.json')
        if not config or config['workspace']!=str(WORKSPACE):raise ValueError('Missing/pinned mission config')
        grant_path=Path(config['native_authorization']);grant=read(grant_path)
        if (sha(grant_path.read_bytes())!=config['native_authorization_sha256'] or
                grant['deadline_epoch']!=config['native_deadline_epoch']):
            raise ValueError('Original native grant changed; never reset via quota supervisor')
        now=time.time();supervisor=read(AUTONOMY_DIR/'SUPERVISOR_STATE.json',{})
        quota=read(AUTONOMY_DIR/'QUOTA_STATE.json',{})
        refreshed=False
        refresh_seconds=(min(60,config['quota_refresh_seconds']) if quota.get('mode') in
            ('ECONOMY','CHECKPOINT_HANDOFF','WAIT') else config['quota_refresh_seconds'])
        if not quota or now-quota.get('observed_at',0)>=refresh_seconds:
            rpc=None
            try:
                rpc=RPC(config['codex_binary']);response=rpc.call('account/rateLimits/read')
                quota=classify_quota(response,time.time(),config['quota_bucket']);refreshed=True
                # Thread-read failure is a continuation blocker, not fabricated quota data.
                try:
                    thread=rpc.call('thread/read',dict(threadId=config['thread_id'],includeTurns=False))['thread']
                    supervisor['thread_metadata']=dict(id=thread['id'],cwd=thread.get('cwd'),status=thread.get('status'))
                    supervisor['thread_verified']=thread['id']==config['thread_id'] and thread.get('cwd')==str(WORKSPACE)
                except (OSError,ValueError,RuntimeError,TimeoutError,KeyError):supervisor['thread_verified']=False
            except (OSError,ValueError,RuntimeError,TimeoutError,KeyError) as error:
                quota=dict(mode='UNKNOWN',remaining_percent=None,source='account/rateLimits/read',observed_at=time.time(),reason=type(error).__name__)
            finally:
                if rpc:rpc.close()
            atomic(AUTONOMY_DIR/'QUOTA_STATE.json',quota)
        if now-quota['observed_at']>config['quota_ttl_seconds']:
            quota={**quota,'mode':'UNKNOWN','reason':'Quota observation stale'}
        native=native_snapshot()
        unit=supervisor.get('active_agent_unit')
        if unit:
            observed=subprocess.run(['systemctl','--user','show',unit,'-pActiveState','-pMainPID'],capture_output=True,text=True,timeout=3)
            props=dict(x.split('=',1) for x in observed.stdout.splitlines() if '=' in x)
            if observed.returncode==0 and props.get('ActiveState') in ('inactive','failed'):
                supervisor.pop('active_agent_unit',None);supervisor.pop('agent_owner',None)
        with (AUTONOMY_DIR/'.queue.lock').open('a') as queue_lock:
            fcntl.flock(queue_lock,fcntl.LOCK_EX)
            queue=read(AUTONOMY_DIR/'TASK_QUEUE.json') or seed_queue(config)
            if queue['mission_id']!=config['mission_id']:raise ValueError('Refuse a different/reset mission')
            update_tasks(queue,native,quota,now)
            if quota['mode'] in ('WAIT','CHECKPOINT_HANDOFF'):
                supervisor['quota_incident']=quota
                supervisor['restoration_pending']=False
                if supervisor.get('pending_trigger',{}).get('type')=='OFFICIAL_QUOTA_RESTORATION':
                    supervisor.pop('pending_trigger',None)
                atomic(AUTONOMY_DIR/'HANDOFF_REQUEST.json',dict(at=now,reason=quota['mode'],
                    agent_checkpoint=str(AUTONOMY_DIR/'TASK_QUEUE.json'),native_checkpoint=queue['native_state']['checkpoint'],
                    native_action='NONE: healthy native remains owned by existing controller'))
            restored=(refreshed and not supervisor.get('restoration_pending')
                and officially_restored(supervisor.get('quota_incident',{}),quota))
            workers=harnesses()
            allowed,reason=dispatch_guard(config,quota,supervisor,workers,now)
            if not supervisor.get('thread_verified'):
                allowed,reason=False,'PINNED_THREAD_NOT_VERIFIED'
            supervisor.update(updated_at=now,quota_mode=quota['mode'],dispatch_guard=reason,
                live_harness_pids=[x['pid'] for x in workers],native_action='NONE',native_deadline_epoch=config['native_deadline_epoch'])
            supervisor['autonomy_state']='RESUME' if restored else quota['mode']
            if restored:
                supervisor['restoration_pending']=True
                supervisor['last_official_restoration_at']=now
                event('official_quota_restoration',remaining_percent=quota['remaining_percent'],guard=reason)
            candidates=[]
            if native['status']=='FAILED':candidates.append(dict(type='NATIVE_TECHNICAL_DIAGNOSIS',reason=native.get('reason'),checkpoint=queue['native_state']['updates']))
            if restored:candidates.append(dict(type='OFFICIAL_QUOTA_RESTORATION',incident=supervisor['quota_incident']['observed_at']))
            if now>=config['native_deadline_epoch'] and queue['tasks']:
                candidates.append(dict(type='POST_DEADLINE_OFFLINE_HANDOFF',deadline=config['native_deadline_epoch']))
            candidates.append(explicit_handoff_trigger(config,queue,read(AUTONOMY_DIR/'AGENT_HANDOFF.json')))
            trigger=first_unhandled(config,supervisor,candidates)
            if trigger:
                supervisor['pending_trigger']=trigger
            trigger=supervisor.get('pending_trigger')
            if trigger and first_unhandled(config,supervisor,[trigger]) is None:
                supervisor.pop('pending_trigger',None);trigger=None
            for task in queue['tasks']:
                if task['id']=='agent_continuation':task.update(state='READY' if allowed and trigger else 'BLOCKED',evidence=[str(AUTONOMY_DIR/'SUPERVISOR_STATE.json')],next_action=reason)
            atomic(AUTONOMY_DIR/'TASK_QUEUE.json',queue);handoff(queue,quota,supervisor)
            supervisor['quota_handoff_action']=checkpoint_owned_agent(supervisor,quota['mode'])
            if trigger and allowed:
                supervisor['last_dispatch_result']=launch_agent(config,supervisor,trigger,quota)
                supervisor.pop('pending_trigger',None)
                if trigger.get('type')=='OFFICIAL_QUOTA_RESTORATION':
                    supervisor.pop('quota_incident',None);supervisor['restoration_pending']=False
            atomic(AUTONOMY_DIR/'SUPERVISOR_STATE.json',supervisor)
            if supervisor.get('previous_logged_mode')!=quota['mode']:
                event('quota_mode',mode=quota['mode'],remaining_percent=quota.get('remaining_percent'))
                supervisor['previous_logged_mode']=quota['mode'];atomic(AUTONOMY_DIR/'SUPERVISOR_STATE.json',supervisor)
        print(json.dumps(dict(mode=quota['mode'],remaining_percent=quota.get('remaining_percent'),native=native['stage'],
            updates=queue['native_state']['updates'],agent=reason)),flush=True)


def init():
    AUTONOMY_DIR.mkdir(parents=True,exist_ok=True)
    config=read(AUTONOMY_DIR/'config.json')
    if config:return
    thread=os.environ.get('CODEX_THREAD_ID')
    if not thread:raise ValueError('Explicit current Codex thread ID required, never --last')
    root_state=read(NATIVE/'EXPLORATORY_TRAINING_STATUS.json')
    contract=read(root_state['execution_contract']['path']);grant=read(contract['authority_path'])
    config=dict(schema=1,mission_id='gama-ranr-exploratory-20261121',thread_id=thread,workspace=str(WORKSPACE),
        codex_binary=shutil.which('codex'),quota_bucket='codex',quota_refresh_seconds=300,quota_ttl_seconds=600,
        auto_resume=True,native_deadline_epoch=grant['deadline_epoch'],native_authorization=contract['authority_path'],
        native_authorization_sha256=sha(Path(contract['authority_path']).read_bytes()),
        original_requests=[str(NATIVE/'reports/overnight_20261121/USER_REQUEST.md'),str(AUTONOMY_DIR/'AUTONOMY_USER_REQUEST.md')],
        concurrency_rule='Never start Codex while any external Codex app-server harness is alive; notLoaded is not global idle',
        quota_source_documentation='https://learn.chatgpt.com/docs/app-server',
        no_earned_quota_reset_redemption=True,no_api_key_fallback=True,no_native_budget_extension=True)
    atomic(AUTONOMY_DIR/'config.json',config);atomic(AUTONOMY_DIR/'TASK_QUEUE.json',seed_queue(config))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['init','tick'])
    args=parser.parse_args()
    if args.command=='init':init()
    else:tick()
