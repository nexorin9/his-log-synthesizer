"""核心数据模型与类型定义"""
from dataclasses import dataclass, field
from typing import Any, Optional
from datetime import datetime
from enum import Enum
import json


class FieldType(Enum):
    """字段类型枚举"""
    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    BOOLEAN = "boolean"
    DATETIME = "datetime"
    ARRAY = "array"
    OBJECT = "object"
    ENUM = "enum"


@dataclass
class FieldSchema:
    """字段 Schema 定义"""
    name: str
    field_type: FieldType
    required: bool = False
    enum_values: Optional[list] = None
    format_pattern: Optional[str] = None
    min_value: Optional[Any] = None
    max_value: Optional[Any] = None
    nested_fields: Optional[list] = None  # 用于 object 类型

    def from_dict(data: dict) -> "FieldSchema":
        """从字典创建 FieldSchema"""
        field_type_str = data.get("type", "string")
        field_type_map = {
            "string": FieldType.STRING,
            "integer": FieldType.INTEGER,
            "number": FieldType.FLOAT,
            "float": FieldType.FLOAT,
            "boolean": FieldType.BOOLEAN,
            "array": FieldType.ARRAY,
            "object": FieldType.OBJECT,
        }
        field_type = field_type_map.get(field_type_str, FieldType.STRING)

        # 处理枚举
        enum_values = None
        if "enum" in data:
            enum_values = data["enum"]
        elif field_type == FieldType.STRING and "const" in data:
            enum_values = [data["const"]]

        # 处理嵌套字段
        nested_fields = None
        if field_type == FieldType.OBJECT and "properties" in data:
            nested_fields = [
                FieldSchema.from_dict(prop_data)
                for prop_name, prop_data in data["properties"].items()
            ]

        return FieldSchema(
            name=data.get("name", data.get("title", "")),
            field_type=field_type,
            required=data.get("required", False),
            enum_values=enum_values,
            format_pattern=data.get("format"),
            min_value=data.get("minimum"),
            max_value=data.get("maximum"),
            nested_fields=nested_fields,
        )

    def to_dict(self) -> dict:
        """转换为字典"""
        result = {
            "name": self.name,
            "type": self.field_type.value,
            "required": self.required,
        }
        if self.enum_values:
            result["enum"] = self.enum_values
        if self.format_pattern:
            result["format"] = self.format_pattern
        if self.min_value is not None:
            result["minimum"] = self.min_value
        if self.max_value is not None:
            result["maximum"] = self.max_value
        return result


@dataclass
class MessageSchema:
    """消息 Schema 定义"""
    message_type: str
    fields: list[FieldSchema]
    parent_type: Optional[str] = None
    description: Optional[str] = None

    def from_dict(data: dict) -> "MessageSchema":
        """从字典创建 MessageSchema"""
        message_type = data.get("title", data.get("name", "unknown"))

        # 解析字段
        fields = []
        properties = data.get("properties", {})
        required_fields = data.get("required", [])

        for field_name, field_data in properties.items():
            field_data["name"] = field_name
            field_schema = FieldSchema.from_dict(field_data)
            field_schema.required = field_name in required_fields
            fields.append(field_schema)

        return MessageSchema(
            message_type=message_type,
            fields=fields,
            parent_type=data.get("parent"),
            description=data.get("description"),
        )

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "title": self.message_type,
            "description": self.description,
            "properties": {
                f.name: f.to_dict() for f in self.fields
            },
            "required": [f.name for f in self.fields if f.required],
        }

    def get_field(self, name: str) -> Optional[FieldSchema]:
        """获取字段定义"""
        for f in self.fields:
            if f.name == name:
                return f
        return None


@dataclass
class LogEntry:
    """单条日志条目"""
    timestamp: datetime
    message_type: str
    values: dict[str, Any]
    is_anomaly: bool = False
    anomaly_reason: Optional[str] = None

    def from_dict(data: dict) -> "LogEntry":
        """从字典创建 LogEntry"""
        timestamp = data.get("timestamp")
        if isinstance(timestamp, str):
            timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        elif isinstance(timestamp, (int, float)):
            timestamp = datetime.fromtimestamp(timestamp)

        return LogEntry(
            timestamp=timestamp,
            message_type=data.get("message_type", data.get("type", "unknown")),
            values=data.get("values", data.get("data", {})),
            is_anomaly=data.get("is_anomaly", False),
            anomaly_reason=data.get("anomaly_reason"),
        )

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "timestamp": self.timestamp.isoformat(),
            "message_type": self.message_type,
            "values": self.values,
            "is_anomaly": self.is_anomaly,
            "anomaly_reason": self.anomaly_reason,
        }

    def to_json(self) -> str:
        """转换为 JSON 字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False)

    def model_dump_json(self) -> str:
        """转换为 JSON 字符串 (兼容 Pydantic 风格)"""
        return self.to_json()

    def model_dump(self) -> dict:
        """转换为字典 (兼容 Pydantic 风格)"""
        return self.to_dict()


class FaultType(Enum):
    """故障类型枚举"""
    NULL = "null"                      # 空值
    TYPE_ERROR = "type_error"          # 类型错误
    VALUE_OUT_OF_RANGE = "value_out_of_range"  # 值域越界
    FORMAT_ERROR = "format_error"     # 格式错误
    DUPLICATE_ID = "duplicate_id"      # 重复ID
    IMPOSSIBLE_VALUE = "impossible_value"  # 不可能值
    TIME_REVERSAL = "time_reversal"   # 时间倒流
    BEFORE_REGISTRATION = "before_registration"  # 挂号前就诊
    CHARGE_BEFORE_ORDER = "charge_before_order"  # 先计费后医嘱
    PATIENT_ID_MISMATCH = "patient_id_mismatch"  # 患者ID不一致
    IMPOSSIBLE_DURATION = "impossible_duration"  # 不可能时长


class FaultSeverity(Enum):
    """故障严重度"""
    MINOR = "minor"      # 轻微
    MODERATE = "moderate"  # 中等
    SEVERE = "severe"    # 严重


@dataclass
class FaultInjection:
    """故障注入定义"""
    fault_type: FaultType
    target_fields: list[str]
    inject_value: Any = None
    probability: float = 0.1
    severity: FaultSeverity = FaultSeverity.MODERATE
    description: Optional[str] = None

    def from_dict(data: dict) -> "FaultInjection":
        """从字典创建 FaultInjection"""
        fault_type_str = data.get("fault_type", "null")
        try:
            fault_type = FaultType[fault_type_str.upper()]
        except KeyError:
            fault_type = FaultType.NULL

        severity_str = data.get("severity", "moderate")
        try:
            severity = FaultSeverity[severity_str.upper()]
        except KeyError:
            severity = FaultSeverity.MODERATE

        return FaultInjection(
            fault_type=fault_type,
            target_fields=data.get("target_fields", []),
            inject_value=data.get("inject_value"),
            probability=data.get("probability", 0.1),
            severity=severity,
            description=data.get("description"),
        )

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "fault_type": self.fault_type.value,
            "target_fields": self.target_fields,
            "inject_value": self.inject_value,
            "probability": self.probability,
            "severity": self.severity.value,
            "description": self.description,
        }


@dataclass
class GenerationConfig:
    """生成配置"""
    record_count: int = 100
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    fault_rate: float = 0.0
    fault_types: list[FaultType] = field(default_factory=list)
    random_seed: Optional[int] = None
    output_format: str = "json"  # json, jsonl, csv, xml
    include_anomaly_label: bool = True

    def from_dict(data: dict) -> "GenerationConfig":
        """从字典创建 GenerationConfig"""
        fault_types = []
        for ft_str in data.get("fault_types", []):
            try:
                fault_types.append(FaultType[ft_str.upper()])
            except KeyError:
                pass

        start_time = data.get("start_time")
        if start_time and isinstance(start_time, str):
            start_time = datetime.fromisoformat(start_time)

        end_time = data.get("end_time")
        if end_time and isinstance(end_time, str):
            end_time = datetime.fromisoformat(end_time)

        return GenerationConfig(
            record_count=data.get("record_count", 100),
            start_time=start_time,
            end_time=end_time,
            fault_rate=data.get("fault_rate", 0.0),
            fault_types=fault_types,
            random_seed=data.get("random_seed"),
            output_format=data.get("output_format", "json"),
            include_anomaly_label=data.get("include_anomaly_label", True),
        )

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "record_count": self.record_count,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "fault_rate": self.fault_rate,
            "fault_types": [ft.value for ft in self.fault_types],
            "random_seed": self.random_seed,
            "output_format": self.output_format,
            "include_anomaly_label": self.include_anomaly_label,
        }


@dataclass
class Constraint:
    """约束基类"""
    name: str
    description: Optional[str] = None

    def validate(self, entries: list[LogEntry]) -> tuple[bool, Optional[str]]:
        """验证约束是否满足"""
        raise NotImplementedError


@dataclass
class MessageOrderConstraint(Constraint):
    """消息顺序约束"""
    before_type: str = ""  # 必须在前的消息类型
    after_type: str = ""    # 必须在后的消息类型
    max_interval_seconds: Optional[int] = None  # 最大时间间隔

    def validate(self, entries: list[LogEntry]) -> tuple[bool, Optional[str]]:
        """验证消息顺序"""
        before_entries = [e for e in entries if e.message_type == self.before_type]
        after_entries = [e for e in entries if e.message_type == self.after_type]

        if not before_entries or not after_entries:
            return True, None

        # 检查逻辑顺序：before_type 的最后一条必须在 after_type 的第一条之前
        before_indices = [i for i, e in enumerate(entries) if e.message_type == self.before_type]
        after_indices = [i for i, e in enumerate(entries) if e.message_type == self.after_type]

        if before_indices and after_indices:
            max_before_idx = max(before_indices)
            min_after_idx = min(after_indices)

            if min_after_idx <= max_before_idx:
                return False, f"{self.after_type} 出现在 {self.before_type} 之前（逻辑顺序错误）"

        # 检查时间戳顺序
        min_after_time = min(e.timestamp for e in after_entries)
        max_before_time = max(e.timestamp for e in before_entries)

        if min_after_time < max_before_time:
            return False, f"{self.after_type} 出现在 {self.before_type} 之前（时间倒流）"

        # 检查时间间隔
        if self.max_interval_seconds:
            time_diff = (min_after_time - max_before_time).total_seconds()
            if time_diff > self.max_interval_seconds:
                return False, f"{self.after_type} 与 {self.before_type} 时间间隔超过限制"

        return True, None


@dataclass
class FieldDomainConstraint(Constraint):
    """字段值域约束"""
    message_type: str = ""
    field_name: str = ""
    allowed_values: Optional[list] = None
    min_value: Optional[Any] = None
    max_value: Optional[Any] = None

    def validate(self, entry: LogEntry) -> tuple[bool, Optional[str]]:
        """验证字段值域"""
        if entry.message_type != self.message_type:
            return True, None

        value = entry.values.get(self.field_name)
        if value is None:
            return True, None

        if self.allowed_values and value not in self.allowed_values:
            return False, f"{self.field_name} 值 {value} 不在允许范围内"

        if self.min_value is not None and value < self.min_value:
            return False, f"{self.field_name} 值 {value} 小于最小值 {self.min_value}"

        if self.max_value is not None and value > self.max_value:
            return False, f"{self.field_name} 值 {value} 大于最大值 {self.max_value}"

        return True, None


@dataclass
class CrossRecordConstraint(Constraint):
    """跨记录约束"""
    field_name: str = ""
    reference_field: Optional[str] = None  # 如果为 None，则与自身历史比较

    def validate(self, entries: list[LogEntry]) -> tuple[bool, Optional[str]]:
        """验证跨记录一致性"""
        if not entries:
            return True, None

        # 获取该字段的历史值
        historical_values = []
        for entry in entries:
            if self.field_name in entry.values:
                historical_values.append(entry.values[self.field_name])

        if len(historical_values) < 2:
            return True, None

        # 检查一致性（假设同一患者的所有记录中该字段应相同）
        first_value = historical_values[0]
        for val in historical_values[1:]:
            if val != first_value:
                return False, f"{self.field_name} 在不同记录中不一致: {first_value} vs {val}"

        return True, None