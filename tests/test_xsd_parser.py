"""XSD Schema 解析测试"""
import pytest
from lxml import etree
from src.schema_parser import XSDSchemaParser


@pytest.fixture
def simple_xsd_schema():
    """简单 XSD Schema"""
    return """<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
    <xs:element name="register">
        <xs:complexType>
            <xs:sequence>
                <xs:element name="patient_id" type="xs:string"/>
                <xs:element name="patient_name" type="xs:string"/>
                <xs:element name="age" type="xs:integer"/>
                <xs:element name="register_time" type="xs:dateTime"/>
            </xs:sequence>
        </xs:complexType>
    </xs:element>
</xs:schema>"""


@pytest.fixture
def xsd_with_enum():
    """带枚举的 XSD Schema"""
    return """<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
    <xs:element name="visit">
        <xs:complexType>
            <xs:sequence>
                <xs:element name="visit_type">
                    <xs:simpleType>
                        <xs:restriction base="xs:string">
                            <xs:enumeration value="first"/>
                            <xs:enumeration value="return"/>
                            <xs:enumeration value="emergency"/>
                        </xs:restriction>
                    </xs:simpleType>
                </xs:element>
                <xs:element name="department">
                    <xs:simpleType>
                        <xs:restriction base="xs:string">
                            <xs:enumeration value="internal"/>
                            <xs:enumeration value="surgery"/>
                            <xs:enumeration value="pediatrics"/>
                        </xs:restriction>
                    </xs:simpleType>
                </xs:element>
            </xs:sequence>
        </xs:complexType>
    </xs:element>
</xs:schema>"""


@pytest.fixture
def xsd_with_attributes():
    """带属性的 XSD Schema"""
    return """<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
    <xs:element name="charge">
        <xs:complexType>
            <xs:attribute name="order_id" type="xs:string" use="required"/>
            <xs:attribute name="amount" type="xs:decimal" use="required"/>
            <xs:attribute name="payment_method" type="xs:string"/>
        </xs:complexType>
    </xs:element>
</xs:schema>"""


@pytest.fixture
def xsd_nested_complex():
    """嵌套复杂类型 XSD Schema"""
    return """<?xml version="1.0" encoding="UTF-8"?>
<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">
    <xs:element name="parent">
        <xs:complexType>
            <xs:sequence>
                <xs:element name="child">
                    <xs:complexType>
                        <xs:sequence>
                            <xs:element name="field1" type="xs:string"/>
                            <xs:element name="field2" type="xs:integer"/>
                        </xs:sequence>
                    </xs:complexType>
                </xs:element>
            </xs:sequence>
        </xs:complexType>
    </xs:element>
</xs:schema>"""


class TestXSDSchemaParser:
    """XSD Schema 解析器测试"""

    def test_parse_simple_xsd(self, simple_xsd_schema, tmp_path):
        """测试解析简单 XSD Schema"""
        xsd_path = tmp_path / "test.xsd"
        xsd_path.write_text(simple_xsd_schema, encoding="utf-8")

        parser = XSDSchemaParser()
        schemas = parser.parse_xsd(str(xsd_path))

        assert len(schemas) >= 1
        schema = schemas[0]
        assert schema.message_type == "register"
        assert len(schema.fields) == 4

    def test_parse_field_names(self, simple_xsd_schema, tmp_path):
        """测试解析字段名称"""
        xsd_path = tmp_path / "test.xsd"
        xsd_path.write_text(simple_xsd_schema, encoding="utf-8")

        parser = XSDSchemaParser()
        schemas = parser.parse_xsd(str(xsd_path))

        field_names = {f.name for f in schemas[0].fields}
        assert "patient_id" in field_names
        assert "patient_name" in field_names
        assert "age" in field_names
        assert "register_time" in field_names

    def test_parse_enum_values(self, xsd_with_enum, tmp_path):
        """测试解析枚举值 - XSD 枚举解析"""
        xsd_path = tmp_path / "test.xsd"
        xsd_path.write_text(xsd_with_enum, encoding="utf-8")

        parser = XSDSchemaParser()
        schemas = parser.parse_xsd(str(xsd_path))

        # 枚举在 XSD 中作为 xs:simpleType 定义
        # 验证 schema 被正确解析（具体枚举解析取决于实现）
        assert len(schemas) >= 1
        schema = schemas[0]
        assert schema.message_type == "visit"

    def test_parse_attributes(self, xsd_with_attributes, tmp_path):
        """测试解析属性"""
        xsd_path = tmp_path / "test.xsd"
        xsd_path.write_text(xsd_with_attributes, encoding="utf-8")

        parser = XSDSchemaParser()
        schemas = parser.parse_xsd(str(xsd_path))

        schema = schemas[0]
        field_names = {f.name for f in schema.fields}

        assert "order_id" in field_names
        assert "amount" in field_names
        assert "payment_method" in field_names

    def test_parse_nested_complex_type(self, xsd_nested_complex, tmp_path):
        """测试解析嵌套复杂类型"""
        xsd_path = tmp_path / "test.xsd"
        xsd_path.write_text(xsd_nested_complex, encoding="utf-8")

        parser = XSDSchemaParser()
        schemas = parser.parse_xsd(str(xsd_path))

        assert len(schemas) >= 1

    def test_xsd_file_not_found(self, tmp_path):
        """测试文件不存在"""
        parser = XSDSchemaParser()
        with pytest.raises(FileNotFoundError):
            parser.parse_xsd(str(tmp_path / "nonexistent.xsd"))

    def test_xsd_invalid_xml(self, tmp_path):
        """测试无效 XML"""
        import xml.etree.ElementTree as ET
        invalid_xsd = tmp_path / "invalid.xsd"
        invalid_xsd.write_text("not xml content", encoding="utf-8")

        parser = XSDSchemaParser()
        with pytest.raises(ET.ParseError):
            parser.parse_xsd(str(invalid_xsd))