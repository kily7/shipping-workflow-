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
输出父目录：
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
输出父目录：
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

所有结果在输出父目录下新建货件名称文件夹，同名自动编号。两种模式均输出数据来源记录和生成报告；同样业务数据应产生相同的下游计算结果。文件模式用本地产品字段；MCP用本票实际装箱尺寸重量，并保留默认箱规供追溯。两种来源的差异不改变金额、净毛重和HS计算口径。

原有货代、B2B、报关及华洋达模板均保留。华洋达公式和商品行格式保持原规则，使用支持XLOOKUP的Excel/WPS重算；旧xls报关模板转换后须检查打印布局。非cm/kg单位和非USD报关价格需先明确转换口径。

MCP混装箱当前停止处理；接口缺箱号时留空报告，不按顺序伪造。图片须保存到本地并映射快照才能嵌入，下载失败报告并保留URL。具体规则见 [字段与口径](references/rules.md)。

本融合版独立维护，不修改原shipping-workflow及shipping-workflow-lingxing。业务数据、企业配置、模板、快照和图片仅在本地使用。
