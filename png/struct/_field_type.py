from __future__ import annotations

import struct
from collections.abc import Callable, Sequence
from types import NoneType
from typing import TYPE_CHECKING, Any, Protocol, Self

from ._error import EnumVerifyError

if TYPE_CHECKING:
    from collections.abc import Buffer


class FieldType(Protocol):
    @classmethod
    def unpack_from(cls, buffer: Buffer, offset: int) -> Self: ...

    def pack_into(self, buffer: Buffer, offset: int) -> None: ...

    def verify(self) -> None: ...


class Int32(int):
    @classmethod
    def unpack_from(cls, buffer: Buffer, offset: int) -> Self:
        return cls(struct.unpack_from(">I", buffer, offset)[0])

    def pack_into(self, buffer: Buffer, offset: int) -> None:
        return struct.pack_into(">I", buffer, offset, self)

    def verify(self) -> None:
        pass


class Int16(int):
    @classmethod
    def unpack_from(cls, buffer: Buffer, offset: int) -> Self:
        return cls(struct.unpack_from(">H", buffer, offset)[0])

    def pack_into(self, buffer: Buffer, offset: int) -> None:
        return struct.pack_into(">H", buffer, offset, self)

    def verify(self) -> None:
        pass


class Int8(int):
    @classmethod
    def unpack_from(cls, buffer: Buffer, offset: int) -> Self:
        return cls(struct.unpack_from(">B", buffer, offset)[0])

    def pack_into(self, buffer: Buffer, offset: int) -> None:
        return struct.pack_into(">B", buffer, offset, self)

    def verify(self) -> None:
        pass


if TYPE_CHECKING:
    # Cheating for type checker
    from enum import EnumMeta as _EnumMetaBase
    from enum import IntEnum as _EnumBase
else:
    _EnumMetaBase = type
    _EnumBase = object


_EnumCls = None  # Lazy initialize


def _is_dunder(name: str):
    """
    Returns True if a __dunder__ name, False otherwise.
    """
    return (
        len(name) > 4
        and name[:2] == name[-2:] == "__"
        and name[2] != "_"
        and name[-3] != "_"
    )


class _EnumMeta(_EnumMetaBase):
    def __new__(
        cls,
        name: str,
        bases: tuple[type, ...],
        namespace: dict[str, Any],
        /,
        **kwds: Any,
    ):
        def filter_base(bases: Sequence[type]):
            for base in bases:
                if base not in (_EnumCls, object):
                    return base
            return NoneType

        base = filter_base(bases)
        if base is not NoneType:
            map = {
                key: base(value)
                for key, value in namespace.items()
                if not isinstance(value, Callable) and not _is_dunder(key)
            }
            rev_map = {value: key for key, value in map.items()}

            def __repr__(self: Enum) -> str:
                if self in rev_map:
                    return f"{name}.{rev_map[self]}"
                return f"{name}@{self}"

            def verify(self: Enum):
                if self not in rev_map:
                    raise EnumVerifyError(
                        field_name=name,
                        allowed=sorted(rev_map.keys()),
                        actual_value=int(self),
                        enum_type=type(self),
                    )

            namespace["__repr__"] = __repr__
            namespace["verify"] = verify

        enum_cls = super().__new__(cls, name, bases, namespace, **kwds)  # pyright: ignore[reportArgumentType]
        if base is not NoneType:
            for key, value in map.items():  # pyright: ignore[reportPossiblyUnboundVariable]
                setattr(enum_cls, key, enum_cls.__new__(enum_cls, value))  # pyright: ignore[reportCallIssue]
        return enum_cls


class Enum(_EnumBase, metaclass=_EnumMeta):
    def verify(self): ...


_EnumCls = Enum
