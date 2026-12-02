"""Fake execution only: native probe mode/cache contracts, never scientific PASS."""
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
import csv,json,tempfile,unittest
from unittest.mock import patch
from ranr.gama import mc_probes as mc,benchmarking as bm,pipeline
from ranr.gama.headless import RunConfig,METHODS
from ranr.paths import write_json,digest
from ranr.gama.standing_authority import bind_authority

class McBindingTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
  self.calibration=self.root/'calibration.json';write_json(self.calibration,dict(backend='GAMA',split='train',energy_samples=[10,20,30],arrival_prior=[{},{}]))
  self.config=RunConfig(development=True,coupled_physics=True,prediction_physical_clock=True,step_seconds=60,samples=8192,calibration=str(self.calibration))
  self.source=dict(engineering_fixture=True,gaml={mc.MODEL:digest(mc.ROOT/mc.MODEL)})
  self.stack=ExitStack();self.addCleanup(self.stack.close)
  self.stack.enter_context(patch.object(mc,'provenance',return_value=self.source))
  self.stack.enter_context(patch.object(bm,'provenance',return_value=self.source))
  self.stack.enter_context(patch('ranr.gama.execution.verify_recorded_python'))
  self.stack.enter_context(patch('ranr.gama.validation.run_model',side_effect=AssertionError('Native launch forbidden in MC engineering tests')))
  self.calls=[];self.bad_identity=None

 def fake_native(self,model,experiment,steps,marker,*,parameters,seed,resource_output):
  self.calls.append(dict(parameters=parameters,seed=seed));folder=Path(resource_output).parent
  reg=json.loads((folder/'registration.json').read_text());actual=reg['expected_actual_identity']
  if self.bad_identity:self.bad_identity(actual)
  write_json(folder/'actual_identity.json',actual)
  with (folder/'probes.csv').open('w') as stream:
   writer=csv.writer(stream);writer.writerow(['method','station','probe','mean','p95','externality'])
   for method in METHODS[:3]:
    for sid in actual['stations']:
     for probe in actual['probes']:writer.writerow([method,sid,probe,1.,2.,-3.])
  write_json(resource_output,dict(model=model,model_sha256=digest(mc.ROOT/model),experiment=experiment,steps=steps,
   marker=marker,parameters=parameters,seed=seed,python_execution={'engineering':True},
   resources=[dict(phase=phase,exit_code=0,wall_seconds=.1) for phase in ('xml','simulation')]))
  return marker

 def run_probe(self,folder=None,**kwargs):return mc.execute_probe(self.config,folder or self.root/'probe',32,native_runner=self.fake_native,stations=(7,),probes=(0,),**kwargs)

 def test_explicit_world_physical_p01_and_legacy_parameters(self):
  rows=self.run_probe();self.assertEqual(len(rows),3)
  params=self.calls[0]['parameters']
  self.assertEqual(params['step'],['FLOAT',60]);self.assertEqual(params['ranr_prediction_physical_clock'],['BOOL','true'])
  self.assertEqual(params['ranr_coupled_physics'],['BOOL','true']);self.assertEqual(params['ranr_incremental_externality'],['BOOL','false'])
  self.assertEqual(params['ranr_physical_substep'],['FLOAT',1.]);self.assertEqual(params['probe_station_begin'],['INT',7])
  receipt=json.loads((self.root/'probe/receipt.json').read_text())
  self.assertTrue(receipt['engineering_fixture']);self.assertFalse(receipt['MODEL']);self.assertFalse(receipt['accuracy_passed'])

 def test_actual_p01_mismatch_rejected_before_sealing(self):
  self.bad_identity=lambda actual:actual['temporal_profile'].update(prediction_physical_clock=False)
  with self.assertRaisesRegex(ValueError,'Actual native MC'):self.run_probe()
  self.assertFalse((self.root/'probe/receipt.json').exists())

 def test_actual_calibration_default_and_step_mismatch_rejected(self):
  for name,change in [('calibration',lambda actual:actual.update(calibration_source='development')),
    ('step',lambda actual:actual['temporal_profile'].update(step_seconds=1)),
    ('energy',lambda actual:actual.update(energy_samples_count=1))]:
   self.bad_identity=change
   with self.assertRaisesRegex(ValueError,'Actual native MC'):self.run_probe(self.root/name)

 def test_verified_cache_reuses_without_execution_and_hashes_raw_csv(self):
  self.run_probe();self.run_probe();self.assertEqual(len(self.calls),1)
  path=self.root/'probe/probes.csv';path.write_text(path.read_text().replace('1.0','9.0'))
  with self.assertRaisesRegex(ValueError,'receipt/artifact changed'):self.run_probe()
  self.assertEqual(len(self.calls),1)

 def test_config_p01_changed_cache_never_transfers(self):
  self.run_probe();self.config=replace(self.config,prediction_physical_clock=False)
  with self.assertRaisesRegex(ValueError,'receipt conflict'):self.run_probe()
  self.assertEqual(len(self.calls),1)

 def test_changed_calibration_or_source_rejected_on_reuse(self):
  self.run_probe();self.calibration.write_text(self.calibration.read_text()+' ')
  with self.assertRaisesRegex(ValueError,'receipt conflict'):self.run_probe()

 def test_engineering_receipt_cannot_be_used_as_native_accuracy(self):
  self.run_probe();record=json.loads((self.root/'probe/registration.json').read_text())
  with self.assertRaisesRegex(ValueError,'Engineering MC'):mc.checked_probe(self.root/'probe',record)

 def test_publication_crash_recovers_without_duplicate_execution(self):
  original=mc.immutable_json
  def fail(path,value):
   if Path(path).name=='receipt.json':raise OSError('receipt publication interrupted')
   return original(path,value)
  with patch.object(mc,'immutable_json',side_effect=fail):
   with self.assertRaisesRegex(OSError,'publication interrupted'):self.run_probe()
  self.run_probe();self.assertEqual(len(self.calls),1)

 def test_partial_native_output_never_reruns_implicitly(self):
  folder=self.root/'probe';mc.register_probe(self.config,folder,32,stations=(7,),probes=(0,))
  (folder/'probes.csv').write_text('partial')
  with self.assertRaisesRegex(ValueError,'Partial MC'):self.run_probe()
  self.assertFalse(self.calls)

 def test_legacy_csv_preserved_requires_explicit_review_or_fresh_output(self):
  legacy=self.root/'probes_32.csv';legacy.write_text('historical raw CSV')
  with self.assertRaisesRegex(ValueError,'Historical unbound'):bm._probes(self.config,self.root,32)
  self.assertEqual(legacy.read_text(),'historical raw CSV')

 def test_probe_design_and_nonfinite_metrics_rejected(self):
  for stations in [(7,7),(-1,),(),(0,2)]:
   with self.assertRaises(ValueError):mc.register_probe(self.config,self.root/'bad',32,stations=stations)
  self.run_probe();path=self.root/'probe/probes.csv';path.write_text(path.read_text().replace('1.0','nan'))
  with self.assertRaisesRegex(ValueError,'Nonfinite'):self.run_probe()

 def test_thresholds_and_95percent_stability_unchanged(self):
  self.assertEqual(bm.THRESHOLDS,dict(mean=1.,p95=5.,externality=5.))
  exact={key:dict(mean=0.,p95=0.,externality=0.) for key in bm.PROBE_KEYS}
  boundary={key:dict(mean=1.,p95=5.,externality=5.) for key in bm.PROBE_KEYS}
  self.assertTrue(all(r['pass_fraction']==1 for r in bm.probe_errors(boundary,exact).values()))
  self.assertTrue(all(r['pass_fraction']==0 for r in bm.probe_errors(boundary,exact,.5).values()))

 def test_study_registration_locks8192_and_only_adaptive16384_32768(self):
  plan=mc.register_study(self.config,self.root/'study')
  self.assertEqual(plan['reference_pairs'],[[8192,16384],[16384,32768]])
  self.assertEqual(plan['minimum_pass_fraction'],.95);self.assertFalse(self.calls)
  for n in (8192,16384,32768):
   reg=json.loads((self.root/f'study/probes_{n}/registration.json').read_text())
   self.assertTrue(reg['full_accuracy_design']);self.assertEqual(reg['expected_actual_identity']['samples'],n)

 def authority(self):
  decision=self.root/'decision';decision.write_text('engineering explicit authority')
  path=self.root/'authority.json';write_json(path,dict(mission='gama-ranr-exploratory-20261121',approved=True,scientific_acceptance_required=True,user_decision=dict(path=str(decision),sha256=digest(decision))))
  return bind_authority(path)

 def test_budget72_legacy_and_standing_bound_extension(self):
  times={method:1. for method in METHODS}
  with self.assertRaises(ValueError):pipeline.benchmark_budget(times,times,3,hours=100)
  budget=pipeline.benchmark_budget(times,times,3,hours=100,standing_authority=self.authority())
  self.assertEqual(budget['hours'],100);self.assertEqual(budget['workers'],3)

 def test_fullstudy_requires_native_mode_smoke_before_first_large_probe(self):
  with patch.object(mc,'execute_probe') as execute:
   with self.assertRaisesRegex(ValueError,'native mode smoke'):mc.execute_study(self.config,self.root/'study')
   execute.assert_not_called()

 def test_registered_study_stops_after_first_stable_pair(self):
  called=[];folder=self.root/'study'
  def probe(config,target,samples):
   called.append(samples);write_json(Path(target)/'receipt.json',dict(engineering_fixture=True,samples=samples))
   return {key:dict(mean=0.,p95=0.,externality=0.) for key in bm.PROBE_KEYS}
  smoke=self.root/'smoke.json';write_json(smoke,dict(engineering_fixture=True))
  with patch.object(mc,'verify_mode_smoke',return_value=mc.reference(smoke)),patch.object(mc,'execute_probe',side_effect=probe):
   result=mc.execute_study(self.config,folder,mode_smoke=self.root/'smoke')
  self.assertEqual(called,[8192,16384,8192]);self.assertEqual(result['reference_samples'],16384)
  self.assertEqual(result['reference_pairs_executed'],1)
  self.assertFalse(result['MODEL'])

 def test_registered_study_32768_only_after_unstable_reference_and_reports_locked_failure(self):
  called=[];folder=self.root/'study'
  def probe(config,target,samples):
   called.append(samples);write_json(Path(target)/'receipt.json',dict(engineering_fixture=True,samples=samples))
   return {key:dict(mean=10. if samples==8192 else 0.,p95=0.,externality=0.) for key in bm.PROBE_KEYS}
  smoke=self.root/'smoke.json';write_json(smoke,dict(engineering_fixture=True))
  with patch.object(mc,'verify_mode_smoke',return_value=mc.reference(smoke)),patch.object(mc,'execute_probe',side_effect=probe):
   with self.assertRaisesRegex(ValueError,'Locked8192'):mc.execute_study(self.config,folder,mode_smoke=self.root/'smoke')
  self.assertEqual(called,[8192,16384,16384,32768,8192])
  self.assertFalse(json.loads((folder/'mc_accuracy.json').read_text())['passed'])
