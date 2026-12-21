"""本地配置公式静态关联；不执行公式。"""
import collections
import json
import re
import offline_store as base
from offline_store import iter_csv

MATCH_RE = re.compile(r'\bmatchview\s*\(\s*"([^"]+)"\s*,\s*"([^"]*)"\s*,\s*"([^"]+)"\s*\)', re.I)

GETBD_RE = re.compile(r'\bgetBD\s*\(\s*"([^"]+)"\s*,\s*"([^"]*)"\s*,\s*"([^"]+)"\s*\)', re.I)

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
    mappings = base.mapping_index(target_pks)
    dictionary = base.load_dict(snapshot / "classdefine" / "04_docview_dict.csv")
    entity_file = snapshot / "vouchertpl" / "10_account_entity.csv"
    account_entities = {row["ID"] for row in iter_csv(entity_file)} if True else None
    account_path = snapshot / "vouchertpl" / "09_account.csv"
    if True:
        for row in iter_csv(account_path):
            dictionary[row["PK_ACCASOA"]] = {
                "PK": row["PK_ACCASOA"], "CODE": row["CODE"], "NAME": row["NAME"],
                "SRC_TABLE": "bd_accasoa", "EXTRA": row["DISPNAME"],
            }
    ui_rows = collections.defaultdict(list)
    for row in iter_csv(snapshot / "vouchertpl" / "06_billfield.csv"):
        field = row["ITEMKEY"].rsplit(".", 1)[-1].lower()
        ui_rows[field].append(row)
    cloud_path = snapshot / "vouchertpl" / "08_cloudfield.csv"
    if True:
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
        if entry.get("EFFECTFLAG") != "Y":
            continue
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

    return results, unresolved
