# Shipping Workflow

发货流程 Skill：关联发货数据和产品资料，生成货代清单、订单申报和报关资料。

使用说明和提示词见 [shipping-workflow/README.md](shipping-workflow/README.md)，核心说明见 [SKILL.md](shipping-workflow/SKILL.md)。

## 本地准备

1. 安装 Python 3.10+，运行 `python -m pip install -r shipping-workflow/scripts/requirements.txt`。
2. 在 skill 的 `assets/` 中提供 `产品关联信息表.xlsx`；在 `assets/templates/` 中提供 `货代清单模板.xlsx`、`B2B订单导入模板.xlsx`、`报关资料参考.xls`。也可在配置中通过 products、forwarder_template、customs_template 指定路径；B2B模板使用固定相对路径。
3. 复制 `references/example-config.json` 为 `references/config.local.json`，填写实际路径、企业和货件参数。企业默认值也可放入 `assets/defaults.local.json`。
4. 从 skill 目录运行 `python scripts/run.py --config references/config.local.json --output outputs/本次发货`。

## 隐私范围

真实产品表、发货记录、模板中的历史业务内容、企业默认配置、输出、原始需求和带数据的压缩包均仅留本地，由 `.gitignore` 排除。克隆仓库不会取得这些文件，需通过适当方式另行提供。忽略规则不加密文件，也不保护另外发送的旧压缩包。

## 需求维护

后续 skill 更新以 [发货流程自动化实现.md](发货流程自动化实现.md) 为需求基准：先更新此文档，再同步 skill 说明、规则、代码、测试和分发包。文档已脱敏并纳入 Git，真实业务资料仍仅保存在本地。

华洋达支持：本地模板使用 `shipping-workflow/assets/templates/华洋达模板.xlsx`，设置 `forwarder: 华洋达` 并提供 `route`，其余规则和默认字段见需求基准的华洋达章节。原模板公式和格式保留，打开Excel/WPS重算。

每次生成时在输出父目录中新建以货件名称命名的文件夹，全部结果统一保存在其中；同名自动加序号，不覆盖旧结果。
