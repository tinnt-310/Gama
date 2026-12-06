"""Adapter integrity/acceptance controls. Synthetic records are not native PASS."""
import ast
import copy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ranr.gama import fixed_step, scoped_evidence as adapter
from ranr.gama.headless import RunConfig
from ranr.paths import digest


class AdapterIntegrity(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name);self.path=self.folder/'adapter.json'
        self.config=RunConfig(development=True,coupled_physics=True,prediction_physical_clock=True,
            calibration=str(self.folder/'calibration.json'))
        Path(self.config.calibration).write_text('{}')
        self.checked=dict(target_source={'fixture':'target'},projection=[{'fixture':'exact'}],
            execution_sources={'fixture':'retained historical source'},temporal_profile=fixed_step.temporal_profile(self.config),
            calibration={'path':self.config.calibration,'sha256':digest(Path(self.config.calibration))},
            finite_physics={'step_seconds':60},finite_native_fixtures=[{'fixture':'native'}],
            full_native=[{'fixture':'raw F04'}],binding={'path':'historical_binding.json','sha256':'retained'})
        self.proof=dict(kind=adapter.KIND,scopes=list(adapter.SCOPES),target_checkout=str(adapter.ROOT),
            target_commit='committed',inputs={'fixture':'immutable'},**self.checked,
            global_source_equivalence=False,scientific_gate_transfer=False,MODEL=False,
            MC_accuracy_transfer=False,predictive_acceptance_transfer=False)

    def verify(self, *, config=None):
        self.path.write_text(json.dumps(self.proof))
        with patch.object(adapter,'git',return_value='committed'), \
             patch('ranr.gama.headless.provenance',return_value={'fixture':'target'}), \
             patch.object(adapter,'inspect',return_value=self.checked):
            return adapter.verify_compatibility(self.path,config=config)

    def test_preserves_execution_identity(self):
        result=self.verify(config=self.config)
        self.assertEqual(result['execution_sources'],self.checked['execution_sources'])
        self.assertNotEqual(result['execution_sources'],result['target_source'])

    def test_foreign_target_rejected(self):
        self.proof['target_source']={'foreign':True}
        with self.assertRaisesRegex(ValueError,'target source'):self.verify()

    def test_foreign_execution_source_rejected(self):
        self.proof['execution_sources']={'foreign':True}
        with self.assertRaisesRegex(ValueError,'execution_sources'):self.verify()

    def test_missing_projection_rejected(self):
        self.proof['projection']=[]
        with self.assertRaisesRegex(ValueError,'Missing scientific dependency'):self.verify()

    def test_modified_projection_rejected(self):
        self.proof['projection']=[{'fixture':'tampered'}]
        with self.assertRaisesRegex(ValueError,'projection changed'):self.verify()

    def test_changed_raw_evidence_rejected(self):
        self.proof['full_native']=[{'fixture':'changed raw F04'}]
        with self.assertRaisesRegex(ValueError,'full_native'):self.verify()

    def test_global_or_MC_predictive_gate_transfer_rejected(self):
        for name in ('global_source_equivalence','scientific_gate_transfer','MODEL','MC_accuracy_transfer','predictive_acceptance_transfer'):
            with self.subTest(name=name):
                old=self.proof[name];self.proof[name]=True
                with self.assertRaisesRegex(ValueError,'gate transfer'):self.verify()
                self.proof[name]=old

    def test_missing_scope_rejected(self):
        self.proof['scopes'].pop()
        with self.assertRaisesRegex(ValueError,'scope'):self.verify()

    def test_selected_profile_mismatch_rejected(self):
        self.config=RunConfig(development=True,coupled_physics=True,prediction_physical_clock=False,calibration=self.config.calibration)
        with self.assertRaisesRegex(ValueError,'temporal profile'):self.verify(config=self.config)

    def test_selected_calibration_mismatch_rejected(self):
        Path(self.config.calibration).write_text('{"changed":true}')
        with self.assertRaisesRegex(ValueError,'calibration'):self.verify(config=self.config)

    def test_missing_original_inputs_cannot_build_after_dirty_checkout(self):
        with patch.object(adapter,'git',return_value='dirty'):
            with self.assertRaisesRegex(ValueError,'Commit target source'):
                adapter.build_compatibility(temporal_binding='x',finite_validation='x',energy_regression='x',ab_registration='x',output=self.path)

    def test_foreign_origin_commit_rejected(self):
        source={'native_kernel':{'artifacts':[{'path':'/tmp/foreign/source/scripts/java/RanrKernel.java'}]}}
        with patch.object(adapter,'git',return_value='foreign'):
            with self.assertRaisesRegex(ValueError,'Foreign execution source'):
                adapter.verify_origin(source,'binding')

    def test_raw_reference_hash_corruption_rejected(self):
        item=self.folder/'raw.json';item.write_text('{}');ref=adapter.reference(item)
        item.write_text('{"changed":true}')
        with self.assertRaisesRegex(ValueError,'Evidence changed'):adapter.read(ref)

    def test_rehashed_foreign_evidence_cannot_replace_reviewed_roots(self):
        foreign={name:{'path':'/unread/foreign.json','sha256':'newhash'} for name in adapter.TRUSTED_EVIDENCE}
        with self.assertRaisesRegex(ValueError,'Foreign/unreviewed evidence root'):
            adapter.inspect(foreign)


class ExistingAcceptanceHooks(unittest.TestCase):
    def test_selected_step_adapter_is_optional_explicit(self):
        config=SimpleNamespace()
        with patch.object(adapter,'verify_compatibility',return_value={'finite_physics':{'native':'retained'}}) as verify:
            result=fixed_step.verify_fixed_step_physics(config,compatibility='adapter.json')
        self.assertEqual(result,{'native':'retained'})
        verify.assert_called_once_with('adapter.json',config=config)

    def test_official_guard_retains_scientific_flags_and_links_original_binding(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary);(folder/'design_freeze.json').write_text('{}')
            calibration=folder/'calibration.json';calibration.write_text('{}')
            compat=folder/'adapter.json';compat.write_text('{}');compat_ref=adapter.reference(compat)
            config=RunConfig(development=True,coupled_physics=True,prediction_physical_clock=True,calibration=str(calibration))
            binding={'path':'immutable historical binding','sha256':'original'}
            freeze=dict(temporal_profile=fixed_step.temporal_profile(config),calibration_sha256=digest(calibration),
                temporal_binding=binding,temporal_binding_compatibility=compat_ref,dependencies=[binding,compat_ref],
                **{n:True for n in ('calibration_passed','information_passed','exposure_passed',
                    'objective_sensitivity_passed','design_validation_passed')})
            with patch('ranr.gama.headless.OUTPUT',folder), \
                 patch('ranr.gama.evidence.read_evidence',return_value=freeze), \
                 patch.object(adapter,'verify_compatibility',return_value={'binding':binding}) as verify:
                self.assertEqual(fixed_step.verify_canonical_temporal_profile(config),freeze)
                verify.assert_called_once_with(compat,config=config)
                freeze['calibration_passed']=False
                with self.assertRaisesRegex(ValueError,'does not accept'):
                    fixed_step.verify_canonical_temporal_profile(config)
                freeze['calibration_passed']=True;freeze['dependencies']=[binding]
                with self.assertRaisesRegex(ValueError,'not hash linked'):
                    fixed_step.verify_canonical_temporal_profile(config)
                freeze['dependencies']=[binding,compat_ref]
                verify.return_value={'binding':{'foreign':'binding'}}
                with self.assertRaisesRegex(ValueError,'different native binding'):
                    fixed_step.verify_canonical_temporal_profile(config)

    def test_adapter_source_projection_preserves_native_verifier(self):
        from ranr.paths import ROOT
        import subprocess
        before=Path(tempfile.mkdtemp());self.addCleanup(lambda:__import__('shutil').rmtree(before))
        relative='src/ranr/gama/fixed_step.py';path=before/relative;path.parent.mkdir(parents=True)
        path.write_bytes(subprocess.check_output(['git','-C',str(ROOT),'show',adapter.TRUSTED_COMMITS['binding']+':'+relative]))
        rows=[];adapter.fixed_step_projection(rows,before)
        self.assertTrue(rows)
        # A change to the native core cannot hide behind the optional adapter.
        current=adapter.functions(ROOT/relative)
        altered=copy.deepcopy(current)
        altered['verify_fixed_step_physics'].body.append(ast.parse('return {}').body[0])
        with patch.object(adapter,'functions',side_effect=[adapter.functions(path),altered]):
            with self.assertRaisesRegex(ValueError,'Scientific dependency projection'):
                adapter.fixed_step_projection([],before)


class IndependentMCFixtureScope(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory();self.addCleanup(temporary.cleanup)
        self.folder=Path(temporary.name);self.old=self.folder/'old';self.target=self.folder/'target'
        for root in (self.old,self.target):
            (root/'models/tests').mkdir(parents=True)
            (root/'models/main.gaml').write_text('model main\nimport "core.gaml"\n')
            (root/'models/core.gaml').write_text('model core\n')
            (root/adapter.INDEPENDENT_MC_FIXTURE).write_text('model fixture\n')
        (self.target/adapter.INDEPENDENT_MC_FIXTURE).write_text('model changed_fixture\n')

    def project(self,relative=None,roots=None):
        rows=[]
        with patch.object(adapter,'ROOT',self.target):
            adapter.native_model_projection(rows,self.old,relative or adapter.INDEPENDENT_MC_FIXTURE,
                {'models/main.gaml'} if roots is None else roots)
        return rows

    def test_unexecuted_fixture_is_separate_hashed_scope(self):
        rows=self.project();self.assertEqual(len(rows),1)
        self.assertIs(rows[0]['fixture_evidence_transfer'],False)
        self.assertNotEqual(rows[0]['execution']['sha256'],rows[0]['target']['sha256'])
        self.assertEqual(rows[0]['target_import_closure'],['models/core.gaml','models/main.gaml'])

    def test_target_transitive_import_rejects_exclusion(self):
        (self.target/'models/core.gaml').write_text('model core\nimport "tests/RanrPredictionBenchmark.gaml"\n')
        with self.assertRaisesRegex(ValueError,'reachable'):
            self.project()

    def test_historical_transitive_import_rejects_exclusion(self):
        (self.old/'models/core.gaml').write_text('model core\nimport "tests/RanrPredictionBenchmark.gaml"\n')
        with self.assertRaisesRegex(ValueError,'reachable'):
            self.project()

    def test_executed_fixture_cannot_be_excluded(self):
        with self.assertRaisesRegex(ValueError,'reachable'):
            self.project(roots={adapter.INDEPENDENT_MC_FIXTURE})

    def test_missing_executed_roots_rejected(self):
        with self.assertRaisesRegex(ValueError,'Missing executed'):
            self.project(roots=set())

    def test_production_difference_still_rejected(self):
        (self.target/'models/core.gaml').write_text('model changed_core\n')
        with self.assertRaisesRegex(ValueError,'Scientific dependency projection changed'):
            self.project(relative='models/core.gaml')

    def test_other_unexecuted_fixture_difference_still_rejected(self):
        for root in (self.old,self.target):
            (root/'models/tests/OtherFixture.gaml').write_text(str(root))
        with self.assertRaisesRegex(ValueError,'Scientific dependency projection changed'):
            self.project(relative='models/tests/OtherFixture.gaml')

    def test_escaping_import_rejected(self):
        (self.target/'models/main.gaml').write_text('model main\nimport "../../outside.gaml"\n')
        with self.assertRaisesRegex(ValueError,'escapes checkout'):
            self.project()

    def test_unknown_import_syntax_rejected(self):
        (self.target/'models/main.gaml').write_text('model main\nimport dynamic_name\n')
        with self.assertRaisesRegex(ValueError,'Unsupported native model import'):
            self.project()

    def test_missing_model_import_rejected(self):
        (self.target/'models/main.gaml').write_text('model main\nimport "missing.gaml"\n')
        with self.assertRaisesRegex(ValueError,'Missing native model import'):
            self.project()
