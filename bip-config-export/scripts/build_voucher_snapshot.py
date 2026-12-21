"""本机快照重建入口；只分享生成的离线目录，不分享本文件。

用法见 references/REFRESH-FROM-PROD.md。先用 bip_config_export.py export 导出 classdefine 和 vouchertpl，
再用本脚本把导出目录建成离线 SQLite 快照。
"""
import argparse
import ast
import csv
import hashlib
import json
import re
import sqlite3
from pathlib import Path

import bip_config_export as export


SOURCE = None
DESTINATION = Path(__file__).resolve().parent.parent.parent / "bip-voucher-lookup"
DEFAULT_LABELS = {"test": "测试库", "prod": "正式库"}
TABLES = {
    "classdefine/01_classdefine.csv": "classes",
    "classdefine/02_docview.csv": "views",
    "classdefine/03_docview_b.csv": "mappings",
    "classdefine/04_docview_dict.csv": "dictionary",
    "classdefine/05_factor.csv": "factor_dictionary",
    "classdefine/06_billfactor.csv": "billfactors",
    "vouchertpl/01_template.csv": "templates",
    "vouchertpl/05_classfactor.csv": "classfactors",
    "vouchertpl/06_billfield.csv": "legacy_fields",
    "vouchertpl/08_cloudfield.csv": "cloud_fields",
    "vouchertpl/10_account_entity.csv": "account_entities",
    "vouchertpl/09_account.csv": "direct_accounts",
    "vouchertpl/07_entry.csv": "entries",
    "offline_dictionary/01_billtype.csv": "billtypes",
    "offline_dictionary/02_inout.csv": "inout",
    "offline_dictionary/03_books.csv": "books",
    "offline_dictionary/04_account_catalog.csv": "account_catalog",
}
KEEP = {
    "templates": [
        "PK_TRANSTEMPLATE", "GROUP_CODE", "GROUP_NAME", "BOOK_CODE", "BOOK_NAME",
        "ACCTBOOK_SETOFBOOK_CODE", "SRC_BILLTYPE_CODE", "SRC_BILLTYPE_NAME",
        "PARENT_BILLTYPE", "DES_BILLTYPE_CODE", "DES_BILLTYPE_NAME", "CODE", "NAME",
        "EFFECTFLAG", "FACTOR1", "FACTOR2", "FACTOR3", "EXPMESSAGE1", "EXPMESSAGE2",
        "EXPMESSAGE3", "PK_GROUP", "PK_ORG", "TS",
    ],
    "mappings": [
        "PK_CLASSVIEW", "PK_CLASSVIEW_B", "DESDOCVALUE", "TS",
        *[f"FACTORVALUE{index}" for index in range(1, 10)],
    ],
    "cloud_fields": ["BASE_BILLTYPE_CODE", "AREA_CODE", "METASPACE", "FIELDCODE", "LABEL"],
    "legacy_fields": ["PK_BILLTYPECODE", "ITEMKEY", "METADATAPATH", "DEFAULTSHOWNAME"],
}
REDACTIONS = {"address_text_values": 0}
ADDRESS = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")


def sanitized(value):
    if ADDRESS.search(value):
        REDACTIONS["address_text_values"] += 1
        return ADDRESS.sub("[已移除地址文本]", value)
    return value


def import_csv(connection, filename, table):
    with filename.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = KEEP.get(table, reader.fieldnames)
        declaration = ",".join('"' + column + '" TEXT' for column in columns)
        connection.execute(f'CREATE TABLE "{table}" ({declaration})')
        fields = ",".join('"' + column + '"' for column in columns)
        marks = ",".join("?" for column in columns)
        connection.executemany(
            f'INSERT INTO "{table}" ({fields}) VALUES ({marks})',
            ([sanitized(row.get(column, "")) for column in columns] for row in reader),
        )
    return connection.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]


def write_core():
    original = (Path(__file__).parent / "voucher_trace.py").read_text()
    tree = ast.parse(original)
    names = {
        "split_args", "condition_paths", "human_condition", "amount_gates",
        "field_labels", "scope_classes", "build_trace",
    }
    segments = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            text = ast.get_source_segment(original, node)
            if node.name == "build_trace":
                text = text.replace(
                    '    mappings = collections.defaultdict(list)\n'
                    '    for row in iter_csv(snapshot / "classdefine" / "03_docview_b.csv"):\n'
                    '        mappings[row["PK_CLASSVIEW"]].append(row)',
                    '    mappings = base.mapping_index(target_pks)',
                )
                beginning = text.index('    if (out / "target_accounts.csv").exists():')
                ending = text.index('    ui_rows = ', beginning)
                text = text[:beginning] + text[ending:]
                text = text.replace("entity_file.exists()", "True")
                text = text.replace("account_path.exists()", "True")
                text = text.replace("cloud_path.exists()", "True")
                text = text.replace(
                    '    for entry in entries:\n',
                    '    for entry in entries:\n'
                    '        if entry.get("EFFECTFLAG") != "Y":\n'
                    '            continue\n',
                )
                text = text.replace(
                    '    write_business(out / "业务选值说明.md", results, args, len(unresolved))',
                    '',
                )
                text = text.replace('    return len(results), len(unresolved)',
                                    '    return results, unresolved')
            segments.append(text)
        elif isinstance(node, ast.Assign):
            identifiers = {target.id for target in node.targets if isinstance(target, ast.Name)}
            if identifiers.intersection({"MATCH_RE", "GETBD_RE", "TRACE_FIELDS"}):
                segments.append(ast.get_source_segment(original, node))
    prelude = (
        '"""本地配置公式静态关联；不执行公式。"""\n'
        'import collections\nimport json\nimport re\n'
        'import offline_store as base\n'
        'from offline_store import iter_csv\n\n'
    )
    (DESTINATION / "scripts" / "trace_core.py").write_text(
        prelude + "\n\n".join(segments) + "\n", encoding="utf-8"
    )


def main():
    global SOURCE, DESTINATION
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True,
                        help="export 命令生成的日期目录，需包含 classdefine/ 和 vouchertpl/")
    parser.add_argument("--env", default="test", help="补充字典使用的连接环境，应和 export 时一致")
    parser.add_argument("--destination", default=str(DESTINATION), help="输出的 bip-voucher-lookup 目录")
    parser.add_argument("--label", help="写入快照的来源说明，如 正式库")
    parser.add_argument("--date", help="快照日期 YYYY-MM-DD，默认取 --source 目录名的 YYYYMMDD")
    parser.add_argument("--unresolved", type=int,
                        help="全库动态公式未解析条数，取自全量 trace 的 unresolved.csv 行数；不填则记为未统计")
    parser.add_argument("--reuse-dictionaries", action="store_true")
    args = parser.parse_args()
    SOURCE = Path(args.source).expanduser().resolve()
    DESTINATION = Path(args.destination).expanduser().resolve()
    date = args.date
    if not date:
        stamp = SOURCE.name
        if not re.fullmatch(r"\d{8}", stamp):
            parser.error("--source 目录名不是 YYYYMMDD，请用 --date 指定快照日期")
        date = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:]}"
    label = args.label or DEFAULT_LABELS.get(args.env, args.env)
    if not (DESTINATION / "scripts" / "lookup.py").exists():
        parser.error("--destination 不是 bip-voucher-lookup 目录（缺 scripts/lookup.py）")
    supplemental = SOURCE / "offline_dictionary"
    supplemental.mkdir(exist_ok=True)
    if not args.reuse_dictionaries:
        for sql in sorted((export.SQL_DIR / "offline").glob("*.sql")):
            count, seconds, _ = export.run_sql(
                export.resolve_env_file(args.env), sql, supplemental / (sql.stem + ".csv"), {}
            )
            print(f"{sql.stem}: {count} rows, {seconds}s")
    (DESTINATION / "data").mkdir(parents=True, exist_ok=True)
    (DESTINATION / "scripts").mkdir(exist_ok=True)
    database = DESTINATION / "data" / "snapshot.sqlite3"
    if database.exists():
        database.unlink()
    connection = sqlite3.connect(database)
    counts = {}
    for relative, table in TABLES.items():
        counts[table] = import_csv(connection, SOURCE / relative, table)
        print(f"{table}: {counts[table]}")
    for table, column in [
        ("entries", "PK_TRANSTEMPLATE"), ("templates", "BOOK_CODE"),
        ("mappings", "PK_CLASSVIEW"), ("mappings", "DESDOCVALUE"),
        ("dictionary", "PK"), ("dictionary", "CODE"), ("dictionary", "NAME"),
        ("classes", "PK_CLASSMAINPROP"), ("entries", "SRC_BILLTYPE_CODE"),
        ("billtypes", "CODE"), ("books", "CODE"), ("account_catalog", "CODE"),
    ]:
        connection.execute(f'CREATE INDEX "idx_{table}_{column}" ON "{table}" ("{column}")')
    connection.commit()
    connection.execute("VACUUM")
    connection.close()
    write_core()
    manifest = {
        "source": label,
        "snapshot_date": date,
        "dictionary_export_date": date,
        "scope": "classdefine/vouchertpl 全量配置；科目账簿主键字典为配置中实际引用范围；科目编码目录全量",
        "rows": counts,
        "dynamic_unresolved": args.unresolved,
        "inheritance": "用户现场确认；产品 jar 匹配引擎未验证",
        "redactions": REDACTIONS,
        "sqlite_sha256": hashlib.sha256(database.read_bytes()).hexdigest(),
    }
    (DESTINATION / "data" / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
