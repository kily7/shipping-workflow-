import unittest
from customs import build_plan
from run import DEFAULTS

class CustomsPlanTests(unittest.TestCase):
 def setUp(self):
  self.row={'SKU':'000123','品名':'企业商品','报关HSCODE':'007123','中文报关名':'申报商品','英文报关名':'Enameled Pot','箱子总数':10,
   '每箱件数':2,'商品总数':20,'唯一/默认报关单价':'12.50','单箱重量':8,'单品毛重':3,
   '外箱规格长':10,'外箱规格宽':20,'外箱规格高':30,'货件编号':'FBA1'}
  self.cfg={'freight_unit_price':'2.35','warehouses':{'FBA1':'YVR4'}}
 def test_corrected_weight_and_sku_rules(self):
  p=build_plan(self.cfg,DEFAULTS,'HX-FBA1',[self.row],'加拿大')
  values={(x['sheet'],x['cell']):x.get('value') for x in p['changes']}
  self.assertEqual(values['装箱单','E31'],0.06)
  self.assertEqual(p['totals']['gross'],80)
  self.assertNotIn(('装箱单','E30'),values)
  self.assertEqual(values['新版报关单','B18'],'007123')
  self.assertEqual(values['新版报关单','C18'],'申报商品')
  self.assertEqual(values['新版报关单','E18'],10)
  self.assertEqual(values['新版报关单','D16'],250)
  self.assertEqual(values['新版报关单','J12'],188)
  self.assertFalse(next(x for x in p['changes'] if x['sheet']=='新版报关单' and x['cell']=='D12')['replace_formula'])
  self.assertEqual(values['出口合同','D27'],'From NINGBO,China To Canada  by Sea')
 def test_capacity_and_missing_enterprise_identity_rejected(self):
  with self.assertRaises(ValueError):build_plan(self.cfg,DEFAULTS,'HX',[{**self.row,'报关HSCODE':str(i)} for i in range(7)],'加拿大')
  for key in ('中文报关名','英文报关名'):
   r={**self.row,key:None}
   with self.assertRaises(ValueError):build_plan(self.cfg,DEFAULTS,'HX',[r],'加拿大')
 def test_multiple_product_country_formula_uses_fixed_header(self):
  p=build_plan(self.cfg,DEFAULTS,'HX',[self.row,{**self.row,'报关HSCODE':'OTHER'}],'加拿大')
  f=[x for x in p['changes'] if x.get('formula')]
  self.assertEqual(f,[{'sheet':'新版报关单','cell':'L19','formula':'=$J$10'}])
 def test_multiple_shipment_products_follow_one_order_declaration_line(self):
  second={**self.row,'SKU':'DIFFERENT','箱子总数':20,'商品总数':40,'唯一/默认报关单价':'20.00'}
  p=build_plan(self.cfg,DEFAULTS,'HX',[self.row,second],'加拿大')
  self.assertEqual(p['source_row_count'],2);self.assertEqual(p['count'],1)
  values={(x['sheet'],x['cell']):x.get('value') for x in p['changes']}
  self.assertEqual(values['新版报关单','E18'],30)
  self.assertEqual(values['新版报关单','H18'],'USD16.25\nUSD975.00')
  self.assertNotIn(('新版报关单','A19'),values)
  self.assertEqual(p['totals']['amount'],975)
 def test_more_than_six_source_rows_can_merge_into_one_order_row(self):
  p=build_plan(self.cfg,DEFAULTS,'HX',[self.row]*8,'加拿大')
  self.assertEqual(p['count'],1)
 def test_incompatible_pack_in_one_order_line_is_rejected(self):
  with self.assertRaises(ValueError):
   build_plan(self.cfg,DEFAULTS,'HX',[self.row,{**self.row,'单箱重量':9}],'加拿大')

if __name__=='__main__':unittest.main()
