#!/usr/bin/env python3
import argparse
from decimal import Decimal, InvalidOperation


def amount(value):
    try:
        return Decimal(value.replace(",", ""))
    except InvalidOperation as error:
        raise argparse.ArgumentTypeError(f"金额格式不正确: {value}") from error


def main():
    parser = argparse.ArgumentParser(description="核对单条申请明细的有效执行金额与余额")
    parser.add_argument("original", type=amount, help="申请金额")
    parser.add_argument("pre", type=amount, help="预占金额")
    parser.add_argument("current_exe", type=amount, help="当前执行金额")
    parser.add_argument("current_rest", type=amount, help="当前余额")
    parser.add_argument("valid_exe", type=amount, nargs="*", help="有效执行记录金额")
    args = parser.parse_args()

    expected_exe = sum(args.valid_exe, Decimal("0"))
    expected_rest = args.original - expected_exe - args.pre
    print(f"有效执行合计={expected_exe}")
    print(f"按金额计算余额={expected_rest}")
    print(f"当前执行差额={args.current_exe - expected_exe}")
    print(f"当前余额差额={args.current_rest - expected_rest}")
    if expected_rest < 0:
        print("警告：有效执行与预占合计超过申请金额，请先核实业务口径。")


if __name__ == "__main__":
    main()
