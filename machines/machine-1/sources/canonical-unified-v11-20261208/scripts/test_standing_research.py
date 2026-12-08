import importlib.util, math, unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('standing',Path(__file__).with_name('standing_research.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class SemanticComparison(unittest.TestCase):
 def test_object_order(self):self.assertTrue(m.equivalent({'a':1,'b':[2.]},{'b':[2],'a':1}))
 def test_discrete_array_order(self):self.assertFalse(m.equivalent([1,2],[2,1]))
 def test_reject_nonfinite(self):self.assertFalse(m.equivalent(float('nan'),float('nan')))
 def test_reject_boolean_numeric(self):self.assertFalse(m.equivalent(True,1))
 def test_tolerance_and_fail(self):
  self.assertTrue(m.equivalent([1.],[1.+1e-8]));self.assertFalse(m.equivalent([1.],[1.+1e-5]))
 def test_missing_field(self):self.assertFalse(m.equivalent({'H':1},{}))
if __name__=='__main__':unittest.main()
