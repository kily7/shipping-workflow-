# 发货流程 Skill

仓库包含可执行脚本和规则文档；真实业务输入及模板仅保留在本地，不随 Git 发布。将整个 shipping-workflow 文件夹复制到你的 skills 目录即可使用；本次交付位于项目目录，尚未改动全局 skills 目录。先安装依赖：

```powershell
python -m pip install -r scripts/requirements.txt
python scripts/run.py --config references/config.local.json --output outputs/本次发货
```

命令在 skill 文件夹内执行，示例配置的表一路径请替换为实际路径。每次选择新的输出目录。产品数据为本次快照，后续可替换 assets/产品关联信息表.xlsx 或在配置中指定 products 路径。

## 可复制提示词（括号内为默认值）

```text
请使用 shipping-workflow 制作发货资料，先输出关联宽表，再输出逐票货代表、订单申报和逐订单报关资料。
表一与表二均以 FNSKU 原始文本精确关联，区分大小写，不去除空格；不回退到 SKU/MSKU。
表一文件路径：
表二路径：（默认 skill/assets/产品关联信息表.xlsx）
每票匹配国家（有重复 FNSKU 时填写）：
Amazon Reference ID（按货件编号填写；默认空）：
目标仓库代码（按货件编号填写）：
合并订单组（逐组列货件编号；默认不合并）：
运费（按订单编号填写；无默认，缺失请提示并标为待填写）：

报送类型：（1）
报送时间：（生成当时北京时间，格式年月日时分00）
报送状态：（2）
订单类型：（W）
电商平台代码：（无）
电商平台名称：（无）
运杂费：（0）
币制：（502）
备注：（空）
计量单位：（007，保留前导零）
明细币制：（502）
明细备注：（空）
境内发货人：（从本地 defaults.local.json 读取；首次使用请填写企业代码及名称）
生产销售单位：（从本地 defaults.local.json 读取；首次使用请填写企业代码及名称）
出境关别：（3104 北仑海关）
境外收货人：（Amazon.com, Inc.）
监管方式：（9810）
贸易国：（美国）
抵运国：（美国）
成交方式：（C&F）
输出目录：
空白的默认字段采用括号内默认值，不复制模板示例值。匹配国家与贸易国/抵运国是不同参数，请分别填写。
同 HS 多单价取商品行算术平均值，合并订单多 HS 分行并递增序号。
```

## JSON 参数

`references/example-config.json` 提供脱敏配置骨架，复制为被忽略的 `references/config.local.json` 后填写。字段：

- shipments：表一路径列表。
- products：可选表二路径。
- match_country：货件编号到匹配国家的字典。
- amazon_reference_ids、warehouses：货件编号到 Reference ID、仓库的字典。
- merge_groups：例如 `[["FBAxxx", "FBAyyy"]]`；空列表不合并。
- freight：订单编号到运费数值的字典，0是有效运费；不能把未填当成0。
- report_time：可选14位报送时间，秒00；缺省为执行时间。
- defaults：以上默认字段的中文名称到新值的字典。未提供、null、空字符串沿用默认值；数字0会保留。

例如 `"defaults": {"贸易国": "加拿大", "抵运国": "加拿大"}` 可覆盖美国默认值。脚本不会根据匹配国家悄悄改国家。

## 输出和限制

输出关联宽表、每票货代表、每订单/合并组的订单申报、每订单报关资料，以及生成报告。缺少匹配或出现匹配冲突时仅输出宽表及需处理事项。缺失运费允许生成待补充资料。正式使用前检查生成报告并补齐运费/仓库。

货代总价按用户指定的单价×箱数；申报金额沿用货代总价，不能自动改为平均单价×数量。计算细节见 references/rules.md。

原始 xls 模板需另行在本地提供，输出为 xlsx；转换保留表名、单元格位置、合并及基础字体，不能保证旧模板全部边框/打印效果完全一致，正式发送前在 Excel/WPS 核对。脚本最多处理每订单9种 HS，异规格同 HS 聚合会停止并要求澄清。样例验证文件在项目 outputs/skill-validation-final。


## 本地敏感配置

企业默认信息存放于 `assets/defaults.local.json`，已被 Git 忽略。其内容为中文字段名到值的 JSON 对象，支持“境内发货人”“生产销售单位”。优先级：本次配置 defaults > 本地 defaults.local.json > 通用默认值。首次克隆需填入上述企业信息并补齐本地 Excel 数据和模板。提示词中的这两个字段默认读取本地配置；没有配置时必须填写。
