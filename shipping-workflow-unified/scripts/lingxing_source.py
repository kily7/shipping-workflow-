"""Convert persisted Lingxing business payloads to the existing shipping rows.

MCP calls are made by the skill host, not by this offline adapter. See the
snapshot contract in references/lingxing-source.md.
"""
import json
from pathlib import Path
from decimal import Decimal
from collections import defaultdict

PRODUCT_FIELDS = 'SKU 品名 主图 SPU 款名 属性 产品类型 识别码 单位 产品材质 品牌 采购成本(CNY) 单品规格长 单品规格宽 单品规格高 单品规格单位 单品净重 单品净重单位 单品毛重 单品毛重单位 包装规格长 包装规格宽 包装规格高 包装规格单位 外箱规格长 外箱规格宽 外箱规格高 外箱规格单位 单箱重量 单箱重量单位 单箱数量(pcs) 供应商名称 单价 中文报关名 英文报关名 中文材质 英文材质 中文用途 英文用途 品牌类型 出口享惠情况 内部编码 产品属性 唯一/默认报关单价 唯一/默认报关单价币种 报关HSCODE 报关型号 原产国(地区) 境内货源地 成交单位 第一法定单位 第一法定单位转换率 生产销售企业名称 生产销售企业代码 默认清关HSCODE 默认清关单价 默认清关单价币种 默认清关税率 默认清关备注 全部国家头程费用(含税) 全部国家头程费用币种 巴西发票默认NCM 巴西发票默认CFOP 巴西发票默认单位 巴西发票默认原产地 MSKU FNSKU 状态 国家 店铺 配送方式 亚马逊品牌 变体属性 本地品牌'.split()

def one(items, description):
    if len(items) != 1:
        raise ValueError(f'{description}：匹配 {len(items)} 条，不能自动选择第一条')
    return items[0]

def number(value):
    if value is None or isinstance(value, bool):
        raise ValueError('装箱数量/尺寸/重量缺失或无效')
    v = Decimal(str(value))
    if not v.is_finite() or v <= 0:
        raise ValueError('装箱数量/尺寸/重量必须为正数')
    return v

def integer(value):
    v = number(value)
    if v != v.to_integral_value():
        raise ValueError('箱数和件数必须为整数')
    return int(v)

def exact(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('MSKU/FNSKU/ASIN 必须为非空原始文本')
    return value

def product_row(p, listing, country, store_id, country_code):
    r = dict.fromkeys(PRODUCT_FIELDS)
    direct = {'SKU':'sku','品名':'product_name','主图':'pic_url','SPU':'spu','款名':'spu_name',
              '识别码':'sku_identifier','单位':'unit','产品材质':'cg_product_material',
              '品牌':'brand_name','采购成本(CNY)':'cg_price'}
    r.update({k:p.get(v) for k,v in direct.items()})
    r['属性'] = json.dumps(p.get('spu_attribute', []), ensure_ascii=False)
    r['产品类型'] = '组合产品' if p.get('is_combo') else '普通产品'
    spec = p.get('spec_info') or {}
    for k,v in {'单品规格长':'cg_product_length','单品规格宽':'cg_product_width',
                '单品规格高':'cg_product_height','单品规格单位':'cg_product_spec_unit',
                '单品净重':'cg_product_net_weight','单品净重单位':'cg_product_net_weight_unit'}.items():
        r[k] = spec.get(v)
    # Dimensions and images belong to the local product, never shipment/Listing.
    packs = spec.get('spec_pack_list') or []
    pack = one([x for x in packs if x.get('is_default') == 1] or packs, '产品默认箱规')
    for k,v in {'单品毛重':'cg_product_gross_weight','单品毛重单位':'cg_product_gross_weight_unit',
                '包装规格长':'cg_package_length','包装规格宽':'cg_package_width',
                '包装规格高':'cg_package_height','包装规格单位':'cg_package_spec_unit'}.items():
        r[k] = pack.get(v)
    r['产品默认箱规'] = json.dumps(pack, ensure_ascii=False)
    for target,key in [('外箱规格长','cg_box_length'),('外箱规格宽','cg_box_width'),('外箱规格高','cg_box_height')]:
        r[target]=str(number(pack.get(key)))
    r['外箱规格单位']=pack.get('cg_box_spec_unit')
    if str(r['外箱规格单位']).lower()!='cm':raise ValueError('产品表外箱规格单位必须为cm')
    suppliers = p.get('supplier_list') or []
    primary = [x for x in suppliers if str(x.get('supplier_id')) == str(p.get('primary_supplier_id'))]
    if len(primary) == 1:
        r['供应商名称'] = primary[0].get('supplier_name')
        r['单价'] = primary[0].get('price')
    r['供应商原始资料'] = json.dumps(suppliers, ensure_ascii=False)
    declaration = p.get('product_declaration_list') or {}
    clearance = p.get('product_clearance_list') or {}
    for k,v in {'中文报关名':'customs_export_name','英文报关名':'customs_import_name',
                '报关HSCODE':'customs_declaration_hs_code','原产国(地区)':'customs_declaration_origin_produce',
                '境内货源地':'customs_declaration_inlands_source','成交单位':'customs_declaration_unit',
                '第一法定单位':'customs_declaration_first_unit','第一法定单位转换率':'customs_declaration_first_unit_rate',
                '生产销售企业名称':'production_and_sales_enterprise_name',
                '生产销售企业代码':'production_and_sales_enterprise_code'}.items():
        r[k] = declaration.get(v)
    prices = declaration.get('customs_import_price_list') or []
    specific = [x for x in prices if any(str(s) == str(store_id) for s in (x.get('sid') or []))]
    regional = [x for x in prices if not x.get('sid') and country_code in (x.get('country_code') or [])]
    price = one(specific or regional or [x for x in prices if x.get('is_default') == 1], '店铺/国家适用或默认报关价格')
    if price.get('platform_code'):
        raise ValueError('报关价格存在平台限定，请先核实该条适用于亚马逊，不能自动忽略限定')
    r['唯一/默认报关单价'] = price.get('customs_import_price')
    r['唯一/默认报关单价币种'] = price.get('customs_import_price_currency')
    if r['唯一/默认报关单价币种'] != 'USD':
        raise ValueError('现有货代表按USD填写；报关单价币种非USD，需明确换算口径')
    for k,v in {'中文材质':'customs_clearance_material','英文材质':'customs_clearance_en_material',
                '中文用途':'customs_clearance_usage','英文用途':'customs_clearance_en_usage',
                '品牌类型':'customs_clearance_brand_type_text','出口享惠情况':'customs_clearance_preferential_text',
                '内部编码':'customs_clearance_internal_code','报关型号':'customs_clearance_product_pattern',
                '默认清关HSCODE':'customs_clearance_hs_code','默认清关单价':'customs_clearance_price',
                '默认清关单价币种':'customs_clearance_price_currency','默认清关税率':'customs_clearance_tax_rate',
                '默认清关备注':'customs_clearance_remark'}.items():
        r[k] = clearance.get(v)
    r.update({'MSKU':listing['msku'],'FNSKU':listing['fnsku'],'状态':listing.get('status_text'),
              '国家':country,'店铺':listing.get('seller_name'),'配送方式':listing.get('fulfillment_channel_type'),
              '亚马逊品牌':listing.get('seller_brand'),'本地品牌':listing.get('product_brand_text'),
              '变体属性':json.dumps(listing.get('variant_text', []), ensure_ascii=False)})
    return r

def load_snapshot(path, cfg):
    path = Path(path)
    snap = json.loads(path.read_text(encoding='utf-8-sig'))
    if snap.get('schema_version') != 1 or not snap.get('fetched_at'):
        raise ValueError('MCP快照需要 schema_version=1 和 fetched_at')
    requested = cfg.get('shipment_ids')
    if not requested or len(set(requested)) != len(requested):
        raise ValueError('shipment_ids 必须为非空且不重复的货件编号列表')
    entries = snap.get('shipments') or []
    if {x['shipment_id'] for x in entries} != set(requested) or len(entries) != len(requested):
        raise ValueError('MCP快照与 shipment_ids 不一致')
    cfg = dict(cfg)
    for k in ('match_country','amazon_reference_ids','warehouses','destination_codes'):
        cfg[k] = dict(cfg.get(k) or {})
    rows, data, warnings = [], [], []
    for entry in entries:
        sid = entry['shipment_id']; task = entry['task']; label = entry['label']
        store_id = task['sid']; plan = task['inboundPlanId']; internal = label['shipmentId']
        country = entry['country']
        destination_code=(label.get('address') or {}).get('countryCode')
        if destination_code:
            old=cfg['destination_codes'].get(sid)
            if old and old!=destination_code:raise ValueError('目的国代码与MCP目的地冲突')
            cfg['destination_codes'][sid]=destination_code
        if not isinstance(country, str) or not country.strip():
            raise ValueError('缺少店铺目录核实的国家名称')
        if label['shipmentConfirmationId'] != sid or label['inboundPlanId'] != plan or label['sid'] != store_id:
            raise ValueError('货件标签与任务的店铺/计划/货件不一致')
        one([x for x in task['shipmentDataList'] if x['shipmentId'] == internal and x['shipmentConfirmationId'] == sid], '任务货件')
        for key, val in [('match_country',country),('amazon_reference_ids',label.get('amazonReferenceId')),('warehouses',label.get('warehouseId'))]:
            old = cfg[key].get(sid)
            if old and val and old != val:
                raise ValueError(f'{sid} 用户参数 {key} 与MCP数据冲突')
            if val: cfg[key][sid] = val
        packing = entry['packing']
        if packing['sid'] != store_id or packing['inboundPlanId'] != plan:
            raise ValueError('装箱记录与任务不一致')
        boxes = one([x for x in packing['inboundPackingBoxsItemBO'] if x['shipmentId'] == internal], '货件装箱')['shipmentPackingList']
        grouped = {}; totals = defaultdict(int); count = 0
        for box in boxes:
            products = box.get('productList') or []
            if len(products) != 1:
                raise ValueError('现有后续模板按单SKU整箱计算，不支持混装箱；请明确拆分口径')
            item = products[0]
            msku, fnsku, asin = [exact(item[k]) for k in ('msku','fnsku','asin')]
            n = integer(box['total']); q = integer(item['quantityInBox'])
            if str(box['weightUnit']).lower() != 'kg':
                raise ValueError('实际装箱重量单位须为kg，不自动猜测转换')
            dims = tuple(str(box.get(k,'')) for k in ('length','width','height'))+(str(number(box['weight'])),)
            key = (msku, fnsku, asin, q, dims, box.get('boxName'))
            g = grouped.setdefault(key, {'n':0,'box_ids':[],'item':item})
            g['n'] += n
            # A true ID only; never synthesize from list order.
            if box.get('boxId'): g['box_ids'].append(box['boxId'])
            totals[(msku,fnsku,asin)] += n*q; count += n
        if count != integer(label['boxQuantity']): raise ValueError('实际箱数与货件表头不一致')
        expected = defaultdict(int)
        for item in task['inboundPlanItemVOS']:
            expected[(item['msku'],item['fnsku'],item['asin'])] += integer(item['quantity'])
        # A plan can have multiple shipments. Only compare plan quantities when
        # this is the sole shipment; otherwise require shipment-specific totals.
        if len(task['shipmentDataList']) == 1:
            if dict(totals) != dict(expected): raise ValueError('实际装箱商品数量与任务不一致')
        else:
            expected = {(x['msku'],x['fnsku'],x['asin']):integer(x['quantity']) for x in entry.get('shipment_items',[])}
            if dict(totals) != expected: raise ValueError('多货件计划必须提供本货件明细核对数量')
        shipment_rows = []
        for (msku, fnsku, asin, q, dims, template), g in grouped.items():
            listing = one([x for x in entry['listings'] if x.get('store_id') == store_id and x.get('msku') == msku and x.get('fnsku') == fnsku and x.get('asin') == asin], '同店铺Listing')
            p = one([x for x in entry['products'] if str(x['id']) == str(listing.get('product_id'))], '本地产品ID')
            if not listing.get('local_sku') or p.get('sku') != listing['local_sku'] or g['item'].get('sku') != p['sku']:
                raise ValueError('装箱/Listing/本地产品SKU不一致或尚未配对')
            r = product_row(p,listing,country,store_id,(label.get('address') or {}).get('countryCode'))
            for column,key in [('货箱长度','外箱规格长'),('货箱宽度','外箱规格宽'),('货箱高度','外箱规格高')]:r[column]=r[key]
            r['图片']=r.get('主图')
            r['货件原始箱规']=json.dumps(dict(zip(('长','宽','高','重量'),dims)),ensure_ascii=False)
            r['单箱重量']=dims[3]
            r.update({'单箱重量单位':'kg','单箱数量(pcs)':q,
                      '表一.SKU':msku,'表一.FNSKU':fnsku,'商品名称':g['item'].get('title'),'ASIN':asin,
                      '原厂包装模板名称':template,'状况':g['item'].get('condition'),
                      '预处理类型':g['item'].get('prepType'),'每箱件数':q,'箱子总数':g['n'],'商品总数':q*g['n'],
                      '箱号':','.join(g['box_ids']),'工作流程名称':plan,'货件编号':sid,
                      '货件名称':label['shipmentName'],'配送地址':json.dumps(label.get('address'),ensure_ascii=False),
                      '箱子数量':count,'SKU 数量':len(totals),'商品数量':sum(totals.values()),
                      '关联状态':'已匹配','MCP店铺ID':str(store_id),'MCP产品ID':str(p['id']),
                      'MCP取数时间':snap['fetched_at'],'_image':None})
            image = (entry.get('images') or {}).get(str(p['id']))
            if image:
                if (entry.get('image_sources') or {}).get(str(p['id']))!=p.get('pic_url') or not p.get('pic_url'):
                    raise ValueError('图片必须从该本地产品pic_url下载，并在image_sources记录来源，不能使用货件或Listing图')
                r['_image'] = (path.parent / image).read_bytes()
            else:
                warnings.append(f'{sid}/{msku} 未提供本地主图文件，输出图片栏留空；产品URL仅保留在来源快照中')
            if not g['box_ids']: warnings.append(f'{sid}/{msku} 接口未提供真实箱号，箱号留空')
            rows.append(r); shipment_rows.append(r)
        data.append(shipment_rows)
    return cfg, data, rows, list(dict.fromkeys(warnings))
