"""测试数据 fixtures"""
import pytest
import yaml
import json
from pathlib import Path
from datetime import datetime
from src.models import (
    MessageSchema,
    FieldSchema,
    FieldType,
    LogEntry,
    MessageOrderConstraint,
    FieldDomainConstraint,
    CrossRecordConstraint,
    GenerationConfig,
)


@pytest.fixture
def sample_message_schema():
    """示例消息 Schema"""
    return MessageSchema(
        message_type="outpatient_register",
        fields=[
            FieldSchema(name="patient_id", field_type=FieldType.STRING, required=True),
            FieldSchema(name="patient_name", field_type=FieldType.STRING, required=True),
            FieldSchema(name="department", field_type=FieldType.STRING, required=True),
            FieldSchema(name="doctor_id", field_type=FieldType.STRING),
            FieldSchema(name="register_time", field_type=FieldType.DATETIME, required=True),
            FieldSchema(name="visit_type", field_type=FieldType.STRING, enum_values=["first", "return"]),
        ],
    )


@pytest.fixture
def sample_charge_schema():
    """示例收费 Schema"""
    return MessageSchema(
        message_type="outpatient_charge",
        fields=[
            FieldSchema(name="patient_id", field_type=FieldType.STRING, required=True),
            FieldSchema(name="order_id", field_type=FieldType.STRING, required=True),
            FieldSchema(name="item_code", field_type=FieldType.STRING, required=True),
            FieldSchema(name="item_name", field_type=FieldType.STRING, required=True),
            FieldSchema(name="amount", field_type=FieldType.FLOAT, required=True, min_value=0),
            FieldSchema(name="payment_method", field_type=FieldType.STRING, enum_values=["cash", "card", "wechat", "alipay"]),
            FieldSchema(name="charge_time", field_type=FieldType.DATETIME, required=True),
        ],
    )


@pytest.fixture
def sample_log_entries():
    """示例日志条目"""
    base_time = datetime(2026, 5, 16, 8, 0, 0)
    return [
        LogEntry(
            timestamp=base_time,
            message_type="register",
            values={
                "patient_id": "P001",
                "patient_name": "张三",
                "department": "内科",
                "visit_type": "first",
            },
        ),
        LogEntry(
            timestamp=base_time + timedelta(minutes=10),
            message_type="examine",
            values={
                "patient_id": "P001",
                "department": "内科",
                "diagnosis": "感冒",
            },
        ),
        LogEntry(
            timestamp=base_time + timedelta(minutes=15),
            message_type="charge",
            values={
                "patient_id": "P001",
                "order_id": "ORD001",
                "item_name": "药品费",
                "amount": 50.0,
                "payment_method": "wechat",
            },
        ),
        LogEntry(
            timestamp=base_time + timedelta(minutes=20),
            message_type="dispense",
            values={
                "patient_id": "P001",
                "prescription_id": "RX001",
                "medicine_name": "感冒灵",
                "quantity": 2,
            },
        ),
    ]


@pytest.fixture
def sample_constraints():
    """示例约束规则"""
    return [
        MessageOrderConstraint(
            name="register_before_examine",
            before_type="register",
            after_type="examine",
            max_interval_seconds=1800,
        ),
        MessageOrderConstraint(
            name="examine_before_charge",
            before_type="examine",
            after_type="charge",
            max_interval_seconds=1800,
        ),
        FieldDomainConstraint(
            name="amount_positive",
            message_type="charge",
            field_name="amount",
            min_value=0,
        ),
        CrossRecordConstraint(
            name="patient_id_consistency",
            field_name="patient_id",
        ),
    ]


@pytest.fixture
def temp_constraint_file(tmp_path):
    """临时约束文件"""
    constraints = {
        "constraints": [
            {
                "type": "message_order",
                "name": "test_order",
                "before_type": "register",
                "after_type": "charge",
                "max_interval_seconds": 3600,
            },
            {
                "type": "field_domain",
                "name": "amount_check",
                "message_type": "charge",
                "field_name": "amount",
                "min_value": 0,
            },
        ]
    }
    file_path = tmp_path / "test_constraints.yaml"
    with open(file_path, "w", encoding="utf-8") as f:
        yaml.dump(constraints, f)
    return str(file_path)


@pytest.fixture
def temp_json_constraint_file(tmp_path):
    """临时 JSON 格式约束文件"""
    constraints = {
        "constraints": [
            {
                "type": "cross_record",
                "name": "patient_id_check",
                "field_name": "patient_id",
            },
        ]
    }
    file_path = tmp_path / "test_constraints.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(constraints, f)
    return str(file_path)


# 需要这个导入
from datetime import timedelta