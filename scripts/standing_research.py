"""Standing-authority native research dispatch; existing scientific validators."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from dataclasses import asdict
import csv,fcntl,hashlib,json,math,os,signal,subprocess,sys,threading,time
SOURCE=Path(__file__).resolve().parents[1];G=SOURCE.parent;E=G.parent
R=E/'end_to_end_recovery_20261123_2337'
def load(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def ref(p):return dict(path=str(p),sha256=sha(p))
def write(p,x):
 p=Path(p);tmp=p.with_name(p.name+'.'+str(os.getpid())+'.tmp')
 tmp.write_text(x if isinstance(x,str) else json.dumps(x,indent=2,allow_nan=False)+'\n');tmp.replace(p)
def memory():
 return {k:int(v.split()[0])*1024 for k,v in (line.split(':',1) for line in Path('/proc/meminfo').read_text().splitlines())}
def policy():
 m=memory();total=m['MemTotal'];available=m['MemAvailable'];reserve=max(4*1024**3,.15*total)
 worker=10*1024**3;cpus=os.cpu_count();slots=max(0,min(max(1,(cpus-4)//4),int((available-reserve)//worker)))
 pressure=Path('/proc/pressure/memory').read_text().splitlines()[0].split()
 psi=float(next(x.split('=')[1] for x in pressure if x.startswith('avg10=')))
 if psi>1.:slots=min(slots,1)
 return dict(at=time.time(),logical_CPUs=cpus,available_bytes=available,total_bytes=total,reserve_bytes=reserve,
  worker_heap_MiB=8192,worker_memory_cap_bytes=worker,admissible_additional_workers=slots,
  memory_PSI_avg10=psi,swap_used_bytes=m['SwapTotal']-m['SwapFree'],load=os.getloadavg(),
  effective_AB_concurrency=1,reason='Matched performance comparison is serial; capacity is not a fixed JVM quota')
def authority():
 grant=load(G/'STANDING_AUTHORIZATION.json');decision=grant['user_decision']
 if not grant['approved'] or grant['mission']!='gama-ranr-exploratory-20261121':raise PermissionError('Invalid standing authority')
 if sha(decision['path'])!=decision['sha256']:raise ValueError('User decision changed')
 if load(G/'CONTROL.json').get('stop_requested'):raise InterruptedError('User requested stop')
 return grant
def source_check(spec):
 if subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()!=spec['source_commit']:raise ValueError('Source changed')
 if subprocess.check_output(['git','-C',str(SOURCE),'status','--porcelain'],text=True):raise ValueError('Dirty frozen source')
 if sha(spec['calibration']['path'])!=spec['calibration']['sha256']:raise ValueError('Calibration changed')
 for key in ('research_prior_review','engineering_screen'):
  item=spec[key]
  if sha(item['path'])!=item['sha256']:raise ValueError(key+' changed')
def observe(stop):
 with (G/'RESOURCE_FRAMES.jsonl').open('a') as stream:
  while not stop.is_set():
   p=policy();p['java_pids']=subprocess.run(['ps','-C','java','-o','pid='],capture_output=True,text=True).stdout.split()
   temperatures=[]
   for f in Path('/sys/class/thermal').glob('thermal_zone*/temp'):
    try:temperatures.append(float(f.read_text())/1000.)
    except (OSError,ValueError):pass
   p['thermal_C']=temperatures
   p['workers']={}
   for pid in p['java_pids']:
    try:
     status=Path('/proc')/pid/'status';p['workers'][pid]={line.split(':')[0]:line.split(':',1)[1].strip() for line in status.read_text().splitlines() if line.startswith(('VmRSS:','VmSwap:','Threads:'))}
    except OSError:pass
   if load(G/'CONTROL.json').get('stop_requested'):
    from ranr.gama.monitoring import TRAINING_CANCEL
    TRAINING_CANCEL.set()
   stream.write(json.dumps(p)+'\n');stream.flush();stop.wait(10)
def native(job,spec):
 from ranr.gama.headless import RunConfig,parameter_record,_launch,validate_native_result,provenance
 from ranr.gama.contracts import validate_configuration,validate_fitness,rescore_components
 import xml.etree.ElementTree as ET
 folder=Path(job['output']);manifest=folder/'manifest.json'
 if manifest.exists():
  prior=load(manifest)
  if prior['status']!='complete':raise ValueError('Incomplete manifest requires diagnosis')
  for name,h in prior['artifact_hashes'].items():
   if sha(folder/name)!=h:raise ValueError('Sealed evidence changed')
  return load(folder/'RESULT.json')
 if folder.exists():raise ValueError('Partial output preserved; no blind native retry')
 folder.mkdir(parents=True);out=folder/'native';out.mkdir()
 write(folder/'JOB.json',job);cfg=RunConfig(**job['config'])
 theta=[0.]*20;write(out/'candidate.json',parameter_record(cfg.method,theta))
 params=dict(job['parameters']);params['ranr_parameter_file']=['STRING',str(out/'candidate.json')]
 started=time.time();_launch(['-xml',job['experiment'],str(SOURCE/job['model']),str(folder/'plan.xml')],folder/'xml.log',180,os.environ.copy())
 tree=ET.parse(folder/'plan.xml');sim=tree.findall('Simulation')
 if len(sim)!=1:raise ValueError('Expected one experiment')
 sim=sim[0];sim.set('seed',str(cfg.seed));sim.set('id',job['id'])
 horizon=cfg.warmup_minutes+cfg.measure_minutes+cfg.deadline_minutes
 sim.set('finalStep',str(math.ceil(horizon*60/cfg.step_seconds)+3));sim.set('until','ranr_done');sim.find('Outputs').clear();sim.find('Parameters').clear()
 for name,(kind,value) in params.items():ET.SubElement(sim.find('Parameters'),'Parameter',name=name,var=name,type='BOOLEAN' if kind=='BOOL' else kind,value=str(value))
 tree.write(folder/'plan.xml');launch=time.monotonic()
 _launch([str(folder/'plan.xml'),str(folder/'headless')],folder/'launch.log',job['technical_timeout_seconds'],os.environ.copy())
 wall=time.monotonic()-launch
 sys.path.insert(0,str(R/'analysis'));from native_completion_review import collect
 collect(folder,job['id']);completion=load(out/'completion.json')
 if completion['status']!='complete' or abs(completion['finished_min']-horizon)>1e-7:raise ValueError('Wrong full duration')
 config=load(out/'configuration.json');metrics=load(out/'metrics.json')
 validate_configuration(config,asdict(cfg));proof=validate_native_result(out,asdict(cfg));validate_fitness(metrics)
 if config['incremental_externality'] is not job['incremental']:raise ValueError('Requested mode was not instantiated')
 if config['prediction_physical_clock'] is not True:raise ValueError('Wrong forecast-clock mode')
 if abs(rescore_components(metrics['objective_components'])-metrics['operational_objective'])>1e-6:raise ValueError('J mismatch')
 perf=load(folder/'launch.resources.json')
 perf.update(wall_seconds=wall,world_steps_per_second=horizon*60/cfg.step_seconds/wall,
  physical_substeps_per_second=horizon*60/cfg.physical_substep_seconds/wall,
  requests_per_wall_second=metrics['all_demand_count']/wall,
  CPU_percent_one_core=100*(perf['user_seconds']+perf['system_seconds'])/wall,
  latency_scope='Native recommendation latency includes policy; episode wall includes full native launch, excludes XML export')
 result=dict(metrics=metrics,performance=perf,source_commit=spec['source_commit'],source=provenance(),config=asdict(cfg),
  incremental=job['incremental'],raw_F04=proof,MODEL=False,official_training=False)
 write(folder/'F04.json',dict(passed=True,before_fitness=True,proof=proof,validator=ref(SOURCE/'src/ranr/gama/contracts.py')))
 write(folder/'RESULT.json',result)
 hashes={str(p.relative_to(folder)):sha(p) for p in folder.rglob('*') if p.is_file()}
 write(manifest,dict(status='complete',source_commit=spec['source_commit'],authorization=ref(G/'STANDING_AUTHORIZATION.json'),
  calibration=spec['calibration'],configuration_sha256=sha(folder/'JOB.json'),started_at=started,finished_at=time.time(),
  artifact_hashes=hashes,experimental=True,MODEL=False))
 return result
def equivalent(a,b,tolerance=1e-7):
 if isinstance(a,bool) or isinstance(b,bool):return type(a) is type(b) and a==b
 if isinstance(a,(float,int)) and isinstance(b,(float,int)):
  return math.isfinite(a) and math.isfinite(b) and abs(a-b)<=tolerance
 if isinstance(a,dict) and isinstance(b,dict):return a.keys()==b.keys() and all(equivalent(a[k],b[k],tolerance) for k in a)
 if isinstance(a,list) and isinstance(b,list):return len(a)==len(b) and all(equivalent(x,y,tolerance) for x,y in zip(a,b))
 return type(a) is type(b) and a==b

def trace(folder):
 with (Path(folder)/'native/recommendations.csv').open() as stream:rows=list(csv.DictReader(stream))
 if not rows:raise ValueError('Missing prediction comparisons')
 for row in rows:
  for key in ['weights','probabilities','estimates','state','costs','raw_features','normalized_features']:
   row[key]=json.loads(row[key])
  for key in ['issued_min','entropy']:row[key]=float(row[key])
 return rows

def compare(rows,spec):
 a,b=rows;left=a['metrics'];right=b['metrics'];wl=a['performance']['wall_seconds'];wr=b['performance']['wall_seconds']
 fields=['operational_objective','mean_wait_min','p95_wait_min','mean_travel_min','mean_completed_time_min','measurement_intent_count']
 delta={k:right[k]-left[k] for k in fields}
 same={k:left[k]==right[k] for k in ['exogenous_hash','planned_ev_days']}
 same['first_four_priorities']=left['fitness_vector'][:4]==right['fitness_vector'][:4]
 same['fitness']=equivalent(left['fitness_vector'],right['fitness_vector'])
 same['operational_metrics']=all(abs(x)<=1e-7 for x in delta.values())
 ta,tb=[trace(job['output']) for job in spec['jobs']]
 same['ordered_prediction_trace']=equivalent(ta,tb)
 for name in ['demand.csv','outcomes.csv']:
  pa,pb=[Path(job['output'])/'native'/name for job in spec['jobs']]
  same[name]=pa.exists() and pb.exists() and pa.read_bytes()==pb.read_bytes()
 correctness=all(same.values())
 result=dict(status='ENGINEERING PASS' if correctness else 'FAIL',wall_speedup=wl/wr,wall_reduction_percent=100*(wl-wr)/wl,metrics_delta=delta,paired_identities=same,
  prediction_rows=[len(ta),len(tb)],native_screen_eligible=correctness and wl/wr>=1/.95,
  threshold_scope='One native screen only; >=5% episode reduction and unchanged original invariants/forecasts before broader acceptance',
  canonical_integrated=False,MODEL=False,official_training=False)
 write(G/'NATIVE_AB_RESULTS.json',result)
 write(G/'NATIVE_AB_RESULTS.md','# Native incremental DES A/B\n\n'+json.dumps(result,indent=2)+'\n\nOne controlled full-workload pair, not final normal/high/burst acceptance.\n')
 return result
def main():
 grant=authority();spec=load(G/'NATIVE_AB_REGISTRATION.json');source_check(spec)
 if sha(G/'NATIVE_AB_REGISTRATION.json')!=grant['native_AB_registration_sha256']:raise ValueError('Execution registration changed')
 os.environ.update(RANR_WORKSPACE=str(SOURCE),PYTHONPATH=str(SOURCE/'src'),RANR_JAVA_HEAP_MIB='8192',
  PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MPLCONFIGDIR='/tmp/ranr_standing_mpl')
 sys.path.insert(0,str(SOURCE/'src'))
 from ranr.gama.monitoring import TRAINING_CANCEL
 signal.signal(signal.SIGTERM,lambda *args:TRAINING_CANCEL.set())
 p=policy();write(G/'RESOURCE_POLICY.json',p)
 if p['admissible_additional_workers']<1:raise RuntimeError('Physical memory pressure: wait before admission')
 if subprocess.run(['ps','-C','java','-o','pid='],capture_output=True,text=True).stdout.strip():raise RuntimeError('Controlled A/B requires no competing JVM')
 stop=threading.Event();watch=threading.Thread(target=observe,args=(stop,),daemon=True)
 state=dict(status='RUNNING',phase='NATIVE_AB',source_commit=spec['source_commit'],standing_authority=ref(G/'STANDING_AUTHORIZATION.json'),completed=[])
 with (G/'.controller.lock').open('a') as lock,(E.parent/'.end_to_end.lock').open('a') as legacy:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(legacy,fcntl.LOCK_EX|fcntl.LOCK_NB)
  watch.start()
  try:
   rows=[]
   for job in spec['jobs']:
    authority();source_check(spec);state.update(job=job['id'],at=time.time());write(G/'STATUS.json',state)
    rows.append(native(job,spec));state['completed'].append(job['id']);write(G/'STATUS.json',state)
   result=compare(rows,spec);state.update(status='COMPLETED',phase='NATIVE_AB_SCREEN',result=result,at=time.time());write(G/'STATUS.json',state)
  except BaseException as error:
   state.update(status='FAIL',error=repr(error),automatic_retry=False,at=time.time());write(G/'STATUS.json',state);raise
  finally:stop.set();watch.join()
if __name__=='__main__':main()
