import json
import sys
from decimal import Decimal, ROUND_HALF_UP

import openpyxl


def verify(data_path, workbook_path):
    with open(data_path, encoding="utf-8") as source:
        data = json.load(source)
    values = openpyxl.load_workbook(workbook_path, data_only=True)
    formulas = openpyxl.load_workbook(workbook_path, data_only=False)
    try:
        assert values.sheetnames == [f"{item['year']}年{item['month']}月" for item in data]
        for item in data:
            sheet = values[f"{item['year']}年{item['month']}月"]
            formula_sheet = formulas[sheet.title]
            departments = item["sources"][1:]
            company = item["sources"][0]
            size = len(departments) + 4
            assert sheet.max_row == 8 + len(company["rows"])
            assert sheet.max_column == 2 + size * 2
            assert sheet.freeze_panes == "C9"
            assert len(formula_sheet.tables) == 1
            source_sum = Decimal(0)
            saved_sum = Decimal(0)
            unequal = 0
            for index, company_row in enumerate(company["rows"]):
                row = index + 9
                assert sheet.cell(row, 2).value == company_row["label"]
                for metric in (0, 1):
                    start = 3 + metric * size
                    for offset, source in enumerate(departments + [company]):
                        expected = source["rows"][index]["values"][metric]
                        actual = sheet.cell(row, start + offset).value
                        assert actual == expected, (sheet.title, row, start + offset, actual, expected)
                        source_sum += Decimal(str(expected or 0))
                        saved_sum += Decimal(str(actual or 0))
                    total_col = start + len(departments) + 1
                    total = sum((Decimal(str(src["rows"][index]["values"][metric] or 0))
                                 for src in departments), Decimal(0))
                    expected_difference = (total - Decimal(str(company_row["values"][metric] or 0))).quantize(
                        Decimal(".01"), rounding=ROUND_HALF_UP)
                    assert abs(total - Decimal(str(sheet.cell(row, total_col).value))) < Decimal(".000001")
                    assert Decimal(str(sheet.cell(row, total_col + 1).value)) == expected_difference
                    assert sheet.cell(row, total_col + 2).value == ("是" if expected_difference == 0 else "否")
                    assert all(formula_sheet.cell(row, col).data_type == "f"
                               for col in range(total_col, total_col + 3))
                    unequal += expected_difference != 0
            assert source_sum == saved_sum
            assert unequal == len(item["differences"])
            print(json.dumps({"sheet": sheet.title, "checks": len(company["rows"]) * 2,
                              "differences": unequal, "saved_values_verified": True}, ensure_ascii=False))
    finally:
        values.close()
        formulas.close()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python verify.py data.json output.xlsx")
    verify(*sys.argv[1:])
