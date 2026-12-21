#!/usr/bin/env python3
"""凭证配置离线查询。仅使用本地只读 SQLite，Python 3.9+。"""
import argparse
import collections
import csv
import datetime
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import offline_store as store
import trace_core as core


ROOT = Path(__file__).resolve().parent.parent
INHERITANCE_NOTE = "模板继承为用户现场确认；产品 jar 中的匹配引擎未验证。"


def select_exact_or_name(rows, text, code="CODE", name="NAME"):
    exact = [row for row in rows if row[code] == text]
    exact_name = [row for row in rows if row[name] == text]
    return exact or exact_name or [row for row in rows if text.casefold() in row[name].casefold()]


def billtypes(connection):
    grouped = collections.defaultdict(list)
    raw = list(connection.execute("SELECT * FROM billtypes ORDER BY CODE,PK"))
    id_codes = {row["PK"]: row["CODE"] for row in raw}
    for row in raw:
        grouped[row["CODE"]].append(dict(row))
    result = {}
    for code, rows in grouped.items():
        parents = {id_codes.get(row["PARENT"], row["PARENT"]) for row in rows
                   if row["PARENT"] not in ("", "~")}
        flags = {row["ISTRANSACTION"].upper() for row in rows}
        result[code] = {
            "CODE": code, "NAME": " / ".join(sorted({row["NAME"] for row in rows})),
            "PARENT": sorted(parents)[0] if len(parents) == 1 else "",
            "ISTRANSACTION": "Y" if flags == {"Y"} else "N",
            "AMBIGUOUS": len(parents) > 1 or len(flags) > 1,
        }
    return result


def ancestors(code, types):
    seen = set()
    while code and code not in seen:
        seen.add(code)
        yield code
        code = types.get(code, {}).get("PARENT", "")


def leaves(types):
    parents = {row["PARENT"] for row in types.values()}
    return [row for row in types.values()
            if row["ISTRANSACTION"] == "Y" and row["CODE"] not in parents and not row["AMBIGUOUS"]]


def book_choices(connection):
    return [dict(row) for row in connection.execute(
        "SELECT BOOK_CODE CODE,min(BOOK_NAME) NAME,count(*) TEMPLATES "
        "FROM templates WHERE EFFECTFLAG=? AND DES_BILLTYPE_CODE=? "
        "GROUP BY BOOK_CODE ORDER BY BOOK_CODE", ("Y", "C0")
    )]


def resolve_book(connection, text):
    choices = book_choices(connection)
    hits = select_exact_or_name(choices, text) if text else []
    if len(hits) != 1:
        print("请显式选择 --book；编码精确匹配，名称可以用中文关键字。没有默认账簿。")
        for row in hits or choices:
            print(f'{row["CODE"]}\t{row["NAME"]}\t凭证模板={row["TEMPLATES"]}')
        return None
    return hits[0]


def resolve_templates(connection, types, book, candidates):
    templates = [dict(row) for row in connection.execute(
        "SELECT * FROM templates WHERE BOOK_CODE=? AND EFFECTFLAG=?", (book, "Y")
    )]
    by_type = collections.defaultdict(list)
    for template in templates:
        by_type[template["SRC_BILLTYPE_CODE"]].append(template)
    resolved = collections.defaultdict(list)
    warnings = set()
    for leaf in candidates:
        chain = list(ancestors(leaf["CODE"], types))
        chosen = None
        for code in chain:
            available = by_type.get(code, [])
            for template in available:
                if template["DES_BILLTYPE_CODE"] != "C0":
                    warnings.add(
                        f'{code} 在账簿 {book} 的模板 {template["PK_TRANSTEMPLATE"]} '
                        f'目标={template["DES_BILLTYPE_CODE"]}，已排除；只展示凭证 C0。'
                    )
            voucher = [row for row in available if row["DES_BILLTYPE_CODE"] == "C0"]
            if voucher:
                chosen = code
                for template in voucher:
                    resolved[template["PK_TRANSTEMPLATE"]].append({
                        "交易类型编码": leaf["CODE"], "单据": leaf["NAME"],
                        "模板来源类型": code,
                        "继承说明": f"继承自 {code}" if code != leaf["CODE"] else "自身模板",
                        "父类型检查链": " → ".join(chain[:chain.index(code) + 1]),
                    })
                if len(voucher) > 1:
                    warnings.add(f"{code} 在账簿 {book} 有 {len(voucher)} 个凭证 C0 模板，均为候选，运行时选择待验证。")
                break
        if chosen is None:
            warnings.add(f'{leaf["CODE"]} 已先查自身及父类型 {" → ".join(chain)}；该账簿未找到生效凭证 C0 模板。')
    return resolved, sorted(warnings)


def target_accounts(connection, keyword):
    catalog = [dict(row) for row in connection.execute(
        "SELECT * FROM account_catalog WHERE CODE=?", (keyword,)
    )]
    if not catalog:
        catalog = [dict(row) for row in connection.execute(
            "SELECT * FROM account_catalog WHERE instr(NAME,?)>0 ORDER BY CODE", (keyword,)
        )]
    codes = {row["CODE"] for row in catalog}
    exact = [dict(row) for row in connection.execute(
        "SELECT PK,CODE,NAME,EXTRA FROM dictionary WHERE SRC_TABLE=? AND CODE=?",
        ("bd_accasoa", keyword),
    )]
    direct = [dict(row) for row in connection.execute(
        "SELECT PK_ACCASOA PK,CODE,NAME,DISPNAME EXTRA FROM direct_accounts WHERE CODE=?", (keyword,)
    )]
    if exact or direct:
        codes.add(keyword)
    if not codes:
        exact = [dict(row) for row in connection.execute(
            "SELECT PK,CODE,NAME,EXTRA FROM dictionary WHERE SRC_TABLE=? AND instr(NAME,?)>0",
            ("bd_accasoa", keyword),
        )]
        direct = [dict(row) for row in connection.execute(
            "SELECT PK_ACCASOA PK,CODE,NAME,DISPNAME EXTRA FROM direct_accounts WHERE instr(NAME,?)>0",
            (keyword,),
        )]
        codes.update(row["CODE"] for row in exact + direct)
    else:
        exact, direct = [], []
        for code in sorted(codes):
            exact.extend(dict(row) for row in connection.execute(
                "SELECT PK,CODE,NAME,EXTRA FROM dictionary WHERE SRC_TABLE=? AND CODE=?", ("bd_accasoa", code)
            ))
            direct.extend(dict(row) for row in connection.execute(
                "SELECT PK_ACCASOA PK,CODE,NAME,DISPNAME EXTRA FROM direct_accounts WHERE CODE=?", (code,)
            ))
    return {row["PK"] for row in exact + direct}, sorted(codes), catalog


def load_entries(connection, resolved):
    entries = []
    for template_pk in resolved:
        entries.extend(dict(row) for row in connection.execute(
            "SELECT * FROM entries WHERE PK_TRANSTEMPLATE=?", (template_pk,)
        ))
    return entries


def expand_rows(rows, resolved):
    for row in rows:
        for leaf in resolved.get(row["模板pk"], []):
            yield {**row, "源模板单据": row["交易类型编码"], **leaf}


def literal_reference(text, dictionary, classes):
    match = core.GETBD_RE.fullmatch(text)
    if match:
        item = dictionary.get(match.group(3))
        return ("取科目 " + item["CODE"] + " " + (item.get("EXTRA") or item["NAME"]),
                True) if item and item["SRC_TABLE"] == "bd_accasoa" else (text, False)
    match = core.MATCH_RE.fullmatch(text)
    if match:
        related = [row for row in classes if row["PK_CLASSMAINPROP"] == match.group(3)]
        views = " / ".join(sorted({row["VIEWCODE"] for row in related}))
        return f"按分类 {match.group(1)}（{match.group(2)}）及对照表 {views or '待确认'} 取值", True
    return text, False


def translate_formula(text, dictionary, classes, depth=0):
    text = (text or "").strip()
    if not text:
        return "空", True
    if depth > 12:
        return text, False
    translated, complete = literal_reference(text, dictionary, classes)
    if complete:
        return translated, True
    match = re.match(r"iif\s*\(", text, re.I)
    if match:
        args, ending = core.split_args(text, text.index("("))
        if len(args) == 3 and ending == len(text) - 1:
            yes, yes_ok = translate_formula(args[1][0], dictionary, classes, depth + 1)
            no, no_ok = translate_formula(args[2][0], dictionary, classes, depth + 1)
            return f"若 {core.human_condition(args[0][0], True)}，则 {yes}；否则 {no}", yes_ok and no_ok
    if re.fullmatch(r"-?\d+(\.\d+)?|[$#][\w.]+@|@[\w.]+@", text):
        return text, True
    return text, False


def template_rows(entries, resolved, trace):
    dictionary = store.load_dict(Path("04_docview_dict.csv"))
    for row in store.iter_csv(Path("09_account.csv")):
        dictionary[row["PK_ACCASOA"]] = {
            "CODE": row["CODE"], "NAME": row["NAME"], "EXTRA": row["DISPNAME"], "SRC_TABLE": "bd_accasoa",
        }
    classes = list(store.iter_csv(Path("01_classdefine.csv")))
    by_entry = collections.defaultdict(list)
    for row in trace:
        if row.get("引用位置") in ("科目", "科目直接getBD", "DEBIT_FORMULA", "LOCAL_DEBIT_FORMULA",
                                    "CREDIT_FORMULA", "LOCAL_CREDIT_FORMULA"):
            by_entry[(row["分录pk"], row["交易类型编码"])].append(row)
    for entry in entries:
        account, parsed = translate_formula(entry["ACCOUNT_FORMULA"], dictionary, classes)
        amounts = []
        for key, label in [
            ("DEBIT_FORMULA", "借方"), ("LOCAL_DEBIT_FORMULA", "本币借方"),
            ("CREDIT_FORMULA", "贷方"), ("LOCAL_CREDIT_FORMULA", "本币贷方"),
        ]:
            if entry[key]:
                text, understood = translate_formula(entry[key], dictionary, classes)
                amounts.append(label + "：" + text + ("" if understood else "【未解析，保留公式】"))
        for leaf in resolved[entry["PK_TRANSTEMPLATE"]]:
            linked = by_entry[(entry["PK_TEMPLATEROW"], leaf["交易类型编码"])]
            combinations = {row.get("组合标识", "") for row in linked}
            factors = sorted({
                row.get("字段", "") + "（" + row.get("字段名称", "") + "）"
                for row in linked if row.get("字段") and row.get("影响因素") != "金额分支必要条件"
            })
            targets = sorted({
                row.get("目标科目", "") + " " +
                (row.get("科目路径") or row.get("科目名称", "")) for row in linked
            })
            associations = sorted({row.get("关联口径", "") for row in linked if row.get("关联口径")})
            target_text = " / ".join(targets[:6])
            if len(targets) > 6:
                target_text += f"……共{len(targets)}个配置候选目标，完整清单见trace.csv"
            if factors:
                detail = (
                    "对照字段：" + "；".join(factors) +
                    f"；共{len(combinations)}个对照组合。按本分录pk查trace.csv，"
                    "同一组合标识内各因素同时满足；不得跨组合拼取值。"
                )
            else:
                detail = "见科目及金额原公式；实际可达性待验证。"
            yield {
                **leaf, "账簿": entry["BOOK_CODE"] + " " + entry["BOOK_NAME"],
                "分录": entry["ROWINDEX"], "借贷": entry["DIRECTION"],
                "取哪个科目": account + ("；配置目标示例：" + target_text if targets else ""),
                "什么条件生效": detail,
                "分类及取值解释": account, "解析状态": "规则化翻译" if parsed else "未解析",
                "金额文字说明": "；".join(amounts),
                "关联口径": "；".join(associations),
                "科目原公式": entry["ACCOUNT_FORMULA"],
                "借方原公式": entry["DEBIT_FORMULA"], "本币借方原公式": entry["LOCAL_DEBIT_FORMULA"],
                "贷方原公式": entry["CREDIT_FORMULA"], "本币贷方原公式": entry["LOCAL_CREDIT_FORMULA"],
                "摘要原公式": entry["SUMMARY_FORMULA"],
                "模板条件原文": entry["TEMPLATE_FACTORS"],
                "辅助核算原公式": entry["AUXILIARY_FORMULAS"],
                "对照组合数": len(combinations), "模板pk": entry["PK_TRANSTEMPLATE"], "分录pk": entry["PK_TEMPLATEROW"],
            }


def markdown(path, rows, columns, warnings, heading):
    def cell(value):
        return str(value).replace("|", "\\|").replace("\r", "").replace("\n", "<br>")
    with path.open("w", encoding="utf-8") as handle:
        handle.write(f"# {heading}\n\n来源：{store.SOURCE}；快照日期：{store.DATE}。\n\n")
        handle.write(INHERITANCE_NOTE + "\n\n")
        for warning in warnings:
            handle.write("- " + warning + "\n")
        handle.write("\n| " + " | ".join(columns) + " |\n|" + "|".join("---" for column in columns) + "|\n")
        for row in rows:
            handle.write("| " + " | ".join(cell(row.get(column, "")) for column in columns) + " |\n")
        handle.write("\n" + store.FOOTNOTE + "\n")


def write_xlsx(path, rows, fields, warnings):
    try:
        from openpyxl import Workbook
    except ImportError:
        return False
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("业务模板")
    sheet.append([store.SOURCE, store.DATE])
    sheet.append(fields)
    for row in rows:
        values = [str(row.get(field, "")) for field in fields]
        sheet.append(["'" + value if value.startswith(("=", "+", "-", "@")) else value for value in values])
    notes = workbook.create_sheet("说明")
    for note in [store.FOOTNOTE, INHERITANCE_NOTE, *warnings]:
        notes.append([note])
    workbook.save(path)
    return True


def parser():
    result = argparse.ArgumentParser(description="纯本地只读凭证配置查询；Python 3.9+")
    commands = result.add_subparsers(dest="command", required=True)
    for command in ("by-account", "by-billtype", "template"):
        sub = commands.add_parser(command)
        sub.add_argument("keyword", nargs="?", help="编码精确匹配或中文名称关键字")
        sub.add_argument("--account", help="by-account 的目标科目，也支持中文关键字")
        sub.add_argument("--billtype", help="by-billtype/template 的单据类型")
        sub.add_argument("--book", help="必须显式选择；省略会打印账簿选项")
        sub.add_argument("--category", help="限定类别，如 F3、264、F2 或中文名称关键字")
        sub.add_argument("--viewcode", help="可选分类编码精确过滤，多个用逗号隔开")
        sub.add_argument("--out", type=Path, help="本机输出目录")
        sub.add_argument("--preview", type=int, default=8, help="终端预览行数，文件始终保留全量")
    commands.add_parser("books", help="列出快照中可查询的账簿")
    return result


def main():
    args = parser().parse_args()
    snapshot = ROOT / "data" / "snapshot.sqlite3"
    if not snapshot.is_file():
        print(
            "错误：缺少本地快照 data/snapshot.sqlite3。公开源码版不含业务数据。\n"
            "请按 bip-config-export/references/REFRESH-FROM-PROD.md "
            "从授权的正式/测试库生成快照，说明见 data/README.md。",
            file=sys.stderr,
        )
        return 2
    print(f"来源：{store.SOURCE}；快照日期：{store.DATE}。", flush=True)
    connection = store.connect(snapshot)
    try:
        if args.command == "books":
            for row in book_choices(connection):
                print(f'{row["CODE"]}\t{row["NAME"]}\t{row["TEMPLATES"]}')
            return 0
        book = resolve_book(connection, args.book)
        if book is None:
            return 2
        keyword = args.keyword or (args.account if args.command == "by-account" else args.billtype)
        if not keyword:
            print("请传入科目或单据类型编码/中文关键字。")
            return 2
        types = billtypes(connection)
        candidates = leaves(types)
        warnings = []
        if args.category:
            category = "264X" if args.category == "264" else args.category
            categories = select_exact_or_name(list(types.values()), category)
            codes = {row["CODE"] for row in categories}
            candidates = [row for row in candidates if codes.intersection(ancestors(row["CODE"], types))]
        target_pks = None
        target_codes = []
        if args.command == "by-account":
            target_pks, target_codes, catalog = target_accounts(connection, keyword)
            print("目标科目编码：" + (", ".join(target_codes) or "未找到"))
            if target_codes and not target_pks:
                warnings.append("科目目录有此编码，但配置引用范围字典未命中；动态公式路径仍不能排除。")
            if args.billtype:
                matched_types = select_exact_or_name(list(types.values()), args.billtype)
                selected_codes = {row["CODE"] for row in matched_types}
                candidates = [row for row in candidates if selected_codes.intersection(ancestors(row["CODE"], types))]
        else:
            matched = select_exact_or_name(list(types.values()), keyword)
            codes = {row["CODE"] for row in matched}
            candidates = [row for row in candidates if codes.intersection(ancestors(row["CODE"], types))]
            for row in matched:
                if row["ISTRANSACTION"] != "Y":
                    warnings.append(f'{row["CODE"]} 是单据类型（istransaction=N），不能直接填单；只列继承它的末级交易类型。')
                if row["AMBIGUOUS"]:
                    warnings.append(f'{row["CODE"]} 字典存在父类型或交易标志冲突，需核对，不能自动作为可选末级类型。')
            if not matched:
                warnings.append("字典中未找到该类型或名称。")
        resolved, template_warnings = resolve_templates(connection, types, book["CODE"], candidates)
        warnings.extend(template_warnings)
        entries = load_entries(connection, resolved)
        store.SELECTED_ENTRIES = entries
        output = args.out or (Path.cwd() / "lookup-output" /
                             (args.command + "_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")))
        if output.resolve() == (ROOT / "data").resolve():
            print("输出目录不能是快照 data 目录。")
            return 2
        output.mkdir(parents=True, exist_ok=True)
        trace_args = SimpleNamespace(billtype=None, viewcode=args.viewcode, env="test")
        raw_results, unresolved = core.build_trace(ROOT, output, trace_args, target_pks)
        expanded = list(expand_rows(raw_results, resolved))
        unresolved_expanded = list(expand_rows(unresolved, resolved))
        store.write_csv(output / "trace.csv",
                        [*core.TRACE_FIELDS, "源模板单据", "模板来源类型", "继承说明", "父类型检查链"], expanded)
        store.write_csv(output / "unresolved.csv",
                        [*core.TRACE_FIELDS, "源模板单据", "模板来源类型", "继承说明", "父类型检查链"], unresolved_expanded)
        if not raw_results:
            warnings.append("已按所选账簿检查自身及父类型后，未找到可解析配置路径；不代表动态公式没有路径。")
        if args.command == "template":
            rows = list(template_rows(entries, resolved, expanded))
            fields = list(rows[0]) if rows else ["交易类型编码", "继承说明", "账簿", "借贷", "取哪个科目", "什么条件生效"]
            store.write_csv(output / "template.csv", fields, rows)
            columns = ["交易类型编码", "继承说明", "分录", "借贷", "取哪个科目", "什么条件生效", "解析状态", "金额文字说明"]
            markdown(output / "template.md", rows, columns, warnings, "记账模板业务版")
            xlsx = write_xlsx(output / "template.xlsx", rows, fields, warnings)
        else:
            rows = expanded
            columns = ["单据", "交易类型编码", "继承说明", "账簿", "分录", "借贷", "分类定义",
                       "影响因素", "字段", "字段名称", "取值", "取值名称", "目标科目", "组合标识"]
            markdown(output / "result.md", rows, columns, warnings, "凭证配置查询结果")
            xlsx = False
        summary = {
            "source": store.SOURCE, "snapshot_date": store.DATE,
            "command": args.command, "keyword": keyword, "book": book["CODE"],
            "target_codes": target_codes, "source_trace_rows": len(raw_results),
            "expanded_trace_rows": len(expanded), "source_unresolved": len(unresolved),
            "effective_leaf_types": sorted({row["交易类型编码"] for items in resolved.values() for row in items}),
            "template_candidates": len(resolved), "selected_entries": len(entries),
            "report_rows": len(rows), "xlsx_generated": xlsx,
            "warnings": warnings, "inheritance_note": INHERITANCE_NOTE, "footnote": store.FOOTNOTE,
        }
        (output / "manifest.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f'账簿：{book["CODE"]} {book["NAME"]}；模板候选={len(resolved)}；分录={len(entries)}')
        print(f"原模板逐因素行={len(raw_results)}；继承展开后={len(expanded)}；未解析分录={len(unresolved)}")
        print("\t".join(columns))
        for row in rows[:max(0, args.preview)]:
            print("\t".join(str(row.get(column, "")).replace("\n", " ") for column in columns))
        for warning in warnings:
            print("说明：" + warning)
        print("输出目录：" + str(output.resolve()))
        return 0
    finally:
        connection.close()
        print(INHERITANCE_NOTE)
        print(store.FOOTNOTE)


if __name__ == "__main__":
    sys.exit(main())
