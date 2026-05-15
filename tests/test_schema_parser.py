"""Schema 解析器测试"""
import pytest
import json
from pathlib import Path
from src.schema_parser import JSONSchemaParser


@pytest.fixture
def simple_json_schema():
    """简单 JSON Schema"""
    return {
        "title": "register",
        "type": "object",
        "properties": {
            "patient_id": {"type": "string", "description": "患者ID"},
            "patient_name": {"type": "string"},
            "age": {"type": "integer", "minimum": 0, "maximum": 150},
            "is_insured": {"type": "boolean"},
            "register_time": {"type": "string", "format": "date-time"},
        },
        "required": ["patient_id", "patient_name", "register_time"],
    }


@pytest.fixture
def nested_json_schema():
    """嵌套 JSON Schema"""
    return {
        "title": "charge",
        "type": "object",
        "properties": {
            "patient_id": {"type": "string"},
            "order": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "items": {
                        "type": "array",
                        "items": {"type": "string"}
                    },
                },
                "required": ["order_id"]
            },
        },
        "required": ["patient_id"],
    }


@pytest.fixture
def enum_json_schema():
    """带枚举的 JSON Schema"""
    return {
        "title": "visit_type",
        "type": "object",
        "properties": {
            "visit_type": {
                "type": "string",
                "enum": ["first", "return", "emergency"]
            },
            "status": {
                "type": "string",
                "const": "active"
            },
            "department": {
                "type": "string",
                "enum": ["internal", "surgery", "pediatrics"]
            },
        },
    }


@pytest.fixture
def ref_json_schema():
    """带引用的 JSON Schema"""
    return {
        "title": "parent",
        "type": "object",
        "definitions": {
            "patient": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string"},
                    "patient_name": {"type": "string"}
                }
            }
        },
        "properties": {
            "patient": {"$ref": "#/definitions/patient"},
            "doctor": {"type": "string"}
        }
    }


class TestJSONSchemaParser:
    """JSON Schema 解析器测试"""

    def test_parse_simple_schema(self, simple_json_schema):
        """测试解析简单 Schema"""
        parser = JSONSchemaParser()
        schemas = parser.parse_json_schema(simple_json_schema)

        assert len(schemas) == 1
        schema = schemas[0]
        assert schema.message_type == "register"
        assert len(schema.fields) == 5

        # 检查字段名称
        field_names = {f.name for f in schema.fields}
        assert "patient_id" in field_names
        assert "patient_name" in field_names
        assert "age" in field_names

    def test_parse_required_fields(self, simple_json_schema):
        """测试必填字段标记"""
        parser = JSONSchemaParser()
        schemas = parser.parse_json_schema(simple_json_schema)

        schema = schemas[0]
        required_fields = {f.name for f in schema.fields if f.required}
        assert "patient_id" in required_fields
        assert "patient_name" in required_fields
        assert "register_time" in required_fields
        assert "age" not in required_fields

    def test_parse_field_types(self, simple_json_schema):
        """测试字段类型解析"""
        parser = JSONSchemaParser()
        schemas = parser.parse_json_schema(simple_json_schema)

        schema = schemas[0]
        field_map = {f.name: f for f in schema.fields}

        assert field_map["patient_id"].field_type.value == "string"
        assert field_map["age"].field_type.value == "integer"
        assert field_map["is_insured"].field_type.value == "boolean"
        assert field_map["register_time"].field_type.value == "string"

    def test_parse_nested_schema(self, nested_json_schema):
        """测试解析嵌套 Schema"""
        parser = JSONSchemaParser()
        schemas = parser.parse_json_schema(nested_json_schema)

        assert len(schemas) == 1
        schema = schemas[0]

        # 查找嵌套字段
        order_field = next((f for f in schema.fields if f.name == "order"), None)
        assert order_field is not None
        assert order_field.field_type.value == "object"
        assert order_field.nested_fields is not None
        assert len(order_field.nested_fields) == 2

    def test_parse_enum_values(self, enum_json_schema):
        """测试枚举值解析"""
        parser = JSONSchemaParser()
        schemas = parser.parse_json_schema(enum_json_schema)

        schema = schemas[0]
        field_map = {f.name: f for f in schema.fields}

        assert field_map["visit_type"].enum_values == ["first", "return", "emergency"]
        assert field_map["status"].enum_values == ["active"]
        assert field_map["department"].enum_values == ["internal", "surgery", "pediatrics"]

    def test_parse_min_max_values(self, simple_json_schema):
        """测试最小最大值解析"""
        parser = JSONSchemaParser()
        schemas = parser.parse_json_schema(simple_json_schema)

        schema = schemas[0]
        age_field = next(f for f in schema.fields if f.name == "age")

        assert age_field.min_value == 0
        assert age_field.max_value == 150

    def test_parse_format_pattern(self, simple_json_schema):
        """测试格式模式解析"""
        parser = JSONSchemaParser()
        schemas = parser.parse_json_schema(simple_json_schema)

        schema = schemas[0]
        time_field = next(f for f in schema.fields if f.name == "register_time")

        assert time_field.format_pattern == "date-time"

    def test_parse_ref_schema(self, ref_json_schema):
        """测试引用解析 - definitions 中的 Schema 会被独立解析"""
        parser = JSONSchemaParser()
        schemas = parser.parse_json_schema(ref_json_schema)

        # definitions 中的 Schema 会被单独解析，所以会返回多个
        assert len(schemas) >= 1
        # parent schema 应该存在
        type_names = {s.message_type for s in schemas}
        assert "parent" in type_names

    def test_parse_file(self, simple_json_schema, tmp_path):
        """测试从文件解析"""
        schema_path = tmp_path / "test_schema.json"
        with open(schema_path, "w", encoding="utf-8") as f:
            json.dump(simple_json_schema, f)

        parser = JSONSchemaParser()
        schemas = parser.parse_file(str(schema_path))

        assert len(schemas) == 1
        assert schemas[0].message_type == "register"

    def test_parse_multiple_schemas_one_by_one(self, tmp_path):
        """测试分别解析多个 Schema"""
        schemas_data = [
            {
                "title": "register",
                "type": "object",
                "properties": {"patient_id": {"type": "string"}},
            },
            {
                "title": "charge",
                "type": "object",
                "properties": {"amount": {"type": "number"}},
            },
        ]

        parser = JSONSchemaParser()
        # 分别解析每个 schema
        all_schemas = []
        for schema_data in schemas_data:
            parsed = parser.parse_json_schema(schema_data)
            all_schemas.extend(parsed)

        assert len(all_schemas) == 2

    def test_schema_parsed_correctly(self, simple_json_schema):
        """测试 Schema 解析正确性"""
        parser = JSONSchemaParser()
        schemas = parser.parse_json_schema(simple_json_schema)

        assert len(schemas) == 1
        schema = schemas[0]
        assert schema.message_type == "register"
        # 验证字段
        field_names = {f.name for f in schema.fields}
        assert "patient_id" in field_names
        assert "patient_name" in field_names


# 需要添加 timedelta 导入
from datetime import timedelta
from src.models import LogEntry