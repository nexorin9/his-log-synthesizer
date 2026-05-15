"""业务约束规则引擎 — 时间顺序约束、字段值域约束与跨记录约束"""
from datetime import datetime, timedelta
from typing import Optional, Any
import json
import yaml
from pathlib import Path
from src.models import (
    Constraint,
    MessageOrderConstraint,
    LogEntry,
    FieldDomainConstraint,
    CrossRecordConstraint,
    FieldSchema,
)


class ConstraintSet:
    """约束规则集合，支持序列化"""

    def __init__(self):
        self.constraints: list[Constraint] = []

    def add(self, constraint: Constraint) -> None:
        self.constraints.append(constraint)

    def to_dict(self) -> dict:
        """序列化为字典"""
        return {
            "constraints": [self._constraint_to_dict(c) for c in self.constraints]
        }

    def _constraint_to_dict(self, c: Constraint) -> dict:
        if isinstance(c, MessageOrderConstraint):
            return {
                "type": "message_order",
                "name": c.name,
                "description": c.description,
                "before_type": c.before_type,
                "after_type": c.after_type,
                "max_interval_seconds": c.max_interval_seconds,
            }
        elif isinstance(c, FieldDomainConstraint):
            return {
                "type": "field_domain",
                "name": c.name,
                "description": c.description,
                "message_type": c.message_type,
                "field_name": c.field_name,
                "allowed_values": c.allowed_values,
                "min_value": c.min_value,
                "max_value": c.max_value,
            }
        elif isinstance(c, CrossRecordConstraint):
            return {
                "type": "cross_record",
                "name": c.name,
                "description": c.description,
                "field_name": c.field_name,
                "reference_field": c.reference_field,
            }
        return {"type": "unknown", "name": c.name}

    @classmethod
    def from_dict(cls, data: dict) -> "ConstraintSet":
        """从字典创建"""
        cs = cls()
        for c_data in data.get("constraints", []):
            c_type = c_data.get("type")
            c_name = c_data.get("name", "unnamed")
            c_desc = c_data.get("description")

            if c_type == "message_order":
                c = MessageOrderConstraint(
                    name=c_name,
                    description=c_desc,
                    before_type=c_data.get("before_type", ""),
                    after_type=c_data.get("after_type", ""),
                    max_interval_seconds=c_data.get("max_interval_seconds"),
                )
            elif c_type == "field_domain":
                c = FieldDomainConstraint(
                    name=c_name,
                    description=c_desc,
                    message_type=c_data.get("message_type", ""),
                    field_name=c_data.get("field_name", ""),
                    allowed_values=c_data.get("allowed_values"),
                    min_value=c_data.get("min_value"),
                    max_value=c_data.get("max_value"),
                )
            elif c_type == "cross_record":
                c = CrossRecordConstraint(
                    name=c_name,
                    description=c_desc,
                    field_name=c_data.get("field_name", ""),
                    reference_field=c_data.get("reference_field"),
                )
            else:
                continue
            cs.add(c)
        return cs

    def to_yaml(self, path: str) -> None:
        """保存为 YAML 文件"""
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(self.to_dict(), f, allow_unicode=True, default_flow_style=False)

    @classmethod
    def from_yaml(cls, path: str) -> "ConstraintSet":
        """从 YAML 文件加载"""
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return cls.from_dict(data or {})

    def to_json(self, path: str) -> None:
        """保存为 JSON 文件"""
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, path: str) -> "ConstraintSet":
        """从 JSON 文件加载"""
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls.from_dict(data)

    def merge(self, other: "ConstraintSet") -> "ConstraintSet":
        """合并两个约束集"""
        result = ConstraintSet()
        result.constraints = self.constraints.copy()
        result.constraints.extend(other.constraints)
        return result

    def diff(self, other: "ConstraintSet") -> tuple["ConstraintSet", "ConstraintSet"]:
        """返回两个约束集的差异（在 self 但不在 other）"""
        other_names = {c.name for c in other.constraints}
        only_in_self = ConstraintSet()
        only_in_self.constraints = [c for c in self.constraints if c.name not in other_names]
        only_in_other = ConstraintSet()
        only_in_other.constraints = [c for c in other.constraints if c.name not in {c.name for c in self.constraints}]
        return only_in_self, only_in_other


class BusinessConstraintEngine:
    """业务约束规则引擎"""

    # 默认 HIS 消息时间顺序
    DEFAULT_MESSAGE_ORDER = [
        "register",      # 挂号
        "triage",        # 分诊
        "examine",       # 就诊
        "order",         # 医嘱
        "charge",        # 收费
        "dispense",      # 发药
        "lab",           # 检验
        "radiology",     # 检查/影像
        "report",        # 报告
        "checkout",      # 出院结算
    ]

    def __init__(self):
        self._constraints: list[Constraint] = []
        self._message_order: dict[str, int] = {
            msg: idx for idx, msg in enumerate(self.DEFAULT_MESSAGE_ORDER)
        }
        self._custom_order: bool = False
        self._conflict_warnings: list[str] = []

    def add_constraint(self, constraint: Constraint) -> None:
        """注册约束规则"""
        self._constraints.append(constraint)

        # 检查约束冲突
        self._detect_conflicts(constraint)

    def _detect_conflicts(self, constraint: Constraint) -> None:
        """检测约束冲突"""
        if isinstance(constraint, MessageOrderConstraint):
            before_idx = self._message_order.get(constraint.before_type)
            after_idx = self._message_order.get(constraint.after_type)

            if before_idx is not None and after_idx is not None:
                # 检查是否有相反顺序的约束
                for existing in self._constraints:
                    if isinstance(existing, MessageOrderConstraint):
                        if (existing.before_type == constraint.after_type and
                                existing.after_type == constraint.before_type):
                            self._conflict_warnings.append(
                                f"约束冲突: {constraint.before_type}→{constraint.after_type} "
                                f"与 {existing.before_type}→{existing.after_type} 方向相反"
                            )

    def validate_field_domain(self, entry: LogEntry, constraint: FieldDomainConstraint) -> tuple[bool, Optional[str]]:
        """验证单条记录字段值域"""
        return constraint.validate(entry)

    def validate_cross_record(self, entries: list[LogEntry], constraint: CrossRecordConstraint) -> tuple[bool, Optional[str]]:
        """验证跨记录一致性"""
        return constraint.validate(entries)

    def generate_field_value(
        self,
        field_schema: FieldSchema,
        constraint: Optional[FieldDomainConstraint],
        context: dict[str, Any],
    ) -> Any:
        """
        生成符合约束的字段值

        Args:
            field_schema: 字段 Schema 定义
            constraint: 可选的字段值域约束
            context: 上下文信息（包含已生成的字段值等）

        Returns:
            合法的字段值
        """
        import random

        # 如果有约束且指定了允许值
        if constraint and constraint.allowed_values:
            return random.choice(constraint.allowed_values)

        # 根据字段类型生成值
        field_type = field_schema.field_type

        if field_schema.enum_values:
            # 枚举值
            return random.choice(field_schema.enum_values)

        if field_type.value == "string":
            if field_schema.format_pattern == "date-time":
                # 生成日期时间
                return datetime.now().isoformat()
            elif field_schema.format_pattern == "date":
                return datetime.now().date().isoformat()
            elif field_schema.format_pattern == "time":
                return datetime.now().time().isoformat()
            else:
                # 随机字符串
                return f"val_{random.randint(1000, 9999)}"

        elif field_type.value == "integer":
            min_val = field_schema.min_value or 0
            max_val = field_schema.max_value or 10000
            # 如果有约束的范围限制
            if constraint:
                if constraint.min_value is not None:
                    min_val = max(min_val, constraint.min_value)
                if constraint.max_value is not None:
                    max_val = min(max_val, constraint.max_value)
            return random.randint(int(min_val), int(max_val))

        elif field_type.value == "float":
            min_val = field_schema.min_value or 0.0
            max_val = field_schema.max_value or 1000.0
            if constraint:
                if constraint.min_value is not None:
                    min_val = max(min_val, constraint.min_value)
                if constraint.max_value is not None:
                    max_val = min(max_val, constraint.max_value)
            return round(random.uniform(float(min_val), float(max_val)), 2)

        elif field_type.value == "boolean":
            return random.choice([True, False])

        elif field_type.value == "datetime":
            return datetime.now().isoformat()

        elif field_type.value == "array":
            return []

        elif field_type.value == "object":
            return {}

        else:
            return f"value_{random.randint(1000, 9999)}"

    def load_constraints(self, file_path: str) -> None:
        """从文件加载约束规则（支持 JSON 和 YAML）"""
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix in (".yaml", ".yml"):
            cs = ConstraintSet.from_yaml(file_path)
        elif suffix == ".json":
            cs = ConstraintSet.from_json(file_path)
        else:
            raise ValueError(f"不支持的约束文件格式: {suffix}")

        for constraint in cs.constraints:
            self.add_constraint(constraint)

    def save_constraints(self, file_path: str) -> None:
        """保存约束规则到文件"""
        cs = ConstraintSet()
        cs.constraints = self._constraints.copy()
        path = Path(file_path)
        suffix = path.suffix.lower()

        if suffix in (".yaml", ".yml"):
            cs.to_yaml(file_path)
        elif suffix == ".json":
            cs.to_json(file_path)
        else:
            raise ValueError(f"不支持的约束文件格式: {suffix}")

    def validate_sequence(self, entries: list[LogEntry]) -> tuple[bool, list[str]]:
        """
        验证日志序列是否满足约束

        Returns:
            (是否通过, 错误信息列表)
        """
        errors = []

        for constraint in self._constraints:
            if isinstance(constraint, MessageOrderConstraint):
                valid, msg = self._validate_order_constraint(entries, constraint)
                if not valid and msg:
                    errors.append(msg)

            elif isinstance(constraint, FieldDomainConstraint):
                for entry in entries:
                    valid, msg = constraint.validate(entry)
                    if not valid and msg:
                        errors.append(f"[FieldDomain] {msg}")

            elif isinstance(constraint, CrossRecordConstraint):
                valid, msg = constraint.validate(entries)
                if not valid and msg:
                    errors.append(f"[CrossRecord] {msg}")

        return len(errors) == 0, errors

    def _validate_order_constraint(
        self, entries: list[LogEntry], constraint: MessageOrderConstraint
    ) -> tuple[bool, Optional[str]]:
        """验证消息顺序约束"""
        before_entries = [e for e in entries if e.message_type == constraint.before_type]
        after_entries = [e for e in entries if e.message_type == constraint.after_type]

        if not before_entries or not after_entries:
            return True, None

        # 检查逻辑顺序：before_type 的最后一条必须在 after_type 的第一条之前
        before_indices = [i for i, e in enumerate(entries) if e.message_type == constraint.before_type]
        after_indices = [i for i, e in enumerate(entries) if e.message_type == constraint.after_type]

        if before_indices and after_indices:
            max_before_idx = max(before_indices)
            min_after_idx = min(after_indices)

            if min_after_idx <= max_before_idx:
                return False, f"{constraint.after_type} 出现在 {constraint.before_type} 之前（逻辑顺序错误）"

        # 检查时间戳顺序
        min_after_time = min(e.timestamp for e in after_entries)
        max_before_time = max(e.timestamp for e in before_entries)

        if min_after_time < max_before_time:
            return False, f"{constraint.after_type} 出现在 {constraint.before_type} 之前（时间倒流）"

        # 检查时间间隔
        if constraint.max_interval_seconds:
            time_diff = (min_after_time - max_before_time).total_seconds()
            if time_diff > constraint.max_interval_seconds:
                return False, (
                    f"{constraint.after_type} 与 {constraint.before_type} "
                    f"时间间隔 {time_diff:.0f}秒 超过限制 {constraint.max_interval_seconds}秒"
                )

        return True, None

    def generate_time_offset(
        self, prev_time: datetime, constraint: Optional[MessageOrderConstraint] = None
    ) -> datetime:
        """
        生成符合约束的下一个消息时间戳

        Args:
            prev_time: 前一个消息的时间戳
            constraint: 可选的顺序约束

        Returns:
            符合约束的新时间戳
        """
        if constraint is None:
            # 无约束时，生成合理的随机间隔（1秒~5分钟）
            import random
            delta = timedelta(seconds=random.randint(1, 300))
            return prev_time + delta

        # 根据消息类型顺序确定最小时间间隔
        before_idx = self._message_order.get(constraint.before_type, -1)
        after_idx = self._message_order.get(constraint.after_type, -1)

        if before_idx >= 0 and after_idx >= 0:
            # 类型间隔越大，所需最短时间越长
            type_distance = after_idx - before_idx
            min_interval = timedelta(seconds=type_distance * 30)  # 每步至少30秒
        else:
            # 自定义约束使用配置的间隔
            min_interval = timedelta(seconds=constraint.max_interval_seconds or 60)

        import random
        # 添加随机抖动（±50%）
        jitter = min_interval * random.uniform(0.5, 1.5)

        return prev_time + max(jitter, timedelta(seconds=1))

    def get_constraints(self) -> list[Constraint]:
        """获取所有已注册的约束"""
        return self._constraints.copy()

    def clear_constraints(self) -> None:
        """清空所有约束"""
        self._constraints.clear()
        self._conflict_warnings.clear()

    def get_conflict_warnings(self) -> list[str]:
        """获取约束冲突警告"""
        return self._conflict_warnings.copy()

    def set_message_order(self, order: list[str]) -> None:
        """
        设置自定义消息顺序

        Args:
            order: 消息类型顺序列表
        """
        self._message_order = {msg: idx for idx, msg in enumerate(order)}
        self._custom_order = True

    def get_message_order(self) -> dict[str, int]:
        """获取当前消息顺序"""
        return self._message_order.copy()