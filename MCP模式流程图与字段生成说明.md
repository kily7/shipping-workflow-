# MCP模式流程图与字段生成说明

依据：shipping-workflow-unified 当前脚本及2026-12-18更新规则。本文描述现有实现，不修改skill、不调用业务接口、不修改ERP资料。

## 1. 全流程图

```mermaid
flowchart TD
  A[用户输入：FBA货件编号列表<br/>货代、路线、运费单价<br/>可选：明确指定合并组] --> B[宿主通过Lingxing MCP取数<br/>help → search → action<br/>检查成功状态、取完分页]
  B --> C[店铺与国家目录<br/>核实店铺sid和目的国]
  C --> D[货件任务 fba_sta_task_list<br/>取得计划ID、内部货件ID、商品清单]
  D --> E[货件标签 sta_label_info<br/>取得货件名称、Reference ID<br/>目的仓、目的地地址、箱数]
  E --> F[装箱数据 sta_packing_info<br/>取得MSKU/FNSKU/ASIN<br/>每箱件数、箱数、实际箱重、真实箱号]
  F --> G[Listing erp_listing<br/>同店铺+MSKU精确查询<br/>核对FNSKU/ASIN，取得product_id/local_sku]
  G --> H[产品详情 products_detail<br/>按product_id取产品<br/>核对本地SKU、取得报关/清关/箱规/图片]
  H --> I[获准本机网络下载产品pic_url<br/>require_escalated，沿用系统代理<br/>验证图片后保存images及image_sources]
  I --> J[保存原始响应及snapshot.local.json<br/>记录本次取数时间]
  J --> K{离线适配校验通过？<br/>身份、箱数、件数、产品关联、单位}
  K -- 否 --> X[列出问题并停止后续制表<br/>不自动修改ERP或切换本地来源]
  K -- 是 --> L[规范化宽表行<br/>一行=同货件内相同商品及装箱规格的分组]
  L --> M{用户明确要求合并？}
  M -- 否 --> N[每票独立文件夹<br/>每票独立订单]
  M -- 是 --> O[指定同国家货件组成合并文件夹/订单<br/>未参与合并的货件仍逐票独立]
  N --> P[输出关联宽表.xlsx及数据来源.json]
  O --> P
  P --> Q[流程一：每票货代清单<br/>通用模板或华洋达模板]
  Q --> R[流程二：订单内按HS归并<br/>生成统一details明细及订单编号]
  R --> S[输出订单申报.xlsx<br/>数量、均价、总价、订单总金额]
  R --> T[流程三：直接复用同一details<br/>生成五表报关资料.xls]
  S --> U[核对数量、金额及编号一致性]
  T --> U
  U --> V[保护并核对原模板公式和格式<br/>输出validation.json和生成报告.json]
```

MCP接口取数由宿主执行；Python只读取本次快照，不直接调用MCP。以下接口名是当前skill采用的入口，实际执行时仍须通过help/search确认当次参数结构。

## 2. 三类核心业务资料怎样关联

```mermaid
flowchart LR
  A[货件任务/标签<br/>sid + inboundPlanId<br/>内部shipmentId与FBA编号] --> B[同票装箱明细<br/>MSKU + FNSKU + ASIN]
  B -->|同店铺sid + MSKU精确匹配<br/>并核对FNSKU、ASIN| C[Listing<br/>product_id + local_sku]
  C -->|product_id等于产品id<br/>local_sku等于产品sku| D[产品详情<br/>基础资料、箱规<br/>报关、清关、pic_url]
  B -->|货件商品sku也须等于产品sku| D
  B --> E[关联宽表]
  C --> E
  D --> E
```

这里的“货件表、Listing表、产品表”是MCP返回的业务数据集合，不要求先分别导出三张Excel。原始响应保存后，适配器直接关联生成宽表。

|数据集合|当前取数入口|关键内容|主要关联/校验字段|
|---|---|---|---|
|店铺与国家目录|customer_review_country_sellers|店铺、国家、真实sid|店铺及国家目录与目标货件核实|
|货件任务|fba_sta_task_list|sid、inboundPlanId、inboundPlanItemVOS、shipmentDataList|用户FBA编号对应shipmentConfirmationId；内部sh编号不能当FBA编号|
|货件标签|sta_label_info|shipmentName、amazonReferenceId、warehouseId、address、boxQuantity|同sid、同计划、同内部货件ID|
|实际装箱|sta_packing_info|shipmentPackingList、productList、total、quantityInBox、weight、boxId|同计划和内部货件ID；单票箱数和商品件数核对|
|Listing|erp_listing|store_id、msku、fnsku、asin、product_id、local_sku|同店铺MSKU精确匹配，并核对FNSKU和ASIN|
|产品详情|products_detail|id、sku、spec_info、product_declaration_list、product_clearance_list、pic_url|产品id=Listing.product_id；产品sku=Listing.local_sku=装箱商品sku|

## 3. 宽表的行和字段怎样生成

### 行粒度

同一货件内按MSKU、FNSKU、ASIN、每箱件数、原始装箱长宽高/重量和箱模板分组；相同分组合计箱数、保留真实箱号列表。它不是“一个货件一行”，也不保证“一种SKU始终一行”。

设每箱件数为Q、分组箱数为N，则该行商品总数=Q×N。整票箱数和整票商品数量作为表头信息重复出现在多行时，不能再次逐行累加。

### 货件与Listing字段

|宽表字段|来源/生成方式|
|---|---|
|货件编号|用户输入FBA编号，核对标签shipmentConfirmationId|
|货件名称|标签shipmentName|
|工作流程名称|任务inboundPlanId|
|配送地址|标签address，保留JSON|
|商品名称|装箱商品title|
|表一.SKU、表一.FNSKU、ASIN|装箱商品msku、fnsku、asin|
|每箱件数、单箱数量(pcs)|装箱商品quantityInBox|
|箱子总数|该分组各装箱记录total之和|
|商品总数|每箱件数×该分组箱子总数|
|箱子数量|整票实际箱数，与标签boxQuantity核对|
|SKU 数量|整票不同MSKU/FNSKU/ASIN组合数|
|商品数量|整票装箱商品件数合计，只作整票信息|
|箱号|接口真实boxId拼接；缺失留空并报告|
|原厂包装模板名称、状况、预处理类型|boxName、商品condition、prepType|
|MSKU、FNSKU|校验通过的Listing.msku、fnsku|
|状态、店铺、配送方式|Listing.status_text、seller_name、fulfillment_channel_type|
|亚马逊品牌、本地品牌、变体属性|Listing.seller_brand、product_brand_text、variant_text|
|国家|已通过店铺/目的地资料核实的国家名称|
|MCP店铺ID、MCP产品ID、MCP取数时间|任务sid、产品id、快照fetched_at|
|关联状态|通过唯一关联后填写“已匹配”|

Reference ID、目的仓和目的国代码由标签amazonReferenceId、warehouseId、address.countryCode补入运行配置，供货代表、订单编号和报关资料使用。Reference ID不是计划ID，也不是FBA编号。

### 产品基础、尺寸、重量与图片

|宽表字段|products_detail中的来源/生成方式|
|---|---|
|SKU、品名|sku、product_name|
|SPU、款名、属性|spu、spu_name、spu_attribute|
|产品类型|is_combo区分组合产品/普通产品|
|识别码、单位、产品材质|sku_identifier、unit、cg_product_material|
|品牌、采购成本(CNY)|brand_name、cg_price；采购成本不充当报关单价|
|单品规格长/宽/高/单位|spec_info.cg_product_length/width/height、cg_product_spec_unit|
|单品净重/单位|spec_info.cg_product_net_weight、cg_product_net_weight_unit|
|单品毛重/单位|选中的spec_info.spec_pack_list箱规内cg_product_gross_weight及单位|
|包装规格长/宽/高/单位|所选产品箱规cg_package_length/width/height、cg_package_spec_unit|
|外箱规格长/宽/高/单位|所选产品箱规cg_box_length/width/height、cg_box_spec_unit|
|货箱长度/宽度/高度|上述产品外箱规格长/宽/高的同值字段|
|主图、图片|从同一产品pic_url下载的图片，交付主图/图片栏不显示URL|
|单箱重量/单位|例外：来自该票实际装箱weight/weightUnit，按kg处理|
|货件原始箱规|货件原始长宽高及重量JSON，仅追溯，不覆盖产品尺寸|
|产品默认箱规|选中的产品箱规原始JSON|
|供应商名称、单价|supplier_list中与primary_supplier_id唯一匹配的供应商名称及price|
|供应商原始资料|完整supplier_list JSON|

产品箱规选择：有唯一is_default=1记录则使用，否则必须只有一条箱规；多条无法唯一确定则停止。产品外箱尺寸缺失或非正数、单位非cm时停止，不能使用货件或Listing尺寸填补。

图片来自产品pic_url。宿主调用exec_command时设置sandbox_permissions: "require_escalated"，在获准的本机网络环境沿用当前系统代理下载，不修改网络设置。图片保存到本次快照旁images/目录，确认下载成功、文件非空且可被图片库解码后，再填写images相对路径和image_sources产品原始URL映射；保存快照后才运行制表。两者必须对应同一产品。缺少下载图片时交付图片栏留空并报告未嵌图，URL仅保存在来源快照，不把Listing图当产品图。

### 产品报关与清关字段

|宽表字段|产品资料字段路径|
|---|---|
|中文报关名、英文报关名|product_declaration_list.customs_export_name、customs_import_name|
|报关HSCODE|product_declaration_list.customs_declaration_hs_code，按文本保留|
|原产国(地区)、境内货源地|product_declaration_list.customs_declaration_origin_produce、customs_declaration_inlands_source|
|成交单位、第一法定单位、转换率|product_declaration_list.customs_declaration_unit、customs_declaration_first_unit、customs_declaration_first_unit_rate|
|生产销售企业名称/代码|product_declaration_list.production_and_sales_enterprise_name/code|
|唯一/默认报关单价及币种|product_declaration_list.customs_import_price_list中适用记录的customs_import_price、customs_import_price_currency|
|中文/英文材质|product_clearance_list.customs_clearance_material、customs_clearance_en_material|
|中文/英文用途|product_clearance_list.customs_clearance_usage、customs_clearance_en_usage|
|品牌类型、出口享惠情况、内部编码、报关型号|product_clearance_list.customs_clearance_brand_type_text、customs_clearance_preferential_text、customs_clearance_internal_code、customs_clearance_product_pattern|
|默认清关HS/单价/币种/税率/备注|product_clearance_list.customs_clearance_hs_code、customs_clearance_price、customs_clearance_price_currency、customs_clearance_tax_rate、customs_clearance_remark|

报关单价选择优先级：同店铺sid适用记录 → 无店铺限定且同目的国记录 → 唯一默认记录。选中层级必须唯一；存在无法核实的平台限定时停止。目前下游按USD处理，非USD不自动换汇。未返回的其他保留字段留空，不编造为0。

## 4. 流程一：货代清单字段生成

```mermaid
flowchart LR
  A[宽表：商品和货件行] --> B[按货件编号分组]
  C[标签：Reference ID/目的仓/国家] --> B
  D[用户：货代/路线<br/>企业默认配置] --> B
  B --> E{货代是否华洋达？}
  E -- 否 --> F[通用货代27列模板]
  E -- 是 --> G[华洋达原模板<br/>保留辅助表与公式]
  F --> H[每票货件名称.xlsx]
  G --> H
```

|目标字段|生成规则|
|---|---|
|Shipment ID、Amazon Reference ID|货件编号、标签amazonReferenceId|
|CTN件数|该明细行箱子总数N|
|中文/英文品名|品名、英文报关名|
|材质、用途、HS、品牌|宽表对应产品资料字段|
|总数量(单箱)|每箱件数Q|
|Unit Value单价|适用报关单价P|
|Total amount总价|P×N（当前货代表既定口径）|
|货箱长/宽/高|产品外箱尺寸L/W/H，cm|
|毛重/箱|实际装箱单箱重量G，kg|
|总体积CBM|L×W×H×N÷1,000,000|
|总净重|产品单品毛重×N（当前既定口径）|
|总毛重|G×N|
|产品图片上传|仅嵌入产品图片，不填写URL或超链接|
|SKU|Listing.MSKU|
|其他未映射列|空白，不带入样例数据|

华洋达额外表头：客户编码默认HXGJ0；订单号码=FBA货件编号；FBA仓库=同票目的仓/已核实配置；收件国家=模板国家目录中的两字母代码；指定路线在渠道表中唯一匹配；报关方式默认报关、清关方式默认包税、交货仓库默认宁波仓；总件数=本票各明细箱数之和。商品行从第18行填写，并沿用模板第18行样式。

## 5. 流程二：订单申报字段生成

```mermaid
flowchart TD
  A[该订单包含的全部宽表行] --> B[按报关HSCODE分组<br/>保留首次出现顺序]
  B --> C[每个HS生成一条details<br/>来源商品列表、件数、均价、总价]
  C --> D[数量=该HS商品总数之和]
  C --> E[单价=该HS原商品行报关单价算术平均]
  D --> F[该HS总价=单价×数量]
  E --> F
  F --> G[订单总金额=各HS总价之和]
  C --> H[B2B订单导入模板<br/>订单导入模板表第4行起]
  G --> H
  C --> I[同一details直接交给流程三<br/>不按原始SKU重新拆行]
```

|订单申报字段|生成规则|
|---|---|
|报送类型/状态、订单类型|默认1/2、W，可依配置覆盖|
|报送时间|北京时间YYYYMMDDHHMM00，或合法report_time配置|
|未合并订单编号|目的国两字母代码-FBA货件编号-订单商品总数量，如US-FBA123-150|
|明确合并订单编号|HX-北京时间年月日-独立货件票数；同日同票数冲突时停止|
|电商平台代码/名称|默认“无”|
|商品金额|订单各HS总价之和；订单每行重复，不可再次求和|
|运杂费/币制/备注|默认0/502/空，可依配置覆盖|
|序号|每个订单从1自增|
|企业商品货号|当前使用该HS编码，文本保留前导零|
|企业商品名称|该HS的中文报关名；名称冲突须确认|
|计量单位/明细币制|默认007/502，作为文本保留|
|数量|该HS所有来源行商品总数之和，单位口径是商品件数|
|单价|该HS原商品行报关单价算术平均，不按销量加权|
|总价|该HS单价×该HS数量，不累计货代金额|
|明细备注|默认空|

订单编号末尾数量=该订单宽表各行“商品总数”之和，不是箱数，也不是重复整票表头“商品数量”的累加。

## 6. 流程三：五张报关表字段生成与联动

```mermaid
flowchart TD
  A[流程二同一details<br/>行数/顺序/HS/名称/单价/总价] --> B[补充该申报行来源商品的<br/>箱数/毛重/净重/总体积/英文名]
  B --> C{同HS装箱率/尺寸/重量一致<br/>英文名称明确且不超过6条？}
  C -- 否 --> X[停止并列出待确认项]
  C -- 是 --> D[出口合同<br/>订单号、日期、英文名、箱数、金额、港口]
  D --> E[发票<br/>保留并重算原公式]
  D --> F[装箱单<br/>保持原公式，填写实际毛重和总体积]
  F --> G[新版报关单<br/>D12引用装箱单E30<br/>配合企业默认信息及同一申报明细]
  D --> G
  H[申报要素<br/>保留模板内容] --> I[完整五表原生xls]
  E --> I
  F --> I
  G --> I
  I --> J[Excel原生重算并核对<br/>五表/公式/件数/净毛重/金额]
```

|表单/字段|来源和填写规则|
|---|---|
|出口合同I3 NO|流程二同一个订单编号|
|出口合同I4 Date|生成当天北京时间日期，保留原日期格式|
|出口合同A18:A23 Description|申报行对应英文品名，缺省用英文报关名；多个英文名不一致须确认|
|出口合同F18:F23 Quantity|该申报行所有来源商品箱数之和|
|出口合同H18:H23 Unit Price|保留模板“金额÷箱数”公式；与订单按商品件数计算的单价可能不同|
|出口合同I18:I23 Amount|流程二对应申报行总价|
|出口合同D27 Loading port & Destination|出境关别与抵运国转换成模板英文格式，如From NINGBO,China To Canada by Sea|
|发票全部|保留公式及格式；新增明细复制模板公式/格式|
|装箱单I列G.W.|该申报行实际总毛重；原公式结果一致则保留，不一致才按指定输入格更新|
|装箱单E30 TOTAL GROSS WEIGHT|原公式=I24，保持不变|
|装箱单E31 TOTAL MEASUREMENT|总立方=各来源行产品外箱长×宽×高×箱数÷1,000,000之和，单位CBM|
|新版报关单A4/C4/A6/A8/C8/L10/H12|境内发货人/出境关别/境外收货人/生产销售单位/监管方式/离境口岸/成交方式，取本次defaults及本地企业默认配置|
|新版报关单A10|流程二同一订单编号|
|新版报关单C10/F10/J10|贸易国/运抵国/指运港均取同一目的国|
|新版报关单A12/C6/F8|包装纸箱/运输水路/征免性质一般征税（101）|
|新版报关单C12/D12/F12|件数/总毛重/净重保留模板公式并核对；D12原公式=装箱单!E30不变|
|新版报关单J12|用户运费单价×订单总毛重|
|新版报关单A15|亚马逊仓库、箱数、订单号组成唛码备注|
|新版报关单A16/D16|是否退税默认是；退税总额=订单总价，保留合同总额引用公式|
|新版报关单A18起|项号从1递增，明细数等于订单申报行数|
|新版报关单B/C列|对应订单申报的企业商品货号/名称，当前为HS/中文报关名|
|新版报关单E/F列|数量=箱数；单位=个（用户指定口径）|
|新版报关单H列|对应订单申报单价/总价，币制USD|
|新版报关单J/L/M/N列|原产国中国/最终目的国同运抵国/货源地金华/照章征税|
|申报要素全部|模板内容保持原样，不推测或自动重新生成|

必须区分：订单申报数量按商品件数；出口合同及新版报关单的指定数量栏按箱数。两者遵循现有用户规则，不能在流程图中合并成一个数量口径。

当前模板净重公式包含固定每箱6kg等假设；实际数据与其不一致时校验会停止，不擅自修改模板公式。原有五张表及其格式/公式通过桌面Excel原生保存保留，不转成重建的xlsx。明细超过6条需先扩展模板或明确拆单。

## 7. 输出目录与文件

未指定合并：

```text
输出父目录/
├─货件A名称/
│  ├─关联宽表.xlsx
│  ├─货件A名称.xlsx                 # 本票货代清单
│  ├─货件A名称-订单申报.xlsx
│  ├─US-FBA货件A-商品总数量.xls     # 含完整五张报关表
│  ├─US-FBA货件A-商品总数量.xls.validation.json
│  ├─数据来源.json
│  └─生成报告.json
└─货件B名称/
   └─同样的本票独立文件集合
```

明确合并A+B：文件夹名为“货件A名称+货件B名称”；一份组内宽表、A和B各一份货代表、一份合并订单申报、一份合并报关五表及其核对报告。未参加合并的货件另建文件夹。同名文件夹自动加序号，不覆盖旧结果。

原始MCP响应、快照及下载图片存于本次work任务目录；交付目录的数据来源.json记录快照路径，宽表记录产品/店铺ID及取数时间。生成报告和validation用于区分警告与实际核对结果。

## 8. 贯穿示例

假设美国货件FBA123：两条商品行同一HS，第一行10箱×10件=100件、报关单价2美元；第二行5箱×10件=50件、报关单价4美元。尺寸、装箱率及重量满足同HS报关一致性要求。

|阶段|结果|
|---|---|
|关联宽表|2条来源商品行，总箱数15，总商品件数150|
|货代清单|2条明细，金额分别2×10=20、4×5=20美元|
|订单编号|US-FBA123-150|
|订单申报|同HS归并1条：数量150，单价(2+4)÷2=3，总价3×150=450美元|
|报关五表|按这1条订单申报明细生成，而不是按2条宽表行生成|
|合同|NO=US-FBA123-150，箱数15，金额450，合同单价由原公式450÷15=30计算|
|新版报关单|对应行数量15箱的指定口径、单位个，单价3、总价450、USD|

此例用于展示现有不同数量和金额口径；实际能否生成还取决于模板公式、企业信息及所有必要校验是否通过。
