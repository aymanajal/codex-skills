"""凭证配置静态追溯；不执行业务公式，不推定运行时模板优先级。"""
import argparse
import collections
import csv
import datetime
import itertools
import json
import re
import time
from pathlib import Path

import bip_config_export as base

NAME_RE = re.compile(r"^[A-Za-z0-9_/\-\u3400-\u9fff]+$")
MATCH_RE = re.compile(r'\bmatchview\s*\(\s*"([^"]+)"\s*,\s*"([^"]*)"\s*,\s*"([^"]+)"\s*\)', re.I)
GETBD_RE = re.compile(r'\bgetBD\s*\(\s*"([^"]+)"\s*,\s*"([^"]*)"\s*,\s*"([^"]+)"\s*\)', re.I)
FIELD_RE = re.compile(r'(?:[$#][A-Za-z_][\w.]*|@[A-Za-z_][\w.]*)@')
AMOUNTS = ("debitamount", "localdebitamount", "creditamount", "localcreditamount")


def iter_csv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        yield from csv.DictReader(handle)


def enrich_voucher(folder):
    templates = {}
    for row in iter_csv(folder / "01_template.csv"):
        previous = templates.get(row["PK_TRANSTEMPLATE"])
        if previous is None or (row["SRC_BILLTYPE_CODE"] == row["SRC_BILLTYPE"]
                                and previous["SRC_BILLTYPE_CODE"] != previous["SRC_BILLTYPE"]):
            templates[row["PK_TRANSTEMPLATE"]] = row
    rows = {row["PK_TEMPLATEROW"]: row for row in iter_csv(folder / "02_row.csv")}
    entries, auxiliary = [], collections.defaultdict(list)
    for row_pk, cells in itertools.groupby(iter_csv(folder / "03_cell.csv"), lambda row: row["PK_TEMPLATEROW"]):
        cells = list(cells)
        meta = rows[row_pk]
        values = {cell["ATTRCODE"].lower(): cell["CELLVALUE"] for cell in cells}
        if "checktype" in values or "checkvalue" in values:
            auxiliary[meta["FK_TEMPLATEROW"]].append({
                "row_pk": row_pk, "rowindex": meta["ROWINDEX"], **values})
        if "pk_accasoa" not in values:
            continue
        template = templates[meta["PK_TRANSTEMPLATE"]]
        debit = any(values.get(attr, "").strip() not in ("", "0", "0.0") for attr in AMOUNTS[:2])
        credit = any(values.get(attr, "").strip() not in ("", "0", "0.0") for attr in AMOUNTS[2:])
        entries.append({
            "GROUP_CODE": template["GROUP_CODE"], "GROUP_NAME": template["GROUP_NAME"],
            "BOOK_CODE": template["BOOK_CODE"], "BOOK_NAME": template["BOOK_NAME"],
            "SRC_BILLTYPE_CODE": template["SRC_BILLTYPE_CODE"], "SRC_BILLTYPE_NAME": template["SRC_BILLTYPE_NAME"],
            "PARENT_BILLTYPE": template["PARENT_BILLTYPE"],
            "DES_BILLTYPE_CODE": template["DES_BILLTYPE_CODE"],
            "TEMPLATE_CODE": template["CODE"], "TEMPLATE_NAME": template["NAME"],
            "EFFECTFLAG": template["EFFECTFLAG"],
            "ROWINDEX": meta["ROWINDEX"], "DIRECTION": "借/贷（条件决定）" if debit and credit else "借" if debit else "贷" if credit else "无金额公式",
            "ACCOUNT_FORMULA": values["pk_accasoa"],
            "DEBIT_FORMULA": values.get("debitamount", ""),
            "LOCAL_DEBIT_FORMULA": values.get("localdebitamount", ""),
            "CREDIT_FORMULA": values.get("creditamount", ""),
            "LOCAL_CREDIT_FORMULA": values.get("localcreditamount", ""),
            "SUMMARY_FORMULA": values.get("explanation", ""),
            "OTHER_CELLS": json.dumps({key: val for key, val in values.items()
                                      if key not in ("pk_accasoa", "explanation", *AMOUNTS)}, ensure_ascii=False),
            "TEMPLATE_FACTORS": json.dumps({key: template.get(key, "") for key in
                                           ("FACTOR1", "FACTOR2", "FACTOR3", "EXPMESSAGE1", "EXPMESSAGE2", "EXPMESSAGE3")}, ensure_ascii=False),
            "PK_GROUP": template["PK_GROUP"], "PK_ORG": template["PK_ORG"],
            "PK_TRANSTEMPLATE": meta["PK_TRANSTEMPLATE"], "PK_TEMPLATEROW": row_pk,
            "TS": meta["TS"], "TEMPLATE_TS": template["TS"],
        })
    fields = list(entries[0]) if entries else [
        "GROUP_CODE", "BOOK_CODE", "SRC_BILLTYPE_CODE", "PK_TRANSTEMPLATE", "PK_TEMPLATEROW"]
    for entry in entries:
        entry["AUXILIARY_FORMULAS"] = json.dumps(auxiliary[entry["PK_TEMPLATEROW"]], ensure_ascii=False)
    base.write_csv(folder / "07_entry.csv", fields + ["AUXILIARY_FORMULAS"], entries)
    return len(entries)


def export_direct_accounts(folder, env_file):
    entity_file = folder / "10_account_entity.csv"
    account_entities = {row["ID"] for row in iter_csv(entity_file)} if entity_file.exists() else None
    pks = sorted({ref.group(3) for entry in iter_csv(folder / "07_entry.csv")
                  for ref in GETBD_RE.finditer(entry["ACCOUNT_FORMULA"])
                  if account_entities is None or ref.group(1) in account_entities})
    query_dir = folder / "account_lookup"
    query_dir.mkdir(exist_ok=True)
    records, queries = [], []
    template = (base.SQL_DIR / "vouchertpl" / "09_account_lookup.sql").read_text(encoding="utf-8")
    for offset in range(0, len(pks), 400):
        batch = pks[offset:offset + 400]
        params = {f"pk{index}": value for index, value in enumerate(batch)}
        sql_file = query_dir / f"{offset // 400:04d}.sql"
        sql_file.write_text(template.format(placeholders=",".join(f":{key}" for key in params)), encoding="utf-8")
        csv_file = sql_file.with_suffix(".csv")
        count, elapsed, query_ms = base.run_sql(env_file, sql_file, csv_file, params)
        records.extend(iter_csv(csv_file))
        queries.append({"sql": str(sql_file.relative_to(folder)), "sql_sha256": base.sha256(sql_file),
                        "rows": count, "seconds": elapsed, "query_ms": query_ms})
    base.write_csv(folder / "09_account.csv", ["PK_ACCASOA", "CODE", "NAME", "DISPNAME", "TS"], records)
    return {"file": "09_account.csv", "rows": len(records), "business_key": ["PK_ACCASOA"],
            "queries": queries, "requested_pks": len(pks),
            "missing_pks": sorted(set(pks) - {row["PK_ACCASOA"] for row in records}),
            "seconds": round(sum(query["seconds"] for query in queries), 2)}


def split_args(text, opening):
    args, start, depth, quote = [], opening + 1, 0, None
    for pos in range(start, len(text)):
        char = text[pos]
        if quote:
            if char == quote and (pos == 0 or text[pos - 1] != "\\"):
                quote = None
            continue
        if char in "\"'":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            if depth == 0:
                args.append((text[start:pos].strip(), start, pos))
                return args, pos
            depth -= 1
        elif char == "," and depth == 0:
            args.append((text[start:pos].strip(), start, pos))
            start = pos + 1
    return [], len(text)


def condition_paths(formula, target_start):
    paths = []
    for match in re.finditer(r"\biif\s*\(", formula, re.I):
        args, end = split_args(formula, formula.index("(", match.start()))
        if len(args) != 3 or not match.start() <= target_start <= end:
            continue
        if args[1][1] <= target_start <= args[1][2]:
            paths.append((args[0][0], True))
        elif args[2][1] <= target_start <= args[2][2]:
            paths.append((args[0][0], False))
    return paths


def human_condition(condition, truth):
    empty = re.fullmatch(r"isempty\s*\(\s*(.*?)\s*\)", condition, re.I)
    if empty:
        return f"{empty.group(1)} {'留空' if truth else '必须有值'}"
    return f"{condition} {'成立' if truth else '不成立'}"


def amount_gates(entry):
    found = []
    for key in ("DEBIT_FORMULA", "LOCAL_DEBIT_FORMULA", "CREDIT_FORMULA", "LOCAL_CREDIT_FORMULA"):
        formula = entry.get(key, "")
        for match in re.finditer(r"\biif\s*\(", formula, re.I):
            args, _ = split_args(formula, formula.index("(", match.start()))
            if len(args) != 3:
                continue
            equality = re.fullmatch(r'\s*([$#][\w.]+@)\s*==?\s*["\']([YN])["\']\s*', args[0][0])
            if not equality:
                continue
            true_zero = args[1][0] in ("0", "0.0")
            false_zero = args[2][0] in ("0", "0.0")
            if true_zero == false_zero:
                continue
            field, value = equality.groups()
            wanted = ("N" if value == "Y" else "Y") if true_zero else value
            outer = condition_paths(formula, match.start())
            scope = "；仅当 " + " 且 ".join(human_condition(*item) for item in outer) if outer else ""
            found.append((field, wanted, key, f"{field}={wanted}（按Y/N取值推导的非零必要条件，非充分条件{scope}）"))
    return list(dict.fromkeys(found))


def field_labels(ui_rows, entry, expression):
    bare = expression.lstrip("$#@").rstrip("@")
    field = bare.rsplit(".", 1)[-1]
    codes = {entry["SRC_BILLTYPE_CODE"], entry.get("PARENT_BILLTYPE", "")}
    labels = []
    for row in ui_rows.get(field.lower(), []):
        if row["PK_BILLTYPECODE"] not in codes:
            continue
        item = row["ITEMKEY"].lower()
        scope = (row.get("METADATAPATH", "") + "." + item).lower()
        if (expression.startswith("#") or "bodys." in expression) and not any(
                token in scope for token in ("bodys", "body", "item")):
            continue
        labels.append(row["DEFAULTSHOWNAME"])
    return "/".join(sorted(set(label for label in labels if label))) or "待确认显示名称"


def scope_classes(classes, entry, prop):
    exact = [row for row in classes if row["PK_CLASSMAINPROP"] == prop]
    codes = {row["DISPLAYCODE"] for row in exact}
    local = [row for row in classes if row["DISPLAYCODE"] in codes and row["BOOK_CODE"] == entry["BOOK_CODE"]]
    result = []
    for row in exact:
        result.append((row, "公式主属性精确关联；当前账簿适用性待运行时验证"))
    for row in local:
        if row not in exact:
            result.append((row, "同编码当前账簿候选；平台是否覆盖公式主属性待验证"))
    return result


TRACE_FIELDS = [
    "单据", "交易类型编码", "账簿", "模板pk", "分录", "分录pk", "借贷", "引用位置",
    "分类定义", "分类pk", "主属性pk", "对照表", "对照行pk", "组合标识",
    "影响因素", "因素pk", "字段", "字段名称", "取值", "取值名称", "取值pk",
    "目标科目", "科目名称", "科目路径", "科目pk", "目标类型", "科目分支条件", "金额必要条件",
    "规则标识", "分录证据", "关联口径", "确认等级", "待验证", "ts",
]


def build_trace(snapshot, out, args, target_pks):
    classes = list(iter_csv(snapshot / "classdefine" / "01_classdefine.csv"))
    factors = {row["PK_CLASSFACTOR"]: row for row in iter_csv(snapshot / "vouchertpl" / "05_classfactor.csv")}
    billfactors = collections.defaultdict(list)
    for row in iter_csv(snapshot / "classdefine" / "06_billfactor.csv"):
        billfactors[row["PK_FACTOR"]].append(row)
    mappings = collections.defaultdict(list)
    for row in iter_csv(snapshot / "classdefine" / "03_docview_b.csv"):
        mappings[row["PK_CLASSVIEW"]].append(row)
    dictionary = base.load_dict(snapshot / "classdefine" / "04_docview_dict.csv")
    entity_file = snapshot / "vouchertpl" / "10_account_entity.csv"
    account_entities = {row["ID"] for row in iter_csv(entity_file)} if entity_file.exists() else None
    account_path = snapshot / "vouchertpl" / "09_account.csv"
    if account_path.exists():
        for row in iter_csv(account_path):
            dictionary[row["PK_ACCASOA"]] = {
                "PK": row["PK_ACCASOA"], "CODE": row["CODE"], "NAME": row["NAME"],
                "SRC_TABLE": "bd_accasoa", "EXTRA": row["DISPNAME"],
            }
    if (out / "target_accounts.csv").exists():
        for row in iter_csv(out / "target_accounts.csv"):
            dictionary[row["PK_ACCASOA"]] = {
                "PK": row["PK_ACCASOA"], "CODE": row["CODE"], "NAME": row["NAME"],
                "SRC_TABLE": "bd_accasoa", "EXTRA": row["DISPNAME"],
            }
    ui_rows = collections.defaultdict(list)
    for row in iter_csv(snapshot / "vouchertpl" / "06_billfield.csv"):
        field = row["ITEMKEY"].rsplit(".", 1)[-1].lower()
        ui_rows[field].append(row)
    cloud_path = snapshot / "vouchertpl" / "08_cloudfield.csv"
    if cloud_path.exists():
        for row in iter_csv(cloud_path):
            ui_rows[row["FIELDCODE"].lower()].append({
                "PK_BILLTYPECODE": row["BASE_BILLTYPE_CODE"],
                "ITEMKEY": row["FIELDCODE"],
                "METADATAPATH": row["AREA_CODE"] + "." + row["METASPACE"],
                "DEFAULTSHOWNAME": row["LABEL"],
            })
    results, unresolved = [], []
    entries = list(iter_csv(snapshot / "vouchertpl" / "07_entry.csv"))
    bt_items = base.normalize_list(args.billtype, "--billtype")[1]
    view_items = base.normalize_list(args.viewcode, "--viewcode")[1]
    for entry in entries:
        if entry["DES_BILLTYPE_CODE"] != "C0":
            continue
        if bt_items and not {entry["SRC_BILLTYPE_CODE"], entry.get("PARENT_BILLTYPE", "")}.intersection(bt_items):
            continue
        gates = amount_gates(entry)
        gate_text = "；".join(dict.fromkeys(item[3] for item in gates))
        common = {
            "单据": entry["SRC_BILLTYPE_NAME"], "交易类型编码": entry["SRC_BILLTYPE_CODE"],
            "账簿": entry["BOOK_CODE"] + " " + entry["BOOK_NAME"],
            "模板pk": entry["PK_TRANSTEMPLATE"], "分录": entry["ROWINDEX"],
            "分录pk": entry["PK_TEMPLATEROW"], "借贷": entry["DIRECTION"],
            "金额必要条件": gate_text, "科目公式": entry["ACCOUNT_FORMULA"],
            "借方金额公式": entry["DEBIT_FORMULA"], "贷方金额公式": entry["CREDIT_FORMULA"],
            "摘要公式": entry["SUMMARY_FORMULA"], "辅助核算公式": entry["AUXILIARY_FORMULAS"],
            "ts": entry["TS"],
        }
        formula = entry["ACCOUNT_FORMULA"]
        contexts = [("科目", formula), ("摘要", entry.get("SUMMARY_FORMULA", ""))]
        for auxiliary in json.loads(entry.get("AUXILIARY_FORMULAS", "[]")):
            for attr, text in auxiliary.items():
                if attr not in ("row_pk", "rowindex"):
                    contexts.append((f"辅助核算{auxiliary.get('rowindex', '')}.{attr}", text))
        contexts.extend((f"其他字段.{attr}", text) for attr, text in json.loads(entry.get("OTHER_CELLS", "{}")).items())
        matches = [(ref, source, source_formula) for source, source_formula in contexts
                   for ref in MATCH_RE.finditer(source_formula)]
        for ref, source, source_formula in matches:
            classcode, classname, prop = ref.groups()
            if view_items and classcode not in view_items:
                continue
            candidates = scope_classes(classes, entry, prop)
            if not candidates:
                unresolved.append({**common, "分类定义": classcode, "主属性pk": prop, "待验证": "找不到公式主属性对应分类"})
            for classify, scope_note in candidates:
                if classify["DES_BILLTYPE"] != entry["DES_BILLTYPE_CODE"]:
                    continue
                if classify["PK_GROUP"] not in (entry["PK_GROUP"], "~", "global00000000000000"):
                    continue
                if classify["SRC_BILLTYPE"] not in ("", "~", entry["SRC_BILLTYPE_CODE"], entry.get("PARENT_BILLTYPE", "")):
                    continue
                classfactors = factors.get(classify["PK_CLASSFACTOR"], {})
                condition = " 且 ".join(human_condition(*item) for item in condition_paths(source_formula, ref.start()))
                mapped_rows = list(mappings.get(classify["PK_CLASSVIEW"], []))
                default = classify.get("DEFAULTVALUE", "")
                if default not in ("", "~"):
                    mapped_rows.append({"DESDOCVALUE": default, "PK_CLASSVIEW_B": "DEFAULT"})
                for mapping in mapped_rows:
                    is_default = mapping["PK_CLASSVIEW_B"] == "DEFAULT"
                    target = mapping["DESDOCVALUE"]
                    if target_pks is not None and target not in target_pks:
                        continue
                    account = dictionary.get(target, {})
                    if target_pks is None and account.get("SRC_TABLE") != "bd_accasoa" and source == "科目":
                        continue
                    rule = {
                        **common, "引用位置": source, "分类定义": classcode + " " + classname,
                        "分类pk": classify["PK_CLASSDEF"], "主属性pk": prop,
                        "对照表": classify["VIEWCODE"], "对照行pk": mapping["PK_CLASSVIEW_B"],
                        "组合标识": entry["PK_TEMPLATEROW"] + "/" + classify["PK_CLASSDEF"] + "/" + mapping["PK_CLASSVIEW_B"] + f"/{source}:{ref.start()}",
                        "目标科目": account.get("CODE", target), "科目名称": account.get("NAME", ""),
                        "目标类型": account.get("SRC_TABLE", classify.get("DESDOC_TABLE", "")),
                        "科目路径": account.get("EXTRA", ""), "科目pk": target, "科目分支条件": condition,
                        "关联口径": scope_note,
                        "确认等级": "确认配置关联；选值及非零条件需同时满足；不等于已生成凭证" if source == "科目" else
                        "确认辅助/其他字段分类引用；此目标值不是分录科目",
                        "待验证": "运行时账簿覆盖、模板选择、公式其余条件和金额非零",
                    }
                    if is_default:
                        rule.update({"影响因素": "分类默认值", "字段": "无对照行匹配时",
                                     "取值": "默认值", "确认等级": "确认配置默认值；何时回退待验证",
                                     "科目分支条件": condition + "；无匹配对照行时的缺省路径（待验证）"})
                    factor_rows = []
                    for index in range(1, 10):
                        if is_default:
                            break
                        factor_pk = classfactors.get(f"PK_FACTOR{index}", "")
                        if factor_pk in ("", "~"):
                            continue
                        value = mapping.get(f"FACTORVALUE{index}", "")
                        choices = billfactors.get(factor_pk, [])
                        choices = [choice for choice in choices if choice["PK_BILLTYPE"] in
                                   (entry["SRC_BILLTYPE_CODE"], entry.get("PARENT_BILLTYPE", ""))
                                   and choice["PK_SYSTYPECODE"] == classify["SRC_SYSTEM"]
                                   and choice["GROUP_CODE"] in (entry["GROUP_CODE"], "~", "global00000000000000")
                                   and choice["ORG_CODE"] in (entry["PK_ORG"], entry["BOOK_CODE"], entry["GROUP_CODE"], "~", "global00000000000000")]
                        value_code, value_name = base.translate(dictionary, value)
                        for choice in choices or [{}]:
                            field = choice.get("ENTITY_ATTR", "")
                            factor_rows.append({
                                **rule, "影响因素": classfactors.get(f"FACTOR{index}_NAME", ""),
                                "因素pk": factor_pk, "字段": field or "待确认单据字段",
                                "字段名称": field_labels(ui_rows, entry, field) if field else "",
                                "取值": value_code, "取值名称": value_name, "取值pk": value,
                                "待验证": rule["待验证"] + ("；因素字段关联缺失" if not choice else "") +
                                ("；空值/波浪号/通配符匹配语义待验证" if value in ("", "~", "*") else ""),
                            })
                    results.extend(factor_rows or [rule])
                    for field, value, key, description in gates:
                        results.append({**rule, "影响因素": "金额分支必要条件", "字段": field,
                                        "字段名称": field_labels(ui_rows, entry, field), "取值": value,
                                        "取值名称": "否" if value == "N" else "是",
                                        "确认等级": "推断：按公式Y/N域推导必要条件；不保证金额非零",
                                        "引用位置": key, "金额必要条件": description})
        for ref in GETBD_RE.finditer(formula):
            if view_items:
                continue
            if account_entities is not None and ref.group(1) not in account_entities:
                continue
            _, name, target = ref.groups()
            if target_pks is not None and target not in target_pks:
                continue
            account = dictionary.get(target, {})
            if account.get("SRC_TABLE") != "bd_accasoa":
                if target_pks is None:
                    unresolved.append({**common, "科目pk": target, "待验证": "直接getBD科目未包含在分类字典中；原始pk已保留，需补查科目字典"})
                continue
            results.append({**common, "引用位置": "科目直接getBD", "目标科目": account["CODE"],
                            "科目名称": account.get("NAME", name), "科目路径": account.get("EXTRA", ""),
                            "目标类型": "bd_accasoa",
                            "科目pk": target, "科目分支条件": " 且 ".join(human_condition(*item) for item in condition_paths(formula, ref.start())),
                            "组合标识": entry["PK_TEMPLATEROW"] + "/getBD/" + str(ref.start()),
                            "确认等级": "确认直接科目引用；分支可达性待验证",
                            "待验证": "运行时模板选择、公式其余条件和金额非零"})
        if not matches and not GETBD_RE.search(formula):
            unresolved.append({**common, "待验证": "科目公式不是已支持的字面量matchview/getBD，未解析"})
        elif len(list(re.finditer(r"\bmatchview\s*\(", formula, re.I))) != len(list(MATCH_RE.finditer(formula))):
            unresolved.append({**common, "待验证": "部分matchview参数为表达式或引号形式不受支持，结果可能不完整"})
    evidence_fields, evidence_rows = base.read_csv(snapshot / "vouchertpl" / "07_entry.csv")
    included = {row.get("分录pk", "") for row in results + unresolved}
    base.write_csv(out / "entries.csv", evidence_fields,
                   [row for row in evidence_rows if row["PK_TEMPLATEROW"] in included])
    rule_keys, rules = {}, []
    rule_fields = ["规则标识", "模板pk", "分录pk", "引用位置", "分类定义", "分类pk", "主属性pk",
                   "科目分支条件", "金额必要条件", "关联口径", "确认等级", "待验证", "分录证据"]
    for row in results:
        row["分录证据"] = "entries.csv/" + row.get("分录pk", "")
        key = tuple(row.get(field, "") for field in rule_fields if field not in ("规则标识",))
        if key not in rule_keys:
            rule_keys[key] = f"R{len(rule_keys) + 1:06d}"
            rules.append({**row, "规则标识": rule_keys[key]})
        row["规则标识"] = rule_keys[key]
    base.write_csv(out / "rules.csv", rule_fields, rules)
    compact = len(results) > 10000
    if compact:
        for row in results:
            row["科目分支条件"] = "见rules.csv/" + row["规则标识"]
            row["金额必要条件"] = "见rules.csv/" + row["规则标识"]
    base.write_csv(out / "trace.csv", TRACE_FIELDS, results)
    base.write_csv(out / "unresolved.csv", TRACE_FIELDS, unresolved)
    write_business(out / "业务选值说明.md", results, args, len(unresolved))
    return len(results), len(unresolved)


def write_business(path, results, args, unresolved):
    columns = ["单据", "分录", "影响因素", "字段", "取值", "目标科目"]
    seen = set()
    groups = {}
    for row in results:
        key = (row.get("组合标识", ""), row.get("引用位置", "").startswith("辅助"), row.get("目标科目", ""))
        if key not in groups:
            groups[key] = {"row": row, "factors": set(), "fields": set(), "values": set(), "rules": set()}
        group = groups[key]
        group["factors"].add(row.get("影响因素", ""))
        group["fields"].add(row.get("字段", "") + " " + row.get("字段名称", ""))
        group["values"].add((row.get("字段", ""), row.get("取值", "") + " " + row.get("取值名称", "")))
        group["rules"].add(row.get("规则标识", ""))
    with open(path, "w", encoding="utf-8") as handle:
        label = "测试库实查" if args.env == "test" else f"{args.env}库实查"
        handle.write(f"# 凭证配置选值说明\n\n{label}：报告生成于{datetime.date.today().isoformat()}。源快照时间与过滤范围见manifest.json的source_manifests。\n\n")
        handle.write("【确认】下表是模板公式、分类对照行与单据因素字段的静态关联。相同组合标识下各因素必须同时满足，不能跨行任意拼选。\n\n")
        handle.write("【推断】金额公式中布尔字段的非零必要条件按Y/N域翻译；N不保证金额非零。空值、通配符及复杂表达式均保留待验证。\n\n")
        handle.write("【待验证】平台按账簿覆盖分类、模板生效选择、界面显示行号及所有业务金额条件。数据库ROWINDEX不等同F3页面行号。完整公式、辅助核算、pk和ts见entries.csv；分支条件见rules.csv；逐因素组合见trace.csv。\n\n")
        handle.write(f"结构化结果 {len(results)} 行，未解析分录 {unresolved} 行（见unresolved.csv）。\n\n")
        handle.write("| " + " | ".join(columns) + " |\n|" + "|".join("---" for _ in columns) + "|\n")
        for group in groups.values():
            row = group["row"]
            data = [
                row.get("单据", "") + "（" + row.get("交易类型编码", "") + "；" + row.get("账簿", "") + "）",
                row.get("分录", "") + " " + row.get("借贷", "") + "；组合 " + row.get("组合标识", ""),
                row.get("分类定义", "") + " / " + "；".join(sorted(group["factors"])),
                "；".join(sorted(group["fields"])),
                "；".join(field + "=" + value for field, value in sorted(group["values"])) +
                "；科目条件：" + row.get("科目分支条件", "") + "；金额条件：" + row.get("金额必要条件", "") +
                "；规则：" + ",".join(sorted(group["rules"])),
                row.get("目标科目", "") + " " + (row.get("科目路径", "") or row.get("科目名称", "")) +
                "；" + row.get("关联口径", ""),
            ]
            key = tuple(data)
            if key in seen:
                continue
            seen.add(key)
            handle.write("| " + " | ".join(value.replace("|", "\\|").replace("\n", "<br>") for value in data) + " |\n")


def cmd_trace(args):
    for name in ("account", "account_name"):
        value = getattr(args, name)
        if value and not NAME_RE.fullmatch(value):
            base.fail(f"--{name.replace('_', '-')} 只允许字母数字、下划线、斜杠、连字符和中文")
    if args.account and args.account_name:
        base.fail("--account 与 --account-name 只能选一个")
    if not (args.billtype or args.account or args.account_name):
        base.fail("至少提供 --billtype、--account 或 --account-name")
    base.normalize_list(args.billtype, "--billtype")
    base.normalize_list(args.viewcode, "--viewcode")
    base.normalize_list(args.org, "--org")
    if args.group and not base.VALUE_RE.fullmatch(args.group):
        base.fail("--group 只允许字母数字、下划线、斜杠、连字符")
    env_file = base.resolve_env_file(args.env)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    out = Path(args.out) if args.out else base.DEFAULT_OUT_ROOT / args.env / datetime.date.today().strftime("%Y%m%d") / "trace" / stamp
    out.mkdir(parents=True, exist_ok=True)
    snapshot = Path(args.snapshot) if args.snapshot else out / "source" / args.env / datetime.date.today().strftime("%Y%m%d")
    if not args.snapshot:
        for type_name in ("classdefine", "vouchertpl"):
            export_args = argparse.Namespace(env=args.env, group=args.group, billtype=args.billtype if type_name == "vouchertpl" else None,
                                             org=args.org if type_name == "vouchertpl" else None,
                                             viewcode=None, type=type_name, out_root=str(out / "source"))
            base.cmd_export(export_args)
    else:
        for type_name in ("classdefine", "vouchertpl"):
            manifest = json.loads((snapshot / type_name / "manifest.json").read_text(encoding="utf-8"))
            if manifest["env"] != args.env:
                base.fail("快照环境与 --env 不一致")
        if args.group or args.org:
            base.fail("--snapshot 模式不接受 --group/--org；请直接生成带范围过滤的新快照")
        manifests = [json.loads((snapshot / name / "manifest.json").read_text(encoding="utf-8")) for name in ("classdefine", "vouchertpl")]
        requested = set(base.normalize_list(args.billtype, "--billtype")[1])
        available = manifests[1]["filters"]["billtype"]
        if available != "*" and requested and not requested.issubset(set(available)):
            base.fail("请求的交易类型超出现有快照范围；请重新导出所需范围")
        if args.account or args.account_name:
            filters = manifests[1]["filters"]
            if filters["billtype"] != "*" and not args.billtype:
                base.fail("反向全库查询不能使用限制交易类型的快照；请补 --billtype 明确范围或使用全量快照")
    target_pks = None
    target_info = None
    if args.account or args.account_name:
        keyword = args.account_name or ""
        escaped = keyword.replace("\\", "\\\\").replace("_", "\\_")
        target_sql = base.SQL_DIR / "trace" / "01_target.sql"
        target_info = base.run_sql(env_file, target_sql, out / "target_accounts.csv", {
            "account": args.account or "*", "keyword": keyword or "*", "like_keyword": "%" + escaped + "%"})
        target_pks = {row["PK_ACCASOA"] for row in iter_csv(out / "target_accounts.csv")}
    start = time.time()
    count, unresolved = build_trace(snapshot, out, args, target_pks)
    manifests = {name: json.loads((snapshot / name / "manifest.json").read_text(encoding="utf-8"))
                 for name in ("classdefine", "vouchertpl")}
    manifest = {"tool": "bip-config-export trace", "env": args.env, "read_only": True,
                "generated_at": datetime.datetime.now().isoformat(), "snapshot": str(snapshot),
                "source_manifests": manifests, "filters": {key: getattr(args, key) for key in
                ("billtype", "viewcode", "account", "account_name", "group", "org")},
                "rows": count, "unresolved_rows": unresolved, "seconds": round(time.time() - start, 2),
                "target_query": {"rows": target_info[0], "seconds": target_info[1],
                                 "sql_sha256": base.sha256(base.SQL_DIR / "trace" / "01_target.sql")} if target_info else None,
                "notes": ["静态配置关联不是运行时制证结果", "快照日期及范围见source_manifests；目标科目字典为本次查询",
                          "同编码账簿候选明确标记，不冒充生效分类"]}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"追溯完成：{count} 行，未解析 {unresolved} 行 -> {out}")


def add_trace_parser(sub):
    parser = sub.add_parser("trace", help="双向追溯凭证分录、分类因素与业务选值（只读）")
    parser.add_argument("--env", default="test")
    parser.add_argument("--billtype", help="正向交易类型/单据类型编码，逗号分隔；反向可选缩小范围")
    parser.add_argument("--account", help="反向目标科目编码，精确匹配")
    parser.add_argument("--account-name", help="反向科目名称/全路径关键字，JDBC绑定LIKE")
    parser.add_argument("--viewcode", help="仅分析指定分类编码，逗号分隔")
    parser.add_argument("--group")
    parser.add_argument("--org")
    parser.add_argument("--snapshot", help="使用已有日期目录内classdefine和vouchertpl快照；范围及时间写入manifest")
    parser.add_argument("--out", help="输出目录，默认按微秒时间戳分开保存")
    parser.set_defaults(func=cmd_trace)
