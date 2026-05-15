"""CLI 约束规则查看命令"""
import sys
import argparse
from pathlib import Path

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.constraint_engine import ConstraintSet, BusinessConstraintEngine


def list_constraints(constraint_set: ConstraintSet, verbose: bool = False) -> None:
    """列出所有约束规则"""
    if not constraint_set.constraints:
        print("当前没有加载任何约束规则。")
        return

    print(f"\n{'='*60}")
    print(f"共 {len(constraint_set.constraints)} 条约束规则")
    print(f"{'='*60}\n")

    msg_order_count = 0
    field_domain_count = 0
    cross_record_count = 0

    for i, c in enumerate(constraint_set.constraints, 1):
        ctype = type(c).__name__
        if ctype == "MessageOrderConstraint":
            msg_order_count += 1
            print(f"[{i}] 消息顺序约束: {c.name}")
            print(f"    描述: {c.description or '无'}")
            print(f"    规则: {c.before_type} → {c.after_type}")
            if c.max_interval_seconds:
                print(f"    最大间隔: {c.max_interval_seconds} 秒")
        elif ctype == "FieldDomainConstraint":
            field_domain_count += 1
            print(f"[{i}] 字段值域约束: {c.name}")
            print(f"    描述: {c.description or '无'}")
            print(f"    消息类型: {c.message_type}")
            print(f"    字段名: {c.field_name}")
            if c.allowed_values:
                vals = c.allowed_values[:5]
                suffix = "..." if len(c.allowed_values) > 5 else ""
                print(f"    允许值: {vals}{suffix}")
            if c.min_value is not None or c.max_value is not None:
                print(f"    范围: [{c.min_value}, {c.max_value}]")
        elif ctype == "CrossRecordConstraint":
            cross_record_count += 1
            print(f"[{i}] 跨记录约束: {c.name}")
            print(f"    描述: {c.description or '无'}")
            print(f"    字段名: {c.field_name}")
            print(f"    参照字段: {c.reference_field or '自身历史'}")
        print()

    if verbose:
        print(f"\n统计:")
        print(f"  消息顺序约束: {msg_order_count}")
        print(f"  字段值域约束: {field_domain_count}")
        print(f"  跨记录约束: {cross_record_count}")


def show_constraint(constraint_set: ConstraintSet, name: str) -> None:
    """显示指定约束规则的详细信息"""
    for c in constraint_set.constraints:
        if c.name == name:
            print(f"\n{'='*60}")
            print(f"约束规则详情: {c.name}")
            print(f"{'='*60}")
            print(f"类型: {type(c).__name__}")
            print(f"描述: {c.description or '无'}")

            ctype = type(c).__name__
            if ctype == "MessageOrderConstraint":
                print(f"在 {c.before_type} 之后，在 {c.after_type} 之前")
                print(f"最大间隔: {c.max_interval_seconds} 秒（若设置）")
            elif ctype == "FieldDomainConstraint":
                print(f"消息类型: {c.message_type}")
                print(f"字段名: {c.field_name}")
                print(f"允许值: {c.allowed_values}")
                print(f"范围: [{c.min_value}, {c.max_value}]")
            elif ctype == "CrossRecordConstraint":
                print(f"字段名: {c.field_name}")
                print(f"参照字段: {c.reference_field or '自身历史'}")
            print()
            return

    print(f"未找到名为 '{name}' 的约束规则。")


def validate_constraints(constraint_set: ConstraintSet) -> None:
    """验证约束规则的有效性"""
    print("\n开始验证约束规则...")

    engine = BusinessConstraintEngine()
    for c in constraint_set.constraints:
        engine.add_constraint(c)

    warnings = engine.get_conflict_warnings()

    if warnings:
        print(f"\n发现 {len(warnings)} 条冲突警告:")
        for w in warnings:
            print(f"  ⚠ {w}")
    else:
        print("✓ 未发现约束冲突")

    # 检查重复约束
    names = [c.name for c in constraint_set.constraints]
    duplicates = [n for n in names if names.count(n) > 1]
    if duplicates:
        print(f"\n⚠ 发现重复约束名称: {set(duplicates)}")
    else:
        print("✓ 无重复约束名称")

    print("\n验证完成。")


def interactive_view(constraint_file: str) -> None:
    """交互式查看约束规则"""
    import os

    constraint_path = Path(constraint_file)
    if not constraint_path.exists():
        # 尝试查找默认文件
        default_path = Path(__file__).parent.parent / "data" / "constraints" / "default.yaml"
        if default_path.exists():
            constraint_path = default_path
            print(f"使用默认约束文件: {constraint_path}")
        else:
            print(f"错误: 文件不存在 {constraint_file}")
            return

    constraint_set = ConstraintSet.from_yaml(str(constraint_path))

    print("\nHIS 接口业务约束规则浏览器")
    print("=" * 40)
    print("可用命令:")
    print("  list, l    - 列出所有约束")
    print("  show, s    - 查看指定约束详情")
    print("  validate   - 验证约束有效性")
    print("  stats      - 显示统计信息")
    print("  quit, q    - 退出")
    print()

    while True:
        try:
            cmd = input("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n退出。")
            break

        if cmd in ("quit", "q"):
            print("退出。")
            break
        elif cmd in ("list", "l"):
            list_constraints(constraint_set)
        elif cmd in ("stats", "st"):
            list_constraints(constraint_set, verbose=True)
        elif cmd in ("validate", "v"):
            validate_constraints(constraint_set)
        elif cmd in ("show", "s"):
            name = input("请输入约束名称: ").strip()
            if name:
                show_constraint(constraint_set, name)
            else:
                print("请输入有效的约束名称。")
        else:
            print("未知命令。请使用: list, show, validate, quit")


def main():
    parser = argparse.ArgumentParser(description="HIS 接口约束规则查看工具")
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # list 子命令
    list_parser = subparsers.add_parser("list", help="列出所有约束规则")
    list_parser.add_argument("-c", "--constraints", default=None, help="约束文件路径")
    list_parser.add_argument("-v", "--verbose", action="store_true", help="显示详细信息")

    # show 子命令
    show_parser = subparsers.add_parser("show", help="查看指定约束详情")
    show_parser.add_argument("-c", "--constraints", default=None, help="约束文件路径")
    show_parser.add_argument("name", help="约束名称")

    # validate 子命令
    validate_parser = subparsers.add_parser("validate", help="验证约束有效性")
    validate_parser.add_argument("-c", "--constraints", default=None, help="约束文件路径")

    # interactive 子命令
    interactive_parser = subparsers.add_parser("interactive", help="交互式查看约束")
    interactive_parser.add_argument("-c", "--constraints", default=None, help="约束文件路径")

    args = parser.parse_args()

    # 确定约束文件路径
    if args.constraints:
        constraint_path = Path(args.constraints)
    else:
        constraint_path = Path(__file__).parent.parent / "data" / "constraints" / "default.yaml"

    # 如果指定了文件且文件存在，加载约束
    constraint_set = None
    if constraint_path.exists():
        constraint_set = ConstraintSet.from_yaml(str(constraint_path))
    elif args.command != "interactive":
        print(f"警告: 找不到约束文件 {constraint_path}，使用空约束集")

    if constraint_set is None:
        constraint_set = ConstraintSet()

    if args.command == "list":
        list_constraints(constraint_set, args.verbose)
    elif args.command == "show":
        show_constraint(constraint_set, args.name)
    elif args.command == "validate":
        validate_constraints(constraint_set)
    elif args.command == "interactive":
        interactive_view(args.constraints or str(constraint_path))
    else:
        # 默认显示列表
        list_constraints(constraint_set)


if __name__ == "__main__":
    main()