import unittest
import openpyxl
from huayangda import resolve_route, warehouse_from_name, patch_cell, match_detail_format, recipient_country_code

class HuayangdaTests(unittest.TestCase):
 def setUp(self):
  self.w=openpyxl.Workbook();self.s=self.w.active
  self.s.append(['类别','指定路线','说明']);self.s.append(['','CA-DEMO','测试线路']);self.s.append(['','CA-OTHER','测试线路'])
 def test_recipient_country_code_uses_template_mapping(self):
  s=self.w.create_sheet();s.append(['编码']+['']*8+['国家'])
  s.append(['CA']+['']*8+['加拿大(Canada)']);s.append(['US']+['']*8+['美国(United States)'])
  for name in ('加拿大','Canada','ca'):self.assertEqual(recipient_country_code(name,s),'CA')
  self.assertEqual(recipient_country_code('美国',s),'US')
  with self.assertRaises(ValueError):recipient_country_code('未知国家',s)
 def test_detail_rows_follow_first_row_without_changing_values(self):
  source='<worksheet><sheetData><row r="18" ht="80" customHeight="1"><c r="A18" s="69"/><c r="B18" s="27"/></row><row r="19"><c r="A19" s="1"><v>10</v></c><c r="B19"><f>A19*2</f><v>20</v></c></row></sheetData></worksheet>'
  out=match_detail_format(source,source,2)
  import xml.etree.ElementTree as ET
  root=ET.fromstring(out);r=root.find("sheetData/row[@r='19']")
  self.assertEqual(r.attrib['ht'],'80')
  self.assertEqual(r[0].attrib['s'],'69');self.assertEqual(r[1].attrib['s'],'27')
  self.assertEqual(r[0].find('v').text,'10');self.assertEqual(r[1].find('f').text,'A19*2')
 def test_route_code_and_ambiguous_description(self):
  self.assertEqual(resolve_route(self.s,'CA-DEMO'),'CA-DEMO')
  for q in ('','不存在','测试线路'):
   with self.assertRaises(ValueError):resolve_route(self.s,q)
 def test_warehouse_validated_against_table(self):
  self.assertEqual(warehouse_from_name('日期-运输-TEST1-箱数',self._warehouses()),'TEST1')
  with self.assertRaises(ValueError):warehouse_from_name('日期-运输-UNKNOWN-箱数',self._warehouses())
 def _warehouses(self):
  s=self.w.create_sheet();s.append(['国家','编码']);s.append(['','TEST1']);return s
 def test_self_closing_cell_keeps_neighbor(self):
  xml='<worksheet><sheetData><row r="2"><c r="B2" s="8"/><c r="E2" s="9"><v>4</v></c></row></sheetData></worksheet>'
  out=patch_cell(xml,'B2','客户')
  self.assertIn('<c r="E2" s="9"><v>4</v></c>',out)
  import xml.etree.ElementTree as ET
  ET.fromstring(out)
 def test_cell_format_and_formula_untouched(self):
  xml='<worksheet><sheetData><row r="2"><c r="B2" s="8" t="s"><v>10</v></c><c r="F2" s="3"><f>XLOOKUP(A1,B:B,C:C)</f><v>1</v></c></row></sheetData></worksheet>'
  out=patch_cell(xml,'B2','客户')
  self.assertIn('r="B2" s="8"',out)
  self.assertIn('<c r="F2" s="3"><f>XLOOKUP(A1,B:B,C:C)</f><v>1</v></c>',out)

if __name__=='__main__':unittest.main()
