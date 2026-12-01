import copy,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from ranr.gama import exploratory_prior_import as m
class ScopeTests(unittest.TestCase):
 def config(self,**kw):
  x=dict(development=True,calibrating=False,coupled_physics=True,step_seconds=60,physical_substep_seconds=1,prediction_physical_clock=True,station_events='');x.update(kw);return SimpleNamespace(**x)
 def test_only_registered_development_profile(self):self.assertEqual(m.verify_config(self.config(),{'fixture':1}),{'fixture':1})
 def test_official_collection_outage_and_clock_profiles_rejected(self):
  for change in [dict(development=False),dict(calibrating=True),dict(coupled_physics=False),dict(step_seconds=30),dict(physical_substep_seconds=.5),dict(prediction_physical_clock=False),dict(station_events='outages.json')]:
   with self.subTest(change=change),self.assertRaises(ValueError):m.verify_config(self.config(**change),{})
 def test_cannot_turn_data_import_into_acceptance(self):
  for k in m.FLAGS:
   proof=dict(kind=m.KIND,passed=True,scope=m.SCOPE,source={},**{f:False for f in m.FLAGS});proof[k]=True
   with patch('ranr.gama.headless.provenance',return_value={}),self.subTest(k=k),self.assertRaisesRegex(ValueError,'acceptance'):m.verify_record(proof)
 def test_changed_source_rejected_before_data_access(self):
  p=dict(kind=m.KIND,passed=True,scope=m.SCOPE,source={'other':1},**{k:False for k in m.FLAGS})
  with patch('ranr.gama.headless.provenance',return_value={}),self.assertRaisesRegex(ValueError,'source'):m.verify_record(p)
 def test_modified_artifact_rejected(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'data';p.write_text('before');r=m.reference(p);p.write_text('after')
   with self.assertRaises(ValueError):m.checked(r)
 def test_scope_relaxation_rejected(self):
  s=copy.deepcopy(m.SCOPE);s['physical_equivalence']=True
  with self.assertRaisesRegex(ValueError,'scope'):m.verify_record(dict(kind=m.KIND,passed=True,scope=s))
if __name__=='__main__':unittest.main()
