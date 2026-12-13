import argparse
import json
import re
import warnings
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import openpyxl


def extract_folder(folder, company_name, categories):
    period = re.search(r"(\d{4})年(\d{1,2})月", folder.name)
    if not period:
        raise ValueError(f"无法从文件夹名识别年月：{folder}")
    year, month = map(int, period.groups())
    if not 1 <= month <= 12:
        raise ValueError(f"无效月份：{month}")
    files = sorted(
        (path for path in folder.glob("*.xlsx") if not path.name.startswith("~$")),
        key=lambda path: (int(re.search(r"_(\d+)\.xlsx$", path.name).group(1))
                          if re.search(r"_(\d+)\.xlsx$", path.name) else 99999, path.name),
    )
    if not files:
        raise ValueError(f"未找到xlsx文件：{folder}")
    sources = []
    for path in files:
        file_period = re.search(r"(\d{4})年(\d{1,2})月", path.name)
        if file_period and tuple(map(int, file_period.groups())) != (year, month):
            raise ValueError(f"文件月份与文件夹不符：{path}")
        match = re.search(r"默认版本\((.*)\)_(\d+)\.xlsx$", path.name)
        if not match:
            raise ValueError(f"无法识别核算单元及编号，请检查导出命名：{path}")
        name, index = match.group(1), int(match.group(2))
        workbook = openpyxl.load_workbook(path, data_only=True)
        formula_book = openpyxl.load_workbook(path, data_only=False)
        try:
            if len(workbook.worksheets) != 1:
                raise ValueError(f"须检查多页签源表：{path}")
            sheet = workbook.active
            labels = ["预算项目", "当月报表数", "累计报表数"]
            candidates = []
            for row in sheet.iter_rows(min_row=1, max_row=min(20, sheet.max_row)):
                text = [cell.value.strip() if isinstance(cell.value, str) else cell.value for cell in row]
                if all(text.count(label) == 1 for label in labels):
                    candidates.append((row[0].row, [text.index(label) + 1 for label in labels]))
            if len(candidates) != 1:
                raise ValueError(f"表头不唯一或缺少目标列：{path}")
            header_row, columns = candidates[0]
            rows = []
            seen = set()
            for row in range(header_row + 1, sheet.max_row + 1):
                label = sheet.cell(row, columns[0]).value
                if not isinstance(label, str) or not any(category in label for category in categories):
                    continue
                if label in seen:
                    raise ValueError(f"重复科目：{path}，{label}")
                seen.add(label)
                values = [sheet.cell(row, col).value for col in columns[1:]]
                for col, value in zip(columns[1:], values):
                    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
                        raise ValueError(f"金额不是数值：{path}，行{row}列{col}：{value!r}")
                    if value is not None and not Decimal(str(value)).is_finite():
                        raise ValueError(f"金额不是有限数：{path}，行{row}列{col}")
                    if formula_book.active.cell(row, col).data_type == "f" and value is None:
                        raise ValueError(f"公式缺少缓存值，需先重算源文件：{path}，行{row}列{col}")
                rows.append({"label": label, "row": row, "values": values})
            if not rows:
                raise ValueError(f"没有匹配科目：{path}")
            sources.append({"name": name, "index": index, "file": str(path.resolve()),
                            "sheet": sheet.title, "columns": columns, "rows": rows})
        finally:
            workbook.close()
            formula_book.close()
    companies = [source for source in sources if
                 (source["name"] == company_name if company_name else source["index"] == 0)]
    if len(companies) != 1:
        raise ValueError("公司报表识别不唯一，请用 --company 指定核算单元名")
    company = companies[0]
    sources = [company] + [source for source in sources if source is not company]
    if len(sources) < 2 or len({source["name"] for source in sources}) != len(sources):
        raise ValueError("部门缺失或存在重名核算单元，请检查文件清单")
    labels = [row["label"] for row in company["rows"]]
    for source in sources[1:]:
        mapping = {row["label"]: row for row in source["rows"]}
        if set(mapping) != set(labels):
            raise ValueError(f"科目覆盖不一致：{source['name']}；缺少{set(labels)-set(mapping)}；多出{set(mapping)-set(labels)}")
        source["rows"] = [mapping[label] for label in labels]
    differences = []
    for index, row in enumerate(company["rows"]):
        for metric in (0, 1):
            total = sum((Decimal(str(source["rows"][index]["values"][metric] or 0))
                         for source in sources[1:]), Decimal(0))
            difference = (total - Decimal(str(row["values"][metric] or 0))).quantize(
                Decimal(".01"), rounding=ROUND_HALF_UP)
            if difference:
                differences.append({"label": row["label"], "metric": metric, "difference": float(difference)})
    return {"year": year, "month": month, "sources": sources, "differences": differences}


def main():
    parser = argparse.ArgumentParser(description="只读提取按月预算执行明细及独立核对结果")
    parser.add_argument("--folder", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--company")
    parser.add_argument("--category", action="append")
    args = parser.parse_args()
    warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")
    result = [extract_folder(folder, args.company, args.category or ["管理费用", "销售费用"])
              for folder in args.folder]
    result.sort(key=lambda item: (item["year"], item["month"]))
    if len({(item["year"], item["month"]) for item in result}) != len(result):
        raise ValueError("同一月份有多个文件夹，请先明确合并范围")
    if args.output.resolve() in {Path(source["file"]) for item in result for source in item["sources"]}:
        raise ValueError("输出路径不能覆盖源文件")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    for item in result:
        print(json.dumps({"period": f"{item['year']}-{item['month']:02}",
                          "sources": len(item["sources"]), "subjects": len(item["sources"][0]["rows"]),
                          "checks": len(item["sources"][0]["rows"]) * 2,
                          "differences": len(item["differences"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
