from __future__ import annotations

from collections.abc import Generator
from typing import TYPE_CHECKING, Any, Self, cast, overload

from ._field_type import FieldType

if TYPE_CHECKING:
    from collections.abc import Buffer, Callable


class Field[T: FieldType]:
    def __init__(
        self,
        cls: type[T],
        offset: int,
        offset_base: Callable[[Any], int] = lambda s: 0,
        condition: Callable[[Any], bool] = lambda c: True,
        transform: Callable[[Any, Any], T] = lambda s, x: x,
        reverse_transform: Callable[[Any, T], Any] = lambda c, x: x,
        doc: str | None = None,
    ):
        self.cls = cls
        self.offset = offset
        self.offset_base: Callable[[Any], int] = offset_base
        self.condition: Callable[[Any], bool] = condition
        self.transform: Callable[[Any, Any], T] = transform
        self.reverse_transform: Callable[[Any, T], Any] = reverse_transform
        self.__doc__ = doc

    def copy(self) -> Field[T]:
        return Field(
            cls=self.cls,
            offset=self.offset,
            offset_base=self.offset_base,
            condition=self.condition,
            transform=self.transform,
            reverse_transform=self.reverse_transform,
            doc=self.__doc__,
        )

    def __set_name__(self, owner: type[Buffer], name: str) -> None:
        self.__name__ = name

    @overload
    def __get__(self, instance: None, owner: type[Buffer]) -> Self: ...
    @overload
    def __get__(self, instance: Buffer, owner: type[Buffer]) -> T: ...

    def __get__(self, instance: Buffer | None, owner: type[Buffer]) -> T | Self:
        if instance is None:
            return self

        self._check_condition(instance)
        ret = self.cls.unpack_from(
            instance,
            self.offset_base(instance) + self.offset,
        )
        return self.transform(instance, ret)

    def __set__(self, instance: Buffer, value: Any) -> None:
        self._check_condition(instance)
        processed_value = self.reverse_transform(instance, value)
        value = self.cls(processed_value)  # type: ignore
        value.pack_into(instance, self.offset_base(instance) + self.offset)

    def getter[C: Callable[[Any, Any], Any]](self, transform: C) -> C:
        self.transform = transform
        return transform

    def setter[C: Callable[[Any, Any], Any]](self, reverse_transform: C) -> C:
        self.reverse_transform = reverse_transform
        return reverse_transform

    def enable_if[C: Callable[[Any], bool]](self, condition: C) -> C:
        self.condition = condition
        return condition

    def based_on_offset[C: Callable[[Any], int]](self, offset_base: C) -> C:
        self.offset_base = offset_base
        return offset_base

    def _check_condition(self, instance: Buffer) -> None:
        if not self.condition(instance):
            raise ValueError(f"Can not call this method {self.__name__}")

    def verify(self, instance: Buffer):
        value = self.__get__(instance, type(instance))
        return value.verify()


def iter_fields[C: Buffer](cls: type[C]) -> Generator[Field[Any]]:
    for field in cls.__dict__.values():
        if isinstance(field, Field):
            if TYPE_CHECKING:
                field = cast(Field[Any], field)
            yield field
