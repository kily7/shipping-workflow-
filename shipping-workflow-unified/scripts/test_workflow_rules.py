import json,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from copy import deepcopy
from unittest.mock import patch
import openpyxl
from test_lingxing_source import fixture
from lingxing_source import load_snapshot
from run import run,unmerged_order_id
from customs import build_plan

class WorkflowRulesTests(unittest.TestCase):
 def setUp(self):
  self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.base=Path(self.tmp.name);self.root=self.base/'skill'
  (self.root/'assets/templates').mkdir(parents=True)
  w=openpyxl.Workbook();w.save(self.root/'assets/templates/货代清单模板.xlsx')
  w.active.title='订单导入模板';w.save(self.root/'assets/templates/B2B订单导入模板.xlsx')
  self.path=self.base/'snapshot.local.json'
 def config(self,count):
  snap=fixture();original=deepcopy(snap['shipments'][0]);snap['shipments']=[]
  for i in range(1,count+1):
   e=deepcopy(original);sid='FBA'+str(i);internal='sh'+str(i);plan='plan'+str(i)
   e['shipment_id']=sid;e['task']['inboundPlanId']=plan
   e['task']['shipmentDataList']=[{'shipmentId':internal,'shipmentConfirmationId':sid}]
   e['label'].update(inboundPlanId=plan,shipmentId=internal,shipmentConfirmationId=sid,shipmentName='货件'+str(i))
   e['packing']['inboundPlanId']=plan;e['packing']['inboundPackingBoxsItemBO'][0]['shipmentId']=internal
   e['products'][0]['pic_url']='https://product.example/image.png'
   e['listings'][0]['small_image_url']='https://listing.example/wrong.png'
   snap['shipments'].append(e)
  self.path.write_text(json.dumps(snap),encoding='utf-8')
  return {'source':'lingxing','shipment_ids':[f'FBA{i}' for i in range(1,count+1)],'mcp_snapshot':str(self.path),
          'forwarder':'其他','route':'测试','freight_unit_price':2,'defaults':{'境内发货人':'测试企业','生产销售单位':'测试企业'}}
 def execute(self,cfg):
  def writer(cfg,defaults,oid,rows,country,dest,root,order_details=None):
   p=build_plan(cfg,defaults,oid,rows,country,order_details)
   self.assertEqual(next(c['value'] for c in p['changes'] if c['sheet']=='出口合同' and c['cell']=='I3'),oid)
   Path(dest).write_text(json.dumps(p),encoding='utf-8')
  with patch('run.ROOT',self.root),patch('run.write_customs',side_effect=writer):return run(cfg,self.base/'out')
 def test_unmerged_mcp_shipments_have_separate_complete_folders_and_new_order_ids(self):
  result=self.execute(self.config(2))
  self.assertEqual([p.name for p in result],['货件1','货件2'])
  for i,p in enumerate(result,1):
   oid=f'CA-FBA{i}-2';self.assertTrue((p/(oid+'.xls')).exists())
   w=openpyxl.load_workbook(p/f'货件{i}-订单申报.xlsx');self.assertEqual(w['订单导入模板']['E4'].value,oid);w.close()
   w=openpyxl.load_workbook(p/'关联宽表.xlsx');r=dict(zip(next(w.active.values),list(w.active.values)[1]));w.close()
   self.assertEqual([r[k] for k in ('货箱长度','货箱宽度','货箱高度')],['11','22','33'])
   self.assertIsNone(r['主图']);self.assertIsNone(r['图片'])
 def test_explicit_merge_keeps_group_and_returns_other_shipment_separately(self):
  cfg=self.config(3);cfg['merge_groups']=[['FBA1','FBA2']]
  result=self.execute(cfg)
  self.assertEqual([p.name for p in result],['货件1+货件2','货件3'])
  self.assertEqual(len(list(result[0].glob('HX-*.xls'))),1)
  self.assertTrue((result[1]/'CA-FBA3-2.xls').exists())
 def test_product_dimensions_missing_must_not_fall_back_to_shipment(self):
  cfg=self.config(1);snap=json.loads(self.path.read_text());snap['shipments'][0]['products'][0]['spec_info']['spec_pack_list'][0].pop('cg_box_length')
  self.path.write_text(json.dumps(snap))
  with self.assertRaises(ValueError):load_snapshot(self.path,cfg)
 def test_listing_image_cannot_be_used_as_product_image(self):
  cfg=self.config(1);snap=json.loads(self.path.read_text());e=snap['shipments'][0]
  e['images']={'9':'wrong.png'};e['image_sources']={'9':e['listings'][0]['small_image_url']}
  self.path.write_text(json.dumps(snap))
  with self.assertRaises(ValueError):load_snapshot(self.path,cfg)
 def test_product_image_bytes_are_loaded_only_with_matching_product_url(self):
  from PIL import Image
  cfg=self.config(1);snap=json.loads(self.path.read_text());e=snap['shipments'][0]
  image=self.base/'product.png';Image.new('RGB',(2,2),'red').save(image)
  e['images']={'9':'product.png'};e['image_sources']={'9':e['products'][0]['pic_url']}
  self.path.write_text(json.dumps(snap))
  _,_,rows,_=load_snapshot(self.path,cfg)
  self.assertEqual(rows[0]['_image'],image.read_bytes())
 def test_mcp_exports_embed_images_without_url_text(self):
  from PIL import Image
  cfg=self.config(1);snap=json.loads(self.path.read_text());e=snap['shipments'][0]
  image=self.base/'product.png';Image.new('RGB',(2,2),'red').save(image)
  e['images']={'9':'product.png'};e['image_sources']={'9':e['products'][0]['pic_url']}
  self.path.write_text(json.dumps(snap))
  out=self.execute(cfg)
  for name in ('关联宽表.xlsx','货件1.xlsx'):
   w=openpyxl.load_workbook(out/name)
   self.assertEqual(len(w.active._images),1)
   self.assertFalse(any(isinstance(c.value,str) and c.value.startswith(('https://','http://')) for row in w.active for c in row))
   w.close()
  persisted=json.loads(self.path.read_text())['shipments'][0]
  self.assertEqual(persisted['image_sources']['9'],e['products'][0]['pic_url'])
 def test_order_quantity_is_product_units_not_boxes(self):
  cfg={'match_country':{'FBA1':'美国'}}
  self.assertEqual(unmerged_order_id(cfg,'FBA1',[{'商品总数':20,'箱子总数':2},{'商品总数':5,'箱子总数':1}]),'US-FBA1-25')
 def test_local_mode_uses_product_table_dimensions_images_and_separate_folders(self):
  cfg=self.config(2);cfg,data,rows,_=load_snapshot(self.path,cfg)
  product=rows[0];keys=[k for k in product if not k.startswith('_')]
  w=openpyxl.Workbook();w.active.append(keys);w.active.append([product[k] for k in keys]);products=self.base/'products.xlsx';w.save(products)
  paths=[]
  for i in (1,2):
   w=openpyxl.Workbook();s=w.active;s.append(['货件编号',f'FBA{i}']);s.append(['货件名称',f'货件{i}'])
   s.append(['SKU','FNSKU','每箱件数','箱子总数','商品总数','外箱规格长','外箱规格宽','外箱规格高','主图'])
   s.append(['Seller SKU','FnCase',1,2,2,999,998,997,'https://shipment.example/wrong.png'])
   p=self.base/f'shipment{i}.xlsx';w.save(p);paths.append(str(p))
  local={k:v for k,v in cfg.items() if k not in ('mcp_snapshot','shipment_ids')}
  local.update(source='files',shipments=paths,products=str(products))
  outputs=self.execute(local);self.assertEqual(len(outputs),2)
  for p in outputs:
   w=openpyxl.load_workbook(p/'关联宽表.xlsx');r=dict(zip(next(w.active.values),list(w.active.values)[1]));w.close()
   self.assertEqual([r[k] for k in ('外箱规格长','外箱规格宽','外箱规格高')],['11','22','33'])
   self.assertEqual(r['主图'],'https://product.example/image.png')

if __name__=='__main__':unittest.main()
