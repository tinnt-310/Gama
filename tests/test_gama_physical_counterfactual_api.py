import csv,importlib.util,json,math,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('counterfactual_api_test',P/'scripts/recovery_pipeline/physical_counterfactual.py')
cf=importlib.util.module_from_spec(spec);spec.loader.exec_module(cf)
class APIContractTests(unittest.TestCase):
 def folder(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);p=Path(tmp.name)
  (p/'manifest.json').write_text(json.dumps(dict(config=dict(seed=21003,case='burst',method='RANR-AW',station_events=''))))
  (p/'configuration.json').write_text(json.dumps(dict(battery_capacity_kwh=60,charge_efficiency=.9,station_events='')))
  (p/'station_inventory.json').write_text(json.dumps([dict(sid=0,name='fixture',ports={'0':60})]))
  return p
 def event(self,key,at,order=0):
  return dict(request_id=key,leg='0',terminal_record='arrival',time_min=str(at),target_soc='50',soc='40',ev_limit_kw='60',token=key,station_sid='0')
 def events(self,p,rows):
  with (p/'events.csv').open('w') as f:
   w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 def test_fractional_arrivals_preserved_exactly(self):
  p=self.folder();x=math.nextafter(.5,1.);self.events(p,[self.event('a',x)])
  jobs=cf.load_episode(p)[2];self.assertEqual(jobs[('a',0)]['at'],x)
 def test_nonfinite_arrival_rejected(self):
  p=self.folder();self.events(p,[self.event('a',float('nan'))])
  with self.assertRaises(ValueError):cf.load_episode(p)
 def test_cutoff_excludes_one_ulp_future_and_cancel_is_scoped(self):
  p=self.folder();a=self.event('a',.25);b=self.event('b',1.);c=self.event('future',math.nextafter(1.,2.));cancel={**b,'terminal_record':'cancelled','time_min':'2.0'}
  self.events(p,[a,b,c,cancel]);probe=dict(request_id='a',leg=0,horizon_end=1.)
  payload=cf.prepare(p,[probe],p/'input.json');arr=[x for x in payload['operations'] if x['operation']=='arrival']
  self.assertEqual(len(arr),3);self.assertFalse(any('future' in x['identity'] for x in arr))
  cancels=[x for x in payload['operations'] if x['operation']=='cancel'];self.assertEqual({x['station_index'] for x in cancels},{0,1})
 def test_input_identity_changes_with_physics(self):
  p=self.folder();self.events(p,[self.event('a',.25)]);probe=dict(request_id='a',leg=0,horizon_end=1.)
  a=cf.prepare(p,[probe],p/'a.json');self.events(p,[{**self.event('a',.25),'ev_limit_kw':'30'}]);b=cf.prepare(p,[probe],p/'b.json');self.assertNotEqual(a['input_identity'],b['input_identity'])
 def test_public_execute_wraps_batch_and_disables_trace(self):
  p=self.folder();payload=dict(seed=21003,input_identity='fixture',operations=[dict(operation='arrival',identity='a')],expected_waits={'a':0.},comparisons=[])
  (p/'input.json').write_text(json.dumps(payload))
  def native(model,experiment,steps,marker,parameters,seed,resource_output):
   self.assertEqual(steps,1);self.assertEqual(set(parameters),{'replay_input'})
   batch=Path(parameters['replay_input'][1]);trial=json.loads(batch.read_text())['trials'][0]
   self.assertFalse(trial['capture_trace']);self.assertEqual(trial['input_identity'],'fixture')
   Path(trial['output']).write_text(json.dumps(dict(input_identity='fixture',waits={'a':0.})));Path(resource_output).write_text('{}');return 'UNIT_TEST_DOUBLE_ONLY'
  with patch('ranr.gama.validation.run_model',side_effect=native),patch('ranr.gama.headless.provenance',return_value={'fixture':True}):
   result=cf.execute(p/'input.json',p/'output.json',p/'proof.json')
  self.assertEqual(result['compared_observed_jobs'],1);self.assertEqual(json.loads((p/'input.json').read_text()),payload)
if __name__=='__main__':unittest.main()
