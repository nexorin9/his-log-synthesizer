"""合成日志生成器 — 核心随机生成逻辑与患者轨迹生成"""
import random
from datetime import datetime, timedelta
from typing import Any, Optional, Callable
from src.models import (
    FieldSchema,
    FieldType,
    MessageSchema,
    LogEntry,
    GenerationConfig,
    FaultInjection,
)
from src.constraint_engine import BusinessConstraintEngine


class LogSynthesizer:
    """合成日志生成器"""

    def __init__(
        self,
        config: Optional[GenerationConfig] = None,
        seed: Optional[int] = None,
    ):
        self.config = config or GenerationConfig()
        if seed is not None:
            self.config.random_seed = seed
        if self.config.random_seed is not None:
            random.seed(self.config.random_seed)

        self._faker_initialized = False
        self._faker = None

    def _init_faker(self) -> None:
        """初始化 Faker 实例（延迟加载）"""
        if not self._faker_initialized:
            try:
                from faker import Faker
                self._faker = Faker(["zh_CN"])
                if self.config.random_seed is not None:
                    self._faker.seed_instance(self.config.random_seed)
                self._faker_initialized = True
            except ImportError:
                self._faker = None
                self._faker_initialized = True

    def generate_field_value(
        self,
        field_schema: FieldSchema,
        context: Optional[dict[str, Any]] = None,
    ) -> Any:
        """
        基于字段Schema生成随机合法值

        Args:
            field_schema: 字段 Schema 定义
            context: 上下文信息（包含已生成的字段值等）

        Returns:
            合法的字段值
        """
        self._init_faker()
        context = context or {}

        # 如果有枚举值
        if field_schema.enum_values:
            return random.choice(field_schema.enum_values)

        field_type = field_schema.field_type

        if field_type == FieldType.ENUM and field_schema.enum_values:
            return random.choice(field_schema.enum_values)

        if field_type == FieldType.STRING:
            if field_schema.format_pattern == "date-time":
                return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
            elif field_schema.format_pattern == "date":
                return datetime.now().strftime("%Y-%m-%d")
            elif field_schema.format_pattern == "time":
                return datetime.now().strftime("%H:%M:%S")
            elif field_schema.format_pattern == "email":
                if self._faker:
                    return self._faker.email()
                return f"user{random.randint(1000, 9999)}@hospital.com"
            elif field_schema.format_pattern == "phone":
                if self._faker:
                    return self._faker.phone_number()
                return f"138{random.randint(10000000, 99999999)}"
            elif field_schema.format_pattern == "id-card":
                if self._faker:
                    return self._faker.ssn()
                return f"110101{random.randint(1950, 2000)}{random.randint(1, 12):02d}{random.randint(1, 28):02d}{random.randint(1000, 9999)}"
            else:
                # 随机字符串
                return f"val_{random.randint(1000, 9999)}"

        elif field_type == FieldType.INTEGER:
            min_val = field_schema.min_value if field_schema.min_value is not None else 0
            max_val = field_schema.max_value if field_schema.max_value is not None else 10000
            return random.randint(int(min_val), int(max_val))

        elif field_type == FieldType.FLOAT:
            min_val = field_schema.min_value if field_schema.min_value is not None else 0.0
            max_val = field_schema.max_value if field_schema.max_value is not None else 1000.0
            return round(random.uniform(float(min_val), float(max_val)), 2)

        elif field_type == FieldType.BOOLEAN:
            return random.choice([True, False])

        elif field_type == FieldType.DATETIME:
            return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

        elif field_type == FieldType.ARRAY:
            return []

        elif field_type == FieldType.OBJECT:
            return {}

        else:
            return f"value_{random.randint(1000, 9999)}"

    def generate_message(
        self,
        schema: MessageSchema,
        timestamp: datetime,
        context: Optional[dict[str, Any]] = None,
    ) -> LogEntry:
        """
        生成符合Schema的单个消息

        Args:
            schema: 消息 Schema 定义
            timestamp: 时间戳
            context: 上下文信息

        Returns:
            生成的日志条目
        """
        context = context or {}
        values = {}

        for field in schema.fields:
            # 跳过嵌套字段（简化处理）
            if field.nested_fields:
                nested_values = {}
                for nested_field in field.nested_fields:
                    nested_values[nested_field.name] = self.generate_field_value(
                        nested_field, context
                    )
                values[field.name] = nested_values
            else:
                values[field.name] = self.generate_field_value(field, context)

        # 如果上下文中有 patient_id，确保保持一致
        if "patient_id" in context and "patient_id" in values:
            values["patient_id"] = context["patient_id"]

        return LogEntry(
            timestamp=timestamp,
            message_type=schema.message_type,
            values=values,
            is_anomaly=False,
        )

    def generate_sequence(
        self,
        schemas: list[MessageSchema],
        constraints: Optional[BusinessConstraintEngine] = None,
        config: Optional[GenerationConfig] = None,
        progress_callback: Optional[Callable[[int, int], None]] = None,
    ) -> list[LogEntry]:
        """
        生成符合业务约束的连续日志序列

        Args:
            schemas: 消息 Schema 列表
            constraints: 约束引擎（可选）
            config: 生成配置（可选）
            progress_callback: 进度回调函数 (current, total)

        Returns:
            生成的日志条目列表
        """
        config = config or self.config
        constraints = constraints or BusinessConstraintEngine()

        if not schemas:
            return []

        # 按消息类型分组 Schema
        schema_by_type = {s.message_type: s for s in schemas}

        entries: list[LogEntry] = []
        current_time = config.start_time or datetime.now()

        # 生成记录数
        total = config.record_count

        for i in range(total):
            # 选择消息类型（基于约束和随机）
            available_types = list(schema_by_type.keys())
            if constraints and hasattr(constraints, "DEFAULT_MESSAGE_ORDER"):
                # 按默认顺序生成，但允许随机变化
                order = constraints.DEFAULT_MESSAGE_ORDER
                available_in_order = [t for t in order if t in available_types]
                if available_in_order:
                    # 大部分按顺序，偶尔随机选择增加变化
                    if random.random() < 0.8 and available_in_order:
                        msg_type = random.choice(available_in_order[:min(3, len(available_in_order))])
                    else:
                        msg_type = random.choice(available_types)
                else:
                    msg_type = random.choice(available_types)
            else:
                msg_type = random.choice(available_types)

            schema = schema_by_type[msg_type]

            # 生成上下文（携带 patient_id 等信息）
            context = {}
            if entries and "patient_id" in entries[-1].values:
                context["patient_id"] = entries[-1].values["patient_id"]

            # 生成时间戳（应用约束）
            if entries and constraints:
                prev_time = entries[-1].timestamp
                # 查找相关的顺序约束
                constraint = None
                for c in constraints.get_constraints():
                    if hasattr(c, "before_type") and c.after_type == msg_type:
                        constraint = c
                        break
                current_time = constraints.generate_time_offset(prev_time, constraint)
            else:
                # 随机时间增量
                current_time = current_time + timedelta(seconds=random.randint(1, 300))

            # 生成消息
            entry = self.generate_message(schema, current_time, context)
            entries.append(entry)

            # 进度回调
            if progress_callback and (i + 1) % 100 == 0:
                progress_callback(i + 1, total)

        return entries

    def generate_patient_journey(
        self,
        patient_id: str,
        schemas: list[MessageSchema],
        constraints: Optional[BusinessConstraintEngine] = None,
        config: Optional[GenerationConfig] = None,
        journey_type: Optional[str] = None,
    ) -> list[LogEntry]:
        """
        生成单个患者的完整就诊轨迹

        Args:
            patient_id: 患者ID
            schemas: 消息 Schema 列表
            constraints: 约束引擎
            config: 生成配置
            journey_type: 就诊类型（simple: 只开药, exam: 检查, inpatient: 住院）

        Returns:
            患者就诊轨迹日志列表
        """
        config = config or self.config
        constraints = constraints or BusinessConstraintEngine()
        journey_type = journey_type or self._choose_journey_type()

        entries: list[LogEntry] = []
        current_time = config.start_time or datetime.now()

        # 生成挂号
        register_schema = self._get_schema_by_type(schemas, "register")
        if register_schema:
            entry = self._create_entry(
                register_schema, current_time, {"patient_id": patient_id}
            )
            entries.append(entry)

        # 生成基础轨迹（挂号 -> 就诊 -> 收费 -> 发药）
        base_sequence = ["register", "triage", "examine", "charge", "dispense"]

        for msg_type in base_sequence:
            schema = self._get_schema_by_type(schemas, msg_type)
            if not schema:
                continue

            # 应用时间约束
            if entries and constraints:
                prev_time = entries[-1].timestamp
                current_time = constraints.generate_time_offset(prev_time, None)

            context = {"patient_id": patient_id}
            entry = self._create_entry(schema, current_time, context)
            entries.append(entry)

        # 根据就诊类型添加特定轨迹
        if journey_type == "exam":
            # 添加检查
            for lab_type in ["lab", "radiology"]:
                schema = self._get_schema_by_type(schemas, lab_type)
                if schema:
                    if entries and constraints:
                        prev_time = entries[-1].timestamp
                        current_time = constraints.generate_time_offset(prev_time, None)
                    entry = self._create_entry(schema, current_time, {"patient_id": patient_id})
                    entries.append(entry)

            # 报告
            report_schema = self._get_schema_by_type(schemas, "report")
            if report_schema:
                if entries and constraints:
                    prev_time = entries[-1].timestamp
                    current_time = constraints.generate_time_offset(prev_time, None)
                entry = self._create_entry(report_schema, current_time, {"patient_id": patient_id})
                entries.append(entry)

        elif journey_type == "inpatient":
            # 住院轨迹
            for msg_type in ["admit", "order", "charge", "lab", "radiology", "report", "discharge"]:
                schema = self._get_schema_by_type(schemas, msg_type)
                if schema:
                    if entries and constraints:
                        prev_time = entries[-1].timestamp
                        current_time = constraints.generate_time_offset(prev_time, None)
                    entry = self._create_entry(schema, current_time, {"patient_id": patient_id})
                    entries.append(entry)

        # 如果是单纯开药（simple），结束
        # 否则继续其他轨迹

        return entries

    def generate_concurrent_journeys(
        self,
        n_patients: int,
        schemas: list[MessageSchema],
        constraints: Optional[BusinessConstraintEngine] = None,
        config: Optional[GenerationConfig] = None,
    ) -> list[LogEntry]:
        """
        支持多患者并发入诊的轨迹生成

        Args:
            n_patients: 患者数量
            schemas: 消息 Schema 列表
            constraints: 约束引擎
            config: 生成配置

        Returns:
            所有患者的就诊轨迹日志列表
        """
        config = config or self.config

        all_entries: list[LogEntry] = []

        for i in range(n_patients):
            patient_id = f"P{random.randint(10000, 99999)}"
            journey_type = self._choose_journey_type()

            journey = self.generate_patient_journey(
                patient_id=patient_id,
                schemas=schemas,
                constraints=constraints,
                config=config,
                journey_type=journey_type,
            )
            all_entries.extend(journey)

        # 按时间排序
        all_entries.sort(key=lambda e: e.timestamp)

        return all_entries

    def generate_session(
        self,
        start_time: datetime,
        n_patients: int,
        schemas: list[MessageSchema],
        constraints: Optional[BusinessConstraintEngine] = None,
        config: Optional[GenerationConfig] = None,
    ) -> list[LogEntry]:
        """
        模拟一个时段（如上午8:00-12:00）的完整日志会话

        Args:
            start_time: 开始时间
            n_patients: 患者数量
            schemas: 消息 Schema 列表
            constraints: 约束引擎
            config: 生成配置

        Returns:
            时段内所有日志条目
        """
        config = config or self.config
        config.start_time = start_time

        # 生成并发轨迹
        entries = self.generate_concurrent_journeys(
            n_patients=n_patients,
            schemas=schemas,
            constraints=constraints,
            config=config,
        )

        # 过滤在时段内的记录（到结束时间或最大时长4小时）
        end_time = start_time + timedelta(hours=4)
        entries = [e for e in entries if start_time <= e.timestamp <= end_time]

        return entries

    def _choose_journey_type(self) -> str:
        """选择就诊类型（加权随机）"""
        rand = random.random()
        if rand < 0.5:
            return "simple"  # 50% 单纯开药
        elif rand < 0.8:
            return "exam"  # 30% 检查
        else:
            return "inpatient"  # 20% 住院

    def _get_schema_by_type(self, schemas: list[MessageSchema], msg_type: str) -> Optional[MessageSchema]:
        """根据消息类型获取 Schema"""
        for s in schemas:
            if s.message_type == msg_type:
                return s
        return None

    def _create_entry(
        self,
        schema: MessageSchema,
        timestamp: datetime,
        context: dict[str, Any],
    ) -> LogEntry:
        """创建日志条目"""
        values = {}
        for field in schema.fields:
            if field.nested_fields:
                nested_values = {}
                for nested_field in field.nested_fields:
                    nested_values[nested_field.name] = self.generate_field_value(nested_field, context)
                values[field.name] = nested_values
            else:
                values[field.name] = self.generate_field_value(field, context)

        # 保持 patient_id 一致
        if "patient_id" in context:
            values["patient_id"] = context["patient_id"]

        return LogEntry(
            timestamp=timestamp,
            message_type=schema.message_type,
            values=values,
            is_anomaly=False,
        )