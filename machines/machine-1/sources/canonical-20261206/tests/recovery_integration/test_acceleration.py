import copy
import json
import unittest
from unittest.mock import patch
from ranr.paths import ROOT
from ranr.gama.headless import provenance
from ranr.gama import acceleration_transition as a


class AccelerationGuards(unittest.TestCase):
    def setUp(self):
        self.parent=json.loads((a.PARENT.parent/'certificate.json').read_text())['source']
        self.current=provenance()

    def test_exact_scope_accepted(self):
        self.assertEqual(len(a.source_scope(self.parent,self.current)),6)

    def test_rng_change_rejected(self):
        self.current['gaml']['models/Mobility.gaml']='0'*64
        with self.assertRaises(ValueError):a.source_scope(self.parent,self.current)

    def test_prediction_change_rejected(self):
        self.current['gaml']['models/ranr/Prediction.gaml']='0'*64
        with self.assertRaises(ValueError):a.source_scope(self.parent,self.current)

    def test_objective_change_rejected(self):
        self.current['configuration_fixtures']['configs/gama/objective.json']='0'*64
        with self.assertRaises(ValueError):a.source_scope(self.parent,self.current)

    def test_optimizer_change_rejected(self):
        self.current['orchestrator']['src/ranr/gama/training.py']='0'*64
        with self.assertRaises(ValueError):a.source_scope(self.parent,self.current)

    def test_runtime_change_rejected(self):
        self.current['gama_config']='0'*64
        with self.assertRaises(ValueError):a.source_scope(self.parent,self.current)

    def test_gis_change_rejected(self):
        self.current['gis'][next(iter(self.current['gis']))]='0'*64
        with self.assertRaises(ValueError):a.source_scope(self.parent,self.current)

    def test_wrong_math_rejected(self):
        original=a.digest
        with patch.object(a,'digest',side_effect=lambda p:'0'*64 if p==ROOT/'models/ranr/Math.gaml' else original(p)):
            with self.assertRaises(ValueError):a.source_scope(self.parent,self.current)

    def test_nonpassed_certificate_rejected(self):
        with self.assertRaises(ValueError):a.verify_certificate(dict(kind=a.KIND,passed=False,source=self.current,scope=a.SCOPE))

    def test_wrong_source_rejected(self):
        with self.assertRaises(ValueError):a.verify_certificate(dict(kind=a.KIND,passed=True,source=self.parent,scope=a.SCOPE))

    def test_gate_transfer_forbidden(self):
        scope=copy.deepcopy(a.SCOPE);scope['downstream_gate_transfer']=True
        with self.assertRaises(ValueError):a.verify_certificate(dict(kind=a.KIND,passed=True,source=self.current,scope=scope))

    def test_missing_native_evidence_rejected(self):
        with self.assertRaises((ValueError,KeyError)):a.verify_certificate(dict(kind=a.KIND,passed=True,source=self.current,scope=a.SCOPE,dependencies=[]))


if __name__=='__main__':unittest.main()
