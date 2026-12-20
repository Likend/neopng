from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import BinaryIO, overload

from multicollections import MultiDict

from png.chunk import (
    BkgdChunk,
    CanvChunk,
    ChrmChunk,
    GamaChunk,
    GenericPngChunk,
    HistChunk,
    IccpChunk,
    IdatChunk,
    IendChunk,
    IhdrChunk,
    ItxtChunk,
    PhysChunk,
    PngChunk,
    PngChunkType,
    PtleChunk,
    SbitChunk,
    SrgbChunk,
    TextChunk,
    TimeChunk,
    TrnsChunk,
    TypedPngChunk,
    ZtxtChunk,
)

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

_logger = logging.getLogger(__name__)


class PngFile:
    def __init__(self) -> None:
        self.chunks = MultiDict[PngChunkType, PngChunk]()

    @property
    def color_type(self) -> IhdrChunk.ColorType:
        return self.get_chunk(IhdrChunk).color_type

    @property
    def size(self) -> tuple[int, int]:
        ihdr = self.get_chunk(IhdrChunk)
        return ihdr.width, ihdr.height

    @overload
    def get_chunk(self, ty: PngChunkType) -> PngChunk: ...

    @overload
    def get_chunk[C: TypedPngChunk](self, ty: type[C]) -> C: ...

    def get_chunk(self, ty: PngChunkType | type[TypedPngChunk]) -> PngChunk:
        if isinstance(ty, type):
            ty = ty.CHUNK_TYPE
        return self.chunks[ty]

    @overload
    def get_all_chunks(self, ty: PngChunkType) -> Sequence[PngChunk]: ...

    @overload
    def get_all_chunks[C: TypedPngChunk](self, ty: type[C]) -> Sequence[C]: ...

    def get_all_chunks(
        self, ty: PngChunkType | type[TypedPngChunk]
    ) -> Sequence[PngChunk]:
        if isinstance(ty, type):
            ty = ty.CHUNK_TYPE
        return self.chunks.getall(ty)

    @classmethod
    def read(cls, fp: BinaryIO) -> PngFile:
        if fp.read(8) != _PNG_SIGNATURE:
            raise ValueError("Input file is not a valid PNG format")

        png = PngFile()

        while True:
            chunk_raw = GenericPngChunk.from_binary(fp)
            chunk_data = chunk_raw.chunk_data
            chunk_type = chunk_raw.chunk_type
            match chunk_type:
                case IhdrChunk.CHUNK_TYPE:
                    chunk = IhdrChunk(chunk_data=chunk_data)
                case PtleChunk.CHUNK_TYPE:
                    chunk = PtleChunk(chunk_data=chunk_data)
                case IdatChunk.CHUNK_TYPE:
                    chunk = IdatChunk(chunk_data=chunk_data)
                case IendChunk.CHUNK_TYPE:
                    chunk = IendChunk(chunk_data=chunk_data)
                case TrnsChunk.CHUNK_TYPE:
                    chunk = TrnsChunk(chunk_data=chunk_data, color_type=png.color_type)
                case ChrmChunk.CHUNK_TYPE:
                    chunk = ChrmChunk(chunk_data=chunk_data)
                case GamaChunk.CHUNK_TYPE:
                    chunk = GamaChunk(chunk_data=chunk_data)
                case IccpChunk.CHUNK_TYPE:
                    chunk = IccpChunk(chunk_data=chunk_data)
                case SbitChunk.CHUNK_TYPE:
                    chunk = SbitChunk(chunk_data=chunk_data, color_type=png.color_type)
                case SrgbChunk.CHUNK_TYPE:
                    chunk = SrgbChunk(chunk_data=chunk_data)
                case TextChunk.CHUNK_TYPE:
                    chunk = TextChunk(chunk_data=chunk_data)
                case ZtxtChunk.CHUNK_TYPE:
                    chunk = ZtxtChunk(chunk_data=chunk_data)
                case ItxtChunk.CHUNK_TYPE:
                    chunk = ItxtChunk(chunk_data=chunk_data)
                case BkgdChunk.CHUNK_TYPE:
                    chunk = BkgdChunk(chunk_data=chunk_data, color_type=png.color_type)
                case HistChunk.CHUNK_TYPE:
                    chunk = HistChunk(chunk_data=chunk_data)
                case PhysChunk.CHUNK_TYPE:
                    chunk = PhysChunk(chunk_data=chunk_data)
                case TimeChunk.CHUNK_TYPE:
                    chunk = TimeChunk(chunk_data=chunk_data)
                case CanvChunk.CHUNK_TYPE:
                    chunk = CanvChunk(chunk_data=chunk_data)
                case _:
                    chunk = chunk_raw
                    _logger.warning(f"Unknown chunk type: {chunk_type}")
            png.chunks.add(chunk_type, chunk)
            if chunk_type == IendChunk.CHUNK_TYPE:
                return png
