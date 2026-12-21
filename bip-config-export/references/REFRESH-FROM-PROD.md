# 从正式库取数并重建离线快照

适用场景：正式环境配置有更新，需要重新生成给同事用的 `bip-voucher-lookup` 离线包。也适用于用库里的最新数据重新跟踪某个科目。

全程只读。所有命令都在 `bip-config-export` 目录下执行。第一次做先完成 [SETUP.md](SETUP.md)。

```bash
cd <skills目录>/bip-config-export
```

下文把导出目录记为 `EXP`，即 `<导出根目录>/prod/<YYYYMMDD>`，第 2 步结束时工具会打印。

## 总览

| 步 | 做什么 | 耗时（测试库实测量级） |
|---|---|---|
| 1 | 配置正式库只读连接 | 一次性 |
| 2 | 导出四类配置 | 约 5 到 8 分钟 |
| 3 | 和旧快照对比（可选） | 几秒 |
| 4 | 生成在线基准 trace | 每条 20 到 60 秒 |
| 5 | 重建离线 SQLite 快照 | 几分钟 |
| 6 | 验收并打包 | 几分钟 |
| 7 | 分发和记录 | — |

## 1. 配置正式库只读连接

在 `~/.config/bip/db.prod.env` 里填正式库的主机、端口、只读账号和密码（格式见 SETUP.md）。正式库可能需要堆垒机或 VPN，先确认本机网络能连上。先用最小的类型试一次：

```bash
python3 scripts/bip_config_export.py export --env prod --type mtappctrl
```

成功后再做全量。审计上有要求时，先给 DBA 看 `sql/` 目录，里面全部是 SELECT。

## 2. 导出配置

```bash
python3 scripts/bip_config_export.py export --env prod --type all
```

- 会依次导出 `vochange`、`classdefine`、`mtappctrl`、`vouchertpl`。
- 离线快照只需要 `classdefine` 和 `vouchertpl`；如果只想重建离线包，分别运行 `--type classdefine` 和 `--type vouchertpl`，两个类型必须在同一天的同一个目录里。
- `vouchertpl` 的 NC Cloud 页面字段查询可能较慢。执行期间终端会持续打印进度，不要中断。
- 超时保护：单条 SQL 180 秒、Python 侧 240 秒。正式库数据量比测试库大时可能超时，超时后分类型或加 `--group` 过滤再试。
- 同一天重复导出会覆盖当天目录。想保留当天基线先复制一份，或用 `--out-root` 指到其他目录。
- 完成后检查每个类型目录里的 `manifest.json`：`env` 应为 `prod`，各文件行数不为 0。

导出的 CSV 里有组织、科目、客商等业务数据，只留本机，不要发给别人。

## 3. 和旧快照对比（可选，强烈建议）

```bash
python3 scripts/bip_config_export.py diff <旧导出目录> EXP
```

- 结果在 `EXP/diff_vs_*/changes.csv` 和 `summary.json`。
- 重点看 `classdefine`（对照表取值、影响因素变了没）和 `vouchertpl`（模板分录、公式变了没）。业务结论的变化基本都源于这两类。
- 按业务键对比并忽略 `PK_*`/`RAW_*`/`TS`，所以只显示真正的配置变化。
- 正式库和测试库不同并不异常，直接说明“正式库已经走在前面”或“测试库有未上线的调整”。

## 4. 生成在线基准 trace

验收时要把“离线包的查询结果”和“在线 trace 的结果”逐列对比，两边必须基于同一批导出。先生成 5 个基准，目录名必须原样使用，验收脚本按这些名字查找：

```bash
T=EXP/trace
python3 scripts/bip_config_export.py trace --snapshot EXP --billtype F3-Cxx-WL-201 --out $T/forward-F3
python3 scripts/bip_config_export.py trace --snapshot EXP --billtype F3-Cxx-WL-201 --viewcode AP_WLKM --account 220502 --out $T/validation-220502
python3 scripts/bip_config_export.py trace --snapshot EXP --account 220502 --out $T/reverse-220502
python3 scripts/bip_config_export.py trace --snapshot EXP --account 220301 --out $T/reverse-220301
python3 scripts/bip_config_export.py trace --snapshot EXP --account-name 应收押金 --out $T/reverse-yingshouyajin
python3 scripts/bip_config_export.py trace --snapshot EXP --account-name 水费 --out $T/reverse-shuifei
```

把 `EXP` 替换为真实的导出目录。这六条分别覆盖：正查、精确反查、全库反查、中文名称反查，验收用到其中五条（`reverse-220502` 用来取未解析数量）。

记下未解析条数：

```bash
python3 -c "import json;print(json.load(open('EXP/trace/reverse-220502/manifest.json'))['unresolved_rows'])"
```

下一步要用本次统计的数字，不要沿用其他快照的历史统计。

## 5. 重建离线 SQLite 快照

```bash
python3 scripts/build_voucher_snapshot.py \
  --source EXP --env prod --label '正式库' --unresolved <第4步的数字> \
  --destination <在这里重建的 bip-voucher-lookup 目录副本>
```

参数含义：

| 参数 | 说明 |
|---|---|
| `--source` | 第 2 步的导出目录，里面必须有 `classdefine/` 和 `vouchertpl/` |
| `--env` | 补充字典查询用哪个连接，必须和导出时一致 |
| `--label` | 写进每条查询结果尾注的来源说明。正式库写“正式库”，不要继续写“测试库…副本” |
| `--date` | 快照日期。不填则从导出目录名的 YYYYMMDD 取 |
| `--unresolved` | 第 4 步的数字；不填尾注会改写成“未统计” |
| `--destination` | 要生成的 `bip-voucher-lookup` 目录。默认直接覆盖同级目录下的那个；建议先复制一份再指定，验收通过后再替换原目录 |
| `--reuse-dictionaries` | 已有 `EXP/offline_dictionary/` 时跳过字典查询。第一次不要加 |

脚本会：
1. 跑四条补充字典查询（`sql/offline/`：单据类型、收支项目、账簿、科目编码目录）。
2. 把 CSV 导入 `data/snapshot.sqlite3` 并建索引，导入时把文本值中的 IP 地址替换为“[已移除地址文本]”。
3. 重写 `scripts/trace_core.py`（从 `voucher_trace.py` 抽取公式解析函数，让离线包与在线工具同一套逻辑）。
4. 写 `data/manifest.json`（来源、日期、各表行数、SQLite 哈希）。查询结果的尾注读这个文件，不需要再改代码。

完成后核对输出的各表行数，与同一环境的历史快照比较。明显偏小时应检查导出是否完整，再确认是否为配置真实变化。

## 6. 验收并打包

```bash
python3 scripts/validate_voucher_lookup.py --env prod \
  --skill <第5步的 destination> --traces EXP/trace --archive <输出的zip路径>
```

数据库已经关闭或网络已断时，可以加 `--skip-principal-audit` 跳过“执行账号文本是否混入包内”这一项；连接信息、密码、IP、驱动字样、空 HOME、断网执行、在线 trace 对比等其他检查仍会执行。正式分发前优先不跳过。

验收脚本用的是 macOS 的 `sandbox-exec`，在断网的沙箱里跑，所以只能在 macOS 上运行。它会：

1. 把技能目录打成 zip，解压到临时目录，用空 HOME 和断网环境运行。
2. 安全扫描：包里不允许出现密码、连接串、驱动关键字、IP 地址和执行账号的文本。命中时立即报错，只列文件名。
3. 六组示例查询和第 4 步的在线 trace 逐列对比（关键字段必须一致）；示例科目、账簿和交易类型须先在本地核对，脚本中的业务断言不是所有环境的通用基线。
4. 业务断言与边界检查：缺账簿报错、名称歧义要求显式选择、父类型继承、绑定参数防注入、快照哈希运行前后不变。

结果写在输出的 `validation.json`，路径由 `REPORT_ROOT=` 这一行打印。

**验收失败怎么办**

| 现象 | 处理 |
|---|---|
| 安全扫描失败 | 立即停止分发，查明命中的文件，清除后重新打包。不要忽略 |
| “DIFFERENCE xxx”对比不一致 | 离线包和在线 trace 结果不同，说明快照重建有问题（遗漏、截断）。查看临时目录里的 `*-difference.json`，重新跑第 4、5 步 |
| 业务断言失败，如找不到 `def88=220502`、没有 `264X-Cxx-010`、账簿 `0002` 不存在 | 验收里的业务断言是按测试库的已知事实写的。正式库的配置改了也会触发。先用 `diff` 确认是配置真改了，再去 `scripts/validate_voucher_lookup.py` 修改对应的业务断言和案例。不要为了通过而删断言 |
| “DIFFERENCE”只在 `264X` 继承案例 | 说明正式库的模板继承关系或父类型变了，需要人工确认 |

## 7. 分发和记录

- 分发的只有验收生成的 zip。第 2 步的 CSV 和连接文件不分发。
- zip 里有组织、账簿、科目和配置公式，只给项目组内部同事，由负责人自己发送。
- 分发前用新包跑一条真实业务查询，确认尾注里的来源和日期是新的。
- 每次刷新后记下：快照日期、导出目录、`diff` 结果、未解析条数、zip 哈希（`validation.json` 里有）。
- 正式库快照和测试库快照的结论不能混用。结论中要写明来自哪个库、哪一天。

## 刷新后仍然不能替代的验证

快照是配置的静态关联，不是凭证生成器。上线前仍要用真实单据出一张凭证核对。运行时账簿覆盖、模板选择、分类匹配引擎的实际行为在产品 jar 里，静态分析看不到。
