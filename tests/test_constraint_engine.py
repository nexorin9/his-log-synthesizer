"""业务约束规则引擎测试"""
import pytest
from datetime import datetime, timedelta
from src.constraint_engine import BusinessConstraintEngine, ConstraintSet
from src.models import (
    MessageOrderConstraint,
    FieldDomainConstraint,
    CrossRecordConstraint,
    LogEntry,
    FieldSchema,
    FieldType,
)


class TestMessageOrderConstraint:
    """消息顺序约束测试"""

    def test_validate_correct_order(self):
        """测试正确顺序验证"""
        constraint = MessageOrderConstraint(
            name="register_before_charge",
            before_type="register",
            after_type="charge",
            max_interval_seconds=3600,
        )
        entries = [
            LogEntry(timestamp=datetime(2026, 5, 16, 8, 0, 0), message_type="register", values={}),
            LogEntry(timestamp=datetime(2026, 5, 16, 8, 30, 0), message_type="charge", values={}),
        ]
        valid, msg = constraint.validate(entries)
        assert valid is True
        assert msg is None

    def test_validate_wrong_order(self):
        """测试错误顺序验证"""
        constraint = MessageOrderConstraint(
            name="register_before_charge",
            before_type="register",
            after_type="charge",
        )
        entries = [
            LogEntry(timestamp=datetime(2026, 5, 16, 8, 30, 0), message_type="charge", values={}),
            LogEntry(timestamp=datetime(2026, 5, 16, 8, 0, 0), message_type="register", values={}),
        ]
        valid, msg = constraint.validate(entries)
        assert valid is False
        assert "时间倒流" in msg or "逻辑顺序错误" in msg

    def test_validate_time_exceeds_limit(self):
        """测试时间间隔超限"""
        constraint = MessageOrderConstraint(
            name="register_before_charge",
            before_type="register",
            after_type="charge",
            max_interval_seconds=600,  # 10分钟
        )
        entries = [
            LogEntry(timestamp=datetime(2026, 5, 16, 8, 0, 0), message_type="register", values={}),
            LogEntry(timestamp=datetime(2026, 5, 16, 9, 0, 0), message_type="charge", values={}),  # 1小时后
        ]
        valid, msg = constraint.validate(entries)
        assert valid is False
        assert "超过限制" in msg

    def test_validate_missing_message_type(self):
        """测试缺失消息类型（应跳过验证）"""
        constraint = MessageOrderConstraint(
            name="register_before_charge",
            before_type="register",
            after_type="charge",
        )
        # 只有 register，没有 charge
        entries = [
            LogEntry(timestamp=datetime(2026, 5, 16, 8, 0, 0), message_type="register", values={}),
        ]
        valid, msg = constraint.validate(entries)
        assert valid is True
        assert msg is None


class TestFieldDomainConstraint:
    """字段值域约束测试"""

    def test_valid_amount(self):
        """测试有效金额"""
        constraint = FieldDomainConstraint(
            name="amount_check",
            message_type="charge",
            field_name="amount",
            min_value=0,
        )
        entry = LogEntry(
            timestamp=datetime.now(),
            message_type="charge",
            values={"amount": 100},
        )
        valid, msg = constraint.validate(entry)
        assert valid is True
        assert msg is None

    def test_negative_amount(self):
        """测试负数金额"""
        constraint = FieldDomainConstraint(
            name="amount_check",
            message_type="charge",
            field_name="amount",
            min_value=0,
        )
        entry = LogEntry(
            timestamp=datetime.now(),
            message_type="charge",
            values={"amount": -50},
        )
        valid, msg = constraint.validate(entry)
        assert valid is False
        assert "小于最小值" in msg

    def test_amount_exceeds_max(self):
        """测试超出最大值"""
        constraint = FieldDomainConstraint(
            name="amount_check",
            message_type="charge",
            field_name="amount",
            max_value=1000,
        )
        entry = LogEntry(
            timestamp=datetime.now(),
            message_type="charge",
            values={"amount": 2000},
        )
        valid, msg = constraint.validate(entry)
        assert valid is False
        assert "大于最大值" in msg

    def test_allowed_values(self):
        """测试枚举值约束"""
        constraint = FieldDomainConstraint(
            name="status_check",
            message_type="register",
            field_name="status",
            allowed_values=["pending", "completed", "cancelled"],
        )
        entry = LogEntry(
            timestamp=datetime.now(),
            message_type="register",
            values={"status": "completed"},
        )
        valid, msg = constraint.validate(entry)
        assert valid is True

        entry_invalid = LogEntry(
            timestamp=datetime.now(),
            message_type="register",
            values={"status": "invalid_status"},
        )
        valid, msg = constraint.validate(entry_invalid)
        assert valid is False
        assert "不在允许范围内" in msg

    def test_wrong_message_type(self):
        """测试消息类型不匹配（应跳过）"""
        constraint = FieldDomainConstraint(
            name="amount_check",
            message_type="charge",
            field_name="amount",
            min_value=0,
        )
        entry = LogEntry(
            timestamp=datetime.now(),
            message_type="register",  # 不匹配
            values={"amount": -50},
        )
        valid, msg = constraint.validate(entry)
        assert valid is True

    def test_missing_field(self):
        """测试字段缺失（应跳过）"""
        constraint = FieldDomainConstraint(
            name="amount_check",
            message_type="charge",
            field_name="amount",
            min_value=0,
        )
        entry = LogEntry(
            timestamp=datetime.now(),
            message_type="charge",
            values={},  # 没有 amount 字段
        )
        valid, msg = constraint.validate(entry)
        assert valid is True


class TestCrossRecordConstraint:
    """跨记录约束测试"""

    def test_consistent_patient_id(self):
        """测试患者ID一致"""
        constraint = CrossRecordConstraint(
            name="patient_id_consistency",
            field_name="patient_id",
        )
        entries = [
            LogEntry(timestamp=datetime.now(), message_type="register", values={"patient_id": "P001"}),
            LogEntry(timestamp=datetime.now(), message_type="charge", values={"patient_id": "P001"}),
            LogEntry(timestamp=datetime.now(), message_type="dispense", values={"patient_id": "P001"}),
        ]
        valid, msg = constraint.validate(entries)
        assert valid is True
        assert msg is None

    def test_inconsistent_patient_id(self):
        """测试患者ID不一致"""
        constraint = CrossRecordConstraint(
            name="patient_id_consistency",
            field_name="patient_id",
        )
        entries = [
            LogEntry(timestamp=datetime.now(), message_type="register", values={"patient_id": "P001"}),
            LogEntry(timestamp=datetime.now(), message_type="charge", values={"patient_id": "P002"}),
        ]
        valid, msg = constraint.validate(entries)
        assert valid is False
        assert "不一致" in msg

    def test_single_entry(self):
        """测试单条记录（应跳过）"""
        constraint = CrossRecordConstraint(
            name="patient_id_consistency",
            field_name="patient_id",
        )
        entries = [
            LogEntry(timestamp=datetime.now(), message_type="register", values={"patient_id": "P001"}),
        ]
        valid, msg = constraint.validate(entries)
        assert valid is True

    def test_empty_entries(self):
        """测试空记录列表"""
        constraint = CrossRecordConstraint(
            name="patient_id_consistency",
            field_name="patient_id",
        )
        valid, msg = constraint.validate([])
        assert valid is True


class TestBusinessConstraintEngine:
    """业务约束引擎测试"""

    def setup_method(self):
        """每个测试方法前设置"""
        self.engine = BusinessConstraintEngine()

    def test_add_constraint(self):
        """测试添加约束"""
        constraint = MessageOrderConstraint(
            name="test",
            before_type="register",
            after_type="charge",
        )
        self.engine.add_constraint(constraint)
        constraints = self.engine.get_constraints()
        assert len(constraints) == 1
        assert constraints[0].name == "test"

    def test_clear_constraints(self):
        """测试清空约束"""
        constraint = MessageOrderConstraint(name="test", before_type="a", after_type="b")
        self.engine.add_constraint(constraint)
        self.engine.clear_constraints()
        assert len(self.engine.get_constraints()) == 0

    def test_generate_field_value_float(self):
        """测试生成浮点数字段值"""
        field_schema = FieldSchema(name="amount", field_type=FieldType.FLOAT, min_value=0, max_value=1000)
        val = self.engine.generate_field_value(field_schema, None, {})
        assert isinstance(val, float)
        assert 0 <= val <= 1000

    def test_generate_field_value_integer(self):
        """测试生成整数字段值"""
        field_schema = FieldSchema(name="quantity", field_type=FieldType.INTEGER, min_value=1, max_value=100)
        val = self.engine.generate_field_value(field_schema, None, {})
        assert isinstance(val, int)
        assert 1 <= val <= 100

    def test_generate_field_value_with_constraint(self):
        """测试带约束的字段值生成"""
        field_schema = FieldSchema(name="status", field_type=FieldType.STRING)
        constraint = FieldDomainConstraint(name="status_constrain", field_name="status", allowed_values=["a", "b", "c"])
        val = self.engine.generate_field_value(field_schema, constraint, {})
        assert val in ["a", "b", "c"]

    def test_generate_time_offset(self):
        """测试时间偏移生成"""
        prev_time = datetime(2026, 5, 16, 8, 0, 0)
        new_time = self.engine.generate_time_offset(prev_time)
        assert new_time > prev_time
        # 随机抖动，但应至少1秒
        assert (new_time - prev_time).total_seconds() >= 1

    def test_validate_sequence_with_order_constraints(self):
        """测试序列验证（顺序约束）"""
        self.engine.add_constraint(
            MessageOrderConstraint(name="order1", before_type="register", after_type="charge")
        )
        entries = [
            LogEntry(timestamp=datetime(2026, 5, 16, 8, 0, 0), message_type="register", values={}),
            LogEntry(timestamp=datetime(2026, 5, 16, 8, 30, 0), message_type="charge", values={}),
        ]
        valid, errors = self.engine.validate_sequence(entries)
        assert valid is True
        assert len(errors) == 0

    def test_validate_sequence_violation(self):
        """测试序列验证（违规）"""
        self.engine.add_constraint(
            MessageOrderConstraint(name="order1", before_type="register", after_type="charge")
        )
        entries = [
            LogEntry(timestamp=datetime(2026, 5, 16, 8, 30, 0), message_type="charge", values={}),
            LogEntry(timestamp=datetime(2026, 5, 16, 8, 0, 0), message_type="register", values={}),
        ]
        valid, errors = self.engine.validate_sequence(entries)
        assert valid is False
        assert len(errors) > 0

    def test_message_order_dict(self):
        """测试消息顺序字典"""
        order = self.engine.get_message_order()
        assert "register" in order
        assert "charge" in order
        assert order["register"] < order["charge"]

    def test_conflict_detection(self):
        """测试约束冲突检测 - 仅对 DEFAULT_MESSAGE_ORDER 中的消息类型有效"""
        # 使用在 DEFAULT_MESSAGE_ORDER 中存在的消息类型
        # register 和 charge 都在其中
        self.engine.add_constraint(MessageOrderConstraint(name="register_before_charge", before_type="register", after_type="charge"))
        self.engine.add_constraint(MessageOrderConstraint(name="charge_before_register", before_type="charge", after_type="register"))
        warnings = self.engine.get_conflict_warnings()
        assert len(warnings) > 0


class TestConstraintSet:
    """约束集合测试"""

    def test_serialization_roundtrip(self):
        """测试序列化往返"""
        cs = ConstraintSet()
        cs.add(MessageOrderConstraint(name="order1", before_type="a", after_type="b", max_interval_seconds=300))
        cs.add(FieldDomainConstraint(name="domain1", message_type="c", field_name="f", min_value=0))
        cs.add(CrossRecordConstraint(name="cross1", field_name="patient_id"))

        # 序列化 -> 反序列化
        d = cs.to_dict()
        cs2 = ConstraintSet.from_dict(d)

        assert len(cs2.constraints) == 3
        constraint_names = {c.name for c in cs2.constraints}
        assert "order1" in constraint_names
        assert "domain1" in constraint_names
        assert "cross1" in constraint_names

    def test_merge(self):
        """测试合并"""
        cs1 = ConstraintSet()
        cs1.add(MessageOrderConstraint(name="order1", before_type="a", after_type="b"))

        cs2 = ConstraintSet()
        cs2.add(MessageOrderConstraint(name="order2", before_type="b", after_type="c"))

        merged = cs1.merge(cs2)
        assert len(merged.constraints) == 2

    def test_diff(self):
        """测试差异"""
        cs1 = ConstraintSet()
        cs1.add(MessageOrderConstraint(name="order1", before_type="a", after_type="b"))

        cs2 = ConstraintSet()
        cs2.add(MessageOrderConstraint(name="order1", before_type="a", after_type="b"))
        cs2.add(MessageOrderConstraint(name="order2", before_type="b", after_type="c"))

        only_in_cs2, only_in_cs1 = cs2.diff(cs1)
        assert len(only_in_cs2.constraints) == 1
        assert only_in_cs2.constraints[0].name == "order2"
        assert len(only_in_cs1.constraints) == 0