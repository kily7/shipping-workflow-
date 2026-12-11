"""Patch only input cells inside the original XLSX package; retain native template parts."""
import re, zipfile, io
from decimal import Decimal
from xml.sax.saxutils import escape
import openpyxl

def resolve_route(sheet, query):
 if not isinstance(query,str) or not query.strip(): raise ValueError('华洋达必须提供指定路线（代码或渠道说明）')
 query=query.strip()
 routes=list(sheet.iter_rows(min_row=2,values_only=True))
 matches=[r for r in routes if str(r[1] or '').strip()==query]
 if not matches: matches=[r for r in routes if str(r[2] or '').strip()==query]
 codes={r[1] for r in matches if r[1]}
 if len(codes)!=1: raise ValueError('指定路线未找到或不唯一，请提供渠道表中的准确代码/完整说明：'+query)
 return next(iter(codes))

def warehouse_from_name(name, sheet):
 codes={str(r[1]) for r in sheet.iter_rows(min_row=2,values_only=True) if r[1]}
 candidates={part for part in re.split(r'[-－—]',name) if part in codes}
 if len(candidates)!=1: raise ValueError('货件名称无法唯一提取有效FBA仓库编码，请通过 warehouses 明确填写')
 return next(iter(candidates))

def recipient_country_code(country, warehouse_sheet):
 # Use the forwarder's own country-code table, not guessed English initials.
 query=str(country or '').strip().casefold()
 matches=set()
 for row in warehouse_sheet.iter_rows(min_row=2,values_only=True):
  code=str(row[0] or '').strip().upper()
  label=str(row[9] or '').strip() if len(row)>9 else ''
  aliases={code.casefold(),label.casefold()}
  aliases.update(part.strip().casefold() for part in re.split(r'[()（）]',label) if part.strip())
  if query and query in aliases and re.fullmatch(r'[A-Z]{2}',code):matches.add(code)
 if len(matches)!=1:raise ValueError('每票国家无法唯一转换为华洋达收件国家代码，请核对模板国家表：'+str(country))
 return next(iter(matches))

def patch_cell(xml, address, value):
 # Preserve the existing cell's style attributes, including number formats.
 pattern=r'<c\b([^>]*\br="'+address+r'"[^>]*?)(?:/>|>.*?</c>)'
 match=re.search(pattern,xml,re.S)
 attrs=match.group(1) if match else ' r="'+address+'"'
 if not match:
  col=re.match(r'[A-Z]+',address).group()
  style=re.search(r'<c\b([^>]*\br="'+col+r'20"[^>]*)(?:/>|>)',xml)
  if style: attrs=style.group(1).replace('r="'+col+'20"','r="'+address+'"')
 attrs=attrs.rstrip().removesuffix('/')
 attrs=re.sub(r'\s+t="[^"]*"','',attrs)
 if isinstance(value,(int,float,Decimal)):
  cell='<c'+attrs+'><v>'+str(value)+'</v></c>'
 elif value is None:
  cell='<c'+attrs+'/>'
 else:
  cell='<c'+attrs+' t="inlineStr"><is><t xml:space="preserve">'+escape(str(value))+'</t></is></c>'
 if match:return xml[:match.start()]+cell+xml[match.end():]
 row=int(re.search(r'\d+',address).group())
 pattern=r'(<row\b[^>]*\br="'+str(row)+r'"[^>]*>)(.*?)(</row>)'
 match=re.search(pattern,xml,re.S)
 if match:
  # Add cells in column order, without changing any existing cells.
  col=openpyxl.utils.cell.coordinate_from_string(address)[0]
  idx=openpyxl.utils.column_index_from_string(col)
  contents=match.group(2);position=len(contents)
  for other in re.finditer(r'<c\b[^>]*\br="([A-Z]+)\d+"',contents):
   if openpyxl.utils.column_index_from_string(other.group(1))>idx:position=other.start();break
  return xml[:match.start(2)]+contents[:position]+cell+contents[position:]+xml[match.end(2):]
 return xml.replace('</sheetData>','<row r="'+str(row)+'">'+cell+'</row></sheetData>')

def match_detail_format(xml, reference_xml, count):
 # The first detail row is the format master; values/formulas remain untouched.
 source=re.search(r'<row\b([^>]*\br="18"[^>]*)>(.*?)</row>',reference_xml,re.S)
 if not source: raise ValueError('华洋达模板缺少第18行格式参考')
 styles={}
 for cell in re.finditer(r'<c\b([^>]*?)>',source.group(2)):
  addr=re.search(r'\br="([A-Z]+)18"',cell.group(1))
  style=re.search(r'\bs="([^"]+)"',cell.group(1))
  if addr:styles[addr.group(1)]=style.group(1) if style else None
 for row in range(18,18+count):
  pattern=r'<row\b[^>]*\br="'+str(row)+r'"[^>]*>(.*?)</row>'
  match=re.search(pattern,xml,re.S)
  if not match: raise ValueError('未找到商品明细行：'+str(row))
  attrs=re.sub(r'\br="18"','r="'+str(row)+'"',source.group(1))
  def cell_style(m):
   tag=m.group();address=re.search(r'\br="([A-Z]+)\d+"',tag)
   if not address or address.group(1) not in styles:return tag
   tag=re.sub(r'\s+s="[^"]*"','',tag)
   style=styles[address.group(1)]
   if style is not None:tag=tag.replace('<c ','<c s="'+style+'" ',1)
   return tag
  contents=re.sub(r'<c\b[^>]*>',cell_style,match.group(1))
  xml=xml[:match.start()]+'<row'+attrs+'>'+contents+'</row>'+xml[match.end():]
 return xml

def write_huayangda(cfg,defaults,sid,name,rows,destination,root):
 template=cfg.get('forwarder_template',root/'assets/templates/华洋达模板.xlsx')
 w=openpyxl.load_workbook(template,data_only=False,read_only=True)
 sheet=w['订单信息'];channels=w['渠道表 跟随系统数据'];warehouses=w['仓库编码表 跟随系统数据']
 warehouse=cfg.get('warehouses',{}).get(sid) or warehouse_from_name(name,warehouses)
 if not any(r[1]==warehouse for r in warehouses.iter_rows(min_row=2,values_only=True)):raise ValueError('FBA仓库编码未在模板仓库表中找到：'+warehouse)
 route=resolve_route(channels,(cfg.get('routes',{}).get(sid) or '').strip() or cfg.get('route'))
 changes={'B2':defaults.get('客户编码') or 'HXGJ0','B3':sid,'B4':route,'B5':defaults.get('报关方式') or '报关','B6':defaults.get('清关方式') or '包税','B7':sum(Decimal(str(r['箱子总数'])) for r in rows),'B8':defaults.get('交货仓库') or '宁波仓','F2':warehouse,'F3':recipient_country_code(cfg['match_country'][sid],warehouses)}
 # Clear old detail constants only; never replace an original formula.
 for row in sheet.iter_rows(min_row=18):
  for c in row:
   if c.value is not None and c.data_type!='f':changes[c.coordinate]=None
 for i,r in enumerate(rows,18):
  n=Decimal(str(r['箱子总数']));price=Decimal(str(r['唯一/默认报关单价']));l,b,h=[Decimal(str(r[k])) for k in ('外箱规格长','外箱规格宽','外箱规格高')];weight=Decimal(str(r['单箱重量']))
  vals=[sid,cfg.get('amazon_reference_ids',{}).get(sid,''),'',n,r.get('品名'),r.get('英文报关名'),r.get('中文材质'),r.get('英文材质'),r.get('英文用途'),str(r['报关HSCODE']),r.get('品牌'),'',r['每箱件数'],price,price*n,l,b,h,weight,l*b*h*n/1000000,Decimal(str(r['单品毛重']))*n,n*weight,r.get('主图'),' ',r['MSKU'],'','']
  for col,v in enumerate(vals,1):
   cell=sheet.cell(i,col)
   if cell.data_type!='f': changes[f'{openpyxl.utils.get_column_letter(col)}{i}']=v
 w.close()
 if destination.exists():raise ValueError('输出已存在：'+str(destination))
 # Sheet names/order are retained; locate the order sheet via workbook relationships.
 import xml.etree.ElementTree as ET
 # Build only new picture parts; never round-trip original template via a workbook writer.
 pictures={};picture_drawing=None
 if any(r.get('_image') for r in rows):
  from openpyxl.drawing.image import Image
  scratch=openpyxl.Workbook()
  for i,r in enumerate(rows,18):
   if r.get('_image'):
    image=Image(io.BytesIO(r['_image']));image.width=20;image.height=20;scratch.active.add_image(image,f'W{i}')
  buf=io.BytesIO();scratch.save(buf)
  with zipfile.ZipFile(buf) as pzip:
   picture_drawing=pzip.read('xl/drawings/drawing1.xml')
   picture_rels=pzip.read('xl/drawings/_rels/drawing1.xml.rels').decode('utf-8')
   for part in pzip.namelist():
    if part.startswith('xl/media/'):
     newpart=part.replace('xl/media/','xl/media/hyd_')
     pictures[newpart]=pzip.read(part);picture_rels=picture_rels.replace('/'+part,'/'+newpart)
   pictures['xl/drawings/hyd_pictures.xml']=picture_drawing
   pictures['xl/drawings/_rels/hyd_pictures.xml.rels']=picture_rels.encode('utf-8')
 with zipfile.ZipFile(template) as zin:
  ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
  wb=ET.fromstring(zin.read('xl/workbook.xml'))
  rid=next(s for s in wb.find('m:sheets',ns) if s.attrib['name']=='订单信息').attrib['{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id']
  rels=ET.fromstring(zin.read('xl/_rels/workbook.xml.rels'))
  target=next(r.attrib['Target'] for r in rels if r.attrib['Id']==rid)
  sheetpath=target.lstrip('/') if target.startswith('/') else 'xl/'+target
  xml=zin.read(sheetpath).decode('utf-8')
  reference_xml=xml
  for addr,value in changes.items():xml=patch_cell(xml,addr,value)
  xml=match_detail_format(xml,reference_xml,len(rows))
  # Clear cached results affected by changed lookup inputs, retain exact formula expressions.
  xml=re.sub(r'(<c\b[^>]*>)(.*?)(</c>)',lambda m:m.group(1)+re.sub(r'<v(?:\s[^>]*)?>.*?</v>','',m.group(2),flags=re.S)+m.group(3) if '<f' in m.group(2) else m.group(),xml,flags=re.S)
  additions=dict(pictures)
  if picture_drawing:
   if '<drawing ' in xml: raise ValueError('华洋达模板已有图片层，请先确认图片布局')
   relpath=sheetpath.rsplit('/',1)[0]+'/_rels/'+sheetpath.rsplit('/',1)[1]+'.rels'
   reltext=zin.read(relpath).decode('utf-8') if relpath in zin.namelist() else '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>'
   reltext=reltext.replace('</Relationships>','<Relationship Id="rIdHydPictures" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/hyd_pictures.xml"/></Relationships>')
   additions[relpath]=reltext.encode('utf-8')
   xml=xml.replace('</worksheet>','<drawing xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:id="rIdHydPictures"/></worksheet>')
   types=zin.read('[Content_Types].xml').decode('utf-8')
   extra='<Override PartName="/xl/drawings/hyd_pictures.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>'
   for suffix,mime in [('png','image/png'),('jpeg','image/jpeg'),('jpg','image/jpeg')]:
    if 'Extension="'+suffix+'"' not in types:extra+='<Default Extension="'+suffix+'" ContentType="'+mime+'"/>'
   additions['[Content_Types].xml']=types.replace('</Types>',extra+'</Types>').encode('utf-8')
  with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED) as zout:
   for info in zin.infolist():
    data=additions.pop(info.filename,zin.read(info.filename))
    if info.filename==sheetpath:data=xml.encode('utf-8')
    elif info.filename=='xl/workbook.xml':
     text=data.decode('utf-8')
     if '<calcPr' in text:
      text=re.sub(r'<calcPr\b[^>]*/>', '<calcPr calcMode="auto" fullCalcOnLoad="1" forceFullCalc="1"/>',text)
     else:text=text.replace('</workbook>','<calcPr calcMode="auto" fullCalcOnLoad="1" forceFullCalc="1"/></workbook>')
     data=text.encode('utf-8')
    zout.writestr(info,data)
   for part,data in additions.items():zout.writestr(part,data)
 return warehouse
