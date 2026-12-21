---
name: bip-config-export
description: 只读导出用友 BIP/NCC（达梦库）的转换模板、分类定义、凭证模板、费用申请控制规则，按业务键对比；trace 双向追溯凭证科目公式、分类影响因素和单据选值，输出 CSV 与业务中文 Markdown。用于配置本地化和凭证配置追溯。
---

# bip-config-export：BIP 配置只读导出与对比

## 教程索引

| 想做什么 | 看哪份文档 |
|---|---|
| 第一次装 Java、放达梦驱动、配测试/正式库只读账号 | [references/SETUP.md](references/SETUP.md) |
| 从正式库导出、对比、重建离线快照、验收打包 | [references/REFRESH-FROM-PROD.md](references/REFRESH-FROM-PROD.md) |
| 理解转换模板、凭证模板、分类定义、对照表、单据控制规则及继承关系 | [references/CONCEPTS.md](references/CONCEPTS.md) |
| 遇到连接、超时、查不到、结果不一致 | [references/TROUBLESHOOTING.md](references/TROUBLESHOOTING.md) |
| 用只读 SQL 发现新表和列 | [references/discovery-queries.sql](references/discovery-queries.sql) |

公开仓库可以放本技能的代码、SQL 和教程；**不能上传连接文件、导出的 CSV/manifest、SQLite 快照、查询结果或账号密码**。离线查询包的快照只在内部生成和分发。

## 用途

本工具可以做三件事：
- 把下面三类配置从数据库**只读**导出到本地。
- 对比两次导出的差异，例如测试库与正式库、上月与本月。
- 正向按交易类型、反向按科目编码或名称关键字，追溯“哪些单据字段取值会走到该科目”。

| type | 配置 | 表 |
|---|---|---|
| `vochange` | 单据转换模板（VO 交换规则） | `pub_vochange`、`pub_vochange_b`、`pub_vochange_s`、`pub_vosplititem` |
| `classdefine` | 会计平台分类定义 + 对照表 + 影响因素 | `fip_classdefine`、`fip_classmainprop`、`fip_classfactor`、`fip_docview`、`fip_docview_b`、`fip_factor`、`fip_billfactor` |
| `mtappctrl` | 费用申请单控制规则（集团级/组织级） | `er_mtapp_cbill`、`er_mtapp_cfield`、`pub_sysinit`（参数 ER11） |
| `vouchertpl` | 凭证模板、分录及单元格公式、分类因素关联、单据字段显示名 | `fip_transtemplate`、`fip_templaterow`、`fip_templatecell`、`fip_templateassign`；另有数据字典、因素及 NC Cloud 页面字段 |

导出时会把主键尽量翻译成编码和名称：集团、组织、账簿类型、核算账簿、单据/交易类型、业务流程、影响因素，以及对照表取值中的科目、自定义档案、收支项目等。同时保留原 pk 与 `ts`。

## 前提

- **Java**：`/opt/homebrew/opt/openjdk/bin/java`，可用环境变量 `BIP_JAVA` 覆盖。
- **达梦 JDBC 驱动**：`~/.config/bip/tools/lib/DmJdbcDriver18.jar`，可用环境变量 `BIP_DM_JAR` 覆盖。
- **python3**：3.9 及以上，只用标准库。
- **连接文件**（权限 600，内容为 `DB_HOST`/`DB_PORT`/`DB_USER`/`DB_PASS` 四行）：
  - `--env test`（默认）使用 `~/.config/bip/db.env`。
  - 其他环境 `--env <name>` 使用 `~/.config/bip/db.<name>.env`，文件不存在时报错退出。
  - 建议使用只读数据库账号。

导出根目录默认是 `~/Documents/bip-export`。可设置环境变量 `BIP_EXPORT_ROOT`，或在 `export` 命令后加 `--out-root <目录>` 覆盖。

完整安装步骤见 [references/SETUP.md](references/SETUP.md)。正式库刷新和离线包重建见 [references/REFRESH-FROM-PROD.md](references/REFRESH-FROM-PROD.md)。

## 运行

```bash
cd <skills目录>/bip-config-export

# 全量导出测试库四类配置（数分钟；凭证页面字段查询相对较慢）
python3 scripts/bip_config_export.py export --env test --type all

# 只导往来科目分类（按分类编码/对照表编码 + 账簿类型编码过滤）
python3 scripts/bip_config_export.py export --type classdefine --viewcode AP_WLKM,AR_WLKM --org 0002

# 只导费用申请相关转换模板（单据类型或交易类型编码，匹配来源或目标）
python3 scripts/bip_config_export.py export --type vochange --group DEMO_GROUP --billtype 261X,264X-Cxx-006

# 正式环境（需先配置 ~/.config/bip/db.prod.env）
python3 scripts/bip_config_export.py export --env prod --type all

# 对比两次导出：可以是日期目录，也可以是单个类型目录
python3 scripts/bip_config_export.py diff \
  <导出根目录>/test/20261221 \
  <导出根目录>/prod/20270115

# 正向：物流业务付款单，只解析 AP_WLKM，生成明细 CSV + 业务说明
python3 scripts/bip_config_export.py trace --billtype F3-Cxx-WL-201 --viewcode AP_WLKM

# 反向：哪些已配置路径能走到 220502；也可用 --account-name 提供中文名称关键字
python3 scripts/bip_config_export.py trace --account 220502 --out /tmp/trace-220502
python3 scripts/bip_config_export.py trace --account-name 提供劳务与服务 --out /tmp/trace-name

# 使用同一批已有快照；snapshot 指向含 classdefine/vouchertpl 的日期目录
python3 scripts/bip_config_export.py trace --billtype F3-Cxx-WL-201 \
  --snapshot <导出根目录>/test/20261221
```

过滤参数（都是可选项；多个值用逗号分隔；不同参数之间是 AND 关系）：

| 参数 | 作用范围 |
|---|---|
| `--group` | 集团 pk 或编码（如示例 `DEMO_GROUP`）。转换模板会同时保留全局级规则（`global00000000000000`/`~`），因为运行时这些规则同样参与匹配 |
| `--billtype` | 作用对象按类型不同：<br>• vochange：来源/目标的单据类型或交易类型<br>• classdefine：`src_system`/`src_billtype`/`des_billtype`，以及因素表的 `pk_systypecode`/`pk_billtype`<br>• mtappctrl：申请单或来源的交易类型 |
| `--viewcode` | 分类定义 `displaycode` 或对照表 `viewcode`（例如分类 `AP_WLKM` 对应对照表 `AR/AP_WLKM`，两种写法都能匹配） |
| `--org` | 作用对象按类型不同：<br>• classdefine：账簿类型编码（如 `0002`）、核算账簿编码（如 `0692-0009`）或组织编码<br>• mtappctrl：组织编码，集团级规则始终保留<br>• vouchertpl/trace：模板所属账簿类型或核算账簿；`--snapshot` 模式不允许追加组织过滤 |

过滤值只允许字母、数字、下划线 `_`、斜杠 `/` 和连字符 `-`。加连字符是因为交易类型编码里有它，例如 `261X-Cxx-005`。不合规的值直接拒绝。

所有过滤值都作为 JDBC 绑定参数传入，不会拼进 SQL。

`--account-name` 还允许中文（Unicode CJK 区间），科目精确编码/中文名称查询均使用 JDBC 绑定参数；名称关键字以 `%关键字%` 绑定，`_` 按 LIKE 转义。编码过滤仍不接收中文。

## 精准查询的边界与结果解释

- `trace` 只执行只读 SQL，运行目标是静态配置追溯，不是凭证生成器，也没有实现定时任务或 AI 接口。
- 支持解析科目公式内字面量 `matchview("分类编码","名称","主属性pk")`、`getBD("类型","名称","档案pk")`；沿分类 → 因素 → 单据字段 → 对照表 → 科目串联。公式参数是表达式、数据库动态值或其他函数时，记入 `unresolved.csv`，不猜测。
- 借贷方向按分录是否具有借/贷金额公式推导。对 `iif(#def2@=="Y",0,...)` 等典型分支，输出 Y/N 域下的**非零必要条件**并标为推断；`N` 不是金额非零的充分条件，也不是对运行结果的唯一保证。
- 同一组合标识内各影响因素必须同时满足。CSV 为便于分析，因素各成一行，并额外带金额必要条件行；业务 Markdown 每行均保留组合标识，不能把不同组合任意拼成一套取值。
- 精确匹配公式主属性；当前账簿同编码分类仅标为候选。平台账簿覆盖、运行时模板选择、复杂条件求值、界面显示行号仍标为待验证。数据库 `ROWINDEX` 不能直接当成“F3 页第 N 行”。
- `业务选值说明.md` 用中文表格展示单据、分录、影响因素、字段、取值、目标科目。同一组合的多个因素及金额条件合并显示。
- `trace.csv` 为逐因素的完整结构化结果，包含借贷、原始 pk 和 ts；为避免把长公式重复数十万次，完整分录公式独立保存在 `entries.csv`，分支条件独立保存在 `rules.csv`。通过“分录证据”和“规则标识”关联。超过一万行时，CSV/Markdown 的条件列改为规则引用，规则文件保留原条件。
- `--account-name` 命中多个科目编码属于正常现象：同名科目可能在不同账簿使用不同编码，必须看目标编码和账簿，不能仅按名称认定同一科目。
- `trace` 默认全量快照，反向 `--account` 不读取密码到 Python。输出 manifest 记录实际源快照日期、范围、耗时和行数。`--snapshot` 只读复用旧快照；反向全库时若快照限定了类型，必须显式补 `--billtype` 限定本次范围，不能把受限快照冒充全库结论。
- `--out` 或 `--snapshot` 可显式指定本机目录；不会上传、外发数据。

## 输出结构

```
<导出根目录>/<env>/<YYYYMMDD>/
  vochange/     01_vochange_h.csv 02_vochange_b.csv 03_vochange_s.csv manifest.json
  classdefine/  01_classdefine.csv 02_docview.csv 03_docview_b.csv 04_docview_dict.csv 05_factor.csv 06_billfactor.csv manifest.json
  mtappctrl/    01_cbill.csv 02_cfield.csv 03_param_er11.csv manifest.json
  vouchertpl/   00_columns.csv 01_template.csv 02_row.csv 03_cell.csv 04_assign.csv 05_classfactor.csv 06_billfield.csv 08_cloudfield.csv 10_account_entity.csv 07_entry.csv 09_account.csv manifest.json
  trace/<时间戳>/ trace.csv entries.csv rules.csv 业务选值说明.md unresolved.csv manifest.json
  diff_vs_*/    changes.csv summary.json        # diff 默认输出位置（在新导出目录下）
```

- **CSV**：UTF-8，首行为大写列名。常见列的含义：
  - `*_CODE`/`*_NAME`：翻译出的编码和名称；翻译不到时 `_CODE` 保留原值。
  - `PK_*`、`RAW_*`、`TS`：原始值。
  - `LEVEL_KIND`：集团级/组织级、账簿类型/核算账簿。
  - `RULETYPE_NAME`：1 = 赋值，2 = 取来源字段，3 = 公式。
- **凭证模板**：`01_template.csv` 保留集团/账簿、类型、模板因素、启用标志和全部原始配置列；`03_cell.csv` 是完整单元格公式；`07_entry.csv` 汇总分录借贷、科目、金额、摘要、辅助核算公式。`00_columns.csv` 由 `user_tab_columns` 实测列结构；`FIP_TEMPLATECONTENT` 不存在时记录 `absent_tables`，不会凭空建导出 SQL。
- 模板/行/单元格只导出 **dr=0 且上级有效** 的完整配置链。数据字典翻译按类型编码聚合，避免同编码字典重复把模板行数翻倍；显示名取确定的最小值，不据此决定运行时类型选择。
- `10_account_entity.csv` 确认 `getBD` 第一参数属于科目元数据类型，`09_account.csv` 仅按模板中实际出现的科目 pk 分批绑定查字典，避免全扫科目账簿档案。生成的绑定 SQL 位于导出目录 `account_lookup/`，manifest 记录每批耗时、哈希、行数和未翻译 pk。
- `06_billfield.csv` 为旧版单据模板关联结果，为空时并不表示无字段配置。NC Cloud 表单实际字段在 `08_cloudfield.csv`，通过 `pub_form_property/pub_area/pub_page_templet` 与 `bd_billtype.classname` 关联应用节点。
- **manifest.json**：记录环境名、连接文件路径（不记录文件内容）、导出时间、过滤条件、每个文件的行数和耗时、SQL 的 sha256，以及业务键。
- **diff 输出**：
  - `changes.csv`：列为 `FILE`、`CHANGE_TYPE`（新增/删除/变更）、`BUSINESS_KEY`、`COLUMN`、`OLD_VALUE`、`NEW_VALUE`。
  - `summary.json`：每个文件的增删改计数。
  - 对比时忽略 `PK_*`、`RAW_*`、`TS` 和原始因素 pk 列，按编码口径比较。
  - 同一业务键有多行时，按多重集比较。
  - 同一天重复导出会覆盖当天的目录。如果要保留当天的基线，先复制一份，或者用 `--out-root` 指定其他目录。

业务键（diff 用）：
- **转换模板**：集团编码 + 来源单据类型/交易类型 + 目标单据类型/交易类型 + 业务流程。明细再加 `DEST_ATTR`，分单再加分单项。
- **分类定义**：账簿编码 + 分类编码 + `src_system` + `src_billtype` + `des_billtype`。
- **对照表**：组织编码 + 账簿类型编码 + `viewcode`。取值行再加因素取值 1..9 的编码。
- **控制规则**：集团 + 组织 + 申请交易类型 + 来源交易类型（控制维度表则为字段编码）。
- **凭证模板**：主键稳定但允许编码相同的多模板；明细以 `PK_TRANSTEMPLATE`/`PK_TEMPLATEROW`、单元格 `ATTRCODE`/`COLUMNINDEX` 为主。`08_cloudfield` 只服务于标签显示，不作为模板比较业务键。

## 安全与注意事项

- **只读**：`scripts/BipReadOnlyQuery.java` 做了三层保护：
  - 只放行单条 `SELECT`/`WITH`，含 DML/DDL 关键字或分号的 SQL 直接拒绝。
  - 连接设为 `setReadOnly(true)`；JDBC 查询超时 180 秒，Python 进程超时 240 秒，超时后停止并提示缩小范围。
  - 关闭自动提交，执行结束后回滚。
  - `sql/` 下只有 SELECT。新增 SQL 也必须保持只读，并且只通过 `:grp`/`:bt`/`:viewcode`/`:org` 绑定参数引用过滤值。
- **不含密码**：
  - Python 脚本不读取连接文件内容。
  - Java 只在进程内读取连接文件。
  - manifest 只记录连接文件路径。
  - 不要把连接文件复制进导出目录，也不要复制进任何仓库。
- **测试库不等于正式库**：用测试库导出结果得出生产结论前，必须用正式环境重新导出，并用 `diff` 核对。
- **数据不外发**：导出内容包含组织、科目、客商等业务数据。只保存在本机，不上传公网。
- **容量与耗时**：
  - 模板单元格、分类对照表和 NC Cloud 字段查询可能较大，耗时与行数以每次本地 manifest 为准。
  - 需要快速反复追溯时用 `--snapshot` 复用已导出的本机快照。
  - 不限定分类的正向查询可能展开数十万条因素组合，CSV/Markdown 均可能达到百 MB 级。推荐先用 `--viewcode AP_WLKM` 或先按目标科目反查；完整结果仍写入本机，行数记入 manifest。
  - Java 端是流式写出，不分页。如果要更小，可以用 `--group`/`--viewcode` 等过滤。
- **需在本地核对的数据现象**：
  - 转换模板可能存在业务键完全相同的重复头，运行时具体选择待验证。
  - 对照表可能存在重复的取值行。
  - `fip_templateassign` 可能没有有效记录，不能据此认定没有实际分配；模板上的集团/账簿关联仍保留。有效行数不等于界面实际采用的模板。
  - 旧版单据模板未关联到目标类型时，需核对 NC Cloud 页面配置；不能按字段编号猜测显示名称。
  - diff 对这些情况按多重集比较，不会误报。
- **字典翻译范围**：`04_docview_dict` 覆盖常用档案表，包括科目、自定义档案、收支项目、组织、部门、项目、人员、客商、币种、物料、银行、现金流量、单据类型、要素等。枚举型因素，以及不在这个列表里的档案，会保留原值。
