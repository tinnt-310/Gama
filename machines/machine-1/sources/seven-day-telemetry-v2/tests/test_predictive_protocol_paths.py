"""Artifact path/identity guards; synthetic fixtures are not scientific PASS."""
from contextlib import ExitStack
from dataclasses import asdict
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ranr.gama import acceptance, predictive
from ranr.gama.evidence import reference
from ranr.gama.headless import RunConfig


class PredictiveProtocolPaths(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.artifacts = self.root / 'authoritative'
        self.artifacts.mkdir()
        self.protocol = self.artifacts / 'R01_R03_PREREGISTRATION.json'
        self.design = self.artifacts / 'R01_EXECUTION_DESIGN.json'
        self.save_protocol()
        self.calibration = self.root / 'calibration.json'
        self.calibration.write_text('{}')
        self.config = RunConfig(development=True, calibration=str(self.calibration), samples=8192)
        self.addCleanup(patch.stopall)
        patch('ranr.gama.headless.run', side_effect=AssertionError('Native launch denied in guard tests')).start()
        patch('ranr.gama.validation.run_model', side_effect=AssertionError('Native fixture denied in guard tests')).start()

    def save_protocol(self, **changes):
        value = dict(kind='preregistered_physical_predictive_validation', validation_seeds=list(range(920001, 920007)),
                     cases=['normal', 'high', 'burst'], methods=['RANR-AW', 'No-Prediction'])
        value.update(changes)
        self.protocol.write_text(json.dumps(value))
        self.design.write_text(json.dumps(dict(kind='locked_execution_design', protocol=reference(self.protocol))))

    def test_explicit_authoritative_paths_for_nested_checkout(self):
        with patch.object(predictive, 'BASE', self.root / 'wrong_nested_parent'):
            actual_protocol, actual_design, content = predictive.protocol_inputs(self.protocol, self.design)
        self.assertEqual(reference(actual_protocol), reference(self.protocol))
        self.assertEqual(reference(actual_design), reference(self.design))
        self.assertEqual(len(content['validation_seeds']), 6)

    def test_historical_defaults_remain_unchanged(self):
        with patch.object(predictive, 'BASE', self.artifacts):
            a, b, _ = predictive.protocol_inputs()
        self.assertEqual(a, self.protocol)
        self.assertEqual(b, self.design)

    def test_changed_split_cannot_be_selected_by_an_override(self):
        self.save_protocol(validation_seeds=[800001])
        with self.assertRaisesRegex(ValueError, 'split/methods/scenarios'):
            predictive.protocol_inputs(self.protocol, self.design)

    def test_modified_protocol_bytes_break_design_reference(self):
        data = json.loads(self.protocol.read_text())
        data['unreviewed_threshold_change'] = True
        self.protocol.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'exact preregistration'):
            predictive.protocol_inputs(self.protocol, self.design)

    def test_same_bytes_at_foreign_protocol_path_are_not_same_registration(self):
        other = self.artifacts / 'foreign.json'
        other.write_bytes(self.protocol.read_bytes())
        with self.assertRaisesRegex(ValueError, 'exact preregistration'):
            predictive.protocol_inputs(other, self.design)

    def test_missing_design_never_falls_back_silently(self):
        with self.assertRaises(FileNotFoundError):
            predictive.protocol_inputs(self.protocol, self.root / 'missing.json')

    def execute_without_native(self):
        folder = self.root / 'predictive'
        with patch.object(predictive, 'BASE', self.root / 'wrong_nested_parent'), \
             patch.object(predictive, 'provenance', return_value={'engineering_fixture': True}), \
             patch('ranr.gama.concurrency.ordered_batches', return_value=[]), \
             patch.object(predictive, 'summarize', return_value={'passed': True}), \
             patch.object(predictive, 'run', side_effect=AssertionError('Native runner must not run in guard tests')):
            predictive.execute(self.config, folder, lambda *a, **kw: None, lambda: None,
                               protocol_path=self.protocol, execution_design_path=self.design)
        return json.loads((folder / 'registration.json').read_text())

    def test_execute_registers_explicit_paths_without_import_certificate(self):
        record = self.execute_without_native()
        self.assertIsNone(record['calibration_import'])
        self.assertEqual(record['protocol'], reference(self.protocol))
        self.assertEqual(record['execution_design'], reference(self.design))
        self.assertEqual(len(record['configs']), 36)
        self.assertTrue(all(c['samples'] == 8192 for c in record['configs']))

    def test_execute_retains_nonempty_import_certificate_identity(self):
        certificate = self.root / 'certificate.json'
        certificate.write_text('{"engineering_fixture": true}')
        self.config = RunConfig(**dict(asdict(self.config), calibration_import_certificate=str(certificate)))
        record = self.execute_without_native()
        self.assertEqual(record['calibration_import'], reference(certificate))

    def acceptance_fixture(self):
        root = self.root / 'source_parent'
        native_output = root / 'native'
        native_output.mkdir(parents=True)
        for relative in ['native/validation.json', 'energy_regression.json', 'compatibility_acceptance.json',
                         'certificate.json', 'benchmark/accuracy_gate.json', 'predictive/acceptance.json',
                         'gui_scope.json', 'physical_compatibility.json']:
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}')
        registration = root / 'predictive/registration.json'
        registration.write_text(json.dumps(dict(configs=[dict(case=c, seed=s, method=m)
            for c in ['normal', 'high', 'burst'] for s in range(920001, 920007)
            for m in ['RANR-AW', 'No-Prediction']])))
        predictive_result = dict(protocol=reference(self.protocol), execution_design=reference(self.design),
            normal_status='PASS', ood_status={'high': 'PASS', 'burst': 'PASS'}, registration=reference(registration))
        native = {name: True for name in ('compile_checked', 'unified_fleet_checked', 'distributed_information_checked',
            'objective_checked', 'energy_safety_checked', 'soc_activity_demand_checked', 'paired_exogenous_traits_checked')}
        return root, native_output, predictive_result, native

    def model_acceptance_with(self, mutate=None):
        root, output, result, native = self.acceptance_fixture()
        if mutate:
            mutate(result)
        with ExitStack() as stack:
            for target, name, value in [
                (acceptance, 'ROOT', root), (acceptance, 'OUTPUT', output),
                (acceptance, 'BASE', self.root / 'wrong_nested_parent'),
                (predictive, 'BASE', self.root / 'wrong_nested_parent')]:
                stack.enter_context(patch.object(target, name, value))
            stack.enter_context(patch.object(acceptance, 'verify_native', return_value=native))
            stack.enter_context(patch('ranr.gama.fixed_step.verify_fixed_step_physics', return_value={'engineering_fixture': True}))
            stack.enter_context(patch.object(acceptance, 'read_evidence', return_value=result))
            stack.enter_context(patch.object(acceptance, 'verify_calibration_import'))
            stack.enter_context(patch.object(acceptance, 'verify_accuracy'))
            stack.enter_context(patch.object(acceptance, 'gui_scope'))
            stack.enter_context(patch.object(acceptance, 'provenance', return_value={'engineering_fixture': True}))
            return acceptance.model_acceptance(self.config, physical_compatibility=root / 'physical_compatibility.json',
                protocol_path=self.protocol, execution_design_path=self.design)

    def test_model_acceptance_binds_exact_explicit_protocol_refs(self):
        result = self.model_acceptance_with()
        self.assertEqual(result['protocol'], reference(self.protocol))
        self.assertEqual(result['execution_design'], reference(self.design))
        self.assertIn(reference(self.protocol), result['dependencies'])
        self.assertIn(reference(self.design), result['dependencies'])

    def test_model_acceptance_rejects_foreign_recorded_protocol(self):
        with self.assertRaisesRegex(ValueError, 'Scientific protocol changed'):
            self.model_acceptance_with(lambda r: r['protocol'].update(sha256='foreign'))

    def test_model_acceptance_still_rejects_ood_failure(self):
        with self.assertRaisesRegex(ValueError, 'normal/OOD'):
            self.model_acceptance_with(lambda r: r['ood_status'].update(burst='FAIL'))


if __name__ == '__main__':
    unittest.main()
