## 2026-12-18 更新规则（优先于历史描述）

1. 宽表的外箱规格长/宽/高及货箱长度/宽度/高度、图片/主图，必须来自产品资料。本地模式读取本地产品关联表及其中图片；MCP模式读取products_detail的产品默认/唯一箱规spec_info.spec_pack_list中cg_box_length/cg_box_width/cg_box_height及单位，图片从同产品pic_url下载。禁止使用货件或Listing的尺寸、图片填补；产品资料缺尺寸时报错，缺图报告。货件只提供数量/箱数等信息，实际箱重仍沿现有规则，不受本次尺寸来源变更影响。
2. 未明确merge_groups时，多货件逐票生成多个文件夹，每个文件夹各有本票宽表、货代表、订单申报、报关资料和报告。明确合并的货件共用组文件夹，其余货件单独建目录。返回多个目录路径，不再默认用+把全部货件放进一个任务目录。
3. 未合并订单编号=目的地大写两字母代码-货件编号-订单商品总数量，例如US-FBA123-150。总数量是该订单各商品行商品总数之和，不是箱数，不累计重复的整票表头数量。代码可从MCP同票目的地countryCode取得，或本地match_country映射；未知国家需填写destination_codes（货件编号到代码），不能猜缩写。英国用GB。明确合并订单沿既有HX-日期-票数规则；同日同票数合并组冲突时暂停。流程二订单编号、流程三出口合同I3（NO）、报关合同号及相关文件名均引用同一订单编号。

# 发货流程融合版

一个skill，两种数据来源，共用关联宽表、货代表、订单申报和报关资料生成流程。原有本地产品表和用户上传货件表完整保留，同时支持Lingxing MCP取数。

## 模式选择

|模式|source|货件来源|产品来源|其他输入|
|---|---|---|---|---|
|本地表格|files|用户本次上传XLSX/CSV|默认assets/产品关联信息表.xlsx，可由products覆盖|货代、国家、Reference ID、路线、运费单价|
|MCP|lingxing|MCP任务、标签和实际装箱|同店铺Listing＋产品详情|货件编号、货代、路线、运费单价；国家/Reference ID/目的仓从接口读取|

source明确时以选择为准。不填source且只提供shipments时继续使用本地模式，兼容原配置；只提供shipment_ids或mcp_snapshot时使用MCP。两类输入同时存在且未指定source时暂停确认；无输入时提示选择。两种模式不会因失败而自动切换或拼接数据。

## 本地模式提示词

```text
请使用 shipping-workflow-unified 制作发货资料。
数据来源：本地表格
货件表路径：（本次上传，可多票）
产品关联表：（默认skill/assets/产品关联信息表.xlsx，可指定更新表）
指定货代：
每票国家：（货件编号→国家）
每票Amazon Reference ID：
指定路线：（共用或逐票）
目标仓库：（可按原规则从货件名称确定）
运费单价：（每千克，0有效）
合并订单组：（默认不合并）
输出父目录：（可不填，不填生成的文件会在默认的文件夹下）
先按FNSKU原文精确关联生成宽表，再生成其他表。企业信息和报关默认值沿用skill配置。
```

## MCP模式提示词

```text
请使用 shipping-workflow-unified 制作发货资料。
数据来源：Lingxing MCP
货件编号：（可多票）
店铺：（需要消歧时填写）
指定货代：
指定路线：（共用或逐票）
运费单价：（每千克，0有效）
合并订单组：（默认不合并）
输出父目录：（可不填，不填生成的文件会在默认的文件夹下）
通过MCP获取货件、实际装箱、Listing和产品详情，自动读取国家、Reference ID和目的仓。
保存本次快照，关联生成宽表后进入相同制表流程；关键资料缺失或冲突时报告，不切换旧表。
```

## 命令和配置

```powershell
python -m pip install -r scripts/requirements.txt
python scripts/run.py --config 本次参数.json --output 输出父目录
```

命令在skill目录执行。复制 [本地示例](references/example-config.json) 或 [MCP示例](references/example-config-mcp.json)，填写本次实际数据，保存为config.local.json等本地文件。

- 本地：source=files，shipments为货件表路径列表，products可选。表二缺省读取本skill内置产品关联表。
- MCP：source=lingxing，shipment_ids为货件编号列表，mcp_snapshot为宿主本次取数后的快照路径。具体调用见 [MCP说明](references/lingxing-source.md)；Python本身不能调用MCP。
- 共用：forwarder、route/routes、freight_unit_price、merge_groups、defaults和可选report_time。defaults本次覆盖优先，其次assets/defaults.local.json，再用通用默认值；境内发货人和生产销售单位无值时须补充。
- 国家、Reference ID、仓库通过match_country、amazon_reference_ids、warehouses按货件配置。本地模式自行提供；MCP自动补齐，明确提供值与接口冲突时暂停核实。

## 输出和限制

所有结果在输出父目录下新建货件名称文件夹，同名自动编号。两种模式均输出数据来源记录和生成报告；同样业务数据应产生相同的下游计算结果。文件模式用本地产品字段；MCP外箱尺寸用产品箱规，箱重用本票实际箱重，货件原始箱规另存供追溯。两种来源的差异不改变金额、净毛重和HS计算口径。

原有货代、B2B、报关及华洋达模板均保留。华洋达公式和商品行格式保持原规则，使用支持XLOOKUP的Excel/WPS重算；流程三使用本机桌面Excel原生保存订单编号.xls，保留五表及版式；需要Windows和Excel COM。非cm/kg单位和非USD报关价格需先明确转换口径。

MCP混装箱当前停止处理；接口缺箱号时留空报告，不按顺序伪造。图片下载须通过exec_command设置sandbox_permissions: "require_escalated"，在获准的本机网络环境沿用当前系统代理执行，无需修改网络设置。下载并验证成功后保存到本次快照旁images/目录，填写images和image_sources，再生成宽表和货代表；获准环境仍失败时报告缺图、交付图片栏留空，不能声称已嵌图。详见[MCP主图下载步骤](references/lingxing-source.md#主图下载执行环境)。具体规则见 [字段与口径](references/rules.md)。

本融合版独立维护，不修改原shipping-workflow及shipping-workflow-lingxing。业务数据、企业配置、模板、快照和图片仅在本地使用。

新版流程三规则见 [五表报关填写规则](references/customs-form.md)。按最终更正：装箱单E31填总立方（总体积，CBM），E30和新版报关单D12原公式不变。新模板已替换本地旧参考文件。

流程三行数更正：以订单申报的信息行数、归并粒度和顺序为准，复用同一明细列表，不按货件原始商品行扩展。合同、发票、装箱单同步保持相同行数；最多6条限制针对订单申报行数。

流程二总价口径（2026-12-17）：每HS行总价=该行单价×数量；单价仍取原商品行算术均值，数量为商品总数之和。订单总金额汇总各HS行新总价，流程三金额及退税总额同步引用。流程一货代金额仍沿用单价×箱数。

MCP图片展示规则：交付宽表的主图/图片栏和货代表的图片栏只嵌入图片，不填写URL或超链接；缺少可用图片时留空并报告。产品pic_url及image_sources仅保留在来源快照中用于下载与来源校验，不展示在交付表格中。
