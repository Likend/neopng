from __future__ import annotations

from typing import TYPE_CHECKING, override

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ._field_type import Enum


class VerifyError(Exception): ...


class EnumVerifyError(VerifyError):
    def __init__(
        self,
        field_name: str,
        allowed: Sequence[int],
        actual_value: int,
        enum_type: type[Enum],
    ) -> None:
        super().__init__()
        self.field_name = field_name
        self.allowed = allowed
        self.actual_value = actual_value
        self.enum_type = enum_type

    @override
    def __str__(self) -> str:
        return f"{self.field_name} should be {', '.join(map(str, self.allowed))}, but actually is {self.actual_value}"
