import unittest
from run import select_source

class SourceTests(unittest.TestCase):
 def test_original_local_config_remains_supported(self):
  self.assertEqual(select_source({'shipments':['user.xlsx']}),'files')
 def test_mcp_only_inputs(self):
  self.assertEqual(select_source({'shipment_ids':['FBA1']}),'lingxing')
 def test_explicit_mode_is_authoritative(self):
  for source in ('files','lingxing'):
   self.assertEqual(select_source({'source':source,'shipments':['a.xlsx'],'shipment_ids':['FBA1']}),source)
 def test_ambiguity_empty_and_invalid_modes(self):
  for cfg in ({},{'source':''},{'source':'auto'},{'source':None},
              {'shipments':['a.xlsx'],'shipment_ids':['FBA1']}):
   with self.assertRaises(ValueError):select_source(cfg)

if __name__=='__main__':unittest.main()
