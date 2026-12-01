"""Native physical fixture -> unchanged event rows -> real public replay API.

The controlled fixture metadata is explicitly not a full episode or fitness proof.
"""
import argparse,csv,json,math,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
H=None

def execute(mode):
 from ranr.paths import ROOT,digest,write_json
 from ranr.gama.headless import provenance
 from ranr.gama.validation import run_model
 from ranr.gama.counterfactual import prepare,execute as replay
 s=ROOT;identity=provenance()
 plan=dict(source=dict(path=str(s),commit=subprocess.check_output(['git','-C',str(s),'rev-parse','HEAD'],text=True).strip()),
  scope='Controlled stationary VF3/VF5 service attributes, actual <=1s coupled clock, one port or one robot/two bays/one dock. Public replay API and independent nonzero full-cohort H. Not a full episode or global predictive/calibration acceptance.')
 out=H/mode
 if out.exists():raise FileExistsError('Preserve prior execution')
 out.mkdir();write_json(out/'STATE.json',dict(phase='NATIVE_PHYSICAL_TRACE_RUNNING',started_at=time.time()))
 try:
  console=run_model('models/tests/VinfastObservedReplay.gaml','vinfast_observed_replay',1,'VINFAST_OBSERVED_REPLAY_PASS',parameters=dict(charging_system_mode=('STRING',mode),fixture_output=('STRING',str(out/'physical_trace.json'))),seed=123,resource_output=out/'physical_resources.json');(out/'physical_console.log').write_text(console)
  data=json.loads((out/'physical_trace.json').read_text());assert data['kind']=='controlled_native_physical_trace' and data['mode']==mode and data['served']==2
  traits=data['vehicles'];assert sorted((t['battery_capacity_kwh'],t['max_kw']) for t in traits)==[(18.64,24),(37.23,50)]
  assert all(abs(t['delivered']-1.)<1e-8 for t in traits)
  folder=out/'controlled_fixture';folder.mkdir()
  config=dict(charging_system_mode=mode,fleet_identity='vinfast-heterogeneous-v1',charge_efficiency=.9,station_events='',seed=123,case='controlled_fifo_fixture',method='RANR-AW')
  write_json(folder/'manifest.json',dict(kind='CONTROLLED_NATIVE_FIXTURE_METADATA',source=identity,config=config,full_episode=False,fitness_acceptance=False,raw_trace_sha256=digest(out/'physical_trace.json')))
  write_json(folder/'configuration.json',config);write_json(folder/'vehicle_traits.json',traits)
  write_json(folder/'station_inventory.json',[dict(sid=0,name='cs_1',ports=data['ports'],robot_config=data['robot_config'])])
  rows=[dict(row,terminal_record=row['event']) for row in data['events']]
  assert len([r for r in rows if r['event']=='arrival'])==2
  with (folder/'events.csv').open('w') as stream:
   writer=csv.DictWriter(stream,fieldnames=sorted(set().union(*(row.keys() for row in rows))));writer.writeheader();writer.writerows(rows)
  # Times/SOC are copied exactly as emitted; no time rounding or inserted events.
  with (folder/'events.csv').open() as stream:
   converted=list(csv.DictReader(stream))
  assert all(float(r['time_min'])==v['time_min'] for r,v in zip(converted,data['events']))
  first=min((r for r in rows if r['event']=='arrival'),key=lambda r:r['time_min'])
  probe=dict(request_id=first['request_id'],leg=first['leg'],horizon_end=1000./60.)
  payload=prepare(folder,[probe],out/'replay_input.json');write_json(out/'STATE.json',dict(phase='PUBLIC_API_REPLAY_RUNNING'))
  proof=replay(out/'replay_input.json',out/'replay_output.json',out/'public_api_evidence.json');actual=proof['rows'][0]['physical_H']
  if mode=='fixed_station':expected=(3600/(.9*24)-30)/60.
  else:
   c=data['robot_config'];assert c['robots']==1 and c['parking']==2 and c['docks']==1 and c['transfer_efficiency']==.9
   expected=(3600/(.9*24)+c['disconnect_seconds']+c['bay_spacing_m']/c['speed_mps']+c['connect_seconds']-30)/60.
  assert abs(actual-expected)<=1e-7 and actual>1.,'Independent nonzero-H analytic comparison failed'
  unchanged=provenance()==identity;assert unchanged
  receipt=dict(status='VINFAST_OBSERVED_NONZERO_H_API_COMPLETE',passed=True,source=identity,source_unchanged=unchanged,target_commit=plan['source']['commit'],charging_system_mode=mode,seed=123,observed_jobs=2,profiles=['VF 3','VF 5'],physical_H_min=actual,independent_expected_H_min=expected,H_error_min=abs(actual-expected),insertion_fidelity_error_min=proof['max_fidelity_error_min'],compared_observed_jobs=proof['compared_observed_jobs'],scope=plan['scope'],full_episode=False,predictive_validity=False,calibration_acceptance=False,MODEL=False,official_training=False,artifact_hashes={str(p.relative_to(out)):digest(p) for p in out.rglob('*') if p.is_file() and p.name not in ['STATE.json','RECEIPT.json']})
  write_json(out/'RECEIPT.json',receipt);write_json(out/'STATE.json',dict(phase='COMPLETED',finished_at=time.time()));print(json.dumps({k:receipt[k] for k in ['status','charging_system_mode','physical_H_min','H_error_min','insertion_fidelity_error_min']}),flush=True)
 except BaseException as error:
  write_json(out/'STATE.json',dict(phase='FAIL',error=str(error)));raise

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--mode',choices=['fixed_station','mobile_robot','both'],default='both');a=p.parse_args();H=a.output.resolve();H.mkdir(parents=True,exist_ok=True)
 for mode in (['fixed_station','mobile_robot'] if a.mode=='both' else [a.mode]):execute(mode)
