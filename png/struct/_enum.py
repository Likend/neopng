from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ._error import EnumVerifyError

if TYPE_CHECKING:
    # Cheating for type checker
    from enum import EnumMeta as _EnumMetaBase
    from enum import IntEnum as _EnumBase
else:
    _EnumMetaBase = type
    _EnumBase = int


class _EnumMeta(_EnumMetaBase):
    def __new__(
        cls,
        name: str,
        bases: tuple[type, ...],
        namespace: dict[str, Any],
        /,
        **kwds: Any,
    ):
        rev_map = {
            value: key for key, value in namespace.items() if isinstance(value, int)
        }

        def __repr__(self: Enum) -> str:
            if self in rev_map:
                return f"{name}.{rev_map[self]}"
            return f"{name}@{int(self)}"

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
        for key, value in namespace.items():
            if isinstance(value, int):
                setattr(enum_cls, key, enum_cls.__new__(enum_cls, value))  # pyright: ignore[reportCallIssue]
        return enum_cls


class Enum(_EnumBase, metaclass=_EnumMeta):
    def verify(self): ...
