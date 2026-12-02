"""Read-only native observation and durable status; never launches/stops simulation."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json,time,hashlib,subprocess
G=Path(__file__).resolve().parents[1];E=G.parent;ROOT=E.parents[3];D=E/'incremental_des_20261125';A=E/'exploratory_preparation_20261121/autonomy'
def read(p):
 try:return json.loads(p.read_text())
 except (OSError,ValueError):return {}
def write(p,v):
 tmp=p.with_name(p.name+'.report.tmp');tmp.write_text(v if isinstance(v,str) else json.dumps(v,indent=2,ensure_ascii=False)+'\n');tmp.replace(p)
def research_summary(master):
 tasks=master.get('tasks',{});active={k:v for k,v in tasks.items() if v.get('state')=='RUNNING'}
 calibration={k:v.get('state') for k,v in tasks.items() if k.startswith('W03_CALIBRATION_CANDIDATE_')}
 gates={k:tasks.get(k,{}).get('state','UNREGISTERED') for k in ['CURRENT_MC_ACCURACY','CURRENT_PREDICTIVE_VALIDITY','CURRENT_CALIBRATION_ACCEPTANCE','CANONICAL_FREEZE','NATIVE_OPTIMIZER_SMOKE','OFFICIAL_TRAINING','HELDOUT_EVALUATION']}
 return dict(state='RUNNING' if active else 'IDLE',active_tasks=active,calibration_execution=calibration,
  scientific_gates=gates,worker_observations=master.get('worker_observations',[]),
  execution_health=master.get('execution_health',{}),
  controller_health=master.get('status','UNKNOWN'),
  convergence='NOT_ESTABLISHED',generalization='NOT_ESTABLISHED',ablation_completion='NOT_STARTED')
def owned_native_java(master,proc=Path('/proc')):
 """Observe descendants of current verified owners, never all host Java jobs."""
 roots=set();boot=(proc/'sys/kernel/random/boot_id').read_text().strip()
 for owner in master.get('active_owned_processes',[]):
  try:
   fields=(proc/str(owner['pid'])/'stat').read_text().rsplit(')',1)[1].split()
   if fields[0] not in ('Z','X') and fields[19]==owner['start_ticks'] and boot==owner['boot_id']:roots.add(owner['pid'])
  except (OSError,KeyError,IndexError):continue
 if len(roots)!=len(master.get('active_owned_processes',[])):return None
 entries={}
 for folder in proc.iterdir():
  if not folder.name.isdigit():continue
  try:
   fields=(folder/'stat').read_text().rsplit(')',1)[1].split();entries[int(folder.name)]=(int(fields[1]),fields[19],(folder/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace'))
  except (OSError,IndexError,ValueError):continue
 descendants=set(roots)
 while True:
  added={pid for pid,(parent,start,command) in entries.items() if parent in descendants}-descendants
  if not added:break
  descendants|=added
 return [dict(pid=pid,start_ticks=entries[pid][1],boot_id=boot) for pid in sorted(descendants) if pid in entries and '/java ' in entries[pid][2] and 'msi.gama.headless.product' in entries[pid][2]]

def current_scope_header(master,dag,directive,now,java):
 specs={t['id']:t for t in dag.get('tasks',[])};observed={v['task']:v for v in master.get('worker_observations',[])}
 lines=['# GAMA — trạng thái thực thi hiện tại','',f'Mốc quan sát: **{now}**. Mission chưa hoàn tất.','',
        'Phạm vi hiện tại: '+directive.get('scope','Xem directive và standing authority hiện hành.'),'',
        '**Official training và held-out không thuộc giai đoạn Collect hiện tại.**','',
        ('JVM GAMA thuộc các owner đã xác minh: **'+str(len(java))+'**; PID '+str([r['pid'] for r in java])+'. Số này không gồm Java không liên quan trên host.') if java is not None else 'Chưa xác minh được các owner trong namespace quan sát; không suy ra số JVM bằng0.','']
 active=[(key,row) for key,row in master.get('tasks',{}).items() if row.get('state')=='RUNNING']
 for key,row in active:
  spec=specs.get(key,{});value=(observed.get(key,{}).get('progress') or {}).get('value',{})
  lines.append('- `'+key+'`: RUNNING; source `'+str(spec.get('source',{}).get('commit','unregistered'))[:12]+'`; '+str(value.get('simulated_minutes','chưa quan sát'))+' phút; owner PID '+str(row.get('owner',{}).get('pid','unknown'))+'.')
 if not active:lines.append('Không có task RUNNING trong snapshot master; xem execution_health và các receipt trước khi suy ra nguyên nhân.')
 lines+=['','RUNNING và service active không chứng minh scientific acceptance hoặc AI tự tiếp tục. Báo cáo này không cấp acceptance từ uptime.', '',
          '[Phân tích phiên 02/12](BAO_CAO_TIEN_DO_20261202.md) · [Master state](MASTER_STATE.json) · [Handoff](execution_20261129/QUOTA_EFFICIENT_HANDOFF.md).','']
 return '\n'.join(lines)

def main():
 state=read(G/'STATUS.json');registration=read(G/'NATIVE_AB_REGISTRATION.json');quota=read(A/'QUOTA_STATE.json');now=datetime.now(ZoneInfo('Asia/Bangkok')).isoformat()
 active=next((j for j in registration.get('jobs',[]) if j['id']==state.get('job')),None)
 progress=read(Path(active['output'])/'native/native_progress.json') if active else {}
 engineering=read(D/'STATUS.json');result=read(G/'NATIVE_AB_REVIEW.json') or read(G/'NATIVE_AB_RESULTS.json');throughput=read(G/'THROUGHPUT_REVIEW.json') or read(G/'THROUGHPUT_STATUS.json')
 model=dict(at=now,mission='gama-ranr-exploratory-20261121',state=state,native_progress=progress,native_AB_result=result,standing_native_authority=True,old_internal_limits_superseded=True,
  Codex_quota=quota,canonical_integrated=False,official_training='BLOCKED',official_training_reason='Canonical/physical/prediction/calibration/native-smoke scientific dependencies remain open; authority granted',
  dynamic_resources=dict(policy=read(G/'RESOURCE_POLICY.json'),concurrency_throughput_benchmark=throughput,automated_multiworker_dispatch='Implemented for registered throughput controls; broader scientific dispatch pending'),
  preserved_optimizer=dict(updates=7,candidates=28,fixed_development_validations=7,best_J=.12753432),
  secondary_development_value_screen=dict(completed=5,paired_new_seeds=2,mean_best_minus_zero_J=.001835805,generalization='NOT_ESTABLISHED'),
  DES_engineering=dict(status=engineering.get('status'),cases=engineering.get('parity',{}).get('cases'),geometric_speedup=engineering.get('microbenchmark_geometric_speedup')))
 model.update(native_execution='COMPLETED',native_AB_analysis=result,throughput_review=throughput,actual_native_JVMs=0,master_dispatch='NOT DEPLOYED',DES_decision='KEEP_EXPERIMENTAL_BELOW_5_PERCENT_SCREEN')
 w02=read(G/'W02_EXECUTION.json');w03=read(G/'W03_EXECUTION.json');master=read(G/'MASTER_STATE.json')
 workers={}
 for label,unit in [('W02','gama-ranr-w02-temporal-20261126.service'),('W03','gama-ranr-w03-station7-20261126.service')]:
  reply=subprocess.run(['systemctl','--user','show',unit,'-p','ActiveState','-p','MainPID','-p','MemoryCurrent'],capture_output=True,text=True)
  workers[label]=dict(line.split('=',1) for line in reply.stdout.splitlines() if '=' in line)
 java=subprocess.run(['ps','-C','java','-o','pid='],capture_output=True,text=True).stdout.split()
 master_reply=subprocess.run(['systemctl','--user','is-active','gama-ranr-master-20261126.service'],capture_output=True,text=True)
 if master_reply.stdout.strip()=='active':master={**master,'status':'RUNNING','actual_service':'gama-ranr-master-20261126.service'}
 counts={}
 for row in master.get('tasks',{}).values():counts[row['state']]=counts.get(row['state'],0)+1
 master['state_counts']=counts
 research=research_summary(master)
 observed_java=owned_native_java(master);all_host_java=java;java=[str(row['pid']) for row in observed_java] if observed_java is not None else []
 model.update(actual_native_JVMs=len(java) if observed_java is not None else None,actual_java_pids=java if observed_java is not None else None,actual_native_java_owners=observed_java,all_host_java_pids=all_host_java,workers=dict(W02=w02,W03=w03,services=workers),master_dispatch=master or {'status':'NOT DEPLOYED'},research_execution=research,native_execution_scope='Historical sealed DES A/B only; see research_execution for current workloads')
 model['historical_native_AB_execution']='COMPLETED'
 model['native_execution']='RUNNING' if observed_java else ('NO_NATIVE_JVM_OBSERVED' if observed_java is not None else 'UNKNOWN')
 model['native_execution_scope']='Verified current GAMA descendants; historical A/B completion is recorded separately. Neither is scientific acceptance.'
 current_directive=read(G/'directives/collect_optimization_20261201/SCOPE.json')
 if current_directive:
  model['current_scope']=current_directive
  model['official_training']='OUT_OF_SCOPE_CURRENT_PHASE';model['heldout']='OUT_OF_SCOPE_CURRENT_PHASE'
  model['official_training_reason']='Latest user phase covers audit, optimization and train data collection only; see current_scope.'
 write(G/'MISSION_STATUS.json',model)
 text=f'''# GAMA — standing-authority continuation

Snapshot **{now}**. Same mission `gama-ranr-exploratory-20261121`.

**Native A/B review: {result.get('status',state.get('status'))}**. Historical controller status: {state.get('status')}; job `{state.get('job')}`, actual progress **{progress.get('simulated_minutes','PENDING')}/550 simulated minutes**, {progress.get('completed_requests','PENDING')} requests processed; {len(state.get('completed',[]))}/2 sealed. Source `{state.get('source_commit')}`. Native execution is complete. Both controller services stopped with an analysis KeyError; the original records remain preserved. No canonical integration or official training yet.

Incremental DES: **ENGINEERING PASS**, 4,012 cases; max H error 2.91e-11; nine-group geometric speedup **1.4702x**. Some small cases are slower. Full-native review: forecast/cohort/outcome/fitness parity PASS on both completed episodes. OFF 2157.66s; ON 2089.49s; runtime reduction **3.16%**, below the preregistered 5% adoption screen. DES remains experimental/default-off; do not claim canonical speedup adoption. Both runs: 4,700 initial actors, 8192 MC samples, 550 physical minutes, RANR-AW/P01-on/zero20/seed21003, matching logs and CPU affinity. Serial A/B controls measurement interference; it is not a permanent JVM quota.

**User standing authority is active.** Old internal 72h, campaign windows, counts and JVM limits are superseded. Historical grants/evidence are preserved. No internal resource grant is needed for new authorized research. External quotas and OS permissions remain binding.

Resources: dynamic CPU/RAM/PSI admission and per-worker observation implemented for this screen. Initial measured safe additional capacity: 2 workers at 10GiB envelope with RAM reserve. Throughput review: **{throughput.get('status','NOT STARTED')}**; 4/4 native controls SEALED, both repeat pairs preserve forecasts/fitness/outcomes. Manifest execution windows: serial 3778.44s versus concurrent 1993.68s, **1.895x throughput** (1.91 to 3.61 episodes/hour). Scheduler polling gaps excluded. Zero native JVMs currently active. General optimal concurrency and full mission dispatch remain unfinished.

C: **COMPLETED**, 5/5 sealed. Best improves on development seed21101 but worsens on21102; mean signed delta across these two seeds is +0.001835805. This does not establish generalization. Historical CMA: 7 updates, 28 candidates, 7 validations; best fixed-development J **0.12753432**, convergence unproven.

Canonical timestep/source remain **RUNNING**. Cross-timestep equivalence is **OUT OF SCOPE BY RESEARCH DECISION**; historical FAIL is preserved. Within-step physical, energy, queue, RNG, prediction and calibration acceptance remain required. **Official training: BLOCKED by scientific dependencies; execution authority is granted.** Held-out and final ablations have not started.

Codex quota: **{quota.get('mode')}**, actual remaining **{quota.get('remaining_percent')}%**, source `{quota.get('source')}`. Quota UNKNOWN is not an execution permission blocker. Completed native controllers are stopped; report/quota timers do not execute the remaining research. AI auto-resume is not proven while the IDE harness remains active.

Analysis-only correction executed: metrics has no exogenous_hash. Verified actual sealed activity/traffic/initial-fleet/exposure/vehicle-trait hashes instead, and compared actual outcomes.json. Original failed status/logs and all raw artifacts preserved; zero native reruns. Latest independent review: **{result.get('status','PENDING')}**.

Next: keep DES experimental after insufficient native benefit; dispatch pending W02 temporal binding and W03 Station7 diagnostics, then integrate verified training APIs. These follow-up native jobs have NOT RUN; master DAG/service is not deployed. Complete canonical physical/predictive/calibration prerequisites before official training. DES is optional and cannot block official training by itself.

[Machine status](MISSION_STATUS.json) · [Native state](STATUS.json) · [Registration](NATIVE_AB_REGISTRATION.json) · [Standing authority](STANDING_AUTHORIZATION.json) · [Persistent handoff](../exploratory_preparation_20261121/autonomy/HANDOFF.md).
'''
 text=text.replace('Zero native JVMs currently active.',f'Actual native JVMs: {len(java) if observed_java is not None else "UNKNOWN"}; previous A/B and throughput owners remain stopped.')
 text=text.replace('These follow-up native jobs have NOT RUN; master DAG/service is not deployed.',f'W02 execution: {w02.get("status","NOT_STARTED")}; W03 execution: {w03.get("status","NOT_STARTED")} / {w03.get("job",w03.get("phase",""))}. Master DAG deployment: {master.get("status","NOT DEPLOYED")}.')
 text=text.replace('Next: keep DES experimental after insufficient native benefit; dispatch pending W02 temporal binding and W03 Station7 diagnostics, then integrate verified training APIs.', 'Next: execute registered matched train-only calibration collections/build, then current-source MC and preregistered predictive validation. Historical W02 binding and W03 diagnostic execution are completed.')
 text=text.replace('Canonical timestep/source remain **RUNNING**.', 'Canonical timestep/source freeze remains **'+research['scientific_gates']['CANONICAL_FREEZE']+'**.')
 text+='\nMaster DAG actual service: '+master.get('status','UNKNOWN')+'; '+str(len(master.get('tasks',{})))+' registered tasks, including all64 inherited tasks. State counts: '+str(counts)+'.\n'
 text+='\nCurrent research execution: **'+research['state']+'**. Controller health and research execution are separate.\n'
 text+='\nCalibration tasks: '+str(research['calibration_execution'])+'.\n'
 for item in research['worker_observations']:
  native=(item.get('progress') or {}).get('value',{})
  text+='\nActive task `'+item['task']+'`: owner '+str(item.get('owner'))+'; simulated minutes '+str(native.get('simulated_minutes','initializing/unobserved'))+'; phase '+str(native.get('phase','unobserved'))+'; resident RAM '+str(item.get('resident_RAM'))+' bytes.\n'
 text+='\nScientific gates: '+str(research['scientific_gates'])+'. These are not inferred from controller uptime.\n'
 text=current_scope_header(master,read(G/'MASTER_REGISTRATION.json'),read(G/'directives/collect_optimization_20261201/SCOPE.json'),now,observed_java)+'\n<details><summary>Bằng chứng lịch sử DES/CMA và bookkeeping; không phải scope thực thi hiện tại</summary>\n\n'+text+'\n</details>\n'
 write(G/'CURRENT_VI.md',text)
 write(D/'GAMA_STATUS.md',text+'\nCurrent report root: '+str(G)+'\n')
 write(ROOT/'GAMA_STATUS.md',text+'\nCurrent report root: '+str(G)+'\n')
if __name__=='__main__':main()
