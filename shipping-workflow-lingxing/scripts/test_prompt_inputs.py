import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import openpyxl
from run import require_prompt_inputs, run, order_country, create_delivery_folder, calculate_freight

class PromptInputTests(unittest.TestCase):
 def test_delivery_folder_is_named_and_does_not_overwrite(self):
  with TemporaryDirectory() as tmp:
   data=[[{'货件名称':'测试货件'}]]
   a=create_delivery_folder(tmp,data);(a/'keep.txt').write_text('keep')
   b=create_delivery_folder(tmp,data)
   self.assertEqual(a.name,'测试货件');self.assertEqual(b.name,'测试货件 (2)')
   self.assertEqual((a/'keep.txt').read_text(),'keep')
 def test_batch_folder_and_invalid_characters(self):
  with TemporaryDirectory() as tmp:
   folder=create_delivery_folder(tmp,[[{'货件名称':'票一/名称'}],[{'货件名称':'票二'}]])
   self.assertEqual(folder.name,'票一_名称+票二')
   self.assertEqual(folder.parent,Path(tmp))
 def complete(self):
  return {'forwarder':'华洋达','match_country':{'DEMO1':'甲国','DEMO2':'乙国'},'amazon_reference_ids':{'DEMO1':'REF1','DEMO2':'REF2'},'route':'DEMO-ROUTE','freight_unit_price':2.5}
 def test_freight_is_unit_price_times_total_gross_weight(self):
  from decimal import Decimal
  self.assertEqual(calculate_freight('2.35','910'),Decimal('2138.50'))
  self.assertEqual(calculate_freight('0','910'),Decimal('0'))
  for invalid in (-1,True,'NaN','Infinity','not a number'):
   c=self.complete();c['freight_unit_price']=invalid
   with self.assertRaises(ValueError):require_prompt_inputs(c,['DEMO1','DEMO2'])
 def test_order_country_is_shared_and_conflicting_merges_rejected(self):
  c=self.complete()
  self.assertEqual(order_country(c,['DEMO1']),'甲国')
  c['defaults']={'贸易国':'旧国家','抵运国':'旧国家'}
  self.assertEqual(order_country(c,['DEMO1']),'甲国')
  with self.assertRaisesRegex(ValueError,'不同国家'):order_country(c,['DEMO1','DEMO2'])
  c['match_country']['DEMO2']='甲国'
  self.assertEqual(order_country(c,['DEMO1','DEMO2']),'甲国')
 def test_all_missing_fields_are_listed(self):
  with self.assertRaises(ValueError) as ctx:require_prompt_inputs({},['DEMO1','DEMO2'])
  for label in ['指定货代','每票国家','Amazon Reference ID','指定路线','运费单价','DEMO1','DEMO2']:
   self.assertIn(label,str(ctx.exception))
 def test_each_field_is_mandatory_even_with_other_values(self):
  for field in ('forwarder','match_country','amazon_reference_ids','route','freight_unit_price'):
   for empty in (None,'','   '):
    c=self.complete()
    if field in ('match_country','amazon_reference_ids'):c[field]['DEMO2']=empty
    else:c[field]=empty
    with self.assertRaises(ValueError):require_prompt_inputs(c,['DEMO1','DEMO2'])
 def test_route_per_shipment_and_shared_route(self):
  c=self.complete();require_prompt_inputs(c,['DEMO1','DEMO2'])
  c['route']='';c['routes']={'DEMO1':'ROUTE1','DEMO2':'ROUTE2'}
  require_prompt_inputs(c,['DEMO1','DEMO2'])
  c['routes']['DEMO2']=' '
  with self.assertRaises(ValueError):require_prompt_inputs(c,['DEMO1','DEMO2'])
 def test_missing_inputs_stop_before_creating_outputs(self):
  with TemporaryDirectory() as tmp:
   path=Path(tmp)/'input.xlsx';out=Path(tmp)/'output'
   w=openpyxl.Workbook();s=w.active
   s.append(['货件编号','DEMO1']);s.append(['货件名称','测试'])
   s.append(['SKU','FNSKU']);s.append(['SKU1','FNSKU1']);w.save(path)
   with self.assertRaisesRegex(ValueError,'请补充'):run({'source':'files','shipments':[str(path)]},out)
   self.assertFalse(out.exists())

if __name__=='__main__':unittest.main()
