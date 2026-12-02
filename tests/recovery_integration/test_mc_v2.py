"""Synthetic engineering guards for the approved amendment; no native gate."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from ranr.gama import mc_transition as mc
from ranr.gama.headless import provenance
import controller

BASE=Path(__file__).resolve().parents[4]
ROOT=Path(__file__).resolve().parents[2].parent
PARENT=BASE/'autonomous_integration_20261027/source'


class MCAmendmentGuards(unittest.TestCase):
    def setUp(self):
        self.authority=json.loads((ROOT/'authorization.json').read_text())
        self.parent=json.loads((PARENT.parent/'certificate.json').read_text())['source']
        self.current=provenance()

    def reject_authority(self,key,value):
        authority={**self.authority,key:value}
        with self.assertRaises(ValueError):mc.validate_authority(authority)

    def test_approved_exact_bounds(self):mc.validate_authority(self.authority)
    def test_unapproved_rejected(self):self.reject_authority('approved',False)
    def test_reference_extension_again_rejected(self):self.reject_authority('reference_max_samples',65536)
    def test_candidate_extension_again_rejected(self):self.reject_authority('candidate_max_samples',16384)
    def test_seed_change_rejected(self):self.reject_authority('seed',900002)
    def test_threshold_change_rejected(self):self.reject_authority('thresholds_unchanged',False)
    def test_data_change_rejected(self):self.reject_authority('data_calibration_unchanged',False)
    def test_heldout_rejected(self):self.reject_authority('held_out_720',True)
    def test_automatic_extension_rejected(self):self.reject_authority('no_automatic_further_extension',False)

    def test_exact_typed_delta_accepted(self):
        self.assertEqual(len(mc.source_scope(self.parent,self.current,PARENT)),5)

    def test_physics_delta_rejected(self):
        current=copy.deepcopy(self.current);current['gaml']['models/ranr/Math.gaml']='drift'
        with self.assertRaises(ValueError):mc.source_scope(self.parent,current,PARENT)

    def test_runtime_delta_rejected(self):
        current=copy.deepcopy(self.current);current['gama_config']='drift'
        with self.assertRaises(ValueError):mc.source_scope(self.parent,current,PARENT)

    def test_optimizer_delta_rejected(self):
        current=copy.deepcopy(self.current);current['orchestrator']['src/ranr/gama/training.py']='drift'
        with self.assertRaises(ValueError):mc.source_scope(self.parent,current,PARENT)

    def test_predictive_scorer_delta_rejected(self):
        current=copy.deepcopy(self.current);current['orchestrator']['src/ranr/gama/predictive_validation.py']='drift'
        with self.assertRaises(ValueError):mc.source_scope(self.parent,current,PARENT)

    def test_tolerance_edit_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);path=root/'src/ranr/gama/benchmarking.py';path.parent.mkdir(parents=True)
            path.write_text((mc.ROOT/'src/ranr/gama/benchmarking.py').read_text().replace('"mean": 1.0','"mean": 2.0',1))
            with patch.object(mc,'ROOT',root),self.assertRaises(ValueError):
                mc.source_scope(self.parent,self.current,PARENT)

    def test_failed_proof_not_accepted(self):
        with self.assertRaises(ValueError):mc.verify_certificate(dict(kind=mc.KIND,passed=False))

    def test_other_predecessor_failure_rejected(self):
        with self.assertRaises(ValueError):
            controller.check_scientific_stop(dict(parent=dict(status='failed',reason='model validation FAIL')))

    def test_diagnosed_MC_failure_is_explicitly_resolved_only(self):
        controller.check_scientific_stop(dict(parent=dict(status='failed',
            reason='accuracy failed; see '+str(controller.PARENT/'accuracy.log'))))

    def test_no_reference_transfer_without_completed_producer(self):
        snapshot=dict(services={},live_owned_processes=[],competing=[],parent=dict(status='failed',
            reason='accuracy failed; see '+str(controller.PARENT/'accuracy.log')))
        original=controller.load
        def read(path):
            if str(path).endswith('native_producer/state.json'):return dict(status='running')
            return original(path)
        with patch.object(controller,'load',side_effect=read),self.assertRaises(ValueError):
            controller.verify_original_boundary(snapshot)
