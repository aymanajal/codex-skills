# BIP/NCC 配置结构原理

把这套工具查到的结构说清楚，让你能看懂导出的 CSV、自己扩展查询，以及判断结论可不可信。

本文描述配置关联方法，不提供项目配置记录或历史查询结果。标记：【结构】工具按表和字段建立的关联；【推断】按命名、调用方式推的；【待验】必须在自己的环境或产品 jar 里核实。

## 一、一张图看三套配置

```
业务单据（付款单、报销单…）
  │ ① 单据转换：来源单据/交易类型 → 目标单据/交易类型
  │     转换模板 pub_vochange*   （例：费用申请单 → 报销单）
  │ ② 会计平台生成凭证：
  │     凭证模板 fip_transtemplate/row/cell  → 分录、金额、科目公式
  │       └─ 科目公式引用 matchview("分类编码","名称","主属性pk")
  │            └─ 分类定义 fip_classdefine → 影响因素 → 对照表 fip_docview(_b) → 目标科目
  └ ③ 费用申请控制：哪些报销/借款类型可以参照哪些申请单，控制哪些维度
        单据控制规则 er_mtapp_cbill / er_mtapp_cfield（运行时还要用①的转换模板把控制维度映射到单据字段）
```

业务同事最常问的“要生成某个科目，用哪种单据、字段怎么填”，主要走第 ② 条链路。

## 二、转换模板（单据转换规则）

| 表 | 作用 | 关键列 |
|---|---|---|
| `pub_vochange` | 头：一条“来源 → 目标”的规则 | `src_billtype`、`src_transtype`、`dest_billtype`、`dest_transtype`、`pk_busitype`（业务流程，`~` 表示通用）、`pk_group`（具体集团、`~`、`global00000000000000`）、`frontclass`/`backclass`（前后置 Java 扩展类） |
| `pub_vochange_b` | 字段映射明细 | `dest_attr`（目标属性）、`ruledata`（来源属性/值/公式）、`ruletype` |
| `pub_vochange_s` + `pub_vosplititem` | 分单规则 | `pk_vosplititem`、`item` |

- `ruletype`【结构】：工具按 `1` = 赋值，`2` = 取来源字段，`3` = 公式显示，需结合本地版本核对。
- `src_billtype`/`dest_billtype` 可能存编码或 `bd_billtype.pk_billtypeid`，导出时统一翻译成编码。自己写 SQL 时两种都要考虑。
- 匹配顺序需核对现场平台服务及二开实现，不能把特定项目的实现当作产品规则。
- 业务流程可能被项目定制逻辑固定，需结合本地代码核对。
- 转换模板可能有业务键完全相同的重复头；运行时选哪条【待验】。
- 设计态维护界面和平台转换核心都在产品 jar，本地源码中没有。

## 三、会计平台三层：凭证模板 → 分类定义 → 对照表

### 3.1 表和元数据名称的对应【结构，需用本地 md_class 核对】

| 表 | 元数据名称 |
|---|---|
| `fip_transtemplate` | 元数据转换模板（用户口中的“凭证模板”） |
| `fip_templaterow` | 模板分组/定义（一条分录） |
| `fip_templatecell` | 模板内容（分录上的单元格公式） |
| `fip_templateassign` | 模板分配关系（有效记录及使用方式需本地核对） |
| `fip_classmainprop` | 分类主属性定义（分类的“身份”） |
| `fip_classdefine` | 分类定义 |
| `fip_classfactor` | 影响因素关联定义 |
| `fip_factor` | 影响因素 |
| `fip_billfactor` | 单据影响因素关联（某单据类型的哪个属性作为这个因素） |
| `fip_docview` | 对照表 |
| `fip_docview_b` | 对照表内容 |

“分类定义”和“对照表”在界面上通常放在一起维护，导出时两者都会拿到。

### 3.2 关联链

```
fip_classmainprop  (displaycode=分类编码，如 AP_WLKM；pk_org=账簿类型或核算账簿)
   │ 1:n
fip_classdefine    (pk_classmainprop, pk_org, src_system, src_billtype, des_billtype,
                    desdoctype=目标档案元数据, defaultvalue, iscopyfromgroup,
                    pk_classfactor → fip_classfactor(pk_factor1..9 → fip_factor),
                    pk_classview   → fip_docview)
                                         │ 1:n
                                    fip_docview_b (factorvalue1..9 ↔ pk_factor1..9 按位置对应，desdocvalue=目标值)
fip_billfactor     (pk_billtype + pk_factor → entity_attr，即单据上取因素值的字段路径)
fip_transtemplate ─< fip_templaterow ─< fip_templatecell (attrcode, cellvalue=公式)
```

以下是示意关系，分类编码、字段、公式和科目必须按自己的配置核对：

1. 凭证模板里科目单元格的公式是 `iif(isempty($bodys.def88@), matchview("AP19-03",...), matchview("AP_WLKM","往来科目","<主属性pk>"))`。单据上填了往来科目（def88）就走 AP_WLKM，否则走物流业务分类。
2. `<主属性pk>` 找到 `fip_classmainprop`，得到分类定义和对照表。
3. 影响因素是“往来科目”档案（自定义档案 `bd_defdoc`），`fip_billfactor` 告诉我们：付款单 F3 从表体 `$bodys.def88` 取值。
4. 对照表每一行是“档案值 → 目标科目”，如档案 `220502` → 科目 `220502`。

只有本地查询得到上述关系并核对原始条件后，才能向业务解释对应单据和字段；示意关系不能直接当作填单依据。

### 3.3 引用方式

- 模板引用分类是写在 `fip_templatecell.cellvalue` 公式里的文本 `matchview("分类编码","名称","pk_classmainprop")`，没有外键列。
- `getBD("类型","名称","档案pk")` 是直接写死了的档案 pk，和分类定义无关。
- 所以跟踪公式要解析文本，这正是 `trace` 和 `lookup.py` 在做的事。文本里参数不是字面量（表达式、动态取值、其他函数）时，写入 `unresolved.csv`，不猜。

### 3.4 集团级和组织级

工具按账簿层级关联 `fip_classdefine.pk_org`，需核对本地版本：
- 账簿类型（`org_setofbook`）：集团统一设置。
- 核算账簿（`org_accountingbook`）：组织级特殊设置，自带独立的主属性和对照表。
- `~`：全局预置。
- 模板公式里写死的是集团账簿类型的主属性 pk。运行时是否按“编码 + 当前账簿”改取账簿级分类【待验】。工具把“同编码当前账簿”的分类只标为**候选**。
- `iscopyfromgroup` 的覆盖语义【待验】。

### 3.5 模板继承（现场确认）

工具在末级交易类型没有所选账簿的自身生效模板时，**逐级向父单据类型查找模板**；具体继承关系需本地核对。
- 来源是项目现场确认，产品 jar 里的匹配引擎【待验】。
- `264X` 这类 `bd_billtype.istransaction='N'` 的是单据类型，**不能直接填单**，只能选它下面的末级交易类型。切勿“用主报销单 264X”。
- “没查到”的结论必须说明已检查的父类型链；`lookup.py` 会打印。
- 同一类型可能有多条生效模板，目标单据不同（`C0` = 总账凭证，其他如 `4D19` 等是管会/成本类）。查凭证只用 `des_billtype=C0` 且 `EFFECTFLAG=Y` 的。同账簿多条 C0 模板都保留为候选，运行时怎么选【待验】。

### 3.6 公式怎么读

| 写法 | 含义 |
|---|---|
| `$bodys.def88@` | 表体的自定义项 88（往来科目）。字段显示名要查 `08_cloudfield.csv`（NC Cloud 页面）或 `06_billfield.csv`（旧版模板） |
| `#def2@` | 表头的自定义项 2（“是否现结”），`Y`/`N` |
| `iif(条件, 真分支, 假分支)` | 分支。工具把它翻译成“条件→科目/金额”的中文表格 |
| `matchview("分类","名称","pk")` | 按分类对照表取目标科目 |
| `getBD("类型","名称","pk")` | 直接写死的档案 |
| `isempty(x)` | x 为空 |

金额分支的条件只翻译成“非零必要条件”。`N` 是金额非零的必要条件，不是充分条件。所以查询结果是“必须满足”而不是“满足就一定生成”。

一个已知怪写法【推断】：公式 `org_orgs.def1 == X || getBD(...)` 里有一个操作数没有和任何值比较。实际效果需要用现场凭证确认。

### 3.7 组合标识

对照表里一行可能要同时满足多个影响因素（`factorvalue1..9`）。结果里的“组合标识”就是这一整行：
- 同一组合标识的因素必须**同时**满足。
- 不同组合标识、不同账簿的取值不能拼成一套条件。

## 四、单据控制规则（费用申请单控制）

注意口径：本工具里的“单据控制规则”指 ERM 费用申请单控制规则。如果业务所说的是其他模块的同名功能，先确认。

| 表/参数 | 作用 |
|---|---|
| `er_mtapp_cbill` | 控制对象：申请单交易类型 `pk_tradetype` 可被哪些报销/借款类型 `src_tradetype` 参照。`pk_org` 等于集团 pk 是集团级，等于财务组织 pk 是组织级 |
| `er_mtapp_cfield` | 控制维度：`fieldcode`、`fieldname`、`adjust_enable`。`adjust_enable=N` 的维度参与刚性匹配 |
| `pub_sysinit` 中 `initcode='ER11'` | 控制环节：`1` = 保存时，`2` = 审批生效时 |

- 组织级覆盖需结合本地版本和调用入口核对：有的实现优先组织级、缺失时回退集团级，有的入口取组织与集团并集。不能只凭导出配置判断。
- 运行时把控制维度 `fieldcode` 映射到单据字段，靠的是申请单→报销/借款单的转换模板。转换模板缺失会报“费用申请单控制维度未配置 vo 对照”。
- 控制规则、匹配引擎、维护界面都在产品 jar 里，这部分的运行时不详。

## 五、结论可信度清单

**可以直接告诉业务的**：哪些已配置路径能到某个科目；这些路径需要的单据类型、字段、取值、账簿。

**要带上“待验”说明的**：账簿级覆盖、多模板选择、页面行号、金额条件的充分性、未解析动态公式导致的“不保证穷尽”。

**不能从这套工具得出的**：某张具体单据实际生成的凭证。这是配置静态关联，不是凭证生成器，上线前要用真实单据出一张凭证核对。

## 六、遇到新表怎么探索

遇到代码里没有、工具没导出的配置，用只读数据字典查，示例见 [discovery-queries.sql](discovery-queries.sql)。每次只取其中一条 SELECT 保存为独立 SQL 文件，执行器拒绝多条语句。运行方式：

```bash
/opt/homebrew/opt/openjdk/bin/java -cp ~/.config/bip/tools/lib/DmJdbcDriver18.jar \
  scripts/BipReadOnlyQuery.java ~/.config/bip/db.env <sql文件> <输出.csv> [参数名=值 ...]
```

在 `bip-config-export` 目录下执行。连接文件换成 `db.prod.env` 就是查正式库。SQL 里可以用 `:参数名` 占位，每个参数值都以字符串绑定。`BipReadOnlyQuery.java` 只放行单条 SELECT/WITH，连接设为只读，执行后回滚。

找到表和列后，再把它做成 `sql/<类型>/NN_xxx.sql`，并在 `bip_config_export.py` 里登记，这样导出、diff 和 manifest 都能复用。

起点：`md_class` 记录了元数据名称和表名的对应；`user_tab_columns` 给出列定义。
