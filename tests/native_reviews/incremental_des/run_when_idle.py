"""Run bounded Java parity/benchmark only after frozen five-job C has stopped.

This never launches GAMA, evaluates fitness, changes a grant or edits a checkpoint.
"""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import csv,fcntl,hashlib,json,os,subprocess,sys,time,math,statistics
D=Path(__file__).resolve().parents[4];E=D.parent;R=E/'end_to_end_recovery_20261123_2337'
C=R/'post7_20261125/C';unit='gama-ranr-incremental-des-verification-20261125'

def write(p,x):
 t=p.with_suffix(p.suffix+'.tmp');t.write_text(x if isinstance(x,str) else json.dumps(x,indent=2)+'\n');t.replace(p)
def finish(state):
 state['engineering_worker_active']=False
 write(D/'STATUS.json',state)
 queuefile=E/'exploratory_preparation_20261121/autonomy/TASK_QUEUE.json'
 if queuefile.exists():
  with (queuefile.parent/'.queue.lock').open('a') as stream:
   fcntl.flock(stream,fcntl.LOCK_EX);queue=json.loads(queuefile.read_text())
   for task in queue['tasks']:
    if task['id']=='incremental_externality_des':
     task.update(state=state['status'],next_action='Read actual Java parity/benchmark; retain legacy where slower. GAML/native forecast and full-episode comparison need separate source-bound registration before canonical integration.' if state['status']=='ENGINEERING PASS' else 'Inspect engineering logs and registered source; fix the demonstrated failure before one bounded rerun. Preserve active/historical native evidence.')
     task['evidence']=list(dict.fromkeys(task['evidence']+[str(D/'STATUS.json'),str(D/'RESULTS.md')]))
   write(queuefile,queue)

 subprocess.run(['systemctl','--user','stop',unit+'.timer'],capture_output=True,text=True)
def command(argv,log,env=None):
 with log.open('w') as stream:subprocess.run(argv,stdout=stream,stderr=subprocess.STDOUT,check=True,timeout=120,env=env)
def main():
 now=time.time();config=json.loads((D/'BENCH_REGISTRATION.json').read_text())
 current=json.loads((C/'execution/STATE.json').read_text()) if (C/'execution/STATE.json').exists() else {}
 prior=json.loads((D/'STATUS.json').read_text()) if (D/'STATUS.json').exists() else {}
 if prior.get('status') in ('ENGINEERING PASS','FAIL','COMPLETED'):return
 if prior.get('stage')=='JAVA_PARITY_AND_MICROBENCHMARK':
  finish(dict(status='FAIL',at=now,reason='Prior engineering service interrupted; no automatic retry',native_GAMA_jobs=0));return
 if current.get('status')!='COMPLETE':
  if now>config['idle_wait_deadline_epoch']:finish(dict(status='BLOCKED',at=now,reason='C did not complete before bounded engineering wait; no Java launched'))
  else:write(D/'STATUS.json',dict(status='RUNNING',stage='WAITING_FOR_C_COMPLETE',at=now,C_status=current.get('status'),native_GAMA_jobs=0,engineering_worker_active=False))
  return
 p=subprocess.run(['ps','-C','java','-o','pid='],capture_output=True,text=True)
 if p.returncode not in (0,1) or p.stdout.strip():return
 if subprocess.check_output(['git','-C',str(D/'source'),'rev-parse','HEAD'],text=True).strip()!=config['source_commit']:raise ValueError('Registered source commit changed')
 if subprocess.check_output(['git','-C',str(D/'source'),'status','--porcelain'],text=True):raise ValueError('Registered source dirty')
 if os.sysconf('SC_AVPHYS_PAGES')*os.sysconf('SC_PAGE_SIZE')<2*1024**3:return
 lock=(E.parent/'.end_to_end.lock').open('a')
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:lock.close();return
 try:
  if subprocess.run(['ps','-C','java','-o','pid='],capture_output=True,text=True).stdout.strip():return
  write(D/'STATUS.json',dict(status='RUNNING',stage='JAVA_PARITY_AND_MICROBENCHMARK',at=time.time(),native_GAMA_jobs=0,engineering_worker_active=True,worker_pid=os.getpid()))
  eng=D/'engineering';eng.mkdir(exist_ok=True)
  command([sys.executable,'-B',str(Path(__file__).parent/'generate_verifier.py')],eng/'generate.log')
  command(['/opt/gama-platform/jdk/bin/javac','-J-Xmx256m','-d',str(eng),str(eng/'IncrementalDesVerification.java')],eng/'javac.log')
  command(['/opt/gama-platform/jdk/bin/java','-Xms32m','-Xmx256m','-Dranr.failure.path='+str(eng/'FAILING_CASE.json'),'-cp',str(eng),'IncrementalDesVerification'],eng/'RESULTS.jsonl')
  rows=[json.loads(line) for line in (eng/'RESULTS.jsonl').read_text().splitlines() if line.startswith('{')]
  parity=next(row for row in rows if row['kind']=='PARITY');bench=[row for row in rows if row['kind']=='BENCHMARK']
  assert parity['cases']==4012 and len(bench)==9
  def p95(values):
   values=sorted(values);position=.95*(len(values)-1);lo=math.floor(position);hi=math.ceil(position)
   return values[lo]+(position-lo)*(values[hi]-values[lo])
  for row in bench:
   for label in ('legacy','incremental'):
    values=[v/row['repetitions'] for v in row[label+'_rounds_ns']]
    row[label+'_round_mean_pair_ns']=statistics.mean(values)
    row[label+'_round_P95_mean_pair_ns']=p95(values)
   row['phase_profile']='NOT STARTED';row['allocation_bytes']=None;row['GC_seconds']=None
  geometric_speedup=math.exp(sum(math.log(row['speedup']) for row in bench)/len(bench))
  decision='ADVANCE_TO_NATIVE_SCREEN_BLOCKED_BY_RESOURCE_GRANT' if geometric_speedup>=1.15 else 'REJECT_CURRENT_MICROBENCHMARK_PERFORMANCE'

  env={**os.environ,'RANR_WORKSPACE':str(D/'source'),'PYTHONPATH':str(D/'source/src'),'PYTHONDONTWRITEBYTECODE':'1','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1','MPLCONFIGDIR':'/tmp/ranr_incremental_mpl'}
  env.pop('RANR_EXPERIMENTAL_KERNEL_JAR',None);env['JAVA_TOOL_OPTIONS']='-Xmx512m'
  command([sys.executable,'-B','-m','ranr.gama.native_kernel','--build'],eng/'kernel_build.log',env)
  with (eng/'BENCHMARK.csv').open('w') as stream:
   writer=csv.DictWriter(stream,fieldnames=list(bench[0]));writer.writeheader();writer.writerows(bench)
  result=dict(status='ENGINEERING PASS',at=time.time(),source_commit=config['source_commit'],parity=parity,benchmarks=bench,
   scope='Extracted actual Java queue methods, untouched original scheduler oracle; full GAMA/episode/policy speedup NOT RUN',native_GAMA_jobs=0,
   canonical_integrated=False,MODEL=False,official_training=False,performance_acceptance='NOT_GRANTED_MICROBENCHMARK_ONLY',microbenchmark_geometric_speedup=geometric_speedup,optimization_decision=decision,phase_profiling='NOT STARTED',all_cases_faster=all(r['speedup']>1 for r in bench))
  text='# Incremental DES — Java results\n\n'+json.dumps(parity)+'\n\n|Jobs|Arrival fraction|Original ns|Incremental ns|Speedup|\n|---|---|---|---|---|\n'
  for b in bench:text+=f"|{b['jobs']}|{b['arrival_fraction']}|{b['legacy_median_ns']}|{b['incremental_median_ns']}|{b['speedup']:.3f}|\n"
  text+='\nActual compiled queue-method microbenchmark, seven alternated timing rounds after warmup. Includes copying/sorting/setup; not full-episode speedup. Slow cases remain in the table. No canonical integration, no synthetic fitness or GAMA simulation.\n'
  text+='\nGeometric speedup: '+str(geometric_speedup)+'; preregistered screening decision: '+decision+'. Round P95 values describe seven benchmark-round mean pair times, not recommendation-latency P95. Phase timings/allocation/GC remain NOT STARTED.\n'
  write(D/'RESULTS.md',text);finish(result)
 except BaseException as error:
  finish(dict(status='FAIL',at=time.time(),stage='ENGINEERING_VERIFICATION',error=repr(error),native_GAMA_jobs=0,canonical_integrated=False,automatic_retry=False));raise
 finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
if __name__=='__main__':
 try:main()
 except BaseException as error:
  existing=json.loads((D/'STATUS.json').read_text()) if (D/'STATUS.json').exists() else {}
  if existing.get('status')!='FAIL':finish(dict(status='FAIL',at=time.time(),stage='ENGINEERING_ADMISSION',error=repr(error),automatic_retry=False,native_GAMA_jobs=0))
  raise
