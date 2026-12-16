import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import openpyxl
from lingxing_source import load_snapshot
from run import run

def fixture():
    item = {'msku':'Seller SKU','fnsku':'FnCase','asin':'ASIN1','sku':'LOCAL','quantity':2}
    task = {'sid':7,'inboundPlanId':'plan','inboundPlanItemVOS':[item],
            'shipmentDataList':[{'shipmentId':'sh1','shipmentConfirmationId':'FBA1'}]}
    label = {'sid':7,'inboundPlanId':'plan','shipmentId':'sh1','shipmentConfirmationId':'FBA1',
             'shipmentName':'测试-TEST1','boxQuantity':2,'amazonReferenceId':'REF',
             'warehouseId':'TEST1','address':{'countryCode':'CA'}}
    listing = {'store_id':7,'msku':'Seller SKU','fnsku':'FnCase','asin':'ASIN1',
               'local_sku':'LOCAL','product_id':9,'status_text':'停售'}
    product = {'id':9,'sku':'LOCAL','product_name':'锅','brand_name':'Brand',
               'spec_info':{'spec_pack_list':[{'is_default':1,'cg_product_gross_weight':'6',
                 'cg_product_gross_weight_unit':'kg','cg_box_weight':'99'}]},
               'product_declaration_list':{'customs_export_name':'锅','customs_declaration_hs_code':'007123',
                 'customs_import_price_list':[{'is_default':1,'customs_import_price':'10',
                                              'customs_import_price_currency':'USD'}]}}
    box = {'total':2,'productList':[{**item,'quantityInBox':1}],'length':10,'width':20,
           'height':30,'weight':7,'lengthUnit':'CM','weightUnit':'KG','boxName':'实际箱规'}
    entry = {'shipment_id':'FBA1','country':'加拿大','task':task,'label':label,
             'packing':{'sid':7,'inboundPlanId':'plan','inboundPackingBoxsItemBO':[
                 {'shipmentId':'sh1','shipmentPackingList':[box]}]},
             'listings':[listing],'products':[product]}
    return {'schema_version':1,'fetched_at':'2026-12-15T12:00:00+08:00','shipments':[entry]}

class LingxingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'snapshot.local.json'
        self.snap = fixture()
        self.cfg = {'shipment_ids':['FBA1'],'mcp_snapshot':str(self.path)}
    def load(self):
        self.path.write_text(json.dumps(self.snap),encoding='utf-8')
        return load_snapshot(self.path,self.cfg)
    def test_join_and_quantity_actual_pack_and_derived_parameters(self):
        cfg,data,rows,warnings = self.load();r = rows[0]
        self.assertEqual(r['SKU'],'LOCAL');self.assertEqual(r['表一.SKU'],'Seller SKU')
        self.assertEqual(r['商品总数'],2);self.assertEqual(r['箱子总数'],2)
        self.assertEqual(r['单箱重量'],'7');self.assertEqual(r['单品毛重'],'6')
        self.assertEqual(r['状态'],'停售');self.assertEqual(r['报关HSCODE'],'007123')
        self.assertEqual(r['箱号'],'');self.assertTrue(warnings)
        self.assertEqual(cfg['amazon_reference_ids']['FBA1'],'REF')
        self.assertEqual(cfg['match_country']['FBA1'],'加拿大')
    def test_reject_cross_store_duplicate_or_unpaired_listing(self):
        for mutate in (
            lambda e:e['listings'][0].update(store_id=8),
            lambda e:e['listings'].append(deepcopy(e['listings'][0])),
            lambda e:e['listings'][0].update(local_sku='OTHER'),
            lambda e:e['listings'][0].update(fnsku='fncase'),
        ):
            self.snap=fixture();mutate(self.snap['shipments'][0])
            with self.assertRaises(ValueError):self.load()
    def test_reject_quantity_mixed_boxes_and_wrong_plan(self):
        for mutate in (
            lambda e:e['label'].update(boxQuantity=3),
            lambda e:e['task']['inboundPlanItemVOS'][0].update(quantity=3),
            lambda e:e['packing'].update(inboundPlanId='other'),
            lambda e:e['packing']['inboundPackingBoxsItemBO'][0]['shipmentPackingList'][0]['productList'].append({}),
        ):
            self.snap=fixture();mutate(self.snap['shipments'][0])
            with self.assertRaises(ValueError):self.load()
    def test_conflicting_override_and_ambiguous_price(self):
        self.cfg['match_country']={'FBA1':'美国'}
        with self.assertRaises(ValueError):self.load()
        self.cfg.pop('match_country')
        prices=self.snap['shipments'][0]['products'][0]['product_declaration_list']['customs_import_price_list']
        prices.append(deepcopy(prices[0]))
        with self.assertRaises(ValueError):self.load()
    def test_default_never_falls_back_to_files(self):
        with self.assertRaisesRegex(ValueError,'mcp_snapshot'):
            run({'shipments':['old.xlsx']},Path(self.tmp.name)/'out')
    def test_new_source_reaches_existing_all_three_generators(self):
        self.load()
        root=Path(self.tmp.name)/'skill';(root/'assets/templates').mkdir(parents=True)
        # Disposable templates exercise the same public pipeline without touching
        # local business templates or producing actual shipping instructions.
        w=openpyxl.Workbook();w.save(root/'assets/templates/货代清单模板.xlsx')
        w=openpyxl.Workbook();w.active.title='订单导入模板';w.save(root/'assets/templates/B2B订单导入模板.xlsx')
        customs=openpyxl.Workbook();customs.active.title='货物信息';customs.create_sheet('报关单信息')
        cfg={**self.cfg,'forwarder':'其他','route':'测试','freight_unit_price':2,
             'defaults':{'境内发货人':'测试企业','生产销售单位':'测试企业'}}
        with patch('run.ROOT',root),patch('run.legacy_template',return_value=customs):
            out=run(cfg,Path(self.tmp.name)/'output')
        self.assertTrue((out/'关联宽表.xlsx').exists())
        self.assertTrue((out/'测试-TEST1.xlsx').exists())
        self.assertTrue((out/'测试-TEST1-订单申报.xlsx').exists())
        self.assertTrue((out/'HX-FBA1.xlsx').exists())
        self.assertTrue((out/'数据来源.json').exists())
        report=json.loads((out/'生成报告.json').read_text(encoding='utf-8'))
        self.assertEqual(report['数据来源'],'lingxing')

if __name__=='__main__':unittest.main()
