"""HIS Log Synthesizer - 命令行入口"""
import sys
import argparse
from datetime import datetime, timedelta
from pathlib import Path

from src.models import GenerationConfig, LogEntry
from src.schema_parser import JSONSchemaParser, XSDSchemaParser
from src.constraint_engine import ConstraintSet, BusinessConstraintEngine
from src.log_generator import LogSynthesizer
from src.fault_injector import FaultInjector, SemanticFaultInjector
from src.version import __version__

# 导入 faker 用于数据生成
try:
    from faker import Faker
    HAS_FAKER = True
except ImportError:
    HAS_FAKER = False


def generate_logs(args):
    """生成合成日志"""
    # 加载 Schema
    schemas = []
    if args.schema:
        schema_path = Path(args.schema)
        if schema_path.suffix.lower() in (".yaml", ".yml", ".json"):
            parser = JSONSchemaParser()
            try:
                schemas = parser.parse_file(str(schema_path))
                print(f"✓ 成功加载 {len(schemas)} 个消息类型")
            except Exception as e:
                print(f"✗ Schema 解析失败: {e}")
                return 1
        elif schema_path.suffix.lower() == ".xsd":
            parser = XSDSchemaParser()
            try:
                schemas = parser.parse_file(str(schema_path))
                print(f"✓ 成功加载 {len(schemas)} 个消息类型")
            except Exception as e:
                print(f"✗ XSD 解析失败: {e}")
                return 1

    # 加载约束
    constraints = BusinessConstraintEngine()
    if args.constraints:
        try:
            constraints.load_constraints(args.constraints)
            print(f"✓ 成功加载 {len(constraints.get_constraints())} 条约束规则")
        except Exception as e:
            print(f"✗ 约束加载失败: {e}")
            return 1

    # 配置生成参数
    config = GenerationConfig()
    config.record_count = args.count or 100
    config.fault_ratio = args.fault_rate or 0.0
    if args.seed is not None:
        config.random_seed = args.seed

    if args.start_time:
        try:
            config.start_time = datetime.fromisoformat(args.start_time)
        except ValueError:
            print(f"✗ 无效的起始时间格式: {args.start_time}")
            return 1
    else:
        config.start_time = datetime.now()

    # 生成日志
    synthesizer = LogSynthesizer(config=config)

    if args.validate_only:
        print("✓ Schema 和约束验证通过")
        return 0

    # 进度回调
    def progress(current, total):
        if current % 100 == 0:
            print(f"  生成进度: {current}/{total}")

    print(f"开始生成 {config.record_count} 条日志...")

    try:
        if schemas:
            entries = synthesizer.generate_sequence(
                schemas=schemas,
                constraints=constraints,
                config=config,
                progress_callback=progress if args.verbose else None,
            )
        else:
            # 无 Schema 时使用默认生成
            entries = synthesizer.generate_sequence(
                schemas=[],
                constraints=constraints,
                config=config,
                progress_callback=progress if args.verbose else None,
            )
    except Exception as e:
        print(f"✗ 生成失败: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1

    # 故障注入
    if args.fault_rate and args.fault_rate > 0:
        print(f"注入故障 (率: {args.fault_rate})...")
        injector = FaultInjector(fault_rate=args.fault_rate, seed=args.seed)
        entries = injector.inject_batch_faults(entries, {"null_rate": args.fault_rate})

    # 输出
    if args.summary:
        print("\n生成摘要:")
        print(f"  总记录数: {len(entries)}")
        if entries:
            msg_types = {}
            for e in entries:
                msg_types[e.message_type] = msg_types.get(e.message_type, 0) + 1
            print(f"  消息类型分布: {msg_types}")
            anomalies = sum(1 for e in entries if e.is_anomaly)
            print(f"  异常记录数: {anomalies}")
        return 0

    # 写入文件
    output_path = Path(args.output) if args.output else None

    if output_path:
        suffix = output_path.suffix.lower()
        if suffix == ".jsonl":
            with open(output_path, "w", encoding="utf-8") as f:
                for entry in entries:
                    f.write(entry.model_dump_json() + "\n")
        elif suffix == ".json":
            import json
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump([entry.model_dump() for entry in entries], f, ensure_ascii=False, indent=2)
        elif suffix == ".csv":
            import csv
            if entries:
                with open(output_path, "w", encoding="utf-8", newline="") as f:
                    # 获取所有字段
                    fieldnames = set()
                    for entry in entries:
                        fieldnames.update(entry.values.keys())
                    fieldnames = sorted(fieldnames)
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    for entry in entries:
                        row = entry.values.copy()
                        row["timestamp"] = entry.timestamp.isoformat()
                        row["message_type"] = entry.message_type
                        row["is_anomaly"] = entry.is_anomaly
                        writer.writerow(row)
        else:
            # 默认 JSON
            import json
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump([entry.model_dump() for entry in entries], f, ensure_ascii=False, indent=2)

        print(f"✓ 已保存到 {output_path}")
        if args.verbose:
            print(f"  文件大小: {output_path.stat().st_size} bytes")
    else:
        # 输出到 stdout
        import json
        for entry in entries:
            print(entry.model_dump_json())

    return 0


def validate_schemas(args):
    """验证 Schema 和约束"""
    import json
    from src.constraint_engine import (
        ConstraintSet,
        BusinessConstraintEngine,
        MessageOrderConstraint,
        FieldDomainConstraint,
        CrossRecordConstraint,
    )

    def get_constraint_type(c):
        if isinstance(c, MessageOrderConstraint):
            return "message_order"
        elif isinstance(c, FieldDomainConstraint):
            return "field_domain"
        elif isinstance(c, CrossRecordConstraint):
            return "cross_record"
        return "unknown"

    report = {
        "schema": None,
        "constraints": None,
        "conflicts": [],
    }

    # 检查是否需要输出 JSON（从 Node.js CLI 调用时，不带 --verbose 则输出 JSON）
    # 带 --verbose 时输出人类可读格式
    output_json = not getattr(args, 'verbose', False)

    # 验证 Schema
    if args.schema:
        schema_path = Path(args.schema)
        if not schema_path.exists():
            print(f"✗ Schema 文件不存在: {schema_path}")
            return 1

        suffix = schema_path.suffix.lower()
        if suffix in (".yaml", ".yml", ".json"):
            parser = JSONSchemaParser()
        elif suffix == ".xsd":
            parser = XSDSchemaParser()
        else:
            print(f"✗ 不支持的 Schema 格式: {suffix}")
            return 1

        try:
            schemas = parser.parse_file(str(schema_path))

            if output_json:
                report["schema"] = {
                    "file_path": str(schema_path),
                    "message_type_count": len(schemas),
                    "field_count": sum(len(s.fields) for s in schemas),
                    "message_types": [
                        {"name": s.message_type, "field_count": len(s.fields)}
                        for s in schemas
                    ],
                    "errors": [],
                }
            else:
                print(f"✓ Schema 解析成功")
                print(f"  消息类型数量: {len(schemas)}")
                for s in schemas:
                    print(f"    - {s.message_type}: {len(s.fields)} 个字段")
        except Exception as e:
            if output_json:
                report["schema"] = {
                    "file_path": str(schema_path),
                    "errors": [str(e)],
                }
            print(f"✗ Schema 解析失败: {e}")
            return 1

    # 验证约束
    if args.constraints:
        constraints_path = Path(args.constraints)
        if not constraints_path.exists():
            print(f"✗ 约束文件不存在: {constraints_path}")
            return 1

        try:
            if constraints_path.suffix.lower() in (".yaml", ".yml"):
                constraint_set = ConstraintSet.from_yaml(str(constraints_path))
            else:
                constraint_set = ConstraintSet.from_json(str(constraints_path))

            if output_json:
                report["constraints"] = {
                    "file_path": str(constraints_path),
                    "rule_count": len(constraint_set.constraints),
                    "rules": [
                        {"name": c.name, "type": get_constraint_type(c), "description": c.description}
                        for c in constraint_set.constraints
                    ],
                    "errors": [],
                }
            else:
                print(f"✓ 约束加载成功")
                print(f"  约束规则数量: {len(constraint_set.constraints)}")

            # 验证约束冲突
            engine = BusinessConstraintEngine()
            for c in constraint_set.constraints:
                engine.add_constraint(c)

            warnings = engine.get_conflict_warnings()
            if warnings:
                if output_json:
                    report["conflicts"] = [{"description": w} for w in warnings]
                else:
                    print(f"\n⚠ 发现 {len(warnings)} 条约束冲突:")
                    for w in warnings:
                        print(f"    {w}")
            elif not output_json:
                print(f"✓ 未发现约束冲突")
        except Exception as e:
            if output_json:
                if report["constraints"] is None:
                    report["constraints"] = {"errors": []}
                report["constraints"]["errors"].append(str(e))
            print(f"✗ 约束加载失败: {e}")
            return 1

    # 输出 JSON 报告
    if output_json:
        print(json.dumps(report, ensure_ascii=False))

    return 0


def fault_inject_logs(args):
    """对日志文件注入故障"""
    import json
    from pathlib import Path

    input_path = Path(args.input)
    output_path = Path(args.output)

    if not input_path.exists():
        print(f"✗ 输入文件不存在: {input_path}")
        return 1

    # 读取输入日志
    try:
        with open(input_path, 'r', encoding='utf-8') as f:
            content = f.read()

        entries = []
        if input_path.suffix.lower() == '.jsonl':
            for line in content.split('\n'):
                if line.strip():
                    entries.append(LogEntry.from_dict(json.loads(line)))
        else:
            data = json.loads(content)
            if isinstance(data, list):
                entries = [LogEntry.from_dict(e) for e in data]
            else:
                entries = [LogEntry.from_dict(data)]
    except Exception as e:
        print(f"✗ 读取输入文件失败: {e}")
        return 1

    print(f"✓ 已加载 {len(entries)} 条日志记录")

    # 执行故障注入
    fault_rate = args.rate or 0.1
    scenario = getattr(args, 'scenario', None)

    if scenario:
        print(f"使用预设场景: {scenario}")
        semantic_injector = SemanticFaultInjector()
        entries = semantic_injector.inject_preset_scenario(entries, scenario)
        injection_report = semantic_injector.get_injection_report()
    else:
        print(f"注入故障 (率: {fault_rate})...")
        injector = FaultInjector(fault_rate=fault_rate)

        # 如果有故障配置文件
        fault_config = getattr(args, 'fault_config', None)
        if fault_config:
            config_path = Path(fault_config)
            if config_path.exists():
                with open(config_path, 'r', encoding='utf-8') as f:
                    fault_config_dict = json.load(f) if config_path.suffix == '.json' else {}
                entries = injector.inject_batch_faults(entries, fault_config_dict)
            else:
                entries = injector.inject_batch_faults(entries, {"null_rate": fault_rate})
        else:
            entries = injector.inject_batch_faults(entries, {"null_rate": fault_rate})

        injection_report = injector.get_injection_report()

    # 统计故障
    entries_with_faults = sum(1 for e in entries if e.is_anomaly)
    fault_rate_actual = entries_with_faults / len(entries) if entries else 0

    # 生成故障清单
    fault_manifest = {
        "total_entries": len(entries),
        "entries_with_faults": entries_with_faults,
        "fault_rate": fault_rate_actual,
        "faults": [],
        "scenarios_applied": [scenario] if scenario else [],
    }

    # 从 injection_report 获取故障详情
    if 'history' in injection_report:
        for record in injection_report.get('history', []):
            fault_manifest['faults'].append({
                "position": 0,  # 简化处理
                "fault_type": record.get('fault_type', 'unknown'),
                "target_field": record.get('field', 'unknown'),
                "original_value": record.get('original_value'),
                "injected_value": record.get('injected_value'),
                "severity": "moderate",
            })

    # 输出到文件
    suffix = output_path.suffix.lower()
    if suffix == '.jsonl':
        with open(output_path, 'w', encoding='utf-8') as f:
            for entry in entries:
                f.write(entry.model_dump_json() + '\n')
    else:
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump([entry.model_dump() for entry in entries], f, ensure_ascii=False, indent=2)

    print(f"✓ 已保存到 {output_path}")

    # 输出 JSON 报告（供 Node.js CLI 解析）
    print(json.dumps({"fault_manifest": fault_manifest}, ensure_ascii=False))

    return 0


def diff_schemas(args):
    """对比两个 Schema 文件的差异"""
    import json
    from pathlib import Path
    from src.schema_parser import JSONSchemaParser, XSDSchemaParser

    schema_a_path = Path(args.schema_a)
    schema_b_path = Path(args.schema_b)
    output_json = args.output_format == 'json'

    def parse_schema_file(file_path: Path):
        suffix = file_path.suffix.lower()
        if suffix in (".yaml", ".yml", ".json"):
            parser = JSONSchemaParser()
        elif suffix == ".xsd":
            parser = XSDSchemaParser()
        else:
            raise ValueError(f"不支持的 Schema 格式: {suffix}")
        return parser.parse_file(str(file_path))

    # 解析两个 Schema
    try:
        schemas_a = parse_schema_file(schema_a_path)
        schemas_b = parse_schema_file(schema_b_path)
    except Exception as e:
        print(f"✗ Schema 解析失败: {e}")
        return 1

    # 构建消息类型索引
    schema_a_map = {s.message_type: s for s in schemas_a}
    schema_b_map = {s.message_type: s for s in schemas_b}

    # 计算差异
    diff_result = {
        "schema_a": str(schema_a_path),
        "schema_b": str(schema_b_path),
        "added_message_types": [],
        "removed_message_types": [],
        "changed_message_types": [],
        "summary": {"added": 0, "removed": 0, "changed": 0},
    }

    # 找出新增和变更的消息类型
    for msg_type, schema_b in schema_b_map.items():
        if msg_type not in schema_a_map:
            diff_result["added_message_types"].append({
                "message_type": msg_type,
                "field_count": len(schema_b.fields),
                "fields": [{"name": f.name, "type": f.field_type.value} for f in schema_b.fields],
            })
            diff_result["summary"]["added"] += 1
        else:
            # 检查字段变更
            schema_a = schema_a_map[msg_type]
            field_changes = compute_field_diff(schema_a.fields, schema_b.fields)
            if field_changes:
                diff_result["changed_message_types"].append({
                    "message_type": msg_type,
                    "field_changes": field_changes,
                })
                diff_result["summary"]["changed"] += 1

    # 找出删除的消息类型
    for msg_type, schema_a in schema_a_map.items():
        if msg_type not in schema_b_map:
            diff_result["removed_message_types"].append({
                "message_type": msg_type,
                "field_count": len(schema_a.fields),
            })
            diff_result["summary"]["removed"] += 1

    # 输出结果
    if output_json:
        print(json.dumps(diff_result, ensure_ascii=False, indent=2))
    else:
        print_text_diff(diff_result)

    return 0


def compute_field_diff(fields_a, fields_b):
    """计算两个字段列表的差异"""
    fields_a_map = {f.name: f for f in fields_a}
    fields_b_map = {f.name: f for f in fields_b}

    changes = {"added": [], "removed": [], "type_changed": [], "required_changed": []}

    # 新增字段
    for name, field in fields_b_map.items():
        if name not in fields_a_map:
            changes["added"].append({"name": name, "type": field.field_type.value, "required": field.required})
        else:
            # 检查类型变更
            field_a = fields_a_map[name]
            if field_a.field_type != field.field_type:
                changes["type_changed"].append({
                    "name": name,
                    "old_type": field_a.field_type.value,
                    "new_type": field.field_type.value,
                })
            # 检查必填状态变更
            if field_a.required != field.required:
                changes["required_changed"].append({
                    "name": name,
                    "old_required": field_a.required,
                    "new_required": field.required,
                })

    # 删除字段
    for name, field in fields_a_map.items():
        if name not in fields_b_map:
            changes["removed"].append({"name": name, "type": field.field_type.value})

    return changes if any(changes.values()) else None


def print_text_diff(diff_result):
    """以文本格式输出差异"""
    print(f"\n{'='*60}")
    print(f"Schema 对比结果")
    print(f"{'='*60}")
    print(f"Schema A: {diff_result['schema_a']}")
    print(f"Schema B: {diff_result['schema_b']}")
    print(f"\n摘要: 新增 {diff_result['summary']['added']}, 删除 {diff_result['summary']['removed']}, 变更 {diff_result['summary']['changed']}")

    if diff_result["added_message_types"]:
        print(f"\n【新增的消息类型】({len(diff_result['added_message_types'])})")
        for item in diff_result["added_message_types"]:
            print(f"  + {item['message_type']} ({item['field_count']} 字段)")

    if diff_result["removed_message_types"]:
        print(f"\n【删除的消息类型】({len(diff_result['removed_message_types'])})")
        for item in diff_result["removed_message_types"]:
            print(f"  - {item['message_type']} ({item['field_count']} 字段)")

    if diff_result["changed_message_types"]:
        print(f"\n【变更的消息类型】({len(diff_result['changed_message_types'])})")
        for item in diff_result["changed_message_types"]:
            print(f"  ~ {item['message_type']}")
            fc = item["field_changes"]
            if fc["added"]:
                for f in fc["added"]:
                    print(f"      + {f['name']}: {f['type']} (必填: {f['required']})")
            if fc["removed"]:
                for f in fc["removed"]:
                    print(f"      - {f['name']}: {f['type']}")
            if fc["type_changed"]:
                for f in fc["type_changed"]:
                    print(f"      ~ {f['name']}: {f['old_type']} -> {f['new_type']}")
            if fc["required_changed"]:
                for f in fc["required_changed"]:
                    print(f"      ! {f['name']}: 必填 {f['old_required']} -> {f['new_required']}")


def main():
    """主入口"""
    parser = argparse.ArgumentParser(
        description="HIS Log Synthesizer - HIS接口合成日志生成器",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # generate 子命令
    gen_parser = subparsers.add_parser("generate", help="生成合成日志")
    gen_parser.add_argument("--schema", "-s", help="Schema 文件路径 (JSON/YAML/XSD)")
    gen_parser.add_argument("--constraints", "-c", help="约束规则文件路径 (YAML/JSON)")
    gen_parser.add_argument("--output", "-o", help="输出文件路径 (默认输出到 stdout)")
    gen_parser.add_argument("--count", "-n", type=int, default=100, help="生成记录数 (默认: 100)")
    gen_parser.add_argument("--format", "-f", choices=["json", "jsonl", "csv"], default="json", help="输出格式")
    gen_parser.add_argument("--seed", type=int, help="随机种子 (用于可复现)")
    gen_parser.add_argument("--fault-rate", type=float, default=0.0, help="故障注入率 (0.0-1.0)")
    gen_parser.add_argument("--start-time", help="起始时间 (ISO 格式)")
    gen_parser.add_argument("--validate-only", action="store_true", help="仅验证 Schema 和约束，不生成日志")
    gen_parser.add_argument("--summary", action="store_true", help="输出生成统计摘要")
    gen_parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")

    # validate 子命令
    val_parser = subparsers.add_parser("validate", help="验证 Schema 和约束")
    val_parser.add_argument("--schema", "-s", help="Schema 文件路径")
    val_parser.add_argument("--constraints", "-c", help="约束规则文件路径")
    val_parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")

    # fault-inject 子命令
    fault_parser = subparsers.add_parser("fault-inject", help="对日志文件注入故障")
    fault_parser.add_argument("--input", "-i", required=True, help="输入日志文件路径")
    fault_parser.add_argument("--output", "-o", required=True, help="输出文件路径")
    fault_parser.add_argument("--rate", type=float, default=0.1, help="故障注入率")
    fault_parser.add_argument("--scenario", help="预设场景 (time-reversal, missing-patient-id 等)")
    fault_parser.add_argument("--fault-config", help="故障注入配置文件")
    fault_parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")

    # diff 子命令
    diff_parser = subparsers.add_parser("diff", help="对比两个 Schema 文件的差异")
    diff_parser.add_argument("--schema-a", required=True, help="第一个 Schema 文件路径 (较旧版本)")
    diff_parser.add_argument("--schema-b", required=True, help="第二个 Schema 文件路径 (较新版本)")
    diff_parser.add_argument("--output-format", choices=["text", "json"], default="text", help="输出格式")
    diff_parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")

    args = parser.parse_args()

    if args.command == "generate":
        return generate_logs(args)
    elif args.command == "validate":
        return validate_schemas(args)
    elif args.command == "fault-inject":
        return fault_inject_logs(args)
    elif args.command == "diff":
        return diff_schemas(args)
    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())