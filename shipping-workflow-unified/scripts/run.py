"""Shipping workflow. Python 3.10+, openpyxl, xlrd, Pillow."""
import argparse, csv, json, re, io
from huayangda import write_huayangda
from lingxing_source import load_snapshot
from customs import write_customs, order_details_from_rows
from pathlib import Path
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from collections import defaultdict
from copy import copy
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.drawing.image import Image
ROOT=Path(__file__).resolve().parents[1]
COMPANY=""
DEFAULTS={"报送类型":1,"报送状态":2,"订单类型":"W","电商平台代码":"无","电商平台名称":"无","运杂费":0,"币制":"502","备注":"","计量单位":"007","明细币制":"502","明细备注":"","境内发货人":COMPANY,"生产销售单位":COMPANY,"出境关别":"3104 北仑海关","境外收货人":"Amazon.com, Inc.","监管方式":"9810","成交方式":"C&F","离境口岸":"宁波北仑港港区"}
DROP={"包装箱重量（千克）","箱子长度（厘米）","箱子宽度（厘米）","箱子高度（厘米）"}
def norm(v): return str(v or '').strip()
def match_products(products, fnsku, country=None):
 # Identifiers are raw text: never trim or fold case; empty keys never join.
 if not isinstance(fnsku,str) or not fnsku.strip(): return []
 matches=[p for p in products if isinstance(p.get('FNSKU'),str) and p['FNSKU']==fnsku]
 if country: matches=[p for p in matches if norm(p.get('国家'))==country]
 return matches

def num(v):
 if v is None or v=='': raise ValueError('缺失数值，不能按零计算')
 return Decimal(str(v))
def safe(v): return re.sub(r'[<>:"/\\|?*]', '_',str(v)).rstrip('. ')
def put(s,r,c,v):
 cell=s.cell(r,c)
 cell.value=float(v) if isinstance(v,Decimal) else v
 if isinstance(v,str): cell.data_type='s'
def save(w,p):
 if p.exists(): raise ValueError('输出已存在，换一个输出目录：'+str(p))
 w.save(p)
def table(rows,path):
 w=openpyxl.Workbook();s=w.active;s.title='关联宽表'
 keys=list(dict.fromkeys(k for row in rows for k in row if not k.startswith('_')))
 s.append(keys)
 for r in rows:
  rr=s.max_row+1
  for c,k in enumerate(keys,1): put(s,rr,c,r.get(k))
  if r.get('_image') and '主图' in keys:
   im=Image(io.BytesIO(r['_image']));im.width=70;im.height=70;s.add_image(im,f'{openpyxl.utils.get_column_letter(keys.index(chr(20027)+chr(22270))+1)}{rr}');s.row_dimensions[rr].height=58
 s.freeze_panes='A2';s.auto_filter.ref=s.dimensions
 for cell in s[1]: cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='254E70')
 for c in s.columns: s.column_dimensions[c[0].column_letter].width=22
 save(w,path)
def read_shipment(p):
 if p.suffix.lower()=='.csv':
  for enc in ('utf-8-sig','gb18030'):
   try: rows=list(csv.reader(p.read_text(encoding=enc).splitlines()));break
   except UnicodeError: continue
 else: rows=list(openpyxl.load_workbook(p,data_only=True).active.values)
 header=next(i for i,r in enumerate(rows) if any(norm(v).lower()=='sku' for v in r))
 meta={norm(r[0]):r[1] for r in rows[:header] if len(r)>1 and r[0] and r[1] is not None}
 hs=[norm(v) for v in rows[header]]
 if 'FNSKU' not in hs: raise ValueError('表一缺少 FNSKU 字段，不能回退到 SKU/MSKU 匹配')
 out=[]
 for r in rows[header+1:]:
  d=dict(zip(hs,r))
  if not d.get('SKU'): continue
  d={k:v for k,v in d.items() if k and k not in DROP}
  d.update(meta)
  if not d.get('货件编号') or not d.get('货件名称'): raise ValueError('表一缺少货件编号或货件名称')
  out.append(d)
 return out

def order_country(cfg, shipment_ids):
 countries={cfg['match_country'][sid].strip() for sid in shipment_ids}
 if len(countries)!=1:raise ValueError('合并订单包含不同国家，无法共用贸易国和抵运国，请按国家拆分订单')
 return next(iter(countries))

def freight_unit_price(value):
 if isinstance(value,bool):raise ValueError('运费单价必须为大于或等于0的有效数值（每千克）')
 try:price=Decimal(str(value).strip())
 except Exception:raise ValueError('请补充运费单价（freight_unit_price），填写每千克单价') from None
 if not price.is_finite() or price<0:raise ValueError('运费单价必须为大于或等于0的有效数值（每千克）')
 return price

def calculate_freight(unit_price, gross_weight):
 return freight_unit_price(unit_price)*num(gross_weight)

def require_prompt_inputs(cfg, shipment_ids):
 missing=[]
 def supplied(value):return isinstance(value,str) and bool(value.strip())
 if not supplied(cfg.get('forwarder')):missing.append('指定货代（forwarder）')
 for sid in shipment_ids:
  if not supplied(cfg.get('match_country',{}).get(sid)):missing.append(f'{sid}：每票国家（产品匹配/贸易国/抵运国共用，match_country）')
  if not supplied(cfg.get('amazon_reference_ids',{}).get(sid)):missing.append(f'{sid}：Amazon Reference ID（amazon_reference_ids）')
  if not supplied(cfg.get('routes',{}).get(sid)) and not supplied(cfg.get('route')):missing.append(f'{sid}：指定路线（route 或 routes）')
 try:freight_unit_price(cfg.get('freight_unit_price'))
 except ValueError as exc:missing.append(str(exc))
 if missing:raise ValueError('请补充以下提示词信息后重新生成：\n- '+'\n- '.join(missing))

def create_delivery_folder(base, shipment_data):
 names=[]
 for data in shipment_data:
  if not data:raise ValueError('表一没有商品明细，无法确定货件名称')
  current={str(r.get('货件名称') or '').strip() for r in data}
  if len(current)!=1 or not next(iter(current)):raise ValueError('每份表一必须有唯一且非空的货件名称')
  names.append(next(iter(current)))
 if not names:raise ValueError('至少需要一份发货信息表')
 name=safe('+'.join(dict.fromkeys(names)))
 if not name:raise ValueError('货件名称无法作为文件夹名称')
 if name.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}:name='_'+name
 base=Path(base);base.mkdir(parents=True,exist_ok=True)
 index=1
 while True:
  folder=base/(name if index==1 else f'{name} ({index})')
  try:folder.mkdir();return folder
  except FileExistsError:index+=1

def select_source(cfg):
 if 'source' in cfg:
  if cfg['source'] not in ('files','lingxing'):raise ValueError('source 仅支持 files 或 lingxing')
  return cfg['source']
 local=bool(cfg.get('shipments'))
 remote=bool(cfg.get('shipment_ids') or cfg.get('mcp_snapshot'))
 if local and remote:raise ValueError('同时提供本地和MCP输入，请明确 source 为 files 或 lingxing')
 if local:return 'files'
 if remote:return 'lingxing'
 raise ValueError('请选择数据来源：files 提供 shipments，或 lingxing 提供 shipment_ids 和 mcp_snapshot')

COUNTRY_CODES={'美国':'US','加拿大':'CA','英国':'GB','德国':'DE','法国':'FR','意大利':'IT','西班牙':'ES','日本':'JP','澳大利亚':'AU','墨西哥':'MX','巴西':'BR','荷兰':'NL','比利时':'BE','爱尔兰':'IE','阿联酋':'AE','沙特阿拉伯':'SA','中国':'CN'}

def unmerged_order_id(cfg,sid,rows):
 country=cfg['match_country'][sid].strip()
 code=cfg.get('destination_codes',{}).get(sid) or COUNTRY_CODES.get(country)
 if not code and re.fullmatch('[A-Z]{2}',country):code=country
 if not isinstance(code,str) or not re.fullmatch('[A-Z]{2}',code):raise ValueError(f'{sid}：请填写目的地两字母代码 destination_codes')
 quantity=sum((num(r['商品总数']) for r in rows),Decimal(0))
 if not quantity.is_finite() or quantity<=0 or quantity!=quantity.to_integral_value():raise ValueError('订单总数量必须为正整数商品数量')
 return f'{code}-{sid}-{int(quantity)}'

def run(cfg,out):
 source=select_source(cfg)
 if source=='lingxing':
  if not cfg.get('mcp_snapshot'):raise ValueError('请先通过 Lingxing MCP 获取数据并填写 mcp_snapshot；不回退到内置产品表')
  cfg,shipment_data,_,source_warnings=load_snapshot(cfg['mcp_snapshot'],cfg)
 elif source=='files':
  if not cfg.get('shipments'):raise ValueError('本地模式请提供 shipments 货件表路径列表')
  shipment_data=[read_shipment(Path(path)) for path in cfg['shipments']]
  source_warnings=[]
 ids=[]
 for data in shipment_data:
  distinct={r['货件编号'] for r in data}
  if len(distinct)!=1:raise ValueError('每份货件数据必须对应一个非空货件')
  ids.append(next(iter(distinct)))
 if len(set(ids))!=len(ids):raise ValueError('重复货件输入')
 require_prompt_inputs(cfg,ids)
 used=set();batches=[];merge_sizes=set()
 for group in cfg.get('merge_groups',[]):
  if len(group)<2 or len(set(group))!=len(group) or any(s not in ids or s in used for s in group):raise ValueError('合并组含未知或重复货件，或少于两票')
  if len(group) in merge_sizes:raise ValueError('同日同票数合并组订单号冲突，请分批处理或明确新编号规则')
  merge_sizes.add(len(group))
  order_country(cfg,group);used.update(group);batches.append(list(group))
 batches.extend([[s] for s in ids if s not in used])
 # Validate all unmerged numbers before creating any output folder.
 for sid in ids:
  if sid not in used:unmerged_order_id(cfg,sid,shipment_data[ids.index(sid)])
 outputs=[]
 for batch in batches:
  selected=[shipment_data[ids.index(s)] for s in batch]
  current={**cfg,'merge_groups':[batch] if len(batch)>1 else []}
  if source=='files':current['shipments']=[cfg['shipments'][ids.index(s)] for s in batch]
  warnings=[w for w in source_warnings if any(w.startswith(s+'/') for s in batch)]
  outputs.append(run_loaded(current,out,source,selected,warnings))
 return outputs[0] if len(outputs)==1 else outputs

def run_loaded(cfg,out,source,shipment_data,source_warnings):
 require_prompt_inputs(cfg,list(dict.fromkeys(r['货件编号'] for data in shipment_data for r in data)))
 cfg=dict(cfg);cfg['forwarder']=cfg['forwarder'].strip()
 out=create_delivery_folder(out,shipment_data)
 local_path=ROOT/'assets/defaults.local.json'
 local_defaults=json.loads(local_path.read_text(encoding='utf-8-sig')) if local_path.exists() else {}
 defaults={**DEFAULTS,**local_defaults,**{k:v for k,v in cfg.get('defaults',{}).items() if v is not None and v!=''}}
 for key in ('境内发货人','生产销售单位'):
  if not defaults.get(key): raise ValueError(f'请在 defaults 或 assets/defaults.local.json 中填写 {key}')
 now=datetime.now(timezone(timedelta(hours=8)))
 stamp=cfg.get('report_time') or now.strftime('%Y%m%d%H%M00')
 if not re.fullmatch(r'\d{12}00',stamp): raise ValueError('报送时间须为14位且秒为00')
 if source=='lingxing':
  heads=[];products=[];images={}
 else:
  pw=openpyxl.load_workbook(cfg.get('products',ROOT/'assets/产品关联信息表.xlsx'),data_only=True)
  ps=pw.active;heads=[norm(c.value) for c in ps[1]]
  if 'FNSKU' not in heads: raise ValueError('表二缺少 FNSKU 字段，不能回退到 SKU/MSKU 匹配')
  products=[dict(zip(heads,[c.value for c in row]))|{'_row':row[0].row} for row in list(ps)[1:]]
  images={im.anchor._from.row+1:im._data() for im in ps._images}
 rows=[];issues=[]; shipments={}
 for data in shipment_data:
  ids=set(d['货件编号'] for d in data)
  if len(ids)!=1: raise ValueError('每份表一须对应一个货件')
  sid=next(iter(ids))
  if sid in shipments: raise ValueError('重复货件输入：'+sid)
  shipments[sid]=data[0]['货件名称']
  if source=='lingxing':
   rows.extend({**r,'主图':None,'图片':None} for r in data)
   continue
  for d in data:
   country=cfg['match_country'][sid].strip()
   matches=match_products(products,d.get('FNSKU'),country)
   base={('表一.'+k if k in heads else k):v for k,v in d.items()}
   if len(matches)!=1:
    rows.append({**dict.fromkeys(heads),**base,'关联状态':f'匹配 {len(matches)} 行'})
    issues.append(f'{sid} / FNSKU={d.get("FNSKU")!r}: 匹配 {len(matches)} 行；检查 FNSKU 原文及大小写，重复时指定国家或修正主表，不自动扩行')
    continue
   p=matches[0];r={**p,**base,'关联状态':'已匹配','_image':images.get(p['_row'])}
   for key in ('外箱规格长','外箱规格宽','外箱规格高','外箱规格单位','主图'):r[key]=p.get(key)
   for label,key in [('货箱长度','外箱规格长'),('货箱宽度','外箱规格宽'),('货箱高度','外箱规格高')]:r[label]=p.get(key)
   r['图片']=p.get('主图')
   # SKU collision is kept as 表一.SKU; table-two SKU stays intact.
   for k in ('货件编号','货件名称','每箱件数','箱子总数','商品总数'): r[k]=d[k]
   rows.append(r)
 table(rows,out/'关联宽表.xlsx')
 provenance={'source':source,'提示':source_warnings}
 if source=='lingxing':provenance['snapshot']=str(Path(cfg['mcp_snapshot']).resolve())
 else:provenance.update({'shipments':[str(Path(p).resolve()) for p in cfg['shipments']], 'products':str(Path(cfg.get('products',ROOT/'assets/产品关联信息表.xlsx')).resolve())})
 (out/'数据来源.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2),encoding='utf-8')
 if issues:
  (out/'需处理事项.json').write_text(json.dumps(issues,ensure_ascii=False,indent=2),encoding='utf-8');return out
 required=['唯一/默认报关单价','报关HSCODE','中文报关名','单品毛重','单箱重量','外箱规格长','外箱规格宽','外箱规格高']
 for r in rows:
  for k in required:
   if r.get(k) in (None,''): raise ValueError(f'{r["MSKU"]} 缺少 {k}')
  if norm(r.get('外箱规格单位')).lower()!='cm' or norm(r.get('单品毛重单位')).lower()!='kg' or norm(r.get('单箱重量单位')).lower()!='kg': raise ValueError('单位必须为 cm/kg，请先转换主表')
  if num(r['每箱件数'])<=0 or num(r['箱子总数'])<=0: raise ValueError('箱数和装箱率必须大于零')
  if num(r['每箱件数'])*num(r['箱子总数'])!=num(r['商品总数']): raise ValueError('商品总数与箱数×每箱件数不一致')
  r['_price']=num(r['唯一/默认报关单价']);r['_amount']=r['_price']*num(r['箱子总数'])
 for sid,name in shipments.items():
  selected=[r for r in rows if r['货件编号']==sid]
  if cfg.get('forwarder')=='华洋达':
   warehouse=write_huayangda(cfg,defaults,sid,name,selected,out/(safe(name)+'.xlsx'),ROOT)
   cfg.setdefault('warehouses',{})[sid]=warehouse
   continue
  w=openpyxl.load_workbook(cfg.get('forwarder_template',ROOT/'assets/templates/货代清单模板.xlsx'));s=w.active
  s._images=[]
  for row in s.iter_rows(min_row=2):
   for c in row: c.value=None
  selected=[r for r in rows if r['货件编号']==sid]
  for i,r in enumerate(selected,2):
   n=num(r['箱子总数']);l,b,h=[num(r[k]) for k in ('外箱规格长','外箱规格宽','外箱规格高')];weight=num(r['单箱重量'])
   vals=[sid,cfg.get('amazon_reference_ids',{}).get(sid,''),'',n,r.get('品名'),r.get('英文报关名'),r.get('中文材质'),r.get('英文材质'),r.get('英文用途'),str(r['报关HSCODE']),r.get('品牌'),'',r['每箱件数'],r['_price'],r['_amount'],l,b,h,weight,l*b*h*n/1000000,num(r['单品毛重'])*n,n*weight,r.get('主图'),' ',r['MSKU'],'','']
   for c,v in enumerate(vals,1): put(s,i,c,v)
   if r['_image']:
    im=Image(io.BytesIO(r['_image']));im.width=80;im.height=80;s.add_image(im,f'W{i}');s.row_dimensions[i].height=65
  save(w,out/(safe(name)+'.xlsx'))
 merging={s for group in cfg.get('merge_groups',[]) for s in group}
 groups={sid:('' if sid in merging else unmerged_order_id(cfg,sid,[r for r in rows if r['货件编号']==sid])) for sid in shipments}
 used=set();merged_ids=set()
 for group in cfg.get('merge_groups',[]):
  if len(group)<2 or any(sid not in shipments or sid in used for sid in group): raise ValueError('合并组含未知/重复货件或少于两票')
  oid='HX-'+now.strftime('%Y%m%d')+'-'+str(len(group))
  if oid in merged_ids: raise ValueError('同日同票数合并组订单号冲突，请分批处理或确认另一个编号规则')
  merged_ids.add(oid);used.update(group)
  for sid in group: groups[sid]=oid
 orders=defaultdict(list)
 for r in rows: orders[groups[r['货件编号']]].append(r)
 for oid,rs in orders.items():
  country=order_country(cfg,{r['货件编号'] for r in rs})
  details=order_details_from_rows(rs)
  total=sum((d[4] for d in details),Decimal(0))
  w=openpyxl.load_workbook(ROOT/'assets/templates/B2B订单导入模板.xlsx');s=w['订单导入模板']
  for row in s.iter_rows(min_row=4):
   for c in row:c.value=None
  for i,(hs,items,qty,price,amount) in enumerate(details,1):
   vals=[defaults['报送类型'],stamp,defaults['报送状态'],defaults['订单类型'],oid,defaults['电商平台代码'],defaults['电商平台名称'],total,defaults['运杂费'],defaults['币制'],defaults['备注'],i,hs,items[0]['中文报关名'],defaults['计量单位'],defaults['明细币制'],qty,price,amount,defaults['明细备注']]
   for c,v in enumerate(vals,1): put(s,i+3,c,v)
  name=shipments[rs[0]['货件编号']] if oid not in merged_ids else '+'.join(dict.fromkeys(shipments[r['货件编号']] for r in rs))
  save(w,out/(safe(name)+'-订单申报.xlsx'))
  write_customs(cfg,defaults,oid,rs,country,out/(safe(oid)+'.xls'),ROOT,order_details=details)
 issues.append('流程一：货代金额=单价×箱数；货代总净重=单品毛重×箱数。流程二：每HS总价=该HS原商品行单价算术均值×商品总数之和；订单总金额=各HS总价之和，流程三沿用订单申报金额。')
 (out/'生成报告.json').write_text(json.dumps({'时间':stamp,'数据来源':source,'货件数':len(shipments),'订单数':len(orders),'提示':issues+source_warnings},ensure_ascii=False,indent=2),encoding='utf-8')
 return out
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--config',required=True);ap.add_argument('--output',required=True);a=ap.parse_args()
 result=run(json.loads(Path(a.config).read_text(encoding='utf-8-sig')),a.output)
 for folder in result if isinstance(result,list) else [result]:print('文件已保存至：'+str(folder.resolve()))
