"""Acceptance rejection controls; synthetic fixtures are not scientific evidence."""
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace
import json
import tempfile
import unittest
from unittest.mock import patch

from ranr.gama import acceptance
from ranr.gama.fixed_step import (CROSS_TIMESTEP_EQUIVALENCE, ENERGY_MODES,
                                  physical_fixture_requirements, verify_fixed_step_physics)
from ranr.gama.headless import RunConfig
from ranr.gama.evidence import reference
from ranr.paths import digest
from ranr.gama.fixed_step import temporal_profile, verify_temporal_binding
from ranr.gama.contracts import validate_configuration


class FixedStepAcceptance(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.native = {'dependencies': []}
        self.energy = {'passed': True, 'registered_timesteps': [60], 'dependencies': []}
        self.config = SimpleNamespace(step_seconds=60)
        for name, marker in sorted(physical_fixture_requirements()):
            for split in ((False, True) if name == 'RanrDrivingTimeTests.gaml' else (False,)):
                self.fixture(name, marker, split_road=('BOOL', split))
        for mode in sorted(ENERGY_MODES):
            ref = self.fixture('RanrAttemptEnergyTests.gaml', 'RANR_ATTEMPT_ENERGY_PASS', fixture_mode=('STRING', mode))
            row = json.loads(Path(ref['path']).read_text())
            row['raw_energy_ledgers'] = [self.save(name, []) for name in (
                'charging_intents.json', 'request_attempts.json', 'outcomes.json', 'intent_outcomes.json')]
            Path(ref['path']).write_text(json.dumps(row))
            ref.update(reference(Path(ref['path'])))
            self.energy['dependencies'].append(ref)

    def save(self, name, data):
        path = self.root / (str(len(list(self.root.iterdir()))) + '_' + name)
        # Raw ledger names are part of the contract.
        if name in ('charging_intents.json', 'request_attempts.json', 'outcomes.json', 'intent_outcomes.json'):
            path = self.root / str(len(list(self.root.iterdir()))) / name
            path.parent.mkdir()
        path.write_text(json.dumps(data))
        return reference(path)

    def fixture(self, name, marker, **parameters):
        ref = self.save(name + '.json', dict(model='models/tests/' + name,
            marker=marker, console=marker, parameters={'step': ['FLOAT', 60], **parameters}))
        self.native['dependencies'].append(ref)
        return ref

    def verify(self):
        return verify_fixed_step_physics(self.config, self.native, self.energy)

    def test_one_selected_step_suffices_and_rechecks_five_energy_ledgers(self):
        with patch('ranr.gama.fixed_step.validate_charging_ledger') as ledger:
            result = self.verify()
        self.assertEqual(ledger.call_count, 5)
        self.assertEqual(result['cross_timestep_equivalence'], CROSS_TIMESTEP_EQUIVALENCE)

    def test_other_step_evidence_cannot_cover_selected_step(self):
        self.config.step_seconds = 5
        with self.assertRaisesRegex(ValueError, 'selected timestep'):
            self.verify()

    def test_missing_physical_fixture_rejected(self):
        self.native['dependencies'].pop(0)
        with self.assertRaisesRegex(ValueError, 'fixtures missing'):
            self.verify()

    def test_missing_energy_mode_rejected(self):
        self.native['dependencies'].pop()
        with patch('ranr.gama.fixed_step.validate_charging_ledger'):
            with self.assertRaisesRegex(ValueError, 'energy modes missing'):
                self.verify()

    def test_raw_hash_corruption_rejected(self):
        row = json.loads(Path(self.energy['dependencies'][0]['path']).read_text())
        Path(row['raw_energy_ledgers'][0]['path']).write_text('[{}]')
        with self.assertRaisesRegex(ValueError, 'Evidence changed'):
            self.verify()

    def test_energy_native_evidence_not_interchangeable(self):
        self.energy['dependencies'].pop()
        with patch('ranr.gama.fixed_step.validate_charging_ledger'):
            with self.assertRaisesRegex(ValueError, 'absent from native energy'):
                self.verify()


class MonteCarloSeparation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'benchmark').mkdir()
        calibration = self.root / 'calibration.json'
        calibration.write_text('{}')
        self.config = RunConfig(development=True, calibration=str(calibration), samples=8192)
        self.proof = dict(locked_config=asdict(self.config), calibration_sha256=digest(calibration),
                          thresholds={'mean': 1., 'p95': 5., 'externality': 5.})
        self.save('reference_stability.json', {'passed': True, 'methods': {'AW': {'pass_fraction': .95}}})
        self.save('accuracy.json', [{'samples': 8192, 'methods': {'AW': {'pass_fraction': .95}}}])
        self.save('physical_steps.json', {'60': {'passed': False, 'historical': True}})

    def save(self, name, data):
        (self.root / 'benchmark' / name).write_text(json.dumps(data))

    def verify(self):
        review = dict(source={}, scope='native_MC_cache_only_not_gate_transfer', dependencies=[])
        with patch.object(acceptance, 'ROOT', self.root), patch.object(acceptance, 'provenance', return_value={}), \
             patch.object(acceptance, 'read_evidence', side_effect=[self.proof, review]):
            return acceptance.verify_accuracy(self.config)

    def test_historical_cross_step_fail_does_not_mask_mc_pass(self):
        before = (self.root / 'benchmark/physical_steps.json').read_bytes()
        self.assertEqual(self.verify(), self.proof)
        self.assertEqual((self.root / 'benchmark/physical_steps.json').read_bytes(), before)

    def test_mean_p95_externality_thresholds_cannot_change(self):
        self.proof['thresholds']['externality'] = 6.
        with self.assertRaisesRegex(ValueError, 'MC thresholds changed'):
            self.verify()

    def test_mc_candidate_failure_still_rejected(self):
        self.save('accuracy.json', [{'samples': 8192, 'methods': {'AW': {'pass_fraction': .94}}}])
        with self.assertRaisesRegex(ValueError, 'MC candidate'):
            self.verify()

    def test_calibration_identity_still_required(self):
        Path(self.config.calibration).write_text('{"changed":true}')
        with self.assertRaisesRegex(ValueError, 'calibration changed'):
            self.verify()

    def test_unstable_mc_reference_still_rejected(self):
        self.save('reference_stability.json', {'passed': True, 'methods': {'AW': {'pass_fraction': .94}}})
        with self.assertRaisesRegex(ValueError, 'MC reference unstable'):
            self.verify()


class TemporalIdentity(unittest.TestCase):
    def test_legacy_default_remains_false(self):
        self.assertFalse(RunConfig(development=True).prediction_physical_clock)

    def test_prediction_flag_requires_boolean(self):
        with self.assertRaisesRegex(ValueError, 'prediction physical clock'):
            RunConfig(development=True, prediction_physical_clock=1)

    def test_official_changed_clocks_require_scientific_freeze(self):
        for changes in ({'coupled_physics': True}, {'prediction_physical_clock': True}, {'step_seconds': 5}):
            with self.subTest(changes=changes), patch('ranr.gama.fixed_step.verify_canonical_temporal_profile',
                    side_effect=ValueError('verified canonical design freeze required')) as guard:
                with self.assertRaisesRegex(ValueError, 'canonical design freeze'):
                    RunConfig(calibration='/unread/unit/fixture.json', **changes)
                guard.assert_called_once()

    def test_candidate_temporal_identity_has_all_clocks(self):
        profile=temporal_profile(RunConfig(development=True,coupled_physics=True,prediction_physical_clock=True))
        self.assertEqual(profile,dict(step_seconds=60,coupled_physics=True,physical_substep_seconds=1.,
            prediction_physical_clock=True,decision_clock='world_tick',p2p_clock='world_tick_epoch',event_clock='physical_boundary'))

    def test_native_p01_mismatch_rejected_before_other_fields(self):
        for wanted, actual in ((True,False),(True,None),(False,True),(False,1)):
            with self.subTest(wanted=wanted,actual=actual), self.assertRaisesRegex(ValueError,'Prediction physical clock'):
                validate_configuration({'prediction_physical_clock':actual},{'prediction_physical_clock':wanted})

    def test_native_coupled_clock_cannot_silently_differ(self):
        with self.assertRaisesRegex(ValueError,'Physical clock identity'):
            validate_configuration({'coupled_physics':True},{'coupled_physics':False})

    def test_binding_requires_actual_profile_all_four_methods(self):
        profile=temporal_profile(RunConfig(development=True,coupled_physics=True,prediction_physical_clock=True))
        with self.assertRaisesRegex(ValueError,'all four methods'):
            verify_temporal_binding(dict(kind='native_temporal_configuration_binding',temporal_profile=profile,rows=[]),profile)
