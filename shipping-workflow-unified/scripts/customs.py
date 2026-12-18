"""Five-sheet native XLS customs form. Excel preserves template formulas/styles."""
import json,subprocess,tempfile
from pathlib import Path
from decimal import Decimal
from datetime import datetime,timezone,timedelta

COUNTRIES={'加拿大':'Canada','美国':'United States','英国':'United Kingdom','德国':'Germany',
 '法国':'France','意大利':'Italy','西班牙':'Spain','日本':'Japan','澳大利亚':'Australia',
 '墨西哥':'Mexico','巴西':'Brazil','荷兰':'Netherlands','比利时':'Belgium',
 '爱尔兰':'Ireland','阿联酋':'United Arab Emirates','沙特阿拉伯':'Saudi Arabia','中国':'China'}

def order_details_from_rows(rows):
 """The same ordered HS details used by the order declaration worksheet."""
 groups={}
 for r in rows:groups.setdefault(str(r['报关HSCODE']),[]).append(r)
 details=[]
 for hs,items in groups.items():
  if not items[0].get('中文报关名') or len({r['中文报关名'] for r in items})!=1:raise ValueError('同 HS 编码的中文报关名缺失或不一致，需确认归并：'+hs)
  quantity=sum(Decimal(str(r['商品总数'])) for r in items)
  price=sum(Decimal(str(r.get('_price',r['唯一/默认报关单价']))) for r in items)/len(items)
  amount=price*quantity
  details.append((hs,items,quantity,price,amount))
 return details

def customs_rows_from_details(details):
 result=[]
 for hs,items,quantity,price,amount in details:
  for key in ('每箱件数','外箱规格长','外箱规格宽','外箱规格高','单品毛重','单箱重量'):
   if len({Decimal(str(r[key])) for r in items})!=1:raise ValueError(f'{hs}: {key} 不一致，不能将同一订单申报行编造为统一箱规')
  english=list(dict.fromkeys(str(r.get('英文品名') or r.get('英文报关名') or '') for r in items))
  if len(english)!=1 or not english[0]:raise ValueError(f'{hs}: 英文品名缺失或不一致，请确认同一申报行的英文描述')
  boxes=sum(Decimal(str(r['箱子总数'])) for r in items)
  if boxes*Decimal(str(items[0]['每箱件数']))!=quantity:raise ValueError('订单申报数量与归并箱数不一致')
  result.append({**items[0],'企业商品货号':str(hs),'企业商品名称':items[0]['中文报关名'],
   '箱子总数':boxes,'商品总数':quantity,'_price':price,'_amount':amount,
   '_contract_price':amount/boxes,'_source_skus':list(dict.fromkeys(r.get('SKU') for r in items))})
 return result

def build_plan(cfg,defaults,oid,rows,country,order_details=None):
 source_rows=rows
 details=order_details if order_details is not None else order_details_from_rows(rows)
 rows=customs_rows_from_details(details)
 def num(v):
  if v is None or isinstance(v,bool):raise ValueError('报关资料缺少有效数值')
  x=Decimal(str(v))
  if not x.is_finite():raise ValueError('报关资料数值必须有限')
  return x
 if not rows or len(rows)>6:raise ValueError('新版合同模板最多6条商品明细（18至23行），请拆分订单或提供扩展模板')
 country_en=cfg.get('destination_country_en',{}).get(country) or COUNTRIES.get(country)
 port_en=cfg.get('loading_port_en')
 if not port_en and ('3104' in str(defaults['出境关别']) or '北仑' in str(defaults['出境关别']) or '宁波' in str(defaults['出境关别'])):port_en='NINGBO'
 if not country_en or not port_en:raise ValueError('请提供 loading_port_en 和 destination_country_en 对应国家英文名，不能沿用模板旧目的地')
 changes=[];checks=[]
 def put(sheet,cell,value,replace_formula=False):
  changes.append({'sheet':sheet,'cell':cell,'value':float(value) if isinstance(value,Decimal) else value,'replace_formula':replace_formula})
 def check(sheet,cell,value):
  checks.append({'sheet':sheet,'cell':cell,'value':float(value) if isinstance(value,Decimal) else value})
 contract='出口合同';pack='装箱单';declaration='新版报关单'
 put(contract,'I3',oid)
 put(contract,'I4',datetime.now(timezone(timedelta(hours=8))).date().isoformat())
 put(contract,'D27',f'From {port_en},China To {country_en}  by Sea')
 ct=gw=nw=volume=total=Decimal(0)
 for i,r in enumerate(rows):
  boxes=num(r['箱子总数']);rate=num(r['每箱件数'])
  if boxes<=0 or boxes!=boxes.to_integral_value() or rate<=0:raise ValueError('报关箱数和装箱率须为有效正数，箱数须为整数')
  if boxes*rate!=num(r['商品总数']):raise ValueError('报关商品数量与装箱数不一致')
  price=num(r['_price']);amount=num(r['_amount'])
  gross=num(r['单箱重量'])*boxes;net=num(r['单品毛重'])*rate*boxes
  cubic=num(r['外箱规格长'])*num(r['外箱规格宽'])*num(r['外箱规格高'])*boxes/1000000
  sku=r.get('企业商品货号') or r.get('SKU');name=r.get('企业商品名称') or r.get('品名')
  english=r.get('英文品名') or r.get('英文报关名')
  if not sku or not name or not english:raise ValueError('新版报关资料需要企业商品货号、本地品名及英文品名/英文报关名')
  cr=18+i;pr=15+i;dr=18+i
  for col,v in [('A',english),('F',boxes),('H',price),('I',amount)]:put(contract,f'{col}{cr}',v)
  # Preserve the contract's amount/boxes formula; order declaration's
  # arithmetic-mean unit price remains authoritative in the customs detail.
  check(contract,f'H{cr}',r['_contract_price'])
  put(pack,f'I{pr}',gross,True)
  for col,v in [('A',i+1),('B',str(sku)),('C',name),('E',boxes),('F','个'),
   ('H',f'USD{price}\nUSD{amount}'),('J','中国'),('L',country),('M','金华'),('N','照章征税')]:put(declaration,f'{col}{dr}',v)
  if i: changes.append({'sheet':declaration,'cell':f'L{dr}','formula':'=$J$10'})
  check(declaration,f'E{dr}',boxes);check(declaration,f'L{dr}',country)
  ct+=boxes;gw+=gross;nw+=net;volume+=cubic;total+=amount
 put(pack,'E31',volume) # TOTAL MEASUREMENT: total cubic metres, not kilograms.
 for cell,key in {'A4':'境内发货人','C4':'出境关别','A6':'境外收货人','A8':'生产销售单位',
  'C8':'监管方式','L10':'离境口岸','H12':'成交方式'}.items():
  put(declaration,cell,defaults[key],cell in ('A8','L10'));check(declaration,cell,defaults[key])
 for cell,v in {'C6':'水路','F8':'一般征税（101）','A10':oid,'C10':country,'F10':country,'J10':country,
  'A12':'纸箱','C12':ct,'D12':gw,'F12':nw,'J12':num(cfg['freight_unit_price'])*gw,
  'A16':'必填项：1、是否退税：是','D16':total}.items():
  put(declaration,cell,v);check(declaration,cell,v)
 warehouses=[cfg.get('warehouses',{}).get(s,'') for s in dict.fromkeys(r['货件编号'] for r in source_rows)]
 if not all(warehouses):raise ValueError('报关唛码缺少目标仓库')
 put(declaration,'A15',f'标记唛码及备注   亚马逊仓库：{",".join(dict.fromkeys(warehouses))}；{ct}箱；订单号：{oid}')
 check(contract,'I24',total);check('发票','G24',total)
 check(pack,'E30',gw);check(pack,'E31',volume)
 line_audit=[{'sequence':i+1,'item_code':str(d[0]),'name':d[1][0]['中文报关名'],'quantity':float(d[2]),'price':float(d[3]),'amount':float(d[4])} for i,d in enumerate(details)]
 return {'count':len(details),'order_detail_count':len(details),'order_lines':line_audit,'source_row_count':len(source_rows),'changes':changes,'checks':checks,'totals':{'boxes':float(ct),'gross':float(gw),'net':float(nw),'volume':float(volume),'amount':float(total)}}

def write_customs(cfg,defaults,oid,rows,country,destination,root,order_details=None):
 plan=build_plan(cfg,defaults,oid,rows,country,order_details)
 template=Path(cfg.get('customs_template',root/'assets/templates/报关资料模板.xls')).resolve()
 destination=Path(destination).resolve()
 if not template.is_file():raise ValueError('缺少新版五表报关模板：'+str(template))
 if destination.exists():raise ValueError('输出已存在：'+str(destination))
 plan.update({'template':str(template),'destination':str(destination)})
 with tempfile.TemporaryDirectory(prefix='shipping-customs-') as temp:
  p=Path(temp)/'plan.json';p.write_text(json.dumps(plan,ensure_ascii=False),encoding='utf-8-sig')
  result=subprocess.run(['powershell','-NoProfile','-ExecutionPolicy','Bypass','-File',str(Path(__file__).with_name('write_customs.ps1')),'-Plan',str(p)],capture_output=True)
  if result.returncode:
   message=(result.stderr or result.stdout).decode('utf-8',errors='replace')
   raise ValueError('Excel原生报关生成失败（不降级转换模板）：'+message)
 return plan['totals']
