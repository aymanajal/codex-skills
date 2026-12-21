# 更新离线快照

离线包本身不连接数据库。快照由 `bip-config-export` 用只读 SELECT 重建，连接文件、导出的 CSV 和重建脚本都不会放进分享包。

负责人操作：
1. 在内部电脑准备正式库只读账号和达梦 JDBC 驱动。
2. 用 `bip-config-export` 导出 `classdefine` 和 `vouchertpl`。
3. 生成在线基准查询结果。
4. 运行 `build_voucher_snapshot.py` 重建 `data/snapshot.sqlite3`。
5. 运行 `validate_voucher_lookup.py` 做断网查询、在线结果逐列对比和敏感信息扫描，再生成 zip。

公开源码版不附带快照，首次使用也需要执行上述步骤。完整命令、每一步的检查点、失败处理见 [bip-config-export/references/REFRESH-FROM-PROD.md](../bip-config-export/references/REFRESH-FROM-PROD.md)，数据目录说明见 [data/README.md](data/README.md)。

普通使用者不需要、也不应取得数据库账号。发现快照过期时，把“正式环境、期望快照日期、要核对的账簿/单据/科目”发给 BIP 开发助手，由它重新生成内部包。
