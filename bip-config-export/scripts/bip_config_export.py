#!/usr/bin/env python3
"""BIP/NCC 配置只读导出与对比工具。

export: 导出转换模板(vochange)/分类定义(classdefine)/费用申请控制规则(mtappctrl) 为 UTF-8 CSV + manifest.json
diff:   按业务键对比两次导出，输出新增/删除/变更清单

只读：SQL 由 BipReadOnlyQuery.java 执行（只放行单条 SELECT/WITH，只读连接，结束时回滚），
过滤值一律作为绑定变量传入，并先经过白名单校验。本脚本不读取、不打印数据库密码。
"""
import argparse
import csv
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

csv.field_size_limit(sys.maxsize)

SKILL_DIR = Path(__file__).resolve().parent.parent
SQL_DIR = SKILL_DIR / "sql"
RUNNER = SKILL_DIR / "scripts" / "BipReadOnlyQuery.java"
CONFIG_DIR = Path.home() / ".config" / "bip"
DEFAULT_OUT_ROOT = Path(os.environ.get("BIP_EXPORT_ROOT", str(Path.home() / "Documents" / "bip-export")))
JAVA = os.environ.get("BIP_JAVA", "/opt/homebrew/opt/openjdk/bin/java")
DM_JAR = os.environ.get("BIP_DM_JAR", str(CONFIG_DIR / "tools" / "lib" / "DmJdbcDriver18.jar"))

VALUE_RE = re.compile(r"^[A-Za-z0-9_/-]+$")
ENV_RE = re.compile(r"^[a-z0-9_]+$")
TYPES = ("vochange", "classdefine", "mtappctrl", "vouchertpl")

HDR_KEY = ["GROUP_CODE", "SRC_BILLTYPE_CODE", "SRC_TRANSTYPE", "DEST_BILLTYPE_CODE", "DEST_TRANSTYPE", "BUSITYPE_CODE"]
SPEC = {
    "vouchertpl": [
        ("00_columns", ["TABLE_NAME", "COLUMN_NAME"]),
        ("01_template", ["GROUP_CODE", "BOOK_CODE", "SRC_BILLTYPE_CODE", "DES_BILLTYPE_CODE", "CODE"]),
        ("02_row", ["PK_TRANSTEMPLATE", "PK_TEMPLATEROW"]),
        ("03_cell", ["PK_TEMPLATEROW", "ATTRCODE", "COLUMNINDEX"]),
        ("04_assign", ["GROUP_CODE", "BOOK_CODE", "SRC_BILLTYPE_CODE", "TEMPLATE_CODE"]),
        ("05_classfactor", ["PK_CLASSFACTOR"]),
        ("06_billfield", ["PK_BILLTYPECODE", "PK_BILLTEMPLET", "TABLE_CODE", "ITEMKEY"]),
        ("08_cloudfield", ["PK_PAGE_TEMPLET", "AREA_CODE", "FIELDCODE"]),
        ("10_account_entity", ["ID"]),
    ],
    "vochange": [
        ("01_vochange_h", HDR_KEY),
        ("02_vochange_b", HDR_KEY + ["DEST_ATTR"]),
        ("03_vochange_s", HDR_KEY + ["SPLIT_BILLTYPE", "SPLIT_ITEM"]),
    ],
    "classdefine": [
        ("01_classdefine", ["BOOK_CODE", "DISPLAYCODE", "SRC_SYSTEM", "SRC_BILLTYPE", "DES_BILLTYPE"]),
        ("02_docview", ["ORG_CODE", "SETORG_CODE", "VIEWCODE"]),
        ("03_docview_b", ["ORG_CODE", "SETORG_CODE", "VIEWCODE"] + [f"FACTORVALUE{i}_CODE" for i in range(1, 10)]),
        ("04_docview_dict", ["PK", "SRC_TABLE"]),
        ("05_factor", ["GROUP_CODE", "PK_SYSTYPECODE", "DISPLAYNAME", "ENTITY_NAME"]),
        ("06_billfactor", ["GROUP_CODE", "ORG_CODE", "PK_BILLTYPE", "PK_SYSTYPECODE", "FACTOR_NAME", "ENTITY_ATTR"]),
    ],
    "mtappctrl": [
        ("01_cbill", ["GROUP_CODE", "ORG_CODE", "PK_TRADETYPE", "SRC_TRADETYPE"]),
        ("02_cfield", ["GROUP_CODE", "ORG_CODE", "PK_TRADETYPE", "FIELDCODE"]),
        ("03_param_er11", ["ORG_CODE", "INITCODE"]),
    ],
}
RAW_PK_COLUMNS = {"TS", "ENTITYID", "DESDOCID", "LINE_PK_ORG", "DEFAULTVALUE", "DESDOCVALUE"} | {f"FACTORVALUE{i}" for i in range(1, 10)}
DICT_PREFERENCE = ["bd_accasoa", "bd_defdoc", "bd_inoutbusiclass", "org_orgs", "org_dept", "bd_project", "bd_psndoc",
                   "bd_supplier", "bd_customer", "bd_currtype", "bd_material", "bd_marbasclass", "bd_balatype",
                   "bd_bankdoc", "bd_bankaccsub", "bd_cashflow", "bd_billtype", "bd_busitype", "resa_factorasoa",
                   "org_accountingbook"]


def fail(message):
    print(f"错误：{message}", file=sys.stderr)
    sys.exit(2)


def resolve_env_file(env):
    if not ENV_RE.match(env):
        fail("--env 只允许小写字母、数字和下划线")
    path = CONFIG_DIR / ("db.env" if env == "test" else f"db.{env}.env")
    if not path.is_file():
        fail(f"环境 {env} 的连接文件不存在：{path}\n"
             f"请先创建该文件（权限 600），内容为 DB_HOST/DB_PORT/DB_USER/DB_PASS 四行，建议使用只读账号。")
    return path


def normalize_list(raw, name):
    if raw in (None, "", "*"):
        return "*", []
    items = [item.strip() for item in raw.split(",") if item.strip()]
    for item in items:
        if not VALUE_RE.match(item):
            fail(f"{name} 的值 {item!r} 非法：只允许字母、数字、下划线、斜杠和连字符")
    return "," + ",".join(items) + ",", items


def run_sql(env_file, sql_file, out_file, params):
    cmd = [JAVA, "-cp", DM_JAR, str(RUNNER), str(env_file), str(sql_file), str(out_file)]
    cmd += [f"{key}={value}" for key, value in params.items()]
    started = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
    except subprocess.TimeoutExpired:
        fail(f"执行 {sql_file.name} 超过240秒，已停止；请缩小过滤范围")
    elapsed = round(time.time() - started, 2)
    if proc.returncode != 0:
        fail(f"执行 {sql_file.name} 失败：{proc.stderr.strip()[-2000:]}")
    match = re.search(r"rows=(\d+) ms=(\d+)", proc.stdout)
    rows = int(match.group(1)) if match else None
    query_ms = int(match.group(2)) if match else None
    return rows, elapsed, query_ms


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return reader.fieldnames or [], list(reader)


def write_csv(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def load_dict(path):
    _, rows = read_csv(path)
    rank = {name: idx for idx, name in enumerate(DICT_PREFERENCE)}
    best = {}
    for row in rows:
        current = best.get(row["PK"])
        if current is None or rank.get(row["SRC_TABLE"], 99) < rank.get(current["SRC_TABLE"], 99):
            best[row["PK"]] = row
    return best


def translate(lookup, value):
    if value in (None, "", "~"):
        return value or "", ""
    hit = lookup.get(value)
    if not hit:
        return value, ""
    return hit["CODE"], hit["NAME"]


def enrich_classdefine(type_dir):
    lookup = load_dict(type_dir / "04_docview_dict.csv")
    path = type_dir / "03_docview_b.csv"
    fields, rows = read_csv(path)
    extra = []
    for i in range(1, 10):
        extra += [f"FACTORVALUE{i}_CODE", f"FACTORVALUE{i}_NAME"]
    extra += ["DESDOCVALUE_CODE", "DESDOCVALUE_NAME", "DESDOCVALUE_DISPNAME"]
    for row in rows:
        for i in range(1, 10):
            row[f"FACTORVALUE{i}_CODE"], row[f"FACTORVALUE{i}_NAME"] = translate(lookup, row[f"FACTORVALUE{i}"])
        row["DESDOCVALUE_CODE"], row["DESDOCVALUE_NAME"] = translate(lookup, row["DESDOCVALUE"])
        row["DESDOCVALUE_DISPNAME"] = (lookup.get(row["DESDOCVALUE"]) or {}).get("EXTRA", "")
    used = [i for i in range(1, 10) if any(row[f"FACTORVALUE{i}"] not in ("", "~") for row in rows)]
    keep_extra = [col for col in extra if not col.startswith("FACTORVALUE") or int(col[11]) in used]
    head = fields[:fields.index("FACTORVALUE1")]
    write_csv(path, head + keep_extra + [f for f in fields if f not in head], rows)

    path = type_dir / "01_classdefine.csv"
    fields, rows = read_csv(path)
    for row in rows:
        row["DEFAULTVALUE_CODE"], row["DEFAULTVALUE_NAME"] = translate(lookup, row["DEFAULTVALUE"])
    pos = fields.index("DEFAULTVALUE")
    write_csv(path, fields[:pos] + ["DEFAULTVALUE_CODE", "DEFAULTVALUE_NAME"] + fields[pos:], rows)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cmd_export(args):
    env_file = resolve_env_file(args.env)
    grp = args.group or "*"
    if grp != "*" and not VALUE_RE.match(grp):
        fail("--group 只允许字母、数字、下划线、斜杠和连字符")
    bt, bt_items = normalize_list(args.billtype, "--billtype")
    view, view_items = normalize_list(args.viewcode, "--viewcode")
    org, org_items = normalize_list(args.org, "--org")
    params = {"grp": grp, "bt": bt, "viewcode": view, "org": org}
    filters = {"group": grp, "billtype": bt_items or "*", "viewcode": view_items or "*", "org": org_items or "*"}
    day = datetime.date.today().strftime("%Y%m%d")
    root = Path(args.out_root) / args.env / day
    types = TYPES if args.type == "all" else (args.type,)
    summary = []
    for type_name in types:
        type_dir = root / type_name
        type_dir.mkdir(parents=True, exist_ok=True)
        files = []
        type_started = time.time()
        for stem, keys in SPEC[type_name]:
            sql_file = SQL_DIR / type_name / f"{stem}.sql"
            out_file = type_dir / f"{stem}.csv"
            rows, seconds, query_ms = run_sql(env_file, sql_file, out_file, params)
            print(f"[{args.env}] {type_name}/{stem}: rows={rows} {seconds}s")
            files.append({"file": out_file.name, "sql": f"sql/{type_name}/{stem}.sql", "sql_sha256": sha256(sql_file),
                          "rows": rows, "seconds": seconds, "query_ms": query_ms, "business_key": keys})
        if type_name == "vouchertpl":
            from voucher_trace import enrich_voucher, export_direct_accounts
            derived = enrich_voucher(type_dir)
            files.append({"file": "07_entry.csv", "rows": derived, "derived": True,
                          "business_key": ["PK_TRANSTEMPLATE", "PK_TEMPLATEROW"]})
            accounts = export_direct_accounts(type_dir, env_file)
            files.append(accounts)
            print(f"[{args.env}] {type_name}/09_account: rows={accounts['rows']} {accounts['seconds']}s")
        if type_name == "classdefine":
            enrich_classdefine(type_dir)
        total_seconds = round(time.time() - type_started, 2)
        manifest = {
            "tool": "bip-config-export",
            "env": args.env,
            "env_file": str(env_file),
            "type": type_name,
            "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "filters": filters,
            "read_only": True,
            "total_seconds": total_seconds,
            "files": files,
            "notes": ["仅 SELECT；不含密码", "不同环境的配置差异需用 diff 核对"],
        }
        if type_name == "vouchertpl":
            _, columns = read_csv(type_dir / "00_columns.csv")
            present = {row["TABLE_NAME"] for row in columns}
            manifest["absent_tables"] = [name for name in ["FIP_TEMPLATECONTENT"] if name not in present]
            manifest["notes"].append("方向由非零借贷金额单元格推导；行号为数据库 ROWINDEX，不能等同界面显示行号")
        (type_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        summary.append((type_name, sum(f["rows"] or 0 for f in files), total_seconds, type_dir))
    print("\n汇总：")
    for type_name, rows, seconds, type_dir in summary:
        print(f"  {type_name}: {rows} 行, {seconds}s -> {type_dir}")


def compare_columns(fields, keys):
    return [f for f in fields if f not in keys and f not in RAW_PK_COLUMNS and not f.startswith("PK_")
            and not f.startswith("RAW_")]


def find_type_dirs(path):
    path = Path(path)
    if (path / "manifest.json").is_file():
        return {json.loads((path / "manifest.json").read_text(encoding="utf-8"))["type"]: path}
    found = {name: path / name for name in TYPES if (path / name / "manifest.json").is_file()}
    if not found:
        fail(f"{path} 下没有找到导出目录（缺 manifest.json）")
    return found


def index_rows(rows, keys):
    index = {}
    for row in rows:
        index.setdefault(tuple(row.get(k, "") for k in keys), []).append(row)
    return index


def diff_file(old_path, new_path, keys, changes, file_label):
    old_fields, old_rows = read_csv(old_path) if old_path.is_file() else ([], [])
    new_fields, new_rows = read_csv(new_path) if new_path.is_file() else ([], [])
    cols = [c for c in compare_columns(new_fields or old_fields, keys) if c in old_fields or not old_fields]
    old_idx, new_idx = index_rows(old_rows, keys), index_rows(new_rows, keys)
    stats = {"added": 0, "deleted": 0, "changed": 0, "old_rows": len(old_rows), "new_rows": len(new_rows)}

    def payload(row):
        return json.dumps({c: row.get(c, "") for c in cols}, ensure_ascii=False)

    for key in sorted(set(old_idx) | set(new_idx)):
        olds, news = old_idx.get(key, []), new_idx.get(key, [])
        key_text = "|".join(key)
        if len(olds) == 1 and len(news) == 1:
            row_changes = [(c, olds[0].get(c, ""), news[0].get(c, "")) for c in cols if olds[0].get(c, "") != news[0].get(c, "")]
            if row_changes:
                stats["changed"] += 1
                for col, before, after in row_changes:
                    changes.append([file_label, "变更", key_text, col, before, after])
            continue
        old_payloads = [payload(r) for r in olds]
        new_payloads = [payload(r) for r in news]
        for item in old_payloads:
            if item in new_payloads:
                new_payloads.remove(item)
            else:
                stats["deleted"] += 1
                changes.append([file_label, "删除", key_text, "", item, ""])
        for item in new_payloads:
            stats["added"] += 1
            changes.append([file_label, "新增", key_text, "", "", item])
    return stats


def cmd_diff(args):
    old_dirs, new_dirs = find_type_dirs(args.old), find_type_dirs(args.new)
    out_dir = Path(args.out) if args.out else Path(args.new) / f"diff_vs_{Path(args.old).parent.name}_{Path(args.old).name}"
    out_dir.mkdir(parents=True, exist_ok=True)
    changes, report = [], {"old": str(args.old), "new": str(args.new),
                           "generated_at": datetime.datetime.now().isoformat(timespec="seconds"), "files": {}}
    for type_name in TYPES:
        if type_name not in old_dirs or type_name not in new_dirs:
            continue
        for stem, keys in SPEC[type_name]:
            label = f"{type_name}/{stem}"
            stats = diff_file(old_dirs[type_name] / f"{stem}.csv", new_dirs[type_name] / f"{stem}.csv", keys, changes, label)
            report["files"][label] = stats
            print(f"{label}: 新增 {stats['added']} / 删除 {stats['deleted']} / 变更 {stats['changed']}"
                  f"（旧 {stats['old_rows']} 行, 新 {stats['new_rows']} 行）")
    with open(out_dir / "changes.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["FILE", "CHANGE_TYPE", "BUSINESS_KEY", "COLUMN", "OLD_VALUE", "NEW_VALUE"])
        writer.writerows(changes)
    (out_dir / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"对比结果：{out_dir}/changes.csv，汇总：{out_dir}/summary.json")


def main():
    parser = argparse.ArgumentParser(description="BIP/NCC 配置只读导出与对比")
    sub = parser.add_subparsers(dest="command", required=True)
    exp = sub.add_parser("export", help="只读导出配置")
    exp.add_argument("--env", default="test", help="test 使用 ~/.config/bip/db.env；其他使用 ~/.config/bip/db.<env>.env")
    exp.add_argument("--type", default="all", choices=TYPES + ("all",))
    exp.add_argument("--group", help="集团 pk 或编码，如 DEMO_GROUP")
    exp.add_argument("--billtype", help="单据类型/交易类型/来源系统编码，逗号分隔")
    exp.add_argument("--viewcode", help="分类定义 displaycode 或对照表 viewcode，逗号分隔")
    exp.add_argument("--org", help="组织/账簿类型/核算账簿编码，逗号分隔")
    exp.add_argument("--out-root", default=str(DEFAULT_OUT_ROOT))
    exp.set_defaults(func=cmd_export)
    dif = sub.add_parser("diff", help="按业务键对比两次导出")
    dif.add_argument("old", help="旧导出目录（日期目录或某类型目录）")
    dif.add_argument("new", help="新导出目录（与 old 同级）")
    dif.add_argument("--out", help="对比结果目录，默认在 new 下生成 diff_vs_*")
    dif.set_defaults(func=cmd_diff)
    from voucher_trace import add_trace_parser
    add_trace_parser(sub)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
