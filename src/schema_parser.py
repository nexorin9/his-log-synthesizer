"""Schema 解析器 — 支持 JSON Schema 和 XSD/XML Schema"""
import json
import xml.etree.ElementTree as ET
from typing import Any, Optional
from pathlib import Path
from src.models import FieldSchema, FieldType, MessageSchema


class JSONSchemaParser:
    """JSON Schema 解析器"""

    def __init__(self):
        self._schemas: list[MessageSchema] = []
        self._refs: dict[str, dict] = {}  # 存储 $ref 引用的定义

    def parse_json_schema(self, json_dict: dict) -> list[MessageSchema]:
        """递归解析 JSON Schema 到 MessageSchema 列表"""
        self._schemas = []
        self._refs = {}

        # 先收集所有 $ref 定义
        self._collect_refs(json_dict)

        # 解析主 Schema
        if "$ref" in json_dict:
            # 引用其他定义
            ref_name = json_dict["$ref"].split("/")[-1]
            if ref_name in self._refs:
                json_dict = self._refs[ref_name]

        # 解析 definitions（如果有）
        if "definitions" in json_dict or "$defs" in json_dict:
            defs = json_dict.get("definitions") or json_dict.get("$defs", {})
            for name, schema in defs.items():
                if "$ref" in schema:
                    ref_name = schema["$ref"].split("/")[-1]
                    if ref_name in self._refs:
                        schema = self._refs[ref_name]
                msg_schema = self._parse_message_schema(name, schema)
                if msg_schema:
                    self._schemas.append(msg_schema)

        # 解析主 Schema 的 properties
        if "properties" in json_dict:
            msg_schema = self._parse_message_schema(
                json_dict.get("title", "root"),
                json_dict
            )
            if msg_schema:
                self._schemas.append(msg_schema)

        return self._schemas

    def _collect_refs(self, schema_dict: dict) -> None:
        """收集所有 $ref 引用定义"""
        if isinstance(schema_dict, dict):
            # 检查 $ref
            if "$ref" in schema_dict:
                ref_path = schema_dict["$ref"]
                ref_name = ref_path.split("/")[-1]
                # 获取引用的实际内容
                if ref_name in schema_dict.get("definitions", {}) or ref_name in schema_dict.get("$defs", {}):
                    defs = schema_dict.get("definitions") or schema_dict.get("$defs", {})
                    if ref_name in defs:
                        self._refs[ref_name] = defs[ref_name]
            # 递归处理
            for key, value in schema_dict.items():
                if isinstance(value, dict):
                    self._collect_refs(value)
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, dict):
                            self._collect_refs(item)

    def _parse_message_schema(self, name: str, schema: dict) -> Optional[MessageSchema]:
        """解析单个 MessageSchema"""
        if not isinstance(schema, dict):
            return None

        # 处理 $ref
        if "$ref" in schema:
            ref_name = schema["$ref"].split("/")[-1]
            if ref_name in self._refs:
                schema = self._refs[ref_name]
            else:
                return None

        fields = []
        properties = schema.get("properties", {})
        required_fields = schema.get("required", [])

        for field_name, field_data in properties.items():
            if not isinstance(field_data, dict):
                continue

            field_data["name"] = field_name
            field_schema = self._parse_field_schema(field_data)
            field_schema.required = field_name in required_fields
            fields.append(field_schema)

        return MessageSchema(
            message_type=name,
            fields=fields,
            parent_type=schema.get("parent"),
            description=schema.get("description"),
        )

    def _parse_field_schema(self, data: dict) -> FieldSchema:
        """解析字段 Schema"""
        field_type_str = data.get("type", "string")
        field_type = self._map_field_type(field_type_str)

        # 处理枚举
        enum_values = None
        if "enum" in data:
            enum_values = data["enum"]
        elif "const" in data:
            enum_values = [data["const"]]

        # 处理嵌套字段（object 类型）
        nested_fields = None
        if field_type == FieldType.OBJECT and "properties" in data:
            nested_fields = []
            for prop_name, prop_data in data["properties"].items():
                if isinstance(prop_data, dict):
                    prop_data["name"] = prop_name
                    nested_fields.append(self._parse_field_schema(prop_data))

        # 处理数组元素类型
        if field_type == FieldType.ARRAY and "items" in data:
            items = data["items"]
            if isinstance(items, dict) and items.get("type"):
                field_type_str = items.get("type", "string")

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

    def _map_field_type(self, type_str: str) -> FieldType:
        """字段类型映射"""
        type_map = {
            "string": FieldType.STRING,
            "integer": FieldType.INTEGER,
            "number": FieldType.FLOAT,
            "float": FieldType.FLOAT,
            "boolean": FieldType.BOOLEAN,
            "array": FieldType.ARRAY,
            "object": FieldType.OBJECT,
        }
        return type_map.get(type_str, FieldType.STRING)

    def parse_file(self, json_file_path: str) -> list[MessageSchema]:
        """从文件路径加载并解析 JSON Schema"""
        path = Path(json_file_path)
        if not path.exists():
            raise FileNotFoundError(f"JSON Schema 文件不存在: {json_file_path}")

        with open(path, "r", encoding="utf-8") as f:
            json_dict = json.load(f)

        return self.parse_json_schema(json_dict)


class XSDSchemaParser:
    """XSD/XML Schema 解析器"""

    def __init__(self):
        self._schemas: list[MessageSchema] = []
        self._namespaces: dict[str, str] = {}

    def parse_xsd(self, xsd_file_path: str) -> list[MessageSchema]:
        """解析 XSD 到 MessageSchema 列表"""
        tree = ET.parse(xsd_file_path)
        root = tree.getroot()

        # 提取命名空间
        self._extract_namespaces(root)

        self._schemas = []
        self._parse_element(root, None)

        return self._schemas

    def _extract_namespaces(self, element: ET.Element) -> None:
        """提取命名空间映射"""
        for prefix, uri in element.attrib.items():
            if prefix.startswith("xmlns"):
                self._namespaces[prefix] = uri

    def _get_tag(self, element: ET.Element) -> str:
        """获取不带命名空间前缀的标签名"""
        tag = element.tag
        if "}" in tag:
            tag = tag.split("}")[1]
        return tag

    def _parse_element(self, element: ET.Element, parent_type: Optional[str]) -> None:
        """递归解析 XSD 元素"""
        tag = self._get_tag(element)

        if tag == "element":
            name = element.get("name")
            msg_type = element.get("type")
            if msg_type and ":" in msg_type:
                msg_type = msg_type.split(":")[-1]

            # 解析元素结构
            fields = []
            for child in element:
                child_tag = self._get_tag(child)
                if child_tag == "complexType":
                    fields = self._parse_complex_type(child)
                elif child_tag == "simpleType":
                    enum_vals = self._parse_simple_type(child)
                    if enum_vals:
                        fields.append(FieldSchema(
                            name=name or "unknown",
                            field_type=FieldType.ENUM,
                            enum_values=enum_vals
                        ))

            if name:
                schema = MessageSchema(
                    message_type=name,
                    fields=fields,
                    parent_type=parent_type
                )
                self._schemas.append(schema)

        elif tag == "complexType":
            name = element.get("name")
            fields = self._parse_complex_type(element)
            if name:
                schema = MessageSchema(
                    message_type=name,
                    fields=fields,
                    parent_type=parent_type
                )
                self._schemas.append(schema)

        elif tag == "schema":
            # 根元素，遍历子元素
            for child in element:
                self._parse_element(child, parent_type)

    def _parse_complex_type(self, element: ET.Element) -> list[FieldSchema]:
        """解析复杂类型"""
        fields = []

        for child in element:
            tag = self._get_tag(child)

            if tag == "sequence":
                for seq_child in child:
                    field = self._parse_sequence_element(seq_child)
                    if field:
                        fields.append(field)

            elif tag == "choice":
                for choice_child in child:
                    field = self._parse_sequence_element(choice_child)
                    if field:
                        fields.append(field)

            elif tag == "all":
                for all_child in child:
                    field = self._parse_sequence_element(all_child)
                    if field:
                        fields.append(field)

            elif tag == "attribute":
                field = self._parse_attribute(child)
                if field:
                    fields.append(field)

            elif tag == "element":
                field = self._parse_sequence_element(child)
                if field:
                    fields.append(field)

        return fields

    def _parse_sequence_element(self, element: ET.Element) -> Optional[FieldSchema]:
        """解析序列中的元素"""
        tag = self._get_tag(element)
        if tag != "element":
            return None

        name = element.get("name")
        msg_type = element.get("type")

        if not name:
            return None

        field_type = FieldType.STRING
        enum_values = None

        if msg_type:
            if ":" in msg_type:
                msg_type = msg_type.split(":")[-1]

            # 映射 XSD 类型到 FieldType
            if msg_type in ("string", "normalizedString", "anyURI"):
                field_type = FieldType.STRING
            elif msg_type in ("integer", "int", "long", "short", "byte"):
                field_type = FieldType.INTEGER
            elif msg_type in ("decimal", "double", "float"):
                field_type = FieldType.FLOAT
            elif msg_type == "boolean":
                field_type = FieldType.BOOLEAN
            elif msg_type == "date":
                field_type = FieldType.DATETIME
            elif msg_type == "time":
                field_type = FieldType.DATETIME
            elif msg_type == "dateTime":
                field_type = FieldType.DATETIME
            elif msg_type in self._simple_type_defs:
                # 引用简单类型定义
                simple_def = self._simple_type_defs.get(msg_type, {})
                enum_values = simple_def.get("enum_values")

        # 检查 minOccurs/maxOccurs
        required = element.get("minOccurs", "1") != "0"
        max_occurs = element.get("maxOccurs", "1")
        is_array = max_occurs == "unbounded" or (isinstance(max_occurs, str) and max_occurs != "1")

        if is_array:
            field_type = FieldType.ARRAY

        return FieldSchema(
            name=name,
            field_type=field_type,
            required=required,
            enum_values=enum_values
        )

    def _parse_attribute(self, element: ET.Element) -> Optional[FieldSchema]:
        """解析属性定义"""
        name = element.get("name")
        attr_type = element.get("type")

        if not name:
            return None

        field_type = FieldType.STRING
        if attr_type:
            if ":" in attr_type:
                attr_type = attr_type.split(":")[-1]
            if attr_type in ("integer", "int", "long"):
                field_type = FieldType.INTEGER
            elif attr_type in ("decimal", "double", "float"):
                field_type = FieldType.FLOAT
            elif attr_type == "boolean":
                field_type = FieldType.BOOLEAN

        return FieldSchema(
            name=name,
            field_type=field_type,
            required=element.get("use") == "required"
        )

    def _parse_simple_type(self, element: ET.Element) -> Optional[list]:
        """解析简单类型（枚举等）"""
        for child in element:
            tag = self._get_tag(child)
            if tag == "restriction":
                base = child.get("base", "")
                if ":" in base:
                    base = base.split(":")[-1]

                enum_values = []
                for restriction_child in child:
                    rtag = self._get_tag(restriction_child)
                    if rtag == "enumeration":
                        value = restriction_child.get("value")
                        if value:
                            enum_values.append(value)

                if enum_values:
                    return enum_values

        return None

    @property
    def _simple_type_defs(self) -> dict:
        """获取已解析的简单类型定义"""
        return {}

    def parse_file(self, xsd_file_path: str) -> list[MessageSchema]:
        """从文件路径加载并解析 XSD"""
        path = Path(xsd_file_path)
        if not path.exists():
            raise FileNotFoundError(f"XSD 文件不存在: {xsd_file_path}")

        return self.parse_xsd(xsd_file_path)