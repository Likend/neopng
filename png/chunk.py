from __future__ import annotations

import abc
import struct
import zlib
from abc import abstractmethod
from collections.abc import Buffer, Generator, Iterable, MutableSequence, Sequence
from io import BytesIO
from typing import (
    TYPE_CHECKING,
    BinaryIO,
    ClassVar,
    Literal,
    Self,
    final,
    overload,
    override,
)

from .struct import Enum, field


class PngChunkType(bytes):
    def is_ancillary(self):
        """False = critical, True = ancillary

        A decoder can safely ignore the unknown ancillary chunk."""
        return bool((self[0] >> 5) & 1)

    def is_private(self):
        """False = public, True = private

        A chunk is out of PNG specification and defined by applications for
        their own purposes.

        The purpose of this bit is to ensure the namespaces separation beteewn
        public chunks and private chunks. It has no functional significance."""
        return bool((self[1] >> 5) & 1)

    def is_reserved(self):
        return bool((self[2] >> 5) & 1)

    def is_safe_to_copy(self):
        """PNG editors can safely copy this chunk to an edited new file even if
        they don't recognize it. This bit is designed for ancillary chunks."""
        return bool((self[3] >> 5) & 1)

    @override
    def __str__(self) -> str:
        """Chunk type is always encoded in anscii, so it can be converted to a str."""
        return self.decode()

    def verify(self):
        """All character should be uppercase or lowercase ISO 646 [ISO646] letters
        (A-Z or a-z)."""

        def is_letter(val: int):
            return ord("A") <= val <= ord("Z") or ord("a") <= val <= ord("z")

        if len(self) != 4:
            raise ValueError(f"ChunkType size should 4, but actual {len(self)}")
        if not all(filter(is_letter, self)):
            raise ValueError("ChunkType should be A-Z or a-z")


class PngChunk(abc.ABC):
    @property
    @abstractmethod
    def chunk_type(self) -> PngChunkType: ...

    @property
    @abstractmethod
    def chunk_data(self) -> bytearray: ...

    @property
    def crc(self) -> int:
        return zlib.crc32(self.chunk_type + self.chunk_data)

    @property
    def length(self) -> int:
        return len(self.chunk_data)

    @overload
    def to_binary(self, binary: BinaryIO) -> None: ...
    @overload
    def to_binary(self) -> bytes: ...

    def to_binary(self, binary: BinaryIO | None = None) -> None | bytes:
        def write(io: BinaryIO) -> None:
            io.write(struct.pack(">I4s", self.length, self.chunk_type))
            io.write(self.chunk_data)
            io.write(struct.pack(">I", self.crc))

        if binary is None:
            io = BytesIO()
            write(io)
            return io.getvalue()
        else:
            write(binary)

    def __buffer__(self, flags: int) -> memoryview:
        return self.chunk_data.__buffer__(flags)


class GenericPngChunk(PngChunk):
    """Each chunk consists of four parts:

    - Length (4-byte): the length of Chunk Data
    - Chunk Type (4-byte)
    - Chunk Data
    - CRC (4-byte): Cyclic Redundancy Check of Chunk Type + Chunk Data
    """

    def __init__(self, chunk_type: PngChunkType | bytes, chunk_data: Buffer):
        self.chunk_type = chunk_type
        self.chunk_data = chunk_data

    @property
    @override
    def chunk_type(self) -> PngChunkType:
        return self._chunk_type

    @chunk_type.setter
    def chunk_type(self, chunk_type: PngChunkType | bytes):
        self._chunk_type = PngChunkType(chunk_type)

    @property
    @override
    def chunk_data(self) -> bytearray:
        return self._chunk_data

    @chunk_data.setter
    def chunk_data(self, chunk_data: Buffer):
        self._chunk_data = bytearray(chunk_data)

    @classmethod
    def from_binary(cls, binary: BinaryIO | bytes, verify: bool = True) -> Self:
        if isinstance(binary, bytes):
            io = BytesIO(binary)
        else:
            io = binary

        length, chunk_type = struct.unpack(">I4s", io.read(8))
        chunk_data = io.read(length)
        (crc,) = struct.unpack(">I", io.read(4))

        chunk_type = PngChunkType(chunk_type)
        chunk = cls.__new__(cls)
        chunk.chunk_type = chunk_type
        chunk.chunk_data = chunk_data

        if verify:
            if crc != chunk.crc:
                raise ValueError(f"CRC verify failed on chunk {chunk_type}")
            chunk.verify()

        return chunk

    def verify(self) -> None:
        return


class TypedPngChunk(PngChunk):
    CHUNK_TYPE: ClassVar[PngChunkType] = NotImplemented
    # REGISTERED_CHUNK: ClassVar[dict[PngChunkType, type[TypedPngChunk]]] = {}

    def __init__(self, chunk_data: Buffer):
        self.chunk_data = chunk_data

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()

        # if cls.CHUNK_TYPE is NotImplemented:
        #     raise NotImplementedError(
        #         f"CHUNK_TYPE is not defined in subclass of {cls.__name__}"
        #     )

        # cls.REGISTERED_CHUNK[cls.CHUNK_TYPE] = cls

    @property
    @override
    def chunk_data(self) -> bytearray:
        return self._chunk_data

    @chunk_data.setter
    def chunk_data(self, chunk_data: Buffer):
        self._chunk_data = bytearray(chunk_data)

    @property
    @override
    def chunk_type(self) -> PngChunkType:
        return self.CHUNK_TYPE

    def verify(self) -> None:
        pass


@final
class IhdrChunk(TypedPngChunk):
    """IHDR header contains:

    - Width              (4 bytes)
    - Height             (4 bytes)
    - Bit depth          (1 bytes)
    - Color type         (1 bytes)
    - Compression method (1 bytes)
    - Filter method      (1 bytes)
    - Interlace method   (1 bytes)

    This chunk must be appeared first."""

    CHUNK_TYPE = PngChunkType(b"IHDR")

    def __init__(self, chunk_data: Buffer | None = None):
        if chunk_data is None:
            chunk_data = bytearray(13)

        super().__init__(chunk_data)

    class ColorType(Enum):
        GRAYSCALE = 0
        RGB = 2
        INDEXED = 3
        GRAYSCALE_ALPHA = 4
        RGB_ALPHA = 6

        def is_grayscale(self) -> bool:
            return self in [self.GRAYSCALE, self.GRAYSCALE_ALPHA]

        def is_truecolor(self) -> bool:
            return self in [self.RGB, self.RGB_ALPHA]

        def is_indexed(self) -> bool:
            return self == self.INDEXED

        def contains_alpha(self) -> bool:
            return self in [self.GRAYSCALE_ALPHA, self.RGB_ALPHA]

    class CompressionMethod(Enum):
        FLATE = 0

    class FilterMethod(Enum):
        ADATIVE = 0

    class InterlaceMethod(Enum):
        NONE = 0
        ADAM7 = 1

    @field(">I", 0)
    def width(self) -> int: ...

    @field(">I", 4)
    def height(self) -> int: ...

    @field(">B", 8)
    def bit_depth(self) -> int: ...

    @field(">B", 9)
    def color_type(self, i: int) -> ColorType:
        return self.ColorType(i)

    @field(">B", 10)
    def compression_method(self, i: int) -> CompressionMethod:
        return self.CompressionMethod(i)

    @field(">B", 11)
    def filter_method(self, i: int) -> FilterMethod:
        return self.FilterMethod(i)

    @field(">B", 12)
    def interlace_method(self, i: int) -> InterlaceMethod:
        return self.InterlaceMethod(i)

    @override
    def verify(self) -> None:
        if self.length != 13:
            raise ValueError(f"IHDR chunk size should be 13, but actual {self.length}")
        if self.width == 0:
            raise ValueError("width should not be zero")
        if self.height == 0:
            raise ValueError("height should not be zero")
        if self.bit_depth not in {1, 2, 4, 8, 16}:
            raise ValueError(
                f"bit_depth should be 1, 2, 4, 8, 16, but actual {self.bit_depth}"
            )
        type(self).color_type.verify(self)
        allowed_bit_depth = {
            self.ColorType.GRAYSCALE: {1, 2, 4, 8, 16},
            self.ColorType.RGB: {8, 16},
            self.ColorType.INDEXED: {1, 2, 4, 8},
            self.ColorType.GRAYSCALE_ALPHA: {8, 16},
            self.ColorType.RGB_ALPHA: {8, 16},
        }[self.color_type]
        if self.bit_depth not in allowed_bit_depth:
            raise ValueError(
                f"bit_depth should be {', '.join(map(str, sorted(allowed_bit_depth)))} "
                f"for color_type {self.color_type}, but actual {self.bit_depth}"
            )
        type(self).compression_method.verify(self)
        type(self).filter_method.verify(self)
        type(self).interlace_method.verify(self)


class PtleItem:
    """Entry in PLTE chunk contains a 3-byte series of the form:

    - Red   (1 bytes)
    - Greed (1 bytes)
    - Blue  (1 bytes)"""

    def __init__(self, data: memoryview):
        self._data = data

    def get(self) -> tuple[int, int, int]:
        return self.red, self.green, self.blue

    @field(">B", 0)
    def red(self) -> int: ...

    @field(">B", 1)
    def green(self) -> int: ...

    @field(">B", 2)
    def blue(self) -> int: ...

    def __iter__(self) -> Generator[int]:
        """To support sequence unpacking.

        ```python
        red, green, blue = PtleItem(...)
        ```
        """
        yield self.red
        yield self.green
        yield self.blue

    def __buffer__(self, flags: int) -> memoryview:
        return self._data.__buffer__(flags)


@final
class _PtleView(Sequence[PtleItem]):
    def __init__(
        self, data: memoryview, start: int = 0, stop: int | None = None, step: int = 1
    ):
        self._data = data
        self._start = start
        self._stop = stop or len(data) // 3
        self._step = step

    @override
    def __len__(self) -> int:
        return len(range(self._start, self._stop, self._step))

    @overload
    def __getitem__(self, index: int, /) -> PtleItem: ...

    @overload
    def __getitem__(self, index: slice[int | None], /) -> _PtleView: ...

    @override
    def __getitem__(self, index: int | slice[int | None]) -> PtleItem | _PtleView:
        if isinstance(index, int):
            if index < 0:
                index += len(self)
            if not 0 <= index < len(self):
                raise IndexError(index)
            begin = (self._start + self._step * index) * 3
            return PtleItem(self._data[begin : begin + 3])

        start, stop, step = index.indices(len(self))
        start = self._start + self._step * start
        step = step * self._step
        stop = self._start + self._step * stop
        return _PtleView(self._data, start, stop, step)


@final
class PtleChunk(TypedPngChunk, Sequence[PtleItem]):
    """The PTLE chunk contains from 1 to 256 palette entries.
    Each entry contains 3 bytes as mentioned in ``PtleItem``.
    """

    CHUNK_TYPE = PngChunkType(b"PTLE")

    def __init__(self, chunk_data: Buffer):
        super().__init__(chunk_data)
        self._view = _PtleView(memoryview(self.chunk_data))

    @override
    def __len__(self):
        return len(self._view)

    @overload
    def __getitem__(self, index: int, /) -> PtleItem: ...

    @overload
    def __getitem__(self, index: slice[int | None], /) -> _PtleView: ...

    @override
    def __getitem__(self, index: int | slice[int | None]) -> PtleItem | _PtleView:
        return self._view[index]

    @override
    def verify(self) -> None:
        if self.length % 3 != 0:
            raise ValueError("The length of PTLE chunk data should be divided by 3")
        if not 1 <= len(self) <= 256:
            raise ValueError(
                f"The entry number of PTLE chunk should be in range [1, 256], but actual {len(self)}"
            )


@final
class IdatChunk(TypedPngChunk):
    """A single IDAT chunk contains the whole output datastream of the actual
    image data, or part of that if multiple IDAT chunks are layout consecutively.
    Use ``chunk_data` to get compressed datastream."""

    CHUNK_TYPE = PngChunkType(b"IDAT")

    def __init__(self, chunk_data: Buffer):
        super().__init__(chunk_data)


@final
class IendChunk(TypedPngChunk):
    """The IEND chunk specifies the end of image chunks sequence. It should be empty."""

    CHUNK_TYPE = PngChunkType(b"IEND")

    def __init__(self, chunk_data: Buffer | None = None):
        super().__init__(chunk_data or b"")

    @override
    def verify(self) -> None:
        if self.length != 0:
            raise ValueError("IEND chunk should be empty")


# Transparency information
@final
class TrnsChunk(TypedPngChunk):
    """The rRNS chunk specifies a transparency information to the image whose
    color type does not contains a alpha channel.

    For color type 0 (grayscale), pixels of the specified gray sample value
    are treated as transparent (equivalent to alpha value 0), and all other
    pixels are treated as fully opaque (equivalent to alpha value 2^bitdepth).
    It contains:
    - Gray sample value  (2 bytes)

    For color type 2 (truecolor), the rRNS chunk performs a similar function
    as the color type 0, where the pixels of the specified RGB samples value
    are transparent while others are opaque. It contains:
    - Red sample value   (2 bytes)
    - Blue sample value  (2 bytes)
    - Green sample value (2 bytes)

    For color type 3 (indexed-color), the tRNS chunk contains a series of
    one-byte alpha values, corresponding to entries in the PLTE chunk. Each
    entry indicates that pixels of the corresponding palette index shall be
    treated as having the specified alpha value. It should not contains more
    values than there are palette entries, but it could have fewer values,
    which means the alpha value for remaining palette entries is assumed to be
    255.

    A tRNS chunk shall not appear for color types 4 and 6, since a full alpha
    channel is already present in those cases.
    """

    CHUNK_TYPE = PngChunkType(b"tRNS")

    @overload
    def __init__(
        self,
        color_type: Literal[
            IhdrChunk.ColorType.GRAYSCALE, IhdrChunk.ColorType.RGB, 0, 2
        ],
        chunk_data: Buffer | None = None,
    ) -> None: ...

    @overload
    def __init__(
        self,
        color_type: Literal[IhdrChunk.ColorType.INDEXED, 3],
        chunk_data: Buffer,
    ) -> None: ...

    @overload
    def __init__(
        self,
        color_type: IhdrChunk.ColorType | int,
        chunk_data: Buffer,
    ) -> None: ...

    def __init__(
        self, color_type: IhdrChunk.ColorType | int, chunk_data: Buffer | None = None
    ) -> None:
        self.color_type = IhdrChunk.ColorType(color_type)
        if self.chunk_type in [
            IhdrChunk.ColorType.GRAYSCALE_ALPHA,
            IhdrChunk.ColorType.RGB_ALPHA,
        ]:
            raise ValueError("tRNS chunk should not appear for color type 4 and 6")
        if chunk_data is None:
            match self.color_type:
                case IhdrChunk.ColorType.GRAYSCALE:
                    chunk_data = bytearray(2)
                case IhdrChunk.ColorType.RGB:
                    chunk_data = bytearray(6)
                case IhdrChunk.ColorType.INDEXED:
                    raise ValueError(
                        "tRNS chunk for a indexed image should provide specific chunk data"
                    )
                case _:
                    pass
        assert chunk_data is not None
        super().__init__(chunk_data)

    # For color type 3 (indexed color)
    def palette(self) -> MutableSequence[int]:
        if self.color_type != IhdrChunk.ColorType.INDEXED:
            raise ValueError(
                "this method should not be called since image is not indexed"
            )
        return self.chunk_data

    # For color types 0 (grayscale)
    @field(">H", 0)
    def gray(self) -> int: ...

    @gray.enable_if
    def is_gray(self) -> bool:
        return self.color_type == IhdrChunk.ColorType.GRAYSCALE

    # For color types 2 (truecolor)
    @field(">H", 0)
    def red(self) -> int: ...

    @field(">H", 2)
    def green(self) -> int: ...

    @field(">H", 4)
    def blue(self) -> int: ...

    @red.enable_if
    @green.enable_if
    @blue.enable_if
    def is_truecolor(self) -> bool:
        return self.color_type == IhdrChunk.ColorType.RGB


# Color space information
@final
class ChrmChunk(TypedPngChunk):
    """The cHRM chunk specifies the 1931 CIE x,y chromaticities to indicate a
    device-independent color space. It is usually peered with a gAMA chunk.

    The chunk contains:
    - White Point x (4 bytes)
    - White Point y (4 bytes)
    - Red x         (4 bytes)
    - Red y         (4 bytes)
    - Green x       (4 bytes)
    - Green y       (4 bytes)
    - Blue x        (4 bytes)
    - Blue y        (4 bytes)

    Each field represent the value times  100000.
    """

    CHUNK_TYPE = PngChunkType(b"cHRM")

    def __init__(self, chunk_data: Buffer | None = None):
        if chunk_data is None:
            chunk_data = bytearray(32)
        super().__init__(chunk_data)

    @field(">I", 0)
    def white_point_x_raw(self) -> int: ...

    @field(">I", 4)
    def white_point_y_raw(self) -> int: ...

    @field(">I", 8)
    def red_x_raw(self) -> int: ...

    @field(">I", 12)
    def red_y_raw(self) -> int: ...

    @field(">I", 16)
    def green_x_raw(self) -> int: ...

    @field(">I", 20)
    def green_y_raw(self) -> int: ...

    @field(">I", 24)
    def blue_x_raw(self) -> int: ...

    @field(">I", 28)
    def blue_y_raw(self) -> int: ...

    @field(">I", 0)
    def white_point_x(self) -> float: ...

    @field(">I", 4)
    def white_point_y(self) -> float: ...

    @field(">I", 8)
    def red_x(self) -> float: ...

    @field(">I", 12)
    def red_y(self) -> float: ...

    @field(">I", 16)
    def green_x(self) -> float: ...

    @field(">I", 20)
    def green_y(self) -> float: ...

    @field(">I", 24)
    def blue_x(self) -> float: ...

    @field(">I", 28)
    def blue_y(self) -> float: ...

    @white_point_x.getter
    @white_point_y.getter
    @red_x.getter
    @red_y.getter
    @green_x.getter
    @green_y.getter
    @blue_x.getter
    @blue_y.getter
    def _getter(self, value: int) -> float:
        return value / 100000

    @white_point_x.setter
    @white_point_y.setter
    @red_x.setter
    @red_y.setter
    @green_x.setter
    @green_y.setter
    @blue_x.setter
    @blue_y.setter
    def _setter(self, value: float) -> int:
        return int(value * 100000)

    @override
    def verify(self) -> None:
        if self.length != 32:
            raise ValueError(f"cHRM chunk size should be 32, but actual {self.length}")


@final
class GamaChunk(TypedPngChunk):
    """The gAMA chunk specifies the gamma of the camara that produced the image.

    The gAMA chunk contains:
    - Image gamma (4 bytes)

    The field represent the gamma value times 100000.
    """

    CHUNK_TYPE = PngChunkType(b"gAMA")

    def __init__(self, chunk_data: Buffer | None = None):
        if chunk_data is None:
            chunk_data = bytearray(4)
        super().__init__(chunk_data)

    @field(">I", 0)
    def image_gamma_raw(self) -> int: ...

    @field(">I", 0)
    def image_gamma(self, value: int) -> float:
        return value / 100000

    @image_gamma.setter
    def _image_gamma_setter(self, value: float) -> int:
        return int(value * 100000)

    @override
    def verify(self) -> None:
        if self.length != 4:
            raise ValueError(f"gAMA chunk size should be 4, but actual {self.length}")


class _KeyValuePairChunk(TypedPngChunk):
    def __init__(self, chunk_data: Buffer):
        super().__init__(chunk_data)
        self._update_separator_position()

    def _update_separator_position(self):
        self._sep_pos = self.chunk_data.find(0)
        if self._sep_pos != -1:
            raise ValueError("a null separator should be set inside this chunk")

    @TypedPngChunk.chunk_data.setter
    def chunk_data(self, chunk_data: Buffer):
        self._chunk_data = bytearray(chunk_data)
        self._update_separator_position()

    @property
    def keyword_raw(self) -> memoryview:
        return memoryview(self.chunk_data)[: self._sep_pos]

    @keyword_raw.setter
    def keyword_raw(self, data: Sequence[int]):
        self.chunk_data[: self._sep_pos] = data
        self._sep_pos = len(data)

    @property
    def keyword(self) -> str:
        return bytes(self.keyword_raw).decode(encoding="latin-1")

    @keyword.setter
    def keyword(self, data: str):
        self.keyword_raw = data.encode(encoding="latin-1")


@final
class IccpChunk(_KeyValuePairChunk):
    """The iCCP chunk contains:
    - Profile name          (1-79 bytes) (character string)
    - Null separator        (1 byte)     (null character)
    - Compression method    (1 byte)
    - Compressed profile    (n bytes)
    """

    CHUNK_TYPE = PngChunkType(b"iCCP")

    profile_name_raw = _KeyValuePairChunk.keyword_raw
    profile_name = _KeyValuePairChunk.keyword

    class CompressionMethod(Enum):
        FLATE = 0

    @field(">B", 1)
    def compression_method(self, value: int) -> CompressionMethod:
        return self.CompressionMethod(value)

    @compression_method.based_on_offset
    def _offset_based(self) -> int:
        return self._sep_pos

    @property
    def compressed_profile(self) -> memoryview:
        return memoryview(self.chunk_data)[self._sep_pos + 2 :]

    @compressed_profile.setter
    def compressed_profile(self, data: Sequence[int]):
        self.chunk_data[self._sep_pos + 2 :] = data

    @override
    def verify(self) -> None:
        type(self).compression_method.verify(self)


_SBIT_LENGTH_MAP = {
    IhdrChunk.ColorType.INDEXED: 3,
    IhdrChunk.ColorType.GRAYSCALE: 1,
    IhdrChunk.ColorType.GRAYSCALE_ALPHA: 2,
    IhdrChunk.ColorType.RGB: 3,
    IhdrChunk.ColorType.RGB_ALPHA: 4,
}


@final
class SbitChunk(TypedPngChunk):
    """The sBIT chunk record the original number of significant bit (which can
    be less than or equal to the sample depth). This allows PNG decoders to
    recover the original data losslessly even if the data had a sample depth
    not directly supported by PNG.

    For color type 0 (grayscale), the sBIT chunk contains:
    - Significant grayscale bits (1 byte)

    For color types 2 and 3 (truecolor and indexed), the sBIT chunk contains:
    - Significant red bits       (1 byte)
    - Significant green bits     (1 byte)
    - Significant blue bits      (1 byte)

    For color type 4 (grayscale with alpha), the sBIT chunk contains:
    - Significant grayscale bits (1 byte)
    - Significant alpha bits     (1 byte)

    For color type 6 (truecolor with alpha), the sBIT chunk contains:
    - Significant red bits       (1 byte)
    - Significant green bits     (1 byte)
    - Significant blue bits      (1 byte)
    - Significant alpha bits     (1 byte)
    """

    CHUNK_TYPE = PngChunkType(b"sBIT")

    def __init__(
        self, color_type: IhdrChunk.ColorType | int, chunk_data: Buffer | None = None
    ):
        self.color_type = IhdrChunk.ColorType(color_type)
        if chunk_data is None:
            chunk_data = bytearray(_SBIT_LENGTH_MAP[self.color_type])
        super().__init__(chunk_data)

    @field(">B", 0)
    def grayscale_bits(self) -> int: ...

    @field(">B", 0)
    def red_bits(self) -> int: ...

    @field(">B", 1)
    def green_bits(self) -> int: ...

    @field(">B", 2)
    def blue_bits(self) -> int: ...

    @grayscale_bits.enable_if
    def _is_grayscale(self) -> bool:
        return self.color_type.is_grayscale()

    @red_bits.enable_if
    @green_bits.enable_if
    @blue_bits.enable_if
    def _is_rgb(self) -> bool:
        return (
            self.color_type.is_truecolor()
            or self.color_type == IhdrChunk.ColorType.INDEXED
        )

    @field(">B", 0)
    def alpha_bits(self) -> int: ...

    @alpha_bits.enable_if
    def _is_alpha(self) -> bool:
        return self.color_type.contains_alpha()

    @alpha_bits.based_on_offset
    def _alpha_bits_offset(self) -> int:
        return {
            IhdrChunk.ColorType.GRAYSCALE_ALPHA: 1,
            IhdrChunk.ColorType.RGB_ALPHA: 4,
        }[self.color_type]

    @override
    def verify(self) -> None:
        if self.length != _SBIT_LENGTH_MAP[self.color_type]:
            raise ValueError(
                f"bKGD size should be {_SBIT_LENGTH_MAP[self.color_type]}, but actual {self.length}"
            )


@final
class SrgbChunk(TypedPngChunk):
    """THe sRGB chunk contains:
    - Rendering intent (1 byte)
    """

    CHUNK_TYPE = PngChunkType(b"sRGB")

    def __init__(self, chunk_data: Buffer | None = None):
        if chunk_data is None:
            chunk_data = bytearray(1)
        super().__init__(chunk_data)

    class RenderingIntent(Enum):
        PERCEPTUAL = 0
        """for images preferring good adaptation to the output device gamut at
        the expense of colorimetric accuracy, such as photographs."""
        RELATIVE_COLORIMETRIC = 1
        """for images requiring color appearance matching (relative to the
        output device white point), such as logos. """
        SATURATION = 2
        """for images preferring preservation of saturation at the expense of
        hue and lightness, such as charts and graphs."""
        ABSOLUTE_COLORIMETRIC = 3
        """for images requiring preservation of absolute colorimetry, such as
        previews of images destined for a different output device (proofs)."""

    @field(">B", 0)
    def rendering_itent(self, value: int) -> RenderingIntent:
        return self.RenderingIntent(value)

    @override
    def verify(self) -> None:
        if self.length != 1:
            raise ValueError(f"sRGB chunk size should be 1, but actual {self.length}")
        type(self).rendering_itent.verify(self)


# Textual information
@final
class TextChunk(_KeyValuePairChunk):
    """The iEXt chunk contains a keyword and a text string:
    - Keyword        (1-79 bytes) character string)
    - Null separator (1 byte)     null character)
    - Text string    (n bytes)    character string)
    """

    CHUNK_TYPE = PngChunkType(b"tEXt")

    @property
    def text_raw(self) -> memoryview:
        return memoryview(self.chunk_data)[self._sep_pos + 1 :]

    @text_raw.setter
    def text_raw(self, data: Sequence[int]):
        self.chunk_data[self._sep_pos + 1 :] = data

    @property
    def text(self) -> str:
        return bytes(self.text_raw).decode(encoding="latin-1")

    @text.setter
    def text(self, data: str):
        self.text_raw = data.encode(encoding="latin-1")


@final
class ZtxtChunk(_KeyValuePairChunk):
    """The zTXt and tEXtc chunks are semantically equivalent.

    A zTXt chunk contains:
    - Keyword                    (1-79 bytes) (character string)
    - Null separator             (1 byte)     (null character)
    - Compression method         (1 byte)
    - Compressed text datastream (n bytes)
    """

    CHUNK_TYPE = PngChunkType(b"zTXt")

    class CompressionMethod(Enum):
        FLATE = 0

    @field(">B", 1)
    def compression_method(self, value: int) -> CompressionMethod:
        return self.CompressionMethod(value)

    @compression_method.based_on_offset
    def _offset_based(self) -> int:
        return self._sep_pos

    @property
    def compressed_text(self) -> memoryview:
        return memoryview(self.chunk_data)[self._sep_pos + 2 :]

    @compressed_text.setter
    def compressed_text(self, data: Sequence[int]):
        self.chunk_data[self._sep_pos + 2 :] = data

    @property
    def text(self) -> str:
        return zlib.decompress(self.compressed_text).decode(encoding="latin-1")

    @text.setter
    def text(self, data: str):
        self.compression_text = zlib.compress(data.encode(encoding="latin-1"))

    @override
    def verify(self) -> None:
        type(self).compression_method.verify(self)


@final
class ItxtChunk(_KeyValuePairChunk):
    CHUNK_TYPE = PngChunkType(b"iTXt")

    @override
    def _update_separator_position(self):
        super()._update_separator_position()
        self._sep_pos2 = self.chunk_data.find(0, self._sep_pos + 3)
        if self._sep_pos2 != -1:
            raise ValueError("a null separator should be set inside this chunk")
        self._sep_pos3 = self.chunk_data.find(0, self._sep_pos2 + 1)
        if self._sep_pos3 != -1:
            raise ValueError("a null separator should be set inside this chunk")

    class CompressionFlag(Enum):
        UNCOMPRESSED = 0
        COMPRESSED = 1

    class CompressionMethod(Enum):
        FLATE = 0

    @field(">B", 1)
    def compression_flag(self, value: int) -> CompressionFlag:
        return self.CompressionFlag(value)

    @field(">B", 2)
    def compression_method(self, value: int) -> CompressionMethod:
        return self.CompressionMethod(value)

    @compression_flag.based_on_offset
    @compression_method.based_on_offset
    def _offset1(self) -> int:
        return self._sep_pos

    @property
    def language_tag_raw(self) -> memoryview:
        return memoryview(self.chunk_data)[self._sep_pos + 3 : self._sep_pos2]

    @language_tag_raw.setter
    def language_tag_raw(self, data: Sequence[int]):
        self.chunk_data[self._sep_pos + 3 : self._sep_pos2] = data
        self._sep_pos2 = self._sep_pos + 3 + len(data)

    @property
    def language_tag(self) -> str:
        return bytes(self.language_tag_raw).decode(encoding="latin-1")

    @language_tag.setter
    def language_tag(self, data: str):
        self.language_tag_raw = data.encode(encoding="latin-1")

    @property
    def translated_keyword_raw(self) -> memoryview:
        return memoryview(self.chunk_data)[self._sep_pos2 + 1 : self._sep_pos3]

    @translated_keyword_raw.setter
    def translated_keyword_raw(self, data: Sequence[int]):
        self.chunk_data[self._sep_pos2 + 1 : self._sep_pos3] = data
        self._sep_pos3 = self._sep_pos2 + 1 + len(data)

    @property
    def translated_keyword(self) -> str:
        return bytes(self.translated_keyword_raw).decode(encoding="utf-8")

    @translated_keyword.setter
    def translated_keyword(self, data: str):
        self.translated_keyword_raw = data.encode(encoding="utf-8")

    @property
    def text_raw(self) -> memoryview:
        return memoryview(self.chunk_data)[self._sep_pos3 + 1 :]

    @text_raw.setter
    def text_raw(self, data: Sequence[int]):
        self.chunk_data[self._sep_pos3 + 1 :] = data

    @property
    def text(self) -> str:
        if self.compression_flag == self.CompressionFlag.COMPRESSED:
            if self.compression_method != self.CompressionMethod.FLATE:
                raise ValueError("Unsupported compression method")
            bin = zlib.decompress(self.text_raw)
        else:
            bin = bytes(self.text_raw)
        return bin.decode(encoding="utf-8")

    @text.setter
    def text(self, data: str):
        bin = data.encode(encoding="utf-8")
        if self.compression_flag == self.CompressionFlag.COMPRESSED:
            if self.compression_method != self.CompressionMethod.FLATE:
                raise ValueError("Unsupported compression method")
            self.text_raw = zlib.compress(bin)
            return
        self.text_raw = bin


_BKGD_LENGTH_MAP = {
    IhdrChunk.ColorType.INDEXED: 1,
    IhdrChunk.ColorType.GRAYSCALE: 2,
    IhdrChunk.ColorType.GRAYSCALE_ALPHA: 2,
    IhdrChunk.ColorType.RGB: 6,
    IhdrChunk.ColorType.RGB_ALPHA: 6,
}


# Miscellaneous information
@final
class BkgdChunk(TypedPngChunk):
    """The bKGD chunk specifies a default background color to the image.

    For the color type 3, the bKGD chunk contains:
    - Palette index (1 byte)

    For color types 0 and 4 (grayscale, with or without apha), bKGD contains:
    - Gray          (2 bytes)

    For color types 2 and 6 (truecolor, with or without apha), bKGD contains:
    - Red           (2 bytes)
    - Green         (2 bytes)
    - Blue          (2 bytes)
    """

    CHUNK_TYPE = PngChunkType(b"bKGD")

    def __init__(
        self, color_type: IhdrChunk.ColorType | int, chunk_data: Buffer | None = None
    ):
        self.color_type = IhdrChunk.ColorType(color_type)
        if chunk_data is None:
            chunk_data = bytearray(_BKGD_LENGTH_MAP[self.color_type])
        super().__init__(chunk_data)

    # For color type 3 (indexed color)
    @field(">B", 0)
    def palette(self) -> int: ...

    @palette.enable_if
    def is_palette(self) -> bool:
        return self.color_type.is_indexed()

    # For color types 0 and 4 (grayscale, with or without apha)
    @field(">H", 0)
    def gray(self) -> int: ...

    @gray.enable_if
    def is_gray(self) -> bool:
        return self.color_type.is_grayscale()

    # For color types 2 and 6 (truecolor, with or without alpha)
    @field(">H", 0)
    def red(self) -> int: ...

    @field(">H", 2)
    def green(self) -> int: ...

    @field(">H", 4)
    def blue(self) -> int: ...

    @red.enable_if
    @green.enable_if
    @blue.enable_if
    def is_truecolor(self) -> bool:
        return self.color_type.is_truecolor()

    @override
    def verify(self) -> None:
        expected_length = _BKGD_LENGTH_MAP[self.color_type]
        if expected_length != self.length:
            raise ValueError(
                f"bKGD size should be {expected_length}, but actual {self.length}"
            )


@final
class _HistView(Sequence[int]):
    def __init__(
        self, data: memoryview, start: int = 0, stop: int | None = None, step: int = 1
    ):
        self._data = data
        self._start = start
        self._stop = stop or len(data) // 2
        self._step = step

    @override
    def __len__(self) -> int:
        return len(range(self._start, self._stop, self._step))

    @overload
    def __getitem__(self, index: int, /) -> int: ...

    @overload
    def __getitem__(self, index: slice[int | None], /) -> _HistView: ...

    @override
    def __getitem__(self, index: int | slice[int | None]) -> int | _HistView:
        if isinstance(index, int):
            if index < 0:
                index += len(self)
            if not 0 <= index < len(self):
                raise IndexError(index)
            begin = (self._start + self._step * index) * 2
            return struct.unpack_from(">H", self._data, begin)[0]

        start, stop, step = index.indices(len(self))
        start = self._start + self._step * start
        stop = self._start + self._step * stop
        step = step * self._step
        return _HistView(self._data, start, stop, step)

    @overload
    def __setitem__(self, index: int, value: int, /) -> None: ...
    @overload
    def __setitem__(
        self, index: slice[int | None], value: Iterable[int], /
    ) -> None: ...

    def __setitem__(
        self, index: int | slice[int | None], value: int | Iterable[int], /
    ) -> None:
        if isinstance(index, int):
            if index < 0:
                index += len(self)
            if not 0 <= index < len(self):
                raise IndexError(index)
            begin = (self._start + self._step * index) * 2
            struct.pack_into(">H", self._data, begin, value)
            return
        view = self[index]
        if TYPE_CHECKING:
            assert isinstance(value, Iterable)
        for i, item in zip(range(len(view)), value):
            view[i] = item


@final
class HistChunk(TypedPngChunk):
    """The hIST chunk specifies the histogram information of image, which
    indicate the approximate usage frequency of each color in the color
    palette.

    The hIST chunk contains a sequence of 2-byte unsigned integers, with
    exactly one entry for each entry in the PLTE chunk.

    Histogram entries are approximate except that a zero entry means that
    corresponding palette entry is never used in the image, otherwise a nonzero
    entry is required.
    """

    CHUNK_TYPE = PngChunkType(b"hIST")

    def __init__(self, chunk_data: Buffer):
        super().__init__(chunk_data)

    def histogram_info(self) -> _HistView:
        return _HistView(memoryview(self.chunk_data))

    @override
    def verify(self) -> None:
        if self.length % 2 != 0:
            raise ValueError("The length of hIST chunk should be divided by 2")


@final
class PhysChunk(TypedPngChunk):
    """The pHYs chunk specifies the intended pixel size or aspect ratio for
    display of the image. It contains:
    - Pixels per unit, X axis (4 bytes)
    - Pixels per unit, Y axis (4 bytes)
    - Unit specifier          (1 byte)
    """

    CHUNK_TYPE = PngChunkType(b"pHYs")

    def __init__(self, chunk_data: Buffer | None = None):
        if chunk_data is None:
            chunk_data = bytearray(9)
        super().__init__(chunk_data)

    @field(">I", 0)
    def pixels_per_unit_x(self) -> int: ...

    @field(">I", 4)
    def pixels_per_unit_y(self) -> int: ...

    class UnitSpecifier(Enum):
        UNKNOWN = 0
        METER = 1

    @field(">B", 9)
    def unit(self, value: int) -> UnitSpecifier:
        return self.UnitSpecifier(value)

    @override
    def verify(self) -> None:
        if self.length != 9:
            raise ValueError(f"pHYs size should be 9, but actual {self.length}")
        type(self).unit.verify(self)


# Time stamp information
@final
class TimeChunk(TypedPngChunk):
    """The tIME chunk record the time of the last image modification, it
    contains:
    - Year   (2 bytes)
    - Month  (1 byte)
    - Day    (1 byte)
    - Hour   (1 byte)
    - Minute (1 byte)
    - Second (1 byte)

    The timestamp is recorded in UTC timezone.
    """

    def __init__(self, chunk_data: Buffer | None = None):
        if chunk_data is None:
            chunk_data = bytearray(7)
        super().__init__(chunk_data)

    @field(">H", 0)
    def year(self) -> int: ...

    @field(">B", 2)
    def month(self) -> int: ...

    @field(">B", 3)
    def day(self) -> int: ...

    @field(">B", 4)
    def hour(self) -> int: ...

    @field(">B", 5)
    def minute(self) -> int: ...

    @field(">B", 6)
    def second(self) -> int: ...

    @override
    def verify(self) -> None:
        if self.length != 7:
            raise ValueError(f"tIME chunk size should be 7, but actual {self.length}")
