from __future__ import annotations

import inspect
import struct
from collections.abc import Buffer, Sequence
from typing import TYPE_CHECKING, Any, overload, override

if TYPE_CHECKING:
    from collections.abc import Callable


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


class _FieldWrapper[C: Buffer, T]:
    def __init__(
        self,
        format: str,
        offset: int,
        transform: Callable[[C, Any], T] = lambda s, x: x,
        doc: str | None = None,
    ):
        self.format = format
        self.offset = offset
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
            self.offset,
        )[0]
        return self.transform(instance, ret)

    def __set__(self, instance: C, value: T) -> None:
        self._check_condition(instance)
        processed_value = self.reverse_transform(instance, value)
        struct.pack_into(
            self.format,
            instance,
            self.offset,
            processed_value,
        )

    def setter(self, reverse_transform: Callable[[C, T], Any]):
        self.reverse_transform = reverse_transform

    def enable_if(self, condition: Callable[[C], bool]):
        self.condition = condition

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
        sig = inspect.signature(method)
        n_params = _count_positional_required_params(sig)
        if n_params == 1:
            wrapper = _FieldWrapper[C, T](
                format=self.format,
                offset=self.offset,
                doc=method.__doc__,
            )
        else:
            wrapper = _FieldWrapper[C, T](
                format=self.format,
                offset=self.offset,
                doc=method.__doc__,
                transform=method,  # pyright: ignore[reportArgumentType]
            )

        return wrapper


class _EnumMeta(type):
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

        return super().__new__(cls, name, bases, namespace, **kwds)


class Enum(int, metaclass=_EnumMeta):
    def verify(self): ...
