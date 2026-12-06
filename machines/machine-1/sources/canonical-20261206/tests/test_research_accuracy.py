"""Pre-freeze prerequisite rejection controls; no native jobs or real PASS."""
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from ranr.gama import benchmarking as benchmark, research_accuracy as research
from ranr.gama.headless import RunConfig
from ranr.gama.fixed_step import temporal_profile
from ranr.gama.evidence import reference, verify_reference
from ranr.paths import write_json


class ResearchAccuracyAdmission(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.calibration=self.root/'calibration.json'
        write_json(self.calibration,{'engineering_fixture':True})
        decision=self.root/'decision.txt';decision.write_text('Synthetic test authority only')
        self.authority=self.root/'authority.json'
        write_json(self.authority,dict(mission='gama-ranr-exploratory-20261121',approved=True,
            scientific_acceptance_required=True,user_decision=reference(decision)))
        self.config=RunConfig(development=True,coupled_physics=True,
            prediction_physical_clock=True,calibration=str(self.calibration),samples=8192)
        self.energy=self.root/'energy.json';write_json(self.energy,{'engineering_fixture':True})
        self.native=self.root/'outputs/gama_ranr/validation.json'
        write_json(self.native,dict(compile_checked=True,unified_fleet_checked=True))
        self.matched=dict(kind='matched_train_calibration_research_scope',
            dependencies=[reference(self.calibration)],MODEL=False,official_training=False)
        self.before=[]

    def run_benchmark(self,stage='accuracy',authority=True,research_mode=True,hours=96,**kwargs):
        def estimator(config,folder,*,before_probe):
            before_probe()
            write_json(folder/'accuracy.json',[dict(samples=8192,engineering_fixture=True)])
            write_json(folder/'reference_stability.json',dict(engineering_fixture=True))
            return dict(selected_samples=8192,reference_samples=32768)
        with ExitStack() as stack:
            stack.enter_context(patch.object(benchmark,'ROOT',self.root))
            stack.enter_context(patch.object(benchmark,'provenance',return_value={'engineering_fixture':True}))
            stack.enter_context(patch.object(benchmark,'estimator_accuracy',side_effect=estimator))
            stack.enter_context(patch.object(benchmark,'physical_accuracy',side_effect=AssertionError('retired cross-step work')))
            stack.enter_context(patch('ranr.gama.evidence.verify_native',return_value=json.loads(self.native.read_text())))
            stack.enter_context(patch('ranr.gama.evidence.read_evidence',return_value={'engineering_fixture':True}))
            stack.enter_context(patch('ranr.gama.fixed_step.verify_fixed_step_physics',return_value={'engineering_fixture':True}))
            stack.enter_context(patch('ranr.gama.fixed_step.verify_canonical_temporal_profile',side_effect=AssertionError('research must not construct official config')))
            stack.enter_context(patch.object(research,'verify_matched_train_calibration',return_value=self.matched))
            stack.enter_context(patch('ranr.gama.headless._launch',side_effect=AssertionError('native launch forbidden')))
            return benchmark.benchmark(self.config,self.root/'benchmark',[1],hours,stage=stage,
                standing_authority=self.authority if authority else None,
                fixed_step_energy=self.energy,before_launch=lambda:self.before.append('admitted'),
                research_accuracy=research_mode,**kwargs)

    def test_explicit_authorized_research_accuracy_precedes_freeze(self):
        result=self.run_benchmark()
        self.assertEqual(result['kind'],'research_mc_accuracy_prerequisite')
        self.assertIs(result['MODEL'],False);self.assertIs(result['official_training'],False)
        self.assertTrue(result['locked_config']['development'])
        self.assertEqual(result['thresholds'],{'mean':1.,'p95':5.,'externality':5.})
        self.assertEqual(self.before,['admitted'])
        for item in result['dependencies']:verify_reference(item)
        registration=json.loads((self.root/'benchmark/accuracy_registration.json').read_text())
        self.assertEqual(registration['status'],'complete')
        self.assertIs(registration['official_training'],False)

    def test_research_cannot_run_performance_or_all(self):
        for stage in ('performance','all'):
            with self.subTest(stage=stage),self.assertRaisesRegex(ValueError,'accuracy-only'):
                self.run_benchmark(stage=stage)

    def test_ordinary_development_benchmark_remains_rejected(self):
        with self.assertRaisesRegex(ValueError,'Official benchmark'):
            self.run_benchmark(research_mode=False)

    def test_missing_authority_rejected(self):
        with self.assertRaisesRegex(ValueError,'standing authority'):
            self.run_benchmark(authority=False,hours=72)

    def test_missing_native_energy_rejected(self):
        self.energy=None
        with self.assertRaisesRegex(ValueError,'energy/physics'):
            self.run_benchmark()

    def test_revoked_authority_rejected(self):
        record=json.loads(self.authority.read_text());record['revoked']=True
        write_json(self.authority,record)
        with self.assertRaisesRegex(ValueError,'standing authority'):
            self.run_benchmark()

    def test_calibrating_cannot_be_mislabelled_accuracy(self):
        self.config=RunConfig(**{**asdict(self.config),'calibrating':True})
        with self.assertRaisesRegex(ValueError,'accuracy-only'):
            self.run_benchmark()

    def test_research_mode_must_be_boolean(self):
        with self.assertRaisesRegex(ValueError,'boolean'):
            self.run_benchmark(research_mode=1)

    def test_existing_official_temporal_guard_is_unchanged(self):
        with patch('ranr.gama.fixed_step.verify_canonical_temporal_profile',
                side_effect=ValueError('canonical freeze still required')):
            with self.assertRaisesRegex(ValueError,'canonical freeze'):
                RunConfig(calibration=str(self.calibration),coupled_physics=True)

    def test_source_bound_scoped_physics_supported_without_transferring_calibration(self):
        adapter=self.root/'adapter.json';write_json(adapter,{'engineering_fixture':True})
        scope=dict(temporal_profile=temporal_profile(self.config),
            inputs={'finite_native':reference(self.native)},finite_physics={'verified_fixture':True})
        with patch('ranr.gama.scoped_evidence.verify_compatibility',return_value=scope) as verify:
            result=self.run_benchmark(fixed_step_compatibility=adapter)
        verify.assert_called_once_with(adapter)
        self.assertIn(reference(adapter),result['dependencies'])
        self.assertEqual(result['matched_train_calibration'],self.matched)

    def test_scoped_physics_wrong_profile_rejected(self):
        with patch('ranr.gama.scoped_evidence.verify_compatibility',return_value={'temporal_profile':{}}):
            with self.assertRaisesRegex(ValueError,'temporal profile'):
                self.run_benchmark(fixed_step_compatibility=self.root/'adapter.json')


class MatchedCalibrationResearchScope(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name);self.calibration=self.root/'calibration.json'
        self.config=RunConfig(development=True,coupled_physics=True,prediction_physical_clock=True,
            calibration=str(self.calibration),samples=8192)
        self.source={'engineering_fixture':'collection-source'}
        self.runs={}
        for seed in (800001,800002,800003):
            folder=self.root/str(seed);folder.mkdir()
            collected={**asdict(self.config),'seed':seed,'calibrating':True,'trace':True,
                'samples':4,'calibration':'','timeout_seconds':28800}
            write_json(folder/'manifest.json',dict(status='complete',source=self.source,config=collected))
            self.runs[str(folder)]=reference(folder/'manifest.json')['sha256']
        self.data=dict(backend='GAMA',split='train',runs=self.runs,
            input_sources={folder:self.source for folder in self.runs})
        self.save()

    def save(self):write_json(self.calibration,self.data)

    def verify(self):
        with patch.object(research,'validate_calibration_binding') as binding,\
             patch.object(research,'validate_collection') as raw:
            result=research.verify_matched_train_calibration(self.config)
        binding.assert_called_once_with(self.config)
        self.assertEqual(raw.call_count,3)
        return result

    def change_manifest(self,original_seed,**changes):
        path=self.root/str(original_seed)/'manifest.json';data=json.loads(path.read_text())
        data['config'].update(changes);write_json(path,data)
        self.runs[str(path.parent)]=reference(path)['sha256'];self.save()

    def test_matched_raw_collections_checked_but_not_calibration_accepted(self):
        result=self.verify()
        self.assertEqual(result['collection_seeds'],[800001,800002,800003])
        self.assertIs(result['calibration_acceptance'],False)
        self.assertIs(result['MODEL'],False)

    def test_uncoupled_historical_calibration_rejected(self):
        self.change_manifest(800001,coupled_physics=False,prediction_physical_clock=False)
        with self.assertRaisesRegex(ValueError,'physical/temporal'):
            self.verify()

    def test_changed_physical_population_rejected(self):
        self.change_manifest(800001,private_evs=2)
        with self.assertRaisesRegex(ValueError,'physical/temporal'):
            self.verify()

    def test_heldout_seed_cannot_be_imported(self):
        self.change_manifest(800001,seed=920001)
        with self.assertRaisesRegex(ValueError,'train provenance'):
            self.verify()

    def test_duplicate_train_seed_rejected(self):
        self.change_manifest(800002,seed=800001)
        with self.assertRaisesRegex(ValueError,'seeds changed'):
            self.verify()

    def test_hash_changed_manifest_rejected(self):
        (self.root/'800001/manifest.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'manifest changed'):
            self.verify()

    def test_incomplete_collection_set_rejected(self):
        self.data['runs']={};self.save()
        with self.assertRaisesRegex(ValueError,'three linked'):
            self.verify()

    def test_nontrain_calibration_rejected(self):
        self.data['split']='validation';self.save()
        with self.assertRaisesRegex(ValueError,'train-only'):
            self.verify()

    def test_source_binding_failure_propagates(self):
        with patch.object(research,'validate_calibration_binding',side_effect=ValueError('source changed')):
            with self.assertRaisesRegex(ValueError,'source changed'):
                research.verify_matched_train_calibration(self.config)

    def test_old_collector_p01_requires_sealed_actual_identity(self):
        folder=self.root/'800001';path=folder/'manifest.json';data=json.loads(path.read_text())
        del data['config']['prediction_physical_clock']
        actual=folder/'configuration.json';write_json(actual,dict(prediction_physical_clock=True))
        data['artifact_hashes']={'configuration.json':reference(actual)['sha256']}
        write_json(path,data);self.runs[str(folder)]=reference(path)['sha256'];self.save()
        self.verify()
        write_json(actual,dict(prediction_physical_clock=False))
        with self.assertRaisesRegex(ValueError,'sealed actual P01'):
            self.verify()

    def test_raw_collection_failure_propagates(self):
        with patch.object(research,'validate_calibration_binding'),\
             patch.object(research,'validate_collection',side_effect=ValueError('raw F04 failed')):
            with self.assertRaisesRegex(ValueError,'raw F04 failed'):
                research.verify_matched_train_calibration(self.config)
