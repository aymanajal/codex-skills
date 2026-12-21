"""SQLite 本地只读存储和公式关联适配层。"""
import collections
import csv
import json
import sqlite3
from pathlib import Path


CONNECTION = None
SELECTED_ENTRIES = []


def load_snapshot_info():
    path = Path(__file__).resolve().parent.parent / "data" / "manifest.json"
    info = {}
    if path.exists():
        info = json.loads(path.read_text(encoding="utf-8"))
    source = info.get("source", "未标明来源")
    date = info.get("snapshot_date", "未标明日期")
    unresolved = info.get("dynamic_unresolved")
    unresolved_text = (
        f"全库有{unresolved}条动态公式未解析，反查不能保证穷尽；"
        if unresolved is not None else "动态公式未解析数量未统计，反查不能保证穷尽；"
    )
    footnote = (
        f"来源={source}，快照日期{date}；这是配置关联不是已生成的凭证；"
        "金额条件为公式文字翻译；运行时账簿覆盖和模板选择未验证；"
        + unresolved_text +
        "上线前需用实际单据出一张凭证核对。"
    )
    return source, date, footnote


SOURCE, DATE, FOOTNOTE = load_snapshot_info()
TABLES = {
    "01_classdefine.csv": "classes", "05_classfactor.csv": "classfactors",
    "06_billfactor.csv": "billfactors", "03_docview_b.csv": "mappings",
    "04_docview_dict.csv": "dictionary", "10_account_entity.csv": "account_entities",
    "09_account.csv": "direct_accounts", "06_billfield.csv": "legacy_fields",
    "08_cloudfield.csv": "cloud_fields", "07_entry.csv": "entries",
}
PRIORITY = [
    "bd_accasoa", "bd_defdoc", "bd_inoutbusiclass", "org_orgs", "org_dept",
    "bd_project", "bd_psndoc", "bd_supplier", "bd_customer", "bd_currtype",
    "bd_material", "bd_marbasclass", "bd_balatype", "bd_bankdoc", "bd_bankaccsub",
    "bd_cashflow", "bd_billtype", "bd_busitype", "resa_factorasoa", "org_accountingbook",
]


def connect(path):
    global CONNECTION
    CONNECTION = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    CONNECTION.row_factory = sqlite3.Row
    CONNECTION.execute("PRAGMA query_only=ON")
    return CONNECTION


def iter_csv(path):
    table = TABLES[Path(path).name]
    if table == "entries":
        yield from SELECTED_ENTRIES
    else:
        yield from (dict(row) for row in CONNECTION.execute('SELECT * FROM "' + table + '"'))


def read_csv(path):
    rows = list(iter_csv(path))
    columns = list(rows[0]) if rows else [
        item["name"] for item in CONNECTION.execute("PRAGMA table_info(entries)")
    ]
    return columns, rows


def write_csv(path, fields, rows):
    fields = list(dict.fromkeys([*fields, "来源", "快照日期", "尾注"]))
    with Path(path).open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "来源": SOURCE, "快照日期": DATE, "尾注": FOOTNOTE})


def normalize_list(raw, name):
    values = [item.strip() for item in (raw or "").split(",") if item.strip()]
    return raw, values


def load_dict(path):
    rank = {name: index for index, name in enumerate(PRIORITY)}
    result = {}
    for row in iter_csv(path):
        previous = result.get(row["PK"])
        if previous is None or rank.get(row["SRC_TABLE"], 99) < rank.get(previous["SRC_TABLE"], 99):
            result[row["PK"]] = row
    return result


def translate(dictionary, value):
    item = dictionary.get(value, {})
    return item.get("CODE", value or ""), item.get("NAME", "")


def mapping_index(target_pks):
    result = collections.defaultdict(list)
    if target_pks is not None:
        identifiers = sorted(target_pks)
        for offset in range(0, len(identifiers), 500):
            batch = identifiers[offset:offset + 500]
            placeholders = ",".join("?" for item in batch)
            for row in CONNECTION.execute(
                "SELECT * FROM mappings WHERE DESDOCVALUE IN (" + placeholders + ")", batch
            ):
                result[row["PK_CLASSVIEW"]].append(dict(row))
        return result
    for row in CONNECTION.execute("SELECT * FROM mappings"):
        result[row["PK_CLASSVIEW"]].append(dict(row))
    return result
