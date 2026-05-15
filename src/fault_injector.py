"""故障注入模块 — 字段级故障注入器"""
import random
from datetime import timedelta
from typing import Optional, Any, Callable
from enum import Enum

from src.models import (
    FaultType,
    FaultSeverity,
    FaultInjection,
    LogEntry,
    FieldSchema,
)


class FaultInjector:
    """故障注入器 - 支持字段级故障注入"""

    # 故障类型对应的默认值（用于注入）
    FAULT_DEFAULTS = {
        FaultType.NULL: None,
        FaultType.TYPE_ERROR: "INVALID_TYPE",
        FaultType.VALUE_OUT_OF_RANGE: 999999,
        FaultType.FORMAT_ERROR: "###INVALID_FORMAT###",
        FaultType.DUPLICATE_ID: None,  # 需要特殊处理
        FaultType.IMPOSSIBLE_VALUE: -1,
    }

    def __init__(
        self,
        fault_rate: float = 0.1,
        fault_config: Optional[dict[FaultType, float]] = None,
        seed: Optional[int] = None,
    ):
        """
        初始化故障注入器

        Args:
            fault_rate: 全局故障率（0.0 ~ 1.0）
            fault_config: 各故障类型的注入比例字典，如 {FaultType.NULL: 0.3, FaultType.TYPE_ERROR: 0.2}
            seed: 随机种子（用于可复现）
        """
        self.fault_rate = fault_rate
        self.fault_config = fault_config or {}
        if seed is not None:
            random.seed(seed)

        self._injection_history: list[dict[str, Any]] = []

    def inject_field_fault(
        self,
        entry: LogEntry,
        fault_type: FaultType,
        target_field: str,
        inject_value: Any = None,
    ) -> LogEntry:
        """
        向指定字段注入故障

        Args:
            entry: 日志条目
            fault_type: 故障类型
            target_field: 目标字段名
            inject_value: 可选的注入值（如果不指定，使用默认值）

        Returns:
            修改后的日志条目（返回新实例，原条目不变）
        """
        new_values = entry.values.copy()

        if target_field not in new_values and fault_type != FaultType.NULL:
            # 字段不存在，跳过注入
            return entry

        original_value = new_values.get(target_field)

        if fault_type == FaultType.NULL:
            if inject_value is not None:
                new_values[target_field] = inject_value
            else:
                new_values[target_field] = None

        elif fault_type == FaultType.TYPE_ERROR:
            # 类型错误：注入错误类型的值
            if inject_value is not None:
                new_values[target_field] = inject_value
            else:
                # 根据字段原始类型注入错误类型
                if isinstance(original_value, int):
                    new_values[target_field] = "not_an_integer"
                elif isinstance(original_value, float):
                    new_values[target_field] = "not_a_float"
                elif isinstance(original_value, bool):
                    new_values[target_field] = "not_a_boolean"
                elif isinstance(original_value, str):
                    new_values[target_field] = 12345
                else:
                    new_values[target_field] = "TYPE_ERROR"

        elif fault_type == FaultType.VALUE_OUT_OF_RANGE:
            # 值域越界：注入超出正常范围的值
            if inject_value is not None:
                new_values[target_field] = inject_value
            elif isinstance(original_value, (int, float)):
                new_values[target_field] = original_value * 1000 + 999999
            else:
                new_values[target_field] = 999999

        elif fault_type == FaultType.FORMAT_ERROR:
            # 格式错误：注入格式错误的值
            if inject_value is not None:
                new_values[target_field] = inject_value
            else:
                new_values[target_field] = "###INVALID_FORMAT###"

        elif fault_type == FaultType.DUPLICATE_ID:
            # 重复ID：注入重复的ID值（需要上下文）
            if inject_value is not None:
                new_values[target_field] = inject_value
            else:
                # 简单处理：注入一个重复前缀
                if isinstance(original_value, str) and len(original_value) > 2:
                    new_values[target_field] = original_value[:2] + "00" + original_value[2:]
                else:
                    new_values[target_field] = f"DUP_{original_value}"

        elif fault_type == FaultType.IMPOSSIBLE_VALUE:
            # 不可能值：注入一个物理上不可能的值
            if inject_value is not None:
                new_values[target_field] = inject_value
            elif isinstance(original_value, (int, float)):
                new_values[target_field] = -999999
            else:
                new_values[target_field] = "IMPOSSIBLE"

        # 记录注入历史
        self._injection_history.append({
            "timestamp": entry.timestamp.isoformat(),
            "message_type": entry.message_type,
            "field": target_field,
            "fault_type": fault_type.value,
            "original_value": original_value,
            "injected_value": new_values.get(target_field),
        })

        return LogEntry(
            timestamp=entry.timestamp,
            message_type=entry.message_type,
            values=new_values,
            is_anomaly=True,
            anomaly_reason=f"{fault_type.value} on field '{target_field}'",
        )

    def inject_random_fault(
        self,
        entry: LogEntry,
        available_fields: Optional[list[str]] = None,
    ) -> LogEntry:
        """
        随机故障注入 - 按配置的概率随机选择字段和故障类型

        Args:
            entry: 日志条目
            available_fields: 可注入的字段列表（如果为 None，使用所有字段）

        Returns:
            修改后的日志条目，如果没有触发故障则返回原条目
        """
        # 检查是否触发故障
        if random.random() > self.fault_rate:
            return entry

        available_fields = available_fields or list(entry.values.keys())
        if not available_fields:
            return entry

        # 选择目标字段
        target_field = random.choice(available_fields)

        # 根据配置选择故障类型
        fault_type = self._select_fault_type()

        # 执行注入
        return self.inject_field_fault(entry, fault_type, target_field)

    def _select_fault_type(self) -> FaultType:
        """根据配置选择故障类型"""
        if not self.fault_config:
            # 默认均匀分布
            return random.choice(list(FaultType))

        # 按配置权重选择
        weights = []
        types = []
        for ft, weight in self.fault_config.items():
            weights.append(weight)
            types.append(ft)

        if not types:
            return random.choice(list(FaultType))

        # 归一化权重
        total = sum(weights)
        if total <= 0:
            return random.choice(list(FaultType))

        probs = [w / total for w in weights]
        return random.choices(types, weights=probs, k=1)[0]

    def inject_batch_faults(
        self,
        entries: list[LogEntry],
        fault_config: dict[str, Any],
    ) -> list[LogEntry]:
        """
        批量故障注入配置

        Args:
            entries: 日志条目列表
            fault_config: 批量配置，如：
                {
                    "null_rate": 0.1,
                    "type_error_rate": 0.05,
                    "target_fields": ["patient_id", "amount"],
                }

        Returns:
            注入故障后的日志条目列表
        """
        result = []

        # 解析配置
        target_fields = fault_config.get("target_fields")
        null_rate = fault_config.get("null_rate", 0.0)
        type_error_rate = fault_config.get("type_error_rate", 0.0)
        value_out_of_range_rate = fault_config.get("value_out_of_range_rate", 0.0)
        format_error_rate = fault_config.get("format_error_rate", 0.0)

        for entry in entries:
            if target_fields:
                # 指定字段注入
                for field in target_fields:
                    if field not in entry.values:
                        continue

                    # 按概率决定故障类型
                    rand = random.random()
                    cumulative = 0.0

                    if rand < null_rate:
                        entry = self.inject_field_fault(entry, FaultType.NULL, field)
                    elif rand < null_rate + type_error_rate:
                        entry = self.inject_field_fault(entry, FaultType.TYPE_ERROR, field)
                    elif rand < null_rate + type_error_rate + value_out_of_range_rate:
                        entry = self.inject_field_fault(entry, FaultType.VALUE_OUT_OF_RANGE, field)
                    elif rand < null_rate + type_error_rate + value_out_of_range_rate + format_error_rate:
                        entry = self.inject_field_fault(entry, FaultType.FORMAT_ERROR, field)
            else:
                # 随机字段注入
                entry = self.inject_random_fault(entry, target_fields)

            result.append(entry)

        return result

    def inject_context_aware_fault(
        self,
        entries: list[LogEntry],
        fault_type: FaultType,
        target_field: str,
        cascade_fields: Optional[list[str]] = None,
    ) -> list[LogEntry]:
        """
        上下文感知故障注入 - 某些故障会引发关联字段连锁反应

        Args:
            entries: 日志条目列表
            fault_type: 故障类型
            target_field: 目标字段名
            cascade_fields: 连锁影响字段列表（如删除患者ID导致计费记录失去关联）

        Returns:
            修改后的日志条目列表
        """
        if not entries:
            return entries

        result = []

        # 在列表中间某个位置注入故障（不是第一个也不是最后一个）
        fault_position = random.randint(1, len(entries) - 1) if len(entries) > 2 else 0

        for i, entry in enumerate(entries):
            if i == fault_position:
                # 注入主故障
                entry = self.inject_field_fault(entry, fault_type, target_field)

                # 如果有连锁字段，执行连锁反应
                if cascade_fields:
                    for cascade_field in cascade_fields:
                        if cascade_field in entry.values:
                            entry = self._apply_cascade_effect(
                                entry, fault_type, cascade_field
                            )

            result.append(entry)

        return result

    def _apply_cascade_effect(
        self,
        entry: LogEntry,
        fault_type: FaultType,
        cascade_field: str,
    ) -> LogEntry:
        """
        应用连锁效应

        Args:
            entry: 日志条目
            fault_type: 已注入的主故障类型
            cascade_field: 连锁影响字段

        Returns:
            修改后的日志条目
        """
        new_values = entry.values.copy()

        if fault_type == FaultType.NULL:
            # 空值导致的连锁反应
            if cascade_field == "patient_id" and "charge_id" in new_values:
                # 患者ID为空导致计费记录失去关联
                new_values["charge_id"] = None
            elif cascade_field == "order_id" and "charge_id" in new_values:
                # 医嘱ID为空导致计费无法匹配
                new_values["charge_id"] = None

        elif fault_type == FaultType.PATIENT_ID_MISMATCH:
            # 患者ID不一致导致的连锁反应
            if cascade_field == "charge_id":
                # 计费记录的患者ID与主记录不一致
                new_values["charge_id"] = f"MISMATCH_{new_values.get('charge_id', '')}"

        entry = LogEntry(
            timestamp=entry.timestamp,
            message_type=entry.message_type,
            values=new_values,
            is_anomaly=True,
            anomaly_reason=f"Cascade effect: {fault_type.value} on '{cascade_field}'",
        )

        return entry

    def get_injection_report(self) -> dict[str, Any]:
        """
        获取故障注入报告

        Returns:
            故障注入报告字典
        """
        total_injections = len(self._injection_history)

        if total_injections == 0:
            return {
                "total_injections": 0,
                "by_type": {},
                "by_field": {},
            }

        # 按类型统计
        by_type: dict[str, int] = {}
        by_field: dict[str, int] = {}

        for record in self._injection_history:
            ft = record["fault_type"]
            field = record["field"]

            by_type[ft] = by_type.get(ft, 0) + 1
            by_field[field] = by_field.get(field, 0) + 1

        return {
            "total_injections": total_injections,
            "by_type": by_type,
            "by_field": by_field,
            "history": self._injection_history[-100:],  # 保留最近100条
        }

    def clear_history(self) -> None:
        """清空注入历史"""
        self._injection_history.clear()

    def set_fault_rate(self, rate: float) -> None:
        """设置故障率"""
        self.fault_rate = max(0.0, min(1.0, rate))

    def set_fault_config(self, config: dict[FaultType, float]) -> None:
        """设置故障类型配置"""
        self.fault_config = config


# 预定义的故障场景
PRESET_SCENARIOS = {
    "time_reversal": {
        "fault_type": FaultType.TIME_REVERSAL,
        "description": "时间倒流 - 日志时间戳出现倒序",
    },
    "missing_patient_id": {
        "fault_type": FaultType.NULL,
        "target_field": "patient_id",
        "cascade_fields": ["charge_id", "order_id"],
        "description": "患者ID缺失 - 引发计费和医嘱关联丢失",
    },
    "duplicate_order_id": {
        "fault_type": FaultType.DUPLICATE_ID,
        "target_field": "order_id",
        "description": "订单ID重复 - 导致系统无法区分不同医嘱",
    },
    "invalid_amount": {
        "fault_type": FaultType.VALUE_OUT_OF_RANGE,
        "target_field": "amount",
        "description": "金额越界 - 费用金额超出合理范围",
    },
    "type_confusion": {
        "fault_type": FaultType.TYPE_ERROR,
        "target_field": "amount",
        "description": "类型混淆 - 金额字段被注入字符串",
    },
}


def create_fault_injector_from_scenario(
    scenario_name: str,
    fault_rate: float = 0.1,
    seed: Optional[int] = None,
) -> FaultInjector:
    """
    从预定义场景创建故障注入器

    Args:
        scenario_name: 场景名称（如 "time_reversal", "missing_patient_id"）
        fault_rate: 故障率
        seed: 随机种子

    Returns:
        配置好的故障注入器
    """
    injector = FaultInjector(fault_rate=fault_rate, seed=seed)

    if scenario_name in PRESET_SCENARIOS:
        scenario = PRESET_SCENARIOS[scenario_name]
        # 配置故障类型权重
        fault_type = scenario.get("fault_type", FaultType.NULL)
        injector.set_fault_config({fault_type: 1.0})

    return injector


class SemanticFaultInjector:
    """语义级故障注入器 - 在序列级别注入语义故障"""

    def __init__(self, seed: Optional[int] = None):
        if seed is not None:
            random.seed(seed)
        self._injection_history: list[dict[str, Any]] = []

    def inject_semantic_fault(
        self,
        entries: list[LogEntry],
        fault_type: FaultType,
        config: Optional[dict[str, Any]] = None,
    ) -> list[LogEntry]:
        """
        在序列级别注入语义故障

        Args:
            entries: 日志条目列表
            fault_type: 语义故障类型
            config: 可选配置（如严重度等）

        Returns:
            注入故障后的日志条目列表
        """
        config = config or {}
        severity = config.get("severity", FaultSeverity.MODERATE)

        if fault_type == FaultType.TIME_REVERSAL:
            return self._inject_time_reversal(entries)
        elif fault_type == FaultType.BEFORE_REGISTRATION:
            return self._inject_before_registration(entries)
        elif fault_type == FaultType.CHARGE_BEFORE_ORDER:
            return self._inject_charge_before_order(entries)
        elif fault_type == FaultType.PATIENT_ID_MISMATCH:
            return self._inject_patient_id_mismatch(entries, severity)
        elif fault_type == FaultType.IMPOSSIBLE_DURATION:
            return self._inject_impossible_duration(entries)
        else:
            return entries

    def _inject_time_reversal(self, entries: list[LogEntry]) -> list[LogEntry]:
        """时间倒流 - 随机选择一段日志反转时间顺序"""
        if len(entries) < 3:
            return entries

        # 随机选择反转的起止位置
        start_idx = random.randint(0, len(entries) - 3)
        end_idx = random.randint(start_idx + 1, min(start_idx + 5, len(entries) - 1))

        result = entries.copy()
        segment = result[start_idx:end_idx + 1]

        # 反转时间戳
        timestamps = [e.timestamp for e in segment]
        timestamps.reverse()

        new_entries = []
        for i, entry in enumerate(segment):
            new_values = entry.values.copy()
            new_entry = LogEntry(
                timestamp=timestamps[i],
                message_type=entry.message_type,
                values=new_values,
                is_anomaly=True,
                anomaly_reason=f"time_reversal at position [{start_idx}-{end_idx}]",
            )
            new_entries.append(new_entry)

        # 替换片段
        result[start_idx:end_idx + 1] = new_entries

        self._injection_history.append({
            "fault_type": "time_reversal",
            "position": f"{start_idx}-{end_idx}",
            "severity": "severe",
        })

        return result

    def _inject_before_registration(self, entries: list[LogEntry]) -> list[LogEntry]:
        """在挂号前就诊 - 将某条就诊记录的时间戳提前到挂号之前"""
        # 找到第一条 register 之后的第一条 examine
        register_idx = -1
        examine_idx = -1

        for i, entry in enumerate(entries):
            if entry.message_type == "register" and register_idx < 0:
                register_idx = i
            elif entry.message_type == "examine" and register_idx >= 0 and examine_idx < 0:
                examine_idx = i
                break

        if examine_idx < 0 or register_idx < 0:
            return entries

        result = entries.copy()
        register_time = entries[register_idx].timestamp

        # 将 examine 的时间提前到挂号之前
        new_time = register_time - timedelta(minutes=random.randint(5, 30))

        entry = result[examine_idx]
        new_values = entry.values.copy()
        result[examine_idx] = LogEntry(
            timestamp=new_time,
            message_type=entry.message_type,
            values=new_values,
            is_anomaly=True,
            anomaly_reason="examine before registration",
        )

        self._injection_history.append({
            "fault_type": "before_registration",
            "position": examine_idx,
            "original_register_time": register_time.isoformat(),
            "fault_time": new_time.isoformat(),
            "severity": "severe",
        })

        return result

    def _inject_charge_before_order(self, entries: list[LogEntry]) -> list[LogEntry]:
        """先计费后医嘱 - 将计费记录的时间戳提前到医嘱之前"""
        order_idx = -1
        charge_idx = -1

        for i, entry in enumerate(entries):
            if entry.message_type == "order" and order_idx < 0:
                order_idx = i
            elif entry.message_type == "charge" and order_idx >= 0 and charge_idx < 0:
                charge_idx = i
                break

        if charge_idx < 0 or order_idx < 0:
            return entries

        result = entries.copy()
        order_time = entries[order_idx].timestamp

        # 将 charge 的时间提前到 order 之前
        new_time = order_time - timedelta(minutes=random.randint(1, 10))

        entry = result[charge_idx]
        new_values = entry.values.copy()
        result[charge_idx] = LogEntry(
            timestamp=new_time,
            message_type=entry.message_type,
            values=new_values,
            is_anomaly=True,
            anomaly_reason="charge before order",
        )

        self._injection_history.append({
            "fault_type": "charge_before_order",
            "position": charge_idx,
            "original_order_time": order_time.isoformat(),
            "fault_time": new_time.isoformat(),
            "severity": "severe",
        })

        return result

    def _inject_patient_id_mismatch(
        self,
        entries: list[LogEntry],
        severity: FaultSeverity = FaultSeverity.MODERATE,
    ) -> list[LogEntry]:
        """患者ID不一致 - 在序列中间某处改变患者ID"""
        if len(entries) < 2:
            return entries

        # 找到中间位置（不是第一个也不是最后一个）
        fault_position = random.randint(1, len(entries) - 1)

        result = entries.copy()
        entry = result[fault_position]

        # 随机改变患者ID
        new_patient_id = f"MISMATCH_{random.randint(1000, 9999)}"
        new_values = entry.values.copy()
        new_values["patient_id"] = new_patient_id

        result[fault_position] = LogEntry(
            timestamp=entry.timestamp,
            message_type=entry.message_type,
            values=new_values,
            is_anomaly=True,
            anomaly_reason=f"patient_id changed to {new_patient_id} at position {fault_position}",
        )

        self._injection_history.append({
            "fault_type": "patient_id_mismatch",
            "position": fault_position,
            "new_patient_id": new_patient_id,
            "severity": severity.value,
        })

        return result

    def _inject_impossible_duration(self, entries: list[LogEntry]) -> list[LogEntry]:
        """不可能时长 - 将某个时间间隔设置为负数或极大值"""
        if len(entries) < 2:
            return entries

        # 找到一对相邻的条目（涉及时间间隔的）
        fault_position = random.randint(0, len(entries) - 2)

        result = entries.copy()
        entry1 = result[fault_position]
        entry2 = result[fault_position + 1]

        # 将 entry2 的时间设置为 entry1 之前（负时长）
        new_time = entry1.timestamp - timedelta(minutes=random.randint(5, 60))

        new_values = entry2.values.copy()
        result[fault_position + 1] = LogEntry(
            timestamp=new_time,
            message_type=entry2.message_type,
            values=new_values,
            is_anomaly=True,
            anomaly_reason=f"impossible duration at position {fault_position + 1}",
        )

        self._injection_history.append({
            "fault_type": "impossible_duration",
            "position": fault_position + 1,
            "fault_time": new_time.isoformat(),
            "severity": "severe",
        })

        return result

    def inject_preset_scenario(
        self,
        entries: list[LogEntry],
        scenario_name: str,
    ) -> list[LogEntry]:
        """
        注入预定义故障场景

        Args:
            entries: 日志条目列表
            scenario_name: 场景名称（time_reversal, missing_patient_id,
                          duplicate_order_id, invalid_amount, type_confusion）

        Returns:
            注入故障后的日志条目列表
        """
        scenario_map = {
            "time_reversal": FaultType.TIME_REVERSAL,
            "missing_patient_id": FaultType.NULL,
            "duplicate_order_id": FaultType.DUPLICATE_ID,
            "invalid_amount": FaultType.VALUE_OUT_OF_RANGE,
            "type_confusion": FaultType.TYPE_ERROR,
        }

        fault_type = scenario_map.get(scenario_name)
        if fault_type is None:
            return entries

        # 特殊处理 missing_patient_id 场景
        if scenario_name == "missing_patient_id":
            return self._inject_missing_patient_id_scenario(entries)

        return self.inject_semantic_fault(entries, fault_type)

    def _inject_missing_patient_id_scenario(self, entries: list[LogEntry]) -> list[LogEntry]:
        """缺失患者ID场景 - 在中间位置将患者ID置空"""
        if len(entries) < 2:
            return entries

        fault_position = random.randint(1, len(entries) - 1)

        result = entries.copy()
        entry = result[fault_position]

        new_values = entry.values.copy()
        new_values["patient_id"] = None

        # 连锁影响 charge_id 和 order_id
        if "charge_id" in new_values:
            new_values["charge_id"] = None
        if "order_id" in new_values:
            new_values["order_id"] = None

        result[fault_position] = LogEntry(
            timestamp=entry.timestamp,
            message_type=entry.message_type,
            values=new_values,
            is_anomaly=True,
            anomaly_reason=f"missing_patient_id at position {fault_position} with cascade",
        )

        self._injection_history.append({
            "fault_type": "missing_patient_id",
            "position": fault_position,
            "cascade": ["charge_id", "order_id"],
            "severity": "severe",
        })

        return result

    def get_injection_report(self) -> dict[str, Any]:
        """获取语义故障注入报告"""
        return {
            "total_injections": len(self._injection_history),
            "history": self._injection_history,
        }

    def clear_history(self) -> None:
        """清空注入历史"""
        self._injection_history.clear()