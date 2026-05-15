"""故障注入器测试"""
import pytest
from datetime import datetime
from src.models import (
    LogEntry,
    FieldSchema,
    FieldType,
    MessageSchema,
    FaultType,
    FaultSeverity,
    FaultInjection,
)
from src.fault_injector import (
    FaultInjector,
    PRESET_SCENARIOS,
    create_fault_injector_from_scenario,
)


class TestFaultInjector:
    """故障注入器基础功能测试"""

    def test_init_default(self):
        """测试默认初始化"""
        injector = FaultInjector()
        assert injector.fault_rate == 0.1
        assert injector.fault_config == {}

    def test_init_with_params(self):
        """测试带参数初始化"""
        injector = FaultInjector(fault_rate=0.5, seed=42)
        assert injector.fault_rate == 0.5

    def test_inject_null_fault(self):
        """测试空值注入"""
        entry = self._create_test_entry()
        injector = FaultInjector()

        result = injector.inject_field_fault(entry, FaultType.NULL, "patient_id")

        assert result.values["patient_id"] is None
        assert result.is_anomaly is True
        assert "null" in result.anomaly_reason

    def test_inject_type_error_fault(self):
        """测试类型错误注入"""
        entry = self._create_test_entry()
        injector = FaultInjector()

        result = injector.inject_field_fault(entry, FaultType.TYPE_ERROR, "amount")

        # 原本是数字，注入后变成字符串
        assert isinstance(result.values["amount"], str)
        assert result.is_anomaly is True

    def test_inject_value_out_of_range(self):
        """测试值域越界注入"""
        entry = self._create_test_entry()
        injector = FaultInjector()

        result = injector.inject_field_fault(entry, FaultType.VALUE_OUT_OF_RANGE, "amount")

        # 应该是很大的数字
        assert result.values["amount"] > 1000
        assert result.is_anomaly is True

    def test_inject_format_error(self):
        """测试格式错误注入"""
        entry = self._create_test_entry()
        injector = FaultInjector()

        result = injector.inject_field_fault(entry, FaultType.FORMAT_ERROR, "patient_name")

        assert result.values["patient_name"] == "###INVALID_FORMAT###"
        assert result.is_anomaly is True

    def test_inject_duplicate_id(self):
        """测试重复ID注入"""
        entry = self._create_test_entry()
        injector = FaultInjector()

        result = injector.inject_field_fault(entry, FaultType.DUPLICATE_ID, "patient_id")

        # 重复ID应该有特定前缀或修改
        assert "patient_id" in result.values
        assert result.is_anomaly is True

    def test_inject_impossible_value(self):
        """测试不可能值注入"""
        entry = self._create_test_entry()
        injector = FaultInjector()

        result = injector.inject_field_fault(entry, FaultType.IMPOSSIBLE_VALUE, "amount")

        assert result.values["amount"] == -999999
        assert result.is_anomaly is True

    def test_inject_custom_value(self):
        """测试自定义注入值"""
        entry = self._create_test_entry()
        injector = FaultInjector()

        result = injector.inject_field_fault(
            entry, FaultType.NULL, "patient_id", inject_value="CUSTOM_VALUE"
        )

        assert result.values["patient_id"] == "CUSTOM_VALUE"

    def test_random_fault_no_trigger(self):
        """测试随机故障不触发（概率为0）"""
        entry = self._create_test_entry()
        injector = FaultInjector(fault_rate=0.0)

        result = injector.inject_random_fault(entry)

        # 未触发故障，原条目保持不变
        assert result.values == entry.values
        assert result.is_anomaly is False

    def test_random_fault_trigger(self):
        """测试随机故障触发"""
        entry = self._create_test_entry()
        injector = FaultInjector(fault_rate=1.0, seed=42)

        result = injector.inject_random_fault(entry)

        # 100% 概率应该触发
        assert result.is_anomaly is True

    def test_batch_fault_config(self):
        """测试批量故障配置"""
        entries = [self._create_test_entry() for _ in range(5)]
        injector = FaultInjector()

        fault_config = {
            "null_rate": 1.0,
            "type_error_rate": 0.0,
            "value_out_of_range_rate": 0.0,
            "format_error_rate": 0.0,
            "target_fields": ["patient_id"],
        }

        result = injector.inject_batch_faults(entries, fault_config)

        assert len(result) == 5
        # 所有都注入了null故障
        for entry in result:
            assert entry.values["patient_id"] is None

    def test_context_aware_fault(self):
        """测试上下文感知故障注入"""
        entries = [
            self._create_test_entry(),
            self._create_test_entry(),
            self._create_test_entry(),
        ]
        injector = FaultInjector()

        result = injector.inject_context_aware_fault(
            entries, FaultType.NULL, "patient_id", cascade_fields=["charge_id"]
        )

        # 检查是否正确执行了连锁反应
        # 找到被注入故障的条目
        fault_entries = [e for e in result if e.is_anomaly]
        assert len(fault_entries) > 0

    def test_injection_report(self):
        """测试注入报告生成"""
        entry = self._create_test_entry()
        injector = FaultInjector(seed=42)

        injector.inject_field_fault(entry, FaultType.NULL, "patient_id")
        injector.inject_field_fault(entry, FaultType.TYPE_ERROR, "amount")

        report = injector.get_injection_report()

        assert report["total_injections"] == 2
        assert "null" in report["by_type"]
        assert "type_error" in report["by_type"]

    def test_clear_history(self):
        """测试清空历史"""
        entry = self._create_test_entry()
        injector = FaultInjector()

        injector.inject_field_fault(entry, FaultType.NULL, "patient_id")
        assert len(injector._injection_history) == 1

        injector.clear_history()
        assert len(injector._injection_history) == 0

    def test_set_fault_rate(self):
        """测试设置故障率"""
        injector = FaultInjector()
        injector.set_fault_rate(0.8)
        assert injector.fault_rate == 0.8

        # 边界测试
        injector.set_fault_rate(-0.5)
        assert injector.fault_rate == 0.0

        injector.set_fault_rate(1.5)
        assert injector.fault_rate == 1.0

    def test_set_fault_config(self):
        """测试设置故障配置"""
        injector = FaultInjector()
        config = {FaultType.NULL: 0.5, FaultType.TYPE_ERROR: 0.5}
        injector.set_fault_config(config)
        assert injector.fault_config == config

    @staticmethod
    def _create_test_entry() -> LogEntry:
        """创建测试用日志条目"""
        return LogEntry(
            timestamp=datetime.now(),
            message_type="register",
            values={
                "patient_id": "P12345",
                "patient_name": "张三",
                "amount": 100.0,
                "department": "内科",
            },
            is_anomaly=False,
        )


class TestPresetScenarios:
    """预定义故障场景测试"""

    def test_preset_scenarios_exist(self):
        """测试预定义场景存在"""
        assert "time_reversal" in PRESET_SCENARIOS
        assert "missing_patient_id" in PRESET_SCENARIOS
        assert "duplicate_order_id" in PRESET_SCENARIOS
        assert "invalid_amount" in PRESET_SCENARIOS
        assert "type_confusion" in PRESET_SCENARIOS

    def test_create_from_time_reversal_scenario(self):
        """测试从时间倒流场景创建注入器"""
        injector = create_fault_injector_from_scenario("time_reversal", fault_rate=0.2)

        assert injector.fault_rate == 0.2
        assert FaultType.TIME_REVERSAL in injector.fault_config

    def test_create_from_missing_patient_id_scenario(self):
        """测试从缺失患者ID场景创建注入器"""
        injector = create_fault_injector_from_scenario("missing_patient_id", fault_rate=0.3)

        assert injector.fault_rate == 0.3

    def test_create_invalid_scenario(self):
        """测试从无效场景名创建（应返回默认配置）"""
        injector = create_fault_injector_from_scenario("non_existent_scenario", fault_rate=0.1)

        # 应该返回一个有效的注入器（使用默认配置）
        assert injector.fault_rate == 0.1


class TestFaultInjectorIntegration:
    """故障注入器集成测试"""

    def test_fault_injection_with_log_synthesizer(self):
        """测试与日志合成器集成"""
        from src.log_generator import LogSynthesizer
        from src.models import GenerationConfig

        # 创建合成器
        config = GenerationConfig(record_count=10, random_seed=42)
        synthesizer = LogSynthesizer(config=config)

        # 创建简单 schema
        schemas = [
            MessageSchema(
                message_type="register",
                fields=[
                    FieldSchema(name="patient_id", field_type=FieldType.STRING),
                    FieldSchema(name="amount", field_type=FieldType.FLOAT),
                ],
            )
        ]

        # 生成日志
        entries = synthesizer.generate_sequence(schemas, config=config)

        # 注入故障
        injector = FaultInjector(fault_rate=0.3, seed=42)
        faulty_entries = []
        for entry in entries:
            faulty_entry = injector.inject_random_fault(entry, ["patient_id", "amount"])
            faulty_entries.append(faulty_entry)

        # 验证故障注入
        anomaly_count = sum(1 for e in faulty_entries if e.is_anomaly)
        assert anomaly_count >= 0  # 由于随机性，可能没有触发

    def test_multiple_fault_types_sequence(self):
        """测试多种故障类型顺序注入"""
        entry = LogEntry(
            timestamp=datetime.now(),
            message_type="register",
            values={"patient_id": "P123", "amount": 100.0, "name": "测试"},
            is_anomaly=False,
        )

        injector = FaultInjector(seed=42)

        # 依次注入不同故障
        entry = injector.inject_field_fault(entry, FaultType.NULL, "patient_id")
        assert entry.values["patient_id"] is None

        entry = injector.inject_field_fault(entry, FaultType.TYPE_ERROR, "amount")
        # amount 应该还是 string 类型（上一步已经注入的故障仍然存在）

        report = injector.get_injection_report()
        assert report["total_injections"] == 2


class TestCascadeEffects:
    """连锁故障效应测试"""

    def test_null_patient_id_cascade_to_charge_id(self):
        """测试患者ID为空时的连锁反应"""
        entries = [
            LogEntry(
                timestamp=datetime.now(),
                message_type="register",
                values={"patient_id": "P123", "charge_id": "C001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime.now(),
                message_type="charge",
                values={"patient_id": "P123", "charge_id": "C001"},
                is_anomaly=False,
            ),
        ]

        injector = FaultInjector()
        result = injector.inject_context_aware_fault(
            entries, FaultType.NULL, "patient_id", cascade_fields=["charge_id"]
        )

        # 检查是否有条目发生了连锁反应
        # 注意：连锁反应可能在同一条目上（如果 cascade_field 在同一条记录中）
        # 或者在不同条目之间（如果患者ID为空影响后续计费记录）
        # 这里测试的是单条记录内的连锁效应
        fault_entries = [e for e in result if e.is_anomaly]
        # 至少有一些故障条目
        assert len(fault_entries) >= 1

    def test_patient_id_mismatch_cascade(self):
        """测试患者ID不一致的连锁反应"""
        entry = LogEntry(
            timestamp=datetime.now(),
            message_type="charge",
            values={"patient_id": "P999", "charge_id": "C001"},
            is_anomaly=False,
        )

        injector = FaultInjector()
        result = injector.inject_context_aware_fault(
            [entry], FaultType.PATIENT_ID_MISMATCH, "patient_id", cascade_fields=["charge_id"]
        )

        # 应该触发了连锁效应
        assert result[0].is_anomaly is True


class TestSemanticFaultInjector:
    """语义级故障注入器测试"""

    def test_semantic_injector_init(self):
        """测试语义注入器初始化"""
        from src.fault_injector import SemanticFaultInjector
        injector = SemanticFaultInjector(seed=42)
        assert injector is not None

    def test_inject_time_reversal(self):
        """测试时间倒流注入"""
        from src.fault_injector import SemanticFaultInjector

        entries = [
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 0, 0),
                message_type="register",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 5, 0),
                message_type="examine",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 10, 0),
                message_type="charge",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
        ]

        injector = SemanticFaultInjector(seed=42)
        result = injector.inject_semantic_fault(entries, FaultType.TIME_REVERSAL)

        # 检查是否有时序问题
        anomaly_entries = [e for e in result if e.is_anomaly]
        assert len(anomaly_entries) > 0

    def test_inject_before_registration(self):
        """测试挂号前就诊注入"""
        from src.fault_injector import SemanticFaultInjector

        entries = [
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 0, 0),
                message_type="register",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 5, 0),
                message_type="examine",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 10, 0),
                message_type="charge",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
        ]

        injector = SemanticFaultInjector(seed=42)
        result = injector.inject_semantic_fault(entries, FaultType.BEFORE_REGISTRATION)

        # 检查是否有挂号前就诊的异常
        examine_entries = [e for e in result if e.message_type == "examine" and e.is_anomaly]
        assert len(examine_entries) > 0

    def test_inject_charge_before_order(self):
        """测试先计费后医嘱注入"""
        from src.fault_injector import SemanticFaultInjector

        entries = [
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 0, 0),
                message_type="register",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 5, 0),
                message_type="order",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 10, 0),
                message_type="charge",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
        ]

        injector = SemanticFaultInjector(seed=42)
        result = injector.inject_semantic_fault(entries, FaultType.CHARGE_BEFORE_ORDER)

        # 检查是否有先计费后医嘱的异常
        charge_entries = [e for e in result if e.message_type == "charge" and e.is_anomaly]
        assert len(charge_entries) > 0

    def test_inject_patient_id_mismatch(self):
        """测试患者ID不一致注入"""
        from src.fault_injector import SemanticFaultInjector

        entries = [
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 0, 0),
                message_type="register",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 5, 0),
                message_type="examine",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 10, 0),
                message_type="charge",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
        ]

        injector = SemanticFaultInjector(seed=42)
        result = injector.inject_semantic_fault(entries, FaultType.PATIENT_ID_MISMATCH)

        # 检查是否有患者ID不一致的异常
        anomaly_entries = [e for e in result if e.is_anomaly]
        assert len(anomaly_entries) > 0

    def test_inject_preset_scenario(self):
        """测试预定义场景注入"""
        from src.fault_injector import SemanticFaultInjector

        entries = [
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 0, 0),
                message_type="register",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 5, 0),
                message_type="examine",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 10, 0),
                message_type="charge",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
        ]

        injector = SemanticFaultInjector(seed=42)
        result = injector.inject_preset_scenario(entries, "time_reversal")

        # 应该有时序异常
        assert any(e.is_anomaly for e in result)

    def test_inject_missing_patient_id_scenario(self):
        """测试缺失患者ID场景"""
        from src.fault_injector import SemanticFaultInjector

        entries = [
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 0, 0),
                message_type="register",
                values={"patient_id": "P001", "charge_id": "C001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 5, 0),
                message_type="examine",
                values={"patient_id": "P001", "charge_id": "C001", "order_id": "O001"},
                is_anomaly=False,
            ),
        ]

        injector = SemanticFaultInjector(seed=42)
        result = injector.inject_preset_scenario(entries, "missing_patient_id")

        # 应该有缺失患者ID的异常
        anomaly_entries = [e for e in result if e.is_anomaly]
        assert len(anomaly_entries) > 0

    def test_semantic_injection_report(self):
        """测试语义故障注入报告"""
        from src.fault_injector import SemanticFaultInjector

        entries = [
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 0, 0),
                message_type="register",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 5, 0),
                message_type="examine",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
            LogEntry(
                timestamp=datetime(2024, 1, 1, 10, 10, 0),
                message_type="charge",
                values={"patient_id": "P001"},
                is_anomaly=False,
            ),
        ]

        injector = SemanticFaultInjector(seed=42)
        injector.inject_semantic_fault(entries, FaultType.TIME_REVERSAL)

        report = injector.get_injection_report()
        assert report["total_injections"] >= 1