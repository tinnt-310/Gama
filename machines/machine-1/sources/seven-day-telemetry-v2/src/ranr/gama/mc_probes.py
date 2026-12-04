"""Registered native MC probes bound to actual predictor mode and calibration.

A mode-instantiation smoke is diagnostic only. Accuracy still requires the
registered full 165-row design, convergence reference and unchanged thresholds.
"""
from dataclasses import asdict
from pathlib import Path
import csv
import json
import math
import subprocess
from .headless import METHODS, provenance
from .fixed_step import temporal_profile
from .native_dispatch import immutable_json
from .concurrency import output_lock
from ..paths import ROOT, digest, write_json

MODEL='models/tests/RanrPredictionBenchmark.gaml'
EXPERIMENT='ranr_prediction_benchmark'
MARKER='RANR_PREDICTION_BENCHMARK_PASS'
SEED=900001
METRICS=('mean','p95','externality')
FULL_STATIONS=tuple(range(11))
FULL_PROBES=tuple(range(5))


def reference(path):
 path=Path(path).resolve()
 return dict(path=str(path),sha256=digest(path))


def checked_reference(item):
 path=Path(item['path'])
 if digest(path)!=item['sha256']:raise ValueError('MC evidence changed: '+str(path))
 return path


def profile(config,incremental_externality=False):
 if type(incremental_externality) is not bool:raise ValueError('Explicit boolean incremental mode required')
 return dict(**temporal_profile(config),incremental_externality=incremental_externality,
  predictor_scheduler='incremental' if incremental_externality else 'legacy')


def read_probe_csv(path,stations=FULL_STATIONS,probes=FULL_PROBES):
 expected={(method,str(sid),str(probe)) for method in METHODS[:3] for sid in stations for probe in probes}
 with Path(path).open() as stream:rows=list(csv.DictReader(stream))
 keys=[(r['method'],r['station'],r['probe']) for r in rows]
 if len(keys)!=len(set(keys)) or set(keys)!=expected:raise ValueError('Missing/duplicate/unexpected prediction probe rows')
 result={key:{name:float(row[name]) for name in METRICS} for key,row in zip(keys,rows)}
 if not all(math.isfinite(value) for row in result.values() for value in row.values()):raise ValueError('Nonfinite prediction probe')
 return result


def registration(config,folder,samples,*,stations=FULL_STATIONS,probes=FULL_PROBES,incremental_externality=False):
 if type(samples) is not int or samples<1:raise ValueError('Positive integer MC sample count required')
 stations=list(stations);probes=list(probes)
 if (not stations or not probes or len(stations)!=len(set(stations)) or len(probes)!=len(set(probes))
   or any(type(x) is not int or x not in FULL_STATIONS for x in stations)
   or any(type(x) is not int or x not in FULL_PROBES for x in probes)):raise ValueError('Unique registered station/probe design required')
 if stations!=list(range(min(stations),max(stations)+1)) or probes!=list(range(min(probes),max(probes)+1)):raise ValueError('Contiguous ordered native probe design required')
 if not config.calibration:raise ValueError('Train calibration required for MC probe')
 calibration=Path(config.calibration).resolve();data=json.loads(calibration.read_text())
 if data.get('backend')!='GAMA' or data.get('split')!='train':raise ValueError('Native train-only calibration required for MC probe')
 mode=profile(config,incremental_externality);folder=Path(folder).resolve();source=provenance()
 target=folder/'probes.csv';actual=folder/'actual_identity.json'
 parameters={
  'probe_output':['STRING',str(target)],'probe_identity_output':['STRING',str(actual)],
  'ranr_calibration_file':['STRING',str(calibration)],'ranr_samples':['INT',samples],
  'step':['FLOAT',config.step_seconds],
  'ranr_coupled_physics':['BOOL','true' if config.coupled_physics else 'false'],
  'ranr_physical_substep':['FLOAT',config.physical_substep_seconds],
  'ranr_prediction_physical_clock':['BOOL','true' if config.prediction_physical_clock else 'false'],
  'ranr_incremental_externality':['BOOL','true' if incremental_externality else 'false'],
  'charge_efficiency':['FLOAT',config.charge_efficiency],
  'probe_station_begin':['INT',stations[0]],'probe_station_end':['INT',stations[-1]],
  'probe_begin':['INT',probes[0]],'probe_end':['INT',probes[-1]]}
 identity=dict(schema=1,temporal_profile=mode,samples=samples,seed=SEED,
  calibration_file=str(calibration),calibration_source='GAMA_train',
  energy_samples_count=len(data.get('energy_samples',[])),arrival_prior_count=len(data.get('arrival_prior',[])),
  charge_efficiency=config.charge_efficiency,stations=stations,probes=probes,methods=list(METHODS[:3]))
 return dict(kind='native_mc_probe_registration',schema=1,source=source,
  source_commit=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip(),
  config=asdict(config),temporal_profile=mode,calibration=reference(calibration),
  calibration_import=reference(config.calibration_import_certificate) if config.calibration_import_certificate else None,
  model=MODEL,model_sha256=digest(ROOT/MODEL),experiment=EXPERIMENT,steps=1,marker=MARKER,
  seed=SEED,parameters=parameters,expected_actual_identity=identity,
  full_accuracy_design=stations==list(FULL_STATIONS) and probes==list(FULL_PROBES),
  MODEL=False,official_training=False,heldout=False,
  scope='Native predictor instantiation and raw MC probes; no physical/model/accuracy acceptance by registration')


def register_probe(config,folder,samples,**kwargs):
 folder=Path(folder).resolve();record=registration(config,folder,samples,**kwargs)
 folder.mkdir(parents=True,exist_ok=True)
 immutable_json(folder/'registration.json',record)
 return record


def checked_probe(folder,record,*,allow_unsealed=False,allow_engineering=False):
 """Re-read actual GAML identity, raw CSV and native execution proof on reuse."""
 from .execution import verify_recorded_python
 from .monitoring import classify_console
 folder=Path(folder)
 stored=json.loads((folder/'registration.json').read_text())
 if stored!=record or provenance()!=record['source']:raise ValueError('MC registration/source changed')
 checked_reference(record['calibration'])
 if record.get('calibration_import'):checked_reference(record['calibration_import'])
 if digest(ROOT/MODEL)!=record['model_sha256']:raise ValueError('MC model changed')
 actual=json.loads((folder/'actual_identity.json').read_text())
 if (actual!=record['expected_actual_identity'] or any(type(actual.get('temporal_profile',{}).get(k)) is not bool for k in ('coupled_physics','prediction_physical_clock','incremental_externality'))):raise ValueError('Actual native MC temporal/predictor/calibration identity differs')
 fixture=json.loads((folder/'native_fixture.json').read_text())
 if fixture.get('engineering_fixture') is True and not allow_engineering:raise ValueError('Engineering MC fixture cannot supply native accuracy evidence')
 if (fixture.get('source')!=record['source'] or fixture.get('model')!=record['model']
   or fixture.get('model_sha256')!=record['model_sha256'] or fixture.get('experiment')!=record['experiment']
   or fixture.get('steps')!=record['steps'] or fixture.get('seed')!=record['seed']
   or fixture.get('parameters')!=record['parameters'] or fixture.get('marker')!=MARKER
   or MARKER not in fixture.get('console','') or classify_console(fixture.get('console',''))[0]):
  raise ValueError('Native MC execution provenance/parameters/marker differs')
 verify_recorded_python(fixture.get('python_execution',{}),record['source'])
 resources=fixture.get('resources',[])
 if (len(resources)!=2 or {r.get('phase') for r in resources}!={'xml','simulation'}
   or any(r.get('exit_code')!=0 or not isinstance(r.get('wall_seconds'),(int,float))
    or not math.isfinite(r['wall_seconds']) or r['wall_seconds']<=0 for r in resources)):
  raise ValueError('Native MC completed XML/simulation resource evidence missing')
 expected=record['expected_actual_identity'];rows=read_probe_csv(folder/'probes.csv',expected['stations'],expected['probes'])
 artifacts={name:digest(folder/name) for name in ('registration.json','actual_identity.json','native_fixture.json','probes.csv')}
 path=folder/'receipt.json'
 if path.exists():
  receipt=json.loads(path.read_text())
  if (receipt.get('kind')!='native_mc_probe_receipt' or receipt.get('source')!=record['source']
    or receipt.get('artifact_hashes')!=artifacts or receipt.get('actual_identity')!=actual):
   raise ValueError('Sealed native MC receipt/artifact changed')
 elif not allow_unsealed:raise ValueError('Native MC receipt missing; diagnose before reuse')
 return rows,artifacts


def execute_probe(config,folder,samples,*,native_runner=None,**kwargs):
 from .validation import run_model
 folder=Path(folder).resolve()
 with output_lock(folder):
  record=register_probe(config,folder,samples,**kwargs)
  if (folder/'receipt.json').exists():return checked_probe(folder,record,allow_engineering=native_runner is not None)[0]
  # Preserve incomplete native evidence. A complete run whose receipt publication
  # was interrupted can be validated and sealed without launching GAMA again.
  if not (folder/'native_fixture.json').exists():
   if any((folder/name).exists() for name in ('probes.csv','actual_identity.json','RUN_STARTED.json')):
    raise ValueError('Partial MC probe preserved; choose fresh output after diagnosis')
   immutable_json(folder/'RUN_STARTED.json',dict(registration=reference(folder/'registration.json')))
   runner=native_runner or run_model
   console=runner(MODEL,EXPERIMENT,1,MARKER,parameters=record['parameters'],seed=SEED,resource_output=folder/'native_fixture.json')
   fixture=json.loads((folder/'native_fixture.json').read_text());fixture.update(source=provenance(),console=console)
   if native_runner is not None:fixture['engineering_fixture']=True
   write_json(folder/'native_fixture.json',fixture)
  rows,artifacts=checked_probe(folder,record,allow_unsealed=True,allow_engineering=native_runner is not None)
  fixture=json.loads((folder/'native_fixture.json').read_text())
  immutable_json(folder/'receipt.json',dict(kind='native_mc_probe_receipt',status='complete',schema=1,
   source=record['source'],actual_identity=record['expected_actual_identity'],artifact_hashes=artifacts,
   engineering_fixture=fixture.get('engineering_fixture') is True,
   MODEL=False,official_training=False,accuracy_passed=False))
  return rows


def verify_accuracy_cache(config,folder):
 """Do not transfer an accuracy gate whose sealed probe CSVs changed."""
 folders=sorted(Path(folder).glob('probes_*/receipt.json'))
 if not folders:raise ValueError('Bound native MC probe receipts required')
 for receipt in folders:
  target=receipt.parent;record=json.loads((target/'registration.json').read_text())
  expected_config=asdict(config);observed_config=record['config']
  if (record.get('temporal_profile')!=profile(config) or not record.get('full_accuracy_design')
    or any(observed_config.get(key)!=value for key,value in expected_config.items() if key!='samples')
    or record['calibration']['sha256']!=digest(Path(config.calibration))):
   raise ValueError('Accuracy MC configuration/profile changed')
  checked_probe(target,record)
 return [reference(path) for path in folders]


def register_study(config,folder,*,mode_smoke=None):
 """Lock a targeted full-design convergence study; no small-sample re-grid."""
 folder=Path(folder).resolve();folder.mkdir(parents=True,exist_ok=True)
 if config.samples!=8192:raise ValueError('This registered continuation evaluates locked8192 samples')
 records=[register_probe(config,folder/f'probes_{n}',n) for n in (8192,16384,32768)]
 plan=dict(kind='native_mc_locked_sample_study',source=provenance(),config=asdict(config),
  mode_smoke_directory=str(Path(mode_smoke).resolve()) if mode_smoke else None,
  temporal_profile=profile(config),calibration=reference(config.calibration),locked_samples=8192,
  reference_pairs=[[8192,16384],[16384,32768]],
  thresholds=dict(mean=1.,p95=5.,externality=5.),stability_threshold_factor=.5,
  minimum_pass_fraction=.95,full_accuracy_design=True,
  registrations=[reference(folder/f'probes_{n}'/'registration.json') for n in (8192,16384,32768)],
  stopping_policy='Stop after first stable pair; 32768 only if8192vs16384 unstable. Fail if no stable reference or locked8192 inaccurate.',
  MODEL=False,official_training=False,heldout=False)
 immutable_json(folder/'study_plan.json',plan)
 return plan


def verify_mode_smoke(config,folder):
 if folder is None:raise ValueError('Verified native mode smoke required before full MC study')
 folder=Path(folder);record=json.loads((folder/'registration.json').read_text())
 if (record.get('temporal_profile')!=profile(config) or record.get('source')!=provenance()
   or record['calibration']['sha256']!=digest(Path(config.calibration))):raise ValueError('Mode smoke differs from MC study identity')
 checked_probe(folder,record)
 return reference(folder/'receipt.json')


def execute_study(config,folder,*,mode_smoke=None):
 from .benchmarking import probe_errors
 folder=Path(folder).resolve()
 with output_lock(folder/'study_owner'):
  smoke_reference=verify_mode_smoke(config,mode_smoke)
  plan=register_study(config,folder,mode_smoke=mode_smoke);pairs=[];reference_samples=None
  for low,high in plan['reference_pairs']:
   observed=execute_probe(config,folder/f'probes_{low}',low)
   reference_rows=execute_probe(config,folder/f'probes_{high}',high)
   errors=probe_errors(observed,reference_rows,.5)
   stable=all(row['pass_fraction']>=.95 for row in errors.values())
   proof=dict(samples=low,check_samples=high,passed=stable,methods=errors,
    thresholds={name:value*.5 for name,value in plan['thresholds'].items()},
    source=plan['source'],temporal_profile=plan['temporal_profile'],calibration_sha256=plan['calibration']['sha256'],
    dependencies=[reference(folder/f'probes_{n}'/'receipt.json') for n in (low,high)])
   immutable_json(folder/f'reference_stability_{low}_{high}.json',proof);pairs.append(proof)
   write_json(folder/'reference_stability.json',proof)
   if stable:reference_samples=high;break
  if reference_samples is None:raise ValueError('Registered native MC reference unstable through32768; preserve failure and diagnose')
  locked=execute_probe(config,folder/'probes_8192',8192)
  errors=probe_errors(locked,reference_rows)
  accuracy=dict(samples=8192,methods=errors)
  write_json(folder/'accuracy.json',[accuracy])
  passed=all(row['pass_fraction']>=.95 for row in errors.values())
  result=dict(kind='native_mc_locked_sample_accuracy',source=plan['source'],passed=passed,
   scope='Full165nativeMCprobes at locked8192; selected-step physical/MODEL/design/calibration acceptance remain separate',
   selected_samples=8192,reference_samples=reference_samples,temporal_profile=plan['temporal_profile'],
   calibration_sha256=plan['calibration']['sha256'],thresholds=plan['thresholds'],methods=errors,
   reference_pairs_executed=len(pairs),MODEL=False,official_training=False,
   dependencies=[smoke_reference,reference(folder/'study_plan.json'),reference(folder/'accuracy.json'),reference(folder/'reference_stability.json')]
     +[reference(folder/f'probes_{n}'/'receipt.json') for n in sorted({n for p in pairs for n in (p['samples'],p['check_samples'])})])
  immutable_json(folder/'mc_accuracy.json',result)
  if not passed:raise ValueError('Locked8192 native MC accuracy failed; preserve failure and diagnose')
  return result


def main(argv=None):
 import argparse
 from .headless import RunConfig
 from .execution import assert_checkout_modules
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('action',choices=('register','execute','accuracy','study-register','study-execute'))
 parser.add_argument('--config',type=Path,required=True)
 parser.add_argument('--output',type=Path,required=True)
 parser.add_argument('--samples',type=int,default=32)
 parser.add_argument('--station',type=int,default=7)
 parser.add_argument('--probe',type=int,default=0)
 parser.add_argument('--full-design',action='store_true')
 parser.add_argument('--mode-smoke',type=Path)
 args=parser.parse_args(argv);assert_checkout_modules()
 # Diagnostic instantiation may use the unchanged historical train calibration
 # bytes before a scoped current-source import exists. It creates no official
 # calibrated configuration or scientific gate. Official benchmark checks those.
 config=RunConfig(**json.loads(args.config.read_text()))
 if args.action in ('study-register','study-execute'):
  result=register_study(config,args.output,mode_smoke=args.mode_smoke) if args.action=='study-register' else execute_study(config,args.output,mode_smoke=args.mode_smoke)
  print(json.dumps(dict(status='REGISTERED_NOT_EXECUTED' if args.action=='study-register' else 'complete',result=result)))
  return 0
 if args.action=='accuracy':
  from .benchmarking import estimator_accuracy
  args.output.mkdir(parents=True,exist_ok=True)
  result=estimator_accuracy(config,args.output)
  proof=dict(kind='native_mc_estimator_accuracy',scope='MC only; within-step physics and MODEL acceptance separate',
   source=provenance(),temporal_profile=profile(config),calibration=reference(config.calibration),
   **result,MODEL=False,official_training=False,
   dependencies=verify_accuracy_cache(config,args.output)+[reference(args.output/name) for name in ('accuracy.json','reference_stability.json')])
  immutable_json(args.output/'estimator_accuracy.json',proof)
  print(json.dumps(proof));return 0
 stations=FULL_STATIONS if args.full_design else (args.station,)
 probes=FULL_PROBES if args.full_design else (args.probe,)
 target=args.output/f'probes_{args.samples}'
 if args.action=='register':
  record=register_probe(config,target,args.samples,stations=stations,probes=probes)
  print(json.dumps(dict(status='REGISTERED_NOT_EXECUTED',registration=str(target/'registration.json'),temporal_profile=record['temporal_profile'],native_started=False)))
 else:
  rows=execute_probe(config,target,args.samples,stations=stations,probes=probes)
  print(json.dumps(dict(status='complete',rows=len(rows),receipt=str(target/'receipt.json'),MODEL=False,accuracy_passed=False)))
 return 0


if __name__=='__main__':raise SystemExit(main())
