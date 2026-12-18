from __future__ import annotations

import inspect
import struct
from typing import TYPE_CHECKING, Any, overload

from ._enum import Enum
from ._error import EnumVerifyError

if TYPE_CHECKING:
    from collections.abc import Buffer, Callable


class _FieldWrapper[C: Buffer, T]:
    def __init__(
        self,
        format: str,
        offset: int,
        offset_base: Callable[[C], int] = lambda s: 0,
        transform: Callable[[C, Any], T] = lambda s, x: x,
        doc: str | None = None,
    ):
        self.format = format
        self.offset = offset
        self.offset_base = offset_base
        self.transform = transform
        self.reverse_transform: Callable[[C, T], Any] = lambda c, x: x
        self.condition: Callable[[C], bool] = lambda c: True
        self.__doc__ = doc

    def __set_name__(self, owner: type[C], name: str) -> None:
        self.__name__ = name

    @overload
    def __get__(self, instance: None, owner: type[C]) -> _FieldWrapper[C, T]: ...
    @overload
    def __get__(self, instance: C, owner: type[C]) -> T: ...

    def __get__(self, instance: C | None, owner: type[C]) -> T | _FieldWrapper[C, T]:
        if instance is None:
            return self

        self._check_condition(instance)
        ret = struct.unpack_from(
            self.format,
            instance,
            self.offset_base(instance) + self.offset,
        )[0]
        return self.transform(instance, ret)

    def __set__(self, instance: C, value: T) -> None:
        self._check_condition(instance)
        processed_value = self.reverse_transform(instance, value)
        struct.pack_into(
            self.format,
            instance,
            self.offset_base(instance) + self.offset,
            processed_value,
        )

    def getter(self, transform: Callable[[C, Any], T]) -> Callable[[C, Any], T]:
        self.transform = transform
        return transform

    def setter(self, reverse_transform: Callable[[C, T], Any]) -> Callable[[C, T], Any]:
        self.reverse_transform = reverse_transform
        return reverse_transform

    def enable_if(self, condition: Callable[[C], bool]) -> Callable[[C], bool]:
        self.condition = condition
        return condition

    def based_on_offset(self, offset_base: Callable[[C], int]) -> Callable[[C], int]:
        self.offset_base = offset_base
        return offset_base

    def _check_condition(self, instance: C) -> None:
        if not self.condition(instance):
            raise ValueError(f"Can not call this method {self.__name__}")

    def verify(self, chunk: C):
        field = getattr(chunk, self.__name__)
        if isinstance(field, Enum):
            try:
                field.verify()
            except EnumVerifyError as exc:
                exc.field_name = self.__name__
                raise


def _count_positional_required_params(sig: inspect.Signature) -> int:
    params = [
        p
        for p in sig.parameters.values()
        if p.default is inspect.Parameter.empty
        and p.kind
        in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        )
    ]
    return len(params)


class field:
    def __init__(self, format: str, offset: int):
        self.format = format
        self.offset = offset

    def __call__[C: Buffer, T, R](
        self, method: Callable[[C], T] | Callable[[C, R], T]
    ) -> _FieldWrapper[C, T]:
        kwargs: dict[str, Any] = {
            "format": self.format,
            "offset": self.offset,
            "doc": method.__doc__,
        }
        sig = inspect.signature(method)
        n_params = _count_positional_required_params(sig)
        if n_params != 1:
            kwargs["transform"] = method

        return _FieldWrapper[C, T](**kwargs)
