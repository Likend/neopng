from png.field import Enum, field


class Fixture:
    def __init__(self) -> None:
        self.buffer = bytearray([10, 20, 30, 40, 50, 60, 70, 80])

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
    def type(self) -> Type: ...


def test_field_getter_int():
    cls = Fixture()
    assert cls.uint8 == 10
    assert cls.uint16 == (30 << 8) + 40
    assert cls.uint32 == (30 << 24) + (40 << 16) + (50 << 8) + 60


def test_field_setter_int():
    cls = Fixture()
    cls.uint8 = 100
    assert cls.buffer == bytearray([100, 20, 30, 40, 50, 60, 70, 80])
    cls.uint16 = (230 << 8) + 240
    assert cls.buffer == bytearray([100, 20, 230, 240, 50, 60, 70, 80])
    cls.uint32 = (30 << 24) + (40 << 16) + (250 << 8) + 255
    assert cls.buffer == bytearray([100, 20, 30, 40, 250, 255, 70, 80])


def test_field_getter_enum():
    cls = Fixture()
    assert cls.type == Fixture.Type.NONE


def test_field_setter_enum():
    cls = Fixture()
    cls.type = Fixture.Type(Fixture.Type.HAS) # weird
    assert cls.buffer == bytearray([10, 20, 30, 40, 50, 60, 140, 80])
    cls.type = 150   # pyright: ignore[reportAttributeAccessIssue]
    assert cls.buffer == bytearray([10, 20, 30, 40, 50, 60, 150, 80])
