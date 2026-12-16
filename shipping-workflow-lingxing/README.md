# 发货流程 Skill

通过 Lingxing MCP 读取货件、Listing和本地产品数据，生成关联宽表、逐票货代表、订单申报及逐订单报关资料。取数细节和快照格式见 [lingxing-source.md](references/lingxing-source.md)，计算规则见 [rules.md](references/rules.md)。

## 可复制提示词

```text
请使用 shipping-workflow-lingxing 和 Lingxing MCP 制作本次发货资料。
货件编号：（可多票）
店铺：（同号或多候选时用于确认）
指定货代：（必填）
指定路线：（必填，共用或按货件填写）
运费单价：（必填，每千克，0有效）
合并订单组：（默认不合并；需要时逐组列货件编号）
输出父目录：

请实时查询每票货件的国家、Amazon Reference ID、目的仓、实际装箱，
并关联同店铺Listing及本地产品详情，保存本次取数快照。
缺失信息集中列出；关键数据缺失或冲突时暂停，不改用旧产品表。
先生成关联宽表，再按现有规则生成其他表；不提交或上传。
企业信息使用本地默认配置，其余报关默认参数沿用skill。
```

不再要求表一/表二路径。国家、Reference ID、目的仓能从同票接口取得时不重复询问；用户提供值与接口不一致时暂停核实。货代、路线、运费单价仍需明确提供。

## 执行方式

宿主模型先使用连接器获取数据并保存快照；Python脚本本身不能发起MCP工具调用。取数失败应报告，不能只填写货件编号就声称完成实时取数。

```powershell
python -m pip install -r scripts/requirements.txt
python scripts/run.py --config references/config.local.json --output outputs/本次发货
```

命令在skill目录执行。复制 example-config.json 后填写本次参数：

- source：默认 lingxing。
- shipment_ids：本次货件编号列表。
- mcp_snapshot：宿主本次取数后保存的快照路径，建议绝对路径。
- forwarder、route/routes、freight_unit_price：用户给出的货代、路线和运费单价。
- match_country、amazon_reference_ids、warehouses：可省略，由快照补齐；明确覆盖值须与MCP一致。
- merge_groups：用户明确指定的合并组，默认空列表。
- defaults：中文字段名到覆盖值的对象；report_time可选，14位、秒00。

本地仍需提供 assets/templates/ 下原有业务模板。企业默认信息保存在 assets/defaults.local.json（不纳入Git）；本次defaults优先。境内发货人、生产销售单位缺失时需补充。

## 输出及检查

输出父目录下自动创建货件名称文件夹，存放宽表、货代表、订单申报、报关资料、数据来源记录和生成报告。同名目录自动编号。数据来源记录指出快照路径和缺图/缺箱号等事项。

实际箱规优先，产品默认箱规另存；多规格不平均，混装箱当前停止。MCP缺少真实箱号时留空报告，不拼接模拟箱号。产品URL必须先保存本地主图并映射入快照才能嵌图，未下载会报告并保留URL。

金额、HS归并、净重和运费算法保持原规则。华洋达保留原公式和商品行格式，需Excel/WPS重算；旧xls报关模板转换保留基本版式，正式发送前检查打印布局。

## 旧文件兼容模式

只有明确要求旧文件方式时配置 source: files，再提供 shipments: [表一路径] 和可选 products: 表二路径。缺省旧表二为 assets/产品关联信息表.xlsx。该模式按FNSKU原始文本精确匹配，不回退到MSKU。旧文件配置必须补source字段，不能作为MCP失败的自动兜底。

## 需求维护

本skill独立维护，需求文档为references/发货流程自动化实现.md，不回写原skill或项目根目录旧文档。MCP入口规则优先；旧文件入口及原有计算规则保留。真实数据、快照、图片、模板、企业信息和输出仅存本地，不纳入Git。
