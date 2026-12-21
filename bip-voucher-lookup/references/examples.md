# 查询示例

以下是命令用法示例，不附带任何项目的配置记录或查询结果。账簿、交易类型、
分类和科目编码必须替换成自己的授权快照中的值。`0002` 仅为示例账簿编码。

## 按目标科目反查

```bash
python3 scripts/lookup.py books
python3 scripts/lookup.py by-account 220502 --book 0002
python3 scripts/lookup.py by-account "水费" --book 0002 --category 264
```

先确认账簿，再查看结果里的可填末级交易类型、字段中文名称、取值和组合标识。
同一组合的因素须同时满足，不同账簿或对照行的取值不能拼接。
金额条件只是公式文字分析得到的必要条件，不能保证实际生成金额非零。

## 按单据正查

```bash
python3 scripts/lookup.py by-billtype <交易类型编码> --book <账簿编码>
python3 scripts/lookup.py by-billtype <交易类型编码> --book <账簿编码> --viewcode <分类编码>
```

输出包含科目路径、影响因素、字段显示名和原始条件。显示名无法关联时保留
原字段并标记待确认，不依据自定义项编号猜测业务含义。

## 记账模板与继承

```bash
python3 scripts/lookup.py template <末级交易类型编码> --book <账簿编码>
```

选择本地已确认会继承父类型模板的末级交易类型，检查“继承自”和父类型检查链。
仅保留生效且目标为凭证 `C0` 的模板；同账簿多模板仍是候选。
`istransaction=N` 的单据类型不能直接推荐成可填单据。

业务总览每条原分录一行，完整分类对照组合保留在 `trace.csv`。
数据库分录顺序不代表界面行号，复杂动态公式应查看 `unresolved.csv`。

输出的来源、快照日期、未解析数量以本机 `data/manifest.json` 为准。
上线前需用实际单据生成凭证核对。
