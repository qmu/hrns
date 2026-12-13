import unittest
from coding_workload import REGISTRY,specification,seed,script,normalized_grade

class ExistingWorkload(unittest.TestCase):
 def test_cleanup_projection_uses_receipt_without_rewriting_original_grade(self):
  original=dict(accepted=True,measured=True,cases=32)
  result=normalized_grade(original,{'cleanup_confirmed':True})
  self.assertEqual(original,dict(accepted=True,measured=True,cases=32))
  self.assertTrue(result['accepted']);self.assertTrue(result['cleanup_confirmed'])
  for receipt in [{},{'cleanup_confirmed':False}]:
   result=normalized_grade(original,receipt);self.assertFalse(result['accepted']);self.assertFalse(result['measured'])
  self.assertFalse(normalized_grade(dict(original,cleanup_confirmed=False),{'cleanup_confirmed':True})['accepted'])

 def test_preserved_seeds_requirements_and_distinct_specs(self):
  expected={'intervals':1,'ledger':1,'lru-repair':5,'job-waves':4};hashes=[]
  for name,minimum in expected.items():
   self.assertEqual(seed(name),REGISTRY[name][0](name))
   spec=specification(name);self.assertEqual(spec['minimum_tests'],minimum);hashes.append(spec['task_sha256'])
   self.assertEqual(spec,specification(name))
  self.assertEqual(len(set(hashes)),4)
 def test_reference_adapters_are_selected_without_model_or_task_fallback(self):
  for name in REGISTRY:
   self.assertIsInstance(script('hrns',name,'fixture'),REGISTRY[name][1])
  for call in [seed,specification]:
   with self.assertRaises(KeyError):call('missing')
