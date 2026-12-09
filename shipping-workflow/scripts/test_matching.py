"""Run: python -m unittest discover -s scripts -p 'test_*.py'."""
import tempfile
import unittest
from pathlib import Path
import openpyxl
from run import match_products, read_shipment

class MatchingTests(unittest.TestCase):
 def test_raw_case_sensitive_key(self):
  products=[{'FNSKU': 'AbC123', 'MSKU':'same'}, {'FNSKU':'abc123','MSKU':'same'}, {'FNSKU':' AbC123','MSKU':'same'}, {'FNSKU':'AbC123 ','MSKU':'same'}]
  self.assertEqual(match_products(products,'AbC123'),[products[0]])
  self.assertEqual(match_products(products,'ABC123'),[])
  self.assertEqual(match_products(products,' AbC123'),[products[2]])
 def test_no_empty_join_or_msku_fallback(self):
  products=[{'FNSKU':None,'MSKU':'AbC123'},{'FNSKU':''},{'FNSKU':' '}]
  for key in (None,'',' ',123,'AbC123'):
   self.assertEqual(match_products(products,key),[])
 def test_duplicate_country_filter(self):
  products=[{'FNSKU':'AbC123','国家':'甲国'},{'FNSKU':'AbC123','国家':'乙国'}]
  self.assertEqual(len(match_products(products,'AbC123')),2)
  self.assertEqual(match_products(products,'AbC123','乙国'),[products[1]])
 def test_missing_column_rejected_and_values_preserved(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'shipment.xlsx'
   w=openpyxl.Workbook();s=w.active
   s.append(['货件编号','DEMO']);s.append(['货件名称','测试']);s.append(['SKU','FNSKU']);s.append(['sku',' AbC123 ']);w.save(path)
   self.assertEqual(read_shipment(path)[0]['FNSKU'],' AbC123 ')
   s.cell(3,2).value='其他字段';w.save(path)
   with self.assertRaisesRegex(ValueError,'缺少 FNSKU'):read_shipment(path)

if __name__=='__main__':unittest.main()
