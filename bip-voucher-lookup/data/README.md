# 本地快照目录

公开源码版不提供业务数据。首次运行前，请在有授权的正式或测试环境生成快照。

完整命令、只读连接准备、导出、重建及验收步骤见
[bip-config-export/references/REFRESH-FROM-PROD.md](../../bip-config-export/references/REFRESH-FROM-PROD.md)。

在同级 `bip-config-export` 目录内，先按教程导出配置和补充字典，再执行：

```bash
python3 scripts/build_voucher_snapshot.py \
  --source <导出日期目录> --env test --label 测试库 \
  --destination ../bip-voucher-lookup
```

正式库使用 `--env prod --label 正式库`。脚本会在本目录生成
`snapshot.sqlite3` 和 `manifest.json`；查询时通过 SQLite 只读模式打开快照。

快照、来源清单、导出 CSV、查询结果、连接文件和内部 ZIP 必须保留本地，不能提交到公开仓库。
`.gitignore` 只允许本目录的本说明文件被跟踪；不要用 `git add -f` 绕过忽略规则。
