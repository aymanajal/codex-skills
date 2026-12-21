# BIP 凭证配置离线查询：同事上手

这是一个本地查询工具，用来回答“想走某个会计科目，选哪种单据、字段怎么填”，也能把单据的记账模板整理成表。不需要 AI；准备好本地快照后，查询不需要访问其他系统。

**公开版只有源码，不包含快照或业务数据。** 先阅读 [data/README.md](data/README.md)，在授权环境生成本地快照。来源、日期和各表行数从本地 `data/manifest.json` 读取，验收方法见 [references/VALIDATION.md](references/VALIDATION.md)。

## 三步上手

1. 将整个 `bip-voucher-lookup` 文件夹复制到本机，按 [刷新教程](../bip-config-export/references/REFRESH-FROM-PROD.md) 生成 `data/snapshot.sqlite3` 和来源清单。电脑需要 Python 3.9 及以上，基础查询不需要第三方依赖。
2. 打开终端或 PowerShell，进入解压后的文件夹，运行 `python3 scripts/lookup.py books` 选择账簿。Windows 使用 `py -3 scripts/lookup.py books`。必须由自己确认账簿，不会自动选 `0002`。
3. 按下面的例子查询。终端显示前几条；完整 CSV 和 Markdown 在终端提示的输出目录，用 Excel 或文本编辑器打开即可。

## 三个例子

以下仅展示用法，编码和名称应替换为本地快照中的值，**不要把示例当作已验证配置**。macOS 如下；Windows 把 `python3` 替换为 `py -3`，Windows 尚需实机验证。

```bash
python3 scripts/lookup.py by-account 220502 --book 0002 --billtype F3-Cxx-WL-201 --out "./查询结果/220502"
python3 scripts/lookup.py by-billtype "物流业务付款单" --book 0002 --viewcode AP_WLKM --out "./查询结果/物流付款"
python3 scripts/lookup.py template "日常费用报销单" --book 0002 --out "./查询结果/日常报销模板"
```

第一个例子按科目反查，第二个按单据和分类正查，第三个生成业务版 Markdown、CSV。若存在父类型继承，结果会标明来源；电脑上已有 `openpyxl` 时额外生成 Excel 文件，未安装不会报错。

科目可以直接写中文名称，如 `by-account "水费" --book 0002 --category 264`。名称可能命中多个编码，须看科目编码和账簿；`--category 264` 表示 264X 报销类别。查询其他应收押金、220301、水费的详细示例见 `references/examples.md`。

## 看结果要注意什么

先看单据、账簿及“继承说明”，再按 `组合标识` 把同一组合的多个因素合起来看。不同组合不能互相拼选。`取值` 是业务档案编码；`取值pk` 是内部标识。`分录` 是数据库行号，不能直接当作页面行号。

结果里的“同编码当前账簿候选”只是候选关系。金额必要条件来自公式文字分析，选择 `N` 不代表金额一定非零。`template.csv` 每条分录一行；全部对照组合在 `trace.csv`，完整原公式在 `entries.csv`。看不懂的公式会标“未解析”，不会替业务编造解释。

如果提示找不到，工具会先检查父类型；没有结果也不能排除复杂动态公式。工具只读本地快照，更新方式见 `REFRESH.md`。包内含组织名称、账簿、科目和配置公式，分享前请确认接收人有权查看这些内部配置。

## 负责人更新快照

普通查询使用者不需要数据库账号。负责人如需从正式或测试库更新，使用同仓库技能 `bip-config-export`：它只读导出配置，重建 SQLite 快照，并用断网沙箱和在线 trace 逐列验收。完整命令见 [刷新教程](../bip-config-export/references/REFRESH-FROM-PROD.md)。

公开 GitHub 只能上传脚本和文档，不能上传：`data/snapshot.sqlite3`、任何导出 CSV/manifest、连接文件、查询结果或账号密码。项目组内部的 zip 可以带快照，由负责人自行发送。

> 来源和快照日期以本机 manifest 为准；这是配置关联不是已生成的凭证；金额条件为公式文字翻译；运行时账簿覆盖和模板选择未验证；动态公式未解析时反查不能保证穷尽；上线前需用实际单据出一张凭证核对。
