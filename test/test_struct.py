import pytest

from png.struct import Enum, field


class Fixture:
    def __init__(self) -> None:
        self.buffer = bytearray([10, 20, 30, 40, 50, 60, 70, 80])
        self.switch = False

    def __buffer__(self, flags: int) -> memoryview:
        return self.buffer.__buffer__(flags)

    @field(">B", 0)
    def uint8(self) -> int: ...

    @field(">H", 2)
    def uint16(self) -> int: ...

    @field(">I", 2)
    def uint32(self) -> int: ...

    class Type(Enum):
        NONE = 70
        HAS = 140

    @field(">B", 6)
    def type(self, v: int) -> Type:
        return self.Type(v)

    @field(">H", 2)
    def uint16_mult10(self, value: int) -> int:
        return value * 10

    @uint16_mult10.setter
    def uint16_mult10_setter(self, value: int) -> int:
        return value // 10

    @field(">I", 2)
    def uint32_conditional(self) -> int: ...

    @uint32_conditional.enable_if
    def uint32_conditional_condition(self) -> bool:
        return self.switch

    @field(">B", 0)
    def field0(self) -> int: ...
    @field(">B", 1)
    def field1(self) -> int: ...
    @field(">B", 2)
    def field2(self) -> int: ...
    @field(">B", 3)
    def field3(self) -> int: ...

    @field0.getter
    @field1.getter
    @field2.getter
    @field3.getter
    def _field_getter(self, value: int) -> int:
        return value * 100

    @field0.setter
    @field1.setter
    @field2.setter
    @field3.setter
    def _field_setter(self, value: int) -> int:
        return value // 100

    @field0.enable_if
    @field1.enable_if
    @field2.enable_if
    @field3.enable_if
    def _field_condition(self) -> bool:
        return self.switch

    @field(">B", 1)
    def offset_field(self) -> int: ...

    @offset_field.based_on_offset
    def offset_field_based_offset(self) -> int:
        return 5


def test_field_int():
    cls = Fixture()
    assert cls.uint8 == 10
    assert cls.uint16 == (30 << 8) + 40
    assert cls.uint32 == (30 << 24) + (40 << 16) + (50 << 8) + 60

    cls.uint8 = 100
    assert cls.buffer == bytearray([100, 20, 30, 40, 50, 60, 70, 80])
    cls.uint16 = (230 << 8) + 240
    assert cls.buffer == bytearray([100, 20, 230, 240, 50, 60, 70, 80])
    cls.uint32 = (30 << 24) + (40 << 16) + (250 << 8) + 255
    assert cls.buffer == bytearray([100, 20, 30, 40, 250, 255, 70, 80])


def test_field_enum():
    cls = Fixture()
    assert cls.type == Fixture.Type.NONE
    assert cls.type == 70
    assert type(Fixture.Type.NONE) is Fixture.Type
    assert type(cls.type) is Fixture.Type

    cls.type = Fixture.Type.HAS
    assert cls.buffer == bytearray([10, 20, 30, 40, 50, 60, 140, 80])
    cls.type = 150  # pyright: ignore[reportAttributeAccessIssue]
    assert cls.buffer == bytearray([10, 20, 30, 40, 50, 60, 150, 80])


def test_field_transform():
    cls = Fixture()
    assert cls.uint16_mult10 == ((30 << 8) + 40) * 10

    cls.uint16_mult10 = (30 << 8) + 40
    assert cls.buffer == bytearray([10, 20, 3, 4, 50, 60, 70, 80])


def test_field_condition():
    cls = Fixture()
    cls.switch = False
    with pytest.raises(Exception) as _exeinfo:
        _c = cls.uint32_conditional
    with pytest.raises(Exception) as _exeinfo:
        cls.uint32_conditional = 1

    cls.switch = True
    assert cls.uint32 == cls.uint32_conditional
    cls.uint32_conditional = 100
    assert cls.uint32 == cls.uint32_conditional
    assert cls.buffer == bytearray([10, 20, 0, 0, 0, 100, 70, 80])


def test_field_chain():
    cls = Fixture()
    cls.switch = False
    with pytest.raises(Exception) as _exeinfo:
        _ = cls.field0
    with pytest.raises(Exception) as _exeinfo:
        _ = cls.field1
    with pytest.raises(Exception) as _exeinfo:
        _ = cls.field2
    with pytest.raises(Exception) as _exeinfo:
        _ = cls.field3
    with pytest.raises(Exception) as _exeinfo:
        cls.field0 = 1
    with pytest.raises(Exception) as _exeinfo:
        cls.field1 = 1
    with pytest.raises(Exception) as _exeinfo:
        cls.field2 = 1
    with pytest.raises(Exception) as _exeinfo:
        cls.field3 = 1

    cls.switch = True
    assert cls.field0 == 1000
    assert cls.field1 == 2000
    assert cls.field2 == 3000
    assert cls.field3 == 4000

    cls.field0 = 4000
    cls.field1 = 3000
    cls.field2 = 2000
    cls.field3 = 1000
    assert cls.buffer == bytearray([40, 30, 20, 10, 50, 60, 70, 80])


def test_field_offset_base():
    cls = Fixture()
    assert cls.offset_field == 70

    cls.offset_field = 7
    assert cls.buffer == bytearray([10, 20, 30, 40, 50, 60, 7, 80])
