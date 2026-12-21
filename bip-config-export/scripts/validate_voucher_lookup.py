"""离线包验收，在本机重建工具目录保留，不进入分享包。

把离线查询的结果和同一批导出上的在线 trace 结果逐列对比，并检查包里没有密码、连接信息、
地址和执行账号。用法见 references/REFRESH-FROM-PROD.md。
"""
import argparse
import collections
import csv
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


SKILL = Path(__file__).resolve().parent.parent.parent / "bip-voucher-lookup"
TRACES = None
ARCHIVE = Path.cwd() / "bip-voucher-lookup.zip"
SNAPSHOT_DATE = ""
COMPARISON_FIELDS = [
    "模板pk", "分录pk", "分录", "借贷", "引用位置", "分类定义", "分类pk", "主属性pk",
    "对照表", "对照行pk", "组合标识", "影响因素", "因素pk", "字段", "字段名称",
    "取值", "取值名称", "取值pk", "目标科目", "科目名称", "科目路径", "科目pk",
    "目标类型", "科目分支条件", "金额必要条件", "关联口径", "确认等级", "待验证", "ts",
]


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        yield from csv.DictReader(handle)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalized(path, types, account=None, view=None):
    rules = {row["规则标识"]: row for row in records(path.parent / "rules.csv")}
    result = collections.Counter()
    for row in records(path):
        if row["账簿"].split(" ")[0] != "0002":
            continue
        if row["交易类型编码"] not in types:
            continue
        if account and row["目标科目"] != account:
            continue
        if view and row["分类定义"].split(" ")[0] != view:
            continue
        for field in ("科目分支条件", "金额必要条件"):
            if row.get(field, "").startswith("见rules.csv/"):
                rule_id = row[field].split("/")[-1]
                row[field] = rules[rule_id][field]
        result[tuple(row.get(field, "") for field in COMPARISON_FIELDS)] += 1
    return result


def package():
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ARCHIVE, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(SKILL.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts or path.name.startswith("."):
                continue
            relative = path.relative_to(SKILL)
            allowed = (
                len(relative.parts) == 1 and path.suffix == ".md"
                or relative.parts[0] == "scripts" and path.suffix == ".py"
                or relative.parts[0] == "references" and path.suffix == ".md"
                or relative.as_posix() in ("data/snapshot.sqlite3", "data/manifest.json", "data/README.md")
            )
            if allowed:
                archive.write(path, Path(SKILL.name) / relative)


def audit(folder):
    sensitive = re.compile(
        rb"DB_(?:PASS|USER|HOST|PORT)\s*=|DmJdbc|jdbc:(?:dm|oracle)://|gho_[A-Za-z0-9]+|\.config/bip",
        re.I,
    )
    address = re.compile(rb"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
    findings = []
    for path in folder.rglob("*"):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        data = path.read_bytes()
        if sensitive.search(data) or address.search(data):
            findings.append(str(path.relative_to(folder)))
    if findings:
        raise AssertionError("安全扫描失败，仅列文件：" + ", ".join(findings))
    return {"files_with_sensitive_tokens": 0, "files_with_address_patterns": 0}


def audit_principal(folder, root, env="test"):
    import bip_config_export as export
    result_file = root / "private-principal-audit.csv"
    export.run_sql(export.resolve_env_file(env),
                   export.SQL_DIR / "offline_audit" / "current_principal.sql", result_file, {})
    principal = next(records(result_file))["RUNTIME_PRINCIPAL"]
    result_file.unlink()
    if not principal:
        raise AssertionError("当前执行账号审计未返回结果")
    encoded = principal.lower().encode("utf-8")
    hits = []
    for path in folder.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            if encoded in path.read_bytes().lower():
                hits.append(str(path.relative_to(folder)))
    if hits:
        raise AssertionError("执行账号文本扫描命中，仅列文件：" + ", ".join(hits))
    return {"runtime_principal_text_absent": True}


def execute(folder, root, name, arguments, expect=0, site=False):
    output = root / "results" / name
    command = ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny network*)",
               sys.executable]
    if not site:
        command.append("-S")
    command.extend([str(folder / "scripts" / "lookup.py"), *arguments])
    if arguments[0] != "books" and "--book" in arguments:
        command.extend(["--out", str(output), "--preview", "2"])
    environment = {**os.environ, "HOME": str(root / "empty-home"),
                   "USERPROFILE": str(root / "empty-home"), "PYTHONDONTWRITEBYTECODE": "1"}
    environment.pop("PYTHONPATH", None)
    if site:
        try:
            import openpyxl
            import et_xmlfile
            environment["PYTHONPATH"] = os.pathsep.join(sorted({
                str(Path(openpyxl.__file__).resolve().parent.parent),
                str(Path(et_xmlfile.__file__).resolve().parent.parent),
            }))
        except ImportError:
            pass
    completed = subprocess.run(command, env=environment, cwd=root, capture_output=True, text=True, timeout=240)
    (root / "logs").mkdir(exist_ok=True)
    (root / "logs" / (name + ".txt")).write_text(completed.stdout + completed.stderr, encoding="utf-8")
    if completed.returncode != expect:
        raise AssertionError(f"{name} exited {completed.returncode}: {completed.stderr[-1500:]}")
    if SNAPSHOT_DATE not in completed.stdout or "上线前需用实际单据出一张凭证核对" not in completed.stdout:
        raise AssertionError(name + " 缺来源尾注")
    return output, completed.stdout


def main():
    global SKILL, TRACES, ARCHIVE, SNAPSHOT_DATE
    parser = argparse.ArgumentParser()
    parser.add_argument("--skill", default=str(SKILL), help="要验收的 bip-voucher-lookup 目录")
    parser.add_argument("--traces",
                        help="同一批导出上的在线 trace 基准目录，内含 forward-F3、reverse-220502 等六个子目录")
    parser.add_argument("--archive", default=str(ARCHIVE), help="打包输出的 zip 路径")
    parser.add_argument("--env", default="test", help="快照所用的连接环境，用于检查包里没有执行账号文本")
    parser.add_argument("--skip-principal-audit", action="store_true",
                        help="数据库已不可连接时跳过执行账号文本扫描；其他离线安全检查仍执行")
    parser.add_argument("--only-package", action="store_true")
    args = parser.parse_args()
    SKILL = Path(args.skill).expanduser().resolve()
    TRACES = Path(args.traces).expanduser().resolve() if args.traces else None
    ARCHIVE = Path(args.archive).expanduser().resolve()
    SNAPSHOT_DATE = json.loads((SKILL / "data" / "manifest.json").read_text(encoding="utf-8"))["snapshot_date"]
    package()
    if args.only_package:
        print(json.dumps({"zip_bytes": ARCHIVE.stat().st_size, "zip_sha256": digest(ARCHIVE)}))
        return
    if TRACES is None:
        parser.error("完整验收必须提供 --traces；只打包可用 --only-package")
    root = Path(tempfile.mkdtemp(prefix="bip-voucher-offline-"))
    (root / "empty-home").mkdir()
    with zipfile.ZipFile(ARCHIVE) as archive:
        archive.extractall(root / "unpacked")
    folder = root / "unpacked" / SKILL.name
    snapshot = folder / "data" / "snapshot.sqlite3"
    before = digest(snapshot)
    snapshot_info = json.loads((folder / "data" / "manifest.json").read_text(encoding="utf-8"))
    result = {
        "source": snapshot_info["source"], "date": snapshot_info["snapshot_date"],
        "network": "macOS sandbox-exec deny network*",
        "home": "empty", "python": "基础验收使用 -S，无第三方包",
        "security": audit(folder), "comparisons": {}, "commands": {},
    }
    if args.skip_principal_audit:
        result["security"]["runtime_principal_text_absent"] = "skipped"
    else:
        result["security"].update(audit_principal(folder, root, args.env))
    cases = [
        ("wl220502", ["by-account", "220502", "--book", "0002", "--billtype", "F3-Cxx-WL-201", "--viewcode", "AP_WLKM"],
         "validation-220502", {"F3-Cxx-WL-201"}, "220502", "AP_WLKM"),
        ("wl220301", ["by-account", "220301", "--book", "0002", "--billtype", "F3-Cxx-WL-201", "--viewcode", "AP_WLKM"],
         "reverse-220301", {"F3-Cxx-WL-201"}, "220301", "AP_WLKM"),
        ("deposit", ["by-account", "122104", "--book", "0002", "--billtype", "F3-Cxx-QT-001"],
         "reverse-yingshouyajin", {"F3-Cxx-QT-001"}, "122104", None),
        ("costwater", ["by-account", "660214", "--book", "0002", "--billtype", "264X-Cxx-010"],
         "reverse-shuifei", {"264X-Cxx-010"}, "660214", None),
        ("dailywater", ["by-account", "660214", "--book", "0002", "--billtype", "264X-Cxx-002"],
         "reverse-shuifei", {"264X"}, "660214", None),
        ("forwardwl", ["by-billtype", "F3-Cxx-WL-201", "--book", "0002", "--viewcode", "AP_WLKM"],
         "forward-F3", {"F3-Cxx-WL-201"}, None, "AP_WLKM"),
    ]
    for name, arguments, previous, source_types, account, view in cases:
        output, stdout = execute(folder, root, name, arguments)
        current_types = {"264X-Cxx-002"} if name == "dailywater" else source_types
        expected = normalized(TRACES / previous / "trace.csv", source_types, account, view)
        actual = normalized(output / "trace.csv", current_types, account, view)
        missing = expected - actual
        extra = actual - expected
        comparison = {
            "previous_rows_after_same_scope": sum(expected.values()),
            "offline_rows": sum(actual.values()),
            "missing": sum(missing.values()), "extra": sum(extra.values()),
            "key_fields_equal": actual == expected,
        }
        result["comparisons"][name] = comparison
        if actual != expected:
            (root / (name + "-difference.json")).write_text(json.dumps({
                "fields": COMPARISON_FIELDS, "missing": list(missing.items())[:3],
                "extra": list(extra.items())[:3],
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"DIFFERENCE {name}: {comparison}", flush=True)
        rows = list(records(output / "trace.csv"))
        if name in ("wl220502", "wl220301"):
            assert any(row.get("字段") == "$bodys.def88" and row.get("取值") == account and row.get("字段名称") == "往来科目" for row in rows)
            assert any(row.get("字段") == "#def2@" and row.get("取值") == "N" and row.get("字段名称") == "是否现结" for row in rows)
        if name == "dailywater":
            assert rows and all(row["继承说明"] == "继承自 264X" for row in rows)
            assert any(row.get("取值") == "010801" and row.get("目标科目") == "660214" for row in rows)
        result["commands"][name] = json.loads((output / "manifest.json").read_text())
        print(name + ": " + json.dumps(comparison, ensure_ascii=False), flush=True)
    template, stdout = execute(folder, root, "template", ["template", "264X-Cxx-002", "--book", "0002"])
    result["commands"]["template"] = json.loads((template / "manifest.json").read_text())
    template_rows = list(records(template / "template.csv"))
    assert len(template_rows) == 23
    assert not (template / "template.xlsx").exists()
    assert "4D19" in stdout and "继承自 264X" in stdout
    execute(folder, root, "books", ["books"])
    _, missing_book = execute(folder, root, "missing-book", ["by-account", "220502"], expect=2)
    assert "没有默认账簿" in missing_book
    _, ambiguous_book = execute(folder, root, "ambiguous-book", ["by-account", "水费", "--book", "人民币基准账簿"], expect=2)
    assert "请显式选择" in ambiguous_book
    with sqlite3.connect(snapshot.resolve().as_uri() + "?mode=ro", uri=True) as connection:
        book_name = connection.execute("SELECT NAME FROM books WHERE CODE=?", ("0002",)).fetchone()[0]
    chinese, _ = execute(folder, root, "chinese", ["by-account", "水费", "--book", book_name, "--category", "264"])
    assert list(records(chinese / "trace.csv"))
    result["commands"]["chinese"] = json.loads((chinese / "manifest.json").read_text())
    assert "264X" not in result["commands"]["chinese"]["effective_leaf_types"]
    forward_chinese, _ = execute(folder, root, "forward-chinese", ["by-billtype", "物流业务付款单", "--book", "0002", "--viewcode", "AP_WLKM"])
    assert normalized(forward_chinese / "trace.csv", {"F3-Cxx-WL-201"}) == normalized(
        root / "results" / "forwardwl" / "trace.csv", {"F3-Cxx-WL-201"})
    missing_path, missing_text = execute(folder, root, "missing-path", ["by-account", "000000000", "--book", "0002", "--billtype", "264X-Cxx-002"])
    assert "父类型" in missing_text
    malicious, _ = execute(folder, root, "binding", ["by-account", "x' OR 1=1 --", "--book", "0002", "--billtype", "F3-Cxx-WL-201"])
    assert not list(records(malicious / "trace.csv"))
    xlsx_output, _ = execute(folder, root, "xlsx", ["template", "264X-Cxx-002", "--book", "0002", "--viewcode", "FSSC008"], site=True)
    if (xlsx_output / "template.xlsx").exists():
        import openpyxl
        workbook = openpyxl.load_workbook(xlsx_output / "template.xlsx", read_only=True)
        assert workbook["业务模板"].max_row in (None, 25)
        assert len(list(workbook["业务模板"].values)) == 25
        workbook.close()
    result["xlsx_with_optional_dependency"] = (xlsx_output / "template.xlsx").exists()
    result["snapshot_unchanged"] = digest(snapshot) == before
    assert result["snapshot_unchanged"]
    result["snapshot_counts"] = json.loads((folder / "data" / "manifest.json").read_text())["rows"]
    result["zip_bytes"] = ARCHIVE.stat().st_size
    result["zip_sha256"] = digest(ARCHIVE)
    result["same_scope_comparisons_pass"] = all(row["key_fields_equal"] for row in result["comparisons"].values())
    (root / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("REPORT_ROOT=" + str(root), flush=True)
    print("ZIP_BYTES=" + str(ARCHIVE.stat().st_size), flush=True)
    if not result["same_scope_comparisons_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
