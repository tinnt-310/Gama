"""Guarded post-BUILD diagnostic tests. Synthetic receipts never grant PASS."""
from contextlib import ExitStack
from pathlib import Path
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from ranr.gama import matched_binding as binding
from ranr.gama.headless import METHODS, RunConfig
from ranr.gama.fixed_step import temporal_profile
from ranr.gama.evidence import reference
from ranr.paths import write_json


class MatchedBinding(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.checkout=Path(__file__).resolve().parents[1]
        self.source={'native_kernel':{'sha256':'synthetic-kernel'},
                     'gaml':{binding.MODEL:'synthetic-model-sha'},'orchestrator':{}}
        self.calibration=self.root/'candidate/calibration.json';self.output=self.root/'binding'
        self.plan_path=self.root/'plan.json';self.build_path=self.root/'BUILD.json'
        self.protocol=self.root/'protocol.json';self.design=self.root/'execution_design.json'
        write_json(self.protocol,dict(validation_seeds=list(range(920001,920007)),
            cases=['normal','high','burst'],methods=['RANR-AW','No-Prediction']))
        write_json(self.design,{'engineering_fixture':True})
        decision=self.root/'authority.txt';decision.write_text('Synthetic test authority only')
        self.authority=self.root/'authority.json'
        write_json(self.authority,dict(mission='gama-ranr-exploratory-20261121',approved=True,
            scientific_acceptance_required=True,user_decision=reference(decision)))
        runs={};self.folders=[]
        for seed in (800001,800002,800003):
            folder=self.root/'collections'/str(seed);self.folders.append(str(folder))
            write_json(folder/'configuration.json',dict(prediction_physical_clock=True,
                coupled_physics=True,physical_substep_seconds=1,step_seconds=60,incremental_externality=False))
            write_json(folder/'fitness_validation.json',dict(passed=True,before_fitness=True,source=self.source))
            write_json(folder/'physical_validation.json',{'engineering_fixture':True})
            write_json(folder/'completion.json',dict(status='complete',finished_min=4320))
            config=dict(seed=seed,calibrating=True,case='normal',warmup_minutes=360,
                measure_minutes=3600,deadline_minutes=360,background_cars=3000,private_evs=1000,electric_taxis=700)
            artifacts={f.name:reference(f)['sha256'] for f in folder.iterdir()}
            write_json(folder/'manifest.json',dict(status='complete',source=self.source,config=config,artifact_hashes=artifacts))
            runs[str(folder)]=reference(folder/'manifest.json')['sha256']
        context=dict(issuer=0,travel=[1.]*11,energy=5.,energy_by_station=[5.]*11,max_kw=7.)
        self.data=dict(backend='GAMA',split='train',source=self.source,runs=runs,
            input_sources={folder:self.source for folder in runs},energy_samples=[4.,5.,6.],
            arrival_prior=[context,context],eta_factors=[1.,1.1],
            prior_snapshots=[{'sid':sid} for sid in range(11)])
        write_json(self.calibration,self.data)
        commit=subprocess.check_output(['git','-C',str(self.checkout),'rev-parse','HEAD'],text=True).strip()
        write_json(self.build_path,dict(kind='TRAIN_ONLY_BUILD',id='SYNTHETIC_BUILD',
            source=str(self.checkout),source_commit=commit,folders=self.folders,output=str(self.calibration),references=[]))
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(binding,'ROOT',self.root))
        self.stack.enter_context(patch.object(binding,'source_commit',return_value='synthetic-target-commit'))
        self.stack.enter_context(patch.object(binding,'provenance',side_effect=lambda:self.source))
        self.stack.enter_context(patch('ranr.gama.execution.verify_recorded_python'))
        self.stack.enter_context(patch('ranr.gama.headless._launch',side_effect=AssertionError('JVM launch forbidden')))
        self.stack.enter_context(patch('ranr.gama.validation.run_model',side_effect=AssertionError('JVM launch forbidden')))
        self.calls=[]

    def plan(self):
        return binding.plan(self.build_path,self.output,self.authority,self.protocol,self.design,self.plan_path)

    def runner(self,model,experiment,steps,marker,*,parameters,seed,resource_output):
        self.calls.append(parameters['ranr_method'][1]);folder=Path(resource_output).parent
        method=parameters['ranr_method'][1]
        config=RunConfig(development=True,coupled_physics=True,prediction_physical_clock=True)
        actual=dict(**temporal_profile(config),method=method,calibration_file=str(self.calibration),
            calibration_source='GAMA_train',incremental_externality=False,scenarios=32,seed=900001)
        write_json(folder/'native/configuration.json',actual)
        identity=dict(method=method,calibration_file=str(self.calibration),calibration_source='GAMA_train',
            energy_samples=parameters['binding_expected_energy'][1],arrival_prior=parameters['binding_expected_arrivals'][1],
            prior_snapshots=parameters['binding_expected_snapshots'][1],eta_factors=parameters['binding_expected_eta'][1],
            station_snapshot_counts=[1]*11,samples=32,incremental_externality=False,
            energy_sum=15.,eta_sum=2.1,arrival_energy_sum=10.)
        write_json(folder/'binding_identity.json',identity)
        write_json(resource_output,dict(model=model,model_sha256=self.source['gaml'][model],
            experiment=experiment,steps=steps,marker=marker,seed=seed,parameters=parameters,
            python_execution={},resources=[dict(phase=phase,exit_code=0) for phase in ('xml','simulation')]))
        return marker

    def execute(self,runner=None):
        self.plan()
        return binding.execute(self.plan_path,native_runner=runner or self.runner)

    def test_plan_can_be_registered_before_build(self):
        self.calibration.unlink()
        record=self.plan()
        self.assertEqual(record['dependencies'],['SYNTHETIC_BUILD'])
        self.assertFalse(self.output.exists())
        with self.assertRaises(FileNotFoundError):binding.registration(self.plan_path)
        self.assertEqual(self.calls,[])

    def test_postbuild_registration_has_exact_counts_source_and_jars(self):
        self.plan();registered=binding.registration(self.plan_path)
        self.assertEqual(registered['calibration_identity']['counts'],
            dict(energy_samples=3,arrival_prior=2,prior_snapshots=11,eta_factors=2))
        self.assertEqual(registered['source']['native_kernel']['sha256'],'synthetic-kernel')
        self.assertEqual([j['method'] for j in registered['jobs']],list(METHODS))
        self.assertTrue(all(j['parameters']['ranr_incremental_externality']==['BOOL','false']
            and j['parameters']['ranr_prediction_physical_clock']==['BOOL','true'] for j in registered['jobs']))
        self.assertEqual(self.calls,[])

    def test_fake_four_method_execution_is_marked_and_not_native_acceptance(self):
        result=self.execute()
        self.assertEqual(self.calls,list(METHODS));self.assertIs(result['passed'],False)
        self.assertIs(result['engineering_fixture'],True)
        with self.assertRaisesRegex(ValueError,'Engineering/incomplete'):
            binding.verify_receipt(self.output/'receipt.json')
        proof=json.loads((self.output/'temporal_binding.json').read_text())
        self.assertIs(proof['MODEL'],False);self.assertIs(proof['calibration_acceptance'],False)

    def test_sealed_resume_never_executes_again(self):
        self.execute();before=list(self.calls)
        binding.execute(self.plan_path,native_runner=self.runner)
        self.assertEqual(self.calls,before)

    def test_wrong_actual_loaded_population_rejected(self):
        def wrong(*args,**kw):
            console=self.runner(*args,**kw);path=Path(kw['resource_output']).parent/'binding_identity.json'
            data=json.loads(path.read_text());data['energy_samples']+=1;write_json(path,data);return console
        with self.assertRaisesRegex(ValueError,'population differs'):self.execute(wrong)
        self.assertFalse((self.output/'receipt.json').exists())

    def test_wrong_station_population_rejected(self):
        def wrong(*args,**kw):
            console=self.runner(*args,**kw);path=Path(kw['resource_output']).parent/'binding_identity.json'
            data=json.loads(path.read_text());data['station_snapshot_counts'][0]+=1;write_json(path,data);return console
        with self.assertRaisesRegex(ValueError,'population differs'):self.execute(wrong)

    def test_wrong_loaded_energy_values_rejected_even_when_counts_match(self):
        def wrong(*args,**kw):
            console=self.runner(*args,**kw);path=Path(kw['resource_output']).parent/'binding_identity.json'
            data=json.loads(path.read_text());data['energy_sum']+=1;write_json(path,data);return console
        with self.assertRaisesRegex(ValueError,'numerical summary differs'):self.execute(wrong)

    def test_partial_failure_is_preserved_and_not_blindly_retried(self):
        def failed(*args,**kw):raise RuntimeError('preserved synthetic native failure')
        with self.assertRaisesRegex(RuntimeError,'synthetic native failure'):self.execute(failed)
        with self.assertRaisesRegex(ValueError,'Partial binding output'):
            binding.execute(self.plan_path,native_runner=self.runner)
        self.assertEqual(self.calls,[])

    def test_changed_calibration_after_registration_rejected(self):
        self.plan();binding.registration(self.plan_path)
        self.data['energy_samples'].append(10.);write_json(self.calibration,self.data)
        with self.assertRaisesRegex(ValueError,'Immutable receipt conflict'):
            binding.execute(self.plan_path,native_runner=self.runner)
        self.assertEqual(self.calls,[])

    def test_changed_protocol_after_plan_rejected(self):
        self.plan();write_json(self.protocol,{})
        with self.assertRaisesRegex(ValueError,'Evidence changed'):binding.registration(self.plan_path)

    def test_changed_source_after_plan_rejected(self):
        self.plan();self.source['gaml'][binding.MODEL]='changed'
        with self.assertRaisesRegex(ValueError,'plan source changed'):binding.registration(self.plan_path)

    def test_changed_kernel_rejected(self):
        self.plan();self.data['source']={**self.source,'native_kernel':{'sha256':'foreign'}}
        self.data['input_sources']={k:self.data['source'] for k in self.data['runs']}
        # Updating only the declaration cannot replace sealed collection source.
        write_json(self.calibration,self.data)
        with self.assertRaisesRegex(ValueError,'provenance/train split'):
            binding.registration(self.plan_path)

    def test_changed_sealed_actual_config_rejected(self):
        self.plan();write_json(Path(self.folders[0])/'configuration.json',{})
        with self.assertRaisesRegex(ValueError,'artifact changed'):binding.registration(self.plan_path)

    def test_missing_station_prior_rejected(self):
        self.data['prior_snapshots'].pop();write_json(self.calibration,self.data)
        self.plan()
        with self.assertRaisesRegex(ValueError,'station coverage'):binding.registration(self.plan_path)

    def test_invalid_arrival_context_rejected(self):
        self.data['arrival_prior'][0]['energy_by_station']=[];write_json(self.calibration,self.data)
        self.plan()
        with self.assertRaisesRegex(ValueError,'energy_by_station'):binding.registration(self.plan_path)

    def test_nonfinite_or_nonpositive_eta_rejected(self):
        self.data['eta_factors']=[0.];write_json(self.calibration,self.data);self.plan()
        with self.assertRaisesRegex(ValueError,'Nonfinite/nonpositive'):binding.registration(self.plan_path)

    def test_real_execution_requires_registered_heap_environment(self):
        self.plan()
        with patch.dict('os.environ',{'RANR_JAVA_HEAP_MIB':'8192'}):
            with self.assertRaisesRegex(ValueError,'heap/resource environment'):
                binding.execute(self.plan_path)
        self.assertEqual(self.calls,[])

    def test_fixture_assertions_use_registered_counts_and_keep_clock_integrity(self):
        text=(self.checkout/binding.MODEL).read_text()
        self.assertNotIn('6475',text);self.assertNotIn('1408',text)
        for field in ('energy','arrivals','snapshots','eta'):
            self.assertIn('binding_expected_'+field,text)
        for statement in ('assert !ranr_incremental_externality;',
                'assert ranr_prediction_physical_clock;', 'sum(ranr_stations collect each.installed_port_count)=125',
                'assert length(ranr_city_vehicles)=30;', 'station_count>0'):
            self.assertIn(statement,text)
