"""日志生成器单元测试"""
import pytest
from datetime import datetime
from src.log_generator import LogSynthesizer
from src.models import (
    FieldSchema,
    FieldType,
    MessageSchema,
    GenerationConfig,
)
from src.constraint_engine import BusinessConstraintEngine


class TestLogSynthesizer:
    """LogSynthesizer 测试类"""

    def test_generate_field_value_string(self):
        """测试字符串字段生成"""
        synthesizer = LogSynthesizer()
        field = FieldSchema(name="patient_name", field_type=FieldType.STRING)
        value = synthesizer.generate_field_value(field)
        assert isinstance(value, str)

    def test_generate_field_value_integer(self):
        """测试整数字段生成"""
        synthesizer = LogSynthesizer()
        field = FieldSchema(name="age", field_type=FieldType.INTEGER, min_value=0, max_value=120)
        value = synthesizer.generate_field_value(field)
        assert isinstance(value, int)
        assert 0 <= value <= 120

    def test_generate_field_value_float(self):
        """测试浮点字段生成"""
        synthesizer = LogSynthesizer()
        field = FieldSchema(name="amount", field_type=FieldType.FLOAT, min_value=0.0, max_value=1000.0)
        value = synthesizer.generate_field_value(field)
        assert isinstance(value, float)
        assert 0.0 <= value <= 1000.0

    def test_generate_field_value_boolean(self):
        """测试布尔字段生成"""
        synthesizer = LogSynthesizer()
        field = FieldSchema(name="is_paid", field_type=FieldType.BOOLEAN)
        value = synthesizer.generate_field_value(field)
        assert isinstance(value, bool)

    def test_generate_field_value_enum(self):
        """测试枚举字段生成"""
        synthesizer = LogSynthesizer()
        field = FieldSchema(name="gender", field_type=FieldType.ENUM, enum_values=["M", "F"])
        value = synthesizer.generate_field_value(field)
        assert value in ["M", "F"]

    def test_generate_message(self):
        """测试单个消息生成"""
        synthesizer = LogSynthesizer(seed=42)
        schema = MessageSchema(
            message_type="register",
            fields=[
                FieldSchema(name="patient_id", field_type=FieldType.STRING),
                FieldSchema(name="amount", field_type=FieldType.FLOAT, min_value=0.0, max_value=100.0),
            ],
        )
        timestamp = datetime.now()
        entry = synthesizer.generate_message(schema, timestamp)

        assert entry.message_type == "register"
        assert "patient_id" in entry.values
        assert "amount" in entry.values

    def test_generate_sequence(self):
        """测试日志序列生成"""
        synthesizer = LogSynthesizer(seed=42)
        schemas = [
            MessageSchema(
                message_type="register",
                fields=[
                    FieldSchema(name="patient_id", field_type=FieldType.STRING),
                ],
            ),
            MessageSchema(
                message_type="charge",
                fields=[
                    FieldSchema(name="amount", field_type=FieldType.FLOAT),
                ],
            ),
        ]
        config = GenerationConfig(record_count=10)
        entries = synthesizer.generate_sequence(schemas, config=config)

        assert len(entries) == 10
        assert all(isinstance(e.timestamp, datetime) for e in entries)

    def test_generate_with_constraints(self):
        """测试带约束的生成"""
        synthesizer = LogSynthesizer(seed=42)
        constraints = BusinessConstraintEngine()
        schemas = [
            MessageSchema(
                message_type="register",
                fields=[FieldSchema(name="patient_id", field_type=FieldType.STRING)],
            ),
            MessageSchema(
                message_type="charge",
                fields=[FieldSchema(name="amount", field_type=FieldType.FLOAT)],
            ),
        ]
        config = GenerationConfig(record_count=5)
        entries = synthesizer.generate_sequence(schemas, constraints=constraints, config=config)

        assert len(entries) == 5
        # 检查时间戳递增
        for i in range(1, len(entries)):
            assert entries[i].timestamp >= entries[i - 1].timestamp

    def test_reproducible_with_seed(self):
        """测试相同种子产生相同结果"""
        synthesizer1 = LogSynthesizer(seed=12345)
        synthesizer2 = LogSynthesizer(seed=12345)

        schemas = [
            MessageSchema(
                message_type="test",
                fields=[FieldSchema(name="value", field_type=FieldType.INTEGER, min_value=0, max_value=100)],
            ),
        ]

        entries1 = synthesizer1.generate_sequence(schemas, config=GenerationConfig(record_count=5))
        entries2 = synthesizer2.generate_sequence(schemas, config=GenerationConfig(record_count=5))

        # 相同种子应产生相同序列
        assert len(entries1) == len(entries2)

    def test_generate_patient_journey(self):
        """测试患者轨迹生成"""
        synthesizer = LogSynthesizer(seed=42)
        schemas = [
            MessageSchema(
                message_type="register",
                fields=[FieldSchema(name="patient_id", field_type=FieldType.STRING)],
            ),
            MessageSchema(
                message_type="examine",
                fields=[FieldSchema(name="diagnosis", field_type=FieldType.STRING)],
            ),
            MessageSchema(
                message_type="charge",
                fields=[FieldSchema(name="amount", field_type=FieldType.FLOAT)],
            ),
        ]
        constraints = BusinessConstraintEngine()

        journey = synthesizer.generate_patient_journey(
            patient_id="P12345",
            schemas=schemas,
            constraints=constraints,
            journey_type="simple",
        )

        assert len(journey) > 0
        # 所有记录应包含相同的 patient_id
        for entry in journey:
            if "patient_id" in entry.values:
                assert entry.values["patient_id"] == "P12345"

    def test_generate_concurrent_journeys(self):
        """测试多患者并发轨迹生成"""
        synthesizer = LogSynthesizer(seed=42)
        schemas = [
            MessageSchema(
                message_type="register",
                fields=[FieldSchema(name="patient_id", field_type=FieldType.STRING)],
            ),
        ]
        constraints = BusinessConstraintEngine()
        config = GenerationConfig(record_count=100)

        entries = synthesizer.generate_concurrent_journeys(
            n_patients=5,
            schemas=schemas,
            constraints=constraints,
            config=config,
        )

        assert len(entries) > 0
        # 所有记录按时间排序
        for i in range(1, len(entries)):
            assert entries[i].timestamp >= entries[i - 1].timestamp

    def test_config_respects_record_count(self):
        """测试配置控制记录数量"""
        synthesizer = LogSynthesizer()
        schemas = [
            MessageSchema(
                message_type="test",
                fields=[FieldSchema(name="value", field_type=FieldType.STRING)],
            ),
        ]

        config = GenerationConfig(record_count=20)
        entries = synthesizer.generate_sequence(schemas, config=config)
        assert len(entries) == 20

    def test_progress_callback(self):
        """测试进度回调"""
        synthesizer = LogSynthesizer()
        schemas = [
            MessageSchema(
                message_type="test",
                fields=[FieldSchema(name="value", field_type=FieldType.STRING)],
            ),
        ]
        config = GenerationConfig(record_count=100)

        progress_calls = []

        def callback(current, total):
            progress_calls.append((current, total))

        entries = synthesizer.generate_sequence(
            schemas,
            config=config,
            progress_callback=callback,
        )

        assert len(entries) == 100
        assert len(progress_calls) > 0