"""Reporting boundary tests using synthetic files; never scientific acceptance."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('reporter',Path(__file__).resolve().parents[1]/'scripts/ranr-overnight-report.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class BestExportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.out=self.root/'reports';self.out.mkdir()
        self.native=self.root/'execution/optimizer/RANR-AW/41001/validation/4/burst';self.native.mkdir(parents=True)
        self.vector=[0.,0.,0.,0.,.14];self.parameters=[0.]*20
        def write(name,value):
            p=self.native/name;p.write_text(json.dumps(value));return hashlib.sha256(p.read_bytes()).hexdigest()
        metrics=write('metrics.json',dict(fitness_vector=self.vector));proof=write('fitness_validation.json',dict(passed=True,before_fitness=True))
        write('manifest.json',dict(status='complete',parameters=dict(parameters=self.parameters),
            artifact_hashes={'metrics.json':metrics,'fitness_validation.json':proof}))
        self.slots=[dict(method='RANR-AW',seed=41001,best_vector=self.vector,best_parameters=self.parameters,
            history=[dict(generation=1,evaluations=4,validation_fitness_vector=self.vector,validation_parameters=self.parameters)])]
    def tearDown(self):self.temp.cleanup()
    def publish(self):
        with patch.object(module,'ROOT',self.root),patch.object(module,'OUT',self.out):module.publish_best(dict(optimizer_commit='test'),self.slots)
    def test_valid_export_is_serialized_and_provenance_bound(self):
        self.publish();p=self.out/'BEST_VALIDATED_CANDIDATE.json';value=json.loads(p.read_text())
        self.assertEqual(value['fitness_vector'],self.vector);self.assertFalse(value['official_training']);self.assertFalse(value['MODEL'])
        self.assertEqual(len(value['native_evidence']),3)
        self.publish();self.assertEqual(len(list(self.out.glob('best_validated_*.json'))),1)
    def test_changed_native_metrics_never_publish(self):
        (self.native/'metrics.json').write_text(json.dumps(dict(fitness_vector=[0,0,0,0,.1])))
        self.publish();self.assertFalse((self.out/'BEST_VALIDATED_CANDIDATE.json').exists())
    def test_fitness_pass_after_scoring_is_not_valid_receipt(self):
        (self.native/'fitness_validation.json').write_text(json.dumps(dict(passed=True,before_fitness=False)))
        self.publish();self.assertFalse((self.out/'BEST_VALIDATED_CANDIDATE.json').exists())
    def test_transient_missing_checkpoint_does_not_erase_known_best(self):
        self.publish();p=self.out/'BEST_VALIDATED_CANDIDATE.json';before=p.read_bytes();self.slots[0]['best_vector']=None
        self.publish();self.assertEqual(p.read_bytes(),before)


if __name__=='__main__':unittest.main()
